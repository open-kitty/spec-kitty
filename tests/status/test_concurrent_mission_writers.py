"""Concurrent Mission writers on ``agent action implement`` (WP02): the claim window's locks and what the second claimant sees."""

from __future__ import annotations

import json
import subprocess
import threading
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import Any

import pytest
import typer
import typer.main

import specify_cli.cli.commands.agent.workflow as workflow
import specify_cli.cli.commands.agent.workflow_executor as workflow_executor
import specify_cli.status.locking as locking
from specify_cli import app as root_app
from specify_cli.lanes.compute import PLANNING_LANE_ID
from specify_cli.lanes.models import ExecutionLane
from specify_cli.lanes.persistence import read_lanes_json, write_lanes_json
from tests._support.status_seed import status_rows
from tests.specify_cli.cli.commands.agent.test_issue_4905_coord_staging import (
    _build_flat_two_lane_mission,
    _build_two_lane_coord_mission,
)

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

#: Upper bound for every cross-thread wait; a regression fails with a message instead of hanging.
WAIT_SECONDS = 120.0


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


def _lane_of(rows: list[dict[str, Any]], wp_id: str) -> str | None:
    lane = None
    for row in rows:
        if row.get("wp_id") == wp_id and row.get("to_lane"):
            lane = row["to_lane"]
    return lane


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
    rows = status_rows(feature_dir)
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
    from specify_cli.lanes.compute import PLANNING_LANE_ID as repo_root_lane
    from specify_cli.workspace.context import ResolvedWorkspace
    from tests.lanes.test_checkout_occupancy import _init_repo, _write_repo_root_lane, _write_single_branch_meta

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
