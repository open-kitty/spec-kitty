"""Commit what the end of a ``next`` run writes into the Mission directory.

``next`` calls it after the terminal decision. It lives in the CLI layer because it
commits through :mod:`specify_cli.git`; the runtime loop itself commits nothing.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING

from mission_runtime import MissionArtifactKind, placement_seam

if TYPE_CHECKING:
    from specify_cli.status import StatusReadSurface

logger = logging.getLogger(__name__)

__all__ = ["commit_end_of_run_files"]

#: Files reaching the end of a run writes into the Mission directory (the retrospective record; its row is in the ledger).
_END_OF_RUN_FILES = ("retrospective.yaml",)


def _consolidated_target_dir(repo_root: Path, mission_slug: str) -> Path | None:
    """The status read door's ``CONSOLIDATED_TARGET`` directory of a landed Mission, else ``None``.

    A Mission the door cannot read (not found, an unreadable ref or worktree registry) is
    ``None`` too: the status write seam then gives its own outcome (#7539).
    """
    from specify_cli.coordination.surface_resolver import WorktreeRegistryUnavailable
    from mission_runtime import StatusReadPathNotFound
    from specify_cli.status import StatusReadSource, resolve_status_read

    try:
        surface: StatusReadSurface = resolve_status_read(repo_root, mission_slug)
    except (StatusReadPathNotFound, FileNotFoundError, WorktreeRegistryUnavailable) as exc:
        logger.debug("%r: the read door cannot answer (%s); using the write seam", mission_slug, exc)
        return None
    landed_dir: Path | None = surface.path if surface.source is StatusReadSource.CONSOLIDATED_TARGET else None
    return landed_dir


def commit_end_of_run_files(repo_root: Path, mission_slug: str) -> str | None:
    """Commit what reaching the definition's end wrote into the Mission directory; a one-line warning when it could not.

    The retrospective record is written beside the Mission's artifacts, so it is committed
    where it lies and the next command (``accept``) finds a clean checkout. Only those files
    are staged, so an operator's own edit stays uncommitted (#5905). A landed Mission has
    nothing to commit here: what follows a landing has its own surfaces. The run's history is
    already durable in the ledger, so a commit that fails is reported, never a failed advance;
    the message names the operator's stashed staging when a commit could not restore it.
    """
    from kernel.git.listing import status_entries
    from mission_runtime import resolve_placement_only
    from specify_cli.core.commit_guard import GuardCapability
    from specify_cli.git.commit_helpers import SafeCommitEmptyChangeset, SafeCommitRecoveryFailed, SafeCommitStagedTreeUnchanged, safe_commit

    try:
        if _consolidated_target_dir(repo_root, mission_slug) is not None:
            return None
        location = placement_seam(repo_root, mission_slug).write_dir(MissionArtifactKind.STATUS_STATE)
        root = location.surface_root.resolve()
        candidates = [path for path in (location.path / name for name in _END_OF_RUN_FILES) if path.is_file()]
        pathspecs = tuple(path.resolve().relative_to(root).as_posix() for path in candidates)
        if not pathspecs or not list(status_entries(root, pathspecs=pathspecs, untracked="all")):
            return None
        safe_commit(
            repo_root=repo_root,
            worktree_root=location.surface_root,
            target=resolve_placement_only(repo_root, mission_slug, kind=MissionArtifactKind.STATUS_STATE),
            message=f"chore(next): record the end of the run of {mission_slug}",
            paths=tuple(candidates),
            capability=GuardCapability.STANDARD,
        )
    except (SafeCommitEmptyChangeset, SafeCommitStagedTreeUnchanged):
        return None
    except SafeCommitRecoveryFailed as exc:
        ref = exc.orphan_stash_ref
        stash = f" Your staged changes were stashed at {ref!r}; restore them with `git stash pop --index {ref}`." if ref else ""
        return f"committing the end of the run of {mission_slug} could not restore your staging: {exc}.{stash}"
    except Exception as exc:  # noqa: BLE001 -- the advance is recorded; a commit that fails is only reported
        return f"could not commit the end-of-run files of {mission_slug} ({type(exc).__name__}: {exc}); commit them before accept."
    return None
