"""A coordination-routed create opens the coordination surface and records in the ledger (#5440).

Through the real ``create_mission_core`` entry point over real temporary git repositories: the
Mission's status starts in its ledger, so create commits nothing on the coordination branch and
writes no status log on either surface.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from mission_runtime import MissionTopology
from specify_cli.core.mission_creation import create_mission_core
from specify_cli.status.reducer import materialize_snapshot

from tests.core.test_mission_create_scaffold_rollback import _init_git_repo, _mission_summary

pytestmark = [pytest.mark.integration, pytest.mark.git_repo, pytest.mark.usefixtures("real_events")]

_STATUS_LOG = "status.events.jsonl"


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True).stdout


def _tree(repo: Path, ref: str) -> list[str]:
    return _git(repo, "ls-tree", "-r", "--name-only", ref).splitlines()


@pytest.fixture(autouse=True)
def _cwd_outside_any_worktree(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The worktree-context guard reads the real process cwd, and pytest may run
    from inside a lane worktree. Run each create from the ``tmp_path`` fixture
    repository so the real guard sees a non-worktree checkout (no patch)."""
    monkeypatch.chdir(tmp_path)


def test_lanes_with_coord_create_opens_the_coordination_surface_and_commits_nothing_there(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)

    result = create_mission_core(
        tmp_path,
        "lanes-coord",
        topology=MissionTopology.LANES_WITH_COORD,
        **{"mission": "software-dev", **_mission_summary("lanes-coord")},
    )

    assert result.coordination_branch is not None
    assert [path for path in _tree(tmp_path, result.coordination_branch) if result.mission_slug in path] == []
    (coord_dir,) = (tmp_path / ".worktrees").glob(f"*/kitty-specs/{result.mission_slug}")
    assert list(coord_dir.iterdir()) == []
    assert not list(tmp_path.rglob(_STATUS_LOG))
    assert materialize_snapshot(result.feature_dir).work_packages == {}


def test_coord_create_without_a_coordination_branch_still_starts_the_ledger(tmp_path: Path) -> None:
    """A target that does not resolve to a ref skips the coordination mint; the Mission has a
    ledger all the same, and no coordination worktree and no status log is made."""
    _init_git_repo(tmp_path)

    result = create_mission_core(
        tmp_path,
        "no-coord-branch",
        topology=MissionTopology.COORD,
        target_branch="does-not-exist",
        **{"mission": "software-dev", **_mission_summary("no-coord-branch")},
    )

    assert not list(tmp_path.rglob(_STATUS_LOG))
    assert materialize_snapshot(result.feature_dir).work_packages == {}
    assert not (tmp_path / ".worktrees").exists()
