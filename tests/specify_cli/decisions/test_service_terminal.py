"""T018 — Unit tests for service resolve/defer/cancel terminal command semantics.

Tests verify idempotency on exact re-call, conflict rejection on contradictory
re-call, and that each terminal outcome updates the index and artifact correctly.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from specify_cli.decisions.models import DecisionErrorCode, DecisionStatus, OriginFlow
from specify_cli.decisions.service import (
    DecisionError,
    cancel_decision,
    defer_decision,
    open_decision,
    resolve_decision,
)
from specify_cli.decisions import store as _store
from tests._support.decision_rows import decision_mission, sent_decision_rows
from tests._support.ledger_harness import PredeterminedLedger

pytestmark = [pytest.mark.unit, pytest.mark.fast]

MISSION_ID = "01KTESTM1SS10N1D000000000A"
MISSION_SLUG = "test-mission"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _mission_dir(repo_root: Path) -> Path:
    return repo_root / "kitty-specs" / MISSION_SLUG


def _setup_meta(repo_root: Path) -> None:
    """A Mission open_decision can record rows for (meta.json with a ULID id, the recorded definition)."""
    decision_mission(repo_root, MISSION_SLUG, mission_id=MISSION_ID)


def _open_decision(repo_root: Path) -> str:
    """Open a fresh decision and return its decision_id."""
    _setup_meta(repo_root)
    resp = open_decision(
        repo_root,
        MISSION_SLUG,
        origin_flow=OriginFlow.SPECIFY,
        step_id="step-1",
        input_key="team_size",
        question="How large is the team?",
        options=("1-5", "6-20", "20+"),
        actor="alice",
    )
    return resp.decision_id


def _resolve(
    repo_root: Path,
    decision_id: str,
    *,
    final_answer: str = "1-5",
    other_answer: bool = False,
    rationale: str | None = None,
    resolved_by: str | None = None,
    dry_run: bool = False,
):
    return resolve_decision(
        repo_root,
        MISSION_SLUG,
        decision_id,
        final_answer=final_answer,
        other_answer=other_answer,
        rationale=rationale,
        resolved_by=resolved_by,
        actor="alice",
        dry_run=dry_run,
    )


def _defer(repo_root: Path, decision_id: str, *, rationale: str = "not sure yet", dry_run: bool = False):
    return defer_decision(repo_root, MISSION_SLUG, decision_id, rationale=rationale, actor="alice", dry_run=dry_run)


def _cancel(repo_root: Path, decision_id: str, *, rationale: str = "no longer needed", dry_run: bool = False):
    return cancel_decision(repo_root, MISSION_SLUG, decision_id, rationale=rationale, actor="alice", dry_run=dry_run)


# ---------------------------------------------------------------------------
# T018a — resolve transitions status to RESOLVED with final_answer
# ---------------------------------------------------------------------------


def test_resolve_transitions_to_resolved(tmp_path: Path) -> None:
    did = _open_decision(tmp_path)
    resp = _resolve(tmp_path, did)

    assert resp.status == DecisionStatus.RESOLVED
    assert resp.terminal_outcome == "resolved"
    assert not resp.idempotent

    # Check index
    entry = next(e for e in _store.load_index(_mission_dir(tmp_path)).entries if e.decision_id == did)
    assert entry.status == DecisionStatus.RESOLVED
    assert entry.final_answer == "1-5"


def test_resolve_writes_artifact(tmp_path: Path) -> None:
    did = _open_decision(tmp_path)
    _resolve(tmp_path, did)
    artifact = _store.artifact_path(_mission_dir(tmp_path), did)
    assert artifact.exists()
    content = artifact.read_text()
    assert "resolved" in content


# ---------------------------------------------------------------------------
# T018b — resolve twice with identical payload is idempotent
# ---------------------------------------------------------------------------


def test_resolve_twice_same_answer_is_idempotent(tmp_path: Path, decision_ledger: PredeterminedLedger) -> None:
    """An identical retry is idempotent and re-sends the first close as the same keyed write.

    The service answers a landed keyed write with its first ids and appends nothing; Core's part is that
    the retry is that write, row and key alike.
    """
    did = _open_decision(tmp_path)
    first = _resolve(tmp_path, did)
    resp2 = _resolve(tmp_path, did)

    assert resp2.idempotent is True
    closes = [r for r in sent_decision_rows(decision_ledger) if r.event_type == "DecisionPointResolved"]
    assert len(closes) == 2
    assert closes[0] == closes[1]
    assert closes[0].idempotency_key == f"{MISSION_ID}:{did}:DecisionPointResolved"
    assert first.event_id is not None


# ---------------------------------------------------------------------------
# T018c — resolve after defer closes the decision
# ---------------------------------------------------------------------------


def test_resolve_after_defer_transitions_to_resolved(tmp_path: Path) -> None:
    did = _open_decision(tmp_path)
    _defer(tmp_path, did)

    resp = _resolve(tmp_path, did, final_answer="accept plan default")

    assert resp.status == DecisionStatus.RESOLVED
    assert resp.terminal_outcome == "resolved"
    entry = next(e for e in _store.load_index(_mission_dir(tmp_path)).entries if e.decision_id == did)
    assert entry.status == DecisionStatus.RESOLVED
    assert entry.final_answer == "accept plan default"


def test_each_close_is_its_own_row_type(tmp_path: Path, decision_ledger: PredeterminedLedger) -> None:
    """Events 13: a deferral and a cancellation are their own rows, not a resolved row with an outcome."""
    deferred = _open_decision(tmp_path)
    _defer(tmp_path, deferred, rationale="need more info")
    _resolve(tmp_path, deferred, final_answer="accept plan default")
    canceled = open_decision(
        tmp_path, MISSION_SLUG, origin_flow=OriginFlow.SPECIFY, step_id="step-2", input_key="budget", question="Budget?", actor="alice"
    ).decision_id
    _cancel(tmp_path, canceled, rationale="no longer applicable")

    closes = [(r.event_type, r.payload) for r in sent_decision_rows(decision_ledger) if r.event_type != "DecisionPointOpened"]
    assert [t for t, _ in closes] == ["DecisionPointDeferred", "DecisionPointResolved", "DecisionPointCanceled"]
    assert closes[0][1]["deferred_by"] == "alice" and closes[0][1]["rationale"] == "need more info"
    assert closes[1][1]["terminal_outcome"] == "resolved" and closes[1][1]["final_answer"] == "accept plan default"
    assert closes[2][1]["canceled_by"] == "alice" and closes[2][1]["rationale"] == "no longer applicable"


# ---------------------------------------------------------------------------
# T018d — resolve twice with different final_answer raises TERMINAL_CONFLICT
# ---------------------------------------------------------------------------


def test_resolve_twice_different_answer_raises_conflict(tmp_path: Path) -> None:
    did = _open_decision(tmp_path)
    _resolve(tmp_path, did, final_answer="1-5")

    with pytest.raises(DecisionError) as exc_info:
        _resolve(tmp_path, did, final_answer="6-20")

    assert exc_info.value.code == DecisionErrorCode.TERMINAL_CONFLICT


# ---------------------------------------------------------------------------
# T018e — defer transitions status to DEFERRED with rationale
# ---------------------------------------------------------------------------


def test_defer_transitions_to_deferred(tmp_path: Path) -> None:
    did = _open_decision(tmp_path)
    resp = _defer(tmp_path, did, rationale="need more info")

    assert resp.status == DecisionStatus.DEFERRED
    assert resp.terminal_outcome == "deferred"
    assert not resp.idempotent

    entry = next(e for e in _store.load_index(_mission_dir(tmp_path)).entries if e.decision_id == did)
    assert entry.status == DecisionStatus.DEFERRED
    assert entry.rationale == "need more info"


# ---------------------------------------------------------------------------
# T018f — cancel transitions status to CANCELED with rationale
# ---------------------------------------------------------------------------


def test_cancel_transitions_to_canceled(tmp_path: Path) -> None:
    did = _open_decision(tmp_path)
    resp = _cancel(tmp_path, did, rationale="no longer applicable")

    assert resp.status == DecisionStatus.CANCELED
    assert resp.terminal_outcome == "canceled"
    assert not resp.idempotent

    entry = next(e for e in _store.load_index(_mission_dir(tmp_path)).entries if e.decision_id == did)
    assert entry.status == DecisionStatus.CANCELED
    assert entry.rationale == "no longer applicable"


# ---------------------------------------------------------------------------
# T018g — resolve with nonexistent decision_id raises NOT_FOUND
# ---------------------------------------------------------------------------


def test_resolve_nonexistent_raises_not_found(tmp_path: Path) -> None:
    _setup_meta(tmp_path)
    with pytest.raises(DecisionError) as exc_info:
        _resolve(tmp_path, "NONEXISTENT_DECISION_ID_XXXX")

    assert exc_info.value.code == DecisionErrorCode.NOT_FOUND


def test_defer_nonexistent_raises_not_found(tmp_path: Path) -> None:
    _setup_meta(tmp_path)
    with pytest.raises(DecisionError) as exc_info:
        _defer(tmp_path, "NONEXISTENT_DECISION_ID_XXXX")

    assert exc_info.value.code == DecisionErrorCode.NOT_FOUND


def test_cancel_nonexistent_raises_not_found(tmp_path: Path) -> None:
    _setup_meta(tmp_path)
    with pytest.raises(DecisionError) as exc_info:
        _cancel(tmp_path, "NONEXISTENT_DECISION_ID_XXXX")

    assert exc_info.value.code == DecisionErrorCode.NOT_FOUND


# ---------------------------------------------------------------------------
# Fold-in review finding -- resolve_decision rejects an empty/whitespace-only
# final_answer BEFORE the ledger is ever mutated, mirroring the emptiness
# check defer_decision/cancel_decision already get for --rationale at the
# CLI-layer caller (decision.py's cmd_defer/cmd_cancel). Fixed HERE, in the
# ``resolve_decision`` service function the host CLI's ``cmd_resolve`` calls,
# rather than per caller (unlike the rationale check).
# ---------------------------------------------------------------------------


def test_resolve_empty_final_answer_raises_missing_step_or_slot(tmp_path: Path) -> None:
    _setup_meta(tmp_path)
    did = _open_decision(tmp_path)

    with pytest.raises(DecisionError) as exc_info:
        _resolve(tmp_path, did, final_answer="")

    assert exc_info.value.code == DecisionErrorCode.MISSING_STEP_OR_SLOT
    assert exc_info.value.details == {"field": "final_answer"}

    entry = next(e for e in _store.load_index(_mission_dir(tmp_path)).entries if e.decision_id == did)
    assert entry.status == DecisionStatus.OPEN
    assert entry.final_answer is None


def test_resolve_whitespace_only_final_answer_raises_missing_step_or_slot(
    tmp_path: Path,
) -> None:
    _setup_meta(tmp_path)
    did = _open_decision(tmp_path)

    with pytest.raises(DecisionError) as exc_info:
        _resolve(tmp_path, did, final_answer="   \t\n")

    assert exc_info.value.code == DecisionErrorCode.MISSING_STEP_OR_SLOT

    entry = next(e for e in _store.load_index(_mission_dir(tmp_path)).entries if e.decision_id == did)
    assert entry.status == DecisionStatus.OPEN
    assert entry.final_answer is None


# ---------------------------------------------------------------------------
# T018h — dry_run returns mock response with no filesystem side effects
# ---------------------------------------------------------------------------


def test_resolve_dry_run_returns_response(tmp_path: Path) -> None:
    did = _open_decision(tmp_path)
    resp = _resolve(tmp_path, did, dry_run=True)

    assert resp.terminal_outcome == "resolved"
    assert resp.status == DecisionStatus.RESOLVED
    assert not resp.idempotent

    # Index entry should still be OPEN
    entry = next(e for e in _store.load_index(_mission_dir(tmp_path)).entries if e.decision_id == did)
    assert entry.status == DecisionStatus.OPEN


def test_defer_dry_run_no_side_effects(tmp_path: Path) -> None:
    did = _open_decision(tmp_path)
    _defer(tmp_path, did, dry_run=True)

    entry = next(e for e in _store.load_index(_mission_dir(tmp_path)).entries if e.decision_id == did)
    assert entry.status == DecisionStatus.OPEN


def test_cancel_dry_run_no_side_effects(tmp_path: Path) -> None:
    did = _open_decision(tmp_path)
    _cancel(tmp_path, did, dry_run=True)

    entry = next(e for e in _store.load_index(_mission_dir(tmp_path)).entries if e.decision_id == did)
    assert entry.status == DecisionStatus.OPEN


# ---------------------------------------------------------------------------
# T018i — resolve with other_answer=True records other_answer in index
# ---------------------------------------------------------------------------


def test_resolve_other_answer_recorded(tmp_path: Path) -> None:
    did = _open_decision(tmp_path)
    resolve_decision(
        tmp_path,
        MISSION_SLUG,
        did,
        final_answer="something custom",
        other_answer=True,
        actor="alice",
    )

    entry = next(e for e in _store.load_index(_mission_dir(tmp_path)).entries if e.decision_id == did)
    assert entry.other_answer is True
    assert entry.final_answer == "something custom"


# ---------------------------------------------------------------------------
# defer + re-defer with same rationale is idempotent
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("verb", ["defer", "cancel"])
def test_repeat_with_same_rationale_is_idempotent(tmp_path: Path, decision_ledger: PredeterminedLedger, verb: str) -> None:
    did = _open_decision(tmp_path)
    call = _defer if verb == "defer" else _cancel
    call(tmp_path, did)
    resp2 = call(tmp_path, did)

    assert resp2.idempotent is True
    closes = [r for r in sent_decision_rows(decision_ledger) if r.event_type != "DecisionPointOpened"]
    assert len(closes) == 2 and closes[0] == closes[1]


# ---------------------------------------------------------------------------
# Interrupted terminal call: the index is saved but the row was never recorded
# (the write failed). An identical retry finishes the job (#5681) by re-sending
# the same keyed write.
# ---------------------------------------------------------------------------

_TERMINAL_VERBS = ("resolve", "defer", "cancel")
_ROW_TYPE = {"resolve": "DecisionPointResolved", "defer": "DecisionPointDeferred", "cancel": "DecisionPointCanceled"}


def _call(verb: str, repo_root: Path, did: str):
    if verb == "resolve":
        return _resolve(repo_root, did)
    if verb == "defer":
        return _defer(repo_root, did)
    return _cancel(repo_root, did)


def _boom(*_a, **_k):
    raise OSError("simulated interruption")


def _fail_closes(m: pytest.MonkeyPatch) -> None:
    """Make every close row's write fail (an interruption after the index save); openings still go through."""
    from specify_cli.status import mission_rows

    real = mission_rows.record_mission_rows

    def record(repo_root, mission_id, rows, **kwargs):
        if any(row.actual_instance.event_type != "DecisionPointOpened" for row in rows):
            _boom()
        return real(repo_root, mission_id, rows, **kwargs)

    m.setattr("specify_cli.status.mission_rows.record_mission_rows", record)


def _interrupted(verb: str, repo_root: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """Run *verb* so the index is saved but its row write fails."""
    did = _open_decision(repo_root)
    with monkeypatch.context() as m:
        _fail_closes(m)
        with pytest.raises(OSError, match="simulated interruption"):
            _call(verb, repo_root, did)
    entry = next(e for e in _store.load_index(_mission_dir(repo_root)).entries if e.decision_id == did)
    assert entry.status != DecisionStatus.OPEN
    return did


@pytest.mark.parametrize("verb", _TERMINAL_VERBS)
def test_retried_terminal_call_sends_the_close(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, decision_ledger: PredeterminedLedger, verb: str) -> None:
    did = _interrupted(verb, tmp_path, monkeypatch)

    resp = _call(verb, tmp_path, did)

    closes = [r for r in sent_decision_rows(decision_ledger) if r.event_type == _ROW_TYPE[verb]]
    assert len(closes) == 1
    assert closes[0].idempotency_key == f"{MISSION_ID}:{did}:{_ROW_TYPE[verb]}"
    assert resp.idempotent is True
    assert resp.event_id is not None
    if verb == "resolve":
        assert closes[0].payload["final_answer"] == "1-5"
        assert "1-5" in (_mission_dir(tmp_path) / "decisions" / f"DM-{did}.md").read_text(encoding="utf-8")


def test_retried_close_is_built_from_the_index_not_the_clock(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, decision_ledger: PredeterminedLedger) -> None:
    """The retry's row is the interrupted write's row: its time is the index entry's ``resolved_at``."""
    did = _interrupted("resolve", tmp_path, monkeypatch)
    entry = next(e for e in _store.load_index(_mission_dir(tmp_path)).entries if e.decision_id == did)

    _resolve(tmp_path, did)
    _resolve(tmp_path, did)

    first, second = [r for r in sent_decision_rows(decision_ledger) if r.event_type == "DecisionPointResolved"]
    assert first == second
    assert entry.resolved_at is not None
    assert first.at == first.payload["state_entered_at"] == entry.resolved_at.isoformat()


def test_retried_resolve_after_defer_sends_the_resolved_row(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, decision_ledger: PredeterminedLedger) -> None:
    did = _open_decision(tmp_path)
    _defer(tmp_path, did)
    with monkeypatch.context() as m:
        _fail_closes(m)
        with pytest.raises(OSError, match="simulated interruption"):
            _resolve(tmp_path, did)

    resp = _resolve(tmp_path, did)

    assert resp.idempotent is True
    types = [r.event_type for r in sent_decision_rows(decision_ledger) if r.event_type != "DecisionPointOpened"]
    assert types == ["DecisionPointDeferred", "DecisionPointResolved"]


def test_repair_write_failure_raises_event_repair_failed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    did = _interrupted("resolve", tmp_path, monkeypatch)
    with monkeypatch.context() as m:
        _fail_closes(m)
        with pytest.raises(DecisionError) as exc_info:
            _resolve(tmp_path, did)
    assert exc_info.value.code == DecisionErrorCode.EVENT_REPAIR_FAILED

    assert _resolve(tmp_path, did).event_id is not None


def test_repair_artifact_rewrite_failure_raises_event_repair_failed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, decision_ledger: PredeterminedLedger) -> None:
    did = _interrupted("resolve", tmp_path, monkeypatch)
    (_mission_dir(tmp_path) / "decisions" / f"DM-{did}.md").unlink()
    monkeypatch.setattr("specify_cli.decisions.store.write_artifact", _boom)

    with pytest.raises(DecisionError) as exc_info:
        _resolve(tmp_path, did)

    assert exc_info.value.code == DecisionErrorCode.EVENT_REPAIR_FAILED
    assert [r for r in sent_decision_rows(decision_ledger) if r.event_type == "DecisionPointResolved"] == []


def test_retry_heals_artifact_after_interrupted_artifact_write(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, decision_ledger: PredeterminedLedger) -> None:
    did = _open_decision(tmp_path)
    with monkeypatch.context() as m:
        m.setattr("specify_cli.decisions.store.write_artifact", _boom)
        with pytest.raises(OSError, match="simulated interruption"):
            _resolve(tmp_path, did)
    artifact = _mission_dir(tmp_path) / "decisions" / f"DM-{did}.md"
    assert "1-5" not in artifact.read_text(encoding="utf-8").split("Final answer", 1)[-1]

    resp = _resolve(tmp_path, did)

    assert resp.event_id is not None
    assert len([r for r in sent_decision_rows(decision_ledger) if r.event_type == "DecisionPointResolved"]) == 1
    assert "1-5" in artifact.read_text(encoding="utf-8").split("Final answer", 1)[-1]


@pytest.mark.parametrize("verb", _TERMINAL_VERBS)
def test_retry_on_consistent_decision_leaves_local_files_untouched(tmp_path: Path, verb: str) -> None:
    """Ratchet: a consistent retry re-writes neither the index nor the artifact."""
    did = _open_decision(tmp_path)
    _call(verb, tmp_path, did)
    paths = [
        _mission_dir(tmp_path) / "decisions" / "index.json",
        _mission_dir(tmp_path) / "decisions" / f"DM-{did}.md",
    ]
    before = [(p.read_bytes(), p.stat().st_mtime_ns) for p in paths]

    resp = _call(verb, tmp_path, did)

    assert resp.idempotent is True
    assert [(p.read_bytes(), p.stat().st_mtime_ns) for p in paths] == before


def test_close_by_another_actor_is_the_same_write(tmp_path: Path, decision_ledger: PredeterminedLedger) -> None:
    """The closer is recorded in the index, so a retry by another actor rebuilds the same row."""
    did = _open_decision(tmp_path)
    resolve_decision(tmp_path, MISSION_SLUG, did, final_answer="1-5", actor="alice")
    resolve_decision(tmp_path, MISSION_SLUG, did, final_answer="1-5", actor="bob")

    first, second = [r for r in sent_decision_rows(decision_ledger) if r.event_type == "DecisionPointResolved"]
    assert first == second and first.payload["resolved_by"] == "alice"
