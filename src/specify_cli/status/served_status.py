"""Core's status models, read from the projections the Events read service serves (FR-001, FR-021; #6195).

The one mapping from the read contract (``contracts/mission-status``) to :class:`StatusSnapshot` and
:class:`EventStream`. It folds nothing: a work package's state, slots, subtasks and recorded review are the
service's, and history keeps the order it is served in (record order, by ``event_id``).

* :func:`served_snapshot` -- one ``MissionOverview`` as Core's snapshot;
* :func:`served_stream` -- the work-package history as Core's transitions and annotations;
* :func:`served_rows` / :func:`follow_served_rows` -- that history as served, once or as it grows.

Both address the ledger by the ``mission_id`` that *feature_dir*'s ``meta.json`` records. A Mission without a
ledger is ``MISSION_LEDGER_NOT_FOUND``, never an empty status.
"""

from __future__ import annotations

import time
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

from specify_cli.mission_metadata import MissionIdentity, resolve_mission_identity
from specify_cli.status.ledger_services import read_seam
from specify_cli.status._mission_home import mission_home
from specify_cli.status.mission_rows import MissionRowRefused
from specify_cli.status.operator_acts import discontinuations
from specify_cli.status_lanes import has_operator_provenance
from specify_cli.status.standing import (
    DEPENDENCY_KEY,
    INCORPORATION_KEY,
    STAGE_KEY,
    Standing,
    ends_unlanded,
    landing_needs_history,
    recorded_standing,
    stage_of,
    standing_of,
)
from specify_cli.status.work_states import work_states
from specify_cli.status.reducer import REVIEW_RESULT_EVENT, REVIEW_RESULT_SUPERSEDED
from specify_cli.status.models import (
    NON_DISPLAY_LANES,
    EventStream,
    InnerStateChanged,
    Lane,
    StatusEvent,
    StatusSnapshot,
    actor_identity_str,
    decode_actor,
    is_migration_actor,
)

if TYPE_CHECKING:
    from runtime.next.lifecycle_definition import MissionWork

    from openkitty_events_mission_status_client import LastTransition, MissionOverview, WorkPackageHistoryItem, WorkPackageState

    from specify_cli.status.read_client import Anomaly

__all__ = ["follow_served_rows", "mission_id_of", "served_anomalies", "served_rows", "served_snapshot", "served_stream"]

#: How long :func:`follow_served_rows` waits between two reads.
FOLLOW_INTERVAL_SECONDS = 1.0

#: Core's slot name of each served slot. ``implementer`` is Core's ``implementer_of_record``.
_SLOTS = {
    "agent": "agent",
    "agent_profile": "agent_profile",
    "agent_profile_version": "agent_profile_version",
    "assignee": "assignee",
    "implementer": "implementer_of_record",
    "model": "model",
    "provider": "provider",
    "role": "role",
    "shell_pid": "shell_pid",
    "shell_pid_created_at": "shell_pid_created_at",
}
#: The claim slots a release clears together.
_CLAIM_SLOTS = ("agent", "shell_pid", "shell_pid_created_at")
#: Core's name of "no state held": the first transition of a work package is served with ``from_lane: null``.
_NO_STATE = Lane.GENESIS.value


def _refuse_missing_worktree(feature_dir: Path) -> None:
    """Refuse by the restoring command when the Mission's files are absent because its own worktree is (#7909)."""
    from mission_runtime import missing_mission_worktree
    from specify_cli.core.paths import get_main_repo_root

    if (feature_dir / "meta.json").exists():
        return
    missing = missing_mission_worktree(get_main_repo_root(feature_dir.parent.parent), feature_dir.name)
    if missing is not None:
        raise MissionRowRefused(missing.error_code, str(missing)) from missing


def _identity(feature_dir: Path) -> tuple[MissionIdentity, str]:
    identity = resolve_mission_identity(mission_home(feature_dir, "meta.json"))
    if not identity.mission_id:
        _refuse_missing_worktree(feature_dir)
        raise MissionRowRefused(MissionRowRefused.NO_MISSION_ID, f"{feature_dir.name}: meta.json names no mission_id, so the Mission has no ledger")
    return identity, identity.mission_id


def mission_id_of(feature_dir: Path) -> str:
    """The ``mission_id`` the Mission's ledger is addressed by; refused by name when ``meta.json`` records none."""
    return _identity(feature_dir)[1]


def served_anomalies(feature_dir: Path) -> tuple[Anomaly, ...]:
    """Every anomaly the read service reports in the Mission's work-package history."""
    anomalies: tuple[Anomaly, ...] = read_seam(feature_dir).wp_history(mission_id_of(feature_dir)).anomalies
    return anomalies


def served_snapshot(feature_dir: Path) -> StatusSnapshot:
    """The Mission's current status, as the read service projects it."""
    from specify_cli.status.read_client import require_read_ledger

    identity, mission_id = _identity(feature_dir)
    overview: MissionOverview = read_seam(feature_dir).mission_overview(mission_id)
    require_read_ledger(overview, mission_id)
    last = overview.last_transition
    states = {state.wp_id: _work_package(state) for state in overview.work_packages or ()}
    stream = served_stream(feature_dir) if states else EventStream(transitions=[], annotations=[])
    work = _recorded_work(feature_dir) if states else None
    _mark_superseded_verdicts(work, stream, states)
    _mark_standings(work, stream, states, {state.wp_id: state.last_transition for state in overview.work_packages or ()})
    _mark_discontinued(stream, states)
    _mark_dependency_answers(work, states)
    _mark_stages(work, states)
    held = Counter(str(state["lane"]) for state in states.values() if "lane" in state)
    return StatusSnapshot(
        mission_slug=identity.mission_slug,
        materialized_at=last.at if last is not None else "",
        event_count=overview.transition_count or 0,
        last_event_id=last.event_id if last is not None else None,
        work_packages=states,
        summary={lane.value: held.pop(lane.value, 0) for lane in Lane if lane not in NON_DISPLAY_LANES} | dict(held),
        mission_number=str(identity.mission_number) if identity.mission_number is not None else None,
        mission_type=identity.mission_type,
    )


def _work_package(state: WorkPackageState) -> dict[str, Any]:
    """One work package's entry; a slot nobody set is left out, as is the lane of one that never moved."""
    entry: dict[str, Any] = {"force_count": state.force_count}
    if state.state is not None and state.last_transition is not None:
        entry.update(_position(state.state, state.last_transition))
    slots = {name: getattr(state.slots, served) for served, name in _SLOTS.items()}
    entry.update({name: value for name, value in slots.items() if value is not None})
    if state.subtasks:
        entry["subtasks"] = dict(state.subtasks)
    if state.review is not None:
        entry["review"] = dict(state.review)
    if state.review_result is not None:
        entry["review_result"] = dict(state.review_result.value)
        entry[REVIEW_RESULT_EVENT] = state.review_result.event_id
    return entry


def _mark_superseded_verdicts(work: MissionWork | None, stream: EventStream, states: Mapping[str, dict[str, Any]]) -> None:
    """Flag each recorded verdict from before the work package's current review cycle.

    The read service serves the last verdict recorded. A cycle starts at the latest grant to do the work, so an
    older verdict judged other work: there is none on record for what stands now. A rejection that itself hands
    the work back is the cycle's own first record and counts.
    """
    judged = {wp_id: state[REVIEW_RESULT_EVENT] for wp_id, state in states.items() if REVIEW_RESULT_EVENT in state}
    if work is None or not judged:
        return
    opening = work_states(work).opening
    granted = {event.wp_id: event.event_id for event in stream.transitions if event.to_lane in opening and not is_migration_actor(event.actor)}
    for wp_id, verdict in judged.items():
        if verdict < granted.get(wp_id, ""):
            states[wp_id][REVIEW_RESULT_SUPERSEDED] = True


def _position(lane: str, last: LastTransition) -> dict[str, Any]:
    return {
        "lane": lane,
        "actor": actor_identity_str(decode_actor(last.actor.to_dict())),
        "last_transition_at": last.at,
        "last_event_id": last.event_id,
    }


def _ending_reason(last: LastTransition) -> dict[str, Any]:
    """Why work ended without landing, and whether an operator said so."""
    return {
        "cancellation_reason": last.reason,
        "reason_source": last.reason_source or ("operator" if (last.reason or "").strip() else "synthetic"),
    }


def _recorded_work(feature_dir: Path) -> MissionWork | None:
    """What the Mission's recorded definition says of its work packages, or ``None`` when it cannot be read or has none."""
    from runtime.next.decision import mission_work_at  # noqa: PLC0415 -- the runtime package loads this one
    from runtime.next.mission_definition import FROZEN_DEFINITION_DIRNAME, MissionDefinitionError  # noqa: PLC0415

    try:
        work: MissionWork = mission_work_at(mission_home(feature_dir, FROZEN_DEFINITION_DIRNAME))
    except MissionDefinitionError:
        return None
    return work if work.lifecycle is not None else None


def _mark_standings(work: MissionWork | None, stream: EventStream, states: Mapping[str, dict[str, Any]], last: Mapping[str, LastTransition | None]) -> None:
    """Record on each row where its work package stands towards incorporation, by the Mission's recorded lifecycle (ADR-0099).

    A Mission whose recorded lifecycle cannot be read gets no standing; the readers that need one refuse by name.
    The history decides only where the state cannot tell whether a landing was recorded.
    """
    held = {wp_id: str(row["lane"]) for wp_id, row in states.items() if "lane" in row}
    lifecycle = work.lifecycle if work is not None else None
    if lifecycle is None:
        return
    moves: dict[str, list[tuple[str, str]]] | None = None
    if landing_needs_history(lifecycle, frozenset(held.values())):
        moves = {wp_id: [] for wp_id in held}
        for event in stream.transitions:
            moves.setdefault(event.wp_id, []).append((str(event.from_lane), str(event.to_lane)))
    for wp_id, state in held.items():
        standing = standing_of(lifecycle, state, moves[wp_id] if moves is not None else None)
        states[wp_id][INCORPORATION_KEY] = standing.value
        transition = last.get(wp_id)
        if ends_unlanded(standing) and transition is not None:
            states[wp_id].update(_ending_reason(transition))


def _mark_discontinued(stream: EventStream, states: Mapping[str, dict[str, Any]]) -> None:
    """Record on its row that an operator discontinued a work package, and why; work that landed stays landed."""
    for wp_id, act in discontinuations(stream.annotations).items():
        row = states.get(wp_id)
        if row is not None and recorded_standing(row) is not Standing.LANDED:
            row[INCORPORATION_KEY] = Standing.DISCONTINUED.value
            row.update(cancellation_reason=act.delta.note, reason_source="operator")


def _mark_dependency_answers(work: MissionWork | None, states: Mapping[str, dict[str, Any]]) -> None:
    """Record on each row whether it satisfies a dependency, where the lifecycle's ``dependency-ready`` guard names the states that do.

    A work package an operator discontinued keeps its state, so the operator's recorded reason satisfies instead.
    """
    declared = work.lifecycle.dependency_states() if work is not None and work.lifecycle is not None else None
    if declared is None:
        return
    satisfying, with_reason = declared
    for row in states.values():
        reasoned = row.get("lane") in with_reason or recorded_standing(row) is Standing.DISCONTINUED
        row[DEPENDENCY_KEY] = row.get("lane") in satisfying or (reasoned and has_operator_provenance(row))


def _mark_stages(work: MissionWork | None, states: Mapping[str, dict[str, Any]]) -> None:
    """Record on each row how far its work package is, by the Mission's own steps (:func:`stage_of`)."""
    if work is None:
        return
    for row in states.values():
        standing = recorded_standing(row)
        if standing is not None:
            row[STAGE_KEY] = stage_of(work, str(row["lane"]), standing).value


def served_stream(feature_dir: Path) -> EventStream:
    """The Mission's work-package history in record order; operational facts are not status and are left out."""
    identity, mission_id = _identity(feature_dir)
    items: Iterable[WorkPackageHistoryItem] = read_seam(feature_dir).wp_history(mission_id).rows
    transitions: list[StatusEvent] = []
    annotations: list[InnerStateChanged] = []
    for item in items:
        row = item.row.actual_instance.to_dict() if item.row.actual_instance is not None else {}
        kind = row.get("kind")
        if kind == "transition":
            transitions.append(_transition(item.event_id, row, identity.mission_slug))
        elif kind == "annotation":
            annotations.append(InnerStateChanged.from_dict({**row, "event_id": item.event_id, "delta": _core_delta(row["delta"])}))
    return EventStream(transitions=transitions, annotations=annotations)


def served_rows(feature_dir: Path, kind: str = "status", *, after: str | None = None) -> list[dict[str, Any]]:
    """The Mission's work-package rows (*kind* ``status``) or Mission-level rows (``mission``) as served, in record order.

    Each row carries its ``event_id``.

    *after* leaves out every row up to and including that ``event_id``: record order is ``event_id`` order.
    """
    _, mission_id = _identity(feature_dir)
    seam = read_seam(feature_dir)
    history = seam.mission_history(mission_id, []) if kind == "mission" else seam.wp_history(mission_id)
    return [
        {"event_id": item.event_id, **item.row.actual_instance.to_dict()}
        for item in history.rows
        if item.row.actual_instance is not None and (after is None or item.event_id > after)
    ]


def follow_served_rows(
    feature_dir: Path, kind: str = "status", *, after: str | None = None, sleep_fn: Callable[[float], None] = time.sleep
) -> Iterator[dict[str, Any]]:
    """:func:`served_rows`, then every row recorded later, without end. A refused read raises."""
    while True:
        for row in served_rows(feature_dir, kind, after=after):
            after = row["event_id"]
            yield row
        sleep_fn(FOLLOW_INTERVAL_SECONDS)


def _transition(event_id: str, row: Mapping[str, Any], mission_slug: str) -> StatusEvent:
    event: StatusEvent = StatusEvent.from_dict({**row, "event_id": event_id, "mission_slug": mission_slug, "from_lane": row.get("from_lane") or _NO_STATE})
    return event


def _core_delta(served: Mapping[str, Any]) -> dict[str, Any]:
    """A served delta in Core's vocabulary: cleared claim slots are a release, a cleared ``review`` the release sentinel."""
    delta = {name: value for name, value in served.items() if value is not None and name != "implementer"}
    if any(name in served and served[name] is None for name in _CLAIM_SLOTS):
        delta["release_runtime_claim"] = True
    if "review" in served and served["review"] is None:
        delta["review"] = dict.fromkeys(("at", "actor", "wp_id", "reason"), "")
    return delta
