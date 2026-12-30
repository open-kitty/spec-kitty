"""Stress test (T040, SC-12): moves recorded by N processes at once all reach the ledger.

Each worker is a real OS process (``spawn``) that records one move through a
``BookkeepingTransaction``, as separate shells do. Every move must be recorded
exactly once: none lost, none doubled.

The default is **20** emitters per SC-12. If a CI runner cannot sustain 20
parallel processes in <60s, set ``SPEC_KITTY_STRESS_EMITTER_COUNT`` to a lower
number (the test asserts the count it actually ran).
"""

from __future__ import annotations

import json
import multiprocessing as mp
import os
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from tests._perf_helpers import assert_timing_budget
from tests._support.mission_definition import record_mission_type
from tests._support.status_seed import start_ledger, status_rows

pytestmark = [pytest.mark.usefixtures("real_events"), pytest.mark.stress, pytest.mark.slow, pytest.mark.git_repo]


# ---------------------------------------------------------------------------
# Constants — kept here (and not in conftest) so test_template invocations
# remain self-contained.
# ---------------------------------------------------------------------------

MISSION_SLUG = "stress-feature"
MID8 = "01J6STRS"
MISSION_ID = f"{MID8}000000000000000000"  # 26-char placeholder ULID; mid8 is mission_id[:8]
COORD_BRANCH = f"kitty/mission-{MISSION_SLUG}-{MID8}"
FEATURE_DIRNAME = f"{MISSION_SLUG}-{MID8}"

#: SC-12's wall-clock budget for the concurrent-emit workload (RK-3: split
#: out of the correctness test below into its own ``timing`` test so a slow
#: runner never turns a correctness assertion into a wall-clock flake).
_SC12_BUDGET_SECONDS = 60.0


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    )


def _init_coord_repo(repo: Path) -> None:
    """Build the minimum post-WP03 mission topology required by acquire()."""
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "stress@example.invalid")
    _git(repo, "config", "user.name", "Stress")
    _git(repo, "config", "commit.gpgsign", "false")
    (repo / "seed.txt").write_text("seed\n")
    _git(repo, "add", "seed.txt")
    _git(repo, "commit", "-q", "-m", "initial")
    _git(repo, "branch", COORD_BRANCH)
    _write_coord_meta(repo)


def _write_coord_meta(repo: Path) -> None:
    """Declare the coordination topology in ``meta.json``, as ``mission create`` does.

    The placement seam reads the Mission's routing from ``meta.json``: a
    Mission dir with no ``meta.json`` degrades to the PRIMARY checkout, where a
    coordination-transaction append is refused. A real coordination Mission
    always has its ``meta.json`` written before the first ``acquire()``.
    """
    feature_dir = repo / "kitty-specs" / FEATURE_DIRNAME
    feature_dir.mkdir(parents=True)
    meta = {
        "mission_id": MISSION_ID,
        "mission_slug": FEATURE_DIRNAME,
        "target_branch": "main",
        "coordination_branch": COORD_BRANCH,
    }
    (feature_dir / "meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# Worker — must be module-top-level so multiprocessing can pickle it.
# ---------------------------------------------------------------------------


def _emit_one(args: tuple[str, str]) -> dict[str, Any]:
    """Run a single ``acquire → append_event → commit`` round.

    Returns a small JSON-friendly dict so the orchestrator can aggregate
    results without re-importing transaction internals.
    """
    repo_str, wp_id = args
    repo = Path(repo_str)

    # Late imports: child processes need a clean import boundary so the
    # client seams start unbound.
    from specify_cli.coordination.transaction import (  # noqa: PLC0415
        BookkeepingCommitFailed,
        BookkeepingTransaction,
    )
    from specify_cli.status.emit import build_status_event  # noqa: PLC0415

    event = build_status_event(
        mission_slug=MISSION_SLUG,
        mission_id=MISSION_ID,
        wp_id=wp_id,
        from_lane="genesis",
        to_lane="planned",
        actor="stress-worker",
    )

    started = time.monotonic()
    try:
        with BookkeepingTransaction.acquire(
            repo_root=repo,
            mission_id=MISSION_ID,
            mission_slug=MISSION_SLUG,
            mid8=MID8,
            destination_ref=COORD_BRANCH,
            operation=f"stress_emit_{wp_id}",
            timeout=120.0,  # CI may sequence behind 19 other procs
        ) as txn:
            handle = txn.append_event(event)
            receipt = txn.commit(f"status: {wp_id} → planned")
    except BookkeepingCommitFailed as exc:
        return {
            "wp_id": wp_id,
            "ok": False,
            "error": f"{type(exc).__name__}: {exc}",
            "duration_s": time.monotonic() - started,
        }
    except Exception as exc:  # noqa: BLE001 — capture for aggregation
        return {
            "wp_id": wp_id,
            "ok": False,
            "error": f"{type(exc).__name__}: {exc}",
            "duration_s": time.monotonic() - started,
        }

    return {
        "wp_id": wp_id,
        "ok": True,
        "event_id": handle.event_id,
        "commit_sha": receipt.commit_sha,
        "duration_s": time.monotonic() - started,
    }


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def stress_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "stress-repo"
    repo.mkdir()
    _init_coord_repo(repo)
    # Pre-create the coord worktree before the workers fan out. The
    # transaction's worktree resolver is single-shot (it does ``git
    # worktree add`` whose lock is the on-disk index.lock) and N
    # concurrent first-time resolves would all race the same git lock.
    # The production path serializes through ``spec-kitty implement``
    # which runs the resolver in the main checkout before fanning work
    # out to lanes; we replicate that here by warming the worktree.
    from specify_cli.coordination.workspace import CoordinationWorkspace  # noqa: PLC0415

    CoordinationWorkspace.resolve(repo, MISSION_SLUG, MID8)
    record_mission_type(repo / "kitty-specs" / FEATURE_DIRNAME, "software-dev")
    start_ledger(repo / "kitty-specs" / FEATURE_DIRNAME)
    return repo


# ---------------------------------------------------------------------------
# T040 / SC-12
# ---------------------------------------------------------------------------


def _emitter_count() -> int:
    raw = os.environ.get("SPEC_KITTY_STRESS_EMITTER_COUNT")
    if raw is None:
        return 20
    try:
        n = int(raw)
    except ValueError:
        return 20
    return max(2, min(n, 50))


@dataclass(frozen=True)
class _EmitRun:
    """Result of one concurrent-emit workload run, shared by both tests below."""

    results: list[dict[str, Any]]
    duration: float
    n: int
    wp_ids: list[str]
    feature_dir: Path


def _run_concurrent_emits(stress_repo: Path) -> _EmitRun:
    """Fan N emitters out concurrently and time the whole burst.

    Every emitter must succeed; what the ledger then holds is asserted by
    ``test_concurrent_emits_are_each_recorded_once``.
    """
    n = _emitter_count()
    wp_ids = [f"WP{i:02d}" for i in range(1, n + 1)]
    args = [(str(stress_repo), wp_id) for wp_id in wp_ids]

    started = time.monotonic()
    # Use ``spawn`` so child processes start with a clean import state
    # and don't inherit any thread-local lock counters from pytest.
    ctx = mp.get_context("spawn")
    with ctx.Pool(processes=n) as pool:
        results = pool.map(_emit_one, args)
    duration = time.monotonic() - started

    failures = [(r["wp_id"], r.get("error")) for r in results if not r["ok"]]
    assert not failures, f"{len(failures)} of {n} concurrent emitters failed: {failures}"

    feature_dir = stress_repo / "kitty-specs" / FEATURE_DIRNAME
    return _EmitRun(results=results, duration=duration, n=n, wp_ids=wp_ids, feature_dir=feature_dir)


@pytest.mark.timeout(120)
def test_concurrent_emits_are_each_recorded_once(stress_repo: Path) -> None:
    """N concurrent emitters: N recorded moves, one per work package.

    Correctness only (RK-3): the SC-12 wall-clock budget is asserted
    separately by ``test_concurrent_emits_meet_sc12_budget`` below.
    """
    run = _run_concurrent_emits(stress_repo)

    rows = [row for row in status_rows(run.feature_dir) if "to_lane" in row]
    assert sorted((row["wp_id"], row["from_lane"], row["to_lane"]) for row in rows) == [(wp_id, "genesis", "planned") for wp_id in run.wp_ids]
    assert len({row["event_id"] for row in rows}) == run.n


@pytest.mark.timing
@pytest.mark.timeout(120)
def test_concurrent_emits_meet_sc12_budget(stress_repo: Path) -> None:
    """SC-12: N concurrent emitters complete within the 60s wall-clock budget.

    Split out of the correctness test (RK-3, option b): a bare
    ``pytest.fail``/``pytest.skip`` on a wall-clock budget breach inside the
    correctness test would turn an environment-dependent measurement into a
    flake the flakiness policy forbids (no retry-to-green). This test is the
    honest, standalone home for that budget, marked ``timing`` (and
    inheriting ``stress`` from the module ``pytestmark`` above) so it only
    runs where wall-clock timing is meaningful — the nightly stress job — and
    never blocks an ordinary PR run.
    """
    run = _run_concurrent_emits(stress_repo)
    assert_timing_budget(run.duration, _SC12_BUDGET_SECONDS, name="duration")
