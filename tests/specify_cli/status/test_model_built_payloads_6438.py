"""The three model-built post-mission payloads (#6438), on the generated Events client's models.

``emit_mission_reopened``, ``emit_follow_up_recorded`` and ``emit_reviewer_self_approval`` build
their payload through the generated client's model for the row, so that:

* a successful emit sends exactly that model's fields (contract C-1), and
* a payload the model rejects raises *before* anything is sent (contract C-2).

Each negative case shares its fixture with a positive control (``acceptance-criteria-non-vacuity``):
the same Mission does receive a write. The negative field is one only the model constrains.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

import pytest
from pydantic import ValidationError

from specify_cli.status.lifecycle_events import emit_follow_up_recorded, emit_mission_reopened, emit_reviewer_self_approval
from tests._support.ledger_harness import PredeterminedLedger
from tests._support.mission_definition import record_mission_type

pytestmark = pytest.mark.fast

MISSION_ID = "01ARZ3NDEKTSV4RRFFQ69G5FAV"
REOPENED_AT = "2026-05-01T09:00:00+00:00"


@pytest.fixture()
def completed(tmp_path: Path, predetermined_ledger: PredeterminedLedger) -> Path:
    """A Mission that has merged (and whose ledger exists), so the post-mission guards let an emit through."""
    predetermined_ledger.started(MISSION_ID)
    feature_dir = tmp_path / "kitty-specs" / "071-completed"
    feature_dir.mkdir(parents=True)
    meta = {"mission_id": MISSION_ID, "mission_slug": feature_dir.name, "slug": feature_dir.name, "merged_at": "2026-04-02T10:00:00+00:00"}
    (feature_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    record_mission_type(feature_dir)
    return feature_dir


def _sent_payloads(ledger: PredeterminedLedger) -> list[Any]:
    return [row.actual_instance.payload for _what, _mission, request, _key in ledger.writes for row in request.rows]


@pytest.mark.parametrize("bad_reason", ["", None], ids=["empty", "none"])
def test_mission_reopened_sends_its_model_and_refuses_a_reason_the_model_refuses(
    completed: Path, predetermined_ledger: PredeterminedLedger, bad_reason: object
) -> None:
    root = completed.parents[1]
    with pytest.raises(ValidationError):
        emit_mission_reopened(completed, root, mission_slug=completed.name, reason=cast("str", bad_reason), reopened_by="tester", reopened_at=REOPENED_AT)
    assert predetermined_ledger.writes == []

    emit_mission_reopened(completed, root, mission_slug=completed.name, reason="regression", reopened_by="tester", reopened_at=REOPENED_AT)
    (payload,) = _sent_payloads(predetermined_ledger)
    assert payload.to_dict() == {"mission_slug": completed.name, "reason": "regression", "reopened_by": "tester", "reopened_at": REOPENED_AT, "cleared_merge": None}


@pytest.mark.parametrize(("follow_up_type", "reference"), [("commit", {"commit_sha": "a" * 40}), ("pr", {"pr_number": 7})])
def test_follow_up_recorded_sends_its_model_and_refuses_an_empty_recorder(
    completed: Path, predetermined_ledger: PredeterminedLedger, follow_up_type: str, reference: dict[str, Any]
) -> None:
    root = completed.parents[1]
    with pytest.raises(ValidationError):
        emit_follow_up_recorded(completed, root, mission_slug=completed.name, follow_up_type=follow_up_type, recorded_by="", **reference)
    assert predetermined_ledger.writes == []

    emit_follow_up_recorded(completed, root, mission_slug=completed.name, follow_up_type=follow_up_type, recorded_by="tester", **reference)
    (payload,) = _sent_payloads(predetermined_ledger)
    assert payload.to_dict() == {"mission_slug": completed.name, "follow_up_type": follow_up_type, "recorded_by": "tester", **reference}


def test_reviewer_self_approval_sends_its_model_and_refuses_an_empty_failure_reason(completed: Path, predetermined_ledger: PredeterminedLedger) -> None:
    root = completed.parents[1]
    fields: dict[str, Any] = {"mission_slug": completed.name, "wp_id": "WP01", "implementing_actor": "claude", "intended_reviewer": "codex", "at": REOPENED_AT}
    with pytest.raises(ValidationError):
        emit_reviewer_self_approval(completed, root, failure_reason="", **fields)
    assert predetermined_ledger.writes == []

    emit_reviewer_self_approval(completed, root, failure_reason="reviewer crashed", **fields)
    (payload,) = _sent_payloads(predetermined_ledger)
    assert payload.to_dict() == {
        "mission_slug": completed.name,
        "wp_id": "WP01",
        "implementing_actor": "claude",
        "intended_reviewer": "codex",
        "failure_reason": "reviewer crashed",
        "fallback_approved": True,
        "timestamp": REOPENED_AT,
    }
