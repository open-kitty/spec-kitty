"""Shared lifecycle operations for work-package starts.

These helpers are the single status-facing implementation of "start work" for
agent commands and the internal implement command. Workspace
creation stays with the caller; durable lane transitions live here.
"""

from __future__ import annotations

import shlex
from collections.abc import Collection
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

from specify_cli.status.actor import ActorRole
from specify_cli.status.emit import TransitionError, discontinued_refusal, resolve_mission_work
from specify_cli.status.models import parse_agent_boundary_string
from specify_cli.status.locking import feature_status_lock
from specify_cli.status.mission_write import mission_lock_key
from specify_cli.status.review_claim_predicate import review_claim_decision
from specify_cli.status.models import (
    FORCE_NOTE_HINT,
    FORCE_NOTE_REQUIRED,
    ActorField,
    Lane,
    StatusEvent,
    TransitionRequest,
    WPInnerStateDelta,
    actor_compact_identity,
    actor_full_identity,
    actor_identities_independent,
    actor_identity_str,
    is_migration_actor,
)
from specify_cli.status.transitions import refused_by_guards
from specify_cli.workspace import canonicalize_feature_dir

if TYPE_CHECKING:
    from runtime.next.lifecycle_definition import MissionWork, StepWork

#: The ``agent action`` verbs, as ``runtime.next.lifecycle_definition`` names them (it imports this package).
CLAIM_VERB = "implement"
REVIEW_VERB = "review"

#: Placeholder assignee identities written by callers that claim a WP without
#: a real agent identity (``implement-command`` — the internal ``spec-kitty
#: implement`` compat surface's default ``effective_actor`` when invoked
#: without ``--actor``, per its own docstring "compatibility surface for
#: direct callers"; ``unknown`` — a generic fallback elsewhere; ``user`` —
#: ``agent tasks move-task``'s ``st.agent or "user"`` fallback
#: (``tasks_move_task.py::_mt_execute``) when a lane is moved without
#: ``--agent``, e.g. a bare ``move-task WP04 --to in_progress``). None is a
#: real owner, so every ownership check in this module (and, per FIX-M2-03,
#: :mod:`specify_cli.cli.commands.agent.tasks_transition_core`'s
#: ``move-task`` agent-ownership guard) treats a WP whose CURRENT assignee is
#: one of these as unclaimed-in-practice: the first real agent identity to
#: touch it becomes the de facto owner, no ``--force`` required. Without
#: ``user`` here, the #3938 shape — ``move-task WP04 --to in_progress``
#: (actor ``user``) then ``agent action implement WP04 --agent <agent>`` —
#: refused the documented no-op resume with "already claimed for
#: implementation by 'user'" and aborted before the prompt was regenerated.
#: Public (no leading underscore) so both ownership checks share the ONE
#: definition instead of drifting out of sync (the original private
#: ``_GENERIC_IMPLEMENTATION_ACTORS`` spelling here only ever gated the
#: claim/in_progress start path; ``move-task`` silently lacked the same
#: allowance until FIX-M2-03).
#: The placeholder a refusal names when no actor is on record.
_UNKNOWN_ACTOR = "unknown"

GENERIC_IMPLEMENTATION_ACTORS = frozenset({"implement-command", _UNKNOWN_ACTOR, "user"})


class WorkPackageClaimConflict(TransitionError):
    """Raised when another actor owns an implementation or review claim."""

    def __init__(
        self,
        wp_id: str,
        claimed_by: str,
        requesting_actor: ActorField,
        *,
        review: bool = False,
        submitted: str | None = None,
    ) -> None:
        if submitted is not None:
            # A WP handed in for review (it stands in *submitted*) is a submission, not a claim: say who may withdraw it.
            holder = claimed_by if claimed_by not in ("", _UNKNOWN_ACTOR) else "none on record"
            super().__init__(
                f"WP {wp_id} is in {submitted}; only its implementer of record ({holder}) may withdraw it, "
                f"when the guards of that move allow it, or an operator with {FORCE_NOTE_HINT}"
            )
        else:
            kind = "review" if review else "implementation"
            super().__init__(f"WP {wp_id} is already claimed for {kind} by '{claimed_by}'")
        self.wp_id = wp_id
        self.claimed_by = claimed_by
        self.requesting_actor = actor_identity_str(requesting_actor)


class WorkPackageStartRejected(TransitionError):
    """Raised when a WP cannot be started from its current lane."""


@dataclass(frozen=True)
class WorkPackageStartResult:
    """Outcome for an idempotent implementation/review start operation."""

    wp_id: str
    from_lane: Lane
    to_lane: Lane
    actor: ActorField
    events: tuple[StatusEvent, ...]
    no_op: bool = False
    claimed_by: str | None = None

    @property
    def status_changed(self) -> bool:
        return bool(self.events)


def _repo_root_for_lock(feature_dir: Path, repo_root: Path | None) -> Path:
    """Resolve the repo root used for per-feature status locking.

    Thin shim — delegates to the single shared implementation in
    :func:`specify_cli.workspace.root_resolver.resolve_status_lock_root`
    (WP02 / SC-002 consolidation).
    """
    from specify_cli.workspace.root_resolver import resolve_status_lock_root

    return resolve_status_lock_root(feature_dir, repo_root)


def _actor_key(actor: object | None) -> str | None:
    """Project ANY actor representation to the impl-claim comparison key.

    #4665/C-002/C-005: ``actor_identity_str`` (status/models.py, byte-identical
    to the upstream ``spec-kitty-events`` reducer) projects a *dict*
    resolved-binding actor to its bare ``tool``, but returns a compact
    ``tool:model:profile:role`` *string* actor VERBATIM -- the two
    representations of ONE agent then compare unequal and self-conflict
    (#4665). The shared projection stays untouched (C-005); reconciliation
    happens ONLY here, in the CLI-local comparison layer (C-002), by parsing
    a compact-string actor down to its bare tool too, reusing the closed
    #2861 parser (:func:`~specify_cli.status.emit.parse_agent_boundary_string`)
    instead of inventing new parsing. The key stays a bare ``str`` (never a
    tuple/struct, C-002) and role-blind by design -- reviewer-vs-implementer
    distinctness lives on the SEPARATE review-claim role channel
    (``review_claim_predicate.review_claim_decision``), not here. A bare-tool
    string (e.g. ``"codex"`` or a generic placeholder like ``"unknown"``) has
    no ``":"`` and round-trips through the parser unchanged, so the
    ``GENERIC_IMPLEMENTATION_ACTORS`` membership test below is unaffected.
    """
    if actor is None:
        return None
    typed_actor = cast(ActorField, actor) if isinstance(actor, (str, dict)) else str(actor)
    projected = actor_identity_str(typed_actor)
    if isinstance(typed_actor, str) and projected:
        try:
            tool, _model, _profile, _role = parse_agent_boundary_string(projected)
        except ValueError:
            tool = projected
        projected = tool
    value = projected.strip()
    return value or None


class ActorClass(StrEnum):
    """What a recorded status actor stands for: the one classification every role rule asks (#8006)."""

    #: A person or agent doing governed work: the only kind that implements, reviews or owns.
    PARTICIPANT = "participant"
    #: A placeholder written when no identity was supplied (``GENERIC_IMPLEMENTATION_ACTORS``).
    PLACEHOLDER = "placeholder"
    #: A ``migration:`` seed: it restates history the log already records (#6257).
    MIGRATION_SEED = "migration_seed"
    #: A structured system write (``role: system``, #6722): crash recovery, bookkeeping, a backfill.
    SYSTEM = "system"
    #: No identity at all (``None`` or blank).
    UNKNOWN = "unknown"


_STAND_IN_CLASSES = frozenset({ActorClass.PLACEHOLDER, ActorClass.MIGRATION_SEED, ActorClass.SYSTEM})


def classify_actor(actor: object | None) -> ActorClass:
    """Classify a recorded actor (a compact string, a structured dict, or ``None``).

    The single authority for "does this actor name a participant". A migration seed and a
    system write are administrative: they move a work package on the tool's behalf and never
    stand for the agent that implemented or reviewed it. Only a structured actor can be a
    system write; a plain string records no role, so a log written before #6722 that names
    ``recovery`` as a bare string is classified as a participant.
    """
    if actor is None:
        return ActorClass.UNKNOWN
    if is_migration_actor(cast(ActorField, actor) if isinstance(actor, (str, dict)) else str(actor)):
        return ActorClass.MIGRATION_SEED
    if isinstance(actor, dict) and actor.get("role") == ActorRole.SYSTEM:
        return ActorClass.SYSTEM
    key = _actor_key(actor)
    if key is None:
        return ActorClass.UNKNOWN
    if key in GENERIC_IMPLEMENTATION_ACTORS:
        return ActorClass.PLACEHOLDER
    return ActorClass.PARTICIPANT


def is_participant(actor: object | None) -> bool:
    """Whether ``actor`` names a person or agent doing governed work."""
    return classify_actor(actor) is ActorClass.PARTICIPANT


def is_stand_in(actor: object | None) -> bool:
    """Whether ``actor`` carries an identity that names no participant (placeholder, seed or system write)."""
    return classify_actor(actor) in _STAND_IN_CLASSES


#: An unforced approval that would record a stand-in as its reviewer (Operator ruling "Refuse unless named", 29 Dec 2026).
REVIEWER_NOT_NAMED = "REVIEWER_NOT_NAMED"


def reviewer_not_named_refusal(wp_id: str, actor: object | None, *, approving: bool, force: bool) -> str | None:
    """Why an unforced approving move (``MissionWork.approval_states``) recorded by *actor* is refused, or ``None``.

    A placeholder or a blank actor names nobody, so no guard could tell the approver from the
    implementer. A migration seed and a system write (``consolidate``'s own ``done``) are no
    approval by anyone and pass. This is no independence check: that is the recorded lifecycle's
    ``review-independent`` guard.
    """
    if force or not approving or classify_actor(actor) not in (ActorClass.PLACEHOLDER, ActorClass.UNKNOWN):
        return None
    return (
        f"{REVIEWER_NOT_NAMED}: {wp_id} cannot be approved without a reviewer identity: the approval would be recorded as the "
        f"stand-in '{_actor_key(actor) or 'user'}'. A person passes --agent <their name> (for example --agent alice); "
        "an agent passes --agent <tool>:<model>:<profile>. On `agent status emit` the option is --actor."
    )


def _actors_compatible(existing: object | None, requested: object | None, *, allow_generic_existing: bool = False) -> bool:
    existing_key = _actor_key(existing)
    requested_key = _actor_key(requested)
    if existing_key is None or requested_key is None:
        return True
    if existing_key == requested_key:
        return True
    return allow_generic_existing and is_stand_in(existing)


def _read_events_for_implementer(
    *,
    feature_dir: Path,
    mission_slug: str,
    repo_root: Path | None,
) -> list[StatusEvent] | None:
    """The mission's transactional event read, or ``None`` on any read failure (#5377).

    The one place this module reads the log through ``coordination``: both the
    implementer-of-record admission and the refusal label go through it, so
    no second status-to-coordination read site exists.
    """
    # Lazy imports: ``review_roles`` imports this module (a top-level import would
    # cycle) and ``coordination.status_transition`` imports back into status.
    from specify_cli.coordination.status_transition import read_events_transactional

    try:
        return list(read_events_transactional(feature_dir=feature_dir, mission_slug=mission_slug, repo_root=repo_root))
    except Exception:  # fail closed toward the existing claim-conflict refusal (#5377)
        return None


def _admits_implementer_of_record(
    *,
    feature_dir: Path,
    mission_slug: str,
    wp_id: str,
    actor: ActorField,
    repo_root: Path | None,
    work: MissionWork,
) -> bool:
    """Whether ``actor`` is ``wp_id``'s implementer of record (#5377).

    Same projection ``move-task`` uses since #5196. Fails closed: any read or
    projection failure returns ``False`` so the caller keeps refusing. An admitted
    resume writes no event, so the reduced slot still names the reviewer while the
    returned ``claimed_by`` names the implementer; the next ``move-task`` passes
    through the same projection.
    """
    from specify_cli.status.review_roles import is_latest_implementer, latest_implementer_actor

    events = _read_events_for_implementer(feature_dir=feature_dir, mission_slug=mission_slug, repo_root=repo_root)
    if events is None:
        return False
    try:
        return is_latest_implementer(latest_implementer_actor(events, wp_id, work), actor)
    except Exception:  # fail closed toward the existing claim-conflict refusal (#5377)
        return False


def _reject_force_outside_review_lanes(
    wp_id: str,
    current_lane: Lane,
    review_lane_exit: bool,
    operator_force_note: str | None,
    submitted: Collection[str],
) -> None:
    """Refuse an operator force, before any write, unless the WP is past the work its claiming step does (*submitted*)."""
    if operator_force_note is None:
        return
    if not operator_force_note.strip():
        raise WorkPackageStartRejected(FORCE_NOTE_REQUIRED)
    if not review_lane_exit or current_lane not in submitted:
        named = ", ".join(sorted(submitted)) or "a state that follows the implementation"
        raise WorkPackageStartRejected(f"--force only applies to a WP in {named}; {wp_id} is in '{current_lane}'")


def _start_blocked_by_choice(wp_id: str, step: StepWork, state: str) -> None:
    """Refuse a start the definition leaves open: *step* declares several moves out of *state* that all keep the work in the step."""
    choices = step.start_choices(state)
    if choices:
        named = ", ".join(f"--to {choice}" for choice in choices)
        raise WorkPackageStartRejected(
            f"WP {wp_id} is in '{state}', and step {step.id!r} declares more than one move that starts its work: {named}. "
            f"Make the one that applies with `spec-kitty agent tasks move-task {wp_id} <move>`"
        )


def _review_lane_exit_reason(
    *,
    feature_dir: Path,
    mission_slug: str,
    wp_id: str,
    current_lane: Lane,
    current_actor: object | None,
    actor: ActorField,
    repo_root: Path | None,
    operator_force_note: str | None,
    work: MissionWork,
    target: str,
) -> str:
    """Return the honest event reason for leaving a review lane, or raise the refusal (#5446)."""
    if operator_force_note is not None:
        _refuse_undeclared_withdrawal(work, wp_id, current_lane, target, forced=True)
        return f"Operator force: {operator_force_note.strip()}"
    if current_lane in work.held_states():
        raise WorkPackageClaimConflict(wp_id, str(current_actor or _UNKNOWN_ACTOR), actor, review=True)
    if work.activity(current_lane) is None:
        raise WorkPackageStartRejected(
            f"WP {wp_id} is {current_lane}; implementation cannot resume it. To rework it run "
            f"`spec-kitty agent tasks move-task {wp_id} --to {work.initial} --review-feedback-file <file>`, "
            f"or, as an operator, {FORCE_NOTE_HINT}"
        )
    if not _admits_implementer_of_record(
        feature_dir=feature_dir,
        mission_slug=mission_slug,
        wp_id=wp_id,
        actor=actor,
        repo_root=repo_root,
        work=work,
    ):
        raise WorkPackageClaimConflict(
            wp_id,
            _implementer_of_record_label(feature_dir, mission_slug, wp_id, repo_root, work),
            actor,
            submitted=str(current_lane),
        )
    _refuse_undeclared_withdrawal(work, wp_id, current_lane, target)
    return f"Implementer of record withdrew {wp_id} from {current_lane} to continue implementation"


def _refuse_undeclared_withdrawal(work: MissionWork, wp_id: str, current_lane: Lane, target: str, *, forced: bool = False) -> None:
    """Refuse a withdrawal to *target*, the state implementation is done in, when the Mission's recorded lifecycle does not declare it.

    Force bridges the guards of a declared edge, never the edge (FR-009): an operator's explicit
    ``--force --note`` crosses no edge the recorded lifecycle lacks, and Core adds no force of its own. The route is an authored edge (Open Packs
    #531 authors the withdrawal ``for_review -> in_progress`` on operator authority).
    """
    from specify_cli.status.transitions import lifecycle_allows_edge

    lifecycle = work.lifecycle
    if lifecycle is None or lifecycle_allows_edge(lifecycle, current_lane, target):
        return
    raise WorkPackageStartRejected(
        f"WP {wp_id} is in {current_lane}, and {current_lane} -> {target} is not an edge of this Mission's "
        f"lifecycle {lifecycle.id!r} (recorded in its mission-type definition), so it cannot be withdrawn"
        + (", forced or not: force bridges the guards of a declared edge, never the edge. " if forced else ". ")
        + "The route is an edge the Mission Type authors; nothing was written."
    )


def _withdrawal_refused(error: TransitionError, mission_slug: str, wp_id: str, actor: ActorField) -> str:
    """The guards' refusal of an unforced withdrawal, and how to continue (#8742): Core adds no force of its own."""
    agent = shlex.quote(actor_compact_identity(actor) or _UNKNOWN_ACTOR)
    return (
        f"{error}\n{wp_id} stays where it is. To continue:\n"
        "  - force it past its guards, with your reason on the record: "
        f'spec-kitty agent action implement {wp_id} --mission {mission_slug} --agent {agent} --force --note "<why>"\n'
        "  - or leave the submission where it is and wait for its review"
    )


def _implementer_of_record_label(feature_dir: Path, mission_slug: str, wp_id: str, repo_root: Path | None, work: MissionWork) -> str:
    """Name the implementer of record for a refusal message; ``"unknown"`` on any read failure.

    A structured actor (#6400) is named by its full ``tool:model:profile`` identity
    (absent trailing parts dropped), as the compact string it replaces was.
    """
    from specify_cli.status.review_roles import latest_implementer_event

    events = _read_events_for_implementer(feature_dir=feature_dir, mission_slug=mission_slug, repo_root=repo_root)
    if events is None:
        return _UNKNOWN_ACTOR
    try:
        event = latest_implementer_event(events, wp_id, work)
        if event is None:
            return _UNKNOWN_ACTOR
        if isinstance(event.actor, dict):
            return actor_compact_identity(event.actor) or _UNKNOWN_ACTOR
        return actor_identity_str(event.actor) or _UNKNOWN_ACTOR
    except Exception:  # a failed projection only degrades the message; the refusal stands
        return _UNKNOWN_ACTOR


def _consume_pre_resolution_base(repo_root: Path, mission_slug: str, wp_id: str) -> None:
    """#8392 review: the opener that used a recorded pre-resolution base is recorded, so the record is spent.

    Best-effort (``clear_pre_resolution_base`` never raises); a record left behind is still
    ignored once the cycle has an opener.
    """
    from .lane_head import clear_pre_resolution_base

    clear_pre_resolution_base(repo_root, mission_slug, wp_id)


def _refuse_stopped_work(feature_dir: Path, wp_id: str, *, discontinued: bool) -> None:
    """Refuse to start or resume work an operator stopped: the whole Mission or this work package."""
    from specify_cli.status.lifecycle import cancelled_mission_refusal  # noqa: PLC0415 -- lifecycle imports the read side of this package

    refusal = cancelled_mission_refusal(feature_dir) or (discontinued_refusal(wp_id, feature_dir.name) if discontinued else None)
    if refusal is not None:
        raise WorkPackageStartRejected(refusal)


def start_implementation_status(
    *,
    feature_dir: Path,
    mission_slug: str,
    wp_id: str,
    actor: ActorField,
    workspace_context: str,
    execution_mode: str,
    repo_root: Path | None = None,
    policy_metadata: dict[str, Any] | None = None,
    review_lane_exit: bool = False,
    operator_force_note: str | None = None,
    annotation_delta: WPInnerStateDelta | None = None,
) -> WorkPackageStartResult:
    """Idempotently start a WP's implementation, along the moves its claiming step declares.

    The states come from the Mission's recorded definition: the claim goes from the
    lifecycle's initial state through :meth:`~runtime.next.lifecycle_definition.StepWork.start_path`
    (the foundation's ``planned -> claimed -> in_progress``), in one batch, and a WP
    already on that path is continued or resumed.

    ``review_lane_exit`` is an explicit opt-in held only by ``agent action
    implement``: without it a WP its claiming step already handed over is rejected.
    With it, that state is left only by the implementer of record withdrawing a
    submission no reviewer holds, when the edge's guards admit it (#8742), or by an operator supplying ``operator_force_note``
    (#5446).
    """
    # Lazy import breaks the status↔coordination cycle (status/__init__ imports
    # this module; coordination.status_transition imports back into status via
    # coordination.transaction). Deferring to call time lets the facade finish
    # initializing before coordination is touched.
    from specify_cli.coordination.status_transition import (
        emit_status_transition_batch_transactional,
        emit_status_transition_transactional,
        read_current_wp_state_transactional,
    )

    feature_dir = canonicalize_feature_dir(feature_dir)
    lock_root = _repo_root_for_lock(feature_dir, repo_root)

    with feature_status_lock(lock_root, mission_lock_key(feature_dir, repo_root=lock_root)):
        current = read_current_wp_state_transactional(
            feature_dir=feature_dir,
            mission_slug=mission_slug,
            wp_id=wp_id,
            repo_root=repo_root,
        )
        _refuse_stopped_work(feature_dir, wp_id, discontinued=current.discontinued)
        current_lane = current.lane
        current_actor = current.actor

        if current_lane == Lane.GENESIS:
            raise WorkPackageStartRejected(f"WP {wp_id} is not finalized; run `spec-kitty agent mission finalize-tasks`")

        work = resolve_mission_work(feature_dir)
        submitted = work.submitted_states()
        _reject_force_outside_review_lanes(wp_id, current_lane, review_lane_exit, operator_force_note, submitted)

        step = work.step_performed(CLAIM_VERB, current_lane)
        path = step.start_path(str(work.initial)) if step is not None else ()
        stages = (str(work.initial), *path)
        if step is not None and current_lane in stages:
            if current_lane != work.initial and not _actors_compatible(current_actor, actor, allow_generic_existing=True):
                # #5377: after a reviewer's rework verdict the slot holds the
                # reviewer; the implementer of record still resumes (no event).
                if current_lane != stages[-1] or not _admits_implementer_of_record(
                    feature_dir=feature_dir,
                    mission_slug=mission_slug,
                    wp_id=wp_id,
                    actor=actor,
                    repo_root=repo_root,
                    work=work,
                ):
                    raise WorkPackageClaimConflict(wp_id, current_actor or _UNKNOWN_ACTOR, actor)
                return WorkPackageStartResult(wp_id, current_lane, current_lane, actor, (), no_op=True, claimed_by=actor_identity_str(actor))
            _start_blocked_by_choice(wp_id, step, current_lane)
            hops = stages[stages.index(current_lane) + 1 :]
            if not hops:
                return WorkPackageStartResult(wp_id, current_lane, current_lane, actor, (), no_op=True, claimed_by=current_actor)
            events = emit_status_transition_batch_transactional(
                [
                    TransitionRequest(
                        feature_dir=feature_dir,
                        mission_slug=mission_slug,
                        wp_id=wp_id,
                        to_lane=Lane(hop),
                        actor=actor,
                        workspace_context=workspace_context if hop == hops[-1] else None,
                        execution_mode=execution_mode,
                        repo_root=repo_root,
                        policy_metadata=policy_metadata,
                        annotation_delta=annotation_delta if hop == hops[-1] else None,
                    )
                    for hop in hops
                ],
            )
            _consume_pre_resolution_base(lock_root, mission_slug, wp_id)
            return WorkPackageStartResult(wp_id, current_lane, Lane(hops[-1]), actor, tuple(events), claimed_by=actor_identity_str(actor))

        if review_lane_exit and path and current_lane in submitted:
            reason = _review_lane_exit_reason(
                feature_dir=feature_dir,
                mission_slug=mission_slug,
                wp_id=wp_id,
                current_lane=current_lane,
                current_actor=current_actor,
                actor=actor,
                repo_root=repo_root,
                operator_force_note=operator_force_note,
                work=work,
                target=path[-1],
            )
            try:
                event = emit_status_transition_transactional(
                    TransitionRequest(
                        feature_dir=feature_dir,
                        mission_slug=mission_slug,
                        wp_id=wp_id,
                        to_lane=Lane(path[-1]),
                        actor=actor,
                        force=operator_force_note is not None,
                        reason=reason,
                        workspace_context=workspace_context,
                        execution_mode=execution_mode,
                        repo_root=repo_root,
                        policy_metadata=policy_metadata,
                        annotation_delta=annotation_delta,
                    ),
                )
            except TransitionError as exc:
                if operator_force_note is not None or not refused_by_guards(str(exc)):
                    raise
                raise WorkPackageStartRejected(_withdrawal_refused(exc, mission_slug, wp_id, actor)) from exc
            return WorkPackageStartResult(
                wp_id,
                current_lane,
                Lane(path[-1]),
                actor,
                (event,),
                claimed_by=actor_identity_str(actor),
            )

    raise WorkPackageStartRejected(f"WP {wp_id} is in '{current_lane}', cannot start implementation")


def _refuse_unseparated_claim(feature_dir: Path, mission_slug: str, wp_id: str, state: str, actor: ActorField, work: MissionWork) -> None:
    """Refuse a review claim by an actor whose approval the lifecycle's ``review-independent`` guard would refuse (#8770).

    Only when somebody else could still approve: a review nobody can approve is reported with
    its way out by the caller. Whoever holds the review already is let through to resume it.
    """
    from specify_cli.status import emit as _emit
    from specify_cli.status.review_roles import latest_review_claimant
    from specify_cli.status.review_standing import REVIEW_CLAIM_NOT_SEPARATED, judge_review

    events = _emit._wp_status_events(feature_dir, wp_id)
    if state in work.held_states() and not actor_identities_independent(latest_review_claimant(events, wp_id, work), actor_full_identity(actor)):
        return
    standing = judge_review(work, events, state, actor)
    if standing.finding is None or not standing.anyone:
        return
    who = "Another profile or tool" if standing.another_profile else "Another tool"
    raise WorkPackageStartRejected(
        f"{REVIEW_CLAIM_NOT_SEPARATED}: {actor_compact_identity(actor) or _UNKNOWN_ACTOR} cannot review {wp_id}, because it could not approve it: "
        f"{standing.finding}. Nothing was recorded.\n"
        f"{who} must claim this review: spec-kitty agent action review {wp_id} --mission {mission_slug} --agent <tool>::<profile>"
    )


def start_review_status(
    *,
    feature_dir: Path,
    mission_slug: str,
    wp_id: str,
    actor: ActorField,
    workspace_context: str,
    execution_mode: str,
    repo_root: Path | None = None,
    policy_metadata: dict[str, Any] | None = None,
    review_ref: str | None = "action-review-claim",
    annotation_delta: WPInnerStateDelta | None = None,
) -> WorkPackageStartResult:
    """Idempotently start the judging step of a WP for a reviewer actor, along the moves that step declares.

    The step is the one the WP's standing belongs to. Its start moves the WP to where the
    reviewer holds it (the foundation's ``for_review -> in_review``). A step that declares
    only the moves that end it (approve, send back) is started where the WP stands: nothing
    is recorded until the reviewer decides. A reviewer who could not approve the work is
    refused first (:func:`_refuse_unseparated_claim`).
    """
    # Lazy import breaks the status↔coordination cycle (see start_implementation_status).
    from specify_cli.coordination.status_transition import (
        emit_status_transition_batch_transactional,
        read_current_wp_state_transactional,
    )

    feature_dir = canonicalize_feature_dir(feature_dir)
    lock_root = _repo_root_for_lock(feature_dir, repo_root)

    with feature_status_lock(lock_root, mission_lock_key(feature_dir, repo_root=lock_root)):
        current = read_current_wp_state_transactional(
            feature_dir=feature_dir,
            mission_slug=mission_slug,
            wp_id=wp_id,
            repo_root=repo_root,
        )
        _refuse_stopped_work(feature_dir, wp_id, discontinued=current.discontinued)
        current_lane = current.lane
        current_actor = current.actor
        current_role = current.role

        work = resolve_mission_work(feature_dir)
        step = work.step_performed(REVIEW_VERB, current_lane)
        path = step.start_path(current_lane) if step is not None else ()
        if step is not None:
            _refuse_unseparated_claim(feature_dir, mission_slug, wp_id, current_lane, actor, work)

        if step is not None and path and work.activity(current_lane) is not None:
            events = emit_status_transition_batch_transactional(
                [
                    TransitionRequest(
                        feature_dir=feature_dir,
                        mission_slug=mission_slug,
                        wp_id=wp_id,
                        to_lane=Lane(hop),
                        actor=actor,
                        reason="Started review via action command",
                        review_ref=review_ref,
                        workspace_context=workspace_context,
                        execution_mode=execution_mode,
                        repo_root=repo_root,
                        policy_metadata=policy_metadata,
                        annotation_delta=annotation_delta if hop == path[-1] else None,
                    )
                    for hop in path
                ],
            )
            return WorkPackageStartResult(wp_id, current_lane, Lane(path[-1]), actor, tuple(events), claimed_by=actor_identity_str(actor))

        if step is not None and current_lane in work.held_states():
            # Role-aware collision (FR-003): the genuine reviewer-vs-reviewer
            # gate. Role rides the in-lock ``CurrentWpState`` read (no split-brain
            # / no guard-path plumbing). Collision is best-effort — a binding-less
            # holder has ``current_role=None`` and degrades to ALLOW. The requester
            # role is part of the symmetric predicate contract but is not consulted.
            requesting_role = actor.get("role") if isinstance(actor, dict) else None
            decision = review_claim_decision(
                current_actor,
                current_role,
                _actor_key(actor),
                requesting_role,
            )
            if decision.is_collision:
                raise WorkPackageClaimConflict(wp_id, decision.holder or _UNKNOWN_ACTOR, actor, review=True)
            return WorkPackageStartResult(wp_id, current_lane, current_lane, actor, (), no_op=True, claimed_by=current_actor)

        if step is not None and current_lane in step.entry_states():
            _start_blocked_by_choice(wp_id, step, current_lane)
            return WorkPackageStartResult(wp_id, current_lane, current_lane, actor, (), no_op=True, claimed_by=current_actor)

    raise WorkPackageStartRejected(f"WP {wp_id} is in '{current_lane}', cannot start review")
