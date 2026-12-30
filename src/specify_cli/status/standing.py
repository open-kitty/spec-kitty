"""Where a work package stands towards incorporation, read from its Mission's recorded lifecycle (Charter ADR-0099).

Whether a work package's work may be, was, or must not be incorporated is what the lifecycle's
author declared, never what a state happens to be called:

* a state an ``executor_action: land`` edge leaves is **accepted**: its work is ready to land;
* a state such an edge enters is **landed**, when the work package's record shows the landing;
* a state that declares ``incorporation: excluded`` keeps its work out, whether the work ended
  there (**excluded**) or only waits there (**on hold**);
* a terminal state that is none of these has **ended** with its work undeclared, and undeclared
  is no permission: consolidation refuses a branch that holds such work;
* in a lifecycle that declares no ``land`` at all, a terminal state that does not exclude has
  **concluded**: its work is finished, and nothing incorporates it;
* every other state is **open**.

An operator who discontinued a work package (:mod:`specify_cli.status.operator_acts`) overrides all of
these but a recorded landing: the work package is **discontinued**, keeps its state, and its work stays out.

:func:`standing_of` is pure. The served status records its answer on each work package's row
under :data:`INCORPORATION_KEY` (``served_status.served_snapshot``), so consolidation, the lane
checks and acceptance read one answer. A row without the key was served for a Mission whose recorded
lifecycle could not be read: :func:`recorded_standing` answers ``None``, which no reader may take for any standing.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from specify_cli.status_lanes import has_operator_provenance

if TYPE_CHECKING:
    from runtime.next.lifecycle_definition import MissionWork, RecordedLifecycle

__all__ = [
    "DEPENDENCY_KEY",
    "INCORPORATION_KEY",
    "STAGE_KEY",
    "Standing",
    "WorkStage",
    "accepted_states",
    "delivers",
    "ends_unlanded",
    "finishes",
    "has_ended",
    "is_accepted",
    "is_discontinued",
    "is_delivered",
    "is_finished",
    "is_kept_out",
    "is_undeclared",
    "landing_needs_history",
    "recorded_stage",
    "recorded_standing",
    "satisfies_dependency",
    "stage_of",
    "standing_of",
    "unfinished_wp_ids",
    "unlanded_wp_ids",
    "will_not_land",
]

#: The key of a served work-package row that carries its :class:`Standing`.
INCORPORATION_KEY = "incorporation"

#: The key of a served row that says whether its work package satisfies one that depends on it, by the config of
#: the recorded ``dependency-ready`` guard. Absent when the lifecycle configures none.
DEPENDENCY_KEY = "satisfies_dependency"

#: The key of a served row that carries its :class:`WorkStage`.
STAGE_KEY = "stage"


class Standing(StrEnum):
    """Where one work package stands towards incorporation (see the module docstring)."""

    OPEN = "open"
    ACCEPTED = "accepted"
    LANDED = "landed"
    EXCLUDED = "excluded"
    ON_HOLD = "on_hold"
    ENDED = "ended"
    CONCLUDED = "concluded"
    DISCONTINUED = "discontinued"


class WorkStage(StrEnum):
    """How far one work package is, by what the Mission's own steps do with it.

    For the readers that report progress (the boards, the counts, the weighted readiness). It decides no move,
    and nothing is read from a state's name.
    """

    NOT_STARTED = "not_started"  #: in the lifecycle's initial state
    CLAIMED = "claimed"  #: on the way from there to where the claiming step does its work
    WORKING = "working"  #: where that work is done
    WAITING = "waiting"  #: handed over, for a reviewing step to take up
    REVIEWING = "reviewing"  #: held by a reviewing step
    APPROVED = "approved"  #: approved, or ready to land
    FINISHED = "finished"  #: its end reached, with the work delivered
    HELD = "held"  #: waiting where no step takes it up, or in a state that keeps its work out (the foundation's ``blocked``)
    DROPPED = "dropped"  #: ended without being delivered
    UNDER_WAY = "under_way"  #: past the initial state of a Mission whose steps move no work package, so nothing more is known


#: The standings whose work the claim credits: accepted, or already landed.
_CREDITED = frozenset({Standing.ACCEPTED, Standing.LANDED})
#: The standings of work that must not land: its author, or an operator, keeps it out.
_KEPT_OUT = frozenset({Standing.EXCLUDED, Standing.ON_HOLD, Standing.DISCONTINUED})
#: The standings that deliver something to the Mission.
_DELIVERED = _CREDITED | {Standing.CONCLUDED}
#: The standings of work that ended without landing: an acceptable end only with an operator's reason.
_ENDS_UNLANDED = frozenset({Standing.EXCLUDED, Standing.ENDED, Standing.DISCONTINUED})

#: The standings no further work follows, whether the work landed or not.
_ENDS = _ENDS_UNLANDED | {Standing.LANDED, Standing.CONCLUDED}


def accepted_states(lifecycle: RecordedLifecycle) -> frozenset[str]:
    """The states a ``land`` edge leaves: a move into one is the acceptance of a work package's work.

    Empty for a lifecycle that declares no ``land``, which consolidation refuses by name before it asks.
    """
    return frozenset(source for source, _target in lifecycle.land_edges())


def landing_needs_history(lifecycle: RecordedLifecycle, states: Collection[str]) -> bool:
    """Whether the state alone cannot tell if a work package in one of *states* landed.

    It cannot when a landing's target can also be entered without landing, or when a terminal state
    can be reached after one. The released lifecycles have neither, so no history is read for them.
    """
    lands = set(lifecycle.land_edges())
    targets = {target for _source, target in lands}
    if any(target in targets and (source, target) not in lands for source, target in lifecycle.edges if target in states):
        return True
    leaves_landed = any(source in targets for source, _target in lifecycle.edges)
    return leaves_landed and bool(lifecycle.terminal_states.intersection(states) - targets)


def _landed_by_record(lifecycle: RecordedLifecycle, moves: Iterable[tuple[str, str]]) -> bool:
    """Whether *moves* (``(from, to)``, in record order) show a landing that later work did not reopen."""
    lands = set(lifecycle.land_edges())
    targets = {target for _source, target in lands}
    landed = False
    for move in moves:
        if move in lands:
            landed = True
        elif move[1] not in targets and move[1] not in lifecycle.terminal_states:
            landed = False
    return landed


def standing_of(lifecycle: RecordedLifecycle, state: str, moves: Iterable[tuple[str, str]] | None = None) -> Standing:
    """The standing of a work package in *state* of *lifecycle*.

    *moves* are its recorded transitions, given when :func:`landing_needs_history` asked for them;
    without them the state decides.
    """
    lands = lifecycle.land_edges()
    if state in accepted_states(lifecycle):
        return Standing.ACCEPTED
    terminal = state in lifecycle.terminal_states
    enters = any(target == state for _source, target in lands)
    if (enters or terminal) and (enters if moves is None else _landed_by_record(lifecycle, moves)):
        return Standing.LANDED
    if state in lifecycle.excluded_states:
        return Standing.EXCLUDED if terminal else Standing.ON_HOLD
    if terminal:
        return Standing.ENDED if lands else Standing.CONCLUDED
    return Standing.OPEN


def recorded_standing(row: Mapping[str, Any] | None) -> Standing | None:
    """The standing a served *row* carries; ``None`` for no row, or one served without a readable lifecycle."""
    value = (row or {}).get(INCORPORATION_KEY)
    return Standing(value) if value is not None else None


def stage_of(work: MissionWork, state: str, standing: Standing) -> WorkStage:
    """The stage of a work package in *state* of *work*'s lifecycle that stands at *standing*."""
    if standing in (Standing.LANDED, Standing.CONCLUDED):
        return WorkStage.FINISHED
    if standing in _ENDS_UNLANDED:
        return WorkStage.DROPPED
    if standing is Standing.ACCEPTED or state in work.approval_states():
        return WorkStage.APPROVED
    if state == work.initial:
        return WorkStage.NOT_STARTED
    if standing is Standing.ON_HOLD:
        return WorkStage.HELD
    if state in work.held_states():
        return WorkStage.REVIEWING
    if state in work.awaiting_states():
        return WorkStage.WAITING
    if state in work.working_states():
        return WorkStage.CLAIMED if work.starts_from(state) else WorkStage.WORKING
    return WorkStage.HELD if any(step.moves for step in work.steps) else WorkStage.UNDER_WAY


def recorded_stage(row: Mapping[str, Any] | None) -> WorkStage | None:
    """The stage a served *row* carries; ``None`` for no row, or one served without a readable lifecycle."""
    value = (row or {}).get(STAGE_KEY)
    return WorkStage(value) if value is not None else None


def is_accepted(row: Mapping[str, Any] | None) -> bool:
    """Whether the work of the work package in *row* is accepted, or landed: the one membership test of the consolidation claim."""
    return recorded_standing(row) in _CREDITED


def is_kept_out(row: Mapping[str, Any] | None) -> bool:
    """Whether *row*'s state declares ``incorporation: excluded``, or an operator discontinued its work package."""
    return recorded_standing(row) in _KEPT_OUT


def is_discontinued(row: Mapping[str, Any] | None) -> bool:
    """Whether an operator discontinued the work package in *row*: its work is neither handed out, moved nor landed."""
    return recorded_standing(row) is Standing.DISCONTINUED


def is_undeclared(row: Mapping[str, Any] | None) -> bool:
    """Whether the work in *row* ended with nothing said about its incorporation, which is no permission to incorporate it."""
    return recorded_standing(row) is Standing.ENDED


def will_not_land(row: Mapping[str, Any] | None) -> bool:
    """Whether consolidation does not land the work of *row* from the state it is in: kept out, or ended undeclared."""
    return is_kept_out(row) or is_undeclared(row)


def has_ended(row: Mapping[str, Any] | None) -> bool:
    """Whether nothing more is done to the work in *row*: it landed, concluded, or ended without landing."""
    return recorded_standing(row) in _ENDS


def ends_unlanded(standing: Standing) -> bool:
    """Whether work in *standing* ended without landing, which is an acceptable end only with an operator's reason."""
    return standing in _ENDS_UNLANDED


def delivers(standing: Standing | None) -> bool:
    """Whether work in *standing* finished with something the Mission delivers."""
    return standing in _DELIVERED


def finishes(standing: Standing | None, *, operator_reason: bool) -> bool:
    """Whether work in *standing* reached an acceptable end.

    Accepted, landed and concluded work did. Work that ended without landing did when an operator
    gave the reason (*operator_reason*). Open work, work on hold and an unknown standing did not.
    """
    return delivers(standing) or (standing in _ENDS_UNLANDED and operator_reason)


def is_delivered(row: Mapping[str, Any] | None) -> bool:
    """Whether the work package in *row* finished with work the Mission delivers."""
    return delivers(recorded_standing(row))


def is_finished(row: Mapping[str, Any] | None) -> bool:
    """Whether the work package in *row* reached an acceptable end (:func:`finishes`)."""
    return finishes(recorded_standing(row), operator_reason=has_operator_provenance(row))


def satisfies_dependency(row: Mapping[str, Any] | None) -> bool:
    """Whether the work package in *row* satisfies one that depends on it.

    The Mission's lifecycle decides, where its ``dependency-ready`` guard names the states that do
    (:data:`DEPENDENCY_KEY`); otherwise an acceptable end does (:func:`is_finished`).
    """
    declared = (row or {}).get(DEPENDENCY_KEY)
    return is_finished(row) if declared is None else bool(declared)


def unlanded_wp_ids(work_packages: Mapping[str, Mapping[str, Any]]) -> frozenset[str]:
    """The work packages whose work consolidation does not land (:func:`will_not_land`), whatever their state is called."""
    return frozenset(wp_id for wp_id, row in work_packages.items() if will_not_land(row))


def unfinished_wp_ids(work_packages: Mapping[str, Mapping[str, Any]], *, expected: Collection[str] = ()) -> list[str]:
    """The work packages of *work_packages*, and of *expected*, that reached no acceptable end; one with no row is unfinished."""
    missing = {wp_id for wp_id, row in work_packages.items() if not is_finished(row)}
    return sorted(missing.union(wp_id for wp_id in expected if wp_id not in work_packages))
