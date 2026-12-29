"""Deterministic interleavings of identical opens (#4848 open half, FR-001/FR-002, NFR-001/002).

An open holds the decisions lock across the dedup lookup, the index append,
the artifact write and the opening row's write; an idempotent retry holds it
across its artifact check and the keyed re-send of the opening.  Every test here
pauses the REAL ``emit_decision_opened`` on its first call so the interleaving
is decided by events, not by timing luck; every thread is a daemon with a
bounded join.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from specify_cli.decisions import emit as _emit
from specify_cli.decisions.models import DecisionOpenResponse, OriginFlow
from specify_cli.decisions.service import open_decision
from tests._support.decision_rows import decision_mission, sent_decision_rows
from tests._support.ledger_harness import PredeterminedLedger

pytestmark = [pytest.mark.unit]

MISSION_ID = "01KTESTM1SS10N1D0000000003"
MISSION_SLUG = "open-concurrency-mission"
_WAIT_S = 20.0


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


def _index_entries(repo_root: Path) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = json.loads((_mission_dir(repo_root) / "decisions" / "index.json").read_text(encoding="utf-8"))["entries"]
    return entries


def _raise_oserror(*_a: Any, **_k: Any) -> None:
    raise OSError("simulated interruption")


def _interrupted_open(repo_root: Path, monkeypatch: pytest.MonkeyPatch, ledger: PredeterminedLedger) -> None:
    """Open once with the row write failing: the index entry is saved, no row is sent."""
    with monkeypatch.context() as m:
        m.setattr("specify_cli.status.mission_rows.record_mission_rows", _raise_oserror)
        with pytest.raises(OSError, match="simulated interruption"):
            _open(repo_root)
    assert len(_index_entries(repo_root)) == 1
    assert sent_decision_rows(ledger) == []


class _Pause:
    """Pause the FIRST real ``emit_decision_opened`` call until released."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.reached = threading.Event()
        self.release = threading.Event()
        self._real = _emit.emit_decision_opened
        self._first = True
        self._guard = threading.Lock()
        monkeypatch.setattr(_emit, "emit_decision_opened", self._wrapper)

    def _wrapper(self, *args: Any, **kwargs: Any) -> str:
        with self._guard:
            first, self._first = self._first, False
        if first:
            self.reached.set()
            assert self.release.wait(_WAIT_S), "pause was never released"
        return str(self._real(*args, **kwargs))


class _Worker:
    """Run *fn* on a daemon thread, capturing its result or exception."""

    def __init__(self, fn: Callable[[], Any]) -> None:
        self.result: Any = None
        self.error: BaseException | None = None
        self._fn = fn
        self.thread = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        try:
            self.result = self._fn()
        except BaseException as exc:  # captured for the asserting test thread
            self.error = exc

    def start(self) -> _Worker:
        self.thread.start()
        return self

    def finish(self, timeout: float = 30.0) -> None:
        self.thread.join(timeout)
        assert not self.thread.is_alive(), "worker did not finish"
        assert self.error is None, repr(self.error)


def _race_with_paused_first(repo_root: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[_Worker, _Worker, bool]:
    """Pause open A inside its opening write, start identical open B, then release A.

    Returns ``(a, b, b_was_blocked)``. ``b_was_blocked`` records whether B was
    still waiting (on the decisions lock) while A was paused.
    """
    pause = _Pause(monkeypatch)
    a = _Worker(lambda: _open(repo_root)).start()
    assert pause.reached.wait(_WAIT_S)
    b = _Worker(lambda: _open(repo_root)).start()
    b.thread.join(0.5)
    b_was_blocked = b.thread.is_alive()

    pause.release.set()
    a.finish()
    b.finish()
    return a, b, b_was_blocked


@pytest.mark.timeout(60)
def test_first_open_paused_in_emit_blocks_identical_open(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, decision_ledger: PredeterminedLedger) -> None:
    """ARM A (FR-001): a fresh open paused inside its opening write blocks an identical open.

    Red on the planning base: the lock covered only the index append, so the
    identical open found the entry before its opening was recorded. Now it
    waits, finds the entry, and re-sends the very same keyed opening.
    """
    _setup(tmp_path)
    a, b, b_was_blocked = _race_with_paused_first(tmp_path, monkeypatch)

    assert b_was_blocked, "identical open must wait on the decisions lock held by the first open"
    assert a.result.idempotent is False and b.result.idempotent is True
    assert b.result.decision_id == a.result.decision_id
    assert len(_index_entries(tmp_path)) == 1
    first, second = sent_decision_rows(decision_ledger)
    assert first == second


@pytest.mark.timeout(60)
def test_retries_after_interrupted_open_send_one_opening(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, decision_ledger: PredeterminedLedger) -> None:
    """ARM B (FR-002): after an interrupted open, two concurrent retries send the same keyed opening.

    Red on the planning base: the repair's check and append ran outside the
    lock, so both retries wrote an opening of their own.
    """
    _setup(tmp_path)
    _interrupted_open(tmp_path, monkeypatch, decision_ledger)

    a, b, b_was_blocked = _race_with_paused_first(tmp_path, monkeypatch)

    assert b_was_blocked, "second retry must wait on the decisions lock held by the repairing retry"
    assert a.result.idempotent is True and b.result.idempotent is True
    assert b.result.decision_id == a.result.decision_id
    first, second = sent_decision_rows(decision_ledger)
    assert first == second and first.idempotency_key == f"{MISSION_ID}:{a.result.decision_id}:DecisionPointOpened"


def _open_key(repo_root: Path, key: str) -> DecisionOpenResponse:
    resp: DecisionOpenResponse = open_decision(
        repo_root,
        MISSION_SLUG,
        origin_flow=OriginFlow.SPECIFY,
        step_id=f"step-{key}",
        input_key=key,
        question=f"Question {key}?",
        options=("a", "b"),
        actor="alice",
    )
    return resp


@pytest.mark.timeout(60)
def test_distinct_open_waits_without_bound_behind_an_open_in_its_write(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """S1 (operator ruling): an open waits on the decisions lock without a time bound.

    Open A holds the decisions lock while its opening write is in flight. Open
    B, of a DIFFERENT decision, must wait behind A and then succeed -- not
    fail with a lock timeout once the (here shortened) bounded wait expires.
    """
    _setup(tmp_path)
    monkeypatch.setattr("specify_cli.decisions.lock.ACQUIRE_TIMEOUT_S", 0.5)
    pause = _Pause(monkeypatch)

    a = _Worker(lambda: _open_key(tmp_path, "k1")).start()
    assert pause.reached.wait(_WAIT_S), "open A never reached its opening write"
    b = _Worker(lambda: _open_key(tmp_path, "k2")).start()
    b.thread.join(1.5)  # three times the shortened bound
    b_waiting = b.thread.is_alive()
    b_error = b.error

    pause.release.set()
    a.finish()
    assert b_error is None, repr(b_error)
    assert b_waiting, "open B must still be waiting on the decisions lock, not have given up"
    b.finish()

    assert len(_index_entries(tmp_path)) == 2
    assert a.result.decision_id != b.result.decision_id
