"""Whether a git operation is in progress in a checkout: the one probe asked before a tool merge runs there (#8520, #8557).

A tool merge into a lane checkout must not start while the operator has a merge, rebase,
cherry-pick or revert in progress there: git refuses the tool's merge in a way the caller
cannot tell from a content conflict, and the caller's conflict cleanup (``merge --abort``)
then aborts the operator's operation, losing a staged resolution. Each caller asks this
probe before its first git write and stops with its own refusal.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

__all__ = ["operation_in_progress"]

#: What marks a git operation in progress in a checkout: refs, then state directories (``--git-path``).
_IN_PROGRESS_REFS = ("MERGE_HEAD", "REBASE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD")
_IN_PROGRESS_DIRS = ("rebase-merge", "rebase-apply")


def operation_in_progress(worktree_path: Path) -> str | None:
    """What shows an operation in progress in *worktree_path* (for example ``MERGE_HEAD exists``), or ``None``."""
    for ref in _IN_PROGRESS_REFS:
        probe = subprocess.run(["git", "rev-parse", "-q", "--verify", ref], cwd=str(worktree_path), capture_output=True, text=True)
        if probe.returncode == 0:
            return f"{ref} exists"
    for name in _IN_PROGRESS_DIRS:
        located = subprocess.run(["git", "rev-parse", "--git-path", name], cwd=str(worktree_path), capture_output=True, text=True)
        if located.returncode == 0 and located.stdout.strip() and (worktree_path / located.stdout.strip()).is_dir():
            return f"a rebase is in progress ({name})"
    return None
