"""Concurrent claims through ``spec-kitty implement``.

concurrent-mission-writers WP03 (#5468, #5796; plan amendments A6, A7).

* **#5468** -- ``implement`` made its claim commit (``chore: WPxx claimed for
  implementation``) *outside* the Mission lock. A concurrent ``move-task`` that had
  already appended its rows but not yet committed them had them swept into the
  claim commit; its own commit then found nothing to commit, failed, and rolled
  its rows off the disk although HEAD held them.
* **#5796** -- on a single_branch Mission the write-checkout occupancy scan
  (``WRITE_CHECKOUT_OCCUPIED``) ran with no lock shared with the claim emit, so two
  overlapping claims both passed it and two WPs were ``in_progress`` in one checkout.

Determinism: the interleavings are produced with ``threading.Event`` hooks at named
seams, never ``sleep``; every wait carries a timeout so a regression fails instead of
hanging. The hook decides from the lock state whether the interleaving is
*permitted* (the first writer holds no lock, so the second runs to its seam) or
*queued* (the first holds the lock, so the second must wait): the SAME test is RED on
the unlocked code and GREEN once the lock spans the window.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
import typer
import typer.main

import specify_cli.lanes.implement_support as implement_support
import specify_cli.status.locking as locking
from specify_cli import app as root_app
from specify_cli.lanes.persistence import write_lanes_json
from tests._support.status_seed import status_rows
from tests.specify_cli.cli.commands.test_single_branch_implement_refusals import (
    _build_mission,
    _git,
    _init_repo,
    _repo_root_manifest_multi,
    _write_code_wp,
)
from tests.utils import _seed_canonical_wp_state

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

#: Upper bound for every cross-thread wait; a regression fails with a message instead of hanging.
WAIT_SECONDS = 120.0


def _invoke(*args: str) -> int:
    """Run the root CLI in-process without ``CliRunner`` (which swaps ``sys.stdout`` process-wide)."""
    command = typer.main.get_command(root_app)
    try:
        result = command.main(args=list(args), prog_name="spec-kitty", standalone_mode=False)
    except typer.Exit as exc:
        return int(exc.exit_code)
    return int(result or 0)


def _disk_rows(feature_dir: Path) -> list[dict[str, Any]]:
    return status_rows(feature_dir)


def _lane_of(rows: list[dict[str, Any]], wp_id: str) -> str | None:
    lane = None
    for row in rows:
        if row.get("wp_id") == wp_id and row.get("to_lane"):
            lane = row["to_lane"]
    return lane


# ---------------------------------------------------------------------------
# #5796 -- the write-checkout occupancy scan and the claim share one lock
# ---------------------------------------------------------------------------


def _single_branch_repo(root: Path) -> Path:
    _init_repo(root)
    return root


def _add_second_wp(repo: Path, slug: str, mission_id: str, wp_id: str) -> None:
    """Give a single_branch Mission a second WP in the same repository-root lane."""
    feature_dir = repo / "kitty-specs" / slug
    _write_code_wp(feature_dir, wp_id)
    write_lanes_json(feature_dir, _repo_root_manifest_multi(slug, mission_id, ("WP01", wp_id)))
    _seed_canonical_wp_state(repo, slug, wp_id, "planned", actor="system", assignee="Owner", shell_pid="1234", timestamp="2026-09-28T00:31:00Z")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", f"planning: {slug} {wp_id}")


def _claim(mission: str, wp_id: str, actor: str) -> int:
    return _invoke("implement", wp_id, "--mission", mission, "--json", "--actor", actor)


@contextmanager
def _paused_after_scan(
    monkeypatch: pytest.MonkeyPatch, repo: Path, run_b: Callable[[], None]
) -> Iterator[tuple[threading.Event, list[threading.Thread], list[bool]]]:
    """Run ``run_b`` on a second thread right after writer A's occupancy scan returns."""
    a_thread = threading.current_thread()
    b_done = threading.Event()
    b_queued = threading.Event()
    threads: list[threading.Thread] = []
    held: list[bool] = []

    def _body() -> None:
        try:
            run_b()
        finally:
            b_done.set()

    def _after_scan() -> None:
        if threading.current_thread() is not a_thread or threads:
            return
        held.append(str(locking._checkout_claim_lock_path(repo)) in locking._get_thread_locks())
        threads.append(threading.Thread(target=_body, name="writer-b", daemon=True))
        threads[0].start()
        if held[0]:
            assert b_queued.wait(WAIT_SECONDS), "writer B neither queued on the checkout lock nor finished"
        else:
            assert b_done.wait(WAIT_SECONDS), "writer B did not finish while writer A sat after its scan"

    original_scan = implement_support.refuse_repo_root_checkout_if_unavailable

    def _scan(*args: Any, **kwargs: Any) -> bool:
        result = original_scan(*args, **kwargs)
        _after_scan()
        return result

    monkeypatch.setattr(implement_support, "refuse_repo_root_checkout_if_unavailable", _scan)

    original_lock = locking._named_status_lock

    @contextmanager
    def _watched_lock(lock_path: Path, *, timeout: float) -> Iterator[Path]:
        if threading.current_thread().name == "writer-b" and Path(lock_path).name.startswith("__checkout-"):
            b_queued.set()
        with original_lock(lock_path, timeout=timeout) as held_path:
            yield held_path

    monkeypatch.setattr(locking, "_named_status_lock", _watched_lock)
    yield b_done, threads, held


@pytest.mark.parametrize(
    "cross_mission",
    [False, True],
    ids=["implement-implement-same-mission", "implement-implement-cross-mission"],
)
def test_overlapping_single_branch_claims_leave_exactly_one_wp_in_progress(
    cross_mission: bool,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """#5796: the second claimant waits on the checkout lock, then is refused; one WP is in_progress."""
    repo = _single_branch_repo(tmp_path / "repo")
    monkeypatch.chdir(repo)
    monkeypatch.setenv("SPECIFY_REPO_ROOT", str(repo))
    mission_a, id_a = "occ-race-alpha", "01XCCRACEAKPHA000000000010"
    _build_mission(repo, mission_a, id_a)
    if cross_mission:
        mission_b, id_b = "occ-race-beta", "01XCCRACEBETA0000000000010"
        _build_mission(repo, mission_b, id_b)
        wp_b = "WP01"
    else:
        mission_b, wp_b = mission_a, "WP03"
        _add_second_wp(repo, mission_a, id_a, wp_b)
    b_rc: list[int] = []

    def _run_b() -> None:
        b_rc.append(_claim(mission_b, wp_b, "bob"))

    with _paused_after_scan(monkeypatch, repo, _run_b) as (_b_done, threads, held):
        a_rc = _claim(mission_a, "WP01", "alice")
        assert threads, "writer A never reached its occupancy scan"
        threads[0].join(WAIT_SECONDS)
    out = capsys.readouterr().out

    assert not threads[0].is_alive(), "writer B never finished"
    in_progress = [
        (mission, wp)
        for mission, wps in {mission_a: ("WP01", "WP03"), mission_b: ("WP01", "WP03")}.items()
        for wp in wps
        if _lane_of(_disk_rows(repo / "kitty-specs" / mission), wp) == "in_progress"
    ]
    assert a_rc == 0, out
    assert in_progress == [(mission_a, "WP01")], f"both claimants passed the occupancy scan (#5796): {in_progress}\n{out}"
    assert b_rc != [0], out
    assert "WRITE_CHECKOUT_OCCUPIED" in out or "already in_progress in the shared write checkout" in out
    assert held == [True], "writer A did not hold the checkout lock between its scan and its claim (#5796)"


def test_a_checkout_lock_held_past_its_bound_names_status_lock_held_on_the_implement_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """F5/F7: a checkout claim lock that stays held past its bound is STATUS_LOCK_HELD, never a generic or create failure."""
    import specify_cli.status as status_pkg

    repo = _single_branch_repo(tmp_path / "repo")
    monkeypatch.chdir(repo)
    monkeypatch.setenv("SPECIFY_REPO_ROOT", str(repo))
    mission, mission_id = "lock-held-alpha", "01KXCKHEKDAKPHA00000000100"
    _build_mission(repo, mission, mission_id)
    real_lock = status_pkg.write_checkout_claim_lock
    monkeypatch.setattr(status_pkg, "write_checkout_claim_lock", lambda root, **_kw: real_lock(root, timeout=0.2))
    holding, release = threading.Event(), threading.Event()

    def _hold() -> None:
        with locking.write_checkout_claim_lock(repo):
            holding.set()
            release.wait(WAIT_SECONDS)

    holder = threading.Thread(target=_hold, name="checkout-holder", daemon=True)
    holder.start()
    assert holding.wait(WAIT_SECONDS), "the holder never took the checkout claim lock"
    try:
        rc = _claim(mission, "WP01", "alice")
    finally:
        release.set()
        holder.join(WAIT_SECONDS)

    out = capsys.readouterr().out
    assert rc == 1
    assert "STATUS_LOCK_HELD" in out
    assert "Timed out acquiring status lock" in out
    assert "allocation failed" not in out
