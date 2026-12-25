"""Lane alias resolution and ``validate_transition``: a move decided by the Mission's lifecycle.

``validate_transition`` takes the lifecycle the Mission's moves are decided by as a
required keyword (``runtime.next.lifecycle_definition.work_package_lifecycle``), so
every caller decides which one explicitly (lifecycle-consumption-and-legality-01MAMSVZ,
FR-003):

* A Mission with a **recorded lifecycle**: a move is legal only along an edge of
  that lifecycle whose guards pass (``status.guards.decide``), and Core's integrity
  checks pass (``wp_state.integrity_refusal``, plan D2). ``force`` (with actor and
  reason) bridges a missing edge and the guards, as it always has. No fixed edge
  table is consulted.
  An asset guard on the edge is never run here: it was run before the move's write,
  outside any lock (``guards.asset_verdicts_for_edges``), and its verdict arrives as
  ``asset_verdicts``. A verdict taken from another state than the one now held refuses
  the move (``GUARD_STATE_MOVED``, no retry), and a door that ran none refuses an
  asset-guarded edge as unavailable. An asset guard's refusal is led by its outcome's code
  (``GUARD_FAILED``, ``GUARD_UNAVAILABLE``, ``GUARD_UNAUTHORISED``) and names the edge and
  the cause; a built-in's refusal keeps its earlier form, with no code.
* A Mission **without one** is decided by ``LegacyLifecycle.check_move``, the
  incumbent machine of ``wp_state.py`` (edge + guards + force-override), exactly
  as before (NFR-002). That object comes only from ``legacy_interpretation``.

This module holds no edge table and no guard logic of its own.

``ALLOWED_TRANSITIONS`` is retained ONLY as a non-authoritative derived
projection for tests and graph/visualisation tooling. It is computed from the
state objects' ``allowed_targets()`` and MUST NOT be consulted by production
code as an edge/transition gate (NFR-002, I1).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from specify_cli.status_lanes import CANONICAL_LANES as CANONICAL_LANES
from specify_cli.status_lanes import LANE_ALIASES, TERMINAL_LANES

from .models import GuardContext, Lane
from .wp_state import integrity_refusal, wp_state_for

if TYPE_CHECKING:
    from runtime.next.lifecycle_definition import GuardEntry, RecordedLifecycle
    from specify_cli.core.dependency_graph import DependencyReadiness

    from .guards.evaluation import AssetGuardVerdicts

__all__ = [
    "ALLOWED_TRANSITIONS",
    "CANONICAL_LANES",
    "LANE_ALIASES",
    "TERMINAL_LANES",
    "is_terminal",
    "lifecycle_allows_edge",
    "resolve_lane_alias",
    "validate_transition",
]


def _derive_allowed_transitions() -> frozenset[tuple[str, str]]:
    """Derive the edge set from the FSM's per-state ``allowed_targets()``.

    NON-AUTHORITATIVE: this is a projection of the WPState edge graph, provided
    for tests and graph tooling only. Production edge-legality questions go
    through ``wp_state_for(from).may_transition_to(to)`` — never this set.
    """
    edges: set[tuple[str, str]] = set()
    for lane in Lane:
        state = wp_state_for(lane)
        for target in state.allowed_targets():
            edges.add((lane.value, target.value))
    return frozenset(edges)


# Non-authoritative derived projection (see module docstring / I1). Do NOT use
# this as a gate in production code; it exists for tests and graph tooling.
ALLOWED_TRANSITIONS: frozenset[tuple[str, str]] = _derive_allowed_transitions()


def resolve_lane_alias(lane: str) -> str:
    """Resolve alias to canonical lane name. Returns input if not an alias."""
    normalized = lane.strip().lower()
    resolved: str = LANE_ALIASES.get(normalized, normalized)
    return resolved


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
) -> tuple[bool, str | None]:
    """Validate a lane transition under ``lifecycle``. Returns ``(ok, error_message)``.

    Resolves aliases to canonical lanes, then decides the move by the Mission's
    lifecycle (module docstring). ``readiness`` is the shell's dependency verdict,
    which the ``dependency-ready`` guard reads; ``None`` passes, as
    ``ctx.dependency_ready`` ``None`` does for a legacy Mission (C-004 fail-open).
    ``wp_id`` is the Work Package moved; ``asset_verdicts`` the asset guards run before
    the write (``None`` when this door ran none). Nothing here runs a guard's code.
    """
    from runtime.next.lifecycle_definition import LegacyLifecycle  # noqa: PLC0415 -- the runtime package loads the CLI one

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

    if isinstance(lifecycle, LegacyLifecycle):
        return lifecycle.check_move(source.value, target.value, ctx)
    return _check_recorded_move(lifecycle, source, target, ctx, _MoveFacts(readiness, wp_id, asset_verdicts))


@dataclass(frozen=True)
class _MoveFacts:
    """What the caller holds about the move beyond its ``GuardContext``."""

    readiness: DependencyReadiness | None
    wp_id: str | None
    asset_verdicts: AssetGuardVerdicts | None


def _check_recorded_move(
    lifecycle: RecordedLifecycle,
    source: Lane,
    target: Lane,
    ctx: GuardContext,
    facts: _MoveFacts,
) -> tuple[bool, str | None]:
    """A move in a Mission with a recorded lifecycle: integrity, then edge, then the edge's guards."""
    refusal = integrity_refusal(source, target, ctx)
    if refusal is not None:
        return False, refusal
    if target.value not in lifecycle.state_ids:
        return False, f"Illegal transition: {source.value} -> {target.value}: {target.value!r} is not a state of the lifecycle {lifecycle.id!r}"
    if ctx.force:
        # Force (with actor and reason, checked above) bridges a missing edge and the guards, as it always has.
        return True, None
    if source == Lane.GENESIS:
        # The seed: a work package enters its lifecycle at the authored ``initial`` state (FR-003).
        if target.value == lifecycle.initial:
            return True, None
        return False, f"Illegal transition: {source.value} -> {target.value}: the lifecycle {lifecycle.id!r} starts a work package in {lifecycle.initial!r}"
    edge = lifecycle.edges.get((source.value, target.value))
    if edge is None:
        return False, f"Illegal transition: {source.value} -> {target.value} is not an edge of the lifecycle {lifecycle.id!r}"
    return _guards_verdict(lifecycle, source, target, edge.event, edge.guards, ctx, facts)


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
    )
    allowed, refusals = decide(evaluate(entry, lifecycle.guards[entry.ref], inputs) for entry in entries)
    if allowed:
        return True, None
    named = "; ".join(outcome.describe() for outcome in refusals)
    # contracts/cli.md: the GUARD_* codes name an asset guard's outcome; a built-in's refusal keeps its old form.
    codes = ", ".join(refusal_codes(outcome for outcome in refusals if lifecycle.guards[outcome.guard].asset is not None))
    lead = f"[{codes}] " if codes else ""
    return False, f"{lead}Transition {_edge_name(source, target, event)} refused by the lifecycle {lifecycle.id!r}: {named}"


def lifecycle_allows_edge(lifecycle: RecordedLifecycle, from_lane: str, to_lane: str) -> bool:
    """Whether ``from_lane -> to_lane`` is an unforced edge of ``lifecycle`` (structure only, no guard).

    The edge question for readers that audit or explain moves: a recorded lifecycle's
    edges, plus the seed from ``genesis`` into its ``initial`` state; for a Mission
    without one, the incumbent machine's edges (``LegacyLifecycle.allows_edge``).
    """
    from runtime.next.lifecycle_definition import LegacyLifecycle  # noqa: PLC0415 -- the runtime package loads the CLI one

    resolved_from = resolve_lane_alias(from_lane)
    resolved_to = resolve_lane_alias(to_lane)
    if isinstance(lifecycle, LegacyLifecycle):
        return lifecycle.allows_edge(resolved_from, resolved_to)
    if resolved_from == Lane.GENESIS.value:
        return resolved_to == lifecycle.initial
    return (resolved_from, resolved_to) in lifecycle.edges


def _run_guard(
    from_lane: str,
    to_lane: str,
    ctx: GuardContext | None = None,
    /,
    **legacy_kwargs: Any,
) -> tuple[bool, str | None]:
    """Run the source state's entry guard for a transition (guard-only).

    Thin delegator retained for guard-equivalence tests. Builds a
    ``GuardContext`` from legacy kwargs when needed, then asks the FSM. Force
    and edge legality are NOT evaluated here — only the entry guard for the
    structurally-allowed edge (mirrors the historical guard-only contract:
    transitions with no guard, or with no edge at all, return ``(True, None)``).
    """
    if ctx is not None and legacy_kwargs:
        raise TypeError("_run_guard accepts either a GuardContext or legacy keyword arguments, not both")
    if ctx is None:
        ctx = GuardContext(**legacy_kwargs)
    elif not isinstance(ctx, GuardContext):
        raise TypeError("_run_guard expects a GuardContext or legacy keyword arguments")

    resolved_from = resolve_lane_alias(from_lane)
    resolved_to = resolve_lane_alias(to_lane)
    state = wp_state_for(Lane(resolved_from))
    target = Lane(resolved_to)
    if not state.may_transition_to(target):
        # No edge: the historical guard map had no entry, so it returned (True, None).
        return True, None
    return state.guard_for(target, ctx)
