"""Concurrent Mission writers on ``agent action implement`` (#5819, #5804; WP02).

Red-first reproductions of the two silent-corruption shapes of the
``agent action implement`` claim window:

* **#5819** -- ``implement`` captured the byte size of ``status.events.jsonl``
  *before* it took the Mission lock; when its own status commit then failed, the
  failure handler blindly truncated the log back to that size and cut every row
  another writer (``move-task``) had appended and committed in between.
* **#5804** -- on a coord Mission the claim row is already committed by the
  transactional emit when the follow-up commit fails; the handler still claimed
  "Event log rolled back" and truncated the coordination worktree's log under
  a concurrent claimant.

Determinism: the interleavings are produced with ``threading.Event`` hooks at
named seams (no ``sleep`` as synchronisation; every wait carries a timeout so a
regression fails instead of hanging). The hook that lets the second writer in
runs it to completion only when the interleaving is *permitted*, i.e. when the
first writer is not holding the Mission write lock: the SAME test is RED on a
capture-before-lock implementation and GREEN once the capture, the write and the
rollback share one lock hold.
"""

from __future__ import annotations

import json
import subprocess
import threading
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import pytest
import typer
import typer.main

import specify_cli.cli.commands.agent.tasks_move_task_executor as move_task_executor
import specify_cli.cli.commands.agent.workflow as workflow
import specify_cli.cli.commands.agent.workflow_executor as workflow_executor
import specify_cli.status.locking as locking
from specify_cli import app as root_app
from specify_cli.lanes.compute import PLANNING_LANE_ID
from specify_cli.lanes.models import ExecutionLane
from specify_cli.lanes.persistence import read_lanes_json, write_lanes_json
from tests.specify_cli.cli.commands.agent.test_issue_4905_coord_staging import (
    _build_flat_two_lane_mission,
    _build_two_lane_coord_mission,
)
from tests.utils import write_wp

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

#: Upper bound for every cross-thread wait; a regression fails with a message instead of hanging.
WAIT_SECONDS = 120.0
EVENTS = "status.events.jsonl"
NOTE = "descoped"
STAGING_FAILURE = "safe_commit: failed to stage requested files in repo: ['status.events.jsonl'] (index.lock held by a concurrent git process)"


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=str(cwd), check=True, capture_output=True, text=True).stdout


def _invoke(*args: str) -> int:
    """Run the root CLI in-process without ``CliRunner`` (which swaps ``sys.stdout`` process-wide)."""
    command = typer.main.get_command(root_app)
    try:
        result = command.main(args=list(args), prog_name="spec-kitty", standalone_mode=False)
    except typer.Exit as exc:
        return int(exc.exit_code)
    return int(result or 0)


def _rows(text: str) -> list[dict[str, Any]]:
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def _disk_rows(feature_dir: Path) -> list[dict[str, Any]]:
    return _rows((feature_dir / EVENTS).read_text(encoding="utf-8"))


def _head_rows(repo: Path, relative: str) -> list[dict[str, Any]]:
    return _rows(_git(repo, "show", f"HEAD:{relative}"))


def _lane_of(rows: list[dict[str, Any]], wp_id: str) -> str | None:
    lane = None
    for row in rows:
        if row.get("wp_id") == wp_id and row.get("to_lane"):
            lane = row["to_lane"]
    return lane


def _notes(rows: list[dict[str, Any]], wp_id: str, note: str) -> list[str]:
    return [row["event_id"] for row in rows if row.get("wp_id") == wp_id and (row.get("delta") or {}).get("note") == note]


def _canceled_ids(rows: list[dict[str, Any]], wp_id: str) -> list[str]:
    return [row["event_id"] for row in rows if row.get("wp_id") == wp_id and row.get("to_lane") == "canceled"]


def _add_wp03(repo: Path, mission_dirname: str) -> None:
    """Add WP03 to the flat two-lane Mission (lane-b) so a third writer has its own work package."""
    feature_dir = repo / "kitty-specs" / mission_dirname
    write_wp(repo, mission_dirname, "planned", "WP03")
    manifest = read_lanes_json(feature_dir)
    assert manifest is not None
    manifest.lanes = [replace(lane, wp_ids=(*lane.wp_ids, "WP03")) if lane.lane_id == "lane-b" else lane for lane in manifest.lanes]
    write_lanes_json(feature_dir, manifest)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "planning: add WP03")


@dataclass
class Interleave:
    """Named-seam hooks that run writer B inside writer A's claim window."""

    repo: Path
    feature_dir: Path
    lock_dirname: str
    body_of_b: Callable[[], None]
    pause_b_at_persist: bool = False
    a_thread: threading.Thread = field(default_factory=threading.main_thread)
    b_started: threading.Event = field(default_factory=threading.Event)
    b_paused: threading.Event = field(default_factory=threading.Event)
    release_b: threading.Event = field(default_factory=threading.Event)
    b_done: threading.Event = field(default_factory=threading.Event)
    b_error: list[BaseException] = field(default_factory=list)
    a_held_lock_at_window: list[bool] = field(default_factory=list)
    thread: threading.Thread | None = None

    def a_holds_mission_lock(self) -> bool:
        return str(locking.feature_status_lock_path(self.repo, self.lock_dirname)) in locking._get_thread_locks()

    def start_b(self) -> None:
        def _run() -> None:
            self.b_started.set()
            try:
                self.body_of_b()
            except (AssertionError, RuntimeError, OSError, typer.Exit) as exc:  # re-raised on the test thread by join_b
                self.b_error.append(exc)
            finally:
                self.b_done.set()

        self.thread = threading.Thread(target=_run, name="writer-b", daemon=True)
        self.thread.start()

    def a_in_window(self) -> None:
        """Called on writer A's thread right after its claim emit, i.e. inside the capture-to-rollback window."""
        holds = self.a_holds_mission_lock()
        self.a_held_lock_at_window.append(holds)
        if self.thread is None:
            self.start_b()
        self.release_b.set()
        if not holds:
            # the interleaving is permitted: writer B runs to completion inside A's window
            assert self.b_done.wait(WAIT_SECONDS), "writer B did not finish while writer A was inside its window"

    def join_b(self) -> None:
        assert self.thread is not None
        self.thread.join(WAIT_SECONDS)
        assert self.b_done.is_set(), "writer B never finished"
        assert not self.b_error, f"writer B raised: {self.b_error!r}"


@contextmanager
def _installed(
    il: Interleave, monkeypatch: pytest.MonkeyPatch, *, fail_commit_attr: str, fail_when: Callable[[], bool], commit_before_failure: bool = False
) -> Iterator[Interleave]:
    original_start = workflow_executor._implement_start_claim

    def _hooked_start(**kwargs: Any) -> Any:
        result = original_start(**kwargs)
        if threading.current_thread() is il.a_thread:
            il.a_in_window()
        return result

    monkeypatch.setattr(workflow_executor, "_implement_start_claim", _hooked_start)

    original_persist = move_task_executor._mt_persist_wp_file

    def _hooked_persist(st: Any, ports: Any) -> Any:
        if il.pause_b_at_persist and threading.current_thread() is not il.a_thread:
            il.b_paused.set()
            assert il.release_b.wait(WAIT_SECONDS), "writer B was never released"
        return original_persist(st, ports)

    monkeypatch.setattr(move_task_executor, "_mt_persist_wp_file", _hooked_persist)

    original_lock = locking._named_status_lock

    @contextmanager
    def _hooked_lock(lock_path: Path, *, timeout: float) -> Iterator[Path]:
        if threading.current_thread() is il.a_thread and il.b_paused.is_set():
            il.release_b.set()  # A is about to queue on the lock writer B holds paused
        with original_lock(lock_path, timeout=timeout) as held:
            yield held

    monkeypatch.setattr(locking, "_named_status_lock", _hooked_lock)

    original_commit = getattr(workflow, fail_commit_attr)

    def _failing_commit(**kwargs: Any) -> Any:
        if threading.current_thread() is not il.a_thread or not fail_when():
            return original_commit(**kwargs)
        if commit_before_failure:
            original_commit(**kwargs)  # the transaction commits, then the follow-up fails
        raise RuntimeError(STAGING_FAILURE)

    monkeypatch.setattr(workflow, fail_commit_attr, _failing_commit)
    yield il


# ---------------------------------------------------------------------------
# #5819 -- lanes Mission, legacy safe_commit arm
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# #5804 -- coord Mission, transactional arm
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# A4 / T010 -- truthful reporting of a rollback that left the files alone
# ---------------------------------------------------------------------------

UNIT_MISSION = "demo-01ABCDEF"
COORD_META = ("kitty/mission-demo-coord", "01ABCDEF000000000000000000", "01ABCDEF")


def test_claim_wrappers_hand_the_body_a_release_for_the_mission_lock(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """F1: ``implement_claim_transition`` holds the lock for the body and the body can release it for the lane sync."""
    repo, mission, _coord_branch = _build_two_lane_coord_mission(tmp_path, monkeypatch, mission_slug="release-hook")
    seen: list[tuple[bool, bool]] = []
    status_dirs: list[Path] = []

    def _body(*, release_lock: Callable[[], None], wf_feature_dir: Path, **_kwargs: Any) -> None:
        status_dirs.append(wf_feature_dir)
        held = bool(locking._get_thread_locks())
        release_lock()
        seen.append((held, bool(locking._get_thread_locks())))

    monkeypatch.setattr(workflow_executor, "_implement_claim_transition_body", _body)
    unused: Any = None
    workflow_executor.implement_claim_transition(
        repo_root=repo,
        main_repo_root=repo,
        mission_slug=mission,
        normalized_wp_id="WP01",
        wp=unused,
        wp_meta=unused,
        feature_dir=repo,
        agent="alice",
        target_branch="mission-target",
        workspace_path=repo,
        status_execution_mode="worktree",
    )

    assert seen == [(True, False)]
    assert status_dirs == [workflow._canonical_status_feature_dir(repo, mission)], "the body gets the resolved status dir instead of resolving it again"


# ---------------------------------------------------------------------------
# T009 / T011 -- the window's lock key and the checkout claim lock
# ---------------------------------------------------------------------------


def test_claim_window_lock_is_keyed_like_the_coord_transaction_for_a_slug_without_mid8(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The window lock path equals the coord transaction's (``_mission_specs_dir_name``), so the transaction re-enters it instead of timing out."""
    from specify_cli.coordination.legacy_resolution import _mission_specs_dir_name

    repo, mission, _coord_branch = _build_two_lane_coord_mission(tmp_path, monkeypatch, mission_slug="no-mid8-in-slug")
    mid8 = mission.rsplit("-", 1)[1]
    assert mission.removesuffix(f"-{mid8}") == "no-mid8-in-slug", "fixture: the human slug must not embed the mid8"
    held: list[set[str]] = []

    def _capture_body(**_kwargs: Any) -> None:
        held.append(set(locking._get_thread_locks()))

    monkeypatch.setattr(workflow_executor, "_implement_claim_transition_body", _capture_body)
    unused: Any = None  # the stubbed body never reads the work package
    workflow_executor.implement_claim_transition(
        repo_root=repo,
        main_repo_root=repo,
        mission_slug=mission,
        normalized_wp_id="WP01",
        wp=unused,
        wp_meta=unused,
        feature_dir=repo,
        agent="alice",
        target_branch="mission-target",
        workspace_path=repo,
        status_execution_mode="worktree",
    )

    transaction_key = str(locking.feature_status_lock_path(repo, _mission_specs_dir_name("no-mid8-in-slug", mid8)))
    assert held == [{transaction_key}]


def _make_single_branch(repo: Path, mission: str) -> None:
    """Re-stamp the flat two-lane Mission as single_branch: WP01 and WP02 share the repository root lane."""
    feature_dir = repo / "kitty-specs" / mission
    meta = json.loads((feature_dir / "meta.json").read_text(encoding="utf-8"))
    meta["topology"] = "single_branch"
    (feature_dir / "meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    manifest = read_lanes_json(feature_dir)
    assert manifest is not None
    manifest.mission_branch = ""
    manifest.lanes = [
        ExecutionLane(
            lane_id=PLANNING_LANE_ID,
            wp_ids=("WP01", "WP02"),
            write_scope=("src/**",),
            predicted_surfaces=("test",),
            depends_on_lanes=(),
            parallel_group=0,
        )
    ]
    write_lanes_json(feature_dir, manifest)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "planning: single_branch")


def test_single_branch_agent_claims_serialize_on_the_checkout_lock(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """#5796 (agent arm): the second claimant waits on the checkout lock, then is refused WRITE_CHECKOUT_OCCUPIED; exactly one WP is in_progress."""
    repo, mission = _build_flat_two_lane_mission(tmp_path, monkeypatch, mission_slug="single-branch-claims")
    _make_single_branch(repo, mission)
    feature_dir = repo / "kitty-specs" / mission
    b_progress = threading.Event()  # B queued on the checkout lock (fixed code) or finished (unlocked code)
    b_thread: list[threading.Thread] = []
    a_thread = threading.main_thread()

    def _writer_b() -> None:
        try:
            _invoke("agent", "action", "implement", "WP02", "--mission", mission, "--agent", "bob", "--allow-sparse-checkout")
        finally:
            b_progress.set()

    original_guard = workflow._guard_repo_root_claim

    def _guard_then_race(*args: Any, **kwargs: Any) -> None:
        original_guard(*args, **kwargs)
        if threading.current_thread() is a_thread and not b_thread:
            b_thread.append(threading.Thread(target=_writer_b, name="writer-b", daemon=True))
            b_thread[0].start()
            assert b_progress.wait(WAIT_SECONDS), "writer B neither queued on the checkout lock nor finished"

    original_lock = locking._named_status_lock

    @contextmanager
    def _watched_lock(lock_path: Path, *, timeout: float) -> Iterator[Path]:
        if threading.current_thread().name == "writer-b" and Path(lock_path).name.startswith("__checkout-"):
            b_progress.set()
        with original_lock(lock_path, timeout=timeout) as held:
            yield held

    monkeypatch.setattr(workflow, "_guard_repo_root_claim", _guard_then_race)
    monkeypatch.setattr(locking, "_named_status_lock", _watched_lock)

    a_rc = _invoke("agent", "action", "implement", "WP01", "--mission", mission, "--agent", "alice", "--allow-sparse-checkout")
    b_thread[0].join(WAIT_SECONDS)
    out = capsys.readouterr().out

    assert a_rc == 0, out
    assert not b_thread[0].is_alive()
    rows = _disk_rows(feature_dir)
    assert [wp for wp in ("WP01", "WP02") if _lane_of(rows, wp) == "in_progress"] == ["WP01"], "both claimants passed the occupancy scan (#5796)\n" + out
    assert "WRITE_CHECKOUT_OCCUPIED" in out


def test_agent_claim_with_a_checkout_lock_held_past_its_bound_names_status_lock_held(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """F7: the agent claim prints the STATUS_LOCK_HELD code (exit 1) instead of a bare error."""
    import specify_cli.status as status_pkg

    repo, mission = _build_flat_two_lane_mission(tmp_path, monkeypatch, mission_slug="agent-lock-held")
    _make_single_branch(repo, mission)
    real_lock = status_pkg.write_checkout_claim_lock
    monkeypatch.setattr(status_pkg, "write_checkout_claim_lock", lambda root, **_kw: real_lock(root, timeout=0.2))

    holding, release = threading.Event(), threading.Event()

    def _hold() -> None:
        with locking.write_checkout_claim_lock(repo):
            holding.set()
            release.wait(WAIT_SECONDS)

    holder = threading.Thread(target=_hold, name="checkout-holder", daemon=True)
    holder.start()
    assert holding.wait(WAIT_SECONDS)
    try:
        rc = _invoke("agent", "action", "implement", "WP01", "--mission", mission, "--agent", "alice", "--allow-sparse-checkout")
    finally:
        release.set()
        holder.join(WAIT_SECONDS)

    out = capsys.readouterr().out
    assert rc == 1
    assert "STATUS_LOCK_HELD" in out and "Timed out acquiring status lock" in out


def test_checkout_claim_lock_is_shared_across_missions_of_one_checkout(tmp_path: Path) -> None:
    """A claimant of another single_branch Mission waits for the checkout lock too (cross-Mission arm)."""
    from tests.lanes.test_checkout_occupancy import _init_repo, _write_repo_root_lane, _write_single_branch_meta
    from specify_cli.lanes.compute import PLANNING_LANE_ID as repo_root_lane
    from specify_cli.workspace.context import ResolvedWorkspace

    repo = tmp_path / "repo"
    _init_repo(repo)
    for slug, mission_id in (("cross-a", "01CROSSAAAAAAAAAAAAAAAAAAA"), ("cross-b", "01CROSSBBBBBBBBBBBBBBBBBBB")):
        _write_single_branch_meta(repo, slug, mission_id)
        _write_repo_root_lane(repo, slug, "WP01")

    def _workspace(slug: str) -> ResolvedWorkspace:
        return ResolvedWorkspace(
            mission_slug=slug,
            wp_id="WP01",
            execution_mode="code_change",
            mode_source="test",
            resolution_kind="repo_root",
            workspace_name=repo_root_lane,
            worktree_path=repo,
            branch_name=None,
            lane_id=repo_root_lane,
            lane_wp_ids=["WP01"],
        )

    holding = threading.Event()
    release = threading.Event()
    order: list[str] = []

    def _first() -> None:
        with ExitStack() as stack:
            workflow_executor.enter_checkout_claim_lock(stack, repo, "cross-a", _workspace("cross-a"))
            order.append("a-in")
            holding.set()
            assert release.wait(WAIT_SECONDS)
            order.append("a-out")

    def _second() -> None:
        with ExitStack() as stack:
            workflow_executor.enter_checkout_claim_lock(stack, repo, "cross-b", _workspace("cross-b"))
            order.append("b-in")

    t1 = threading.Thread(target=_first)
    t1.start()
    assert holding.wait(WAIT_SECONDS)
    t2 = threading.Thread(target=_second)
    t2.start()
    t2.join(0.5)
    assert t2.is_alive(), "the second Mission's claimant entered while the first held the checkout lock"
    release.set()
    t1.join(WAIT_SECONDS)
    t2.join(WAIT_SECONDS)
    assert order == ["a-in", "a-out", "b-in"]


def test_lane_worktree_claims_take_no_checkout_lock(tmp_path: Path) -> None:
    from specify_cli.workspace.context import ResolvedWorkspace

    lane_workspace = ResolvedWorkspace(
        mission_slug="m",
        wp_id="WP01",
        execution_mode="code_change",
        mode_source="test",
        resolution_kind="lane_workspace",
        workspace_name="lane-a",
        worktree_path=tmp_path,
        branch_name=None,
        lane_id="lane-a",
        lane_wp_ids=["WP01"],
    )
    with ExitStack() as stack:
        workflow_executor.enter_checkout_claim_lock(stack, tmp_path, "m", lane_workspace)
        assert not locking._get_thread_locks()
