"""``upgrade``'s informational notice: what this release no longer consumes (FR-008, ruling (b)).

Core 4.0.0 no longer reads the files the deleted governance machinery wrote or read
(the *incumbent governance paths*), nor the template override tier (ruling (b), 20
December 2026). The team re-authors that material as pack material for Charter to
establish: reusable material as an Open Packs contribution, project-specific material
as a project-local pack. Until a provider is established the project runs as an
ordinary ungoverned consumer (ADR-0007 D-3).

Round-4 ruling (Operator, 18 December 2026): an informational migration notice, in
human and ``--json`` output. It checks **existence only**: no content is read,
compared with any ``init`` seed or judged; it stops nothing, asks nothing, changes no
exit code, writes no file and records no acknowledgement, so a second run lists the
same paths again.

The notice has three lists:

* :data:`_INCUMBENT_GOVERNANCE_PATHS` that exist (``.kittify/doctrine/`` included: the
  3.2.7-rc5 releases wrote the project doctrine layer there, ``charter new`` /
  ``charter synthesize``, and the rc6 cutover migration that moved it is retired);
* files under ``.kittify/overrides/`` the runtime no longer reads (everything except
  ``workflows/``, which ``spec-kitty workflow`` still reads);
* generated copies left on disk of surfaces Core no longer generates (the copies the
  consolidated migration could not prove unchanged, so kept);

and fixed text: :data:`_CAVEAT` (RC9 integrity class 1) and, for a run that crosses
into 4.0.0rc10, :data:`_RELEASE_NOTES` (Mission Types are no longer bundled; ruling (c):
the withdrawn decision-input mechanism).

One part reads more than existence, and only for a run that crosses into 4.0.0rc10: the
Missions that record no definition, have not landed and have no outstanding work
(:func:`specify_cli.upgrade.in_flight.survey_missions`, the same read the in-flight stop
makes). They pass the stop by the Operator's ruling, but ``accept`` refuses them until a
definition is recorded, so the notice names them with that remedy.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

__all__ = [
    "IncumbentNotice",
    "collect_notice",
]

#: The fixed list (spec Domain Language, data-model.md), plus ``.kittify/doctrine/``
#: (RC9 integrity class 2, WP10). A trailing ``/`` names a directory.
_INCUMBENT_GOVERNANCE_PATHS: tuple[str, ...] = (
    ".kittify/charter/charter.md",
    ".kittify/charter/charter.yaml",
    ".kittify/charter/graph.yml",
    ".kittify/charter/interview/",
    ".kittify/charter/provenance/",
    ".kittify/charter/synthesis-manifest.yaml",
    ".kittify/charter/activation.yaml",
    ".kittify/charter-packs/",
    ".kittify/glossaries/",
    ".kittify/doctrine/",
)

#: The per-project Mission Type catalogue of releases before 4.0.0 (Afterimage R3): one
#: ``.kittify/missions/<type>/`` directory per type, holding ``mission.yaml``. Nothing reads
#: it now. Only those directories are listed: ``.kittify/missions/<mission_id>/`` also holds
#: retrospective records written before #1771, which ``retrospect`` still reads.
_OLD_CATALOGUE_ROOT = ".kittify/missions"
_OLD_CATALOGUE_MARKER = "mission.yaml"

#: How a Mission with no recorded definition gets one (FR-010).
_RECORD_COMMAND = "spec-kitty mission-type record <mission> <definition>"

#: The template override tier ruling (b) retired.
_OVERRIDES_ROOT = ".kittify/overrides"
#: Override subtrees something still reads (``spec-kitty workflow`` stores project workflows here).
_STILL_READ_OVERRIDES: frozenset[str] = frozenset({"workflows"})

#: The re-authoring and Charter establishment route (WP11): the published page of
#: ``docs/guides/how-to/installation/upgrade-to-4-0.md`` (docsite base ``/spec-kitty/``,
#: ``site/astro.config.mjs``). A consumer project has no ``docs/`` tree, so the notice names the URL.
#: The site publishes pages at directory URLs; ``.html`` routes exist only as redirect stubs for
#: pages in ``site/url-baseline.txt``, which a new page is not.
_GUIDE = "https://open-kitty.github.io/spec-kitty/guides/how-to/installation/upgrade-to-4-0/"

#: RC9 integrity class 1: static text, no inspection.
_CAVEAT = (
    "Release candidates could overwrite some of these files; if one does not hold what your team wrote, "
    "recover the earlier content from git history (and .kittify/backups/, where present)."
)

#: Ruling (c): the loss users of custom Mission Types must hear about at the change itself;
#: and the Mission Types Core no longer bundles (ADR-0007), with the supply route.
_RELEASE_NOTES: tuple[str, ...] = (
    "Mission Types are no longer bundled: Core defines none by default, and an existing "
    "`mission_type_activations` list in .kittify/config.yaml is no longer read. Supply each definition with "
    "`spec-kitty mission-type add <path>` (or `spec-kitty init --mission-type <path>`); until then "
    "`spec-kitty agent mission create` refuses a Mission Type that is not supplied.",
    "Custom Mission Types: the runtime decision-input mechanism is withdrawn with no replacement. "
    "A definition declaring `requires_inputs`, `audit_steps` or `raci` is refused (MISSION_DEFINITION_UNSUPPORTED_FIELD), "
    "`next --answer` / `--decision-id` and "
    "`orchestrator-api answer-decision` are gone, and the orchestrator-api contract is now 2.0.0 (a major version).",
)


@dataclass(frozen=True)
class IncumbentNotice:
    """What exists and is no longer consumed, plus the fixed text; empty lists when nothing applies."""

    governance_paths: tuple[str, ...]
    override_paths: tuple[str, ...]
    generated_copies: tuple[str, ...]
    release_notes: tuple[str, ...]
    settled_unlanded_missions: tuple[str, ...] = ()

    @property
    def lists_paths(self) -> bool:
        return bool(self.governance_paths or self.override_paths or self.generated_copies)

    def lines(self) -> list[str]:
        """Human lines; empty when there is nothing to say."""
        lines: list[str] = []
        if self.governance_paths or self.override_paths:
            lines.append("These files are kept unchanged but are no longer consumed by Spec Kitty:")
            lines.extend(f"  - {path}" for path in (*self.governance_paths, *self.override_paths))
            lines.append(
                "Re-author what still applies as pack material for Charter to establish: reusable material as an "
                "Open Packs contribution, project-specific material as a project-local pack. Without an established "
                f"provider the project runs ungoverned. See {_GUIDE}."
            )
            lines.append(_CAVEAT)
        if self.generated_copies:
            lines.append("Copies of surfaces Spec Kitty no longer generates are still on disk (an upgrade removes only copies it can prove unchanged):")
            lines.extend(f"  - {path}" for path in self.generated_copies)
        if self.settled_unlanded_missions:
            lines.append(
                "These Missions have no outstanding work but have not landed, and record no Mission Type definition. "
                "`spec-kitty accept` reads the recorded definition, so it refuses them "
                f"(MISSION_DEFINITION_NOT_FOUND) until you record one with `{_RECORD_COMMAND}`:"
            )
            lines.extend(f"  - {slug}" for slug in self.settled_unlanded_missions)
        lines.extend(self.release_notes)
        return lines

    def to_json(self) -> dict[str, object]:
        return {
            "incumbent_governance_paths": list(self.governance_paths),
            "overrides_no_longer_read": list(self.override_paths),
            "generated_copies_kept": list(self.generated_copies),
            "incumbent_notice_guide": _GUIDE if self.governance_paths or self.override_paths else None,
            "incumbent_notice_caveat": _CAVEAT if self.governance_paths or self.override_paths else None,
            "release_notes": list(self.release_notes),
            "settled_unlanded_missions": list(self.settled_unlanded_missions),
            "settled_unlanded_remedy": _RECORD_COMMAND if self.settled_unlanded_missions else None,
        }


def collect_notice(project_path: Path, *, crosses_release: bool, include_generated: bool = True) -> IncumbentNotice:
    """The notice for ``project_path`` (existence only; reads no file's content).

    ``include_generated=False`` leaves the generated copies out: before the upgrade
    has run (a stop), what it would remove is not yet decided. The settled-but-not-landed
    Missions are named only for a run that crosses into recorded-definition-only execution.
    """
    from specify_cli.upgrade.in_flight import survey_missions
    from specify_cli.upgrade.migrations.m_4_0_0_remove_pack_rendered_commands import generated_copies_left

    return IncumbentNotice(
        governance_paths=(
            *(path for path in _INCUMBENT_GOVERNANCE_PATHS if _exists(project_path, path)),
            *_old_catalogue_dirs(project_path),
        ),
        override_paths=_override_files(project_path),
        generated_copies=tuple(generated_copies_left(project_path)) if include_generated else (),
        release_notes=_RELEASE_NOTES if crosses_release else (),
        settled_unlanded_missions=survey_missions(project_path).settled_unlanded if crosses_release else (),
    )


def _old_catalogue_dirs(project_path: Path) -> tuple[str, ...]:
    """The pre-4.0 Mission Type directories under ``.kittify/missions/``, by existence of ``mission.yaml``."""
    root = project_path / _OLD_CATALOGUE_ROOT
    if not root.is_dir():
        return ()
    return tuple(f"{_OLD_CATALOGUE_ROOT}/{entry.name}/" for entry in sorted(root.iterdir()) if (entry / _OLD_CATALOGUE_MARKER).is_file())


def _exists(project_path: Path, path: str) -> bool:
    target = project_path / path.rstrip("/")
    if path.endswith("/"):
        return target.is_dir()
    return target.is_symlink() or target.exists()


def _override_files(project_path: Path) -> tuple[str, ...]:
    root = project_path / _OVERRIDES_ROOT
    if not root.is_dir() or root.is_symlink():
        return ()
    found: list[str] = []
    for child in sorted(root.iterdir()):
        if child.name in _STILL_READ_OVERRIDES:
            continue
        paths = [child] if not child.is_dir() or child.is_symlink() else sorted(p for p in child.rglob("*") if not p.is_dir() or p.is_symlink())
        found.extend(path.relative_to(project_path).as_posix() for path in paths)
    return tuple(found)
