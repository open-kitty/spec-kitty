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

from specify_cli.status.ledger_services import read_seam, write_seam

if TYPE_CHECKING:
    from openkitty_events_mission_write_client import MissionDefinition as RowMissionDefinition, MissionRow

    from specify_cli.status.read_client import History

__all__ = ["MAX_ROWS_PER_WRITE", "MissionRowType", "mission_history", "mission_row", "record_mission_rows"]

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

    A refusal is a :class:`~specify_cli.status.write_client.StatusWriteRefused` and nothing is written.
    """
    from openkitty_events_mission_write_client import MissionRowsRequest, RequestContext

    if not 1 <= len(rows) <= MAX_ROWS_PER_WRITE:
        raise ValueError(f"one write carries 1 to {MAX_ROWS_PER_WRITE} rows, not {len(rows)}")
    request = MissionRowsRequest(context=RequestContext(actor=actor), rows=list(rows), expectedPreviousEventId=expected_previous_event_id)
    ids: tuple[str, ...] = write_seam(repo_root).record_mission_rows(mission_id, request, idempotency_key=idempotency_key)
    return ids


def mission_history(repo_root: Path, mission_id: str, event_types: Sequence[MissionRowType] = (), *, order: str = "asc", limit: int | None = None) -> History:
    """The Mission's rows as served, in record order (``order="desc"`` for newest first), optionally of some types only."""
    history: History = read_seam(repo_root).mission_history(mission_id, [t.value for t in event_types], order=order, limit=limit)
    return history
