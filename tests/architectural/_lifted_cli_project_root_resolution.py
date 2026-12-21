"""Single home of the project-root resolution tests (#5015).

The git-resolution failure rendering (#4123) left with its only callers, the
deleted charter subcommands (Mission core-consumes-only-01MA3P9W, FR-001).

``tests/specify_cli/cli/test_helpers.py`` (out of matrix) and its always-on lift
``tests/architectural/test_lifted_cli_project_root_resolution.py`` both import these, so the per-PR gate runs
exactly what the source suite runs and the two cannot drift apart.
"""

from __future__ import annotations

from pathlib import Path

from specify_cli.cli.helpers import get_project_root_or_exit


def test_get_project_root_or_exit_succeeds_in_worktree(tmp_path: Path) -> None:
    """get_project_root_or_exit returns main repo root when called from a git worktree."""
    main_repo = tmp_path / "main_repo"
    (main_repo / ".kittify").mkdir(parents=True)
    worktrees_dir = main_repo / ".git" / "worktrees" / "test_lane"
    worktrees_dir.mkdir(parents=True)

    worktree = tmp_path / "worktree"
    worktree.mkdir()
    (worktree / ".git").write_text(f"gitdir: {worktrees_dir}\n")

    result = get_project_root_or_exit(start=worktree)
    assert result == main_repo
