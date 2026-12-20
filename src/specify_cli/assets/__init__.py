"""Core's own delivery assets: operating skills, command shells, scaffold templates and schemas.

Moved unchanged out of the deleted governance package (Mission
core-consumes-only-01MA3P9W, FR-018, research R-04/R-05). These are Core's
files, installed by ``init`` and ``upgrade``; they are not governance material
and nothing here is resolved, layered or defaulted.
"""

from __future__ import annotations

from pathlib import Path

__all__ = ["commands_root", "schemas_root", "skills_root", "templates_root"]

_ASSETS_ROOT = Path(__file__).resolve().parent


def skills_root() -> Path:
    """Return the directory holding Core's skill directories (one per skill)."""
    return _ASSETS_ROOT / "skills"


def commands_root() -> Path:
    """Return the directory holding Core's command shells, one ``<command>.md`` per command.

    A shell says how to drive Spec Kitty for a command and carries no step
    guidance: the step prompt comes from the Mission's recorded definition at
    run time (FR-011).
    """
    return _ASSETS_ROOT / "commands"


def templates_root() -> Path:
    """Return the directory holding Core's scaffold templates."""
    return _ASSETS_ROOT / "templates"


def schemas_root() -> Path:
    """Return the directory holding Core's own schemas (the occurrence-map schema)."""
    return _ASSETS_ROOT / "schemas"
