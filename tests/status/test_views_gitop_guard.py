"""The in-progress git-operation probe (``git_operation_in_progress``).

Covers detection of rebase / merge / cherry-pick / revert / held ``index.lock``
markers in the primary checkout, a linked worktree's gitdir and the common
gitdir, and that a real paused ``git rebase`` (not a planted marker) is detected.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from specify_cli.status import git_operation_in_progress
from specify_cli.status.views import (
    _GIT_OP_MARKERS,
    _resolve_git_dirs,
)

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]


def _git(args: list[str], cwd: Path) -> None:
    """Run a git command, raising on non-zero exit."""
    subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        check=True,
        capture_output=True,
        text=True,
    )


def _init_repo(repo_root: Path) -> None:
    repo_root.mkdir(parents=True, exist_ok=True)
    _git(["init", "--initial-branch=main"], repo_root)
    _git(["config", "user.email", "wp07@example.com"], repo_root)
    _git(["config", "user.name", "WP07 Test"], repo_root)
    _git(["config", "commit.gpgsign", "false"], repo_root)


# ---------------------------------------------------------------------------
# T023 — git_operation_in_progress detection (reusable public helper for WP11)
# ---------------------------------------------------------------------------


def test_no_git_op_when_clean(tmp_path: Path) -> None:
    """A clean repo has no in-progress git operation."""
    repo_root = tmp_path / "repo"
    _init_repo(repo_root)
    (repo_root / "f.txt").write_text("x", encoding="utf-8")
    _git(["add", "."], repo_root)
    _git(["commit", "-m", "init"], repo_root)

    assert git_operation_in_progress(repo_root) is False


def test_non_repo_path_is_conservative_false(tmp_path: Path) -> None:
    """A path without a .git resolves to False (never blocks materialization, C-004)."""
    assert git_operation_in_progress(tmp_path / "not-a-repo") is False
    assert _resolve_git_dirs(tmp_path / "not-a-repo") == ()


@pytest.mark.parametrize("marker", _GIT_OP_MARKERS)
def test_each_marker_detected_in_primary_checkout(tmp_path: Path, marker: str) -> None:
    """Every enumerated git-op marker is detected in a primary checkout's gitdir."""
    repo_root = tmp_path / "repo"
    _init_repo(repo_root)
    (repo_root / "f.txt").write_text("x", encoding="utf-8")
    _git(["add", "."], repo_root)
    _git(["commit", "-m", "init"], repo_root)

    git_dir = repo_root / ".git"
    target = git_dir / marker
    # rebase markers are directories; file markers are plain files. The detector
    # only checks existence, so either kind triggers it.
    if marker.startswith("rebase-"):
        target.mkdir()
    else:
        target.write_text("marker", encoding="utf-8")

    assert git_operation_in_progress(repo_root) is True

    target.rmdir() if target.is_dir() else target.unlink()
    assert git_operation_in_progress(repo_root) is False


def test_marker_in_worktree_gitdir_detected(tmp_path: Path) -> None:
    """A marker in a linked worktree's per-worktree gitdir is detected.

    Worktrees store ``.git`` as a *file* pointing at
    ``<common>/worktrees/<name>``; the detector must resolve that pointer and
    probe the per-worktree gitdir, not just ``<worktree>/.git`` (which is a file).
    """
    repo_root = tmp_path / "repo"
    _init_repo(repo_root)
    (repo_root / "f.txt").write_text("x", encoding="utf-8")
    _git(["add", "."], repo_root)
    _git(["commit", "-m", "init"], repo_root)
    _git(["branch", "lane"], repo_root)

    worktree = tmp_path / "wt"
    _git(["worktree", "add", str(worktree), "lane"], repo_root)

    git_dirs = _resolve_git_dirs(worktree)
    # Both the per-worktree gitdir and the shared common gitdir are resolved.
    assert len(git_dirs) == 2

    worktree_gitdir = git_dirs[0]
    rebase_dir = worktree_gitdir / "rebase-merge"
    rebase_dir.mkdir()
    assert git_operation_in_progress(worktree) is True
    rebase_dir.rmdir()
    assert git_operation_in_progress(worktree) is False


def test_marker_in_common_gitdir_detected_from_worktree(tmp_path: Path) -> None:
    """A marker in the shared common gitdir is detected from a linked worktree.

    ``MERGE_HEAD`` / ``index.lock`` may live in the common gitdir; a worktree
    caller must still see the hazard.
    """
    repo_root = tmp_path / "repo"
    _init_repo(repo_root)
    (repo_root / "f.txt").write_text("x", encoding="utf-8")
    _git(["add", "."], repo_root)
    _git(["commit", "-m", "init"], repo_root)
    _git(["branch", "lane"], repo_root)

    worktree = tmp_path / "wt"
    _git(["worktree", "add", str(worktree), "lane"], repo_root)

    common_gitdir = repo_root / ".git"
    lock = common_gitdir / "index.lock"
    lock.write_text("locked", encoding="utf-8")
    assert git_operation_in_progress(worktree) is True
    lock.unlink()
    assert git_operation_in_progress(worktree) is False


# ---------------------------------------------------------------------------
# A real paused rebase is detected, and cleared once it completes
# ---------------------------------------------------------------------------


def test_real_paused_rebase_is_detected_until_it_completes(tmp_path: Path) -> None:
    """A real ``git rebase`` paused on a conflict is detected; a completed one is not."""
    repo_root = tmp_path / "repo"
    _init_repo(repo_root)
    conflict = repo_root / "conflict.txt"
    conflict.write_text("base\n", encoding="utf-8")
    _git(["add", "."], repo_root)
    _git(["commit", "-m", "chore: baseline"], repo_root)

    _git(["checkout", "-b", "topic"], repo_root)
    conflict.write_text("topic-line\n", encoding="utf-8")
    _git(["add", "conflict.txt"], repo_root)
    _git(["commit", "-m", "feat: topic change"], repo_root)

    _git(["checkout", "main"], repo_root)
    conflict.write_text("main-line\n", encoding="utf-8")
    _git(["add", "conflict.txt"], repo_root)
    _git(["commit", "-m", "feat: main change"], repo_root)

    _git(["checkout", "topic"], repo_root)
    assert git_operation_in_progress(repo_root) is False

    rebase = subprocess.run(["git", "rebase", "main"], cwd=str(repo_root), capture_output=True, text=True)
    assert rebase.returncode != 0, "rebase should pause on conflict"
    assert git_operation_in_progress(repo_root) is True

    conflict.write_text("resolved\n", encoding="utf-8")
    _git(["add", "conflict.txt"], repo_root)
    cont = subprocess.run(
        ["git", "rebase", "--continue"],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        env={**os.environ, "GIT_EDITOR": "true"},
    )
    assert cont.returncode == 0, f"rebase --continue failed: {cont.stderr}"
    assert git_operation_in_progress(repo_root) is False
