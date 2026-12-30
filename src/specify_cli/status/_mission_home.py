"""Where a Mission's identity and recorded definition are read from, whichever of its directories a caller holds.

``meta.json`` and the recorded Mission Type are planning artifacts. A coordination worktree may hold no copy
of them, or a stale one, so its copy is read only when the primary planning directory has none.
"""

from __future__ import annotations

from pathlib import Path

__all__ = ["mission_home"]


def _names_coordination_worktree(mission_dir: Path) -> bool:
    parts = mission_dir.parts
    return any(parent == ".worktrees" and name.endswith("-coord") for parent, name in zip(parts, parts[1:], strict=False))


def mission_home(mission_dir: Path, artifact: str) -> Path:
    """The directory of the Mission *mission_dir* belongs to that holds *artifact*.

    That is *mission_dir* itself, unless it lies in a coordination worktree or lacks the artifact: then the
    primary planning directory when it has one, or when neither has.
    """
    held = (mission_dir / artifact).exists()
    if held and not _names_coordination_worktree(mission_dir):
        return mission_dir
    from .emit import _primary_planning_dir  # noqa: PLC0415 -- emit imports the status models this package loads first

    primary = _primary_planning_dir(mission_dir)
    return mission_dir if held and not (primary / artifact).exists() else primary
