"""Status-owned transition pipeline: the single validation/build authority.

This module is the ONE place in the tree where a status transition is
validated and its :class:`StatusEvent` is built (decision Q4,
``01M1V80R6F6RTMR7Y3C2WBKR32``; spec FR-005; contract
``contracts/emit-pipeline.md`` §1). It is the promotion of
``coordination/status_transition.py::_prepare_event`` into the ``status``
package, verbatim and in step order:

    1. normalize the name in ``to_lane``;
    2. infer the review gates (``subtasks_complete``,
       ``implementation_evidence_present``) only for
       ``in_progress -> for_review`` without ``force``;
    3. build done-evidence;
    4. build the :class:`GuardContext`;
    5. ``validate_transition`` under the Mission's lifecycle (``lifecycle=``, read
       by the shell beside the dependency verdict) -- the only call per emit
       anywhere in the tree;
    6. ``build_status_event`` and attach the claim annotation.

Layering (constraint C-006): ``status`` never imports ``coordination``. This
module imports ``status.models``, ``status.transitions``, ``status.wp_state``
and the module-private helpers of ``status.emit`` (decision Q6, recorded in
``design-notes/WP02-pipeline.md``) -- never ``specify_cli.coordination``.
``tests/architectural/test_status_module_boundary.py`` and the AST pin in
``tests/status/test_transition_pipeline.py`` enforce the direction.

Purity (invariant P-1): zero writes, zero locks, zero git, zero fan-out, and no
guard code run in this module: an asset guard is run by the shell before it
acquires its lock, and its verdict is passed in (``asset_verdicts``). It returns a value; the composition shells (flat/primary in
``status/emit.py``; transactional in ``coordination/status_transition.py``)
own the lock, the append, the materialize, and the fan-out.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kernel.clock import now_utc_iso

from . import emit as _emit
from .lane_head import LANE_HEAD_KEY, LANE_HEAD_PRESYNC_KEY
from .wp_window import WINDOW_OPENING_LANES, WP_WINDOW_KEY, encode_gap, encode_open
from .models import (
    FORCE_NOTE_HINT,
    FORCE_NOTE_REQUIRED,
    DoneEvidence,
    GuardContext,
    InnerStateChanged,
    Lane,
    StatusEvent,
    TransitionRequest,
    actor_identity_str,
    is_migration_actor,
)
from specify_cli.core.subtask_rows import SubtaskRosterMissingError

from .guards.context import pre_review_verdict
from .transitions import attestation_marker, edge_guarded_by, resolve_lane_alias, validate_transition
from .wp_state import annotate, has_review_ref, requires_review_ref

if TYPE_CHECKING:
    from mission_runtime import OwnedCheckout
    from runtime.next.lifecycle_definition import RecordedLifecycle
    from specify_cli.core.dependency_graph import DependencyReadiness
    from .guards.context import OwnedChangeEvidence
    from .guards.evaluation import AssetGuardVerdicts
    from .lane_head import LaneHeadReader, LaneHeadReading

#: Injected I/O seams (contract §1). ``Callable[..., ...]`` mirrors the shape
#: of today's helpers; tests pass fakes with the same call signature.
SubtasksDirResolver = Callable[..., Path]
SubtasksCompleteInferrer = Callable[..., "bool | None"]
ImplementationEvidenceInferrer = Callable[..., "bool | None"]
#: ``(feature_dir, wp_id) -> the Work Package's status events in append order``.
HistoryReader = Callable[[Path, str], "list[StatusEvent]"]
#: Reads a Work Package's owned-file evidence over its recorded work window (``emit._infer_owned_change``).
OwnedChangeInferrer = Callable[..., "OwnedChangeEvidence | None"]

#: The built-ins whose inputs the pipeline reads only for an edge that names them. These guard-input
#: reads (the history and the owned-file evidence) are transitional: deleted by PR4 (Events write
#: service), which serves the guards' facts.
_IMPLEMENTATION_READY = "implementation-ready"
_REVIEW_INDEPENDENT = "review-independent"


@dataclass(frozen=True)
class PreparedTransition:
    """The pipeline's value-level output (contract §1, data-model §4)."""

    event: StatusEvent
    resolved_lane: str
    annotation: InnerStateChanged | None

    @property
    def rows(self) -> list[StatusEvent | InnerStateChanged]:
        """The durability unit: the transition, then its claim annotation (a binding never lags its claim)."""
        return [row for row in (self.event, self.annotation) if row is not None]

    def as_recorded(self, rows: Iterator[StatusEvent | InnerStateChanged]) -> PreparedTransition:
        """This move with its rows as the ledger recorded them, taken from *rows* in order."""
        recorded: list[Any] = [next(rows) for _row in self.rows]
        return replace(self, event=recorded[0], annotation=recorded[1] if self.annotation is not None else None)


def _default_resolve_subtasks_dir(
    feature_dir: Path,
    repo_root: Path | None,
    mission_slug: str,
    *,
    owned: OwnedCheckout | None = None,
) -> Path:
    """Today's resolver: the canonical ``resolve_subtasks_gate_dir`` seam.

    Imported lazily exactly as the shells did before the promotion -- the
    ``missions`` package must not be pulled in at ``status`` import time.
    Receives ``owned=`` from the pipeline (FR-003) when a request holds a
    fact, and hands that fact straight to the converted seam.
    """
    from specify_cli.missions._read_path_resolver import resolve_subtasks_gate_dir  # noqa: PLC0415

    resolved: Path = resolve_subtasks_gate_dir(feature_dir, repo_root, mission_slug, owned=owned)
    return resolved


def _annotation_for_request(
    request: TransitionRequest,
    *,
    at: str | None = None,
) -> InnerStateChanged | None:
    """Build the claim annotation carried by *request*, without I/O.

    Promoted verbatim from ``coordination/status_transition.py``; it only
    mints a ULID and a timestamp.
    """
    if request.annotation_delta is None:
        return None
    if request.wp_id is None or request.actor is None:
        raise TypeError("claim annotations require wp_id and actor")
    return annotate(
        request.wp_id,
        request.annotation_delta,
        actor=request.actor,
        at=at or now_utc_iso(),
        event_id=_emit._generate_ulid(),
    )


def _infer_review_gates(
    *,
    request: TransitionRequest,
    feature_dir: Path,
    mission_slug: str,
    wp_id: str,
    from_lane: str,
    resolved_lane: str,
    resolve_subtasks_dir: SubtasksDirResolver | None,
    infer_subtasks_complete: SubtasksCompleteInferrer | None,
    infer_implementation_evidence: ImplementationEvidenceInferrer | None,
    guarded_by_implementation_ready: bool = False,
) -> tuple[bool | None, bool | None]:
    """Step 2: infer the two review gates for ``in_progress -> for_review`` and every edge ``implementation-ready`` guards.

    Verbatim from ``_prepare_event`` for the move to review: the subtask gate is
    inferred only when the transition is not forced; the implementation-evidence gate
    only when the caller left it ``None``. An edge of a recorded lifecycle that names
    ``implementation-ready`` (Open Packs v0.6.0: every approving move) is inferred the
    same way, so its guard judges facts read at the move. Every other edge passes the
    request's hints through untouched.
    """
    subtasks_complete = request.subtasks_complete
    implementation_evidence_present = request.implementation_evidence_present
    classic_handoff = from_lane == Lane.IN_PROGRESS and resolved_lane == Lane.FOR_REVIEW
    review_handoff = classic_handoff or guarded_by_implementation_ready
    if not request.force and review_handoff:
        # T012/FR-002 (#2574 single seam): route through the canonical
        # resolve_subtasks_gate_dir seam so a coord-topology mission's
        # completeness check reads the PRIMARY tasks.md, not a
        # coordination-branch husk. When ``request.repo_root`` is None the
        # seam recovers the primary root from ``feature_dir``'s git ancestry.
        resolver = resolve_subtasks_dir or _default_resolve_subtasks_dir
        subtasks_dir = resolver(
            feature_dir,
            request.repo_root,
            mission_slug,
            owned=request.owned,
        )
        infer_subtasks = infer_subtasks_complete or _emit._infer_subtasks_complete
        try:
            subtasks_complete = infer_subtasks(
                subtasks_dir,
                wp_id,
                status_dir=feature_dir,
            )
        except SubtaskRosterMissingError:
            if classic_handoff:
                raise
            # Another edge ``implementation-ready`` guards (an approval, consolidation's done) is judged,
            # not crashed: an unreadable roster leaves completion unknown, which the guard refuses.
            subtasks_complete = None
    if implementation_evidence_present is None and review_handoff:
        infer_evidence = infer_implementation_evidence or _emit._infer_implementation_evidence
        implementation_evidence_present = infer_evidence(feature_dir, wp_id)
    return subtasks_complete, implementation_evidence_present


def _wp_window_value(request: TransitionRequest, reading: LaneHeadReading, resolved_lane: str) -> dict[str, Any] | None:
    """The ``wp_window`` value for this transition, or ``None`` when it does not qualify (W-1, W-3).

    It qualifies only on a non-migration move into ``claimed`` / ``in_progress`` (after
    alias resolution) whose reading is applicable. The value comes from the one codec
    (``status/wp_window.py``): a sha writes ``open_sha``; a failed reading writes the gap
    its cause maps to. A reading that carries the recorded pre-resolution base
    (``pre_resolution_base_sha``, #8392) opens the window there, so the work package's review covers the
    resolution commit the dependency self-heal asked for.
    """
    if resolved_lane not in WINDOW_OPENING_LANES or is_migration_actor(request.actor) or not reading.applicable:
        return None
    # Annotated locals re-narrow the codec's return type (the narrow-file mypy override skips following it).
    value: dict[str, Any]
    if reading.sha is not None:
        value = encode_open(reading.pre_resolution_base_sha or reading.sha)
        return value
    assert reading.cause is not None  # LaneHeadReading's invariant: applicable and no sha means a cause
    value = encode_gap(reading.cause, reading.detail)
    return value


def _stamped_policy_metadata(
    *,
    request: TransitionRequest,
    mission_slug: str,
    lane_head_reader: LaneHeadReader | None,
    repo_root: Path | None,
    resolved_lane: str,
) -> dict[str, Any] | None:
    """Return *request*'s ``policy_metadata`` with the best-effort lane-head stamps (FR-001, FR-002).

    ``lane_head_reader is None`` means no stamp: P-1 (purity) forbids this
    module from ever defaulting to a real reader, so the composition shells
    are the only source of one. When a reader IS supplied, the repo root it
    is called with prefers ``request.repo_root``; the *repo_root* keyword is
    only a fallback for a request that omits it (the shells resolve and pass
    both, but ``request.repo_root`` wins so a caller that pre-populated the
    request is honored). The reading is taken ONCE (W-2, NFR-006) and feeds
    both keys: ``lane_head`` iff it carries a sha (unchanged behaviour; ``lane_head_presync``
    beside it iff the reading carries a pre-sync tip, #7802), and
    ``wp_window`` iff :func:`_wp_window_value` says the move opens a window.
    When neither key is added (no repo root, nothing to stamp -- the reader
    itself never raises), the request's ``policy_metadata`` is returned
    unchanged, so the event is byte-identical to today (W-5). ``request.owned``
    is forwarded so an owned transition's reader reads the lane map from the
    fact, never from the repository root.
    """
    # Annotated local (mirrors `emit._repo_root_for_lane_head`): under this
    # repo's project-wide `specify_cli.*` mypy `follow_imports = "skip"`
    # (pyproject.toml `[tool.mypy]`), a narrow-file `mypy --strict` check on
    # this module alone sees `TransitionRequest.policy_metadata` as `Any`
    # (its concrete `dict[str, Any] | None` annotation lives in the skipped
    # `status.models`), so returning it verbatim trips `no-any-return`. The
    # annotation on this local re-asserts the field's real, already-declared
    # type without a `cast`.
    request_policy_metadata: dict[str, Any] | None = request.policy_metadata
    if lane_head_reader is None or request.wp_id is None:
        return request_policy_metadata
    effective_repo_root = request.repo_root if request.repo_root is not None else repo_root
    if effective_repo_root is None:
        return request_policy_metadata
    window_opening = resolved_lane in WINDOW_OPENING_LANES and not is_migration_actor(request.actor)
    reading = lane_head_reader(repo_root=effective_repo_root, mission_slug=mission_slug, wp_id=request.wp_id, owned=request.owned, window_opening=window_opening)
    added: dict[str, Any] = {}
    if reading.sha:
        added[LANE_HEAD_KEY] = reading.sha
        if reading.presync_sha:
            # #7802: the lane tip before the review's own sync merge(s), so an approval stays
            # verifiable in a clone that never received those local merges.
            added[LANE_HEAD_PRESYNC_KEY] = reading.presync_sha
    window = _wp_window_value(request, reading, resolved_lane)
    if window is not None:
        added[WP_WINDOW_KEY] = window
    if not added:
        return request_policy_metadata
    return {**(request_policy_metadata or {}), **added}


#: Lanes a WP leaves only through a recorded verdict or a noted operator force (#5446).
_VERDICT_GATED_LANES: frozenset[str] = frozenset({Lane.IN_REVIEW, Lane.APPROVED})


def _wire_review_ref(request: TransitionRequest, from_lane: str, to_lane: str) -> str | None:
    """The pointer this transition should record: the caller's, else the structured one (#7080), else a forced rewind's marker.

    ``move-task`` has threaded ``review_result.reference`` onto the wire since #3307
    (``tasks_transition_core.build_transition_plan``); the generic emit doors -- ``agent
    status emit`` and any direct ``emit_status_transition`` caller -- did not, so an ``in_review`` exit recorded
    ``review_ref: null`` while the caller had supplied the reference in structured form.
    That is why the shared contract's third gated rewind could not be gated locally
    without refusing a legitimate write (the #6955 deferral, closed here).

    The derivation lives here, in the validation/event-build function every generic door
    goes through, so those doors share one rule and the guard and the recorded event
    cannot disagree. It applies to any transition that carries a structured review
    result, not only the gated edge. It fills only an ABSENT pointer: a caller-supplied
    ``review_ref`` is returned unchanged (on an unforced move the guard's own
    ``review_ref == review_result.reference`` consistency rule still applies to it; a
    forced move skips the guards), and a blank or non-string structured reference is
    not a pointer (``has_review_ref``'s definition), so the requirement stays unsatisfied.

    Force bridges the ``review-ref`` guard, but the Events contract still calls a pointerless
    row on a ``REVIEW_REF_REQUIRED_EDGES`` edge invalid (#6514). So a forced rewind that cites
    no review records the operator-rewind marker; a ``migration:`` actor is no operator and is
    left alone.
    """
    # Annotated local, same reason as ``_stamped_policy_metadata``: with this repo's
    # ``follow_imports = "skip"`` a narrow-file ``mypy --strict`` sees
    # ``TransitionRequest.review_ref`` as ``Any``, so returning it verbatim trips
    # ``no-any-return``. The annotation re-asserts the field's already-declared type.
    request_review_ref: str | None = request.review_ref
    if request_review_ref is not None and (has_review_ref(request_review_ref) or not request.force):
        return request_review_ref
    reference = getattr(request.review_result, "reference", None)
    if isinstance(reference, str) and reference.strip():
        return reference
    if request.force and requires_review_ref(from_lane, to_lane) and not is_migration_actor(request.actor):
        # Function-local: ``review.cycle`` imports the status package.
        from specify_cli.review.cycle import OPERATOR_REWIND_SENTINEL  # noqa: PLC0415

        marker: str = OPERATOR_REWIND_SENTINEL
        return marker
    return None


def _refuse_unnoted_review_exit(request: TransitionRequest, from_lane: str) -> None:
    """Refuse a forced exit from ``in_review``/``approved`` that is no verdict and carries no note (#5446).

    The one door every transition surface (``move-task``, ``agent status emit``,
    ``agent action implement``) goes through. A
    transition that records a ``review_result`` is a verdict and is exempt; so is a
    ``migration:`` actor, which reconstructs state rather than acting.
    """
    if not request.force or from_lane not in _VERDICT_GATED_LANES or request.review_result is not None:
        return
    if is_migration_actor(request.actor):
        return
    if not (request.reason or "").strip():
        raise _emit.TransitionError(
            f"{request.wp_id} cannot leave {from_lane} by force without a note. {FORCE_NOTE_REQUIRED}; "
            f"as an operator pass {FORCE_NOTE_HINT} (`--reason <why>` on `agent status emit`)."
        )


def prepare_transition(
    *,
    request: TransitionRequest,
    feature_dir: Path,
    mission_slug: str,
    mission_id: str | None,
    from_lane: str,
    lifecycle: RecordedLifecycle,
    readiness: DependencyReadiness | None = None,
    at: str | None = None,
    resolve_subtasks_dir: SubtasksDirResolver | None = None,
    infer_subtasks_complete: SubtasksCompleteInferrer | None = None,
    infer_implementation_evidence: ImplementationEvidenceInferrer | None = None,
    default_workspace_context: bool = True,
    lane_head_reader: LaneHeadReader | None = None,
    repo_root: Path | None = None,
    asset_verdicts: AssetGuardVerdicts | None = None,
    read_history: HistoryReader | None = None,
    infer_owned_change: OwnedChangeInferrer | None = None,
) -> PreparedTransition:
    """Validate *request* against *from_lane* and build its event (pure).

    Args:
        request: The transition request. ``wp_id``, ``to_lane`` and ``actor``
            are required; a missing one raises ``TypeError``.
        feature_dir: The shell's WRITE surface (``txn.feature_dir`` under a
            coordination topology; the canonical primary dir otherwise). Used
            as the status surface for gate inference and as the default
            workspace-context root.
        mission_slug: Mission handle stamped on the event.
        mission_id: Canonical ULID identity stamped on the event (``None``
            for legacy missions).
        from_lane: The WP's current lane, derived by the shell in-lock
            exactly once (NFR-004). The pipeline never reads the log itself.
        lifecycle: The lifecycle the Mission's moves are decided by
            (``runtime.next.lifecycle_definition.work_package_lifecycle``), read
            by the shell beside the dependency verdict. Required, so every door
            decides it explicitly (FR-003).
        readiness: Dependency-readiness verdict resolved by the shell
            in-lock against its write surface (FR-013). Threaded into
            ``GuardContext.dependency_ready`` as ``readiness.satisfied``;
            ``None`` means no verdict was supplied and the guard passes
            (C-004 fail-open). Both shells always supply one.
        at: Optional producer timestamp for the event and its annotation
            (batch shells stamp monotonic offsets; ``None`` means now).
        resolve_subtasks_dir: Injected resolver for the subtask gate's
            PRIMARY ``tasks`` surface. ``None`` selects today's helper
            (``resolve_subtasks_gate_dir``).
        infer_subtasks_complete: Injected subtask-gate reader. ``None``
            selects ``emit._infer_subtasks_complete``.
        infer_implementation_evidence: Injected evidence reader. ``None``
            selects ``emit._infer_implementation_evidence``.
        default_workspace_context: Policy knob for a request that omits
            ``workspace_context``. ``True`` (the default; the flat single
            door and both transactional doors) synthesises
            ``<execution_mode>:<repo_root or feature_dir>`` so the
            ``claimed -> in_progress`` guard is satisfied. ``False`` leaves
            it ``None`` and the guard refuses that edge with the historical
            ``"requires workspace context"`` message (``wp_state.py``), the
            only guard that reads it -- every other edge is unaffected.
            Provenance: the plain batch door (``emit._prepare_batch``)
            deliberately skipped the default on that edge (#946); mission
            ``fsm-write-path-integrity-01M1TZV6`` WP02 dropped the skip for
            door parity (``design-notes/WP02-pipeline.md`` §6 row D-2;
            mission-review DRIFT-3); operator decision 2026-09-07 reverted
            it to fail-closed, expressed here so the pipeline stays the
            single validation authority instead of re-inlining the rule in
            the shell.
        lane_head_reader: Injected lane-head reader (FR-001, FR-002). ``None``
            (the default) means no stamp -- P-1 forbids this module from
            defaulting to a real reader itself; the shells inject
            ``status.lane_head.read_lane_head`` at all four call sites. When
            supplied, its one reading only ever appends
            ``policy_metadata["lane_head"]`` and, on a window-opening move,
            ``policy_metadata["wp_window"]``; it never changes any other
            field or refuses the transition (W-4, W-5).
        repo_root: The canonical repository root the shell resolved for the
            lane-head reader (fallback when ``request.repo_root`` is
            ``None``). Unused when ``lane_head_reader`` is ``None``.
        asset_verdicts: The asset guards the shell ran before acquiring its
            lock (``guards.asset_verdicts_for_edges``; FR-006, research R-5).
            The pipeline never runs guard code: it only reads these verdicts,
            and refuses the move (``GUARD_STATE_MOVED``) when they were taken
            from another state than ``from_lane``. ``None``: none was run, so
            an asset-guarded edge is refused as unavailable.
        read_history: Injected reader of the Work Package's status events
            (``emit._wp_status_events``), called only for an unforced move along
            an edge that names ``review-independent``. ``None`` selects it.
        infer_owned_change: Injected reader of the Work Package's owned-file
            evidence (``emit._infer_owned_change``), called only for an unforced
            move along an edge that names ``implementation-ready``. ``None``
            selects it.

    Returns:
        A :class:`PreparedTransition`.

    Raises:
        TypeError: when ``wp_id``/``to_lane``/``actor`` is missing.
        TransitionError: when :func:`validate_transition` refuses the edge, or an unforced
            approval names no reviewer (``REVIEWER_NOT_NAMED``).
    """
    if request.wp_id is None or request.to_lane is None or request.actor is None:
        raise TypeError("Each status transition requires wp_id, to_lane, and actor")

    # Step 1: normalize the lane name.
    resolved_lane = resolve_lane_alias(str(request.to_lane))

    workspace_context = request.workspace_context
    if workspace_context is None and default_workspace_context:
        context_root = request.repo_root if request.repo_root is not None else feature_dir
        workspace_context = f"{request.execution_mode}:{context_root}"

    # Step 2: infer the review gates.
    implementation_ready = not request.force and edge_guarded_by(lifecycle, from_lane, resolved_lane, _IMPLEMENTATION_READY)
    subtasks_complete, implementation_evidence_present = _infer_review_gates(
        request=request,
        feature_dir=feature_dir,
        mission_slug=mission_slug,
        wp_id=request.wp_id,
        from_lane=from_lane,
        resolved_lane=resolved_lane,
        resolve_subtasks_dir=resolve_subtasks_dir,
        infer_subtasks_complete=infer_subtasks_complete,
        infer_implementation_evidence=infer_implementation_evidence,
        guarded_by_implementation_ready=implementation_ready,
    )
    owned_change = None
    if implementation_ready:
        owned_change = (infer_owned_change or _emit._infer_owned_change)(
            feature_dir=feature_dir,
            mission_slug=mission_slug,
            wp_id=request.wp_id,
            repo_root=request.repo_root or repo_root,
            owned=request.owned,
            # Only the landing move carries one (``consolidate --attest-lost-window``).
            attestation=attestation_marker(request.policy_metadata) if resolved_lane == Lane.DONE else None,
        )
    history = None
    if not request.force and edge_guarded_by(lifecycle, from_lane, resolved_lane, _REVIEW_INDEPENDENT):
        history = (read_history or _emit._wp_status_events)(feature_dir, request.wp_id)

    _refuse_unnoted_review_exit(request, from_lane)

    # Step 3: done-evidence.
    done_evidence: DoneEvidence | None = None
    if request.evidence is not None:
        done_evidence = _emit._build_done_evidence(request.evidence)

    # Step 4 + 5: guard context and the tree's only validate_transition call.
    # The dependency verdict is tri-state (FR-012): the shell's in-lock
    # readiness becomes ``dependency_ready``; no verdict stays ``None`` and the
    # guard passes (C-004 fail-open, decision Q8). The pointer is derived ONCE
    # here and used for both the guard and the recorded event, so the two can
    # never disagree (#7080).
    review_ref = _wire_review_ref(request, from_lane, resolved_lane)
    ok, error_msg = validate_transition(
        from_lane,
        resolved_lane,
        GuardContext(
            force=request.force,
            actor=actor_identity_str(request.actor),
            workspace_context=workspace_context,
            subtasks_complete=subtasks_complete,
            implementation_evidence_present=implementation_evidence_present,
            reason=request.reason,
            review_ref=review_ref,
            evidence=done_evidence,
            review_result=request.review_result,
            current_actor=request.current_actor,
            dependency_ready=None if readiness is None else readiness.satisfied,
            pre_review_verdict=pre_review_verdict(request.policy_metadata),
        ),
        lifecycle=lifecycle,
        readiness=readiness,
        wp_id=request.wp_id,
        asset_verdicts=asset_verdicts,
        attestation=attestation_marker(request.policy_metadata),
        history=history,
        actor=request.actor,
        owned_change=owned_change,
    )
    if not ok:
        raise _emit.TransitionError(error_msg)
    from .work_package_lifecycle import reviewer_not_named_refusal  # noqa: PLC0415  (that module imports emit)

    unnamed = reviewer_not_named_refusal(request.wp_id, resolved_lane, request.actor, force=request.force)
    if unnamed is not None:
        raise _emit.TransitionError(unnamed)

    # Step 7: build the event, then its claim annotation. The annotation is
    # minted after the event and shares its ``at``; ULIDs are not monotonic
    # within a millisecond, so no sort order between the two is claimed. The
    # reducer folds annotations in a post-transition partition pass, so their
    # relative ULID order is not load-bearing.
    #
    # FR-001 (mixed-lane-authorship-soundness-01M3M7Y0/WP03) and FR-002
    # (consolidation-window-provenance-01M6Y84D/WP07): best-effort lane-head
    # and window-open stamps from one reading, appended to policy_metadata
    # just before the event is built. Byte-identical to today when
    # lane_head_reader is None or the move adds neither key.
    stamped_policy_metadata = _stamped_policy_metadata(
        request=request,
        mission_slug=mission_slug,
        lane_head_reader=lane_head_reader,
        repo_root=repo_root,
        resolved_lane=resolved_lane,
    )
    event = _emit.build_status_event(
        mission_slug=mission_slug,
        wp_id=request.wp_id,
        from_lane=from_lane,
        to_lane=resolved_lane,
        actor=request.actor,
        at=at,
        mission_id=mission_id,
        force=request.force,
        execution_mode=request.execution_mode,
        reason=request.reason,
        # Provenance discriminator (FR-001): threaded from the request so the
        # canonical move-task command's cancel event carries operator/synthetic
        # onto the persisted StatusEvent.
        reason_source=request.reason_source,
        review_ref=review_ref,
        evidence=done_evidence,
        review_result=request.review_result,
        policy_metadata=stamped_policy_metadata,
    )
    return PreparedTransition(
        event=event,
        resolved_lane=resolved_lane,
        annotation=_annotation_for_request(request, at=at),
    )


# The three injected-I/O callable aliases stay module-level for annotations but are
# not exported: no src/ caller names them (dead-symbol gate, #470).
__all__ = [
    "PreparedTransition",
    "prepare_transition",
]
