"""Core's fold of a decision's served rows into its index entry (``decisions/index_fold.py``, WP15).

The rows are supplied by hand, in the record order the service serves them; the fold is Core's
interpretation of them (which rows a decision may hold, and what entry they make).
"""

from __future__ import annotations

from typing import Any

import pytest

from specify_cli.decisions.index_fold import FoldError, fold_rows, group_decision_rows
from specify_cli.decisions.models import DecisionStatus, OriginFlow
from tests._support.decision_rows import opened_payload, served_row

pytestmark = [pytest.mark.unit, pytest.mark.fast]

MISSION_ID = "01KTESTM1SS10N1D000000F01D"
DID = "01KTESTDEC1S10N00000000001"
_LATER = "2026-12-28T10:00:00+00:00"


def _close(kind: str, **fields: Any) -> Any:
    common = {
        "origin_surface": "planning_interview",
        "decision_point_id": DID,
        "run_id": DID,
        "mission_slug": "demo",
        "mission_type": "software-dev",
        "state_entered_at": _LATER,
    }
    if kind == "DecisionPointResolved":
        common |= {"terminal_outcome": "resolved", "final_answer": "1-5", "resolved_by": "bob"}
    elif kind == "DecisionPointDeferred":
        common |= {"rationale": "later", "deferred_by": "bob"}
    else:
        common |= {"rationale": "moot", "canceled_by": "bob"}
    return served_row(kind, MISSION_ID, common | fields)


def _fold(*served: Any) -> Any:
    (rows,) = group_decision_rows(served).values()
    return fold_rows(rows)


def test_an_opening_folds_to_an_open_entry() -> None:
    entry = _fold(served_row("DecisionPointOpened", MISSION_ID, opened_payload(DID)))

    assert entry.status is DecisionStatus.OPEN
    assert (entry.decision_id, entry.mission_id, entry.origin_flow, entry.step_id, entry.opened_by) == (DID, MISSION_ID, OriginFlow.SPECIFY, "step-1", "alice")
    assert entry.options == ("1-5", "6-20")


@pytest.mark.parametrize(
    ("kind", "status", "closer"),
    [
        ("DecisionPointResolved", DecisionStatus.RESOLVED, "bob"),
        ("DecisionPointDeferred", DecisionStatus.DEFERRED, "bob"),
        ("DecisionPointCanceled", DecisionStatus.CANCELED, "bob"),
    ],
)
def test_each_close_row_folds_to_its_status(kind: str, status: DecisionStatus, closer: str) -> None:
    entry = _fold(served_row("DecisionPointOpened", MISSION_ID, opened_payload(DID)), _close(kind))

    assert entry.status is status
    assert entry.resolved_by == closer
    assert entry.resolved_at is not None and entry.resolved_at.isoformat() == _LATER
    assert entry.final_answer == ("1-5" if status is DecisionStatus.RESOLVED else None)


def test_a_deferral_then_a_resolution_folds_to_resolved() -> None:
    entry = _fold(served_row("DecisionPointOpened", MISSION_ID, opened_payload(DID)), _close("DecisionPointDeferred"), _close("DecisionPointResolved"))

    assert entry.status is DecisionStatus.RESOLVED and entry.final_answer == "1-5"


@pytest.mark.parametrize(
    "closes",
    [("DecisionPointResolved", "DecisionPointDeferred"), ("DecisionPointResolved", "DecisionPointResolved"), ("DecisionPointCanceled", "DecisionPointResolved")],
)
def test_a_close_the_reopen_rule_does_not_allow_refuses(closes: tuple[str, str]) -> None:
    with pytest.raises(FoldError):
        _fold(served_row("DecisionPointOpened", MISSION_ID, opened_payload(DID)), *(_close(kind) for kind in closes))


def test_identical_openings_fold_like_one_and_differing_openings_refuse() -> None:
    opening = opened_payload(DID)
    assert _fold(served_row("DecisionPointOpened", MISSION_ID, opening), served_row("DecisionPointOpened", MISSION_ID, opening)).status is DecisionStatus.OPEN

    with pytest.raises(FoldError):
        _fold(served_row("DecisionPointOpened", MISSION_ID, opening), served_row("DecisionPointOpened", MISSION_ID, opened_payload(DID, question="Another?")))


def test_closes_without_an_opening_refuse() -> None:
    with pytest.raises(FoldError):
        _fold(_close("DecisionPointResolved"))


def test_rows_of_other_types_and_decisions_are_grouped_apart() -> None:
    other = "01KTESTDEC1S10N00000000002"
    grouped = group_decision_rows(
        [
            served_row("DecisionPointOpened", MISSION_ID, opened_payload(DID)),
            served_row("SpecifyStarted", MISSION_ID, {"actor": "alice", "mission_slug": "demo"}),
            served_row("DecisionPointOpened", MISSION_ID, opened_payload(other, input_key="budget")),
        ]
    )

    assert sorted(grouped) == sorted([DID, other])
    assert all(len(rows) == 1 for rows in grouped.values())


@pytest.mark.parametrize("actor_type", ["human", "llm", "service"])
def test_the_kind_of_opener_survives_the_fold(actor_type: str) -> None:
    """#8870: an index rebuilt from the ledger must re-send the opening with the type the row holds."""
    entry = _fold(served_row("DecisionPointOpened", MISSION_ID, opened_payload(DID, actor_id="claude", actor_type=actor_type)))

    assert entry.opened_by_type == actor_type
