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

* :data:`INCUMBENT_GOVERNANCE_PATHS` that exist (``.kittify/doctrine/`` included: the
  3.2.7-rc5 releases wrote the project doctrine layer there, ``charter new`` /
  ``charter synthesize``, and the rc6 cutover migration that moved it is retired);
* files under ``.kittify/overrides/`` the runtime no longer reads (everything except
  ``workflows/``, which ``spec-kitty workflow`` still reads);
* generated copies left on disk of surfaces Core no longer generates (the copies the
  consolidated migration could not prove unchanged, so kept);

and fixed text: :data:`CAVEAT` (RC9 integrity class 1) and, for a run that crosses
into 4.0.0, :data:`RELEASE_NOTES` (ruling (c): the withdrawn decision-input mechanism).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

__all__ = [
    "CAVEAT",
    "GUIDE",
    "INCUMBENT_GOVERNANCE_PATHS",
    "OVERRIDES_ROOT",
    "RELEASE_NOTES",
    "IncumbentNotice",
    "collect_notice",
]

#: The fixed list (spec Domain Language, data-model.md), plus ``.kittify/doctrine/``
#: (RC9 integrity class 2, WP10). A trailing ``/`` names a directory.
INCUMBENT_GOVERNANCE_PATHS: tuple[str, ...] = (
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
OVERRIDES_ROOT = ".kittify/overrides"
#: Override subtrees something still reads (``spec-kitty workflow`` stores project workflows here).
_STILL_READ_OVERRIDES: frozenset[str] = frozenset({"workflows"})

#: The re-authoring and Charter establishment route (WP11): the published page of
#: ``docs/guides/how-to/installation/upgrade-to-4-0.md`` (docsite base ``/spec-kitty/``,
#: ``site/astro.config.mjs``). A consumer project has no ``docs/`` tree, so the notice names the URL.
#: The site publishes pages at directory URLs; ``.html`` routes exist only as redirect stubs for
#: pages in ``site/url-baseline.txt``, which a new page is not.
GUIDE = "https://open-kitty.github.io/spec-kitty/guides/how-to/installation/upgrade-to-4-0/"

#: RC9 integrity class 1: static text, no inspection.
CAVEAT = (
    "Release candidates could overwrite some of these files; if one does not hold what your team wrote, "
    "recover the earlier content from git history (and .kittify/backups/, where present)."
)

#: Ruling (c): the loss users of custom Mission Types must hear about at the change itself.
RELEASE_NOTES: tuple[str, ...] = (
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
                f"provider the project runs ungoverned. See {GUIDE}."
            )
            lines.append(CAVEAT)
        if self.generated_copies:
            lines.append("Copies of surfaces Spec Kitty no longer generates are still on disk (an upgrade removes only copies it can prove unchanged):")
            lines.extend(f"  - {path}" for path in self.generated_copies)
        lines.extend(self.release_notes)
        return lines

    def to_json(self) -> dict[str, object]:
        return {
            "incumbent_governance_paths": list(self.governance_paths),
            "overrides_no_longer_read": list(self.override_paths),
            "generated_copies_kept": list(self.generated_copies),
            "incumbent_notice_guide": GUIDE if self.governance_paths or self.override_paths else None,
            "incumbent_notice_caveat": CAVEAT if self.governance_paths or self.override_paths else None,
            "release_notes": list(self.release_notes),
        }


def collect_notice(project_path: Path, *, crosses_release: bool, include_generated: bool = True) -> IncumbentNotice:
    """The notice for ``project_path`` (existence only; reads no file's content).

    ``include_generated=False`` leaves the generated copies out: before the upgrade
    has run (a stop), what it would remove is not yet decided.
    """
    from specify_cli.upgrade.migrations.m_4_0_0_remove_pack_rendered_commands import generated_copies_left

    return IncumbentNotice(
        governance_paths=tuple(path for path in INCUMBENT_GOVERNANCE_PATHS if _exists(project_path, path)),
        override_paths=_override_files(project_path),
        generated_copies=tuple(generated_copies_left(project_path)) if include_generated else (),
        release_notes=RELEASE_NOTES if crosses_release else (),
    )


def _exists(project_path: Path, path: str) -> bool:
    target = project_path / path.rstrip("/")
    if path.endswith("/"):
        return target.is_dir()
    return target.is_symlink() or target.exists()


def _override_files(project_path: Path) -> tuple[str, ...]:
    root = project_path / OVERRIDES_ROOT
    if not root.is_dir() or root.is_symlink():
        return ()
    found: list[str] = []
    for child in sorted(root.iterdir()):
        if child.name in _STILL_READ_OVERRIDES:
            continue
        paths = [child] if not child.is_dir() or child.is_symlink() else sorted(p for p in child.rglob("*") if not p.is_dir() or p.is_symlink())
        found.extend(path.relative_to(project_path).as_posix() for path in paths)
    return tuple(found)
