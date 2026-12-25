"""#8557: the stale-lane auto-rebase never runs over an operator's operation in progress.

``consolidate`` (with ``--keep-worktree`` or a retaining Mission, when its preflight does not
check the lane checkouts) and the lifecycle sync auto-rebase a stale lane in its checkout. With
an operator's merge in progress there, the tool merge failed, and the failure path's guarded
``merge --abort`` discarded that merge, staged resolution included: the guard reads a staged,
merge-changed path as the merge's own output. The auto-rebase now halts before its merge.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from specify_cli.lanes.auto_rebase import attempt_auto_rebase
from tests.lanes.test_auto_rebase_additive import _init_repo, _make_lane, _make_lane_worktree, _run

pytestmark = pytest.mark.git_repo

_SLUG = "008-demo"
_MISSION_BRANCH = f"kitty/mission-{_SLUG}"
_LANE_BRANCH = f"{_MISSION_BRANCH}-lane-a"


def _stale_lane(tmp_path: Path) -> tuple[Path, Path]:
    """A lane whose ``shared.txt`` conflicts with the Mission branch's."""
    repo = _init_repo(tmp_path)
    _run(["git", "branch", _MISSION_BRANCH, "main"], repo)
    _run(["git", "checkout", "-q", _MISSION_BRANCH], repo)
    (repo / "shared.txt").write_text("mission\n")
    _run(["git", "add", "shared.txt"], repo)
    _run(["git", "commit", "-qm", "mission: shared"], repo)
    _run(["git", "checkout", "-q", "main"], repo)
    worktree = _make_lane_worktree(repo, _SLUG, "lane-a", _LANE_BRANCH)
    for key, value in (("user.email", "test@spec-kitty"), ("user.name", "test")):
        _run(["git", "config", key, value], worktree)
    (worktree / "shared.txt").write_text("lane\n")
    _run(["git", "add", "shared.txt"], worktree)
    _run(["git", "commit", "-qm", "lane: shared"], worktree)
    return repo, worktree


def test_an_operators_staged_merge_resolution_survives_the_auto_rebase(tmp_path: Path) -> None:
    repo, worktree = _stale_lane(tmp_path)
    assert _run(["git", "merge", "--no-ff", _MISSION_BRANCH], worktree, check=False).returncode != 0
    _run(["git", "checkout", "--theirs", "shared.txt"], worktree)
    _run(["git", "add", "shared.txt"], worktree)
    staged = _run(["git", "diff", "--cached"], worktree).stdout
    head = _run(["git", "rev-parse", "HEAD"], worktree).stdout

    report = attempt_auto_rebase(_make_lane(), _LANE_BRANCH, _MISSION_BRANCH, repo, worktree, mission_slug=_SLUG)

    assert report.succeeded is False
    assert report.halt_reason is not None and "MERGE_HEAD exists" in report.halt_reason and str(worktree) in report.halt_reason
    assert _run(["git", "rev-parse", "-q", "--verify", "MERGE_HEAD"], worktree, check=False).returncode == 0
    assert _run(["git", "diff", "--cached"], worktree).stdout == staged
    assert _run(["git", "rev-parse", "HEAD"], worktree).stdout == head


def test_a_rebase_in_progress_halts_the_auto_rebase(tmp_path: Path) -> None:
    repo, worktree = _stale_lane(tmp_path)
    assert _run(["git", "rebase", _MISSION_BRANCH], worktree, check=False).returncode != 0

    report = attempt_auto_rebase(_make_lane(), _LANE_BRANCH, _MISSION_BRANCH, repo, worktree, mission_slug=_SLUG)

    assert report.succeeded is False and report.halt_reason is not None and "REBASE_HEAD exists" in report.halt_reason, report.halt_reason
    located = _run(["git", "rev-parse", "--git-path", "rebase-merge"], worktree).stdout.strip()
    assert (worktree / located).is_dir(), "the operator's rebase is still in progress"
    _run(["git", "rebase", "--abort"], worktree)
