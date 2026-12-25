#!/usr/bin/env python3
"""Pin the base-revision facts the Core-consumes-only cut is checked against.

Mission ``core-consumes-only-01MA3P9W``, WP01 T001/T002. The cut deletes the
governance package; every later check compares the cut tree with facts captured
here from the revision *before* the deletion, so no check is circular.

Run from the repository root::

    .venv/bin/python tests/_support/base_capture.py --at <base_sha>

It checks ``<base_sha>`` out into a temporary git worktree, places the pinned
``packs/built-in`` tree there (``scripts/sync_packs.py``, the ``make sync-packs``
body, run only when that revision still pins a pack), and writes:

* ``tests/architectural/data/cli_tree_base.json``: every command and group path;
* ``tests/architectural/data/removed_commands.json``: the commands the Mission
  removes, ``{path, reason, backend_module}``, selected by :data:`REMOVAL_RULES`
  (``contracts/cli-surface.md`` "Removed"). Pinned once, never regenerated;
  later additions go to ``added_commands.json``;
* ``tests/architectural/data/deletion_set.json``: the deleted modules with their
  size, the import roots a symbol census looks for, the moves, and the build
  evidence (FR-002);
* ``tests/architectural/data/delivered_surface_base.json``: every file ``init``
  installs for claude, codex and opencode, by category;
* ``tests/specify_cli/assets/golden/install_hashes.json``: a sha256 per installed
  content file, with a header naming what is hashed and what is excluded;
* ``tests/specify_cli/assets/golden/declared_diffs.json``: the installed files the
  cut is declared to lose (retired skills, interim and ended surfaces).

Each file records ``base_sha`` and the exact command. ``--check`` regenerates into
a temporary directory and fails when any committed pin differs; ``--out <dir>``
writes the same layout under another root (for capturing a later tree).

One field is not captured: an ``edited`` declaration's ``expected_sha256`` pins the
bytes the cut installs, a fact of the lane, not of the base revision captured here.
Every capture copies those pins from the committed ``declared_diffs.json`` (same
selector, files the capture still declares), so a regeneration keeps them and
``--check`` does not judge them; ``install_diff.compare`` does (T023 and
``tests/architectural/test_declared_install_diffs.py``).

The interpreter running this script must have the project's dependencies (the
repository ``.venv``); the captured source is put first on ``PYTHONPATH``.
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

import typer
import typer._click as click

__all__ = ["main"]

MISSION = "core-consumes-only-01MA3P9W"
#: The ``edited`` declaration key pinning the edited bytes (``install_diff.EXPECTED``); carried, never captured.
EXPECTED_SHA256 = "expected_sha256"
SCRIPT_RELPATH = "tests/_support/base_capture.py"
AGENTS: tuple[str, ...] = ("claude", "codex", "opencode")

DATA_DIR = PurePosixPath("tests/architectural/data")
GOLDEN_DIR = PurePosixPath("tests/specify_cli/assets/golden")
OUTPUTS: dict[str, PurePosixPath] = {
    "cli_tree": DATA_DIR / "cli_tree_base.json",
    "removed_commands": DATA_DIR / "removed_commands.json",
    "deletion_set": DATA_DIR / "deletion_set.json",
    "delivered_surface": DATA_DIR / "delivered_surface_base.json",
    "install_hashes": GOLDEN_DIR / "install_hashes.json",
    "declared_diffs": GOLDEN_DIR / "declared_diffs.json",
}

# --------------------------------------------------------------------------
# Declared facts (the Mission's decisions; the capture only measures them)
# --------------------------------------------------------------------------

_CHARTER_REASON = "`charter` subcommand other than `context`: its backend, the deleted governance package, is removed (contracts/cli-surface.md, Removed)"
_PROFILE_REASON = "agent profiles are resolved only by the deleted profile repository (charter.profiles); no profile is resolved without a provider (FR-015, R-7)"


@dataclass(frozen=True)
class RemovalRule:
    """Select command paths: ``path`` itself, and every subpath when ``subtree``.

    ``backend`` names the deleted module(s) the selected commands ran on (comma
    separated); ``backends`` overrides it for a command path and its subpaths.
    Every named module must exist at the captured revision.
    """

    path: str
    reason: str
    backend: str
    subtree: bool = False
    keep: tuple[str, ...] = ()
    backends: tuple[tuple[str, str], ...] = ()

    def backend_for(self, path: str) -> str:
        """Return the deleted backend of ``path``: the longest matching override, else ``backend``."""
        matches = [(key, mod) for key, mod in self.backends if path == key or path.startswith(key + " ")]
        return max(matches, key=lambda m: len(m[0]))[1] if matches else self.backend


_ACTIVATION = "charter.activation"
_CHARTER_BACKENDS: tuple[tuple[str, str], ...] = (
    ("charter activate", _ACTIVATION),
    ("charter deactivate", _ACTIVATION),
    ("charter consistency-check", "charter.activation.consistency_check"),
    ("charter new", "charter.drg, charter.packs"),
    ("charter validate", "charter.drg, charter.packs"),
    ("charter fetch", "charter.drg, charter.packs"),
    ("charter interview", "charter.activation.interview"),
    ("charter generate", "charter.activation.compiler"),
    ("charter status", "specify_cli.charter_runtime.freshness, charter.activation"),
    ("charter synthesize", "charter.activation.synthesizer"),
    ("charter resynthesize", "charter.activation.synthesizer"),
    ("charter lint", "specify_cli.charter_runtime.lint"),
    ("charter preflight", "specify_cli.charter_runtime.preflight"),
    ("charter bundle", "charter.bundle"),
    ("charter mission-type", "charter.missions"),
    ("charter list", "charter.resolution, charter.template_catalog"),
    ("charter pack", "charter.packs"),
    ("charter pack asset", "charter.assets"),
    ("charter org", "charter.packs, charter.drg"),
)

REMOVAL_RULES: tuple[RemovalRule, ...] = (
    RemovalRule("charter", _CHARTER_REASON, "charter", subtree=True, keep=("charter", "charter context"), backends=_CHARTER_BACKENDS),
    RemovalRule(
        "doctor charter-packs",
        "charter-pack and profile-health checks; their only backend is the deleted governance package",
        "charter.profiles, charter.drg",
    ),
    RemovalRule(
        "doctor mission-type",
        "audits Mission Type resolution against the built-in and activated types, which are no longer Core's "
        "(ADR-0007 D-1); its only backend, cli/commands/_mission_type_audit.py, ran on the deleted package",
        "charter.missions, charter.activation.mission_type_profiles",
    ),
    RemovalRule(
        "agent retrospect synthesize",
        "applies retrospective proposals to project governance; its only backend, specify_cli.charter_pack_synthesizer, is deleted",
        "specify_cli.charter_pack_synthesizer",
    ),
    RemovalRule("profiles", _PROFILE_REASON, "charter.profiles", subtree=True),
    RemovalRule("agent profile", _PROFILE_REASON, "charter.profiles", subtree=True),
    RemovalRule(
        "migrate activation-ledger",
        "moves activation keys into the activation ledger, which is deleted (kernel.activation_ledger_store, charter.activation)",
        "kernel.activation_ledger_store, charter.activation.api",
    ),
    RemovalRule(
        "migrate charter-encoding",
        "normalises incumbent charter content through charter.activation._io; incumbent governance paths are never read or rewritten after the cut (FR-008)",
        "charter.activation._io",
    ),
    RemovalRule(
        "migrate rewrite-opposed-by",
        "rewrites pack graph YAML through charter.drg; pack authoring belongs to Open Packs",
        "charter.drg",
    ),
)

#: Deleted packages and modules (WP01 T003, T004), as repository paths.
DELETED_PATHS: tuple[str, ...] = (
    "src/charter",
    "src/specify_cli/charter_runtime",
    "src/specify_cli/charter_packs",
    "src/specify_cli/charter_pack_synthesizer",
    "src/specify_cli/mission_step_contracts",
    "src/specify_cli/drg_writers",
    "src/kernel/activation_ledger_store.py",
    "src/kernel/charter_pack_paths.py",
    "src/kernel/pack_tiers.py",
    "src/specify_cli/lanes/lane_packs.py",
    "src/specify_cli/cli/commands/_mission_type_audit.py",
)

#: Moved out of the deleted package before the deletion (WP01 T002, FR-018).
MOVES: tuple[tuple[str, str], ...] = (
    ("src/charter/offering/skills", "src/specify_cli/assets/skills"),
    ("src/charter/offering/templates", "src/specify_cli/assets/templates"),
    ("src/charter/offering/schemas/occurrence-map.schema.yaml", "src/specify_cli/assets/schemas/occurrence-map.schema.yaml"),
    ("src/charter/hasher.py", "src/kernel/hasher.py"),
    ("src/charter/activation/invocation_context.py", "src/runtime/invocation_context.py"),
    ("src/charter/bundle.py::CHARTER_MD, CHARTER_YAML", "src/kernel/paths.py"),
    ("src/specify_cli/charter_runtime/lint/findings.py::SEVERITY_ORDER", "src/specify_cli/analysis_report.py"),
)

#: Skills deleted with the package (Captain ruling 2026-12-18): they name removed commands.
RETIRED_SKILLS: tuple[str, ...] = (
    "spk-charter-profile-load",
    "spk-charter-governance",
    "spec-kitty",
    "spec-kitty-runtime-next",
    "spk-admin-agent-config",
    "spec-kitty-mission-system",
    "spk-practice-semantic-compression",
)
RETIRED_SKILL_REASON = "names a removed command; re-authoring belongs to Open Packs"

#: Build machinery removed (FR-002): build evidence, not CLI commands.
BUILD_EVIDENCE: tuple[tuple[str, str], ...] = (
    ("Makefile::sync-packs", "make target fetching the pinned pack tree; also dropped from dev-setup"),
    ("scripts/sync_packs.py", "the sync-packs script"),
    ("packs/built-in.source.yaml", "the built-in pack pin"),
    ("hatch_build.py", "the wheel/sdist build hook that fetched, verified and shipped packs/built-in"),
    ("pyproject.toml::[tool.hatch.build.hooks.custom]", "the hook registration"),
    (".github/actions/sync-packs", "composite action running sync-packs in CI"),
    (".github/actions/restore-open-packs", "composite action restoring the open-packs cache in CI"),
)

#: Callers of the removed build machinery that WP05 edits (recorded, not changed in WP01).
BUILD_CALLERS_LEFT_FOR_WP05: tuple[str, ...] = (
    ".github/actions/warmup/action.yml",
    ".github/workflows/ci-aggregate.yml",
    ".github/workflows/ci-nightly.yml",
    ".github/workflows/ci-quality.yml",
    ".github/workflows/ci-router.yml",
    ".github/workflows/ci-shard-recapture.yml",
    ".github/workflows/ci-windows.yml",
    ".github/workflows/docs-index-regen.yml",
    ".github/workflows/packs.yml",
    ".github/workflows/release-readiness.yml",
    ".github/workflows/release.yml",
    "scripts/dev/cloud-session-setup.sh",
    "scripts/docs/staleness_audit.py",
)

#: Installed files that carry version, time or machine state: never hashed.
STATE_EXCLUDES: tuple[tuple[str, str], ...] = (
    ("project/.kittify/config.yaml", "records the CLI version"),
    ("project/.kittify/metadata.yaml", "records the CLI version and install time"),
    ("project/.kittify/migration-ledger.jsonl", "ledger records carry time stamps"),
    ("project/.kittify/canonical-events.jsonl", "events carry ids and time stamps"),
    ("project/.kittify/*manifest.json", "install manifests carry versions and time stamps"),
)

#: Machine state init leaves behind; not delivered content, and named after the
#: scratch path, so it is left out of every pin.
NOT_DELIVERED: tuple[str, ...] = (
    "home/.kittify/cache/*",
    "home/.local/state/*",
    "home/.spec-kitty-cold-install/*",
    "*.lock",
)

#: Files init copies only when it runs from a source checkout: the checkout's own
#: ``.kittify/memory`` notes. A wheel install writes none (re-captured 2026-12-20 from a
#: wheel built at the base 37ebc75699 and installed into a fresh venv: ``init --ai``
#: claude, codex and opencode wrote no ``.kittify/memory`` file), so they are not
#: delivered content and are left out of every pin.
SOURCE_CHECKOUT_ONLY: tuple[tuple[str, str], ...] = (("project/.kittify/memory/*", "the source checkout's own memory notes; a wheel install writes none"),)


@dataclass(frozen=True)
class DiffRule:
    """An installed-file pattern the cut is declared to lose, with its kind and reason."""

    kind: str
    pattern: str
    reason: str


#: Retirements the Operator ruled after the pin (WP03 rounds 9-11), and the two orchestrator-api
#: skills retired with their command group (orchestrator-api-retirement WP02): (selector, pattern, reason).
RULED_RETIREMENTS: tuple[DiffRule, ...] = (
    DiffRule(
        "retired",
        "skill spk-charter-glossary",
        "names a removed command (the spec-kitty glossary group left Core, Operator round 7); retired by "
        "Operator round 9, 2026-12-19; re-authoring belongs to Open Packs",
    ),
    DiffRule(
        "retired",
        "skill spk-charter-spdd-reasons",
        "whether SPDD/REASONS applies is governance, decided through the provider, and its guidance belongs "
        "in Open Packs (gap routed); it pointed agents at the deleted governance package; retired by Operator "
        "round 10, 2026-12-19",
    ),
    DiffRule(
        "retired",
        "skill spk-practice-show-me bundled diagramming guides",
        "byte copies of Open Packs toolguides naming a moved path; the skill points to the Mermaid and "
        "PlantUML diagramming toolguides in Open Packs instead; dropped by Operator round 11, 2026-12-19",
    ),
    DiffRule(
        "retired",
        "skill spec-kitty-orchestrator-api-operator",
        "taught the spec-kitty orchestrator-api group, withdrawn with no replacement; retired with it (Mission orchestrator-api-retirement-01MAP9KQ WP02, #8569)",
    ),
    DiffRule(
        "retired",
        "skill spk-integrate-orchestrator-api",
        "taught the spec-kitty orchestrator-api group, withdrawn with no replacement; retired with it (Mission orchestrator-api-retirement-01MAP9KQ WP02, #8569)",
    ),
)
_RULED_PATTERNS: dict[str, str] = {
    "skill spk-charter-glossary": "*/skills/spk-charter-glossary/*",
    "skill spk-charter-spdd-reasons": "*/skills/spk-charter-spdd-reasons/*",
    "skill spk-practice-show-me bundled diagramming guides": "*/skills/spk-practice-show-me/assets/*_DIAGRAMMING.md",
    "skill spec-kitty-orchestrator-api-operator": "*/skills/spec-kitty-orchestrator-api-operator/*",
    "skill spk-integrate-orchestrator-api": "*/skills/spk-integrate-orchestrator-api/*",
}


_RETARGET = "retargets text naming a removed command or retired skill"
#: Installed files the cut edits on purpose: (pattern, reason naming the commit that made the edit).
#: Each was checked against its commit: the base install equals the source file at the base,
#: the lane install equals the source file at the lane, and only these commits changed it
#: (the WP01 move 072545f47c is a pure rename of every skill below).
_EDITS: tuple[tuple[str, str], ...] = (
    ("*/skills/spec-kitty-implement-review/SKILL.md", f"WP03 af9459e100: {_RETARGET}"),
    ("*/skills/spec-kitty-mission-review/SKILL.md", f"WP03 af9459e100: {_RETARGET}"),
    ("*/skills/spec-kitty-program-orchestrate/SKILL.md", f"WP03 af9459e100: {_RETARGET}"),
    ("*/skills/spk-mission-documentation/SKILL.md", f"WP03 af9459e100: {_RETARGET}"),
    ("*/skills/spk-practice-bulk-edit/SKILL.md", f"WP03 af9459e100: {_RETARGET}"),
    ("*/skills/spec-kitty-runtime-review/SKILL.md", f"WP03 a97afa025a: {_RETARGET}"),
    ("*/skills/spk-meta-skill-map/SKILL.md", f"WP03 a97afa025a: {_RETARGET}"),
    ("*/skills/spk-start-here/SKILL.md", f"WP03 a97afa025a: {_RETARGET}"),
    ("*/skills/spk-meta-skill-authoring/SKILL.md", f"WP03 b4be9ea4d8: {_RETARGET}"),
    ("*/skills/spk-mission-types/SKILL.md", f"WP03 b4be9ea4d8: {_RETARGET}"),
    ("*/skills/spk-start-command-map/references/command-map.md", f"WP03 b4be9ea4d8: {_RETARGET}"),
    ("*/skills/spk-mission-specify/SKILL.md", f"WP03 b4be9ea4d8, af9459e100: {_RETARGET}"),
    (
        "*/skills/spk-meta-skill-map/references/spk-skill-map.md",
        f"WP03 b4be9ea4d8, af9459e100, a97afa025a, and orchestrator-api-retirement WP02 (#8569): {_RETARGET}",
    ),
    ("*/skills/spk-practice-bulk-edit/references/bulk-edit-workflow.md", f"WP03 b4be9ea4d8, af9459e100, a97afa025a: {_RETARGET}"),
    (
        "*/skills/spk-practice-show-me/SKILL.md",
        "WP03 857ab9fcc0 (Operator round 11): the bundled diagramming guides are dropped; the skill points to Open Packs",
    ),
    (
        "*/skills/spk-practice-show-me/references/spec-kitty-diagram-sources.md",
        "WP03 a97afa025a, 857ab9fcc0 (Operator round 11): names the Open Packs guides instead of the dropped bundled copies",
    ),
    ("*/skills/spk-run-blocked-recovery/SKILL.md", "WP05 3312984789 (T048 ruling): the decision-input recovery route is retired"),
    ("*/skills/spk-run-next/SKILL.md", f"WP03 b4be9ea4d8 and WP05 3312984789 (T048 ruling): {_RETARGET}; decision input retired"),
    (
        "project/.claude/CLAUDE.md",
        "WP03 0edd2b63be (FR-015, record-only dispatch): the orientation says dispatch opens and records the Op",
    ),
    (
        "project/AGENTS.md",
        "WP03 0edd2b63be (FR-015, record-only dispatch): the orientation says dispatch opens and records the Op",
    ),
    (
        "project/.gitignore",
        "WP01 bf01d585d2 drops .kittify/charter/context-state.json with the charter package; WP02 2d1fa01501 drops the "
        "agent-profile entries with the profile projection (stated loss)",
    ),
)

_SHELL_REASON = (
    "WP09 5b0133d8c9, c6b42e748d: Core's command shells and CLI wrappers replace the pack-rendered "
    "mission-step prompts (FR-011); the CLI shims no longer forbid separate charter loads"
)
_NO_CHARTER_SHELL = (
    "charter has no command shell (WP09 T034, R-6): the charter workflow its pack prompt drove left Core "
    "with the governance package; `spec-kitty charter context` stays a CLI command"
)
#: Command skills whose bytes the shells changed. ``consolidate`` and ``status`` are reworded
#: wrappers (the Operator's answer "Reword, migration knows old text", WP09).
_SHELL_CHANGED_SKILLS: tuple[str, ...] = (
    "accept",
    "analyze",
    "consolidate",
    "implement",
    "plan",
    "research",
    "review",
    "specify",
    "status",
    "tasks",
    "tasks-finalize",
    "tasks-outline",
    "tasks-packages",
)
DIFF_RULES: tuple[DiffRule, ...] = (
    DiffRule("ended", "*/spec-kitty.charter.*", _NO_CHARTER_SHELL),
    DiffRule("ended", "*/skills/spec-kitty-charter/*", _NO_CHARTER_SHELL),
    DiffRule("edited", "home/.claude/commands/*", _SHELL_REASON),
    DiffRule("edited", "home/.config/opencode/commands/*", _SHELL_REASON),
    DiffRule("edited", "project/.opencode/command/*", _SHELL_REASON),
    DiffRule("edited", "project/.claude/commands/*", _SHELL_REASON),
    *(DiffRule("edited", f"*/skills/spec-kitty-{command}/SKILL.md", _SHELL_REASON) for command in _SHELL_CHANGED_SKILLS),
    DiffRule(
        "ended",
        "*/.kittify/missions/*",
        "Core bundles no Mission Type definition; definitions are supplied explicitly (ADR-0007 I-2, FR-003)",
    ),
    DiffRule(
        "ended",
        "project/.claude/agents/*",
        "agent profile projection ends with the profile repository (stated loss, post-spec squad section 2 row 14)",
    ),
    DiffRule(
        "ended",
        "project/.codex/agents/*",
        "agent profile projection ends with the profile repository (stated loss, post-spec squad section 2 row 14)",
    ),
    DiffRule("ended", "project/.kittify/charter/activation.yaml", "the activation ledger is deleted with the package"),
    *(DiffRule("edited", pattern, reason) for pattern, reason in _EDITS),
)

# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------


def _run(cmd: list[str], *, cwd: Path, env: Mapping[str, str] | None = None) -> str:
    proc = subprocess.run(cmd, cwd=cwd, env=dict(env) if env is not None else None, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise SystemExit(f"command failed ({proc.returncode}): {' '.join(cmd)}\n{proc.stdout}\n{proc.stderr}")
    return proc.stdout


def _isolated_env(tree: Path, home: Path) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("SPEC_KITTY_") and k not in {"PYTHONPATH", "VIRTUAL_ENV"}}
    env.update(
        {
            "PYTHONPATH": str(tree / "src"),
            "HOME": str(home),
            "XDG_CONFIG_HOME": str(home / ".config"),
            "XDG_CACHE_HOME": str(home / ".cache"),
            "XDG_DATA_HOME": str(home / ".local" / "share"),
            "XDG_STATE_HOME": str(home / ".local" / "state"),
            "SPEC_KITTY_NON_INTERACTIVE": "1",
            "SPEC_KITTY_NO_NAG": "1",
            "SPEC_KITTY_NO_UPGRADE_CHECK": "1",
        }
    )
    return env


def _dump(payload: Any) -> str:
    return json.dumps(payload, indent=2, sort_keys=False, ensure_ascii=False) + "\n"


def _files_under(root: Path) -> Iterator[Path]:
    for path in sorted(root.rglob("*")):
        if path.is_file() and not path.is_symlink():
            yield path


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()  # noqa: TID251 - file-integrity fingerprint of installed files, not charter content


def _matches(rel: str, pattern: str) -> bool:
    return fnmatch.fnmatchcase(rel, pattern)


# --------------------------------------------------------------------------
# CLI tree (runs in a child process with the captured source on PYTHONPATH)
# --------------------------------------------------------------------------


def _child_cli_tree(tree: Path) -> list[dict[str, Any]]:
    # Lazy on purpose: this module is also the parent driver, imported by tests whose
    # own ``specify_cli`` is the working tree; only this child entry, started with
    # PYTHONPATH naming the captured tree, may bind ``specify_cli`` (checked below).
    import specify_cli  # imported here: it must resolve to the captured tree, not the importer's

    if not Path(specify_cli.__file__).resolve().is_relative_to(tree.resolve()):
        raise SystemExit(f"specify_cli imported from {specify_cli.__file__}, not from {tree}")
    root = typer.main.get_command(specify_cli._get_app())
    rows: list[dict[str, Any]] = []

    def walk(cmd: Any, path: list[str], ctx: Any) -> None:
        for name in cmd.list_commands(ctx):
            sub = cmd.get_command(ctx, name)
            if sub is None:
                continue
            sub_path = [*path, name]
            callback = getattr(sub, "callback", None)
            is_group = hasattr(sub, "list_commands")
            rows.append(
                {
                    "path": " ".join(sub_path),
                    "kind": "group" if is_group else "command",
                    "hidden": bool(getattr(sub, "hidden", False)),
                    "backend_module": getattr(callback, "__module__", None) if callback else None,
                }
            )
            if is_group:
                walk(sub, sub_path, click.Context(sub, parent=ctx, info_name=name))

    walk(root, [], click.Context(root, info_name="spec-kitty"))
    return sorted(rows, key=lambda r: r["path"])


def _cli_tree(tree: Path, python: str, scratch: Path) -> list[dict[str, Any]]:
    home = scratch / "cli-home"
    home.mkdir(parents=True, exist_ok=True)
    out = _run([python, "-P", str(Path(__file__).resolve()), "_child-cli-tree", "--tree", str(tree)], cwd=scratch, env=_isolated_env(tree, home))
    rows: list[dict[str, Any]] = json.loads(out)
    return rows


# --------------------------------------------------------------------------
# Delivered surface and golden hashes
# --------------------------------------------------------------------------


def _install(tree: Path, python: str, scratch: Path, agent: str) -> dict[str, Path]:
    roots = {"project": scratch / f"init-{agent}" / "project", "home": scratch / f"init-{agent}" / "home"}
    for root in roots.values():
        root.mkdir(parents=True)
    cmd = [python, "-P", "-m", "specify_cli", "init", "--ai", agent, "--non-interactive"]
    _run(cmd, cwd=roots["project"], env=_isolated_env(tree, roots["home"]))
    return roots


def _installed(roots: Mapping[str, Path]) -> dict[str, Path]:
    found: dict[str, Path] = {}
    for label, root in roots.items():
        for path in _files_under(root):
            rel = f"{label}/{path.relative_to(root).as_posix()}"
            skipped = (*NOT_DELIVERED, *(pattern for pattern, _ in SOURCE_CHECKOUT_ONLY))
            if not any(_matches(rel, pattern) for pattern in skipped):
                found[rel] = path
    return found


def _is_state(rel: str) -> bool:
    return any(_matches(rel, pattern) for pattern, _ in STATE_EXCLUDES)


def _skill_dir(rel: str) -> str | None:
    parts = rel.split("/")
    for i, part in enumerate(parts[:-2]):
        if part == "skills" and i > 0 and parts[i - 1] in {".claude", ".agents"}:
            return parts[i + 1]
    return None


def _category(rel: str, asset_skills: frozenset[str]) -> str:
    if _is_state(rel):
        return "state"
    skill = _skill_dir(rel)
    if skill is not None:
        return "skill" if skill in asset_skills else "command_skill"
    if "/commands/" in rel or "/command/" in rel:
        return "command_file"
    if "/.kittify/missions/" in rel:
        return "mission_assets"
    if "/agents/" in rel:
        return "agent_profile"
    return "scaffold"


def _surface(tree: Path, python: str, scratch: Path) -> dict[str, dict[str, Path]]:
    return {agent: _installed(_install(tree, python, scratch, agent)) for agent in AGENTS}


def _asset_skills(tree: Path) -> frozenset[str]:
    root = tree / "src" / "charter" / "offering" / "skills"
    if not root.is_dir():
        root = tree / "src" / "specify_cli" / "assets" / "skills"
    return frozenset(p.name for p in root.iterdir() if p.is_dir())


def _diff_kind(rel: str, category: str) -> DiffRule | None:
    skill = _skill_dir(rel)
    if skill in RETIRED_SKILLS:
        return DiffRule("retired", f"skill {skill}", RETIRED_SKILL_REASON)
    for ruled in RULED_RETIREMENTS:
        if _matches(rel, _RULED_PATTERNS[ruled.pattern]):
            return ruled
    for rule in DIFF_RULES:
        if rule.pattern == "<command-skill>":
            if category == "command_skill":
                return rule
        elif _matches(rel, rule.pattern):
            return rule
    return None


# --------------------------------------------------------------------------
# Payload builders
# --------------------------------------------------------------------------


def _envelope(sha: str, what: str) -> dict[str, Any]:
    return {
        "mission": MISSION,
        "base_sha": sha,
        "command": f".venv/bin/python {SCRIPT_RELPATH} --at {sha}",
        "what": what,
    }


def _module_exists(tree: Path, dotted: str) -> bool:
    base = tree / "src" / Path(*dotted.split("."))
    return base.with_suffix(".py").is_file() or (base / "__init__.py").is_file()


def _removed(rows: list[dict[str, Any]], tree: Path) -> list[dict[str, Any]]:
    by_path = {r["path"]: r for r in rows}
    removed: list[dict[str, Any]] = []
    for rule in REMOVAL_RULES:
        if rule.path not in by_path:
            raise SystemExit(f"removal rule names a command absent from the base tree: {rule.path}")
        for path in by_path:
            selected = path == rule.path or (rule.subtree and path.startswith(rule.path + " "))
            if not selected or path in rule.keep:
                continue
            backend = rule.backend_for(path)
            missing = [m for m in backend.split(", ") if not _module_exists(tree, m)]
            if missing:
                raise SystemExit(f"backend of {path!r} names modules absent at the base revision: {missing}")
            removed.append({"path": path, "reason": rule.reason, "backend_module": backend})
    return sorted(removed, key=lambda r: r["path"])


def _git_files(tree: Path, rel: str) -> list[str]:
    return [line for line in _run(["git", "ls-files", "--", rel], cwd=tree).splitlines() if line]


def _line_count(path: Path) -> int:
    try:
        return len(path.read_text(encoding="utf-8").splitlines())
    except UnicodeDecodeError:
        return 0


def _deletion_set(tree: Path) -> dict[str, Any]:
    modules: list[dict[str, Any]] = []
    roots: list[str] = []
    for rel in DELETED_PATHS:
        files = _git_files(tree, rel)
        if not files:
            raise SystemExit(f"deletion set names a path absent at the base revision: {rel}")
        dotted = rel.removeprefix("src/").removesuffix(".py").replace("/", ".")
        roots.append(dotted)
        modules.append(
            {
                "path": rel,
                "python_name": dotted,
                "kind": "module" if rel.endswith(".py") else "package",
                "tracked_files": len(files),
                "lines": sum(_line_count(tree / f) for f in files),
            }
        )
    return {
        "modules": modules,
        "census_import_roots": sorted(roots),
        "moves": [{"from": src, "to": dst} for src, dst in MOVES],
        "retired_skills": list(RETIRED_SKILLS),
        "build_evidence": [{"path": p, "what": w} for p, w in BUILD_EVIDENCE],
        "build_callers_left_for_wp05": list(BUILD_CALLERS_LEFT_FOR_WP05),
    }


def _surface_payloads(sha: str, tree: Path, surface: dict[str, dict[str, Path]]) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    asset_skills = _asset_skills(tree)
    delivered: dict[str, Any] = {}
    hashes: dict[str, Any] = {}
    diffs: dict[tuple[str, str, str], list[str]] = {}
    for agent, files in surface.items():
        delivered[agent] = [{"path": rel, "category": _category(rel, asset_skills)} for rel in sorted(files)]
        hashes[agent] = {rel: _sha256(path) for rel, path in sorted(files.items()) if not _is_state(rel)}
        for rel in sorted(files):
            rule = _diff_kind(rel, _category(rel, asset_skills))
            if rule is not None:
                diffs.setdefault((rule.kind, rule.pattern, rule.reason), []).append(f"{agent}:{rel}")
    delivered_payload = _envelope(sha, "every file `init --ai <agent> --non-interactive` installs, per agent, by category")
    delivered_payload["roots"] = {"project": "the directory init ran in", "home": "the isolated HOME (user-global installs)"}
    delivered_payload["agents"] = delivered
    hash_payload = _envelope(sha, "sha256 of every installed content file, per agent")
    hash_payload["header"] = {
        "hashed": "every regular file init writes under the project directory and the isolated HOME, byte for byte (no normalisation)",
        "path_form": "project/<relative path> or home/<relative path>, POSIX separators",
        "excluded": [{"pattern": p, "why": w} for p, w in STATE_EXCLUDES],
        "not_delivered": {"patterns": list(NOT_DELIVERED), "why": "machine state (locks, caches) named after the scratch path"},
        "source_checkout_only": [{"pattern": p, "why": w} for p, w in SOURCE_CHECKOUT_ONLY],
        "declared_differences": str(OUTPUTS["declared_diffs"]),
    }
    hash_payload["agents"] = hashes
    diff_payload = _envelope(sha, "installed files the cut is declared to lose; every other hashed file must stay byte-identical")
    diff_payload["diffs"] = [{"kind": kind, "selector": pattern, "reason": reason, "files": files} for (kind, pattern, reason), files in sorted(diffs.items())]
    return delivered_payload, hash_payload, diff_payload


def _place_pack_tree(tree: Path, python: str, scratch: Path) -> None:
    if not (tree / "packs" / "built-in.source.yaml").is_file():
        return
    env = _isolated_env(tree, scratch / "sync-home")
    # The open-packs cache stays the operator's: sync_packs places the pinned tree from it.
    env["XDG_CACHE_HOME"] = os.environ.get("XDG_CACHE_HOME", str(Path.home() / ".cache"))
    _run([python, "-P", "scripts/sync_packs.py", "--pack", "all"], cwd=tree, env=env)


def capture(sha: str, repo: Path, out_root: Path, python: str) -> list[Path]:
    """Capture every pin at ``sha`` and write it under ``out_root``; return the paths."""
    with tempfile.TemporaryDirectory(prefix="base-capture-") as tmp:
        scratch = Path(tmp)
        tree = scratch / "tree"
        _run(["git", "worktree", "add", "--detach", str(tree), sha], cwd=repo)
        try:
            _place_pack_tree(tree, python, scratch)
            rows = _cli_tree(tree, python, scratch)
            surface = _surface(tree, python, scratch)
            delivered, hashes, diffs = _surface_payloads(sha, tree, surface)
            payloads = {
                "cli_tree": {**_envelope(sha, "every command and group path of the CLI"), "commands": rows},
                "removed_commands": {
                    **_envelope(sha, "commands the Mission removes; pinned once, never regenerated (additions go to added_commands.json)"),
                    "source": "kitty-specs/core-consumes-only-01MA3P9W/contracts/cli-surface.md, Removed",
                    "commands": _removed(rows, tree),
                },
                "deletion_set": {**_envelope(sha, "modules the cut deletes, census roots, moves and build evidence"), **_deletion_set(tree)},
                "delivered_surface": delivered,
                "install_hashes": hashes,
                "declared_diffs": diffs,
            }
        finally:
            _run(["git", "worktree", "remove", "--force", str(tree)], cwd=repo)
    _carry_edit_pins(payloads["declared_diffs"], repo / OUTPUTS["declared_diffs"])
    written: list[Path] = []
    for key, rel in OUTPUTS.items():
        target = out_root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(_dump(payloads[key]), encoding="utf-8")
        written.append(target)
    return written


def _carry_edit_pins(diffs_payload: dict[str, Any], committed: Path) -> None:
    """Copy each committed ``edited`` declaration's ``expected_sha256`` onto the fresh capture (see the module doc)."""
    if not committed.is_file():
        return
    pins = {entry["selector"]: entry[EXPECTED_SHA256] for entry in json.loads(committed.read_text(encoding="utf-8"))["diffs"] if EXPECTED_SHA256 in entry}
    for entry in diffs_payload["diffs"]:
        kept = {file: digest for file, digest in pins.get(entry["selector"], {}).items() if file in entry["files"]}
        if entry["kind"] == "edited" and kept:
            entry[EXPECTED_SHA256] = kept


def _check(sha: str, repo: Path, python: str) -> int:
    with tempfile.TemporaryDirectory(prefix="base-capture-check-") as tmp:
        capture(sha, repo, Path(tmp), python)
        stale = [rel for rel in OUTPUTS.values() if (Path(tmp) / rel).read_bytes() != (repo / rel).read_bytes()]
    for rel in stale:
        print(f"differs from a fresh capture: {rel}", file=sys.stderr)
    return 1 if stale else 0


def _parse(argv: Iterable[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    sub = parser.add_subparsers(dest="mode")
    child = sub.add_parser("_child-cli-tree")
    child.add_argument("--tree", type=Path, required=True)
    parser.add_argument("--at", help="revision to capture (resolved to a full commit SHA)")
    parser.add_argument("--out", type=Path, help="write under this root instead of the repository")
    parser.add_argument("--check", action="store_true", help="fail when a committed pin differs from a fresh capture")
    parser.add_argument("--python", default=sys.executable, help="interpreter with the project's dependencies")
    return parser.parse_args(list(argv))


def main(argv: Iterable[str] | None = None) -> int:
    args = _parse(sys.argv[1:] if argv is None else argv)
    if args.mode == "_child-cli-tree":
        print(json.dumps(_child_cli_tree(args.tree)))
        return 0
    if not args.at:
        raise SystemExit("--at <revision> is required")
    repo = Path(_run(["git", "rev-parse", "--show-toplevel"], cwd=Path.cwd()).strip())
    sha = _run(["git", "rev-parse", "--verify", f"{args.at}^{{commit}}"], cwd=repo).strip()
    if args.check:
        return _check(sha, repo, args.python)
    for path in capture(sha, repo, args.out or repo, args.python):
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
