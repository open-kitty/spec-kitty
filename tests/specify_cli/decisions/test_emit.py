"""Tests for decisions.emit: the decision rows Core sends to the Events services (WP15).

Covers what Core sends, never what the service does with it:
- the opening and each close are their own row types (Events 13), with the payload built from the index entry;
- each row is one keyed write, ``<mission_id>:<decision_id>:<event_type>``, whose ``at`` is the entry's own time;
- the Mission's recorded type is on every row; an untyped Mission is refused and nothing is sent.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from kernel.clock import UTC, datetime
from specify_cli.decisions.emit import emit_decision_opened, emit_decision_resolved
from specify_cli.decisions.models import DecisionError, DecisionErrorCode, DecisionStatus, IndexEntry, OriginFlow
from tests._support.decision_rows import decision_mission, sent_decision_rows
from tests._support.ledger_harness import PredeterminedLedger

pytestmark = [pytest.mark.unit, pytest.mark.fast]

MISSION_SLUG = "test-mission-01KPWT8PXXX"
MISSION_ID = "01KPWT8PNY8683QX3WBW6VXYM7"
ACTOR = "test-actor"
DECISION_ID = "01TTTTTTTTTTTTTTTTTTTTTTTT"
RECORDED_TYPE = "research"
_OPENED_AT = datetime(2026, 4, 23, 10, 0, 0, tzinfo=UTC)
_CLOSED_AT = datetime(2026, 4, 23, 11, 0, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _mission(tmp_path: Path) -> None:
    """The Mission records ``research`` (not ``software-dev``), so the rows can only carry it by reading the record."""
    decision_mission(tmp_path, MISSION_SLUG, mission_id=MISSION_ID, mission_type=RECORDED_TYPE)


def _entry(status: DecisionStatus = DecisionStatus.OPEN, **fields: object) -> IndexEntry:
    values: dict[str, object] = {
        "decision_id": DECISION_ID,
        "origin_flow": OriginFlow.SPECIFY,
        "step_id": "specify.q1",
        "slot_key": None,
        "input_key": "auth_strategy",
        "question": "Which auth strategy?",
        "options": ("session", "oauth2"),
        "status": status,
        "created_at": _OPENED_AT,
        "mission_id": MISSION_ID,
        "mission_slug": MISSION_SLUG,
    }
    if status is not DecisionStatus.OPEN:
        values["resolved_at"] = _CLOSED_AT
    values.update(fields)
    return IndexEntry(**values)  # type: ignore[arg-type]


def test_the_opening_is_one_keyed_write_built_from_the_entry(tmp_path: Path, decision_ledger: PredeterminedLedger) -> None:
    event_id = emit_decision_opened(tmp_path, MISSION_SLUG, decision_id=DECISION_ID, entry=_entry(), actor=ACTOR)

    (row,) = sent_decision_rows(decision_ledger)
    assert event_id
    assert (row.event_type, row.mission_id, row.idempotency_key) == ("DecisionPointOpened", MISSION_ID, f"{MISSION_ID}:{DECISION_ID}:DecisionPointOpened")
    assert row.at == _OPENED_AT.isoformat()
    assert row.payload == {
        "origin_surface": "planning_interview",
        "decision_point_id": DECISION_ID,
        "run_id": DECISION_ID,
        "mission_slug": MISSION_SLUG,
        "mission_type": RECORDED_TYPE,
        "phase": "SPECIFY",
        "origin_flow": "specify",
        "question": "Which auth strategy?",
        "options": ["session", "oauth2"],
        "input_key": "auth_strategy",
        "step_id": "specify.q1",
        "actor_id": ACTOR,
        "actor_type": "human",
        "state_entered_at": _OPENED_AT.isoformat(),
    }


def test_the_opening_step_id_falls_back_to_the_slot_key(tmp_path: Path, decision_ledger: PredeterminedLedger) -> None:
    emit_decision_opened(tmp_path, MISSION_SLUG, decision_id=DECISION_ID, entry=_entry(step_id=None, slot_key="slot.a"), actor=ACTOR)

    (row,) = sent_decision_rows(decision_ledger)
    assert row.payload["step_id"] == "slot.a"


def test_a_resolution_is_a_resolved_row(tmp_path: Path, decision_ledger: PredeterminedLedger) -> None:
    entry = _entry(DecisionStatus.RESOLVED, final_answer="oauth2", other_answer=True, rationale="team knows it", resolved_by="carol")
    emit_decision_resolved(tmp_path, MISSION_SLUG, decision_id=DECISION_ID, entry=entry, actor=ACTOR)

    (row,) = sent_decision_rows(decision_ledger)
    assert (row.event_type, row.idempotency_key, row.at) == ("DecisionPointResolved", f"{MISSION_ID}:{DECISION_ID}:DecisionPointResolved", _CLOSED_AT.isoformat())
    assert row.payload["terminal_outcome"] == "resolved"
    assert (row.payload["final_answer"], row.payload["other_answer"], row.payload["rationale"], row.payload["resolved_by"]) == (
        "oauth2",
        True,
        "team knows it",
        "carol",
    )
    assert row.payload["state_entered_at"] == _CLOSED_AT.isoformat()


@pytest.mark.parametrize(
    ("status", "row_type", "closer"),
    [(DecisionStatus.DEFERRED, "DecisionPointDeferred", "deferred_by"), (DecisionStatus.CANCELED, "DecisionPointCanceled", "canceled_by")],
)
def test_a_deferral_or_cancellation_is_its_own_row(
    tmp_path: Path, decision_ledger: PredeterminedLedger, status: DecisionStatus, row_type: str, closer: str
) -> None:
    emit_decision_resolved(tmp_path, MISSION_SLUG, decision_id=DECISION_ID, entry=_entry(status, rationale="later"), actor=ACTOR)

    (row,) = sent_decision_rows(decision_ledger)
    assert (row.event_type, row.idempotency_key) == (row_type, f"{MISSION_ID}:{DECISION_ID}:{row_type}")
    assert row.payload[closer] == ACTOR
    assert row.payload["rationale"] == "later"
    assert "terminal_outcome" not in row.payload and "final_answer" not in row.payload


def test_a_close_without_a_rationale_names_none(tmp_path: Path, decision_ledger: PredeterminedLedger) -> None:
    emit_decision_resolved(tmp_path, MISSION_SLUG, decision_id=DECISION_ID, entry=_entry(DecisionStatus.DEFERRED), actor=ACTOR)

    (row,) = sent_decision_rows(decision_ledger)
    assert row.payload["rationale"] == "no rationale"


def test_a_mission_with_no_recorded_type_is_refused_and_nothing_is_sent(tmp_path: Path, decision_ledger: PredeterminedLedger) -> None:
    meta_path = tmp_path / "kitty-specs" / MISSION_SLUG / "meta.json"
    meta_path.write_text(json.dumps({"mission_id": MISSION_ID, "mission_slug": MISSION_SLUG}), encoding="utf-8")

    with pytest.raises(DecisionError) as excinfo:
        emit_decision_opened(tmp_path, MISSION_SLUG, decision_id=DECISION_ID, entry=_entry(), actor=ACTOR)

    assert excinfo.value.code == DecisionErrorCode.MISSION_NOT_FOUND
    assert excinfo.value.details["reason"] == "mission_type_unrecorded"
    assert decision_ledger.writes == []
