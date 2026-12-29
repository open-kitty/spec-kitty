"""Status emit orchestration pipeline.

Single entry point for ALL state changes in the canonical status model.
Validates a transition, appends an event to the JSONL log, materializes
a status snapshot, and fans the event out to registered handlers.

The event log is the sole authority for mutable WP state.

**Verdict durability (WP03 / FR-008 / contracts/verdict-durability-write.md,
mission verdict-seam-write-unification-01KZ9Q35):** for a recorded verdict
(any outbound-from-``in_review`` transition, which the FSM requires to carry
a ``ReviewResult``), the ``store.append_event_stream_atomic_verified`` call
in step 5 below IS the single authoritative durable act (contract G1/NFR-004)
-- the same append every other transition already goes through, not a
bespoke second write. It never holds ``feature_status_lock`` across a
``git`` subprocess (NFR-001/G3: the only subprocess call on this path,
resolving the lock's own path, happens BEFORE the lock is acquired -- see
``locking.feature_status_lock``), and the event log itself is
union-merge-driver protected (``.gitattributes`` -> ``merge=spec-kitty-
event-log``) so two concurrent distinct verdicts union rather than clobber
(SC-003). The separate ``review-cycle-N.md`` artifact commit
(``review/cycle.py::_commit_review_cycle_artifact``) is NOT part of this
authoritative act -- it stays a hard-error, best-effort-in-name-only render
until WP05's reader flip demotes it (D-PLAN-11).

Shell order (critical -- do not reorder; contract ``emit-pipeline.md`` §2,
flat/primary column). This module is the flat/primary composition shell;
validation and event construction are NOT here but in the status-owned
pipeline ``status/transition_pipeline.py::prepare_transition`` (FR-005):
    1. feature_status_lock(resolve_status_lock_root(...), mission_lock_key(feature_dir))
    2. Derive from_lane from the reduced log for this WP -- once (NFR-004)
    4. prepare_transition(...)  (alias-resolve, gates, validate, build)
    5. store.append_event_stream_atomic_verified -> reducer.materialize
    6. Release the lock
    7. _status_fan_out(event, mission_slug, repo_root)  (skipped when fan_out=False)
    8. Return the event
"""

from __future__ import annotations

import logging
import contextlib
import dataclasses
from dataclasses import dataclass
from pathlib import Path
from collections.abc import Callable, Iterable, Mapping
from typing import TYPE_CHECKING, Any, cast

import ulid as _ulid_mod

from kernel.clock import now_utc, now_utc_iso, timedelta
from specify_cli.core.constants import KITTY_SPECS_DIR
from specify_cli.core.wp_task_files import match_wp_task_files, non_regular
from specify_cli.mission_metadata import load_meta
from specify_cli.frontmatter import FrontmatterError, read_frontmatter
from specify_cli.core import authority
from specify_cli.workspace import canonicalize_feature_dir
from .wp_metadata import coerce_legacy_dependencies

from .models import (
    ActorField,
    parse_agent_boundary_string as parse_agent_boundary_string,  # re-exported: tests import the boundary parser from here
    DoneEvidence,
    EventStream,
    InnerStateChanged,
    Lane,
    RepoEvidence,
    ReviewApproval,
    ReviewResult,
    StatusEvent,
    StatusSnapshot,
    TransitionRequest,
    VerificationResult,
    WPInnerStateDelta,
)
from .dependency_verdict import readiness_from_snapshot, unresolvable_readiness
from .actor import build_status_actor, compose_status_actor
from .resolved_binding import ResolvedBinding
from .wp_state import annotate
from . import store as _store
from . import reducer as _reducer
from .adapters import fire_resolved_binding_fanout, fire_status_fanout
from .locking import feature_status_lock
from .mission_write import mission_lock_key
from .transition_pipeline import PreparedTransition, prepare_transition

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

    from mission_runtime import OwnedCheckout

    from .guards.context import OwnedChangeEvidence
    from runtime.next.lifecycle_definition import RecordedLifecycle
    from runtime.next.mission_definition import MissionDefinition
    from specify_cli.core.dependency_graph import DependencyReadiness

    from .guards.evaluation import AssetGuardVerdicts

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Events package capability gate
# ---------------------------------------------------------------------------
# First-class resolved-binding bridge gate (FR-015 / IC-09, T049): detect at
# import time whether the installed spec_kitty_events exposes
# ``WPResolvedBindingChanged``. When absent, the fan-out for an off-transition
# binding change is deliberately skipped (logged), NEVER a swallowed
# ValidationError — local persistence is completely unaffected. When the event
# ships and the pin is bumped, this gate resolves True on all installs and the
# bridge lights up automatically with no code change here.
#
# The genesis-lane gate that used to sit beside it is gone: the lane arrived in
# spec-kitty-events 6.0.0 and the dependency floor is far above that, so the
# gate could only ever read True.
try:
    import spec_kitty_events as _spec_kitty_events_mod

    _EVENTS_SUPPORTS_RESOLVED_BINDING: bool = hasattr(_spec_kitty_events_mod, "WPResolvedBindingChanged")
except ImportError:
    _EVENTS_SUPPORTS_RESOLVED_BINDING = False


def _load_mission_id(feature_dir: Path) -> str | None:
    """Load the canonical mission_id (ULID) from meta.json.

    Returns None when meta.json is absent or does not contain
    a ``mission_id`` key (legacy missions pre-dating 3.1.1).
    Never raises — missing/corrupt meta is a silent degradation
    (on_malformed="none" absorbs both missing and malformed to None).
    """
    meta = load_meta(feature_dir, allow_missing=True, on_malformed="none")
    if meta is None:
        return None
    raw_id = meta.get("mission_id")
    return str(raw_id) if raw_id else None


class TransitionError(Exception):
    """Raised when a status transition is invalid."""


def _generate_ulid() -> str:
    """Generate a new ULID string."""
    if hasattr(_ulid_mod, "new"):
        return str(_ulid_mod.new().str)
    return str(_ulid_mod.ULID())


# ---------------------------------------------------------------------------
# WP06 (T028) -- pure status-domain helpers
# ---------------------------------------------------------------------------
#
# Per FR-032, the status domain stays free of coordination-layer concerns.
# ``build_status_event`` is pure: it mints a StatusEvent in memory (ULID, ISO
# timestamp, Lane coercion) with no I/O.
#
# Workflow call sites compose ``build_status_event`` + the coordination
# transaction's ``append_event`` (which calls into store + reducer).
# Compatibility callers may still use ``emit_status_transition``.
# Production workflow code routes through coordination.status_transition
# so event append + outbound fanout are transactionally ordered.


def build_status_event(  # noqa: PLR0913 -- pass-through to a dataclass constructor
    *,
    mission_slug: str,
    wp_id: str,
    from_lane: str,
    to_lane: str,
    actor: ActorField,
    at: str | None = None,
    mission_id: str | None = None,
    force: bool = False,
    execution_mode: str = "worktree",
    reason: str | None = None,
    reason_source: str | None = None,
    review_ref: str | None = None,
    evidence: DoneEvidence | None = None,
    review_result: ReviewResult | None = None,
    policy_metadata: dict[str, Any] | None = None,
) -> StatusEvent:
    """Construct a fresh :class:`StatusEvent` with a new ULID and timestamp.

    Pure: no I/O, no validation, no side effects. Callers that need
    transition validation should run :func:`validate_transition` first
    and let it raise; this helper only assembles a value object.

    Args:
        mission_slug: Human mission identifier (e.g. ``"034-feature"``).
        wp_id: Work-package id (e.g. ``"WP01"``).
        from_lane: Canonical lane the WP is leaving.
        to_lane: Canonical lane the WP enters.
        actor: Identity of the actor performing the transition.
        at: Optional producer occurrence timestamp; defaults to now.
        mission_id: ULID-based machine identity (optional for legacy).
        force: True if this transition bypasses guard conditions.
        execution_mode: ``"worktree"`` or ``"direct_repo"``.
        reason: Optional human reason (required for force).
        reason_source: Optional provenance discriminator for ``reason``
            (``"operator"`` / ``"synthetic"``); ``None`` when not tracked.
        review_ref: Optional review-feedback reference.
        evidence: Optional :class:`DoneEvidence` for done transitions.
        review_result: Optional structured review outcome for review exits.
        policy_metadata: Optional policy metadata dict.

    Returns:
        A new :class:`StatusEvent` ready to append to the event log.
    """
    return StatusEvent(
        event_id=_generate_ulid(),
        mission_slug=mission_slug,
        wp_id=wp_id,
        from_lane=Lane(from_lane),
        to_lane=Lane(to_lane),
        at=at or now_utc_iso(),
        actor=actor,
        force=force,
        execution_mode=execution_mode,
        reason=reason,
        reason_source=reason_source,
        review_ref=review_ref,
        evidence=evidence,
        review_result=review_result,
        policy_metadata=policy_metadata,
        mission_id=mission_id,
    )


def build_claim_policy_metadata(
    shell_pid: int,
    shell_pid_created_at: str,
    agent: str,
) -> dict[str, Any]:
    """Return the ``planned -> claimed`` ``policy_metadata`` sidecar.

    Pinned keys — ``shell_pid``, ``shell_pid_created_at``, ``agent`` — are the
    exact keys the reducer's claim fold (``reducer._wp_state_from_event``)
    extracts into the snapshot runtime slots. Defining the builder here gives
    the claim-writer WP and the reducer a single agreed shape; downstream WPs
    import this exact symbol rather than re-deriving the dict.
    """
    return {
        "shell_pid": shell_pid,
        "shell_pid_created_at": shell_pid_created_at,
        "agent": agent,
    }


#: The claim-sidecar keys the reducer's claim fold reads. A caller's ``extra`` never supplies them.
_CLAIM_SIDECAR_KEYS: frozenset[str] = frozenset({"shell_pid", "shell_pid_created_at", "agent"})


def claim_policy_metadata(
    shell_pid: int | None,
    agent: str,
    *,
    extra: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """The ``policy_metadata`` sidecar of every claim transition (WP07/T026-T027, #5781).

    The claim-sidecar builder for the claim entry points: host claims
    (``cli.commands.implement_claim``, ``cli.commands.agent.workflow_executor``) and ``agent
    status emit --to claimed`` route through it, so each records ``agent`` under the key the reducer fold
    reads. ``move-task --to claimed`` builds the same shape through
    :func:`build_claim_policy_metadata`, the key-shape authority both share.

    ``shell_pid`` is ``None`` for a claim with no live shell behind it (``agent status
    emit``): the pid keys are then omitted, never fabricated. ``extra`` (a caller's own
    policy keys) rides beside the claim keys, which it can never supply or override.

    ``shell_pid_created_at`` capture is best-effort (C-007): when
    :func:`~specify_cli.core.process_liveness.capture_creation_time_baseline`
    cannot capture a baseline, the key is OMITTED (never fabricated, D3a
    legacy-claim semantics).
    """
    sidecar: dict[str, Any] = {key: value for key, value in (extra or {}).items() if key not in _CLAIM_SIDECAR_KEYS}
    if shell_pid is None:
        sidecar["agent"] = agent
        return sidecar
    from specify_cli.core.process_liveness import capture_creation_time_baseline

    baseline = capture_creation_time_baseline(shell_pid)
    if baseline is None:
        sidecar.update({"shell_pid": shell_pid, "agent": agent})
        return sidecar
    sidecar.update(build_claim_policy_metadata(shell_pid=shell_pid, shell_pid_created_at=baseline, agent=agent))
    return sidecar


def _reduce_write_surface(feature_dir: Path) -> StatusSnapshot:
    """Read and reduce the full event log of a shell's write surface -- once.

    This is the shell's ONE full-log read per emit (NFR-004). The returned
    snapshot serves both the WP's ``from_lane`` (:func:`_derive_from_lane`)
    and the dependency verdict (:func:`_resolve_dependency_readiness`), so
    wiring the guard added no second read.
    """
    # follow_imports=skip makes _store.read_events/_reducer.reduce return Any
    # (specify_cli.* boundary); the real signatures return list[StatusEvent]
    # and StatusSnapshot. The annotation below is type-only.
    events = _store.read_events(feature_dir)
    snapshot: StatusSnapshot = _reducer.reduce(events)
    return snapshot


def _derive_from_lane(feature_dir: Path, wp_id: str, *, snapshot: StatusSnapshot | None = None) -> str:
    """Derive the current lane for a WP from canonical reduced state.

    The event log may not be append-ordered by logical transition time,
    so we must reduce the full log to determine the current lane
    deterministically. A shell that has already reduced its write surface
    passes that ``snapshot`` so the lane is taken from the same single read
    (NFR-004); without one, this helper performs the read itself.

    A WP with no lane-state events yet (created but not seeded) is reported as
    ``GENESIS`` — distinct from ``PLANNED`` — so the bootstrap seed is an
    explicit ``genesis -> planned`` transition rather than a dropped
    ``planned -> planned`` self-transition.
    """
    # Lane(…).value is str but Lane itself is not str — the casts below are
    # type-only with no behaviour change.
    if snapshot is None:
        snapshot = _reduce_write_surface(feature_dir)
    wp_state = snapshot.work_packages.get(wp_id)
    if wp_state is None:
        return cast(str, Lane.GENESIS)

    lane_raw: str | None = cast("str | None", wp_state.get("lane"))
    if lane_raw is not None:
        return cast(str, Lane(lane_raw))
    return cast(str, Lane.GENESIS)


def _primary_planning_dir(planning_feature_dir: Path, *, owned: OwnedCheckout | None = None) -> Path:
    """The Mission's PRIMARY planning directory, where its WP prompts and recorded definition live.

    Both the declared dependencies and the recorded work-package lifecycle are
    PRIMARY planning artifacts, read even when a caller supplies a coord write dir.
    """
    # The plain door can also write a registered coord surface (the
    # transactional fallback). WP prompts remain PRIMARY artifacts there;
    # reading the coord copy would treat an absent prompt as no dependencies.
    from mission_runtime import MissionArtifactKind, placement_seam  # noqa: PLC0415
    from specify_cli.workspace.root_resolver import WorkspaceRootNotFound, resolve_canonical_root  # noqa: PLC0415

    # Preserve the plain door's explicit ad-hoc dirs and primary bootstrap
    # surfaces. Only a kitty-specs dir names the durable primary planning home
    # this re-anchor exists to protect; an ad-hoc caller-supplied dir (outside
    # kitty-specs) is left untouched.
    #
    # No hand-rolled root-walk comparison here (the prior `parent.parent`
    # equality gate a write-side gate correctly flags as re-derivation):
    # WORK_PACKAGE_TASK is a PRIMARY-partition kind (mission_runtime.artifacts),
    # so `PlacementSeam.read_dir` resolves the primary mission dir for EVERY
    # topology and coord state (it never transits coord, never raises
    # CoordinationBranchDeleted) -- calling it unconditionally is idempotent
    # when `planning_feature_dir` already IS the canonical primary dir (the
    # canonicalizer's `meta.json`-exists short-circuit returns the handle
    # unchanged), so dropping the "already anchored" fast path costs nothing
    # beyond a redundant resolve.
    if owned is not None:
        # owned-checkout-lifecycle-authority WP13 (review cycle 3 MEDIUM-2, declared
        # out-of-map edit): the fact is the single internal representation of the
        # owned mission. Its ``mission_dir`` IS the primary planning home; re-anchoring
        # through ``resolve_canonical_root`` would send the read to the repository
        # root and take WP ``dependencies`` from R's (absent or stale) copy.
        return owned.mission_dir
    if planning_feature_dir.parent.name == KITTY_SPECS_DIR:
        try:
            primary_root = resolve_canonical_root(planning_feature_dir)
        except WorkspaceRootNotFound:
            pass
        else:
            planning_feature_dir = placement_seam(primary_root, planning_feature_dir.name).read_dir(MissionArtifactKind.WORK_PACKAGE_TASK)
    return planning_feature_dir


def _declared_dependencies(planning_feature_dir: Path, wp_id: str, *, owned: OwnedCheckout | None = None) -> tuple[str, ...]:
    """The ``dependencies`` a WP prompt file declares on the PRIMARY planning surface.

    WP files are authored on the primary checkout (``workspace/context.py::
    find_wp_file``), never on the coordination write surface. Resolve that
    planning surface even when a flat caller supplies a coord write dir.
    A WP without a prompt file declares nothing.

    Only the ``dependencies`` key is read, from the raw frontmatter: the typed
    ``read_wp_frontmatter`` re-points runtime fields from a reduced snapshot
    (a second full-log read on the emit path, NFR-004), and whole-model
    ``WPMetadata`` validation would refuse status writes for defects unrelated
    to dependencies. The value is normalised with the same legacy coercion
    ``WPMetadata`` applies (:func:`wp_metadata.coerce_legacy_dependencies`), so
    the shells accept exactly the files the pre-flight sites accept (FR-014).

    Raises ``TransitionError`` when the frontmatter cannot be parsed, the
    ``dependencies`` value is one ``WPMetadata`` would also refuse, or MORE
    THAN ONE ``tasks/`` file matches ``wp_id`` (a rename leftover: the
    declarations are unresolvable, not absent -- distinct from the
    genuinely-absent case of zero matches, which still declares nothing).
    The shells do not let that raise escape: :func:`_resolve_dependency_readiness`
    maps it to an *unsatisfied* verdict, so only the guarded entry edges are
    refused (fail-closed where the guard has an opinion, ``force`` bypassable)
    and every other edge is unaffected.
    """
    planning_feature_dir = _primary_planning_dir(planning_feature_dir, owned=owned)
    matches = _match_wp_files(planning_feature_dir, wp_id)
    if len(matches) > 1:
        names = ", ".join(sorted(path.name for path in matches))
        logger.warning(
            "Multiple work package files matched %s in %s; dependency declarations are ambiguous",
            wp_id,
            planning_feature_dir,
        )
        raise TransitionError(
            f"Cannot resolve the declared dependencies of {wp_id}: ambiguous match ({len(matches)} files in {planning_feature_dir / 'tasks'}: {names})"
        )
    if not matches:
        return ()
    wp_file = matches[0]
    if non_regular(matches):
        logger.warning("Work package file %s for %s is not a regular file; dependency declarations are unresolvable", wp_file, wp_id)
        raise TransitionError(f"Cannot resolve the declared dependencies of {wp_id}: {wp_file.name} is not a regular file")
    try:
        frontmatter, _body = read_frontmatter(wp_file)
    except FrontmatterError as exc:
        raise TransitionError(f"Cannot resolve the declared dependencies of {wp_id}: {wp_file} is unreadable ({exc})") from exc
    return _coerce_declared_dependencies(frontmatter.get("dependencies"), wp_id=wp_id, wp_file=wp_file)


def _coerce_declared_dependencies(raw: object, *, wp_id: str, wp_file: Path) -> tuple[str, ...]:
    """Normalize a frontmatter ``dependencies`` value to a tuple of WP ids (pure).

    Legacy string forms (``"[]"``, ``"WP01, WP02"``, bare ``"WP01"``) go
    through ``WPMetadata``'s own coercion first; only a value that
    ``WPMetadata`` would also reject stays fail-closed.
    """
    if raw is None:
        return ()
    coerced = coerce_legacy_dependencies(raw)
    if isinstance(coerced, list) and all(isinstance(dep, str) for dep in coerced):
        return tuple(dep.strip() for dep in coerced if dep.strip())
    raise TransitionError(f"Cannot resolve the declared dependencies of {wp_id}: {wp_file} declares a malformed `dependencies` value ({raw!r})")


def _resolve_dependency_readiness(
    planning_feature_dir: Path,
    wp_id: str,
    snapshot: StatusSnapshot,
    *,
    owned: OwnedCheckout | None = None,
) -> DependencyReadiness:
    """The shells' dependency verdict (FR-013): declared deps x reduced write surface.

    Called INSIDE the lock/transaction with the snapshot the shell already
    reduced for ``from_lane``, so the verdict reflects the post-lock state of
    the write surface (never the pre-lock TOCTOU the guard exists to close)
    and costs no additional log read. Always returns a verdict -- a WP with no
    declared dependencies is *satisfied*, not ``None`` (C-004 reserves ``None``
    for direct guard-level callers).

    A WP file whose declared dependencies cannot be resolved (unparseable
    frontmatter, or a ``dependencies`` value ``WPMetadata`` would also refuse)
    yields an *unsatisfied* verdict rather than an error: the guard then
    refuses only ``planned -> claimed`` / ``claimed -> in_progress``, ``force``
    + actor + reason still overrides, and ``-> blocked``, ``-> canceled`` and
    the review edges are never affected by a corrupt planning artifact.

    ``owned``: the validated owned-checkout fact, when the caller holds one --
    declared dependencies are then read from ``owned.mission_dir`` (P), never
    re-anchored to the repository root. ``None`` keeps the legacy behaviour.
    """
    # The verdict helpers live in a sibling module that a narrow mypy check
    # does not follow (``specify_cli.*`` skip), so bind each verdict to the
    # declared type before returning it.
    readiness: DependencyReadiness
    try:
        declared = _declared_dependencies(planning_feature_dir, wp_id, owned=owned)
    except TransitionError as exc:
        logger.warning("Dependency readiness of %s is unresolvable; refusing the guarded entry edges: %s", wp_id, exc)
        readiness = unresolvable_readiness(wp_id, str(exc))
        return readiness
    readiness = readiness_from_snapshot(snapshot, wp_id, declared)
    return readiness


def resolve_work_package_lifecycle(planning_feature_dir: Path, *, owned: OwnedCheckout | None = None) -> RecordedLifecycle:
    """The lifecycle this Mission's moves are decided by, read beside the dependency verdict (FR-003).

    Read from the Mission's recorded definition on the PRIMARY planning surface
    (:func:`_primary_planning_dir`): its recorded lifecycle. A record that cannot be read,
    no longer matches its fingerprint, or was never made refuses the move
    (``TransitionError``): what the Mission was created to run cannot be established, so
    no move is decided from it. A Mission without Work Packages raises
    ``MissionHasNoWorkPackagesError`` (FR-005), which its doors refuse by name first.
    """
    from runtime.next.lifecycle_definition import recorded_work_package_lifecycle  # noqa: PLC0415 -- the runtime package loads this one
    from runtime.next.mission_definition import MissionDefinitionError  # noqa: PLC0415

    try:
        lifecycle: RecordedLifecycle = recorded_work_package_lifecycle(_primary_planning_dir(planning_feature_dir, owned=owned))
    except MissionDefinitionError as exc:
        raise TransitionError(f"[{exc.error_code}] Cannot decide the move: the Mission's recorded definition cannot be read ({exc})") from exc
    return lifecycle


def _decide_before_the_lock(
    requests: Sequence[TransitionRequest],
    *,
    read_dir: Path,
    owned: OwnedCheckout | None = None,
    held: Callable[[], str] | None = None,
    repo_root: Path | None = None,
) -> tuple[tuple[authority.AuthorityDecision, ...], AssetGuardVerdicts | None]:
    """What a door decides before it acquires its lock: the authority of the moves first, then their asset guards.

    Both are decided from one read of the Mission's recorded definition. The shell reads
    the definition again under its lock (:func:`resolve_work_package_lifecycle`): that read
    decides the move, and refuses a record that cannot be read or no longer matches its
    fingerprint, so a record that cannot be read here is ``None``, never a refusal.
    """
    mission_dir = _primary_planning_dir(read_dir, owned=owned)
    definition = _recorded_definition_or_none(mission_dir)
    decisions = _decide_authority(
        requests,
        lifecycle=definition.lifecycle if definition is not None else None,
        read_dir=read_dir,
        held=held,
        repo_root=repo_root,
    )
    verdicts = _asset_guard_verdicts(requests, definition=definition, mission_dir=mission_dir, read_dir=read_dir, owned=owned, held=held)
    return decisions, verdicts


def _asset_guard_verdicts(
    requests: Sequence[TransitionRequest],
    *,
    definition: MissionDefinition | None,
    mission_dir: Path,
    read_dir: Path,
    owned: OwnedCheckout | None = None,
    held: Callable[[], str] | None = None,
) -> AssetGuardVerdicts | None:
    """Run the asset guards of the edges *requests* take, BEFORE the shell acquires its lock (FR-006, research R-5).

    A slow guard therefore holds no lock. The edges chain from the state the Work
    Package holds now, read from the door's own status surface without the lock;
    the shell's in-lock decision re-checks that state and refuses the move
    (``GUARD_STATE_MOVED``) when it moved meanwhile: no guard is re-run and nothing is
    retried. Forced members run nothing (force bypasses guards, as it always has).

    *definition* is the Mission's recorded definition, read from *mission_dir*. *read_dir*
    is the Mission directory the door already resolved (the guard resolves no surface of
    its own). ``held`` reads the state the Work Package holds now from the
    door's own status surface (a transactional door's coordination branch); without it
    *read_dir* is read.

    Returns ``None`` (nothing run) when the Mission's recorded lifecycle names no asset
    guard, or when what is needed cannot be read here: the in-lock read refuses an
    unreadable record by name, and an asset-guarded edge decided without verdicts is
    refused as unavailable.
    """
    first = requests[0] if requests else None
    if first is None or first.wp_id is None:
        return None
    lifecycle = definition.lifecycle if definition is not None else None
    if lifecycle is None or not any(guard.asset is not None for guard in lifecycle.guards.values()):
        return None
    wp_id = first.wp_id
    held_now = held if held is not None else lambda: str(_derive_from_lane(read_dir, wp_id))
    try:
        source = held_now()
    except _store.StoreError:
        return None
    from .guards import GuardInputs, TransitionEdge, asset_verdicts_for_edges  # noqa: PLC0415 -- evaluation imports the runtime package
    from .transitions import resolve_lane_alias  # noqa: PLC0415

    edges: list[TransitionEdge] = []
    for request in requests:
        target = resolve_lane_alias(str(request.to_lane))
        if target != source and not request.force:
            edges.append(TransitionEdge(source=source, target=target))
        source = target
    if not edges:
        return None
    repo_root = _repo_root_for_lane_head(read_dir, first.repo_root)
    inputs = GuardInputs(
        edge=edges[0],
        wp_id=first.wp_id,
        repo_root=repo_root,
        mission_directory=mission_dir,
        workspace=_resolved_workspace(repo_root, first, owned),
        definition=definition,
    )
    return asset_verdicts_for_edges(edges, inputs)


def _decide_authority(
    requests: Sequence[TransitionRequest],
    *,
    lifecycle: RecordedLifecycle | None,
    read_dir: Path,
    held: Callable[[], str] | None = None,
    repo_root: Path | None = None,
) -> tuple[authority.AuthorityDecision, ...]:
    """Decide the authority the requested moves require, BEFORE the shell acquires its lock (FR-017).

    Two kinds apply (ADR-0097 decisions 1 and 2): the role of the step the operation acts
    for (``authority.acting_for_step``), decided once, with its first move, and the
    ``authority`` each requested edge of the Mission's recorded lifecycle declares. Forced
    members are decided too: ``force`` bridges guards, not authority (decision 5). Edges
    that declare none are untouched, whatever the source's state. A refusal
    (``AUTHORITY_NOT_HELD``) raises ``TransitionError`` and nothing is written or noted.

    *read_dir* is the Mission directory the door already resolved, and *repo_root* its
    repository root when it resolved one (the decision resolves no surface of its own; the
    root is looked up only when a requirement applies). ``held`` reads the state the Work
    Package holds now from the door's own status surface (a transactional door's
    coordination branch); without it *read_dir* is read.

    Returns the admitted decisions; the door hands them to ``authority.settle_step`` once
    its move is written, which notes them for the command's output
    (``authority.collect_decisions``) and marks the step's role decided.
    """
    first = requests[0] if requests else None
    if first is None or first.wp_id is None or first.actor is None:
        return ()
    step = authority.pending_step_requirement()
    wp_id = first.wp_id
    held_now = held if held is not None else lambda: str(_derive_from_lane(read_dir, wp_id))
    requirements = ([step] if step is not None else []) + _edge_authority_requirements(requests, lifecycle, held_now)
    if not requirements:
        return ()
    project_root = repo_root or _repo_root_for_lane_head(read_dir, first.repo_root) or read_dir
    try:
        return authority.decide_all(requirements, first.actor, project_root)
    except authority.AuthorityNotHeld as refusal:
        raise TransitionError(str(refusal)) from refusal


def _edge_authority_requirements(
    requests: Sequence[TransitionRequest], lifecycle: RecordedLifecycle | None, held: Callable[[], str]
) -> list[authority.AuthorityRequirement]:
    """The ``authority`` each requested edge declares, the edges chained from the state ``held`` reads."""
    if lifecycle is None or not any(edge.authority for edge in lifecycle.edges.values()):
        return []
    try:
        source = held()
    except _store.StoreError:
        return []
    from .transitions import resolve_lane_alias  # noqa: PLC0415

    requirements: list[authority.AuthorityRequirement] = []
    for request in requests:
        target = resolve_lane_alias(str(request.to_lane))
        edge = lifecycle.edges.get((source, target))
        if edge is not None and edge.authority:
            requirements.append(authority.AuthorityRequirement(edge.authority, "edge", f"{source} -> {target}"))
        source = target
    return requirements


def _recorded_definition_or_none(mission_dir: Path) -> MissionDefinition | None:
    """The Mission's recorded definition; ``None`` when it records none or cannot be read here (the in-lock read refuses that by name)."""
    from runtime.next.mission_definition import MissionDefinitionError, frozen_definition  # noqa: PLC0415

    try:
        definition: MissionDefinition | None = frozen_definition(mission_dir)
    except (MissionDefinitionError, OSError):
        return None
    return definition


def _perform_edge_actions(
    members: Sequence[tuple[TransitionRequest, StatusEvent]],
    *,
    lifecycle: RecordedLifecycle,
    read_dir: Path,
    owned: OwnedCheckout | None = None,
) -> list[StatusEvent]:
    """Perform the ``on_transition`` actions of the edges *members* take; their events with the outcomes recorded.

    Called once the moves are validated and their guards passed, before anything is
    written (Operator ruling, 28 Dec 2026): first every member's actions are checked to
    be executable, so a refusal leaves the world untouched; then they run in order,
    member by member. A failed action raises ``TransitionActionRefused`` carrying every
    outcome so far, and nothing is written. Members whose edge declares no action are
    returned unchanged (``transition_action_executor``).
    """
    from .transition_action_executor import ActionContext, ActionOutcome, actions_on, check_executable, perform, with_outcomes  # noqa: PLC0415

    planned = [(request, event, actions_on(lifecycle, str(event.from_lane), str(event.to_lane))) for request, event in members]
    if not any(actions for _request, _event, actions in planned):
        return [event for _request, event, _actions in planned]
    mission_dir = _primary_planning_dir(read_dir, owned=owned)
    needs_definition = any(action.kind == "run" for _request, _event, actions in planned for action in actions)
    definition = _recorded_definition_or_none(mission_dir) if needs_definition else None
    contexts = []
    for request, event, actions in planned:
        edge = lifecycle.edges.get((str(event.from_lane), str(event.to_lane)))
        repo_root = _repo_root_for_lane_head(read_dir, request.repo_root)
        context = ActionContext(
            wp_id=event.wp_id,
            source=str(event.from_lane),
            target=str(event.to_lane),
            event=edge.event if edge is not None else None,
            lifecycle_id=lifecycle.id,
            definition=definition,
            repo_root=repo_root,
            mission_directory=mission_dir,
            workspace=_resolved_workspace(repo_root, request, owned) if actions else None,
            incorporation=request.incorporation,
        )
        check_executable(actions, context)
        contexts.append(context)
    performed: list[StatusEvent] = []
    ran: list[ActionOutcome] = []
    for (_request, event, actions), context in zip(planned, contexts, strict=True):
        outcomes = perform(actions, context, earlier=ran) if actions else ()
        ran.extend(outcomes)
        performed.append(dataclasses.replace(event, policy_metadata=with_outcomes(event.policy_metadata, outcomes)) if outcomes else event)
    return performed


def _note_unrecorded(error: BaseException, events: Sequence[StatusEvent]) -> None:
    """Name, on an error raised while recording *events*, the transition actions they ran (``note_unrecorded``)."""
    from .transition_action_executor import note_unrecorded  # noqa: PLC0415

    note_unrecorded(error, events)


@contextlib.contextmanager
def _actions_until_recorded() -> Iterator[list[StatusEvent]]:
    """Collect the built rows whose actions ran; an error raised before they are recorded names those actions.

    For a door whose record is committed when its transaction closes: enter it outside the
    transaction, and append the rows :func:`_perform_edge_actions` returns.
    """
    performed: list[StatusEvent] = []
    try:
        yield performed
    except BaseException as exc:
        _note_unrecorded(exc, performed)
        raise


def _resolved_workspace(repo_root: Path | None, request: TransitionRequest, owned: OwnedCheckout | None) -> Path | None:
    """The Work Package's resolved workspace when one exists (the guard/1 ``workspace`` fact); ``None`` otherwise.

    Read through the one resolver (``resolve_workspace_for_wp``, read-only), never
    reconstructed. A workspace that cannot be resolved is left out of the parameters.
    """
    mission_slug = request.mission_slug or request._legacy_mission_slug
    if repo_root is None or mission_slug is None or request.wp_id is None:
        return None
    from specify_cli.workspace.context import resolve_workspace_for_wp  # noqa: PLC0415

    try:
        resolved = resolve_workspace_for_wp(repo_root, mission_slug, request.wp_id, owned=owned)
    except Exception:  # noqa: BLE001 -- an optional fact: any resolver refusal leaves it out, as the contract asks
        logger.debug("no workspace resolved for %s/%s; the guard gets no workspace", mission_slug, request.wp_id, exc_info=True)
        return None
    path: Path = resolved.worktree_path
    return path if path.exists() else None


def _build_done_evidence(evidence: dict[str, Any]) -> DoneEvidence:
    """Build a DoneEvidence dataclass from a raw dict.

    Raises TransitionError if the evidence dict is missing required
    fields (review.reviewer, review.verdict, review.reference).
    """
    review_data = evidence.get("review")
    if not isinstance(review_data, dict):
        raise TransitionError("Moving to done requires evidence with review.reviewer review.verdict, and review.reference")
    reviewer = review_data.get("reviewer")
    verdict = review_data.get("verdict")
    reference = review_data.get("reference")
    if not reviewer or not verdict or not reference or not str(reference).strip():
        raise TransitionError("Moving to done requires evidence with review.reviewer review.verdict, and review.reference")

    review_approval = ReviewApproval(
        reviewer=reviewer,
        verdict=verdict,
        reference=str(reference),
    )

    repos = [RepoEvidence(**r) for r in evidence.get("repos", [])]
    verification = [VerificationResult(**v) for v in evidence.get("verification", [])]

    return DoneEvidence(
        review=review_approval,
        repos=repos,
        verification=verification,
    )


def _infer_subtasks_complete(
    feature_dir: Path,
    wp_id: str,
    *,
    status_dir: Path | None = None,
    event_stream: EventStream | None = None,
) -> bool:
    """Infer subtask completion for a WP from the frontmatter-roster model.

    Mirrors the CLI door (``tasks_shared._check_unchecked_subtasks``) exactly
    (#2816 IC-10 / FR-016 / SC-010). The subtask **roster** (which task ids
    belong to ``wp_id``) is the authored ``subtasks:`` frontmatter list — static
    design intent — sourced via
    :func:`core.subtask_rows.authored_subtask_roster`, NOT ``tasks.md`` checkbox
    rows. **Completion** is resolved solely from the event-sourced reduced
    snapshot's ``subtasks`` slot via
    :func:`core.subtask_rows.unchecked_subtask_ids_from_snapshot`.

    ``feature_dir`` is the PRIMARY planning surface that owns the authored WP
    roster. ``status_dir`` is the topology-aware STATUS surface that owns the
    event log; flat missions default it to ``feature_dir``. Keeping these legs
    separate prevents coordination missions from reading completion out of the
    primary planning checkout.

    Fail-closed and symmetric with the CLI door: an empty authored roster is
    "nothing to block on" -> complete; a WP with an authored roster but an
    absent/silent snapshot slot has every roster id reported incomplete ->
    blocks. The ``tasks.md`` checkbox proxy is retired — a raw checkbox edit
    without ``mark-status`` no longer moves the gate (the D-13 incoherence is
    closed).
    """
    from specify_cli.core.subtask_rows import (  # noqa: PLC0415
        authored_subtask_roster,
        unchecked_subtask_ids_from_event_stream,
        unchecked_subtask_ids_from_snapshot,
    )

    roster = authored_subtask_roster(feature_dir, wp_id)
    if not roster:
        return True
    if event_stream is not None:
        return not unchecked_subtask_ids_from_event_stream(event_stream, wp_id, roster)
    return not unchecked_subtask_ids_from_snapshot(
        status_dir or feature_dir,
        wp_id,
        roster,
    )


def _wp_status_events(feature_dir: Path, wp_id: str) -> list[StatusEvent]:
    """*wp_id*'s status transitions on *feature_dir*'s log, in append order (``review-independent``'s history).

    A guard input reader: deleted by PR4 (Events write service), which serves the ordered history.
    """
    return [event for event in _store.read_events(feature_dir) if event.wp_id == wp_id]


@dataclass(frozen=True)
class DoneMoveEvidence:
    """The ``implementation-ready`` evidence of one approved work package: ``code`` is ``None`` when the guard would pass it.

    ``landed_on_attestation`` marks one already recorded ``done`` on a lost-window attestation (a re-run names it again).
    """

    code: str | None
    detail: str
    landed_on_attestation: bool = False


def _infer_owned_change(
    *,
    feature_dir: Path,
    mission_slug: str,
    wp_id: str,
    repo_root: Path | None,
    owned: OwnedCheckout | None = None,
    attestation: str | None = None,
) -> OwnedChangeEvidence:
    """Whether *wp_id*'s work window holds a change to its ``owned_files`` (``implementation-ready``, FR-024/FR-025).

    The decision is ``consolidation.wp_evidence.guard_evidence`` over the recorded work
    window, on every topology and for an owned checkout too (with its validated fact). A task
    file that authors ``owned_files: []`` declares that the work package owes no implementation,
    so the evidence passes with no change (Operator ruling, 28 Dec 2026); an omitted key declares
    nothing and is judged on the window like any other. It never falls back to the incumbent "any
    prior event" reading: no repository root, unreadable ownership, an unrecorded window or one
    that cannot be read is an indeterminate code, which the guard's ``on_indeterminate`` decides.
    *attestation* is the landing move's own attestation marker: ``consolidate --attest-lost-window``
    lifts a window that cannot be determined (Operator ruling, 29 Dec 2026).
    A guard input reader: deleted by PR4 (Events write service), which serves the guard's facts.
    """
    from specify_cli.consolidation import wp_evidence  # noqa: PLC0415 -- consolidation imports the status package

    from .guards.context import OwnedChangeEvidence  # noqa: PLC0415

    root = _repo_root_for_lane_head(feature_dir, repo_root)
    if root is None:
        return OwnedChangeEvidence(wp_evidence.EVIDENCE_WINDOW_UNCOMPUTABLE, f"{wp_id} has no work window: the repository root cannot be resolved")

    def events() -> list[StatusEvent] | None:
        try:
            return list(_store.read_events(feature_dir))
        except (_store.StoreError, OSError):
            return None

    code, detail = wp_evidence.guard_evidence(
        root,
        mission_slug,
        _primary_planning_dir(feature_dir, owned=owned),
        wp_id,
        events,
        owned=owned,
        lost_window_attested=attestation == wp_evidence.LOST_WINDOW,
    )
    return OwnedChangeEvidence(code, detail)


def done_move_evidence(repo_root: Path, mission_slug: str, planning_feature_dir: Path, wp_ids: Iterable[str]) -> dict[str, DoneMoveEvidence]:
    """What ``implementation-ready`` would read for each approved work package of *wp_ids* at ``approved -> done``, the move ``consolidate`` records.

    Empty when the Mission's recorded lifecycle does not name the guard on that edge. Read-only: the
    same evidence function as the move itself, over the Mission's status log.

    Raises :class:`TransitionError` when the recorded definition cannot be read; an unreadable status
    surface raises its reader's own error.
    """
    from specify_cli.consolidation import wp_evidence  # noqa: PLC0415 -- consolidation imports the status package

    from .read_surface import read_status_events, resolve_status_read  # noqa: PLC0415
    from .reducer import reduce  # noqa: PLC0415
    from .transitions import edge_guarded_by  # noqa: PLC0415

    if not edge_guarded_by(resolve_work_package_lifecycle(planning_feature_dir), Lane.APPROVED, Lane.DONE, "implementation-ready"):
        return {}
    events = read_status_events(resolve_status_read(repo_root, mission_slug))
    work_packages = reduce(events).work_packages
    found: dict[str, DoneMoveEvidence] = {}
    for wp_id in wp_ids:
        lane = str((work_packages.get(wp_id) or {}).get("lane", ""))
        if lane == Lane.DONE:
            landing = next(event for event in reversed(events) if event.wp_id == wp_id)
            if wp_evidence.is_lost_window_attestation(landing.policy_metadata):
                found[wp_id] = DoneMoveEvidence(None, f"{wp_id} is recorded done on the operator's attestation", landed_on_attestation=True)
        if lane != Lane.APPROVED:
            continue
        code, detail = wp_evidence.guard_evidence(repo_root, mission_slug, planning_feature_dir, wp_id, lambda: events)
        found[wp_id] = DoneMoveEvidence(code, detail)
    return found


def _infer_implementation_evidence(feature_dir: Path, wp_id: str) -> bool:
    """Infer implementation evidence from prior canonical events for this WP."""
    return _infer_implementation_evidence_from_event_stream(_store.read_event_stream(feature_dir), wp_id)


def _infer_implementation_evidence_from_event_stream(event_stream: EventStream, wp_id: str) -> bool:
    """Infer implementation evidence from an already-resolved canonical stream."""
    return any(event.wp_id == wp_id for event in event_stream.transitions)


def _match_wp_files(feature_dir: Path, wp_id: str) -> list[Path]:
    """Every ``tasks/`` markdown file whose name matches *wp_id* (pure, no logging).

    Delegates to :func:`specify_cli.core.wp_task_files.match_wp_task_files`:
    the match is case-insensitive (``wp02-old.md`` matches ``WP02``) and
    non-regular entries are returned too, so each caller decides what one
    means. Zero matches means genuinely no WP file (case (a)); more than one means
    the canonical file is ambiguous, e.g. a rename leftover such as
    ``WP03.md`` alongside a surviving ``WP03-run-state.md`` (case (b)). The
    dependency-guard read in :func:`_declared_dependencies` must not collapse the two,
    since case (b) means the declarations are unresolvable, not absent.
    """
    return match_wp_task_files(feature_dir, wp_id)


def _legacy_alias_collapses_to_current_lane(
    raw_lane: str,
    resolved_lane: str,
    from_lane: str,
) -> bool:
    """Return True when a legacy alias resolves to the WP's current lane.

    ``in_review`` used to exist as a separate waypoint before the canonical
    model collapsed review work into ``for_review``. Treating this as a no-op
    preserves compatibility without writing illegal self-transitions.
    """
    normalized = raw_lane.strip().lower()
    return normalized != resolved_lane and resolved_lane == from_lane


def _feature_status_lock_root(feature_dir: Path, repo_root: Path | None) -> Path:
    """Resolve the repo root used for per-feature status locking.

    Thin shim — delegates to the single shared implementation in
    :func:`specify_cli.workspace.root_resolver.resolve_status_lock_root`
    (WP02 / SC-002 consolidation).
    """
    from specify_cli.workspace.root_resolver import resolve_status_lock_root

    # Local annotation re-narrows the cross-module (``Any``) result to ``Path``.
    lock_root: Path = resolve_status_lock_root(feature_dir, repo_root)
    return lock_root


def _flat_subtasks_dir_resolver(
    feature_dir: Path,
    repo_root: Path | None,
    mission_slug: str,
    *,
    # review cycle 2 HIGH-1: typed ``object`` rather than ``OwnedCheckout`` --
    # the value is dropped by design (D-1) and never read, so importing
    # ``mission_runtime`` here just to spell its concrete type is unnecessary
    # coupling. Importing it (even under TYPE_CHECKING) triggered a
    # mypy --strict --explicit-package-bases no-redef on the ``_store``/
    # ``_reducer`` aliases a few lines above once the reviewer's full
    # 54-file caller-set invocation exposed the cycle the WP-file-only
    # invocation missed.
    owned: object | None = None,  # noqa: ARG001 -- deliberately dropped; see D-1 in design-notes/WP02-pipeline.md
) -> Path:
    """The flat shell's subtask-gate resolver: today's observable behaviour.

    Before the pipeline promotion the flat/primary shells never passed an
    owned-checkout argument to ``resolve_subtasks_gate_dir`` while the
    transactional ``_prepare_event`` did. The pipeline threads the ``owned``
    fact; this adapter preserves the flat shell's behaviour verbatim (D-1 in
    ``design-notes/WP02-pipeline.md``) until WP06 adjudicates the parity --
    the flat shell still never threads it to the subtasks-gate resolver.
    """
    from specify_cli.missions._read_path_resolver import resolve_subtasks_gate_dir  # noqa: PLC0415

    resolved: Path = resolve_subtasks_gate_dir(feature_dir, repo_root, mission_slug)
    return resolved


def _repo_root_for_lane_head(feature_dir: Path, repo_root: Path | None) -> Path | None:
    """Resolve the canonical repo root the lane-head probe should run against (FR-001).

    Prefers an explicit *repo_root* (the request's own, when the caller
    supplied one); otherwise resolves it from *feature_dir* the same way
    ``_declared_dependencies`` already does at :func:`resolve_canonical_root`
    (line ~349) -- function-local import so this stays off the status
    package's cold-import path. ``None`` on ``WorkspaceRootNotFound`` (the
    probe itself treats a missing repo root as "no stamp", never a raise).
    """
    if repo_root is not None:
        return repo_root
    from specify_cli.workspace.root_resolver import WorkspaceRootNotFound, resolve_canonical_root  # noqa: PLC0415

    try:
        canonical: Path = resolve_canonical_root(feature_dir)
    except WorkspaceRootNotFound:
        return None
    return canonical


def _has_legacy_overrides(legacy: dict[str, Any]) -> bool:
    """True when any legacy positional/keyword transition argument was supplied."""
    if any(value is not None for key, value in legacy.items() if key not in ("force", "execution_mode")):
        return True
    return bool(legacy["force"]) or legacy["execution_mode"] != "worktree"


def _coerce_transition_request(
    feature_dir: TransitionRequest | Path | None,
    legacy: dict[str, Any],
) -> TransitionRequest:
    """Normalise the two call shapes of ``emit_status_transition`` to one request.

    A ``TransitionRequest`` in the first position is used as-is (mixing it
    with legacy arguments is a ``TypeError``); otherwise the legacy arguments
    are packed into a fresh request. ``legacy`` keys are ``TransitionRequest``
    field names.
    """
    if isinstance(feature_dir, TransitionRequest):
        if _has_legacy_overrides(legacy):
            raise TypeError("emit_status_transition accepts either a TransitionRequest or legacy transition arguments, not both")
        return feature_dir
    return TransitionRequest(feature_dir=feature_dir, **legacy)


def _collapse_alias_in_place(
    request: TransitionRequest,
    *,
    mission_slug: str,
    mission_id: str | None,
    from_lane: str,
    resolved_lane: str,
) -> StatusEvent:
    """Alias-collapse no-op arm of the flat shell: nothing appended.

    Returns the same unpersisted synthetic ``StatusEvent`` the shell always
    returned for this arm (``evidence=None``), so callers see a lane-shaped
    result without a duplicate self-transition on the log.
    """
    wp_id = request.wp_id
    if wp_id is None or request.actor is None:  # guarded by the pipeline; keeps the type invariant explicit
        raise TypeError("emit_status_transition requires wp_id and actor")
    logger.info(
        "Collapsing legacy alias %s to existing lane %s for %s/%s",
        request.to_lane,
        resolved_lane,
        mission_slug,
        wp_id,
    )
    return build_status_event(
        mission_slug=mission_slug,
        wp_id=wp_id,
        from_lane=from_lane,
        to_lane=resolved_lane,
        actor=request.actor,
        mission_id=mission_id,
        force=request.force,
        execution_mode=request.execution_mode,
        reason=request.reason,
        reason_source=request.reason_source,
        review_ref=request.review_ref,
        evidence=None,
        review_result=request.review_result,
        policy_metadata=request.policy_metadata,
    )


def _record_work_package_transition(feature_dir: Path, rows: list[StatusEvent | InnerStateChanged]) -> None:
    """Hand one durability unit of the flat shells to the EventBridge port (#6603).

    The flat and batch doors build the unit; the port's adapter persists it
    (ADR 2026-10-14-1 D-2). With none bound, the local file adapter writes it
    through ``store.append_event_stream_atomic_verified``, as these doors did
    before. Imported here because ``specify_cli.events`` sits above this module.
    """
    from runtime.next.event_bridge import WorkPackageTransition
    from specify_cli.events.event_bridge import work_package_transition_port

    work_package_transition_port().record_work_package_transition(WorkPackageTransition(write_location=feature_dir, rows=tuple(rows)))


def _persist_prepared(feature_dir: Path, prepared: PreparedTransition, event: StatusEvent) -> None:
    """Step 5 of the flat shell: atomic append -> materialize.

    Runs under the shell's ``feature_status_lock``. The transition and its
    claim annotation are persisted as one unit: a resolved binding must never
    lag behind the claim it describes.

    WP03/FR-008/contract-G1: when ``event.review_result`` is set (any
    outbound-from-``in_review`` transition), THIS append is the single
    authoritative durability write for the recorded verdict -- see the module
    docstring. Reused unconditionally for every transition (C-001); no
    second, bespoke persistence path exists for verdicts.
    """
    annotation = prepared.annotation
    _record_work_package_transition(feature_dir, [event, *([annotation] if annotation is not None else [])])
    try:
        _reducer.materialize(feature_dir)
    except Exception:
        logger.warning(
            "Materialization failed after event %s was persisted; run 'status materialize' to recover",
            event.event_id,
        )


def emit_status_transition(  # NOSONAR — central orchestration hub; 15 of 20 params are optional with stable defaults; refactor tracked separately
    feature_dir: TransitionRequest | Path | None = None,
    _legacy_mission_slug: str | None = None,
    wp_id: str | None = None,
    to_lane: str | None = None,
    actor: ActorField | None = None,
    *,
    mission_dir: Path | None = None,
    mission_slug: str | None = None,
    force: bool = False,
    reason: str | None = None,
    reason_source: str | None = None,
    evidence: dict[str, Any] | None = None,
    review_ref: str | None = None,
    workspace_context: str | None = None,
    subtasks_complete: bool | None = None,
    implementation_evidence_present: bool | None = None,
    execution_mode: str = "worktree",
    repo_root: Path | None = None,
    policy_metadata: dict[str, Any] | None = None,
    review_result: Any = None,
    fan_out: bool = True,
) -> StatusEvent:
    """Flat/primary composition shell over :func:`prepare_transition`.

    Performs the whole write path for a flat / ``SINGLE_BRANCH`` / ``LANES``
    mission (contract ``emit-pipeline.md`` §2, flat column): acquire the
    mission status lock, derive ``from_lane`` once, run the status-owned
    pipeline, persist atomically, materialize, release, then fan out.
    Validation and event construction live in the pipeline -- this shell
    never calls ``validate_transition`` itself (P-2).

    Validation failures raise TransitionError BEFORE any data is
    persisted. Fan-out failures never block canonical persistence.

    Args:
        feature_dir: Path to the kitty-specs mission directory, or a
            ``TransitionRequest`` for the request-object call path.
        mission_slug: Mission identifier (e.g. "034-mission-name").
        wp_id: Work package identifier (e.g. "WP01").
        to_lane: Target lane (canonical or alias).
        actor: Identity of the actor performing the transition.
        force: If True, bypass guard conditions (requires actor + reason).
        reason: Reason for the transition (required for force and some guards).
        evidence: Evidence dict for done transitions.
        review_ref: Review feedback reference (required for for_review -> in_progress).
        workspace_context: Active workspace context identifier.
        subtasks_complete: Whether subtasks are complete for review handoff.
        implementation_evidence_present: Whether implementation evidence is present.
        execution_mode: "worktree" or "direct_repo".
        repo_root: Repository root for status fan-out (optional).
        policy_metadata: Policy metadata dict (optional).
        review_result: Structured ReviewResult for in_review -> * transitions (optional).
        fan_out: When False, step 7 (status + resolved-binding fan-out) is
            skipped and the persisted event is returned as-is. The coord
            fallback arm uses this to fan out only after its commit succeeds
            (FR-008 / SC-002); the default preserves immediate fan-out.

    Returns:
        The persisted StatusEvent.

    Raises:
        TransitionError: If the transition is invalid.
        specify_cli.status.store.StoreError: If the event log is corrupted.
    """
    request = _coerce_transition_request(
        feature_dir,
        {
            "_legacy_mission_slug": _legacy_mission_slug,
            "wp_id": wp_id,
            "to_lane": to_lane,
            "actor": actor,
            "mission_dir": mission_dir,
            "mission_slug": mission_slug,
            "force": force,
            "reason": reason,
            "reason_source": reason_source,
            "evidence": evidence,
            "review_ref": review_ref,
            "workspace_context": workspace_context,
            "subtasks_complete": subtasks_complete,
            "implementation_evidence_present": implementation_evidence_present,
            "execution_mode": execution_mode,
            "repo_root": repo_root,
            "policy_metadata": policy_metadata,
            "review_result": review_result,
        },
    )
    request_feature_dir = request.feature_dir or request.mission_dir
    request_mission_slug = request.mission_slug or request._legacy_mission_slug
    if request_feature_dir is None or request_mission_slug is None or request.wp_id is None or request.to_lane is None or request.actor is None:
        raise TypeError("emit_status_transition requires feature_dir/mission_dir, mission_slug, wp_id, to_lane, and actor")

    # WP03/T014/FR-013: route the feature_dir through the canonical-root
    # resolver. When the caller hands us a worktree-rooted path, this
    # rewrites it to the main repo's kitty-specs/<slug>/ so the event log
    # never lands in a stale worktree-local copy.
    canonical_feature_dir: Path = canonicalize_feature_dir(request_feature_dir)

    # Step 1: acquire. The lock is keyed on ``mission_lock_key`` (FR-004): colliding
    # slugs no longer over-serialize, and the primary and coordination directories of
    # one Mission take one lock file, the one ``BookkeepingTransaction`` takes.
    # Authority (FR-017) and then the asset guards (FR-006, research R-5) are decided here, before the lock; the pipeline re-checks the held state.
    decisions, asset_verdicts = _decide_before_the_lock([request], read_dir=canonical_feature_dir, owned=request.owned)
    lock_root = _feature_status_lock_root(canonical_feature_dir, request.repo_root)
    with feature_status_lock(lock_root, mission_lock_key(canonical_feature_dir, repo_root=lock_root)):
        # T023: mission_id (ULID) from meta.json is the canonical machine-facing
        # identity for new events; None for legacy/pre-3.1.1 missions.
        mission_id = _load_mission_id(canonical_feature_dir)

        # Step 2: reduce the write surface once (NFR-004: the only full-log
        # read); ``from_lane`` and the dependency verdict both come from it.
        snapshot = _reduce_write_surface(canonical_feature_dir)
        from_lane = _derive_from_lane(canonical_feature_dir, request.wp_id, snapshot=snapshot)

        # Step 3: the dependency verdict, in-lock, against the write surface
        # (FR-013). The declaration reader resolves PRIMARY WP prompts even
        # when this flat shell writes a coord fallback surface.
        readiness = _resolve_dependency_readiness(canonical_feature_dir, request.wp_id, snapshot, owned=request.owned)
        lifecycle = resolve_work_package_lifecycle(canonical_feature_dir, owned=request.owned)

        # Step 4: the status-owned pipeline (validate + build; pure).
        from .lane_head import read_lane_head  # noqa: PLC0415

        prepared = prepare_transition(
            request=request,
            feature_dir=canonical_feature_dir,
            mission_slug=request_mission_slug,
            mission_id=mission_id,
            from_lane=from_lane,
            lifecycle=lifecycle,
            readiness=readiness,
            resolve_subtasks_dir=_flat_subtasks_dir_resolver,
            lane_head_reader=read_lane_head,
            repo_root=_repo_root_for_lane_head(canonical_feature_dir, request.repo_root),
            asset_verdicts=asset_verdicts,
        )
        if prepared.event is None:
            return _collapse_alias_in_place(
                request,
                mission_slug=request_mission_slug,
                mission_id=mission_id,
                from_lane=from_lane,
                resolved_lane=prepared.resolved_lane,
            )

        # Step 5: the edge's actions, once its guards passed; a failure writes nothing.
        (event,) = _perform_edge_actions([(request, prepared.event)], lifecycle=lifecycle, read_dir=canonical_feature_dir)
        prepared = dataclasses.replace(prepared, event=event)

        # Step 6: persist -> materialize, still under the lock.
        try:
            _persist_prepared(canonical_feature_dir, prepared, event)
        except BaseException as exc:
            _note_unrecorded(exc, [event])
            raise
        authority.settle_step(decisions)

    # Step 7: fan-out after release (never blocks canonical persistence).
    if fan_out:
        _status_fan_out(
            event,
            request_mission_slug,
            request.repo_root,
            policy_metadata=request.policy_metadata,
        )
        if prepared.annotation is not None:
            _resolved_binding_fan_out(prepared.annotation, request_mission_slug, request.repo_root)

    return event


def _batch_request_identity(first: TransitionRequest) -> tuple[Path, str, str]:
    """Resolve the batch's shared (feature_dir, mission_slug, wp_id) from its first request."""
    feature_dir = first.feature_dir or first.mission_dir
    mission_slug = first.mission_slug or first._legacy_mission_slug
    wp_id = first.wp_id
    if feature_dir is None or mission_slug is None or wp_id is None:
        raise TypeError("emit_status_transition_batch requires feature_dir/mission_dir, mission_slug, and wp_id")
    return canonicalize_feature_dir(feature_dir), mission_slug, wp_id


def _check_batch_request_identity(
    request: TransitionRequest,
    *,
    feature_dir: Path,
    mission_slug: str,
    wp_id: str,
) -> None:
    """Refuse a batch member that is incomplete or targets another mission/WP.

    Runs BEFORE the lock is acquired: ``canonicalize_feature_dir`` consults
    the git worktree registry and no lock may be held across git (NFR-001).
    """
    request_feature_dir = request.feature_dir or request.mission_dir
    request_mission_slug = request.mission_slug or request._legacy_mission_slug
    if request_feature_dir is None or request_mission_slug is None or request.wp_id is None or request.to_lane is None or request.actor is None:
        raise TypeError("Each batch transition requires feature_dir/mission_dir, mission_slug, wp_id, to_lane, and actor")
    if canonicalize_feature_dir(request_feature_dir) != feature_dir or request_mission_slug != mission_slug or request.wp_id != wp_id:
        raise TypeError("emit_status_transition_batch only supports one feature/mission/wp per batch")


def _prepare_batch(
    requests: list[TransitionRequest],
    *,
    feature_dir: Path,
    mission_slug: str,
    mission_id: str | None,
    from_lane: str,
    lifecycle: RecordedLifecycle,
    readiness: DependencyReadiness,
    asset_verdicts: AssetGuardVerdicts | None = None,
) -> list[tuple[StatusEvent, PreparedTransition, TransitionRequest]]:
    """Run the pipeline per request, chaining ``from_lane`` in memory.

    ``from_lane`` advances from each prepared event's ``resolved_lane`` so the
    batch never re-reads the log (NFR-004). Alias-collapse members are skipped
    exactly as before the promotion (no event). Any refusal raises
    before the caller appends anything: the batch is all-or-nothing.

    ``readiness`` is the in-lock verdict for the batch's single WP. A batch
    only ever moves that one WP, and a WP's verdict depends on its
    *dependencies'* lanes, which the batch cannot change -- so the verdict
    resolved against the write surface at acquisition is the verdict for every
    member, including those reached through the accumulated in-memory state.

    Fail-closed on a missing workspace (#946): this door alone passes
    ``default_workspace_context=False``, so a member that omits
    ``workspace_context`` on ``claimed -> in_progress`` is refused by the
    pipeline's guard ("requires workspace context") instead of being handed a
    synthetic ``<execution_mode>:<root>``. WP02 of mission
    ``fsm-write-path-integrity-01M1TZV6`` dropped that skip for door parity
    (D-2); operator decision 2026-09-07 reinstated it (mission-review
    DRIFT-3). The rule lives in the pipeline as a policy knob, not here.
    """
    from .lane_head import read_lane_head  # noqa: PLC0415

    built: list[tuple[StatusEvent, PreparedTransition, TransitionRequest]] = []
    batch_started_at = now_utc()
    for request in requests:
        prepared = prepare_transition(
            request=request,
            feature_dir=feature_dir,
            mission_slug=mission_slug,
            mission_id=mission_id,
            from_lane=from_lane,
            lifecycle=lifecycle,
            readiness=readiness,
            at=(batch_started_at + timedelta(microseconds=len(built))).isoformat(),
            resolve_subtasks_dir=_flat_subtasks_dir_resolver,
            default_workspace_context=False,
            lane_head_reader=read_lane_head,
            repo_root=_repo_root_for_lane_head(feature_dir, request.repo_root),
            asset_verdicts=asset_verdicts,
        )
        if prepared.event is None:
            continue
        built.append((prepared.event, prepared, request))
        from_lane = prepared.resolved_lane
    return built


def emit_status_transition_batch(
    requests: list[TransitionRequest],
    *,
    fan_out: bool = True,
) -> list[StatusEvent]:
    """Validate and persist a same-WP transition sequence atomically.

    Composite operations such as implementation start have multiple legal lane
    edges but one user-visible lifecycle action. This is the batch variant of
    the flat/primary shell (contract ``emit-pipeline.md`` §2): ONE
    ``feature_status_lock`` acquisition (FR-018) covers the single from-lane
    derivation, every per-request :func:`prepare_transition`, the single
    atomic append, and the materialize; fan-out follows the
    release. The full sequence is validated before any write -- a refused
    member persists nothing. ``fan_out=False`` skips step 7 for
    the coord fallback arm (FR-008).
    """
    if not requests:
        return []

    feature_dir, mission_slug, wp_id = _batch_request_identity(requests[0])
    for request in requests:
        _check_batch_request_identity(request, feature_dir=feature_dir, mission_slug=mission_slug, wp_id=wp_id)

    # Authority (FR-017), then the asset guards (FR-006, research R-5), before the lock.
    decisions, asset_verdicts = _decide_before_the_lock(requests, read_dir=feature_dir, owned=requests[0].owned)
    lock_root = _feature_status_lock_root(feature_dir, requests[0].repo_root)
    with feature_status_lock(lock_root, mission_lock_key(feature_dir, repo_root=lock_root)):
        mission_id = _load_mission_id(feature_dir)
        # One reduce of the write surface (NFR-004) feeds both the batch's
        # starting ``from_lane`` and its in-lock dependency verdict (FR-013).
        snapshot = _reduce_write_surface(feature_dir)
        from_lane: str = str(_derive_from_lane(feature_dir, wp_id, snapshot=snapshot))
        readiness = _resolve_dependency_readiness(feature_dir, wp_id, snapshot, owned=requests[0].owned)
        lifecycle = resolve_work_package_lifecycle(feature_dir, owned=requests[0].owned)
        built = _prepare_batch(
            requests,
            feature_dir=feature_dir,
            mission_slug=mission_slug,
            mission_id=mission_id,
            from_lane=from_lane,
            lifecycle=lifecycle,
            readiness=readiness,
            asset_verdicts=asset_verdicts,
        )
        if not built:
            return []
        performed = _perform_edge_actions([(request, event) for event, _prepared, request in built], lifecycle=lifecycle, read_dir=feature_dir)
        built = [(event, dataclasses.replace(prepared, event=event), request) for event, (_old, prepared, request) in zip(performed, built, strict=True)]

        events = [event for event, _prepared, _request in built]
        annotations: list[InnerStateChanged] = [prepared.annotation for _event, prepared, _request in built if prepared.annotation is not None]
        try:
            _record_work_package_transition(feature_dir, [*events, *annotations])
        except BaseException as exc:
            _note_unrecorded(exc, events)
            raise
        authority.settle_step(decisions)

        try:
            _reducer.materialize(feature_dir)
        except Exception:
            logger.warning(
                "Materialization failed after batch ending in event %s was persisted; run 'status materialize' to recover",
                events[-1].event_id,
            )

    if fan_out:
        for event, _prepared, request in built:
            _status_fan_out(
                event,
                mission_slug,
                request.repo_root,
                policy_metadata=request.policy_metadata,
            )
        # #5181: paired with its own request (never the flattened `annotations`
        # list above) so each annotation's fan-out reads ITS OWN request's
        # repo_root, not some other request's in the same batch.
        for _event, prepared, request in built:
            if prepared.annotation is not None:
                _resolved_binding_fan_out(prepared.annotation, mission_slug, request.repo_root)

    return events


def emit_inner_state_changed(
    feature_dir: Path,
    wp_id: str,
    delta: WPInnerStateDelta,
    *,
    actor: ActorField,
    mission_slug: str,
    at: str | None = None,
    repo_root: Path | None = None,
    owned: OwnedCheckout | None = None,
) -> InnerStateChanged:
    """Persist a single off-axis ``InnerStateChanged`` annotation.

    This is the public emit API downstream WPs call to record runtime-state
    changes (``shell_pid``, subtask marks, notes, tracker refs, reassignment,
    review overrides) without traversing the FSM.

    Pipeline:
        1. Resolve the write target via ``canonicalize_feature_dir(feature_dir)``
           — never ``Path.cwd()`` (FR-012 / C-003 / #2647).
        2. Mint a real ULID and build the typed event via the sanctioned
           ``wp_state.annotate()`` non-transition seam (which refuses an empty
           delta and validates ``wp_id``).
        3. Persist through the durability-verified store append seam under the
           per-feature status lock, then best-effort materialize the snapshot.

    Args:
        feature_dir: kitty-specs feature directory (canonicalized here).
        wp_id: Target work-package id (e.g. ``"WP01"``).
        delta: Typed partial runtime-state payload. An empty delta is refused.
        actor: Identity of the actor causing the change (a string or the structured actor).
        mission_slug: Mission identifier used for resolved-binding fan-out.
        at: Optional ISO-8601 occurrence timestamp; defaults to now.
        repo_root: Optional repo root for status-lock resolution.
        owned: Validated ownership fact; retains its mission authority despite stale primary copies.

    Returns:
        The persisted :class:`InnerStateChanged`.

    Raises:
        ValueError: for a malformed ``wp_id`` or an empty delta.
        specify_cli.status.store.StoreError: if persistence/readback fails.
    """
    if owned is not None:
        if feature_dir.resolve() != owned.mission_dir.resolve() or mission_slug != owned.mission_slug:
            raise ValueError("Owned annotation must target its validated mission directory and slug")
        feature_dir = owned.mission_dir
        repo_root = owned.owned_root
    else:
        feature_dir = canonicalize_feature_dir(feature_dir)

    event = annotate(
        wp_id,
        delta,
        actor=actor,
        at=at or now_utc_iso(),
        event_id=_generate_ulid(),
    )

    lock_root = _feature_status_lock_root(feature_dir, repo_root)
    with feature_status_lock(lock_root, mission_lock_key(feature_dir, repo_root=lock_root)):
        _store.append_annotations_atomic_verified(feature_dir, [event])
        try:
            _reducer.materialize(feature_dir)
        except Exception:
            logger.warning(
                "Materialization failed after annotation %s was persisted; run 'status materialize' to recover",
                event.event_id,
            )

    # First-class resolved-binding bridge (FR-015 / IC-09, T049). Additive and
    # best-effort — runs AFTER the annotation is durably persisted + materialized,
    # so it can never alter local persistence or the reduced snapshot. A non-
    # binding annotation is a no-op; a binding annotation fans out when the events
    # package supports it, else logs an intentional skip (version-gated).
    _resolved_binding_fan_out(event, mission_slug, repo_root)

    return event


#: The resolved-binding delta slots (FR-013) that make an ``InnerStateChanged`` a
#: genuine binding change worth a ``WPResolvedBindingChanged`` fan-out. A delta
#: touching none of these (e.g. a ``shell_pid``/note/subtask annotation) is not a
#: binding change and never bridges.
_RESOLVED_BINDING_DELTA_FIELDS: tuple[str, ...] = (
    "role",
    "agent_profile",
    "agent_profile_version",
    "model",
    "provider",
)


def _resolved_binding_fan_out(event: InnerStateChanged, mission_slug: str, repo_root: Path | None = None) -> None:
    """Version-gated ``WPResolvedBindingChanged`` fan-out for a binding change.

    ``emit_inner_state_changed`` has no fan-out of its own; this adds the
    first-class resolved-binding bridge (for a transport owner to consume) additively.
    Only an annotation that actually carries a resolved binding fans out — a plain
    runtime annotation (``shell_pid``/note/subtask) is a no-op here.

    Gated on an import-time capability probe (:data:`_EVENTS_SUPPORTS_RESOLVED_BINDING`
    / :func:`_status_fan_out`): when the installed ``spec_kitty_events`` lacks
    ``WPResolvedBindingChanged`` the fan-out is a **logged, intentional skip**,
    never a swallowed ``ValidationError``, and canonical local state is untouched.
    The concrete payload model is built by a registered transport handler once 6.2.0
    ships; the status layer only feature-detects via the gate and hands off kwargs
    (the same handoff shape as :func:`_status_fan_out` — no local type definition).

    ``repo_root`` (#5181) is vestigial: it was the drain-gate input removed in
    #6164, :func:`fire_resolved_binding_fanout` absorbs and discards it, and it is
    never forwarded to handlers (they receive the caller's ``**kwargs`` only). It
    stays in the signature so the existing call sites and their tests keep one
    shape; it gates nothing.
    """
    delta = event.delta
    binding = {name: getattr(delta, name) for name in _RESOLVED_BINDING_DELTA_FIELDS}
    if all(value is None for value in binding.values()):
        return  # not a resolved-binding annotation — nothing to bridge

    if not _EVENTS_SUPPORTS_RESOLVED_BINDING:
        logger.info(
            "Skipping WPResolvedBindingChanged fan-out (wp_id=%s mission_slug=%s); "
            "installed spec_kitty_events lacks WPResolvedBindingChanged (needs "
            ">=6.2.0). Canonical local state is unaffected.",
            event.wp_id,
            mission_slug,
        )
        return

    fire_resolved_binding_fanout(
        wp_id=event.wp_id,
        # ``mission_slug`` is the canonical identity (Terminology Canon); no
        # ``feature_slug`` alias is introduced on this new write path.
        mission_slug=mission_slug,
        actor=event.actor,
        causation_id=event.event_id,
        occurred_at=event.at,
        repo_root=repo_root,
        **binding,
    )


def build_resolved_actor(
    *,
    role: str,
    tool: str | None,
    binding: ResolvedBinding | None,
    self_profile: str | None = None,
    self_model: str | None = None,
) -> dict[str, str | None]:
    """Structured ``{role, profile, tool, model}`` actor for the IC-09 fan-out.

    A thin delegate to :func:`specify_cli.status.actor.compose_status_actor`, the one
    actor-building authority (#6400). ``spec_kitty_events``
    ``StatusTransitionPayload.actor`` accepts ``Union[str, Dict]``, so the dict rides
    the transition to the status fan-out uncorrupted (``decode_actor`` guards the
    ``from_dict`` round-trip).

    The ``model``/``profile`` prefer the genuine dispatch-resolved binding; when the
    binding leaves a segment unresolved, ``self_model``/``self_profile`` (FR-005) carry
    a **self-asserted** value parsed from the ``--agent`` boundary string — never a
    synthetic default. An absent value on both sides stays ``None``.
    """
    return compose_status_actor(
        role=role,
        tool=tool,
        binding=binding,
        agent_profile=self_profile,
        agent_model=self_model,
    )


# Compatibility alias for the WP10 test/import surface.
_build_resolved_actor = build_resolved_actor


def build_self_asserting_actor(
    *,
    role: str,
    agent: str | None,
    fallback_tool: str | None,
    binding: ResolvedBinding | None,
) -> dict[str, str | None]:
    """Build a claim/review transition actor from a compact ``--agent`` value.

    A thin delegate to :func:`specify_cli.status.actor.build_status_actor` (#6400):
    the compact ``tool:model:profile:role`` string is parsed into a **bare** tool plus
    self-asserted profile/model, and a genuine dispatch-resolved ``binding`` always
    wins.

    Only the **parsed bare tool** ever reaches ``actor["tool"]`` — the whole compact
    ``--agent`` string must never land there (#2861). When ``agent`` is falsy no parse
    happens and ``fallback_tool`` carries the tool slot. No synthetic default is
    fabricated and no :class:`ResolvedBinding` is minted here (C-002/C-007).
    """
    return build_status_actor(role=role, agent=agent, fallback_tool=fallback_tool, binding=binding)


@dataclass(frozen=True)
class ResolvedBindingEmit:
    """Outcome of a resolved-binding claim-seam emit (FR-014 / T039).

    ``annotation`` is the persisted :class:`InnerStateChanged` — the latest-wins
    channel the IC-07 reconstruction reads — or ``None`` when no binding was
    threaded (a bare ``--agent`` claim with no dispatch context). ``structured_actor``
    is the ``{role, profile, tool, model}`` form staged for the IC-09 status fan-out
    (consumed by WP12 once the emit signatures widen; see :func:`_build_resolved_actor`).
    """

    annotation: InnerStateChanged | None
    structured_actor: dict[str, str | None]


def emit_resolved_binding(
    feature_dir: Path,
    wp_id: str,
    *,
    mission_slug: str,
    actor: str,
    role: str,
    binding: ResolvedBinding | None,
    tool: str | None = None,
    repo_root: Path | None = None,
) -> ResolvedBindingEmit:
    """Record a claim seam's genuinely dispatch-resolved binding (FR-014 / T039).

    Emitted at BOTH the implement-claim and review-claim seams so the resolved
    identity folds **latest-wins** across the lifecycle. This is a mandatory
    complement to the ``policy_metadata`` claim fold, which the reducer applies
    ONLY on ``planned → claimed`` (``reducer._wp_state_from_event``): a
    review-claim (``for_review → in_review``) never hits that fold, so relying on
    it alone would freeze the resolved identity at the implementer's binding.
    The :class:`InnerStateChanged` annotation folds regardless of lane.

    When ``binding`` is ``None`` (a claim with no dispatch context) NO annotation
    is written — the resolved slots stay absent (a valid "never-reclaimed-with-
    dispatch" state per the resolved-binding contract). The structured actor is
    still produced for the caller (role + tool), so a future WP12 fan-out has an
    actor even for a bindingless claim.

    Args:
        feature_dir: kitty-specs feature directory (canonicalized by the emit).
        wp_id: Target work-package id (e.g. ``"WP01"``).
        mission_slug: Mission identifier used for resolved-binding fan-out.
        actor: Identity of the actor performing the claim (the annotation actor).
        role: The *actual* role that ran at this seam (``"implementer"`` /
            ``"reviewer"``) — never the authored recommendation.
        binding: The dispatch-resolved binding, or ``None`` for no dispatch context.
        tool: The AI tool string (the ``--agent`` value) for the structured actor.
        repo_root: Optional repo root for status-lock resolution.

    Returns:
        A :class:`ResolvedBindingEmit` carrying the persisted annotation (or
        ``None``) and the staged structured actor.
    """
    structured_actor = build_resolved_actor(role=role, tool=tool, binding=binding)
    if binding is None:
        return ResolvedBindingEmit(annotation=None, structured_actor=structured_actor)
    annotation = emit_inner_state_changed(
        feature_dir,
        wp_id,
        binding.to_delta(role=role),
        actor=actor,
        mission_slug=mission_slug,
        repo_root=repo_root,
    )
    return ResolvedBindingEmit(annotation=annotation, structured_actor=structured_actor)


def _status_fan_out(
    event: StatusEvent,
    mission_slug: str,
    repo_root: Path | None,
    *,
    policy_metadata: dict[str, Any] | None = None,
) -> None:
    """Conditionally fan out a status event via the registered handlers.

    Routes through specify_cli.status.adapters.fire_status_fanout, which
    is non-raising and a no-op when no transport handler has been registered
    (open-core registers none).
    Canonical status persistence is never affected by handler failures.
    """
    # WPStatusChangeMetadata lives in the CORE status layer (not the INTEGRATION layer),
    # so importing it here does not cross the CORE→INTEGRATION boundary that
    # test_integration_boundary.py enforces; the actual transport wiring still routes
    # only through the status/adapters observer registry (fire_status_fanout).
    from specify_cli.status.wp_status_metadata import WPStatusChangeMetadata

    fire_status_fanout(
        wp_id=event.wp_id,
        from_lane=str(event.from_lane),
        to_lane=str(event.to_lane),
        # Deliver the actor verbatim (FR-015 / IC-09): a resolved-binding claim
        # carries a ``{role, profile, tool, model}`` dict — which spec_kitty_events
        # 6.1.0 ``StatusTransitionPayload.actor`` already accepts (Union[str, Dict])
        # — while a plain-string actor (the common case) fans out exactly as
        # before. No dict is ever fabricated for a bare string (defensive
        # feature-detection is the pass-through itself).
        actor=event.actor,
        mission_slug=mission_slug,
        mission_id=event.mission_id,
        # Producer occurrence time: thread the canonical local lane-transition
        # time so a transport persists Event.occurred_at = StatusEvent.at, not the
        # emission clock (Rule R-T-01 in spec-kitty-events).
        metadata=WPStatusChangeMetadata.from_status_event(event, policy_metadata=policy_metadata),
        # The emitting checkout root, so a transport handler resolves per-repo
        # context from it instead of the process cwd (#125).
        repo_root=repo_root,
    )
