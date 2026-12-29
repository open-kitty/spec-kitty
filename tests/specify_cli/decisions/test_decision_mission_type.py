"""Decision events carry the Mission's recorded type (Operation Afterimage R1).

They used to name ``software-dev`` whatever the Mission was. A research
Mission's opened event now says ``research``, and a Mission that records no
type is refused before the decision is written anywhere.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from specify_cli.decisions.models import DecisionError, DecisionErrorCode, OriginFlow
from specify_cli.decisions.service import open_decision
from tests._support.decision_rows import sent_decision_rows
from tests._support.ledger_harness import PredeterminedLedger
from tests._support.mission_definition import record_mission_type

pytestmark = [pytest.mark.unit]

MISSION_ID = "01KTESTM1SS10N1D0000000009"
MISSION_SLUG = "decision-type-mission"


def _mission_dir(repo_root: Path) -> Path:
    return repo_root / "kitty-specs" / MISSION_SLUG


def _setup(repo_root: Path, **extra: str) -> None:
    mission_dir = _mission_dir(repo_root)
    mission_dir.mkdir(parents=True, exist_ok=True)
    meta = {"mission_id": MISSION_ID, "mission_slug": MISSION_SLUG, **extra}
    (mission_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")


def _open(repo_root: Path) -> str:
    return open_decision(
        repo_root,
        MISSION_SLUG,
        origin_flow=OriginFlow.SPECIFY,
        step_id="step-scope",
        input_key="scope",
        question="Which scope?",
        options=("narrow", "wide"),
        actor="alice",
    ).decision_id


@pytest.fixture(autouse=True)
def _ledger(decision_ledger: PredeterminedLedger) -> None:
    """The Mission was made by `agent mission create`: its ledger exists."""
    decision_ledger.started(MISSION_ID)


def test_a_research_missions_opened_event_says_research(tmp_path: Path, decision_ledger: PredeterminedLedger) -> None:
    _setup(tmp_path, mission_type="research")
    record_mission_type(_mission_dir(tmp_path), "research")

    _open(tmp_path)

    assert [row.payload["mission_type"] for row in sent_decision_rows(decision_ledger)] == ["research"]


def test_a_mission_with_no_recorded_type_is_refused_before_anything_is_written(tmp_path: Path) -> None:
    _setup(tmp_path)

    with pytest.raises(DecisionError) as excinfo:
        _open(tmp_path)

    assert excinfo.value.code == DecisionErrorCode.MISSION_NOT_FOUND
    assert excinfo.value.details["reason"] == "mission_type_unrecorded"
    assert sorted(path.name for path in _mission_dir(tmp_path).iterdir()) == ["meta.json"]


def test_resolving_in_a_mission_that_records_no_type_is_refused_before_the_index_moves(tmp_path: Path, decision_ledger: PredeterminedLedger) -> None:
    """A legacy Mission with an open decision: resolve refuses before the index moves or a row is sent."""
    from specify_cli.decisions.service import resolve_decision
    from specify_cli.decisions.store import index_path

    _setup(tmp_path, mission_type="software-dev")
    record_mission_type(_mission_dir(tmp_path))
    decision_id = _open(tmp_path)
    _setup(tmp_path)  # the type disappears from meta.json
    index_before = index_path(_mission_dir(tmp_path)).read_bytes()

    with pytest.raises(DecisionError) as excinfo:
        resolve_decision(tmp_path, MISSION_SLUG, decision_id, final_answer="narrow", actor="bob")

    assert excinfo.value.details["reason"] == "mission_type_unrecorded"
    assert index_path(_mission_dir(tmp_path)).read_bytes() == index_before
    assert [row.event_type for row in sent_decision_rows(decision_ledger)] == ["DecisionPointOpened"]


def test_a_dry_run_resolve_refuses_an_untyped_mission_as_the_real_run_does(tmp_path: Path) -> None:
    """A dry run answers what the real run would: refused, not a would-succeed."""
    from specify_cli.decisions.service import resolve_decision

    _setup(tmp_path, mission_type="software-dev")
    record_mission_type(_mission_dir(tmp_path))
    decision_id = _open(tmp_path)
    _setup(tmp_path)

    with pytest.raises(DecisionError) as excinfo:
        resolve_decision(tmp_path, MISSION_SLUG, decision_id, final_answer="narrow", actor="bob", dry_run=True)

    assert excinfo.value.details["reason"] == "mission_type_unrecorded"
