"""Where each template a Mission uses comes from (``spec-kitty config --show-origin``).

Core reads a Mission's templates from one place only: the definition recorded in
it at create (``kitty-specs/<mission>/mission-type/``). This module lists those,
per template, and says plainly when there are none. Files under
``.kittify/overrides/`` are not read (the override tier is retired, Operator
ruling (b)), so they are not listed as a source.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from runtime.next.mission_definition import FROZEN_DEFINITION_DIRNAME
from specify_cli.runtime.resolver import COMMAND_TEMPLATES_SUBDIR, TEMPLATES_SUBDIR, ResolutionTier, recorded_paths

# ``OriginEntry`` is the element type ``collect_origins`` returns; no caller names it.
__all__ = ["collect_origins"]

_KINDS = ((TEMPLATES_SUBDIR, "template"), (COMMAND_TEMPLATES_SUBDIR, "command"))


@dataclass(frozen=True)
class OriginEntry:
    """One template and the file it comes from, or why there is none."""

    asset_type: str  # "template" or "command"
    name: str
    resolved_path: Path | None
    tier: str | None  # "recorded", or None when there is none
    error: str | None


def collect_origins(repo_root: Path, *, mission_dir: Path | None = None) -> list[OriginEntry]:
    """Every template the Mission's recorded definition carries, or, per kind, why there is none.

    ``repo_root`` is accepted for the caller's context only: nothing under it
    other than the Mission's recorded definition is a template source.
    """
    del repo_root
    entries: list[OriginEntry] = []
    for subdir, kind in _KINDS:
        if mission_dir is None:
            entries.append(OriginEntry(kind, "(none)", None, None, f"name a Mission with --mission to list its recorded {subdir}"))
            continue
        base = mission_dir / FROZEN_DEFINITION_DIRNAME / subdir
        recorded = recorded_paths(mission_dir, subdir)
        entries.extend(OriginEntry(kind, path.relative_to(base).as_posix(), path, ResolutionTier.RECORDED.value, None) for path in recorded)
        if not recorded:
            entries.append(OriginEntry(kind, "(none)", None, None, f"no {subdir} in the recorded definition of {mission_dir.name}"))
    return entries
