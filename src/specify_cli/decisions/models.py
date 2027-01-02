"""Pydantic v2 models and enums for the Decision Moment ledger.

Defines OriginFlow, DecisionStatus, DecisionErrorCode enums and
the frozen IndexEntry / DecisionIndex models used by both the store
and the service layer.  Also defines DecisionOpenResponse and
DecisionTerminalResponse for CLI output contracts.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, SerializerFunctionWrapHandler, model_serializer, model_validator

from kernel.clock import datetime


__all__ = [
    "OriginFlow",
    "DecisionStatus",
    "ActorType",
    "DecisionError",
    "DecisionErrorCode",
    "IndexEntry",
    "DecisionIndex",
    "DecisionOpenResponse",
    "DecisionTerminalResponse",
    "logical_key",
]


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class OriginFlow(StrEnum):
    """The CLI workflow that opened this decision.

    ``CHARTER`` is kept so that records opened by earlier releases still read; Core opens
    no new charter decision (``decision open`` refuses it, Operation Afterimage R5).
    """

    CHARTER = "charter"
    SPECIFY = "specify"
    PLAN = "plan"


class DecisionStatus(StrEnum):
    """Lifecycle state of a decision moment."""

    OPEN = "open"
    RESOLVED = "resolved"
    DEFERRED = "deferred"
    CANCELED = "canceled"


class ActorType(StrEnum):
    """What kind of actor opened a decision: the values the Events contract accepts for ``actor_type``."""

    HUMAN = "human"
    LLM = "llm"
    SERVICE = "service"


class DecisionErrorCode(StrEnum):
    """Machine-readable error codes for decision service failures."""

    MISSING_STEP_OR_SLOT = "DECISION_MISSING_STEP_OR_SLOT"
    ALREADY_CLOSED = "DECISION_ALREADY_CLOSED"
    EVENT_REPAIR_FAILED = "DECISION_EVENT_REPAIR_FAILED"
    TERMINAL_CONFLICT = "DECISION_TERMINAL_CONFLICT"
    NOT_FOUND = "DECISION_NOT_FOUND"
    MISSION_NOT_FOUND = "MISSION_NOT_FOUND"
    # #4848: a bounded wait on the decisions lock (resolve/defer/cancel) timed
    # out; nothing was written and the caller may retry.
    LOCK_TIMEOUT = "DECISION_LOCK_TIMEOUT"
    # Reserved-but-unused: ``decisions/service.py`` never raises this member
    # today (its only other reference is the value-only unit test in
    # ``tests/specify_cli/decisions/test_models.py``); it is kept for a future
    # verify/drift check.
    VERIFY_DRIFT = "DECISION_VERIFY_DRIFT"


# ---------------------------------------------------------------------------
# Error class
# ---------------------------------------------------------------------------


class DecisionError(Exception):
    """Structured error raised by the decisions service and the decisions lock.

    Lives here, beside :class:`DecisionErrorCode`, so ``decisions/lock.py`` can
    raise it without importing the service (#6763); ``service.DecisionError`` is
    this same class.

    Attributes:
        code: Machine-readable DecisionErrorCode.
        details: Optional dict with context (decision_id, status, etc.).
    """

    def __init__(
        self,
        code: DecisionErrorCode,
        details: dict[str, Any] | None = None,
        message: str | None = None,
    ) -> None:
        self.code = code
        self.details = details or {}
        msg = message or f"Decision error: {code.value}"
        super().__init__(msg)


# ---------------------------------------------------------------------------
# Core models
# ---------------------------------------------------------------------------


class IndexEntry(BaseModel):
    """A single decision moment record as stored in index.json."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    decision_id: str
    origin_flow: OriginFlow
    step_id: str | None = None
    slot_key: str | None = None
    input_key: Annotated[str, Field(min_length=1)]
    question: Annotated[str, Field(min_length=1)]
    options: tuple[str, ...] = ()
    status: DecisionStatus
    final_answer: str | None = None
    rationale: str | None = None
    other_answer: bool = False
    summary_json: dict[str, str] | None = None
    created_at: datetime
    resolved_at: datetime | None = None
    resolved_by: str | None = None
    opened_by: str | None = None
    opened_by_type: ActorType = ActorType.HUMAN
    mission_id: str
    mission_slug: str

    @model_validator(mode="after")
    def _step_or_slot(self) -> IndexEntry:
        """Require at least one of step_id or slot_key."""
        if not self.step_id and not self.slot_key:
            raise ValueError("step_id or slot_key required")
        return self

    @model_serializer(mode="wrap")
    def _leave_out_a_human_opener_type(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        """Write ``opened_by_type`` only when it is not ``human``, which is what an entry without it means (#8870).

        An index file without agent-opened decisions keeps its bytes, and a Core from before the
        field (it refuses keys it does not know) can still read it.
        """
        data: dict[str, Any] = handler(self)
        if data.get("opened_by_type") == ActorType.HUMAN:
            del data["opened_by_type"]
        return data


class DecisionIndex(BaseModel):
    """Container for all IndexEntry records; serializes to index.json."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    version: Literal[1] = 1
    mission_id: str
    entries: tuple[IndexEntry, ...] = ()


# ---------------------------------------------------------------------------
# Response models (wire contracts for CLI output)
# ---------------------------------------------------------------------------


class DecisionOpenResponse(BaseModel):
    """Response returned when a decision is opened (or idempotently found)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    decision_id: str
    idempotent: bool
    mission_id: str
    artifact_path: str
    #: The minted ``event_id`` of the decision's ``DecisionPointOpened`` row (``None`` for a dry run).
    event_id: str | None = None


class DecisionTerminalResponse(BaseModel):
    """Response returned when a decision reaches a terminal state."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    decision_id: str
    status: DecisionStatus
    terminal_outcome: str
    idempotent: bool
    #: The minted ``event_id`` of the row that closed the decision (``None`` for a dry run).
    event_id: str | None = None


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------


def logical_key(entry: IndexEntry) -> tuple[str, str, str | None, str]:
    """Return the idempotency key tuple for an IndexEntry.

    Returns ``(mission_id, origin_flow, step_id_or_slot_key, input_key)``.
    ``step_id`` takes precedence over ``slot_key`` when both are set.
    """
    step_or_slot: str | None = entry.step_id if entry.step_id is not None else entry.slot_key
    return (entry.mission_id, entry.origin_flow, step_or_slot, entry.input_key)
