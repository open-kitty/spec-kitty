"""A Mission's own rows, written and read through the Events services (``contracts/mission-write`` §3.4, #402).

The one route for every Mission-level writer and reader in Core (lifecycle, decisions, the ``next``
run journal, retrospectives): rows are built here as the generated client's ``MissionRow`` variants
and sent through the write seam bound to the launcher (:mod:`specify_cli.status.ledger_services`);
history is read through the read seam. Nothing here names a ledger file.

* An event type is named by the Core-local constants of :class:`MissionRowType`; each is a
  discriminator value of the generated client (checked in the tests), so a type the contract does not
  carry cannot be written.
* Every row carries ``mission_id`` (the path's) and ``definition``
  (:func:`~specify_cli.status.row_definition.mission_row_definition`).
* Core sends no ``event_id`` and no ordering data: the service mints ids and orders the ledger by
  them (receipt order). One write is one ordered group of 1 to 64 rows, all or nothing.
* The caller mints one ``Idempotency-Key`` per logical write; a retry of that write reuses it.
"""

from __future__ import annotations

import enum
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

from specify_cli.core.errors import StructuredError
from specify_cli.status.ledger_services import read_seam, write_seam
from specify_cli.status.store import StoreError

if TYPE_CHECKING:
    from openkitty_events_mission_write_client import MissionDefinition as RowMissionDefinition, MissionRow

    from specify_cli.status.read_client import History

__all__ = [
    "MAX_ROWS_PER_WRITE",
    "MissionRowRefused",
    "MissionRowType",
    "created_missions",
    "mission_history",
    "mission_row",
    "record_mission_event",
    "record_mission_events",
    "record_mission_rows",
    "require_mission_ledger",
]

#: The contract's bound on one write's rows.
MAX_ROWS_PER_WRITE = 64


class MissionRowType(enum.StrEnum):
    """The Mission-level row types Core writes or reads, by the contract's ``event_type`` value."""

    MISSION_CREATED = "MissionCreated"
    SPECIFY_STARTED = "SpecifyStarted"
    SPECIFY_COMPLETED = "SpecifyCompleted"
    PLAN_STARTED = "PlanStarted"
    PLAN_COMPLETED = "PlanCompleted"
    TASKS_STARTED = "TasksStarted"
    TASKS_COMPLETED = "TasksCompleted"
    WP_CREATED = "WPCreated"
    REVIEWER_SELF_APPROVAL = "ReviewerSelfApproval"
    MISSION_CANCELLED = "MissionCancelled"
    MISSION_REOPENED = "MissionReopened"
    FOLLOW_UP_RECORDED = "FollowUpRecorded"
    DECISION_POINT_OPENED = "DecisionPointOpened"
    DECISION_POINT_RESOLVED = "DecisionPointResolved"
    DECISION_POINT_DEFERRED = "DecisionPointDeferred"
    DECISION_POINT_CANCELED = "DecisionPointCanceled"
    MISSION_RUN_STARTED = "MissionRunStarted"
    NEXT_STEP_ISSUED = "NextStepIssued"
    NEXT_STEP_AUTO_COMPLETED = "NextStepAutoCompleted"
    DECISION_INPUT_REQUESTED = "DecisionInputRequested"
    DECISION_INPUT_ANSWERED = "DecisionInputAnswered"
    MISSION_RUN_COMPLETED = "MissionRunCompleted"
    STEP_TRANSITION_REFUSED = "StepTransitionRefused"
    RETROSPECTIVE_CAPTURED = "RetrospectiveCaptured"
    RETROSPECTIVE_CAPTURE_FAILED = "RetrospectiveCaptureFailed"
    RETROSPECTIVE_SKIPPED = "RetrospectiveSkipped"


class MissionRowRefused(StructuredError, StoreError):
    """A Mission-level row Core cannot write for this Mission; nothing was sent."""

    #: The Mission has no ``mission_id`` in ``meta.json``, and Events addresses a ledger by it.
    NO_MISSION_ID = "MISSION_ROW_NO_MISSION_ID"
    #: The Mission recorded no definition, so no row can name the one it was made under (every 4.0 Mission records one).
    NO_DEFINITION = "MISSION_ROW_NO_DEFINITION"
    #: The Mission has no ledger and the write does not start one: only ``MissionCreated`` starts a ledger (FR-004).
    #: The message names both cases: a Mission an earlier release made, and one whose ledger branch this clone does not have.
    LEDGER_NOT_FOUND = "MISSION_LEDGER_NOT_FOUND"

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.error_code = code

    def __str__(self) -> str:
        return f"{self.args[0]}\nError code: {self.error_code}."


def mission_row(event_type: MissionRowType, *, mission_id: str, at: str, definition: RowMissionDefinition, payload: Mapping[str, Any]) -> MissionRow:
    """One ``MissionRow`` variant, validated by the generated client (a malformed payload raises before any send)."""
    from openkitty_events_mission_write_client import MissionRow

    return MissionRow.from_dict(
        {
            "event_type": event_type.value,
            "mission_id": mission_id,
            "at": at,
            "definition": definition.to_dict(),
            "payload": dict(payload),
        }
    )


def record_mission_rows(
    repo_root: Path,
    mission_id: str,
    rows: Sequence[MissionRow],
    *,
    actor: str,
    idempotency_key: str,
    expected_previous_event_id: str | None = None,
) -> tuple[str, ...]:
    """Write *rows* to the Mission's ledger as one ordered group; the minted ``event_id`` of each row, in row order.

    Only ``MissionCreated`` starts a ledger (FR-004, Operator ruling 28 Dec 2026). A write whose first row is any other
    type is sent only when the read service holds the Mission's ledger; otherwise it is refused
    ``MISSION_LEDGER_NOT_FOUND`` (:class:`MissionRowRefused`) and nothing is sent. The service itself accepts any
    first row, so this door is what keeps a Mission recorded before Events 13 from growing a partial ledger.

    A service refusal is a :class:`~specify_cli.status.write_client.StatusWriteRefused` and nothing is written.
    """
    from openkitty_events_mission_write_client import MissionRowsRequest, RequestContext

    if not 1 <= len(rows) <= MAX_ROWS_PER_WRITE:
        raise ValueError(f"one write carries 1 to {MAX_ROWS_PER_WRITE} rows, not {len(rows)}")
    first = rows[0].actual_instance
    if first is None or first.event_type != MissionRowType.MISSION_CREATED.value:
        require_mission_ledger(repo_root, mission_id)
    request = MissionRowsRequest(context=RequestContext(actor=actor), rows=list(rows), expectedPreviousEventId=expected_previous_event_id)
    ids: tuple[str, ...] = write_seam(repo_root).record_mission_rows(mission_id, request, idempotency_key=idempotency_key)
    return ids


def require_mission_ledger(repo_root: Path, mission_id: str) -> None:
    """Refuse by name when the read service holds no ledger for *mission_id*; any other read refusal propagates."""
    from specify_cli.status.read_client import NO_LEDGER_REMEDY, CoreReadCode, StatusReadRefused

    try:
        read_seam(repo_root).mission_overview(mission_id)
    except StatusReadRefused as refused:
        if refused.code is not CoreReadCode.LEDGER_NOT_FOUND:
            raise
        raise MissionRowRefused(
            MissionRowRefused.LEDGER_NOT_FOUND,
            f"Mission {mission_id} has no ledger in the Events services, and only `agent mission create` starts one; nothing was sent. {NO_LEDGER_REMEDY}",
        ) from None


def mission_history(repo_root: Path, mission_id: str, event_types: Sequence[MissionRowType] = (), *, order: str = "asc", limit: int | None = None) -> History:
    """The Mission's rows as served, in record order (``order="desc"`` for newest first), optionally of some types only."""
    history: History = read_seam(repo_root).mission_history(mission_id, [t.value for t in event_types], order=order, limit=limit)
    return history


def created_missions(repo_root: Path, mid8: str) -> tuple[Any, ...]:
    """The served ``MissionCreated`` row of each Mission whose id starts with *mid8* (ordinarily none or one).

    For a reader that knows a Mission only by its directory or branch name, which carry the mid8 and not the id.
    """
    created: list[Any] = []
    for mission_id in read_seam(repo_root).mission_ids():
        if mission_id.startswith(mid8):
            history = mission_history(repo_root, mission_id, [MissionRowType.MISSION_CREATED])
            created.extend(item.row.actual_instance for item in history.rows)
    return tuple(created)


def record_mission_events(
    feature_dir: Path,
    repo_root: Path,
    events: Sequence[tuple[MissionRowType, Mapping[str, Any]]],
    *,
    actor: str,
    at: str | None = None,
    idempotency_key: str | None = None,
    expected_previous_event_id: str | None = None,
) -> tuple[str, ...]:
    """Write *events* (type and payload) for the Mission in *feature_dir* as one ordered group; each row's ``event_id``.

    The rows are addressed by the Mission's ``mission_id`` (``meta.json``) and name the definition the Mission
    recorded at create (:func:`~specify_cli.status.row_definition.mission_row_definition`). A Mission without either
    is refused by name before anything is sent; no marker is guessed. One call is one logical write, all or nothing:
    its ``Idempotency-Key`` (``<mission_id>:<ULID>``) is minted here, and the seam reuses it on every retry. A writer
    whose rows are fixed by its own record (same payloads and *at* on every attempt) may name the key instead, so a
    later command repeating the write is answered with the first write's ids. ``expected_previous_event_id`` names
    the Mission-level row the write must follow; the service refuses it (``MISSION_ROW_MOVED``) when another is last.
    """
    from ulid import ULID

    from kernel.clock import now_utc_iso
    from runtime.next.mission_definition import frozen_definition
    from specify_cli.mission_metadata import resolve_mission_identity
    from specify_cli.status.row_definition import mission_row_definition

    mission_id = resolve_mission_identity(feature_dir).mission_id
    if not mission_id:
        raise MissionRowRefused(MissionRowRefused.NO_MISSION_ID, f"{feature_dir.name}: meta.json names no mission_id, so the Mission has no ledger")
    recorded = frozen_definition(feature_dir)
    if recorded is None:
        raise MissionRowRefused(MissionRowRefused.NO_DEFINITION, f"{feature_dir.name}: the Mission recorded no definition, so its rows cannot name one")
    definition = mission_row_definition(recorded)
    recorded_at = at or now_utc_iso()
    rows = [mission_row(event_type, mission_id=mission_id, at=recorded_at, definition=definition, payload=payload) for event_type, payload in events]
    return record_mission_rows(
        repo_root,
        mission_id,
        rows,
        actor=actor,
        idempotency_key=idempotency_key or f"{mission_id}:{ULID()}",
        expected_previous_event_id=expected_previous_event_id,
    )


def record_mission_event(
    feature_dir: Path,
    repo_root: Path,
    event_type: MissionRowType,
    payload: Mapping[str, Any],
    *,
    actor: str,
    at: str | None = None,
    idempotency_key: str | None = None,
) -> str:
    """Write one Mission-level row (:func:`record_mission_events` with one event); its minted ``event_id``."""
    (event_id,) = record_mission_events(feature_dir, repo_root, [(event_type, payload)], actor=actor, at=at, idempotency_key=idempotency_key)
    return event_id
