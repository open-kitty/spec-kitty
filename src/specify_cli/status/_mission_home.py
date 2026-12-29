"""Where a Mission's identity and recorded definition are read from, whichever of its directories a caller holds.

A status door may hold the coordination worktree's copy of the Mission directory. ``meta.json`` and the
recorded Mission Type are planning artifacts, so that copy need not have them.
"""

from __future__ import annotations

from pathlib import Path

__all__ = ["mission_home"]


def mission_home(mission_dir: Path, artifact: str) -> Path:
    """*mission_dir* when it holds *artifact*, else the Mission's primary planning directory."""
    if (mission_dir / artifact).exists():
        return mission_dir
    from .emit import _primary_planning_dir  # noqa: PLC0415 -- emit imports the status models this package loads first

    return _primary_planning_dir(mission_dir)
