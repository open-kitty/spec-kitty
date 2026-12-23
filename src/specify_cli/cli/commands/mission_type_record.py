"""``spec-kitty mission-type record <mission> <path>``: salvage an in-flight Mission (FR-010).

A Mission an earlier release created records no Mission Type definition, and this
release runs a Mission only from its recorded definition (ADR-0007 I-1). After
``upgrade --in-flight salvage``, the operator continues such a Mission by recording a
definition they supply explicitly. The record is the same one ``agent mission create``
writes (``kitty-specs/<mission>/mission-type/`` plus ``provenance.yaml``), marked
``recorded_after_creation: true`` so it never reads as the definition the Mission was
created with.

A recorded definition is immutable, with one exception (Operator ruling 2026-12-22,
#8446): ``--amend-requirement-kinds`` adds the ``requirement_kinds`` a definition
recorded before Charter rc.7 / Open Packs v0.3.0 could not carry. It copies only that
list from a supplied definition of the same Mission Type into the recorded definition
file, appended after the recorded bytes, which stay as recorded. ``provenance.yaml``
gets the new ``sha256``, keeps the old one as ``superseded_sha256``, and records
``requirement_kinds_amended_at`` and the supplied definition's location and sha256. The
amended record is staged beside the Mission and renamed into place. An amendment is
refused, before anything is written, when the recorded definition already carries a
``requirement_kinds`` key (an explicit declaration is never replaced,
``REQUIREMENT_KINDS_ALREADY_RECORDED``), when the Mission records no definition
(``MISSION_NOT_RECORDED``: record one without the option), when the supplied definition
is of another Mission Type, and when it declares no requirement kinds, or no gated kind
while the type requires a substantive spec, so it would not unblock ``setup-plan``
(``AMEND_DECLARES_NO_GATED_KIND``).

Refusals, each before anything is written:

* ``MISSION_ALREADY_RECORDED``: the Mission records a definition already (a recorded
  definition is immutable, but for ``--amend-requirement-kinds``);
* ``MISSION_RECORD_INCOMPLETE``: the Mission holds a ``mission-type/`` directory that is
  not a complete record (no single definition file with its ``provenance.yaml``), for
  example one an earlier failed write left; it is named, never overwritten;
* ``MISSION_RECORD_WRITE_FAILED``: the record could not be written; it is staged beside
  the Mission and renamed into place, so a failure leaves no ``mission-type/`` behind;
* ``MISSION_META_UNREADABLE``: the Mission's ``meta.json`` cannot be read, so its Mission
  Type cannot be checked against the supplied definition;
* ``SALVAGE_STEP_NOT_IN_DEFINITION``: the Mission's run has issued a step the supplied
  definition does not declare, so it cannot be resumed from that definition; it is
  named, never resumed silently;
* the definition family (``MISSION_DEFINITION_*``): the supplied path is not exactly one
  runnable definition of the Mission's own Mission Type.

Nothing is fetched and nothing is made up: the definition is the one the operator names.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer
from rich.markup import escape

from specify_cli.cli.console import console
from specify_cli.cli.helpers import get_project_root_or_exit
from specify_cli.cli.json_contract import json_error, json_output_guard

if TYPE_CHECKING:
    from runtime.next.mission_definition import MissionDefinition

__all__ = [
    "record_mission_type",
]

_MISSION_ALREADY_RECORDED = "MISSION_ALREADY_RECORDED"
_MISSION_RECORD_INCOMPLETE = "MISSION_RECORD_INCOMPLETE"
_MISSION_RECORD_WRITE_FAILED = "MISSION_RECORD_WRITE_FAILED"
_SALVAGE_STEP_NOT_IN_DEFINITION = "SALVAGE_STEP_NOT_IN_DEFINITION"
_MISSION_NOT_FOUND = "MISSION_NOT_FOUND"
_MISSION_META_UNREADABLE = "MISSION_META_UNREADABLE"
_MISSION_NOT_RECORDED = "MISSION_NOT_RECORDED"
_REQUIREMENT_KINDS_ALREADY_RECORDED = "REQUIREMENT_KINDS_ALREADY_RECORDED"
_AMEND_DECLARES_NO_GATED_KIND = "AMEND_DECLARES_NO_GATED_KIND"


class _SalvageRefused(Exception):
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
        raise _SalvageRefused(_MISSION_NOT_FOUND, f"Mission {mission!r} cannot be found: {exc}") from exc
    if not (directory / "meta.json").is_file():
        raise _SalvageRefused(_MISSION_NOT_FOUND, _not_here_message(repo_root, mission, directory))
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
    """The Mission Type ``meta.json`` names; a corrupt ``meta.json`` refuses (the check is never skipped)."""
    from specify_cli.core.paths import MissionMetaReadError, load_meta_fail_closed

    try:
        meta = load_meta_fail_closed(mission_dir) or {}
    except MissionMetaReadError as exc:
        raise _SalvageRefused(
            _MISSION_META_UNREADABLE,
            f"Mission {mission_dir.name!r}: {mission_dir / 'meta.json'} cannot be read ({exc.cause}), so its Mission Type cannot be checked",
        ) from exc
    value = meta.get("mission_type")
    return value if isinstance(value, str) and value else None


def _issued_step(repo_root: Path, slug: str) -> str | None:
    """The step the Mission's run has issued and not completed, or ``None`` when no run holds one."""
    from runtime.next.runtime_bridge_query import issued_step_id_for_mission

    try:
        return issued_step_id_for_mission(slug, repo_root)
    except (OSError, ValueError, RuntimeError) as exc:
        raise _SalvageRefused(_SALVAGE_STEP_NOT_IN_DEFINITION, f"Mission {slug!r}: its run state cannot be read ({exc}); it is not resumed") from exc


def _record_supplied_definition(repo_root: Path, mission: str, source: Path, *, recorded_at: str) -> tuple[str, str, tuple[Path, ...]]:
    """Record the one definition at ``source`` into ``mission``; returns (slug, definition id, written paths).

    Raises:
        SalvageRefused: the Mission is missing, records a definition already, or has
            issued a step the definition does not declare.
        MissionDefinitionError: ``source`` is not exactly one runnable definition of the
            Mission's Mission Type.
    """
    from runtime.next.mission_definition import (
        MissionDefinitionIdMismatchError,
        MissionDefinitionMalformedError,
        read_supply,
    )

    mission_dir = _mission_dir(repo_root, mission)
    slug = mission_dir.name
    _refuse_present_record(mission_dir, slug)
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
            raise _SalvageRefused(
                _SALVAGE_STEP_NOT_IN_DEFINITION,
                f"Mission {slug!r} is at step {issued!r}, which {source} does not declare; it cannot be resumed from that definition",
            )
        provenance: dict[str, object] = {"source": "supplied", "location": str(source), "recorded_after_creation": True, "recorded_at": recorded_at}
        written = _write_record(definition, mission_dir, provenance)
    return slug, definition.id, written


def _refuse_present_record(mission_dir: Path, slug: str) -> None:
    """Refuse a Mission that records a definition already, or holds an incomplete ``mission-type/``."""
    from runtime.next.mission_definition import FROZEN_DEFINITION_DIRNAME, record_is_complete

    record = mission_dir / FROZEN_DEFINITION_DIRNAME
    if record_is_complete(mission_dir):
        raise _SalvageRefused(
            _MISSION_ALREADY_RECORDED,
            f"Mission {slug!r} already records a Mission Type definition ({FROZEN_DEFINITION_DIRNAME}/); a recorded definition is never replaced",
        )
    if record.exists() or record.is_symlink():
        raise _SalvageRefused(
            _MISSION_RECORD_INCOMPLETE,
            f"Mission {slug!r} holds {FROZEN_DEFINITION_DIRNAME}/ without a complete record (one definition file and its provenance); "
            "it is not overwritten. Check what it holds, remove it, then record again",
        )


def _write_record(definition: MissionDefinition, mission_dir: Path, provenance: dict[str, object]) -> tuple[Path, ...]:
    """Write the record into a staging directory beside the Mission, then rename it into place.

    A failure (refused as ``MISSION_RECORD_WRITE_FAILED``) leaves no ``mission-type/``
    behind, so the Mission still reads as recording no definition.
    """
    from kernel.tree_removal import remove_tool_owned_tree
    from runtime.next.mission_definition import FROZEN_DEFINITION_DIRNAME, freeze_definition

    try:
        staging = Path(tempfile.mkdtemp(prefix=".mission-type-record-", dir=mission_dir))
    except OSError as exc:
        raise _SalvageRefused(_MISSION_RECORD_WRITE_FAILED, f"the record could not be staged in {mission_dir} ({exc})") from exc
    try:
        staged = freeze_definition(definition, staging, provenance)
        os.rename(staging / FROZEN_DEFINITION_DIRNAME, mission_dir / FROZEN_DEFINITION_DIRNAME)
    except OSError as exc:
        raise _SalvageRefused(_MISSION_RECORD_WRITE_FAILED, f"the record could not be written into {mission_dir} ({exc})") from exc
    finally:
        remove_tool_owned_tree(staging, tool_root=mission_dir, reason="mission-type record staging", best_effort=True)
    return tuple(mission_dir / path.relative_to(staging) for path in staged)


def _supplied_definition(source: Path, staging: Path, expected_id: str, slug: str) -> MissionDefinition:
    """The one definition at ``source``, of Mission Type ``expected_id``."""
    from runtime.next.mission_definition import MissionDefinitionIdMismatchError, MissionDefinitionMalformedError, read_supply

    definitions = read_supply(source, staging)
    if len(definitions) != 1:
        raise MissionDefinitionMalformedError(f"{source} holds {len(definitions)} mission-type definitions; supply exactly one")
    definition = definitions[0]
    if definition.id != expected_id:
        raise MissionDefinitionIdMismatchError(f"Mission {slug!r} records Mission Type {expected_id!r}; {source} defines {definition.id!r}")
    return definition


def _check_amendment(recorded: MissionDefinition, supplied: MissionDefinition, slug: str, source: Path) -> None:
    """Refuse an amendment that would replace a declaration or would not unblock the spec gate."""
    from specify_cli.requirement_mapping import RequirementKinds

    if recorded.requirement_kinds_declared:
        raise _SalvageRefused(
            _REQUIREMENT_KINDS_ALREADY_RECORDED,
            f"Mission {slug!r}'s recorded definition already declares requirement_kinds; an explicit declaration is never replaced",
        )
    gated = RequirementKinds.of(supplied).gated
    if not supplied.requirement_kinds_declared or (recorded.requires_substantive_spec and not gated):
        raise _SalvageRefused(
            _AMEND_DECLARES_NO_GATED_KIND,
            f"{source} declares no {'gated ' if supplied.requirement_kinds_declared else ''}requirement kind, so amending "
            f"Mission {slug!r} with it would not let its spec be judged; supply a definition from Open Packs v0.3.0 or later",
        )


def _amended_record(record: Path, staging: Path, supplied: MissionDefinition, provenance: dict[str, object]) -> Path:
    """Stage a copy of ``record`` whose definition file gains ``supplied``'s ``requirement_kinds``; returns the staged directory."""
    import shutil

    import yaml

    from runtime.next.mission_definition import PROVENANCE_FILE, definition_file, load_mission_definition

    staged = staging / record.name
    shutil.copytree(record, staged, symlinks=True)
    path = definition_file(staged)
    recorded_bytes = path.read_bytes()
    # Keep the file's own line ending: a CRLF record (a ``core.autocrlf`` checkout) that gained
    # LF lines would record a digest no checkout reproduces, and every clone would refuse it.
    ending = b"\r\n" if b"\r\n" in recorded_bytes else b"\n"
    separator = b"" if recorded_bytes.endswith(b"\n") or not recorded_bytes else ending
    entries = [{"prefix": kind.prefix, "term": kind.term, "coverage": kind.coverage} for kind in supplied.requirement_kinds]
    block = yaml.safe_dump({"requirement_kinds": entries}, sort_keys=False, allow_unicode=True).encode("utf-8").replace(b"\n", ending)
    path.write_bytes(recorded_bytes + separator + block)
    amended = load_mission_definition(staged)
    record_provenance = {**provenance, "superseded_sha256": provenance.get("sha256", ""), "sha256": amended.digest}
    (staged / PROVENANCE_FILE).write_text(yaml.safe_dump(record_provenance, sort_keys=False), encoding="utf-8")
    return staged


def _amend_requirement_kinds(repo_root: Path, mission: str, source: Path, *, amended_at: str) -> tuple[str, str, tuple[Path, ...]]:
    """Add ``source``'s ``requirement_kinds`` to ``mission``'s recorded definition (#8446); returns (slug, id, written paths)."""
    import yaml

    from kernel.tree_removal import remove_tool_owned_tree
    from runtime.next.mission_definition import FROZEN_DEFINITION_DIRNAME, PROVENANCE_FILE, frozen_definition, record_is_complete

    mission_dir = _mission_dir(repo_root, mission)
    slug = mission_dir.name
    if not record_is_complete(mission_dir):
        raise _SalvageRefused(
            _MISSION_NOT_RECORDED,
            f"Mission {slug!r} records no complete Mission Type definition to amend; record one with `spec-kitty mission-type record {slug} <path>`",
        )
    recorded = frozen_definition(mission_dir)
    assert recorded is not None  # a complete record loads or raises
    record = mission_dir / FROZEN_DEFINITION_DIRNAME
    with tempfile.TemporaryDirectory(prefix=".mission-type-amend-supply-") as supply_staging:
        supplied = _supplied_definition(source, Path(supply_staging), recorded.id, slug)
        _check_amendment(recorded, supplied, slug, source)
        loaded = yaml.safe_load((record / PROVENANCE_FILE).read_text(encoding="utf-8"))
        provenance: dict[str, object] = {str(k): v for k, v in loaded.items()} if isinstance(loaded, dict) else {}
        provenance.update({"requirement_kinds_amended_at": amended_at, "requirement_kinds_source": str(source), "requirement_kinds_source_sha256": supplied.digest})
        try:
            staging = Path(tempfile.mkdtemp(prefix=".mission-type-amend-", dir=mission_dir))
        except OSError as exc:
            raise _SalvageRefused(_MISSION_RECORD_WRITE_FAILED, f"the amendment could not be staged in {mission_dir} ({exc})") from exc
        try:
            staged = _amended_record(record, staging, supplied, provenance)
            superseded = staging / f"{FROZEN_DEFINITION_DIRNAME}.superseded"
            os.rename(record, superseded)
            try:
                os.rename(staged, record)
            except OSError:
                os.rename(superseded, record)
                raise
        except OSError as exc:
            raise _SalvageRefused(_MISSION_RECORD_WRITE_FAILED, f"the amended record could not be written into {mission_dir} ({exc})") from exc
        finally:
            remove_tool_owned_tree(staging, tool_root=mission_dir, reason="mission-type amend staging", best_effort=True)
    written = tuple(sorted(path for path in record.rglob("*") if path.is_file()))
    return slug, recorded.id, written


def record_mission_type(
    mission: Annotated[str, typer.Argument(help="The unfinished Mission (slug, mid8 or id) that records no definition.")],
    source: Annotated[Path, typer.Argument(help="The definition to record: a mission-type directory, or a .tar.gz / .zip archive holding one.")],
    json_output: Annotated[bool, typer.Option("--json", help="Output as JSON.")] = False,
    amend_requirement_kinds: Annotated[
        bool,
        typer.Option(
            "--amend-requirement-kinds",
            help=(
                "Add the requirement_kinds of the supplied definition to a definition the Mission recorded before "
                "Charter rc.7 / Open Packs v0.3.0; nothing else in the record changes."
            ),
        ),
    ] = False,
) -> None:
    """Record a supplied Mission Type definition into an in-flight Mission (salvage after an upgrade).

    The record is marked recorded_after_creation: true.

    Refused when the Mission already records a definition (MISSION_ALREADY_RECORDED).

    Refused when its run is at a step the definition does not declare (SALVAGE_STEP_NOT_IN_DEFINITION).

    With --amend-requirement-kinds, only the supplied definition's requirement_kinds are added to the recorded one.

    Refused when the recorded definition declares them already (REQUIREMENT_KINDS_ALREADY_RECORDED).
    """
    from kernel.clock import now_utc
    from runtime.next.mission_definition import MissionDefinitionError

    from specify_cli.core.paths import get_main_repo_root

    project_root = get_main_repo_root(get_project_root_or_exit(json_output=json_output))
    with json_output_guard(json_output):
        try:
            if amend_requirement_kinds:
                slug, definition_id, written = _amend_requirement_kinds(project_root, mission, source.expanduser(), amended_at=now_utc().isoformat())
            else:
                slug, definition_id, written = _record_supplied_definition(project_root, mission, source.expanduser(), recorded_at=now_utc().isoformat())
        except (_SalvageRefused, MissionDefinitionError) as exc:
            if json_output:
                console.emit_json(json_error(exc.error_code, str(exc)))
            else:
                console.print(f"[red]Refused ({exc.error_code}):[/red] {escape(str(exc))} Nothing was written.")
            raise typer.Exit(1) from exc
    paths = [path.relative_to(project_root).as_posix() for path in written]
    if amend_requirement_kinds:
        _report_amendment(slug, definition_id, paths, json_output=json_output)
        return
    if json_output:
        console.emit_json({"ok": True, "mission": slug, "mission_type": definition_id, "recorded_after_creation": True, "written": paths})
        return
    console.print(f"Recorded Mission Type [cyan]{escape(definition_id)}[/cyan] into [cyan]{escape(slug)}[/cyan] (marked as recorded after creation).")
    record_dir = paths[0].rsplit("/mission-type/", 1)[0] + "/mission-type/"
    console.print(f"Commit {escape(record_dir)} with the Mission, then continue with `spec-kitty next --mission {escape(slug)}`.")


def _report_amendment(slug: str, definition_id: str, paths: list[str], *, json_output: bool) -> None:
    if json_output:
        console.emit_json({"ok": True, "mission": slug, "mission_type": definition_id, "requirement_kinds_amended": True, "written": paths})
        return
    console.print(f"Added the requirement kinds of [cyan]{escape(definition_id)}[/cyan] to [cyan]{escape(slug)}[/cyan]'s recorded definition.")
    record_dir = paths[0].rsplit("/mission-type/", 1)[0] + "/mission-type/"
    console.print(f"Commit {escape(record_dir)} with the Mission, then re-run `spec-kitty agent mission setup-plan --mission {escape(slug)}`.")
