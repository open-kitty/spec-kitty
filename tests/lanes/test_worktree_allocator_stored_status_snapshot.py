"""#5160 friction 1: both-sides-divergent stored status files never block lane allocation.

A Mission an earlier release worked on carries a committed ``status.events.jsonl`` and
``status.json``: an archive no merge driver knows. A both-sides divergence conflicts, and the
allocator used to raise
``DependencyLaneMergeConflictError``: a hard stop with no operator-fixable cause. The receiving
side keeps its copy and the merge completes, while a genuine human-authored conflict still
fails closed (no green-washing).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from specify_cli.lanes.branch_naming import code_lane_branch_name
from specify_cli.lanes.consolidation import _ensure_merge_driver_git_config, keep_receiving_status_files, make_merge_env
from specify_cli.lanes.models import ExecutionLane, LanesManifest
from specify_cli.lanes.worktree_allocator import (
    DependencyLaneMergeConflictError,
    _merge_dependency_lane_tips,
)

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

MISSION_SLUG = "rematerialize-5160"
MISSION_ID = "01KYHQ9FTN3W7C5J4K2M6R8QDS"


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout.strip()


def _init_repo(repo: Path) -> None:
    repo.mkdir(parents=True)
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "t@example.com")
    _git(repo, "config", "user.name", "Test")
    _git(repo, "config", "commit.gpgsign", "false")
    (repo / "seed.txt").write_text("seed\n", encoding="utf-8")
    _git(repo, "add", "seed.txt")
    _git(repo, "commit", "-q", "-m", "seed (spec-kitty init shape)")


def _write_event(feature_dir: Path, *, event_id: str, wp_id: str, at: str) -> None:
    feature_dir.mkdir(parents=True, exist_ok=True)
    line = json.dumps(
        {
            "event_id": event_id,
            "mission_slug": MISSION_SLUG,
            "wp_id": wp_id,
            "from_lane": "genesis",
            "to_lane": "planned",
            "at": at,
            "actor": "seed",
            "force": False,
            "execution_mode": "worktree",
            "reason": None,
            "review_ref": None,
            "evidence": None,
        }
    )
    (feature_dir / "status.events.jsonl").write_text(line + "\n", encoding="utf-8")


def _write_divergent_snapshot(feature_dir: Path, marker: str) -> None:
    """Write a divergent (non-driver) status.json so the merge add/add conflicts."""
    feature_dir.mkdir(parents=True, exist_ok=True)
    (feature_dir / "status.json").write_text(json.dumps({"stale_side": marker}) + "\n", encoding="utf-8")


def _use_venv_spec_kitty_on_path(monkeypatch: pytest.MonkeyPatch) -> None:
    venv_bin = str(Path(sys.executable).parent)
    monkeypatch.setenv("PATH", venv_bin + os.pathsep + os.environ.get("PATH", ""))


def _manifest() -> tuple[ExecutionLane, LanesManifest]:
    dep_lane = ExecutionLane(
        lane_id="lane-dep",
        wp_ids=("WP02",),
        write_scope=("src/**",),
        predicted_surfaces=("core",),
        depends_on_lanes=(),
        parallel_group=0,
    )
    dependent_lane = ExecutionLane(
        lane_id="lane-c",
        wp_ids=("WP01",),
        write_scope=("src/**",),
        predicted_surfaces=("core",),
        depends_on_lanes=("lane-dep",),
        parallel_group=1,
    )
    manifest = LanesManifest(
        version=1,
        mission_slug=MISSION_SLUG,
        mission_id=MISSION_ID,
        mission_branch=f"kitty/mission-{MISSION_SLUG}",
        target_branch="main",
        lanes=[dep_lane, dependent_lane],
        computed_at="2026-08-22T10:00:00Z",
        computed_from="test",
    )
    return dependent_lane, manifest


def _setup_divergent_lanes(tmp_path: Path, *, human_conflict: bool) -> tuple[Path, Path]:
    """Build a dep branch and dependent worktree that both add status.events.jsonl
    AND status.json, each side with its own content. Optionally add a human-authored
    both-sides conflict (src/app.py). Returns (repo, dependent_worktree)."""
    repo = tmp_path / "repo"
    _init_repo(repo)
    return _add_divergent_lanes(repo, human_conflict=human_conflict)


def _add_divergent_lanes(repo: Path, *, human_conflict: bool) -> tuple[Path, Path]:
    """The divergent dep branch and dependent worktree on an initialised ``repo``."""
    feature_dir = repo / "kitty-specs" / MISSION_SLUG
    dep_branch = code_lane_branch_name(MISSION_SLUG, "lane-dep")

    _git(repo, "branch", dep_branch)
    _git(repo, "checkout", "-q", dep_branch)
    _write_event(feature_dir, event_id="01EVTDEP0000000000000000AA", wp_id="WP02", at="2026-08-22T09:00:00Z")
    _write_divergent_snapshot(feature_dir, "dep")
    if human_conflict:
        (repo / "src").mkdir(exist_ok=True)
        (repo / "src" / "app.py").write_text("DEP_SIDE = 1\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "status: dep lane event + snapshot")
    _git(repo, "checkout", "-q", "main")

    dependent_branch = code_lane_branch_name(MISSION_SLUG, "lane-c")
    dependent_wt = repo / ".worktrees" / f"{MISSION_SLUG}-lane-c"
    dependent_wt.parent.mkdir(parents=True, exist_ok=True)
    _git(repo, "worktree", "add", "-b", dependent_branch, str(dependent_wt), "main")
    dep_feature = dependent_wt / "kitty-specs" / MISSION_SLUG
    _write_event(dep_feature, event_id="01EVTDEPENDENT000000000BB", wp_id="WP01", at="2026-08-22T08:00:00Z")
    _write_divergent_snapshot(dep_feature, "dependent")
    if human_conflict:
        (dependent_wt / "src").mkdir(exist_ok=True)
        (dependent_wt / "src" / "app.py").write_text("DEPENDENT_SIDE = 2\n", encoding="utf-8")
    _git(dependent_wt, "add", "-A")
    _git(dependent_wt, "commit", "-q", "-m", "status: dependent lane event + snapshot")
    return repo, dependent_wt


def test_divergent_stored_status_keeps_the_receiving_side_and_does_not_block(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, dependent_wt = _setup_divergent_lanes(tmp_path, human_conflict=False)
    dependent_lane, manifest = _manifest()
    _use_venv_spec_kitty_on_path(monkeypatch)

    # Pre-fix this raised DependencyLaneMergeConflictError on the status.json
    # add/add divergence; now the receiving side's copy stays and the merge completes.
    _merge_dependency_lane_tips(repo, dependent_wt, MISSION_SLUG, dependent_lane, manifest)

    feature_dir = dependent_wt / "kitty-specs" / MISSION_SLUG
    assert json.loads((feature_dir / "status.json").read_text(encoding="utf-8")) == {"stale_side": "dependent"}

    # The archived log keeps the receiving side too; the two sides are never united.
    events_text = (feature_dir / "status.events.jsonl").read_text(encoding="utf-8")
    assert "01EVTDEP0000000000000000AA" not in events_text
    assert "01EVTDEPENDENT000000000BB" in events_text


def test_human_authored_conflict_still_fails_closed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, dependent_wt = _setup_divergent_lanes(tmp_path, human_conflict=True)
    dependent_lane, manifest = _manifest()
    _use_venv_spec_kitty_on_path(monkeypatch)

    # A genuine human-authored both-sides conflict (src/app.py) must still fail
    # closed — keeping a stored snapshot must never green-wash it.
    with pytest.raises(DependencyLaneMergeConflictError):
        _merge_dependency_lane_tips(repo, dependent_wt, MISSION_SLUG, dependent_lane, manifest)


def test_every_conflicted_snapshot_keeps_the_receiving_side(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The own Mission's and another Mission's conflicted snapshots keep the receiving side's bytes."""
    _use_venv_spec_kitty_on_path(monkeypatch)
    repo = tmp_path / "repo"
    _init_repo(repo)
    _ensure_merge_driver_git_config(repo)
    own_dir = repo / "kitty-specs" / MISSION_SLUG
    other_dir = repo / "kitty-specs" / "other-landed-01BBBBBB"
    _write_event(own_dir, event_id="01KYHQA0000000000000000001", wp_id="WP01", at="2026-08-22T10:00:00+00:00")
    _write_event(other_dir, event_id="01KYHQB0000000000000000001", wp_id="WP01", at="2026-08-22T10:00:00+00:00")
    _write_divergent_snapshot(own_dir, "base")
    _write_divergent_snapshot(other_dir, "base")
    _git(repo, "add", "kitty-specs")
    _git(repo, "commit", "-q", "-m", "seed two Missions")

    _git(repo, "checkout", "-q", "-b", "incoming")
    _write_divergent_snapshot(own_dir, "incoming")
    _write_divergent_snapshot(other_dir, "incoming")
    _git(repo, "commit", "-q", "-am", "incoming: both snapshots drift")
    _git(repo, "checkout", "-q", "main")
    _write_divergent_snapshot(own_dir, "receiving")
    _write_divergent_snapshot(other_dir, "receiving")
    _git(repo, "commit", "-q", "-am", "receiving: both snapshots drift")
    receiving = (other_dir / "status.json").read_bytes()

    env = make_merge_env()
    merge = subprocess.run(["git", "-C", str(repo), "merge", "--no-commit", "incoming"], capture_output=True, text=True, env=env)
    assert merge.returncode != 0

    assert keep_receiving_status_files(repo, env) is True

    for directory in (own_dir, other_dir):
        assert (directory / "status.json").read_bytes() == receiving
        relative = (directory / "status.json").relative_to(repo).as_posix()
        assert subprocess.run(["git", "-C", str(repo), "show", f":{relative}"], capture_output=True, check=True).stdout == receiving
    assert _git(repo, "diff", "--name-only", "--diff-filter=U") == ""
