"""Lane alias resolution and ``validate_transition``: a move decided by the Mission's lifecycle.

``validate_transition`` takes the lifecycle the Mission's moves are decided by as a
required keyword (``runtime.next.lifecycle_definition.work_package_lifecycle``), so
every caller decides which one explicitly (lifecycle-consumption-and-legality-01MAMSVZ,
FR-003):

* A Mission with a **recorded lifecycle**: a move is legal only along an edge of
  that lifecycle whose guards pass (``status.guards.decide``), and Core's integrity
  checks pass (``wp_state.integrity_refusal``, plan D2). ``force`` (with actor and
  reason) bridges the guards of a declared edge, never the edge itself: a forced move
  along an edge the lifecycle does not declare (leaving a terminal state, a
  self-transition, a removed edge) is refused like an unforced one (FR-009). It never
  bypasses an edge's authority, which the shells apply. No fixed edge table is consulted.
  An asset guard on the edge is never run here: it was run before the move's write,
  outside any lock (``guards.asset_verdicts_for_edges``), and its verdict arrives as
  ``asset_verdicts``. A verdict taken from another state than the one now held refuses
  the move (``GUARD_STATE_MOVED``, no retry), and a door that ran none refuses an
  asset-guarded edge as unavailable. An asset guard's refusal is led by its outcome's code
  (``GUARD_FAILED``, ``GUARD_UNAVAILABLE``, ``GUARD_UNAUTHORISED``) and names the edge and
  the cause; a built-in's refusal keeps its earlier form, with no code.
* A Mission **without one** has no Work Packages (FR-005): there is no move to decide,
  and its doors refuse ``MISSION_HAS_NO_WORK_PACKAGES`` before they get here.

This module holds no edge table and no guard logic of its own.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from specify_cli.status_lanes import CANONICAL_LANES as CANONICAL_LANES
from specify_cli.status_lanes import TERMINAL_LANES

from .models import GuardContext, Lane
from .wp_state import integrity_refusal

if TYPE_CHECKING:
    from runtime.next.lifecycle_definition import GuardEntry, RecordedLifecycle
    from specify_cli.core.dependency_graph import DependencyReadiness

    from .guards.context import OwnedChangeEvidence, RecordedAct
    from .guards.evaluation import AssetGuardVerdicts
    from .models import StatusEvent

__all__ = [
    "CANONICAL_LANES",
    "TERMINAL_LANES",
    "attestation_marker",
    "edge_guarded_by",
    "is_terminal",
    "lifecycle_allows_edge",
    "resolve_lane_alias",
    "validate_transition",
]


def resolve_lane_alias(lane: str) -> str:
    """The lane name as recorded: trimmed and lower-cased. No name stands for another; an unknown one stays unknown."""
    return lane.strip().lower()


def is_terminal(lane: str) -> bool:
    """Check if a lane is terminal (done or canceled)."""
    return resolve_lane_alias(lane) in TERMINAL_LANES


def validate_transition(
    from_lane: str,
    to_lane: str,
    ctx: GuardContext | None = None,
    *,
    lifecycle: RecordedLifecycle,
    readiness: DependencyReadiness | None = None,
    wp_id: str | None = None,
    asset_verdicts: AssetGuardVerdicts | None = None,
    history: Sequence[StatusEvent] | None = None,
    actor: object = None,
    owned_change: OwnedChangeEvidence | None = None,
) -> tuple[bool, str | None]:
    """Validate a lane transition under ``lifecycle``. Returns ``(ok, error_message)``.

    Resolves aliases to canonical lanes, then decides the move by the Mission's
    lifecycle (module docstring). ``readiness`` is the shell's dependency verdict,
    which the ``dependency-ready`` guard reads; that guard refuses ``None``.
    ``wp_id`` is the Work Package moved; ``asset_verdicts`` the asset guards run before
    the write (``None`` when this door ran none).
    ``history`` is the Work Package's recorded transitions (the move being decided not
    included) and ``actor`` the actor taking the move, as it will be recorded: a guard that
    reads the history (``review-independent``) reads them. ``owned_change`` is what the
    Work Package's owned-file evidence came to, which ``implementation-ready`` reads.
    Nothing here runs a guard's code.
    """
    ctx = ctx or GuardContext()
    resolved_from = resolve_lane_alias(from_lane)
    resolved_to = resolve_lane_alias(to_lane)

    try:
        source = Lane(resolved_from)
    except ValueError:
        return False, f"Unknown lane: {from_lane}"
    try:
        target = Lane(resolved_to)
    except ValueError:
        return False, f"Unknown lane: {to_lane}"

    facts = _MoveFacts(readiness, wp_id, asset_verdicts, history=history, actor=actor, owned_change=owned_change)
    return _check_recorded_move(lifecycle, source, target, ctx, facts)


@dataclass(frozen=True)
class _MoveFacts:
    """What the caller holds about the move beyond its ``GuardContext``."""

    readiness: DependencyReadiness | None
    wp_id: str | None
    asset_verdicts: AssetGuardVerdicts | None
    history: Sequence[StatusEvent] | None = None
    actor: object = None
    owned_change: OwnedChangeEvidence | None = None


#: ``policy_metadata`` key an operator attestation marks its record with
#: (``consolidation.canceled_attestation.ATTESTATION_KEY``; this layer does not import consolidation).
_ATTESTATION_KEY = "attestation"


def attestation_marker(policy_metadata: object) -> str | None:
    """The ``policy_metadata["attestation"]`` marker of a move, or ``None`` when it carries none."""
    if not isinstance(policy_metadata, Mapping):
        return None
    marker = policy_metadata.get(_ATTESTATION_KEY)
    return marker if isinstance(marker, str) else None


def _check_recorded_move(
    lifecycle: RecordedLifecycle,
    source: Lane,
    target: Lane,
    ctx: GuardContext,
    facts: _MoveFacts,
) -> tuple[bool, str | None]:
    """A move in a Mission with a recorded lifecycle: integrity, then edge, then the edge's guards."""
    refusal = integrity_refusal(source, target, ctx, under_review=source.value in lifecycle.work.held_states())
    if refusal is not None:
        return False, refusal
    if target.value not in lifecycle.state_ids:
        return False, f"Illegal transition: {source.value} -> {target.value}: {target.value!r} is not a state of the lifecycle {lifecycle.id!r}"
    if source == Lane.GENESIS:
        # The seed: a work package enters its lifecycle at the authored ``initial`` state (FR-003).
        if target.value == lifecycle.initial:
            return True, None
        return False, f"Illegal transition: {source.value} -> {target.value}: the lifecycle {lifecycle.id!r} starts a work package in {lifecycle.initial!r}"
    edge = lifecycle.edges.get((source.value, target.value))
    if edge is None:
        # Force never creates a move (FR-009): an undeclared edge, a self-edge or a move out of a
        # terminal state is refused whether forced or not. The route is an authored edge.
        return False, f"Illegal transition: {source.value} -> {target.value} is not an edge of the lifecycle {lifecycle.id!r}"
    if ctx.force:
        # Force (with actor and reason, checked above) bridges the guards of a declared edge, never the edge.
        return True, None
    return _guards_verdict(lifecycle, source, target, edge.event, edge.guards, ctx, facts)


#: How every refusal by an edge's guards reads; :func:`refused_by_guards` recognises it.
_REFUSED_BY_GUARDS = "refused by the lifecycle"


def _edge_name(source: Lane, target: Lane, event: str | None) -> str:
    return f"{source.value} -> {target.value}" + (f" (event {event!r})" if event else "")


def _guards_verdict(
    lifecycle: RecordedLifecycle,
    source: Lane,
    target: Lane,
    event: str | None,
    entries: tuple[GuardEntry, ...],
    ctx: GuardContext,
    facts: _MoveFacts,
) -> tuple[bool, str | None]:
    """Evaluate the edge's guard entries and decide the move (``status.guards.decide``)."""
    if not entries:
        return True, None
    from .guards import GuardInputs, TransitionEdge, decide, evaluate, refusal_codes  # noqa: PLC0415 -- evaluation imports the runtime package
    from .guards.context import ActorDimensions  # noqa: PLC0415
    from .guards.evaluation import GUARD_STATE_MOVED  # noqa: PLC0415

    edge_verdicts = None
    if facts.asset_verdicts is not None and any(lifecycle.guards[entry.ref].asset is not None for entry in entries):
        edge_verdicts = facts.asset_verdicts.on(source.value, target.value)
        if edge_verdicts is None:
            return False, (
                f"[{GUARD_STATE_MOVED}] Transition {_edge_name(source, target, event)} refused: its asset guards were evaluated "
                f"from {facts.asset_verdicts.evaluated_from!r}, and the work package now stands in {source.value!r}; nothing was written"
            )
    inputs = GuardInputs(
        edge=TransitionEdge(source=source.value, target=target.value, event=event),
        wp_id=facts.wp_id,
        asset_verdicts=edge_verdicts,
        actor=ctx.actor,
        standing=source.value,
        workspace_context=ctx.workspace_context,
        reason=ctx.reason,
        review_ref=ctx.review_ref,
        evidence=ctx.evidence,
        review_result=ctx.review_result,
        subtasks_complete=ctx.subtasks_complete,
        implementation_evidence_present=ctx.implementation_evidence_present,
        dependency_readiness=facts.readiness,
        pre_review_verdict=ctx.pre_review_verdict,
        history=None if facts.history is None else recorded_acts(lifecycle, facts.history),
        actor_dimensions=ActorDimensions.of(facts.actor if facts.actor is not None else ctx.actor),
        owned_change=facts.owned_change,
    )
    allowed, refusals = decide(evaluate(entry, lifecycle.guards[entry.ref], inputs) for entry in entries)
    if allowed:
        return True, None
    named = "; ".join(outcome.describe() for outcome in refusals)
    # contracts/cli.md: the GUARD_* codes name an asset guard's outcome; a built-in's refusal keeps its old form.
    codes = ", ".join(refusal_codes(outcome for outcome in refusals if lifecycle.guards[outcome.guard].asset is not None))
    lead = f"[{codes}] " if codes else ""
    return False, f"{lead}Transition {_edge_name(source, target, event)} {_REFUSED_BY_GUARDS} {lifecycle.id!r}: {named}"


def refused_by_guards(message: str) -> bool:
    """Whether a refusal of :func:`validate_transition` is the verdict of the edge's guards (not a missing edge, or an integrity check)."""
    return _REFUSED_BY_GUARDS in message


def recorded_acts(lifecycle: RecordedLifecycle, events: Sequence[StatusEvent]) -> tuple[RecordedAct, ...]:
    """*events* as a history-reading guard sees them: each move's lifecycle event, the default applied, and its actor.

    The event is the one the lifecycle declares on the move's edge (``next`` when it names
    none); a move along no edge of the lifecycle (the seed into its initial state)
    carries ``None``.
    """
    from .guards.context import ActorDimensions, RecordedAct  # noqa: PLC0415 -- evaluation imports the runtime package
    from .guards.evaluation import DEFAULT_EVENT  # noqa: PLC0415

    acts: list[RecordedAct] = []
    for event in events:
        edge = lifecycle.edges.get((str(event.from_lane), str(event.to_lane)))
        acts.append(RecordedAct(event=None if edge is None else (edge.event or DEFAULT_EVENT), actor=ActorDimensions.of(event.actor)))
    return tuple(acts)


def edge_guarded_by(lifecycle: RecordedLifecycle, from_lane: str, to_lane: str, builtin: str) -> bool:
    """Whether the lifecycle's ``from_lane -> to_lane`` edge names a guard implemented by ``builtin:<builtin>``."""
    guarded: bool = lifecycle.guarded_by(resolve_lane_alias(from_lane), resolve_lane_alias(to_lane), builtin)
    return guarded


def lifecycle_allows_edge(lifecycle: RecordedLifecycle, from_lane: str, to_lane: str) -> bool:
    """Whether ``from_lane -> to_lane`` is an unforced edge of ``lifecycle`` (structure only, no guard).

    The edge question for readers that audit or explain moves: a recorded lifecycle's
    edges, plus the seed from ``genesis`` into its ``initial`` state.
    """
    resolved_from = resolve_lane_alias(from_lane)
    resolved_to = resolve_lane_alias(to_lane)
    if resolved_from == Lane.GENESIS.value:
        return resolved_to == lifecycle.initial
    return (resolved_from, resolved_to) in lifecycle.edges
