"""``spec-kitty mission-type record <mission> <path>``: salvage an in-flight Mission (FR-010).

A Mission an earlier release created records no Mission Type definition, and this
release runs a Mission only from its recorded definition (ADR-0007 I-1). After
``upgrade --in-flight salvage``, the operator continues such a Mission by recording a
definition they supply explicitly. The record is the same one ``agent mission create``
writes (``kitty-specs/<mission>/mission-type/`` plus ``provenance.yaml``), marked
``recorded_after_creation: true`` so it never reads as the definition the Mission was
created with.

Refusals, each before anything is written:

* ``MISSION_ALREADY_RECORDED``: the Mission records a definition already (a recorded
  definition is immutable);
* ``SALVAGE_STEP_NOT_IN_DEFINITION``: the Mission's run has issued a step the supplied
  definition does not declare, so it cannot be resumed from that definition; it is
  named, never resumed silently;
* the definition family (``MISSION_DEFINITION_*``): the supplied path is not exactly one
  runnable definition of the Mission's own Mission Type.

Nothing is fetched and nothing is made up: the definition is the one the operator names.
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Annotated

import typer
from rich.markup import escape

from specify_cli.cli.console import console
from specify_cli.cli.helpers import get_project_root_or_exit
from specify_cli.cli.json_contract import json_error, json_output_guard

__all__ = [
    "MISSION_ALREADY_RECORDED",
    "MISSION_NOT_FOUND",
    "SALVAGE_STEP_NOT_IN_DEFINITION",
    "SalvageRefused",
    "record_mission_type",
    "record_supplied_definition",
]

MISSION_ALREADY_RECORDED = "MISSION_ALREADY_RECORDED"
SALVAGE_STEP_NOT_IN_DEFINITION = "SALVAGE_STEP_NOT_IN_DEFINITION"
MISSION_NOT_FOUND = "MISSION_NOT_FOUND"


class SalvageRefused(Exception):
    """A salvage refused before anything was written; ``error_code`` names why."""

    def __init__(self, error_code: str, message: str) -> None:
        super().__init__(message)
        self.error_code = error_code


def _mission_dir(repo_root: Path, mission: str) -> Path:
    """The directory that holds ``mission``'s ``meta.json`` and recorded definition (its PRIMARY metadata home)."""
    from mission_runtime import MissionArtifactKind, placement_seam

    from specify_cli.missions._read_path_resolver import StatusReadPathNotFound

    try:
        directory: Path = placement_seam(repo_root, mission).read_dir(MissionArtifactKind.PRIMARY_METADATA)
    except StatusReadPathNotFound as exc:
        raise SalvageRefused(MISSION_NOT_FOUND, f"Mission {mission!r} cannot be found: {exc}") from exc
    if not (directory / "meta.json").is_file():
        raise SalvageRefused(MISSION_NOT_FOUND, _not_here_message(repo_root, mission, directory))
    return directory


def _not_here_message(repo_root: Path, mission: str, directory: Path) -> str:
    """Why the Mission is not in this checkout; for a Mission on its own branch, the branch to check out.

    Recording onto a branch no checkout holds would need a commit made without a checkout;
    salvage records only in a checkout, so the operator switches to the Mission branch.
    """
    from specify_cli.upgrade.in_flight import branch_missions

    for found in branch_missions(repo_root):
        if found.matches(mission):
            return (
                f"Mission {found.slug!r} lives on its Mission branch {found.branch}, not in this checkout. "
                f"Check it out (`git switch {found.branch}`, or run this in the worktree that holds it), "
                "run `spec-kitty mission-type record` there and commit the record on that branch."
            )
    return f"Mission {mission!r} has no meta.json at {directory}."


def _mission_type(mission_dir: Path) -> str | None:
    from specify_cli.mission_metadata import load_meta

    meta = load_meta(mission_dir, on_malformed="none") or {}
    value = meta.get("mission_type")
    return value if isinstance(value, str) and value else None


def _issued_step(repo_root: Path, slug: str) -> str | None:
    """The step the Mission's run has issued and not completed, or ``None`` when no run holds one."""
    from runtime.next.runtime_bridge_query import issued_step_id_for_mission

    try:
        return issued_step_id_for_mission(slug, repo_root)
    except (OSError, ValueError, RuntimeError) as exc:
        raise SalvageRefused(SALVAGE_STEP_NOT_IN_DEFINITION, f"Mission {slug!r}: its run state cannot be read ({exc}); it is not resumed") from exc


def record_supplied_definition(repo_root: Path, mission: str, source: Path, *, recorded_at: str) -> tuple[str, str, tuple[Path, ...]]:
    """Record the one definition at ``source`` into ``mission``; returns (slug, definition id, written paths).

    Raises:
        SalvageRefused: the Mission is missing, records a definition already, or has
            issued a step the definition does not declare.
        MissionDefinitionError: ``source`` is not exactly one runnable definition of the
            Mission's Mission Type.
    """
    from runtime.next.mission_definition import (
        FROZEN_DEFINITION_DIRNAME,
        MissionDefinitionIdMismatchError,
        MissionDefinitionMalformedError,
        freeze_definition,
        read_supply,
    )

    mission_dir = _mission_dir(repo_root, mission)
    slug = mission_dir.name
    if (mission_dir / FROZEN_DEFINITION_DIRNAME).exists():
        raise SalvageRefused(
            MISSION_ALREADY_RECORDED,
            f"Mission {slug!r} already records a Mission Type definition ({FROZEN_DEFINITION_DIRNAME}/); a recorded definition is never replaced",
        )
    with tempfile.TemporaryDirectory(prefix=".mission-type-record-") as staging:
        definitions = read_supply(source, Path(staging))
        if len(definitions) != 1:
            raise MissionDefinitionMalformedError(f"{source} holds {len(definitions)} mission-type definitions; record exactly one")
        definition = definitions[0]
        expected = _mission_type(mission_dir)
        if expected is not None and definition.id != expected:
            raise MissionDefinitionIdMismatchError(f"Mission {slug!r} is of Mission Type {expected!r}; {source} defines {definition.id!r}")
        issued = _issued_step(repo_root, slug)
        declared = {step.id for step in (*definition.steps, *definition.on_demand_steps)}
        if issued is not None and issued not in declared:
            raise SalvageRefused(
                SALVAGE_STEP_NOT_IN_DEFINITION,
                f"Mission {slug!r} is at step {issued!r}, which {source} does not declare; it cannot be resumed from that definition",
            )
        provenance: dict[str, object] = {"source": "supplied", "location": str(source), "recorded_after_creation": True, "recorded_at": recorded_at}
        written = freeze_definition(definition, mission_dir, provenance)
    return slug, definition.id, written


def record_mission_type(
    mission: Annotated[str, typer.Argument(help="The unfinished Mission (slug, mid8 or id) that records no definition.")],
    source: Annotated[Path, typer.Argument(help="The definition to record: a mission-type directory, or a .tar.gz / .zip archive holding one.")],
    json_output: Annotated[bool, typer.Option("--json", help="Output as JSON.")] = False,
) -> None:
    """Record a supplied Mission Type definition into an in-flight Mission (salvage after an upgrade).

    The record is marked recorded_after_creation: true.

    Refused when the Mission already records a definition (MISSION_ALREADY_RECORDED).

    Refused when its run is at a step the definition does not declare (SALVAGE_STEP_NOT_IN_DEFINITION).
    """
    from kernel.clock import now_utc
    from runtime.next.mission_definition import MissionDefinitionError

    from specify_cli.core.paths import get_main_repo_root

    project_root = get_main_repo_root(get_project_root_or_exit(json_output=json_output))
    with json_output_guard(json_output):
        try:
            slug, definition_id, written = record_supplied_definition(project_root, mission, source.expanduser(), recorded_at=now_utc().isoformat())
        except (SalvageRefused, MissionDefinitionError) as exc:
            if json_output:
                console.emit_json(json_error(exc.error_code, str(exc)))
            else:
                console.print(f"[red]Refused ({exc.error_code}):[/red] {escape(str(exc))} Nothing was written.")
            raise typer.Exit(1) from exc
    paths = [path.relative_to(project_root).as_posix() for path in written]
    if json_output:
        console.emit_json({"ok": True, "mission": slug, "mission_type": definition_id, "recorded_after_creation": True, "written": paths})
        return
    console.print(f"Recorded Mission Type [cyan]{escape(definition_id)}[/cyan] into [cyan]{escape(slug)}[/cyan] (marked as recorded after creation).")
    record_dir = paths[0].rsplit("/mission-type/", 1)[0] + "/mission-type/"
    console.print(f"Commit {escape(record_dir)} with the Mission, then continue with `spec-kitty next --mission {escape(slug)}`.")
