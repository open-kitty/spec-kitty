"""Validation helpers for Spec Kitty missions.

Modules included:

- ``paths`` – checks that the directories a Mission's recorded definition
  declares in its path conventions exist in the workspace (artifact paths
  resolved in the Mission directory, build paths in the project or a candidate
  source root), and reports missing ones with a ``mkdir -p`` or
  ``project.path_conventions`` remedy (``validate_mission_paths``)
"""

from __future__ import annotations

from . import paths

__all__ = ["paths"]
