"""Finishing an interrupted open (#4848 pre-PR squad folds S2 and S3).

An open that is cut off after its index entry was saved can leave the
decision without its ``DM-<id>.md`` artifact (S2) or without its
``DecisionPointOpened`` row (S3). The open retry rewrites a missing artifact
and re-sends the opening, and resolve / defer / cancel re-send the opening
under the same decisions-lock hold before they send the terminal row. Every
re-send is the same keyed write, so the service records a missing row once
and answers a landed one with its id; these tests assert what Core sends.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from specify_cli.decisions import service as _service
from specify_cli.decisions import store as _store
from specify_cli.decisions.models import DecisionOpenResponse, DecisionStatus, DecisionTerminalResponse, OriginFlow
from specify_cli.decisions.service import (
    cancel_decision,
    defer_decision,
    open_decision,
    resolve_decision,
)
from tests._support.decision_rows import decision_mission, sent_decision_rows
from tests._support.ledger_harness import PredeterminedLedger

pytestmark = [pytest.mark.unit]

MISSION_ID = "01KTESTM1SS10N1D0000000004"
MISSION_SLUG = "open-repair-mission"
_OPENED = "DecisionPointOpened"


def _mission_dir(repo_root: Path) -> Path:
    return repo_root / "kitty-specs" / MISSION_SLUG


def _setup(repo_root: Path) -> None:
    decision_mission(repo_root, MISSION_SLUG, mission_id=MISSION_ID)


def _open(repo_root: Path) -> DecisionOpenResponse:
    resp: DecisionOpenResponse = open_decision(
        repo_root,
        MISSION_SLUG,
        origin_flow=OriginFlow.SPECIFY,
        step_id="step-team-size",
        input_key="team_size",
        question="How large is the team?",
        options=("1-5", "6-20"),
        actor="alice",
    )
    return resp


def _sent_types(ledger: PredeterminedLedger) -> list[str]:
    return [r.event_type for r in sent_decision_rows(ledger)]


def _only_decision_id(repo_root: Path) -> str:
    entries = _store.load_index(_mission_dir(repo_root)).entries
    assert len(entries) == 1
    return str(entries[0].decision_id)


def _raise_oserror(*_a: Any, **_k: Any) -> None:
    raise OSError("simulated interruption")


def _interrupted_open(repo_root: Path, monkeypatch: pytest.MonkeyPatch, ledger: PredeterminedLedger) -> str:
    """Open with the row write failing: index entry and artifact saved, no row sent."""
    with monkeypatch.context() as m:
        m.setattr("specify_cli.status.mission_rows.record_mission_rows", _raise_oserror)
        with pytest.raises(OSError, match="simulated interruption"):
            _open(repo_root)
    assert sent_decision_rows(ledger) == []
    return _only_decision_id(repo_root)


def _resolve(repo_root: Path, did: str) -> DecisionTerminalResponse:
    resp: DecisionTerminalResponse = resolve_decision(repo_root, MISSION_SLUG, did, final_answer="1-5", actor="bob")
    return resp


def _defer(repo_root: Path, did: str) -> DecisionTerminalResponse:
    resp: DecisionTerminalResponse = defer_decision(repo_root, MISSION_SLUG, did, rationale="later", actor="bob")
    return resp


def _cancel(repo_root: Path, did: str) -> DecisionTerminalResponse:
    resp: DecisionTerminalResponse = cancel_decision(repo_root, MISSION_SLUG, did, rationale="not needed", actor="bob")
    return resp


_TERMINAL_CALLS: dict[str, tuple[Callable[[Path, str], DecisionTerminalResponse], str]] = {
    "resolve": (_resolve, "DecisionPointResolved"),
    "defer": (_defer, "DecisionPointDeferred"),
    "cancel": (_cancel, "DecisionPointCanceled"),
}


@pytest.mark.parametrize("verb", sorted(_TERMINAL_CALLS))
def test_terminal_verb_after_interrupted_open_sends_the_opening_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, decision_ledger: PredeterminedLedger, verb: str
) -> None:
    """Red on 581b5c46: only the terminal row was written, and it did not fold."""
    call, row_type = _TERMINAL_CALLS[verb]
    _setup(tmp_path)
    did = _interrupted_open(tmp_path, monkeypatch, decision_ledger)

    resp = call(tmp_path, did)

    assert resp.idempotent is False
    assert _sent_types(decision_ledger) == [_OPENED, row_type]
    opening = sent_decision_rows(decision_ledger)[0]
    assert opening.idempotency_key == f"{MISSION_ID}:{did}:{_OPENED}"
    assert opening.payload["actor_id"] == "alice"


def test_terminal_after_complete_open_resends_the_same_opening(tmp_path: Path, decision_ledger: PredeterminedLedger) -> None:
    """Control: the opening re-sent before the close is the open's own write (the service appends it once)."""
    _setup(tmp_path)
    _open(tmp_path)
    did = _only_decision_id(tmp_path)

    _resolve(tmp_path, did)

    sent = sent_decision_rows(decision_ledger)
    assert [r.event_type for r in sent] == [_OPENED, _OPENED, "DecisionPointResolved"]
    assert sent[0] == sent[1]


def test_terminal_verb_skips_the_opening_when_its_actor_was_not_persisted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, decision_ledger: PredeterminedLedger
) -> None:
    """A legacy entry without ``opened_by`` cannot rebuild its opening; the terminal verb still succeeds."""
    _setup(tmp_path)
    did = _interrupted_open(tmp_path, monkeypatch, decision_ledger)
    index_path = _mission_dir(tmp_path) / "decisions" / "index.json"
    index = json.loads(index_path.read_text(encoding="utf-8"))
    index["entries"][0]["opened_by"] = None
    index_path.write_text(json.dumps(index), encoding="utf-8")

    resp = _resolve(tmp_path, did)

    assert resp.idempotent is False
    assert _sent_types(decision_ledger) == ["DecisionPointResolved"]


def test_terminal_verb_reports_repair_failed_when_the_opening_write_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, decision_ledger: PredeterminedLedger
) -> None:
    """A failed opening write stops the terminal verb before its index save."""
    _setup(tmp_path)
    did = _interrupted_open(tmp_path, monkeypatch, decision_ledger)
    index_path = _mission_dir(tmp_path) / "decisions" / "index.json"
    before = index_path.read_bytes()

    with monkeypatch.context() as m:
        m.setattr("specify_cli.status.mission_rows.record_mission_rows", _raise_oserror)
        with pytest.raises(_service.DecisionError) as exc_info:
            _resolve(tmp_path, did)

    assert exc_info.value.code.value == "DECISION_EVENT_REPAIR_FAILED"
    assert index_path.read_bytes() == before
    assert _store.load_index(_mission_dir(tmp_path)).entries[0].status is DecisionStatus.OPEN


# ---------------------------------------------------------------------------
# S2: the open retry rewrites a missing artifact
# ---------------------------------------------------------------------------


def test_open_retry_after_failed_artifact_write_restores_artifact_and_sends_the_opening(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, decision_ledger: PredeterminedLedger
) -> None:
    """Red on 581b5c46: the retry wrote the row but left ``DM-<id>.md`` missing."""
    _setup(tmp_path)
    with monkeypatch.context() as m:
        m.setattr(_store, "write_artifact", _raise_oserror)
        with pytest.raises(OSError, match="simulated interruption"):
            _open(tmp_path)
    did = _only_decision_id(tmp_path)
    assert not _store.artifact_path(_mission_dir(tmp_path), did).exists()

    retry = _open(tmp_path)

    assert retry.idempotent is True and retry.event_id is not None
    assert Path(retry.artifact_path).exists()
    assert _sent_types(decision_ledger) == [_OPENED]


def test_open_retry_reports_repair_failed_when_artifact_rewrite_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, decision_ledger: PredeterminedLedger
) -> None:
    """A failing artifact rewrite on the retry is a structured repair failure that sends nothing."""
    _setup(tmp_path)
    did = _interrupted_open(tmp_path, monkeypatch, decision_ledger)
    _store.artifact_path(_mission_dir(tmp_path), did).unlink()

    with monkeypatch.context() as m:
        m.setattr(_store, "write_artifact", _raise_oserror)
        with pytest.raises(_service.DecisionError) as exc_info:
            _open(tmp_path)

    assert exc_info.value.code.value == "DECISION_EVENT_REPAIR_FAILED"
    assert sent_decision_rows(decision_ledger) == []


def test_open_retry_rewrites_a_missing_artifact(tmp_path: Path) -> None:
    _setup(tmp_path)
    first = _open(tmp_path)
    Path(first.artifact_path).unlink()

    retry = _open(tmp_path)

    assert retry.idempotent is True
    assert Path(retry.artifact_path).exists()


def test_an_opening_recorded_before_the_opener_type_is_resent_as_it_was(tmp_path: Path, decision_ledger: PredeterminedLedger) -> None:
    """A decision an agent opened before #8870 went out as ``human``; its re-send keeps that, or the keyed write would conflict."""
    mission_dir = decision_mission(tmp_path, MISSION_SLUG)
    opened = open_decision(tmp_path, MISSION_SLUG, origin_flow=OriginFlow.SPECIFY, step_id="s1", input_key="db", question="Q?", actor="claude")
    assert "opened_by_type" not in json.loads(_store.index_path(mission_dir).read_text(encoding="utf-8"))["entries"][0]

    resolve_decision(tmp_path, MISSION_SLUG, decision_id=opened.decision_id, final_answer="pg", actor="bob")

    first, resent, _close = sent_decision_rows(decision_ledger)
    assert first.payload["actor_type"] == "human"
    assert (resent.idempotency_key, resent.payload) == (first.idempotency_key, first.payload)
