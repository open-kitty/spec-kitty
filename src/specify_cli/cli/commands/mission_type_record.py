"""``spec-kitty mission-type record <mission> <path>``: salvage an in-flight Mission (FR-010).

A Mission an earlier release created records no Mission Type definition, and this
release runs a Mission only from its recorded definition (ADR-0007 I-1). After
``upgrade --in-flight salvage``, the operator continues such a Mission by recording a
definition they supply explicitly. The record is the same one ``agent mission create``
writes (``kitty-specs/<mission>/mission-type/`` plus ``provenance.yaml``), marked
``recorded_after_creation: true`` so it never reads as the definition the Mission was
created with.

A recorded definition is immutable. The ``--amend-requirement-kinds`` option that added
``requirement_kinds`` to one was retired before it was released (Afterimage R2, Operator
ruling 24 Dec 2026): no released Core recorded a definition without them, so a Mission that
records one is recreated from a definition that declares them.

Refusals, each before anything is written:

* ``MISSION_ALREADY_RECORDED``: the Mission records a definition already (a recorded
  definition is immutable);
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

Nothing is made up: the definition is the one the operator names, or, in a governed
project, the one its Charter activation supplies (Afterimage R2, commission Q6, Operator
ruling 24 Dec 2026). There ``<path>`` is refused (``MISSION_DEFINITION_GOVERNED``): a local
definition would compete with Charter's. The record obtains the definition for the
Mission's type through the provider seam create uses, and records it with
``source: charter`` and the activation, revision and fingerprints it was read at. When the provider refuses or cannot answer, the operation refuses with the
provider's ``CHARTER_*`` code and nothing is written: the recorded definition, its digest
and the Mission's run state stay as they were. A Mission whose ``meta.json`` names no type
needs ``--mission-type <id>`` there, so the provider is asked for the right one; in an
ungoverned project the option, when given, must name the type of the supplied definition.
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
_MISSION_TYPE_NOT_CHOSEN = "MISSION_TYPE_NOT_CHOSEN"
_DEFINITION_SOURCE_REQUIRED = "MISSION_DEFINITION_SOURCE_REQUIRED"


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


def _record_supplied_definition(
    repo_root: Path, mission: str, source: Path | None, *, recorded_at: str, mission_type: str | None = None
) -> tuple[str, str, tuple[Path, ...]]:
    """Record a definition into ``mission``; returns (slug, definition id, written paths).

    The definition is the one at ``source``, or, in a governed project, the one Charter
    supplies for the Mission's type (``source`` is then refused).

    Raises:
        SalvageRefused: the Mission is missing, records a definition already, or has
            issued a step the definition does not declare.
        GovernanceRefusal: governed, and ``source`` was given or Charter supplied no definition.
        MissionDefinitionError: the definition is not exactly one runnable definition of the
            Mission's Mission Type.
    """
    mission_dir = _mission_dir(repo_root, mission)
    slug = mission_dir.name
    _refuse_present_record(mission_dir, slug)
    expected = _expected_type(mission_dir, slug, mission_type)
    with tempfile.TemporaryDirectory(prefix=".mission-type-record-") as staging:
        definition, provenance = _definition_to_record(repo_root, source, Path(staging), expected, slug, operation="mission-type record")
        issued = _issued_step(repo_root, slug)
        declared = {step.id for step in (*definition.steps, *definition.on_demand_steps)}
        if issued is not None and issued not in declared:
            raise _SalvageRefused(
                _SALVAGE_STEP_NOT_IN_DEFINITION,
                f"Mission {slug!r} is at step {issued!r}, which {provenance.get('location', 'the definition Charter supplies')} does not declare; "
                "it cannot be resumed from that definition",
            )
        written = _write_record(definition, mission_dir, {**provenance, "recorded_after_creation": True, "recorded_at": recorded_at})
    return slug, definition.id, written


def _expected_type(mission_dir: Path, slug: str, chosen: str | None) -> str | None:
    """The Mission Type to record: ``meta.json``'s, or ``--mission-type`` when it names none; they must agree."""
    from runtime.next.mission_definition import MissionDefinitionIdMismatchError

    recorded = _mission_type(mission_dir)
    if recorded is not None and chosen is not None and chosen != recorded:
        raise MissionDefinitionIdMismatchError(f"Mission {slug!r} is of Mission Type {recorded!r}; --mission-type names {chosen!r}")
    return recorded or chosen


def _definition_to_record(
    repo_root: Path, source: Path | None, staging: Path, expected: str | None, slug: str, *, operation: str
) -> tuple[MissionDefinition, dict[str, object]]:
    """The definition to record and where it came from: Charter's in a governed project, else ``source``'s."""
    from runtime.next.mission_definition import MissionDefinitionIdMismatchError, MissionDefinitionMalformedError, read_supply

    from specify_cli.core.governance_provider import local_definition_refusal, provider_state, NotEstablished

    if not isinstance(provider_state(repo_root), NotEstablished):
        if source is not None:
            refusal = local_definition_refusal(repo_root, operation)
            assert refusal is not None  # governed
            raise refusal
        if expected is None:
            raise _SalvageRefused(
                _MISSION_TYPE_NOT_CHOSEN,
                f"Mission {slug!r} records no Mission Type, so Charter cannot be asked for its definition; "
                f"name it: `spec-kitty mission-type record {slug} --mission-type <id>`",
            )
        return _charter_definition(repo_root, expected, operation=operation)
    if source is None:
        raise _SalvageRefused(_DEFINITION_SOURCE_REQUIRED, f"name the definition to record: `spec-kitty mission-type record {slug} <path>`")
    definitions = read_supply(source, staging)
    if len(definitions) != 1:
        raise MissionDefinitionMalformedError(f"{source} holds {len(definitions)} mission-type definitions; record exactly one")
    definition = definitions[0]
    if expected is not None and definition.id != expected:
        raise MissionDefinitionIdMismatchError(f"Mission {slug!r} is of Mission Type {expected!r}; {source} defines {definition.id!r}")
    return definition, {"source": "supplied", "location": str(source)}


def _charter_definition(repo_root: Path, mission_type: str, *, operation: str) -> tuple[MissionDefinition, dict[str, object]]:
    """The definition Charter supplies for ``mission_type``, and its provenance as create records it."""
    from runtime.next.mission_definition import MissionDefinitionIdMismatchError, load_mission_definition

    from specify_cli.core.governance_provider import provided_definition

    served = provided_definition(repo_root, mission_type, operation=operation)
    assert served is not None  # the caller established that the project is governed
    definition = load_mission_definition(served.directory)
    if definition.id != mission_type:
        raise MissionDefinitionIdMismatchError(f"Charter served a definition of Mission Type {definition.id!r} for {mission_type!r}")
    provenance: dict[str, object] = {
        "source": "charter",
        "activation": served.activation,
        "revision": served.revision,
        "governance_fingerprint": served.governance_fingerprint,
        "source_fingerprint": served.source_fingerprint,
        "pack": served.pack_id,
    }
    return definition, provenance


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


def record_mission_type(
    mission: Annotated[str, typer.Argument(help="The unfinished Mission (slug, mid8 or id) that records no definition.")],
    source: Annotated[
        Path | None,
        typer.Argument(
            help=(
                "The definition to record: a mission-type directory, or a .tar.gz / .zip archive holding one. "
                "Omit it in a governed project: Charter supplies the definition."
            )
        ),
    ] = None,
    json_output: Annotated[bool, typer.Option("--json", help="Output as JSON.")] = False,
    mission_type: Annotated[
        str | None,
        typer.Option("--mission-type", help="The Mission's type, for a Mission whose meta.json names none (needed in a governed project)."),
    ] = None,
) -> None:
    """Record a Mission Type definition into an in-flight Mission (salvage after an upgrade).

    In a governed project the definition is the one Charter supplies; a <path> is refused there.

    The record is marked recorded_after_creation: true.

    Refused when the Mission already records a definition (MISSION_ALREADY_RECORDED).

    Refused when its run is at a step the definition does not declare (SALVAGE_STEP_NOT_IN_DEFINITION).
    """
    from kernel.clock import now_utc
    from runtime.next.mission_definition import MissionDefinitionError

    from specify_cli.core.governance_provider import GovernanceRefusal

    from specify_cli.core.paths import get_main_repo_root

    project_root = get_main_repo_root(get_project_root_or_exit(json_output=json_output))
    with json_output_guard(json_output):
        try:
            supplied = source.expanduser() if source is not None else None
            slug, definition_id, written = _record_supplied_definition(
                project_root, mission, supplied, recorded_at=now_utc().isoformat(), mission_type=mission_type
            )
        except (_SalvageRefused, MissionDefinitionError, GovernanceRefusal) as exc:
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
