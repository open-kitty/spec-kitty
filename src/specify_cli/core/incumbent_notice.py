"""The informational notice of the converging step: what this release no longer consumes (FR-008, ruling (b)).

``spec-kitty upgrade`` and ``spec-kitty init`` on an existing project print it (both run
:func:`specify_cli.cli.commands.init.converge_existing_project`): it is the one place a
project coming from 3.2.7 learns that Core ignores its old governance files.

Core 4.0.0 no longer reads the files the deleted governance machinery wrote or read
(the *incumbent governance paths*), nor the template override tier (ruling (b), 20
December 2026). Governance comes from an established Charter provider; until one is
established the project runs as an ordinary ungoverned consumer (ADR-0007 D-3). The
notice says what changed and where to read more; it prescribes no single remedy, since
what a team does with this material depends on the project (Operator ruling on #8490,
23 December 2026).

Round-4 ruling (Operator, 18 December 2026): an informational migration notice, in
human and ``--json`` output. It checks **existence only**: no content is read,
compared with any ``init`` seed or judged; it stops nothing, asks nothing, changes no
exit code, writes no file and records no acknowledgement, so a second run lists the
same paths again.

The notice has two lists:

* :data:`_INCUMBENT_GOVERNANCE_PATHS` that exist (``.kittify/doctrine/`` included: the
  3.2.7-rc5 releases wrote the project doctrine layer there, ``charter new`` /
  ``charter synthesize``, and the rc6 cutover migration that moved it is retired);
* files under ``.kittify/overrides/`` the runtime no longer reads (everything except
  ``workflows/``, which ``spec-kitty workflow`` still reads);

and fixed text: :data:`_CAVEAT` (RC9 integrity class 1) and, for a run that crosses
into 4.0.0rc10 (:func:`crosses_into_recorded_definitions`), :data:`_RELEASE_NOTES`
(Mission Types are no longer bundled; ruling (c): the withdrawn decision-input mechanism).

The Missions that record no Mission Type definition are not part of this notice: the
converging step names them itself, with the two ways on.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from packaging.version import InvalidVersion, Version

__all__ = [
    "IncumbentNotice",
    "collect_notice",
    "crosses_into_recorded_definitions",
]

#: The first release that runs a Mission only from its recorded definition and bundles
#: no Mission Type. A project recorded below it has not seen the release notes yet.
_RECORDED_DEFINITION_RELEASE = Version("4.0.0rc10")


def crosses_into_recorded_definitions(recorded_version: str | None) -> bool:
    """Whether a project recorded at *recorded_version* is brought across 4.0.0rc10 by this run.

    A version that is missing or does not parse counts as an earlier release (the safe
    direction: the notes are shown once more rather than never).
    """
    if not recorded_version:
        return True
    try:
        return Version(recorded_version) < _RECORDED_DEFINITION_RELEASE
    except InvalidVersion:
        return True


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

#: The template override tier ruling (b) retired.
_OVERRIDES_ROOT = ".kittify/overrides"
#: Override subtrees something still reads (``spec-kitty workflow`` stores project workflows here).
_STILL_READ_OVERRIDES: frozenset[str] = frozenset({"workflows"})

#: Where to read more (WP11): the published page of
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
#: and the Mission Types Core no longer bundles (ADR-0007), with where definitions come from.
_RELEASE_NOTES: tuple[str, ...] = (
    "Mission Types are no longer bundled: Core defines none by default, and an existing "
    "`mission_type_activations` list in .kittify/config.yaml is no longer read. A Mission is created only from "
    "a definition supplied explicitly: by the project's Charter provider in governed use, or to Core directly "
    "in standalone use (`spec-kitty mission-type add <path>` or `spec-kitty init --mission-type <path>`); "
    f"`spec-kitty agent mission create` refuses a Mission Type no one supplies. See {_GUIDE}.",
    "Custom Mission Types: the runtime decision-input mechanism is withdrawn with no replacement. "
    "A definition declaring `requires_inputs`, `audit_steps` or `raci` is refused (MISSION_DEFINITION_UNSUPPORTED_FIELD), "
    "and `next --answer` / `--decision-id` are gone.",
    "The `spec-kitty orchestrator-api` interface is withdrawn with no replacement and no compatibility layer: "
    "every one of its commands, the design-authoring commands included, is gone. Programs that read Spec Kitty "
    "use `--json` on the ordinary commands today (for example `spec-kitty agent tasks status --json`); the "
    "Mission Status Read API is the read interface when it is offered.",
)


@dataclass(frozen=True)
class IncumbentNotice:
    """What exists and is no longer consumed, plus the fixed text; empty lists when nothing applies."""

    governance_paths: tuple[str, ...]
    override_paths: tuple[str, ...]
    release_notes: tuple[str, ...]

    def lines(self) -> list[str]:
        """Human lines; empty when there is nothing to say."""
        lines: list[str] = []
        if self.governance_paths or self.override_paths:
            lines.append("These files are kept unchanged but are no longer consumed by Spec Kitty:")
            lines.extend(f"  - {path}" for path in (*self.governance_paths, *self.override_paths))
            lines.append(
                "Governance now comes from an established Charter provider; without one the project runs ungoverned. "
                f"What to do with this material depends on the project; see {_GUIDE}."
            )
            lines.append(_CAVEAT)
        lines.extend(self.release_notes)
        return lines

    def to_json(self) -> dict[str, object]:
        return {
            "incumbent_governance_paths": list(self.governance_paths),
            "overrides_no_longer_read": list(self.override_paths),
            "incumbent_notice_guide": _GUIDE if self.governance_paths or self.override_paths else None,
            "incumbent_notice_caveat": _CAVEAT if self.governance_paths or self.override_paths else None,
            "release_notes": list(self.release_notes),
        }


def collect_notice(project_path: Path, *, crosses_release: bool) -> IncumbentNotice:
    """The notice for ``project_path`` (existence only; reads no file's content)."""
    return IncumbentNotice(
        governance_paths=tuple(path for path in _INCUMBENT_GOVERNANCE_PATHS if _exists(project_path, path)),
        override_paths=_override_files(project_path),
        release_notes=_RELEASE_NOTES if crosses_release else (),
    )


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
