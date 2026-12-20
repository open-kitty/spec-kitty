"""Template resolution from the one source Core reads: the Mission's recorded definition.

A Mission runs from the definition recorded in it at create
(``kitty-specs/<mission>/mission-type/``, FR-003); its templates are read from
``<mission_dir>/mission-type/<subdir>/<name>`` and nowhere else.

There is no charter, org-pack, user-global, package or project-override tier
(ADR-0007 I-2). The project override tier (``.kittify/overrides/...``) is
retired (Operator ruling (b)): Core never reads files there, and never deletes
or rewrites them either.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from runtime.next.mission_definition import FROZEN_DEFINITION_DIRNAME

__all__ = [
    "COMMAND_TEMPLATES_SUBDIR",
    "TEMPLATES_SUBDIR",
    "ResolutionResult",
    "ResolutionTier",
    "recorded_paths",
    "resolve_command",
    "resolve_template",
]

TEMPLATES_SUBDIR = "templates"
COMMAND_TEMPLATES_SUBDIR = "command-templates"


class ResolutionTier(Enum):
    """Where a template was found: only ever the Mission's recorded definition."""

    RECORDED = "recorded"


@dataclass(frozen=True)
class ResolutionResult:
    """A resolved template: its path and the tier it came from."""

    path: Path
    tier: ResolutionTier


def recorded_paths(mission_dir: Path, subdir: str) -> list[Path]:
    """Every file under ``subdir`` of the Mission's recorded definition."""
    directory = mission_dir / FROZEN_DEFINITION_DIRNAME / subdir
    if not directory.is_dir():
        return []
    return sorted(path for path in directory.rglob("*") if path.is_file())


def _resolve(name: str, subdir: str, mission_dir: Path) -> ResolutionResult:
    candidate = mission_dir / FROZEN_DEFINITION_DIRNAME / subdir / name
    if candidate.is_file():
        return ResolutionResult(path=candidate, tier=ResolutionTier.RECORDED)
    raise FileNotFoundError(f"{subdir}/{name} is not in the recorded definition of {mission_dir.name} ({mission_dir / FROZEN_DEFINITION_DIRNAME})")


def resolve_template(name: str, mission_dir: Path) -> ResolutionResult:
    """Resolve a template from the Mission's recorded definition.

    Raises:
        FileNotFoundError: the recorded definition does not carry it.
    """
    return _resolve(name, TEMPLATES_SUBDIR, mission_dir)


def resolve_command(name: str, mission_dir: Path) -> ResolutionResult:
    """Resolve a command template from the Mission's recorded definition.

    Raises:
        FileNotFoundError: the recorded definition does not carry it.
    """
    return _resolve(name, COMMAND_TEMPLATES_SUBDIR, mission_dir)
