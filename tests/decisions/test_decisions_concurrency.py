"""T010/T011 — service-level RMW lock + barrier-synchronized concurrency
proof for the decisions index (mission local-write-safety-01M2ZPZD WP03, D4,
FR-004, SC-002).

RED-FIRST (see the PR's "Tests run" section for the captured failing-without-
-lock output): before T010, ``decisions/service.py`` did lock-free
``load_index -> mutate -> save_index`` at the SERVICE level (the
check-then-act window spans ``open_decision``'s dedup lookup through
``store.append_entry``'s write, not just ``store.save_index``'s own atomic
rename). ``test_concurrent_distinct_key_opens_preserve_all_entries`` proves
this with 8 real OS threads, each opening a decision under a DISTINCT
logical key, released simultaneously via a ``threading.Barrier`` so they
contend on the SAME initial index snapshot -- the shape that drops entries
under last-writer-wins. The assertion is SET-EQUALITY of the 8 distinct
``input_key`` values between the index and the openings Core sent (not a
bare ``len(...) == 8``, which a drop+duplicate could still pass), repeated
across several iterations so a narrow race window is not missed by chance.
The rows go to predetermined acknowledgements (the Mission is setup).

``machine_file_lock`` uses ``fcntl.flock``, which is enforced per OPEN FILE
DESCRIPTION (not per-process), so genuine contention between threads in the
same process is real, not a no-op -- each worker thread opens its own file
descriptor via ``kernel.locks``' factory.

HOME isolation: the repo-wide autouse ``_isolated_worker_home`` fixture
(``tests/conftest.py``) already redirects HOME/XDG env vars into a
per-xdist-worker temp dir before every test, so the sidecar lock file this
exercises never touches the real ``~/.spec-kitty`` (WP04 policy).
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from ulid import ULID

from specify_cli.decisions import emit as _emit
from specify_cli.decisions import store as _store
from specify_cli.decisions.models import OriginFlow
from specify_cli.decisions.service import open_decision, resolve_decision
from tests._support.decision_rows import decision_mission, sent_decision_rows
from tests._support.ledger_harness import PredeterminedLedger

#: Real thread + barrier concurrency, corrupted by co-scheduled xdist workers
#: racing coverage's per-thread trace installation -- run in the dedicated
#: `-m stress` lane (see pytest.ini's `stress` marker docstring), not the
#: fast tier. Run directly via `pytest tests/decisions/test_decisions_concurrency.py`.
pytestmark = [pytest.mark.stress]

N_WORKERS = 8
N_ITERATIONS = 5


def _setup_meta(repo_root: Path, mission_slug: str) -> str:
    mission_id = str(ULID())
    decision_mission(repo_root, mission_slug, mission_id=mission_id)
    return mission_id


def _sent(ledger: PredeterminedLedger, mission_id: str, event_type: str) -> list[Any]:
    return [r for r in sent_decision_rows(ledger) if r.mission_id == mission_id and r.event_type == event_type]


def _open_one(
    repo_root: Path,
    mission_slug: str,
    worker_index: int,
    barrier: threading.Barrier,
    errors: list[BaseException],
) -> None:
    try:
        barrier.wait(timeout=10)
        open_decision(
            repo_root,
            mission_slug,
            origin_flow=OriginFlow.SPECIFY,
            step_id=f"step-{worker_index}",
            input_key=f"key-{worker_index}",
            question=f"Question {worker_index}?",
            actor="concurrency-test",
        )
    except BaseException as exc:  # noqa: BLE001 - surfaced via `errors`, never swallowed
        errors.append(exc)


def _run_one_iteration(repo_root: Path, mission_slug: str, ledger: PredeterminedLedger) -> tuple[set[str], set[str]]:
    """Open N_WORKERS decisions with distinct keys, barrier-released together.

    Returns ``(index_keys, sent_keys)`` -- the distinct ``input_key`` values in
    ``decisions/index.json`` and in the openings Core sent.
    """
    mission_id = _setup_meta(repo_root, mission_slug)

    barrier = threading.Barrier(N_WORKERS)
    errors: list[BaseException] = []
    threads = [threading.Thread(target=_open_one, args=(repo_root, mission_slug, i, barrier, errors)) for i in range(N_WORKERS)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)

    assert not errors, f"worker thread(s) raised: {errors}"
    assert all(not t.is_alive() for t in threads), "worker thread(s) did not finish within the timeout"

    index_keys = {e.input_key for e in _store.load_index(repo_root / "kitty-specs" / mission_slug).entries}
    sent_keys = {r.payload["input_key"] for r in _sent(ledger, mission_id, "DecisionPointOpened")}
    return index_keys, sent_keys


def test_concurrent_distinct_key_opens_preserve_all_entries(tmp_path_factory: pytest.TempPathFactory, decision_ledger: PredeterminedLedger) -> None:
    """T011: N=8 distinct-key opens, barrier-released together, repeated across
    iterations -- the index and the sent openings agree on the SET of 8 keys every time."""
    expected_keys = {f"key-{i}" for i in range(N_WORKERS)}

    for iteration in range(N_ITERATIONS):
        repo_root = tmp_path_factory.mktemp(f"decisions-concurrency-{iteration}")
        index_keys, sent_keys = _run_one_iteration(repo_root, f"concurrency-mission-{iteration}", decision_ledger)

        assert sent_keys == expected_keys, f"iteration {iteration}: broken test setup, not the lock under test"
        assert index_keys == expected_keys, (
            f"iteration {iteration}: decisions/index.json lost entries under concurrent "
            f"distinct-key opens ({sorted(index_keys)} != {sorted(expected_keys)}); "
            "the service-level RMW lock (T010) did not serialize the load->mutate->save span"
        )


_TERMINAL_WORKERS = 8
_TERMINAL_ITERATIONS = 20


def _resolve_concurrently(repo_root: Path, slug: str, did: str, iteration: int) -> None:
    _run_concurrently(lambda: resolve_decision(repo_root, slug, did, final_answer="a", actor="stress"), iteration)


def _run_concurrently(call: Callable[[], object], iteration: int) -> None:
    """Release ``_TERMINAL_WORKERS`` threads running *call* together through a barrier."""
    barrier = threading.Barrier(_TERMINAL_WORKERS)
    errors: list[BaseException] = []

    def worker() -> None:
        try:
            barrier.wait(timeout=10)
            call()
        except BaseException as exc:  # noqa: BLE001 - surfaced via `errors`
            errors.append(exc)

    threads = [threading.Thread(target=worker, daemon=True) for _ in range(_TERMINAL_WORKERS)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert all(not t.is_alive() for t in threads)
    assert not errors, f"iteration {iteration}: {errors}"


def _fail(*_a: object, **_k: object) -> str:
    raise OSError("simulated interruption")


@pytest.mark.parametrize("start_state", ["open", "interrupted"])
def test_concurrent_identical_terminal_calls_send_one_close(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch, decision_ledger: PredeterminedLedger, start_state: str
) -> None:
    """#5681 stress supplement (NFR-001): identical resolves released together all send the one keyed close.

    ``interrupted`` starts from index-resolved / row-unsent (the first close write failed once).
    Run with ``-n0 -m stress``.
    """
    for iteration in range(_TERMINAL_ITERATIONS):
        repo_root = tmp_path_factory.mktemp(f"terminal-stress-{start_state}-{iteration}")
        slug = f"terminal-stress-{iteration}"
        mission_id = _setup_meta(repo_root, slug)
        did = open_decision(repo_root, slug, origin_flow=OriginFlow.SPECIFY, step_id="s", input_key="k", question="Q?", actor="stress").decision_id
        if start_state == "interrupted":
            with monkeypatch.context() as m:
                m.setattr(_emit, "emit_decision_resolved", _fail)
                with pytest.raises(OSError, match="simulated interruption"):
                    resolve_decision(repo_root, slug, did, final_answer="a", actor="stress")

        _resolve_concurrently(repo_root, slug, did, iteration)

        closes = _sent(decision_ledger, mission_id, "DecisionPointResolved")
        assert len(closes) >= 1 and all(c == closes[0] for c in closes), f"iteration {iteration}: the closes differ"
        assert closes[0].payload["final_answer"] == "a"


@pytest.mark.parametrize("start_state", ["fresh", "interrupted"])
def test_concurrent_identical_opens_open_one_decision(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch, decision_ledger: PredeterminedLedger, start_state: str
) -> None:
    """#4848 open-half stress supplement (NFR-001): identical opens released together open one decision.

    Every opening sent is the same keyed write. ``interrupted`` starts from index-open / row-unsent.
    Run with ``-n0 -m stress``.
    """
    for iteration in range(_TERMINAL_ITERATIONS):
        repo_root = tmp_path_factory.mktemp(f"open-stress-{start_state}-{iteration}")
        slug = f"open-stress-{iteration}"
        mission_id = _setup_meta(repo_root, slug)

        def open_once(repo_root: Path = repo_root, slug: str = slug) -> str:
            return str(open_decision(repo_root, slug, origin_flow=OriginFlow.SPECIFY, step_id="s", input_key="k", question="Q?", actor="stress").decision_id)

        if start_state == "interrupted":
            with monkeypatch.context() as m:
                m.setattr(_emit, "emit_decision_opened", _fail)
                with pytest.raises(OSError, match="simulated interruption"):
                    open_once()

        _run_concurrently(open_once, iteration)

        entries = _store.load_index(repo_root / "kitty-specs" / slug).entries
        assert len(entries) == 1, f"iteration {iteration}: {len(entries)} index entries"
        openings = _sent(decision_ledger, mission_id, "DecisionPointOpened")
        assert openings and all(o == openings[0] for o in openings)
        assert openings[0].payload["decision_point_id"] == entries[0].decision_id
