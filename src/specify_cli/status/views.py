"""Read-side helpers over the canonical status event log.

Holds the in-progress git-operation probe and the renderer for post-mission
lifecycle events. The event log is the sole source of truth.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

# Git-operation marker files/dirs that signal an in-progress operation during
# which tracked status MUST NOT be re-materialized (FR-005 / C-RT-1, #1789/#1062).
# These names are resolved against BOTH the per-worktree gitdir and the shared
# common gitdir, because a marker may live in either depending on the operation
# and whether the caller is in a linked worktree or the primary checkout.
_GIT_OP_MARKERS: tuple[str, ...] = (
    "rebase-merge",  # interactive / merge-backend rebase in progress
    "rebase-apply",  # am / apply-backend rebase in progress
    "MERGE_HEAD",  # merge in progress (conflicted or otherwise)
    "CHERRY_PICK_HEAD",  # cherry-pick in progress
    "REVERT_HEAD",  # revert in progress (same hazard class as cherry-pick)
    "sequencer",  # multi-commit cherry-pick/revert/rebase sequence in progress
    "index.lock",  # index is being mutated by another git process
)


def _resolve_git_dirs(repo_root: Path) -> tuple[Path, ...]:
    """Resolve the gitdir(s) to scan for in-progress git-operation markers.

    Returns the per-worktree gitdir and the shared common gitdir (deduplicated).
    Handles the three layouts:

    - **Primary checkout** — ``<repo_root>/.git`` is a directory; it is both the
      per-worktree gitdir and the common gitdir.
    - **Linked worktree** — ``<repo_root>/.git`` is a *file* of the form
      ``gitdir: /path/to/.git/worktrees/<name>``; the common gitdir is the
      parent of the ``worktrees/`` directory.
    - **Missing / non-repo** — returns an empty tuple; the caller treats an
      unresolvable repository conservatively (no git op detected, materialize
      proceeds as before — C-004).

    This is filesystem-only (no subprocess) so it is safe to call on every
    daemon/dashboard read without process-spawn overhead, and cannot itself
    perturb a concurrent git operation.
    """
    dirs: list[Path] = []
    git_path = repo_root / ".git"
    if not git_path.exists():
        return tuple(dirs)

    if git_path.is_dir():
        dirs.append(git_path)
        return tuple(dirs)

    # Linked worktree: .git is a file "gitdir: <per-worktree gitdir>".
    try:
        content = git_path.read_text(encoding="utf-8").strip()
    except OSError:
        return tuple(dirs)
    if not content.startswith("gitdir:"):
        return tuple(dirs)
    worktree_gitdir = Path(content.split(":", 1)[1].strip())
    if not worktree_gitdir.exists():
        # Conservative: cannot resolve the gitdir → report nothing rather than
        # guessing.
        return tuple(dirs)

    dirs.append(worktree_gitdir)
    # The common gitdir is the ancestor that contains the ``worktrees`` dir:
    #   <common-gitdir>/worktrees/<name>
    for ancestor in worktree_gitdir.parents:
        if ancestor.name == "worktrees":
            common = ancestor.parent
            if common not in dirs:
                dirs.append(common)
            break
    return tuple(dirs)


def git_operation_in_progress(repo_root: Path) -> bool:
    """Return ``True`` when a git operation is in progress for ``repo_root``.

    Detects rebase (merge- or apply-backend), merge, cherry-pick, revert, and a
    held ``index.lock`` by probing the enumerated :data:`_GIT_OP_MARKERS` against
    both the per-worktree gitdir and the shared common gitdir. During any such
    operation the working tree and tracked status files are in flux, so runtime
    writers MUST NOT re-materialize tracked status (FR-005 / C-RT-1, #1789/#1062).

    The detection is **conservative**: it is purely filesystem-based, never
    spawns a subprocess, and reports ``False`` only when no marker is found and
    the repository resolves cleanly. An unresolvable repository yields ``False``
    so that legitimate materialization is never blocked by a non-repo path
    (C-004); the hazardous direction (skip-when-unsure) is covered because every
    real in-progress operation leaves at least one of these markers on disk.

    Exposed as a reusable public helper: WP11 (dashboard) consumes the same
    detection so reads and the dashboard share one source of truth (IC-12 /
    FR-014(a)).
    """
    for git_dir in _resolve_git_dirs(repo_root):
        for marker in _GIT_OP_MARKERS:
            if (git_dir / marker).exists():
                return True
    return False


def format_post_mission_events(
    post_mission_events: list[dict[str, Any]] | tuple[dict[str, Any], ...],
) -> list[str]:
    """Render post-mission lifecycle events as human-readable history lines (WP02 / T009).

    Consumes the ``post_mission_events`` list carried on the
    :class:`~specify_cli.status.lifecycle.MissionLifecycleResult` (in record order,
    each ``{event_id, event_type, at, payload}``) and produces one line per event in
    the mission lifecycle/history surface:

    * ``MissionCancelled`` → ``cancelled by <actor> — <reason> (<when>)``
    * ``MissionReopened`` → ``re-opened by <actor> — <reason> (<when>)``
    * ``FollowUpRecorded`` → ``follow-up <commit <sha> | PR #<n>> by <actor> (<when>)``

    Returns an empty list when there are no post-mission events, so callers can
    skip the section entirely.
    """
    from .lifecycle_events import FOLLOW_UP_RECORDED, MISSION_CANCELLED, MISSION_REOPENED

    lines: list[str] = []
    for event in post_mission_events:
        if not isinstance(event, dict):
            continue
        event_type = event.get("event_type")
        payload = event.get("payload")
        payload = payload if isinstance(payload, dict) else {}
        if event_type == MISSION_CANCELLED:
            lines.append(f"cancelled by {payload.get('actor') or 'unknown'} — {payload.get('reason') or ''} ({event.get('at') or ''})")
        elif event_type == MISSION_REOPENED:
            actor = payload.get("reopened_by") or "unknown"
            reason = payload.get("reason") or ""
            when = payload.get("reopened_at") or event.get("at") or ""
            suffix = f" — {reason}" if reason else ""
            lines.append(f"re-opened by {actor}{suffix} ({when})")
        elif event_type == FOLLOW_UP_RECORDED:
            actor = payload.get("recorded_by") or "unknown"
            when = event.get("at") or ""
            ref = f"PR #{payload.get('pr_number')}" if payload.get("follow_up_type") == "pr" else f"commit {payload.get('commit_sha')}"
            lines.append(f"follow-up {ref} by {actor} ({when})")
    return lines
