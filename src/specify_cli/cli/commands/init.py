"""Init command implementation for Spec Kitty CLI."""

from __future__ import annotations

import logging
import json
import shutil
import stat
import subprocess
from kernel.clock import now_utc
from kernel.site_urls import DOCS_BASE_URL
from pathlib import Path
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal, NoReturn

import typer
from rich.markup import escape
from rich.console import Console
from rich.live import Live
from rich.panel import Panel
from ruamel.yaml import YAML

from runtime.next.definition_notices import notice_lines
from runtime.next.mission_definition import MissionDefinitionError, check_supply, supply_definitions

from specify_cli.asset_preservation import ManagedPathProver, guard_destructive_removal
from specify_cli.assets import templates_root
from specify_cli.cli import StepTracker, multi_select_with_arrows
from specify_cli.core import (
    AI_CHOICES,
)
from specify_cli.core.env import is_interactive
from kernel.clock import now_utc_iso
from kernel.tree_removal import ToolOwnedPathUnproven, remove_tool_owned_tree
from specify_cli.core.constants import OCCURRENCE_MAP_FILENAME
from specify_cli.core.config import configured_slash_agents
from specify_cli.core.vcs import (
    is_git_available,
    VCSBackend,
)
from specify_cli.gitignore_manager import GitignoreManager

if TYPE_CHECKING:
    from specify_cli.git.commit_helpers import SafeCommitRecoveryFailed
    from specify_cli.tool_surface.upgrade_repairs import PreparedUpgradeRepairs
from specify_cli.core.agent_config import (
    AgentConfig,
    AgentConfigError,
    load_agent_config,
    no_cli_managed_agents,
    save_agent_config,
)
from .init_help import INIT_COMMAND_DOC
from specify_cli.template import (
    back_up_operator_subtrees,
    copy_specify_base_from_local,
    copy_specify_base_from_package,
    get_local_repo_root,
)
from specify_cli.skills.installer import install_skills_for_agent
from specify_cli.skills.manifest import ManagedSkillManifest, save_manifest
from specify_cli.skills.catalog import resolve_project_skill_catalog
from specify_cli.skills.registry import CanonicalSkill, SkillRegistry
from specify_cli.skills._agent_roster import SUPPORTED_AGENTS as _SKILL_AGENT_ROSTER
from specify_cli.skills.command_skill_names import command_skill_rel_path, skill_invocation_token

# Module-level variables to hold injected dependencies
_console: Console | None = None
_show_banner: Callable[[], None] | None = None
_ensure_executable_scripts: Callable[[Path, StepTracker | None], None] | None = None


# =============================================================================
# Global runtime detection for streamlined init
# =============================================================================

_logger = logging.getLogger(__name__)
#: Command-skill agents, derived from the one roster (``skills._agent_roster``) so a newly
#: added skill agent flows into init without a second list.
_COMMAND_SKILL_AGENTS = frozenset(_SKILL_AGENT_ROSTER)
#: FR-006 (init half): the one line naming the #6475 rename.
_COMMAND_SKILL_RENAME_NOTICE = "Spec Kitty command skills are now named spec-kitty-<command> (for example spec-kitty-specify)."
_PENDING_COMMAND_SKILLS = ".kittify/init-command-skills.pending.json"


def _pending_command_skills(project: Path) -> tuple[str, ...] | None:
    """Read init's exact pending-delivery record, never an authored config flag."""
    path = project / _PENDING_COMMAND_SKILLS
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        return None
    if path.parent.is_symlink() or not stat.S_ISREG(mode):
        raise ValueError(f"Unsafe pending command-delivery record: {path}")
    data = json.loads(path.read_bytes())
    if not isinstance(data, dict) or set(data) != {"schema_version", "agents"} or type(data["schema_version"]) is not int or data["schema_version"] != 1:
        raise ValueError(f"Unrecognized pending command-delivery record: {path}")
    agents = data["agents"]
    if not isinstance(agents, list) or not agents or any(not isinstance(a, str) or a not in _COMMAND_SKILL_AGENTS for a in agents):
        raise ValueError(f"Invalid pending command-delivery agents: {path}")
    if agents != sorted(set(agents)):
        raise ValueError(f"Noncanonical pending command-delivery agents: {path}")
    return tuple(agents)


def _install_global_commands(agent_keys: tuple[str, ...]) -> None:
    """Write the selected slash-command agents' global command files (DL6).

    A failure is a warning, as for ``agent config add``: the project is
    configured, and ``spec-kitty agent config sync --create-missing`` retries.
    """
    if not agent_keys:
        return
    from specify_cli.runtime.agent_commands import ensure_global_agent_commands

    try:
        ensure_global_agent_commands(agent_keys=list(agent_keys))
    except Exception as exc:  # reported, never swallowed: the project is still initialized
        _console.print(
            f"[yellow]Warning:[/yellow] could not write global commands for {', '.join(agent_keys)}: {exc}. "
            "Run `spec-kitty agent config sync --create-missing` to retry."
        )


def _start_command_delivery(project: Path, agents: list[str]) -> None:
    """Reserve recovery only for new init, after runtime-root protection."""
    if not agents:
        return
    expected = tuple(sorted(set(agents)))
    pending = _pending_command_skills(project)
    if pending is not None:
        if pending != expected:
            raise ValueError("Pending command delivery has a different agent selection")
        return
    path = project / _PENDING_COMMAND_SKILLS
    with path.open("x", encoding="utf-8") as stream:
        json.dump({"schema_version": 1, "agents": list(expected)}, stream, sort_keys=True)
        stream.write("\n")


def _finish_command_delivery(project: Path, agents: list[str] | tuple[str, ...]) -> None:
    if not agents:
        return
    if _pending_command_skills(project) != tuple(sorted(set(agents))):
        raise ValueError("Pending command-delivery record changed; preserving it")
    (project / _PENDING_COMMAND_SKILLS).unlink()


def _install_command_skill_agents(project: Path, agents: list[str]) -> bool:
    """Retain init's per-agent warnings and the installer's ownership checks."""
    from specify_cli.skills import command_installer
    from specify_cli.skills.vibe_config import ensure_project_skill_path
    from specify_cli.tool_surface.repair import render_regenerated_surface_lines

    assert _console is not None
    complete = True
    for agent_key in agents:
        try:
            report = command_installer.install(project, agent_key)
            if agent_key == "vibe":
                ensure_project_skill_path(project)
            _console.print(f"[dim]{AI_CHOICES[agent_key]}: {report.installed_count} command skills installed[/dim]")
            # #6155: name each drifted DERIVED command-skill projection regenerated here.
            for line in render_regenerated_surface_lines(report.regenerated):
                _console.print(line, style="dim", markup=False, highlight=False)
            # FR-019 / FR-020: a skipped path or a kept legacy skill is a warning, never a failure.
            for warning in command_installer.install_warnings(report):
                _console.print(f"Warning: {warning}", style="yellow", markup=False, highlight=False)
        except Exception as exc:
            complete = False
            _console.print(f"[yellow]Warning:[/yellow] Could not install skills for {AI_CHOICES[agent_key]}: {exc}")
    return complete


def _repair_requested_command_skills(project: Path, agents: list[str]) -> bool:
    """Restore clone-local command skills for explicitly requested agents."""
    data = YAML(typ="safe").load((project / ".kittify/config.yaml").read_text(encoding="utf-8"))
    configured_agents = data.get("agents", {}).get("available") if isinstance(data, dict) else None
    if not isinstance(configured_agents, list):
        return False
    command_agents = [agent for agent in agents if agent in _COMMAND_SKILL_AGENTS and agent in configured_agents]
    if not command_agents:
        return False

    from specify_cli.skills.command_installer import RENDERED_COMMANDS
    from specify_cli.skills.vibe_config import ensure_project_skill_path, skill_path_configured

    missing_skills = any(not (project / command_skill_rel_path(command)).is_file() for command in RENDERED_COMMANDS)
    # #4433: the vibe pointer is part of vibe's command surface, so an
    # explicitly requested vibe gets it restored too — surgically, without
    # re-running the installer over present (possibly user-edited) skills.
    vibe_pointer_missing = "vibe" in command_agents and not skill_path_configured(project)
    if not (missing_skills or vibe_pointer_missing):
        return False

    protected = GitignoreManager(project).protect_all_agents()
    if not protected.success:
        raise ValueError("Cannot repair command delivery: " + "; ".join(protected.errors))
    if missing_skills:
        _console.print("[yellow]Restoring missing command skills for this initialized clone.[/yellow]")
        if not _install_command_skill_agents(project, command_agents):
            raise ValueError("Command-skill repair remains incomplete; resolve the reported collision or error")
    if vibe_pointer_missing and not skill_path_configured(project):
        # Reached when the skills were present and only the pointer was lost;
        # after an installer run the pointer is already restored.
        _console.print("[yellow]Restoring the missing vibe skill-path pointer for this initialized clone.[/yellow]")
        ensure_project_skill_path(project)
    return True


def _resume_command_delivery(project: Path) -> bool:
    """Finish only interrupted command delivery; never rewrite saved config."""
    pending = _pending_command_skills(project)
    if pending is None:
        return False
    assert _console is not None
    config = project / ".kittify/config.yaml"
    data = YAML(typ="safe").load(config.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("agents"), dict) or "available" not in data["agents"]:
        raise ValueError("Initialization stopped before agent selection was saved; inspect .kittify/config.yaml before retrying")
    configured = load_agent_config(project)
    agents = [agent for agent in pending if agent in configured.available]
    protected = GitignoreManager(project).protect_all_agents()
    if not protected.success:
        raise ValueError("Cannot resume command delivery: " + "; ".join(protected.errors))
    _console.print("[yellow]Resuming interrupted command-skill delivery from saved configuration.[/yellow]")
    if not _install_command_skill_agents(project, agents):
        raise ValueError("Command delivery remains incomplete; resolve the reported collision or error before retrying init")
    _finish_command_delivery(project, pending)
    return True


def _validated_agent_selection(
    requested: str | None,
    configured: list[str],
    *,
    no_managed_agents: bool = False,
) -> list[str]:
    """Resolve the --ai selection against authored configuration, fail closed.

    *no_managed_agents* is the project's stated-empty list (#6494/#6493): the
    project has said the CLI manages none of its agent surfaces, so a requested
    --ai selection is not "unconfigured" — the stated list wins and nothing is
    installed. Raising the config-add error there would push the operator to
    write a second copy of surfaces a harness plugin already supplies.
    """
    selected = list(dict.fromkeys(part.strip().lower() for part in requested.replace(";", ",").split(",") if part.strip())) if requested is not None else configured
    if requested is not None and (not selected or any(agent not in AI_CHOICES for agent in selected)):
        raise ValueError("Invalid --ai selection; choose from: " + ", ".join(AI_CHOICES))
    if no_managed_agents:
        return []
    unconfigured = [agent for agent in selected if agent not in configured]
    if unconfigured:
        raise ValueError("Requested agents are not configured. Run: spec-kitty agent config add " + " ".join(unconfigured))
    return selected


@dataclass
class ConvergenceReport:
    """What one converging run of an existing project did, or under ``dry_run`` would do.

    ``spec-kitty init`` on an existing project and ``spec-kitty upgrade`` run the same
    step (:func:`converge_existing_project`). ``init`` prints each line as it is
    recorded; ``upgrade`` also reads the lists for its ``--json`` answer. A dry run
    records the same lines, worded as what a real run would do, and prints nothing.
    """

    dry_run: bool = False
    #: One line per change made (or, on a dry run, that a real run would make).
    changed: list[str] = field(default_factory=list)
    #: One line per file kept because the user edited it.
    kept: list[str] = field(default_factory=list)
    #: Everything else the operator should read.
    warnings: list[str] = field(default_factory=list)
    #: The recorded Spec Kitty version before the run, and after it (equal when nothing was recorded).
    version_before: str | None = None
    version_after: str | None = None
    #: How many Missions an earlier release created, on the run that brings the project across (else 0).
    earlier_release_missions: int = 0
    #: The project states that Spec Kitty manages none of its agent surfaces (#6493).
    stated_empty: bool = False
    #: The run only finished a command delivery an earlier ``init`` could not complete.
    resumed: bool = False
    #: Each ``(action, path)`` planned for the generated skills and agent files before the first write.
    #: A real run counts from it too: earlier steps of the run already carry out part of the plan.
    planned_files: frozenset[tuple[str, Path]] = frozenset()


def _changed(report: ConvergenceReport, text: str, *, style: str = "dim") -> None:
    """Record one change, and print it unless this is a dry run."""
    report.changed.append(text)
    if not report.dry_run:
        assert _console is not None
        _console.print(text, style=style, markup=False, soft_wrap=True)


def _warned(report: ConvergenceReport, text: str, *, kept: bool = False) -> None:
    """Record one warning (or one kept file), and print it unless this is a dry run."""
    (report.kept if kept else report.warnings).append(text)
    if not report.dry_run:
        assert _console is not None
        _console.print(text, style="yellow", markup=False, soft_wrap=True)


#: `spec-kitty upgrade` runs this same step and then commits what it changed.
_UPGRADE_HINT = (
    "This re-run committed nothing: review what it changed and commit it.\n"
    "[cyan]spec-kitty upgrade[/cyan] runs the same step and then commits the files it changed."
)

#: What the re-run did to the generated agent files, for a project whose agents Spec Kitty manages.
_SURFACES_REFRESHED = (
    "Generated skills, command skills and agent files (AGENTS.md, .claude/CLAUDE.md)\n"
    "were brought to this release: stale ones updated, missing ones added, retired\n"
    "ones removed. A skill or agent file you edited is kept and named above. The one\n"
    "exception is a command skill (spec-kitty-<command>): it is always regenerated,\n"
    "and one that differed from the generated text is named above.\n"
    "Spec Kitty's own files in your home folder (for example ~/.claude/commands\n"
    "and ~/.agents/skills) were refreshed as well.\n"
)


def _already_initialized_message(stated_empty: bool, requested_agents: list[str] | None) -> str:
    """Render the Already-Initialized panel body for the project's agent-list shape (#6493).

    *stated_empty* is :func:`no_cli_managed_agents`: the project states that Spec
    Kitty manages no agent surfaces, so a re-run installs, verifies and restores
    none of them and must not claim otherwise. The stated-list body keeps its
    #4425 meaning: surfaces were verified and per-agent roots restored.
    """
    if not stated_empty:
        return (
            "[yellow]Already initialized.[/yellow]\n"
            "Agent skill surfaces were verified on this re-run: missing per-agent\n"
            "skill roots and missing shared command skills were restored. A surface\n"
            "that is still missing or unusable exits 1 naming the affected paths —\n"
            "shared command skills with the recovery command\n"
            "[cyan]spec-kitty agent config sync --create-missing --keep-orphaned[/cyan];\n"
            "an unusable per-agent skill file is preserved untouched, so rename or\n"
            "remove it and re-run init.\n" + _SURFACES_REFRESHED + _UPGRADE_HINT
        )
    body = (
        "[yellow]Already initialized.[/yellow]\n"
        "This project states that Spec Kitty manages no CLI-managed agents:\n"
        "`agents.available` is explicitly empty in .kittify/config.yaml, so a\n"
        "harness or plugin supplies the commands, skills and profiles. Nothing\n"
        "was installed, verified or restored on this re-run."
    )
    if requested_agents:
        body += (
            "\n[cyan]--ai " + " ".join(requested_agents) + "[/cyan] was ignored: the agent list this project states\n"
            "wins over the flag. Naming an agent hands its surfaces to the CLI as\n"
            "well; run `spec-kitty agent config add <agent>` only if that is the\n"
            "ownership you want."
        )
    return body + "\n" + _UPGRADE_HINT


def _initialized_agent_selection(project: Path, requested: str | None) -> list[str]:
    """The agents this re-run acts on: the ``--ai`` selection checked against the saved configuration."""
    config = load_agent_config(project)
    return _validated_agent_selection(requested, config.available, no_managed_agents=no_cli_managed_agents(config))


def _check_initialized_command_skills(project: Path, selected: list[str]) -> None:
    """Refuse when the selected agents' command skills are still missing or empty.

    It judges the project as the refresh left it (:func:`_refresh_generated_agent_surfaces`
    runs first). A project from a release that named the skills ``spec-kitty.<command>``
    holds none under today's ``spec-kitty-<command>`` names until that refresh installs
    them, so judging it earlier refused every such project. What is left for this check
    is a gap the refresh could not close.
    """
    from specify_cli.skills.command_installer import RENDERED_COMMANDS
    from specify_cli.skills.paths import skill_path_observations
    from specify_cli.skills.vibe_config import skill_path_configured

    if not _COMMAND_SKILL_AGENTS.intersection(selected):
        return
    missing = []
    for command in RENDERED_COMMANDS:
        path = project / command_skill_rel_path(command)
        observations = skill_path_observations(project, path)
        if observations[-1].state.kind != "file" or path.stat().st_size == 0:
            missing.append(command)
    # #4433: vibe resolves the shared skills through the gitignored
    # ``.vibe/config.toml`` ``skill_paths`` pointer — an independently missable
    # part of the command surface (doctor already diagnoses it), so init's
    # "Already Initialized" verdict must agree with doctor's on what "ready"
    # means instead of exiting 0 over a broken vibe surface.
    vibe_pointer_missing = "vibe" in selected and not skill_path_configured(project)
    if missing or vibe_pointer_missing:
        gaps = []
        if missing:
            gaps.append("Configured agent command skills are missing or empty: " + ", ".join(missing))
        if vibe_pointer_missing:
            gaps.append("the vibe skill-path pointer (.vibe/config.toml skill_paths) is missing")
        raise ValueError("; ".join(gaps) + ". Run: spec-kitty agent config sync --create-missing --keep-orphaned")


def _native_skill_gap(project: Path, root: str, skills: list[CanonicalSkill]) -> tuple[list[str], list[str]]:
    """Classify the expected native surface into absent and unusable names.

    A usable ``SKILL.md`` is a non-empty regular file. Anything else that is
    present (empty file, directory, symlink) is user content: it is reported,
    never overwritten (#4425 acceptance 3).
    """
    from specify_cli.skills.paths import skill_path_observations

    absent: list[str] = []
    unusable: list[str] = []
    for skill in skills:
        path = project / root / skill.name / "SKILL.md"
        observations = skill_path_observations(project, path)
        kind = observations[-1].state.kind
        if kind == "absent":
            absent.append(skill.name)
        elif kind != "file" or path.stat().st_size == 0:
            unusable.append(f"{root}/{skill.name}/SKILL.md")
    return absent, unusable


def _restore_native_project_skills(project: Path, agents: list[str]) -> None:
    """Finish clone-local delivery for NATIVE-root agents through the canonical installer.

    A clone carries tracked ``.kittify/`` but not the gitignored per-agent skill
    roots (``.claude/skills/`` etc.) that fresh init installs through
    ``install_skills_for_agent``; no ``agent config`` path re-delivers them
    (#4425 acceptance 2). The restore is additive only: absent skills are
    reinstalled from the packaged registry, while existing files — user-edited,
    third-party, or drifted — are preserved untouched (acceptance 3). The
    complete expected surface is verified both when nothing needs installation
    and after restoration, so an unusable existing file (empty, a directory, or
    a symlink) fails explicitly with its path instead of reporting verified.
    """
    from specify_cli import __version__ as _sk_version
    from specify_cli.core.config import AGENT_SKILL_CONFIG, SKILL_CLASS_NATIVE
    from specify_cli.skills.manifest import load_manifest
    from specify_cli.skills.paths import get_primary_project_skill_root

    native = [agent for agent in agents if (AGENT_SKILL_CONFIG.get(agent) or {}).get("class") == SKILL_CLASS_NATIVE]
    if not native:
        return
    skills = resolve_project_skill_catalog(project).discover_skills()
    if not skills:
        raise ValueError("No packaged skills found to restore for: " + ", ".join(native))
    pending: dict[str, tuple[str, list[str]]] = {}
    unusable: list[str] = []
    for agent in native:
        root = get_primary_project_skill_root(agent)
        assert root is not None
        absent, broken = _native_skill_gap(project, root, skills)
        unusable.extend(broken)
        if absent:
            pending[agent] = (root, absent)
    if unusable:
        raise ValueError(
            "Existing agent skill files are unusable and were left untouched: "
            + ", ".join(unusable)
            + ". Rename or remove the affected files, then re-run: spec-kitty init --ai "
            + ",".join(native)
        )
    if not pending:
        return
    assert _console is not None
    protected = GitignoreManager(project).protect_all_agents()
    if not protected.success:
        raise ValueError("Cannot restore missing agent skills: " + "; ".join(protected.errors))
    for agent, (root, absent) in pending.items():
        entries = install_skills_for_agent(project, agent, skills)
        manifest = load_manifest(project)
        if manifest is None:
            _now_iso = now_utc_iso()
            manifest = ManagedSkillManifest(created_at=_now_iso, updated_at=_now_iso, spec_kitty_version=_sk_version)
        for entry in entries:
            manifest.add_entry(entry)
        save_manifest(manifest, project)
        # Post-install verification covers the complete expected surface, not
        # only the previously-absent names, so a write that landed unusable
        # (or one that never landed) is caught here.
        undelivered, still_broken = _native_skill_gap(project, root, skills)
        if still_broken:
            raise ValueError(f"Skill restoration for {agent} delivered unusable files: " + ", ".join(still_broken))
        if undelivered:
            raise ValueError(f"Skill restoration for {agent} did not deliver: " + ", ".join(undelivered))
        _console.print(f"[green]{AI_CHOICES[agent]}:[/green] restored {len(absent)} missing skills into {root} (existing files preserved)")


_GITHUB_DIFF_GITATTRIBUTES_ENTRIES = (
    "kitty-specs/**/status.json linguist-generated=true",
    "kitty-specs/**/status.events.jsonl linguist-generated=true",
    "kitty-specs/**/lanes.json linguist-generated=true",
    "kitty-specs/**/snapshot-latest.json linguist-generated=true",
    "kitty-specs/**/acceptance-matrix.json linguist-generated=true",
    f"kitty-specs/**/{OCCURRENCE_MAP_FILENAME} linguist-generated=true",
    "kitty-specs/**/tasks/** linguist-generated=true",
    "kitty-specs/**/research/evidence-log.csv linguist-generated=true",
    "kitty-specs/**/research/source-register.csv linguist-generated=true",
    "kitty-specs/**/test-transcripts/** linguist-generated=true",
    "kitty-specs/**/baseline/** linguist-generated=true",
    "kitty-specs/**/canary-evidence/** linguist-generated=true",
    ".kittify/workspaces/** linguist-generated=true",
    ".kittify/workspaces/** -diff",
    ".kittify/migrations/** linguist-generated=true",
    ".kittify/migrations/** -diff",
)


_OPERATOR_AUTHORED_SUBTREES = ("missions", "memory")


#: The way out of a floor refusal without an earlier release. The identifier comes back from the backup (#7907).
_START_OVER = (
    "back up .kittify/, remove it and commit that, run `spec-kitty init` again, and put `project.uuid` from the backup's config.yaml into the new one. "
    "Do not skip that: other services know the repository by it."
)


def _refuse_ineligible_project(project_path: Path) -> None:
    """Exit 1 for an existing project ``spec-kitty upgrade`` would refuse: below the upgrade floor, or newer than this CLI.

    That is a ``.kittify/metadata.yaml`` recording a Spec Kitty version below the upgrade
    floor or one that does not parse, and one that records no version, the rule
    ``spec-kitty upgrade`` applies. A
    ``.kittify/`` without a metadata file is the FR-007 back-up-then-proceed case (a failed
    earlier init, a reset), which init keeps.
    """
    from specify_cli import __version__  # noqa: PLC0415
    from specify_cli.compat.floor import (  # noqa: PLC0415
        NO_RECORDED_VERSION_FIX,
        UPGRADE_FLOOR_VERSION,
        recorded_project_version,
        recorded_version_shortfall,
        upgrade_eligibility_refusal,
    )

    shortfall = recorded_version_shortfall(project_path, __version__)
    if shortfall is None:
        recorded_version = recorded_project_version(project_path)
        refusal = upgrade_eligibility_refusal(project_path, recorded_version, __version__) if recorded_version else None
        if refusal is not None:
            assert _console is not None
            _console.print(
                f"[red]Error:[/red] {escape(refusal.message.rstrip('.'))}. Nothing was changed. Update spec-kitty-cli to the "
                "project's release or later, then run `spec-kitty init` again.",
                soft_wrap=True,
            )
            raise typer.Exit(1)
        return
    floor = UPGRADE_FLOOR_VERSION
    assert _console is not None
    if shortfall.recorded is None:
        # Recording this release there would hide the steps of every release the project may have skipped.
        _console.print(
            f"[red]UPGRADE_FLOOR_REFUSED:[/red] this directory already contains a Spec Kitty configuration (.kittify/) "
            f"whose metadata records no Spec Kitty version, so it cannot be shown to be at {floor} or later. "
            f"Nothing was changed. {escape(NO_RECORDED_VERSION_FIX)} If that release is older than {floor}, upgrade it through "
            f"{floor} first (install spec-kitty-cli=={floor}, run `spec-kitty upgrade` and commit, then return to this release), or "
            f"{_START_OVER} "
            f'See "Upgrading a project older than {floor}" in the Spec Kitty upgrade guide.',
            soft_wrap=True,
        )
        raise typer.Exit(1)
    # One that does not parse proves nothing about the floor; restamping it would launder the
    # project. The text is the project's own, so it is printed without control characters.
    recorded = shortfall.display
    _console.print(
        f"[red]UPGRADE_FLOOR_REFUSED:[/red] this directory already contains a Spec Kitty configuration (.kittify/) "
        f"recorded at version {escape(recorded)}. This release upgrades only projects at {floor} or later, so it cannot "
        "initialize or upgrade this one automatically. Either upgrade it through an earlier release first "
        f"(install spec-kitty-cli=={floor}, run `spec-kitty upgrade` and commit, then return to this release), or "
        f"{_START_OVER} "
        f'See "Upgrading a project older than {floor}" in the Spec Kitty upgrade guide.',
        soft_wrap=True,
    )
    raise typer.Exit(1)


def _has_operator_authored_content(project_path: Path) -> bool:
    """Detect operator-authored ``.kittify`` content beyond ``config.yaml`` (FR-007).

    A previous ``spec-kitty init`` (or a hand-authored project) can leave
    ``.kittify/missions/`` or ``.kittify/memory/`` populated even when
    ``config.yaml`` itself is absent -- deleted to reset configuration, a
    prior init that failed after copying assets, or a legacy layout. The
    "already initialized" predicate must not treat that state as blank: a
    populated ``.kittify`` without ``config.yaml`` is still operator-authored
    content, not a fresh project (#4759). An empty subtree (e.g. a bare
    ``mkdir missions``) is not itself content, so it does not count.
    """
    kittify = project_path / ".kittify"
    return any((kittify / subtree_name).is_dir() and any((kittify / subtree_name).rglob("*")) for subtree_name in _OPERATOR_AUTHORED_SUBTREES)


def _remove_init_scratch(path: Path, *, reason: str, best_effort: bool = False) -> bool:
    """Remove a tree this init run owns; a refusal to prove ownership is one console line, not a traceback.

    ``path`` is its own owned root. When the helper refuses (``ToolOwnedPathUnproven``: the
    tree holds a ``.git`` entry, so it may hold the only copy of someone's work) the tree is
    kept and the path and the reason are reported. Returns whether anything was removed.
    """
    try:
        return remove_tool_owned_tree(path, tool_root=path, reason=reason, best_effort=best_effort)
    except ToolOwnedPathUnproven as exc:
        assert _console is not None
        _console.print(f"[yellow]Kept {path}:[/yellow] {exc}", markup=True, soft_wrap=True)
        return False


def _discard_failed_project_scaffold(project_path: Path, *, here: bool) -> None:
    """Roll back a failed init for a project directory this run created.

    Only fires for ``not here`` (a positional project name was given): the
    upfront directory-conflict check refuses to run at all when such a
    directory already existed, so under the CLI's own guard this path only
    ever removes a scaffold this same run produced. It still routes through
    the single canonical backup helper (FR-006/D6) rather than an
    unconditional ``shutil.rmtree`` -- the invariant is "never rmtree
    operator-owned content" regardless of whether today's reachable paths
    happen to make that impossible; a future change to the upstream guard
    must not silently reintroduce the #4759 class. Any operator-authored
    ``missions/``/``memory/`` found is preserved in a sibling backup
    directory (outside ``project_path``, which is about to be removed
    wholesale) before the removal proceeds.
    """
    if here or not project_path.exists():
        return
    back_up_operator_subtrees(
        project_path / ".kittify",
        list(_OPERATOR_AUTHORED_SUBTREES),
        backup_parent=project_path.parent,
    )
    # Owned: ``project_path`` is the scaffold this same run created (``not here``); init runs no ``git init``.
    _remove_init_scratch(project_path, reason="failed init scaffold created by this run")


def _wire_merge_driver_best_effort(project_path: Path) -> Literal["installed", "present", "customized"] | None:
    """Install every registered merge driver's git config; never fail the caller.

    Installs both halves of the driver wiring (#4146): the attribute mapping is
    inert without its ``merge.<key>.name`` / ``.driver`` git-config half. No-op
    (by the installer's own guard) when the target is not a git repository yet --
    that case keeps relying on the merge-path self-heal. A key that holds your own
    value is kept and named in a warning (``customized``). Returns ``installed``,
    ``present`` or ``customized`` when the installer ran to completion and ``None``
    when git was unusable (a warning is printed and init continues).
    """
    from specify_cli.lanes.consolidation import install_merge_driver_config, merge_driver_customization_warnings

    try:
        state = install_merge_driver_config(project_path)
        if state == "customized":
            for warning in merge_driver_customization_warnings(project_path):
                _console.print(warning, style="yellow", markup=False, soft_wrap=True)
        return state
    except (OSError, subprocess.CalledProcessError, UnicodeError) as exc:
        # Git is optional during init. A stale .git entry, missing binary, or
        # unusable repository must not turn best-effort driver wiring into a
        # late scaffold failure; merge paths self-heal the config later.
        _console.print(
            f"Could not configure Spec Kitty merge drivers; continuing without local git configuration: {exc}",
            style="yellow",
            markup=False,
            soft_wrap=True,
        )
        return None


def _restore_clone_merge_drivers(project_path: Path, report: ConvergenceReport) -> None:
    """Install the per-clone merge-driver git config on an already-initialized clone (#5759).

    ``.gitattributes`` travels with the repository but ``merge.<key>.*`` lives in
    ``.git/config``, so a teammate's fresh clone has the mapping and no drivers.
    Idempotent: prints one dim line only when the install changed something, so an
    already-configured clone prints nothing new.
    """
    if _wire_merge_driver_best_effort(project_path) == "installed":
        _changed(report, "Installed clone-local merge-driver settings")


def _converge_existing_project_git_files(project_path: Path, report: ConvergenceReport) -> None:
    """Bring an existing project's ``.gitignore`` and ``.gitattributes`` to what a fresh init writes.

    A project set up by an older release keeps the whole-folder agent ignore lines
    that release wrote (``.claude/``, ``.agents/skills/`` ...), which hide files a
    team commits on purpose, and lacks the merge-driver attribute lines added since.
    The whole-folder lines are removed only where Spec Kitty provably wrote them
    (``agent_utils.ignore_narrowing``); every other line is kept. Nothing records
    that this ran: a second run finds nothing to change and prints nothing.

    Raises:
        ValueError: ``.gitignore`` could not be read or written; nothing else was changed.
    """
    from specify_cli.agent_utils.ignore_narrowing import NARROWING_ERRORS, narrow_agent_ignores

    dry = report.dry_run
    try:
        narrowed = narrow_agent_ignores(project_path, dry_run=dry)
    except NARROWING_ERRORS as exc:
        raise ValueError(f".gitignore could not be updated: {exc}") from exc
    ignore_rewritten = False
    protected_warnings: tuple[str, ...] = ()
    if not dry:
        protected = GitignoreManager(project_path).protect_all_agents()
        if not protected.success:
            raise ValueError(".gitignore could not be updated: " + "; ".join(protected.errors))
        ignore_rewritten = bool(protected.modified)
        protected_warnings = tuple(protected.warnings)
    if narrowed.removed:
        verb = "Would remove" if dry else "Removed"
        _changed(report, f"{verb} the whole-folder agent ignore lines an earlier Spec Kitty wrote from .gitignore: " + ", ".join(narrowed.removed), style="cyan")
    if narrowed.changed or ignore_rewritten:
        verb = "Would update" if dry else "Updated"
        _changed(report, f"{verb} .gitignore to ignore only Spec Kitty's generated agent files and runtime state")
    for warning in (*narrowed.warnings, *protected_warnings):
        _warned(report, warning)
    attributes_changed = _ensure_merge_attributes(project_path, write=not dry)
    if attributes_changed:
        _changed(report, ("Would update" if dry else "Updated") + " .gitattributes for Spec Kitty generated artifacts")


def _finish_existing_project_convergence(project_path: Path, report: ConvergenceReport) -> None:
    """Remove what an earlier release left in this clone, and record the release the project is at.

    Each step decides from the files alone and keeps no record, so a second run finds
    nothing to do and prints nothing:

    * a project-local Codex home the narrowed ``.gitignore`` would expose is excluded in
      this clone's ``.git/info/exclude`` (#7729);
    * generated copies of surfaces Spec Kitty no longer generates (agent profiles, the
      ``charter`` command skill) are removed where a manifest proves them unchanged;
    * generated project-local command files (written before 3.1.2) are moved to
      ``.kittify/backups/project-command-files/`` where they carry Spec Kitty's version
      marker (the marker does not prove a file unchanged, so none is deleted);
    * the two runtime files the retired dashboard of 3.2.7 left behind are removed, after a
      dashboard server still running from that release is stopped (``core.retired_dashboard``);
    * generated skills and agent files are brought to this release
      (:func:`_refresh_generated_agent_surfaces`).

    The caller records the release afterwards (:func:`_record_release`).

    Anything Spec Kitty cannot prove it wrote is kept and named.

    Raises:
        ValueError: a proven copy or a dashboard runtime file could not be removed, the Codex home
            could not be excluded, or the generated agent files could not be refreshed.
    """
    from specify_cli.core.retired_dashboard import remove_retired_dashboard_state
    from specify_cli.agent_utils.codex_home_exclusion import exclude_project_local_codex_home
    from specify_cli.agent_utils.project_command_files import ARCHIVE_REL as command_archive
    from specify_cli.agent_utils.project_command_files import remove_generated_project_command_files
    from specify_cli.skills.generated_copy_removal import remove_proven_generated_copies

    dry = report.dry_run
    codex_home = exclude_project_local_codex_home(project_path, dry_run=dry)
    copies = remove_proven_generated_copies(project_path, dry_run=dry)
    commands = remove_generated_project_command_files(project_path, dry_run=dry)
    dashboard = remove_retired_dashboard_state(project_path, dry_run=dry)
    # A dry run reports each copy it would remove as one "Would remove <path>" line.
    copy_paths = [line.removeprefix("Would remove ") for line in copies.changes] if dry else list(copies.removed)
    if copy_paths:
        folders = Counter(path.rsplit("/", 1)[0] + "/" for path in copy_paths)
        where = ", ".join(f"{folder} ({count})" for folder, count in sorted(folders.items()))
        verb = "Would remove" if dry else "Removed"
        _changed(report, f"{verb} {len(copy_paths)} generated file(s) Spec Kitty no longer generates, each unchanged since it was generated: {where}")
    for change in (*codex_home.changes, *commands.changes, *dashboard.changes):
        _changed(report, change)
    if commands.archived:
        _warned(
            report,
            f"The moved command files are kept under {command_archive}/ in case you had edited one; nothing reads them there. "
            "Git shows that folder: take what you need from it, then delete it instead of committing it.",
        )
    for warning in (*codex_home.warnings, *copies.warnings, *commands.warnings, *dashboard.warnings):
        _warned(report, warning)
    errors = (*codex_home.errors, *copies.errors, *dashboard.errors)
    if errors:
        raise ValueError("; ".join(errors))
    _refresh_generated_agent_surfaces(project_path, report)


def converge_existing_project(
    project_path: Path,
    *,
    ai_assistant: str | None = None,
    requested_agents: list[str] | None = None,
    dry_run: bool = False,
) -> ConvergenceReport:
    """Bring an existing project to this release: the one step ``init`` and ``upgrade`` share.

    In order: an interrupted command delivery is finished; missing per-agent skill
    folders are restored; ``.gitignore`` and ``.gitattributes`` are brought to what a
    fresh ``init`` writes; what an earlier release left in this clone is removed where
    Spec Kitty can prove it wrote it; generated skills and agent files are refreshed; the
    two retired machine values leave ``.kittify/config.yaml``, and the Python and platform
    details leave ``.kittify/metadata.yaml`` with the release record;
    the release (and, where missing, the project schema) is recorded last, so a run that
    could not finish does not record it; this clone's merge-driver settings are installed;
    the Missions an earlier release created are counted in one notice, and the files this
    release no longer reads are named.

    Nothing is committed and no record of the run is kept: a second run finds nothing
    to change. The caller has already refused a project the upgrade floor refuses.

    With ``dry_run`` nothing is written. The report then says what a real run would
    change, from each step's own plan; the steps that have none (an interrupted command
    delivery, missing per-agent skill folders, the merge-driver settings) are named in
    one closing line instead.

    Raises:
        OSError, ValueError, AgentConfigError: a step could not finish; the release was not recorded.
    """
    from specify_cli.compat.floor import recorded_project_version
    from specify_cli.core.incumbent_notice import collect_notice, crosses_into_recorded_definitions

    global _console
    if _console is None:
        # `upgrade` can reach this step in a process where `init` was never registered.
        from specify_cli.cli.console import console as shared_console

        _console = shared_console
    # Before the first write of the whole step, so a refusal changes nothing.
    _refuse_linked_file(project_path, ".gitattributes")
    report = ConvergenceReport(dry_run=dry_run, planned_files=_planned_agent_files(project_path))
    report.version_before = report.version_after = recorded_project_version(project_path)
    selected: list[str] = []
    if not dry_run:
        report.resumed = _resume_command_delivery(project_path)
    if not report.resumed:
        # #6493: a stated-empty agent list means the CLI owns none of this project's
        # surfaces, so there is nothing to repair; the caller says so.
        report.stated_empty = no_cli_managed_agents(load_agent_config(project_path))
        if requested_agents and not report.stated_empty and not dry_run:
            _repair_requested_command_skills(project_path, requested_agents)
        selected = _initialized_agent_selection(project_path, ai_assistant)
        if not dry_run:
            _restore_native_project_skills(project_path, selected)
    _converge_existing_project_git_files(project_path, report)
    _finish_existing_project_convergence(project_path, report)
    _drop_retired_identity(project_path, report)
    if not report.resumed and not dry_run:
        _check_initialized_command_skills(project_path, selected)
    _record_release(project_path, report)
    if dry_run:
        report.changed.append(
            "Not previewed: an interrupted command delivery, missing per-agent skill folders and this clone's "
            "merge-driver settings are restored by a real run where they are missing."
        )
    else:
        _restore_clone_merge_drivers(project_path, report)
    _say_earlier_release_missions(project_path, report)
    notice = collect_notice(project_path, crosses_release=crosses_into_recorded_definitions(report.version_before))
    for line in notice.lines():
        report.warnings.append(line)
        if not dry_run:
            assert _console is not None
            _console.print(line, markup=False, highlight=False, soft_wrap=True)
    return report


CONFIG_RELPATH = ".kittify/config.yaml"


def _drop_retired_identity(project_path: Path, report: ConvergenceReport) -> None:
    """Remove the machine-derived ``node_id`` and ``build_id`` an earlier release committed (#7907).

    What is not removed is named: a link is not written through, and a form Spec Kitty never
    wrote is left as it is.
    """
    from specify_cli.identity.project import drop_retired_identity_keys

    config_path = project_path / ".kittify" / "config.yaml"
    linked = config_path.is_symlink() or config_path.parent.is_symlink()
    removed, kept = drop_retired_identity_keys(config_path, write=not (report.dry_run or linked))
    if linked:
        removed, kept = (), removed + kept
    if kept:
        reason = "which is behind a link" if linked else "where they are not written the way Spec Kitty writes them"
        names = ", ".join(f"project.{key}" for key in kept)
        _warned(report, f"Kept {names} in .kittify/config.yaml, {reason}: nothing reads them, and you can delete them yourself.", kept=True)
    if removed:
        verb = "Would remove" if report.dry_run else "Removed"
        names = ", ".join(f"project.{key}" for key in removed)
        _changed(report, f"{verb} {names} from .kittify/config.yaml: nothing reads them, and they were derived from one person's machine.")


def _refuse_lost_project_config(project_path: Path) -> None:
    """Refuse a first ``init`` where the project's ``config.yaml`` is only missing from this checkout (#7907).

    The file holds ``project.uuid``, the identifier other services know the repository by. Without
    this, ``init`` took the project for a new one and gave it another.

    Raises:
        typer.Exit: the file is a link to nothing, or the current commit holds it (one that is readable and records no uuid aside).
    """
    from specify_cli.identity.project import commit_holds_project_config

    config_path = project_path / CONFIG_RELPATH
    if config_path.exists():
        return
    if config_path.is_symlink():
        why = f"{CONFIG_RELPATH} is a link to a file that is not there. Restore that file, or replace the link with a plain file"
    elif commit_holds_project_config(project_path, CONFIG_RELPATH):
        why = (
            f"{CONFIG_RELPATH} is missing here, but the current commit holds it, with the identifier this project is known by. "
            f"Restore it with `git checkout HEAD -- {CONFIG_RELPATH}` (in a sparse checkout: `git sparse-checkout add .kittify`), and if it "
            "is damaged, repair it and keep its `project.uuid`. To start over with a new identifier, commit its deletion first"
        )
    else:
        return
    assert _console is not None
    _console.print(f"[red]Error:[/red] {escape(why)}. Nothing was changed.", soft_wrap=True)
    raise typer.Exit(1)


def _refuse_linked_file(project_path: Path, name: str) -> None:
    """Refuse a git file that is a link: a write would follow it and change a file that may lie outside the project.

    Raises:
        ValueError: the file is a link, dangling or not.
    """
    if (project_path / name).is_symlink():
        raise ValueError(
            f"{name} is a link, and Spec Kitty does not write through one. Nothing was changed. Replace it with a plain file, "
            "then re-run `spec-kitty init` or `spec-kitty upgrade`"
        )


#: How the session-presence writers word their refusal of a link (``observe_presence_path``).
_LINK_REFUSAL_PREFIX = "Refusing unowned symlink: "


def _planned_agent_files(project_path: Path) -> frozenset[tuple[str, Path]]:
    """What the step will do to the generated skills and agent files, planned before its first write.

    It refuses an agent file that is a link (for example ``ln -s CLAUDE.md AGENTS.md``).

    The refresh of the generated agent files refuses such a link, but it runs after
    ``.gitignore`` and ``.gitattributes`` were written. This asks the same repair for its
    plan first (preparing it writes nothing) and reads the same verdict from it, so the
    refusal changes nothing and names the fix. Only a linked *file* is refused here. A
    linked agent folder (a shared ``.windsurf/``) keeps its own handling: the steps before
    the refresh say they left it alone. Anything else the plan cannot do is left to the
    refresh step itself, which runs after the steps that may put it right.

    Raises:
        ValueError: an agent file Spec Kitty writes is a link.
        AgentConfigError: the agent configuration cannot be read.
    """
    if no_cli_managed_agents(load_agent_config(project_path)):
        return frozenset()
    try:
        prepared = _prepared_surface_repairs(project_path)
    except ValueError:
        return frozenset()  # an unreadable manifest: the refresh step reports it, with the fix
    for diagnostic in prepared.diagnostics:
        if diagnostic.severity == "error" and diagnostic.message.startswith(_LINK_REFUSAL_PREFIX):
            name = diagnostic.message.removeprefix(_LINK_REFUSAL_PREFIX)
            if (project_path / name).is_dir():
                continue
            raise ValueError(
                f"{name} is a link, and Spec Kitty does not write through one. Nothing was changed. Replace the link with a plain "
                "copy of what it points to, then re-run `spec-kitty init` or `spec-kitty upgrade`"
            )
    return _agent_file_changes(prepared)


def _agent_file_changes(prepared: PreparedUpgradeRepairs) -> frozenset[tuple[str, Path]]:
    """Each ``(action, path)`` of the repair inside the project; the backup copies it keeps under ``.kittify/`` are not counted."""
    backups = prepared.root.path / ".kittify" / ".migration-backup"
    return frozenset(
        (effect.action, effect.destination)
        for effect in prepared.effects
        if effect.root.scope == "project" and "directory" not in (effect.before.kind, effect.after.kind) and not effect.destination.is_relative_to(backups)
    )


def _record_release(project_path: Path, report: ConvergenceReport) -> None:
    """Record this CLI's version, and say so. Last, so a run that could not finish does not record the release.

    Any save of the record drops the Python and platform details an earlier release put in it
    (#7907). Where nothing else changes only they are taken out, but not through a link.
    """
    from specify_cli.core.project_metadata import drop_machine_details, records_machine_details

    kittify_dir = project_path / ".kittify"
    machine_details = records_machine_details(kittify_dir)
    stamped = _record_cli_version(project_path, write=not report.dry_run)
    if stamped is not None:
        report.version_after = stamped[1]
        verb = "Would record" if report.dry_run else "Recorded"
        _changed(report, f"{verb} Spec Kitty {stamped[1]} in .kittify/metadata.yaml (was {stamped[0]}).")
    schema = _record_schema_version(project_path, write=not report.dry_run)
    if schema is not None:
        _changed(report, schema)
    if not machine_details:
        return
    what = "the Python version and platform of one person's computer"
    if stamped is None and schema is None:
        linked = kittify_dir.is_symlink() or (kittify_dir / "metadata.yaml").is_symlink()
        if linked or not drop_machine_details(kittify_dir, write=not report.dry_run):
            reason = "which is behind a link" if linked else "where they are not written the way Spec Kitty writes them"
            _warned(report, f"Kept {what} in .kittify/metadata.yaml, {reason}: nothing reads them, and you can delete them yourself.", kept=True)
            return
    _changed(report, f"{'Would remove' if report.dry_run else 'Removed'} {what} from .kittify/metadata.yaml: nothing reads them.")


_SURFACE_REFRESH_FAILED = "Generated skills and agent files could not be refreshed: "


def _refresh_generated_agent_surfaces(project_path: Path, report: ConvergenceReport) -> None:
    """Bring the generated skills and agent files of the configured agents to this release.

    A project an earlier release set up holds that release's skill text, skills since
    retired, none of the skills added since, and that release's ``AGENTS.md`` /
    ``.claude/CLAUDE.md`` block. This runs the repair of ``tool_surface.upgrade_repairs``
    with automatic consent: a file is replaced or removed only
    where its manifest proves Spec Kitty wrote the bytes on disk. A file the user edited
    is kept and named, whether Spec Kitty still ships it or not. It also refreshes the
    user-level copies (``~/.claude/commands``, ``~/.agents/skills``), as ``upgrade`` and
    a first ``init`` do.

    Optional plugin bundles (``dist/spec-kitty-plugins/``) are not staged: this repair
    selects none, as an unfiltered ``spec-kitty doctor tool-surfaces --fix`` does.

    A project that states it manages no agents through the CLI is left alone (#6493).
    A second run finds nothing to change and prints only the kept files.

    Raises:
        ValueError: the repair could not be prepared or was not applied in full.
        AgentConfigError: the agent configuration cannot be read.
    """
    from specify_cli.gitignore_manager import refresh_agent_block
    from specify_cli.runtime.doctor import kept_retired_command_files
    from specify_cli.session_presence.writers.markdown_rules import EDITED_ORIENTATION_REASON
    from specify_cli.skills.installer import RETIRED_EDITED_COPY_REASON, retired_edited_copy_warning
    from specify_cli.tool_surface.providers.command_skills import warning_message
    from specify_cli.tool_surface.repair import render_regenerated_surface_lines

    if no_cli_managed_agents(load_agent_config(project_path)):
        return
    prepared = _prepared_surface_repairs(project_path)
    done = _applied_surface_effects(prepared, dry_run=report.dry_run)
    not_done = {(effect.action, effect.destination) for effect in prepared.effects if effect.id not in done}
    in_project = (report.planned_files or _agent_file_changes(prepared)) - not_done
    if in_project:
        actions = Counter(action for action, _path in in_project)
        removed, added = actions["delete"], actions["create"]
        verb = "Would bring" if report.dry_run else "Brought"
        _changed(
            report,
            f"{verb} this project's generated skills and agent files to this release: {len(in_project) - added - removed} updated, "
            f"{added} added, {removed} removed (retired, or replaced under a new name).",
        )
    # A command skill is regenerated even when it was edited (#6155), so each one that
    # differed is named: the edit is not kept anywhere.
    regenerated = _regenerated_command_skills(prepared, done, project_path)
    for line in render_regenerated_surface_lines(regenerated):
        _warned(report, line)
    if _legacy_command_skills_retired(prepared):
        # The one line that tells a user their command names changed (#6475).
        _warned(report, _COMMAND_SKILL_RENAME_NOTICE)
    kept: list[str] = []
    for owner in prepared.owners:
        for disposition in owner.dispositions:
            if disposition.path is None:
                continue
            if disposition.reason == RETIRED_EDITED_COPY_REASON:
                kept.append(retired_edited_copy_warning(disposition.path))
            elif disposition.state == "consent_required":
                kept.append(
                    f"Kept {disposition.path}: you edited it, so it was not updated. To take this release's version, delete it and re-run `spec-kitty init`."
                )
            elif disposition.state == "preserve" and disposition.reason == EDITED_ORIENTATION_REASON:
                kept.append(
                    f"Kept {disposition.path} as you edited it: the text between Spec Kitty's markers is no longer what Spec Kitty wrote, "
                    "so it was not brought to this release. To take this release's block, delete the two marker lines and the text "
                    "between them, then re-run `spec-kitty init`."
                )
            elif (warning := warning_message(disposition)) is not None:
                kept.append(warning)
    kept.extend(
        f"Kept {path}: this release has no /spec-kitty.{command}, and Spec Kitty could not prove the file is the unedited one 3.2.7 wrote. "
        "Remove it when you no longer need it."
        for command, path in kept_retired_command_files(project_path)
    )
    for line in dict.fromkeys(kept):
        _warned(report, line, kept=True)
    if report.dry_run:
        return
    # Skill folders installed above are listed in the .gitignore agent-files block (#6474).
    warning = refresh_agent_block(project_path)
    if warning:
        _warned(report, warning)


def _prepared_surface_repairs(project_path: Path) -> PreparedUpgradeRepairs:
    """Prepare the repair of the generated skills and agent files, with automatic consent.

    Raises:
        ValueError: the command-skills manifest cannot be read. It says which skill files
            Spec Kitty wrote, so without it none is touched; the message names the file and the fix.
    """
    from specify_cli.skills.manifest_errors import ManifestError
    from specify_cli.tool_surface.operations import ApplyConsent
    from specify_cli.tool_surface.upgrade_repairs import prepare_upgrade_repairs

    try:
        return prepare_upgrade_repairs(project_path, consent=ApplyConsent(automatic=True))
    except ManifestError as exc:
        path = Path(str(exc.context.get("path", ".kittify/command-skills-manifest.json")))
        name = path.relative_to(project_path).as_posix() if path.is_relative_to(project_path) else str(path)
        raise ValueError(
            f"{_SURFACE_REFRESH_FAILED}{name} cannot be read ({exc.code}: {exc.context.get('detail', 'see the file')}). "
            f"No skill file was changed. Restore it from the project's history (`git checkout HEAD -- {name}`), "
            "then re-run `spec-kitty init` or `spec-kitty upgrade`"
        ) from exc


def _applied_surface_effects(prepared: PreparedUpgradeRepairs, *, dry_run: bool) -> set[str]:
    """Apply the prepared repair and return the ids of the effects that took place.

    On a dry run nothing is applied: the result is every effect the repair holds, which
    is what a real run would apply.

    Raises:
        ValueError: the repair is incomplete, blocked, or was not applied in full.
    """
    from specify_cli.tool_surface.upgrade_repairs import apply_upgrade_repairs, preflight_upgrade_repairs

    if dry_run:
        if not prepared.complete:
            blocking = [d.message for d in prepared.diagnostics if d.severity == "error"]
            raise ValueError(_SURFACE_REFRESH_FAILED + ("; ".join(blocking) or "the repair could not be assessed"))
        return {effect.id for effect in prepared.effects}
    with preflight_upgrade_repairs(prepared) as blocking_diagnostics:
        if blocking_diagnostics:
            raise ValueError(_SURFACE_REFRESH_FAILED + "; ".join(d.message for d in blocking_diagnostics))
        results = apply_upgrade_repairs(prepared)
    problems = [d.message for result in results for d in result.diagnostics if d.severity == "error"]
    problems += [f"{result.owner_key} was not applied ({result.outcome})" for result in results if result.outcome not in {"applied", "skipped"}]
    if problems:
        raise ValueError(_SURFACE_REFRESH_FAILED + "; ".join(dict.fromkeys(problems)))
    return {effect_id for result in results for effect_id in result.succeeded}


def _legacy_command_skills_retired(prepared: PreparedUpgradeRepairs) -> bool:
    """True when the repair retires a command skill under its old dotted name (removed, or kept as edited)."""
    from specify_cli.skills.command_installer import PreparedCommands

    return any(
        command.report_kind in {"legacy_removed", "legacy_kept"}
        for owner in prepared.owners
        if isinstance(owner.prepared, PreparedCommands)
        for command in owner.prepared.commands
    )


def _regenerated_command_skills(prepared: PreparedUpgradeRepairs, done: set[str], project_path: Path) -> list[str]:
    """The command skills this run rewrote although they differed from what was generated.

    The installer marks each such file ``regenerated`` (#6155). Paths inside the project
    are given relative to it, the user-level ones in full.
    """
    from specify_cli.skills.command_installer import PreparedCommands

    marked = {
        owner.root.path.joinpath(*command.path.split("/"))
        for owner in prepared.owners
        if isinstance(owner.prepared, PreparedCommands)
        for command in owner.prepared.commands
        if command.report_kind == "regenerated"
    }
    names: list[str] = []
    for effect in prepared.effects:
        if effect.id not in done or effect.destination not in marked:
            continue
        inside = effect.destination.is_relative_to(project_path)
        names.append(effect.destination.relative_to(project_path).as_posix() if inside else str(effect.destination))
    return list(dict.fromkeys(names))


def _record_cli_version(project_path: Path, *, write: bool = True) -> tuple[str, str] | None:
    """Record this CLI's version in ``metadata.yaml``; ``(before, after)`` when it changed, else ``None``.

    Only an existing, readable ``metadata.yaml`` is stamped (the floor check before
    this point refuses a project recorded below 3.2.7, and a project with no readable
    record is left as it is). Every other key of the file is kept.
    """
    from specify_cli import __version__
    from specify_cli.core.project_metadata import ProjectMetadata

    kittify_dir = project_path / ".kittify"
    metadata = ProjectMetadata.load(kittify_dir)
    if metadata is None or metadata.version == __version__:
        return None
    before = metadata.version
    if write:
        metadata.version = __version__
        metadata.last_upgraded_at = now_utc()
        metadata.save(kittify_dir)
    return before, __version__


def _record_schema_version(project_path: Path, *, write: bool = True) -> str | None:
    """Record the project schema this CLI supports where none, or no valid one, is recorded.

    The command gate refuses mutating commands in a project whose ``schema_version`` is
    absent, not a stamp, or below the supported one, and names ``spec-kitty upgrade`` as
    the way out; this is the write that makes that true. A valid stamp is never lowered
    (a project too new for this CLI is refused before this point). Returns the line that says what was recorded, else ``None``.
    """
    from specify_cli.core.project_metadata import ProjectMetadata
    from specify_cli.migration.schema_version import REQUIRED_SCHEMA_VERSION, get_project_schema_version, pending_schema_stamp_change

    kittify_dir = project_path / ".kittify"
    if REQUIRED_SCHEMA_VERSION is None:
        return None
    pending = pending_schema_stamp_change(project_path)
    recorded = get_project_schema_version(project_path)
    below = pending is None and isinstance(recorded, int) and recorded < REQUIRED_SCHEMA_VERSION
    if pending is None and not below:
        return None
    metadata = ProjectMetadata.load(kittify_dir)
    if metadata is None:
        return None
    if write:
        metadata.schema_version = REQUIRED_SCHEMA_VERSION
        metadata.save(kittify_dir)
        _stamp_schema_metadata(kittify_dir)
    if pending is not None:
        return pending.applied_line() if write else pending.preview_line()
    verb = "Recorded" if write else "Would record"
    return f"{verb} project schema {REQUIRED_SCHEMA_VERSION} in .kittify/metadata.yaml (was {recorded})."


def _say_earlier_release_missions(project_path: Path, report: ConvergenceReport) -> None:
    """Say once, in one notice, how many Missions an earlier release created and what becomes of them.

    Only on the run that brings the project across to recorded-definition-only execution
    (``crosses_into_recorded_definitions`` of the version recorded before the run), so
    not again once this release is recorded. It names no Mission and says nothing about
    which are finished: no status file of an earlier release is read (Operator ruling,
    30 December 2026). A dry run prints the same sentence, because it states a fact about
    the project and no change. A project with no such Mission prints nothing.
    """
    from specify_cli.core.incumbent_notice import crosses_into_recorded_definitions
    from specify_cli.missions.unfinished import earlier_release_mission_count

    if not crosses_into_recorded_definitions(report.version_before):
        return
    try:
        count = earlier_release_mission_count(project_path)
    except OSError as exc:
        _warned(report, f"Could not count this project's Missions from an earlier release: {exc}")
        return
    if not count:
        return
    report.earlier_release_missions = count
    these = "1 Mission comes" if count == 1 else f"{count} Missions come"
    _warned(
        report,
        f"{these} from an earlier Spec Kitty release. This release keeps them as an archive and does not continue them: "
        "finish any that are still open with Spec Kitty 3.2.7, or start them again here. Nothing was changed in them.",
    )


#: Merge-driver lines an earlier release wrote that map a driver onto a pattern it is no
#: longer registered for. Stable 3.2.6 and 3.2.7 wrote the ``issue-matrix.md`` line; the
#: driver merges ``issue-matrix.json`` only, and the merge attribute guard refuses a judged
#: merge of a path under an unregistered pattern (#7217). Matched as a whole line, so a
#: line the team wrote differently is never touched.
_RETIRED_GITATTRIBUTES_ENTRIES: frozenset[str] = frozenset(
    {
        "kitty-specs/**/issue-matrix.md merge=spec-kitty-issue-matrix",
        # Status and decisions live in the Mission's ledger; their old logs have no merge driver.
        "kitty-specs/**/status.events.jsonl merge=spec-kitty-event-log",
        "kitty-specs/**/decisions.events.jsonl merge=spec-kitty-event-log",
        "kitty-specs/**/mission-events.jsonl merge=spec-kitty-mission-events",
        "kitty-specs/**/mission-events.jsonl linguist-generated=true",
    }
)


def _ensure_merge_attributes(project_path: Path, *, write: bool = True) -> bool:
    """Bring ``.gitattributes`` to the lines Spec Kitty writes: add the missing ones, drop the retired ones.

    Returns whether the file differs from those lines; with ``write=False`` nothing is written.
    """
    attributes_path = project_path / ".gitattributes"
    lines: list[str] = []
    if attributes_path.exists():
        lines = attributes_path.read_text(encoding="utf-8").splitlines()
    # The merge-driver lines come from the one driver registry, the one the clone-local
    # settings are installed from, so a second run adds none (#6416).
    from specify_cli.lanes.consolidation import merge_driver_attribute_lines

    required_entries = (*merge_driver_attribute_lines(), *_GITHUB_DIFF_GITATTRIBUTES_ENTRIES)
    missing = [entry for entry in required_entries if entry not in lines]
    kept = [line for line in lines if line.strip() not in _RETIRED_GITATTRIBUTES_ENTRIES]
    if not missing and len(kept) == len(lines):
        return False

    if write:
        lines = [*kept, *missing]
        attributes_path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return True


def _stamp_schema_metadata(kittify_dir: Path) -> bool:
    """Stamp ``schema_version`` and ``schema_capabilities`` into ``metadata.yaml``.

    Behavior (issue #840):

    - If ``metadata.yaml`` does not exist, create a minimal file containing
      both fields under the ``spec_kitty`` mapping.
    - If the file exists and lacks ``spec_kitty.schema_version``, insert it.
    - If the file exists and lacks ``spec_kitty.schema_capabilities``, insert it.
    - **Never** overwrite an existing ``schema_version`` or any existing key
      inside an existing ``schema_capabilities`` mapping. Operator-authored
      keys (top-level or nested) are preserved byte-identical via
      ``ruamel.yaml`` round-trip mode.
    - If both fields are already present, the file is not rewritten and this
      function returns ``False`` (idempotency guard).

    Args:
        kittify_dir: Path to the project's ``.kittify`` directory.

    Returns:
        ``True`` if the file was created or modified, ``False`` if it was
        left untouched.
    """
    from specify_cli.migration.schema_version import (
        CURRENT_SCHEMA_CAPABILITIES,
        CURRENT_SCHEMA_VERSION,
    )

    metadata_path = kittify_dir / "metadata.yaml"

    yaml_rt = YAML()
    yaml_rt.preserve_quotes = True
    yaml_rt.width = 4096

    # Case 1: file does not exist — create a minimal stamped document.
    if not metadata_path.exists():
        kittify_dir.mkdir(parents=True, exist_ok=True)
        from ruamel.yaml.comments import CommentedMap

        data: CommentedMap = CommentedMap()
        spec_kitty_map: CommentedMap = CommentedMap()
        spec_kitty_map["schema_version"] = CURRENT_SCHEMA_VERSION
        caps_map: CommentedMap = CommentedMap()
        for cap, enabled in CURRENT_SCHEMA_CAPABILITIES.items():
            caps_map[cap] = enabled
        spec_kitty_map["schema_capabilities"] = caps_map
        data["spec_kitty"] = spec_kitty_map
        with metadata_path.open("w", encoding="utf-8") as fh:
            yaml_rt.dump(data, fh)
        return True

    # Case 2: file exists — round-trip parse, additive merge.
    with metadata_path.open("r", encoding="utf-8") as fh:
        data = yaml_rt.load(fh)

    # If the file is empty or holds something that isn't a mapping, treat it
    # as empty for the purpose of stamping (we still preserve nothing-to-keep).
    if data is None:
        from ruamel.yaml.comments import CommentedMap

        data = CommentedMap()

    if not isinstance(data, dict):
        # Operator authored a non-mapping document. Refuse to mutate it; the
        # additive stamp only makes sense on mappings.
        return False

    spec_kitty_node = data.get("spec_kitty")
    if not isinstance(spec_kitty_node, dict):
        from ruamel.yaml.comments import CommentedMap

        spec_kitty_node = CommentedMap()
        # Insert spec_kitty at the top to keep the schema header visible.
        data.insert(0, "spec_kitty", spec_kitty_node)

    changed = False

    # schema_version: insert only if missing; never overwrite.
    if "schema_version" not in spec_kitty_node:
        # Insert at position 0 of the spec_kitty map for visibility.
        spec_kitty_node.insert(0, "schema_version", CURRENT_SCHEMA_VERSION)
        changed = True

    # schema_capabilities: insert the canonical map only if entirely missing.
    # If a map already exists, do NOT merge into it — the operator owns it.
    if "schema_capabilities" not in spec_kitty_node:
        from ruamel.yaml.comments import CommentedMap

        caps_map = CommentedMap()
        for cap, enabled in CURRENT_SCHEMA_CAPABILITIES.items():
            caps_map[cap] = enabled
        spec_kitty_node["schema_capabilities"] = caps_map
        changed = True

    if not changed:
        # Idempotency: nothing missing — leave the file untouched.
        return False

    with metadata_path.open("w", encoding="utf-8") as fh:
        yaml_rt.dump(data, fh)
    return True


def _get_package_templates_root() -> Path | None:
    """Return Core's scaffold templates directory (read-only), or ``None`` when absent.

    Core's own scaffold templates (``claudeignore-template``, ...)
    ship in :mod:`specify_cli.assets` (FR-018).
    """
    root = templates_root()
    return root if root.is_dir() else None


# =============================================================================
# VCS Detection and Configuration
# =============================================================================


class VCSNotFoundError(Exception):
    """Raised when no VCS tools are available."""

    pass


def _is_non_interactive_mode(flag: bool) -> bool:
    # The explicit ``--non-interactive`` flag forces non-interactive; otherwise
    # defer to the single non-interactive authority. Routing through
    # ``is_interactive`` adds the ``SPEC_KITTY_FORCE_INTERACTIVE`` escape hatch
    # the old local matrix omitted (#2912).
    return flag or not is_interactive()


def _primary_next_step_agent(selected_agents: list[str]) -> str:
    """Choose the selected harness whose command syntax should drive init UX."""
    for agent in selected_agents:
        if agent in _COMMAND_SKILL_AGENTS:
            return agent
    return selected_agents[0]


def _agent_command_token(agent_key: str, command: str) -> str:
    """Render the command token visible inside the selected harness (naming authority, #6475)."""
    token: str = skill_invocation_token(agent_key, command, is_skill_agent=agent_key in _COMMAND_SKILL_AGENTS)
    return token


def _print_skill_agent_panel(title: str, setup_lines: list[str], launch: tuple[str, str], invoke_hint: str, agent_key: str) -> None:
    """Print one skill agent's "Next Steps" panel: install (step 1), launch, first workflow.

    The first-workflow token comes from the naming authority (#6475).
    """
    assert _console is not None
    lines = [
        *setup_lines,
        f"2. Launch {launch[0]} in this project:",
        f"     [cyan]{launch[1]}[/cyan]",
        f"3. {invoke_hint}:",
        f"     [cyan]{_agent_command_token(agent_key, 'specify')} <describe what you want to build>[/cyan]",
    ]
    _console.print()
    _console.print(Panel("\n".join(lines), title=title, border_style="cyan", padding=(1, 2)))


def _workflow_lines_for_agent(agent_key: str) -> tuple[str, list[str]]:
    """Return next-step heading and installed workflow commands for a harness."""
    if agent_key in _COMMAND_SKILL_AGENTS:
        heading = "Build with command skills:"
        commands = [
            ("specify", "write the spec"),
            ("plan", "write the plan"),
            ("tasks", "create work packages"),
        ]
    else:
        heading = "Build with slash commands:"
        commands = [
            ("specify", "write the spec"),
            ("plan", "write the plan"),
            ("tasks", "create work packages"),
        ]

    return heading, [f"[cyan]{_agent_command_token(agent_key, command)}[/] ({description})" for command, description in commands]


def _detect_default_vcs() -> VCSBackend:
    """Detect the default VCS based on tool availability.

    Returns VCSBackend.GIT if git is available.
    Raises VCSNotFoundError if git is not available.

    Note: Only git is supported.
    """
    if is_git_available():
        return VCSBackend.GIT
    else:
        raise VCSNotFoundError("git is not available. Please install git.")


def _is_inside_git_work_tree(target: Path) -> bool:
    """Return True when ``target`` is inside a git work tree.

    The caller MUST already have verified ``is_git_available()`` is True;
    this helper assumes the ``git`` binary is on ``PATH`` and only answers
    the work-tree question. If the binary is missing the subprocess call
    will raise ``FileNotFoundError``, which we treat as "not in a work
    tree" so the caller's existing ``git not detected`` branch keeps
    ownership of the binary-missing message (no double-print).

    The target directory must already exist before this is called; if it
    doesn't, ``cwd=`` will raise and we again return False.
    """
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--is-inside-work-tree"],
            cwd=str(target),
            check=False,
            capture_output=True,
            text=True,
        )
    except OSError:
        return False
    return result.returncode == 0 and result.stdout.strip() == "true"


def _display_vcs_info(_detected_vcs: VCSBackend, console: Console) -> None:
    """Display informational message about VCS selection.

    Args:
        detected_vcs: The detected/selected VCS backend (always GIT)
        console: Rich console for output
    """
    console.print("[green]✓ git detected[/green] - will be used for version control")


_INIT_COMMIT_MESSAGE = "chore: initialize spec-kitty project"

#: The repository has no commit yet and git has no author/committer identity, so init
#: wrote its files but skipped the root commit: a named note, exit 0 (#7612, operator ruling).
INIT_GIT_IDENTITY_MISSING = "INIT_GIT_IDENTITY_MISSING"
#: git refused init's root commit on an unborn branch (typically a rejecting hook) (#7612).
INIT_ROOT_COMMIT_FAILED = "INIT_ROOT_COMMIT_FAILED"
#: init's root commit landed, but a pre-commit hook staged paths init did not write into it (#7612).
INIT_ROOT_COMMIT_EXTRA_PATHS = "INIT_ROOT_COMMIT_EXTRA_PATHS"
#: init's root commit landed, but the operator's staging could not be restored afterwards (#7612).
INIT_ROOT_COMMIT_RECOVERY_FAILED = "INIT_ROOT_COMMIT_RECOVERY_FAILED"


def _git_identity_problem(project_path: Path) -> str | None:
    """git's own complaint when it has no usable author or committer identity, else ``None``.

    ``git var`` resolves identity with the same strict rules ``git commit`` uses, so
    it answers "would a commit here be refused for want of a name or email?" without
    writing anything.
    """
    for ident in ("GIT_AUTHOR_IDENT", "GIT_COMMITTER_IDENT"):
        try:
            result = subprocess.run(["git", "var", ident], cwd=str(project_path), check=False, capture_output=True, text=True, encoding="utf-8", errors="replace")
        except OSError as exc:
            return str(exc)
        if result.returncode != 0:
            # git prints a multi-line how-to before the one-line reason; keep the reason.
            lines = [line.strip() for line in (result.stderr or result.stdout).splitlines() if line.strip()]
            return lines[-1] if lines else f"git var {ident} failed"
    return None


def _note_root_commit_skipped_for_identity(project_path: Path, baseline: set[str], problem: str) -> None:
    """Skip the root commit when git has no identity, and say so with a named note (#7612).

    Operator ruling: this is not a refusal. init has written its files, exits 0 and
    leaves the commit to the operator, as before #7612; only the reason is now named.
    """
    assert _console is not None
    written = _init_written_paths_summary(project_path, baseline)
    _console.print(
        f"[yellow]Note ({INIT_GIT_IDENTITY_MISSING}):[/yellow] this repository has no commits yet, and git has no "
        "author identity to record init's first commit with, so init did not commit its files.\n"
        f"git said: {escape(problem)}\n"
        f"Files init wrote: {escape(written) if written else '(none found)'}\n"
        'Remedy: set an identity (`git config user.name "Your Name"` and `git config user.email you@example.com`), '
        f"then commit exactly the files init wrote as your first commit (`git status` lists them; for example "
        f"`{_INIT_COMMIT_MESSAGE}`) before running other spec-kitty commands."
    )


def _capture_init_commit_baseline(project_path: Path, *, enabled: bool) -> set[str] | None:
    """The pre-write git baseline for init's own commit, or ``None`` when init will not commit (#7555).

    init commits only when ``project_path`` is itself the top of a git repository
    (it holds ``.git``): it never runs ``git init``, and a project created inside
    a larger repository is left for that repository's owner to commit. The
    baseline is the upgrade committer's (``git.baseline_commit``): every path
    already dirty or ignored before init's first write stays out of the commit.
    When the git status cannot be read, nothing will be committed, and init says so.
    """
    if not enabled or not (project_path / ".git").exists():
        return None
    from specify_cli.git.baseline_commit import capture_upgrade_baseline

    # Explicit annotation: under ``follow_imports = "skip"`` the cross-module return reads as Any.
    baseline: set[str] | None = capture_upgrade_baseline(project_path)
    if baseline is None and _console is not None:
        _console.print("[yellow]Note:[/yellow] could not read the git status before init, so init will not commit its files; review and commit them yourself.")
    return baseline


def _init_commit_warning(warning: str) -> str:
    """The upgrade committer's no-commit reason, worded for init (#7555 review)."""
    from specify_cli.git import baseline_commit as autocommit

    reasons = {
        autocommit.UPGRADE_COMMIT_SKIP_WARNING: "could not commit the files init wrote; review them and commit them yourself.",
        autocommit.DETACHED_HEAD_WARNING: "the checkout is on a detached HEAD, so init did not commit its files; review them and commit them yourself.",
        autocommit.BRANCH_DETECTION_FAILED_WARNING: (
            "could not determine the current branch, so init did not commit its files; review them and commit them yourself."
        ),
        autocommit.METADATA_DIRTY_AT_BASELINE_WARNING: (
            ".kittify/metadata.yaml had uncommitted changes before init, so its new content was left uncommitted; commit it yourself."
        ),
    }
    return reasons.get(warning, warning)


def _render_init_recovery_failed(exc: SafeCommitRecoveryFailed) -> str:
    """Say plainly whether init's commit landed and where any stashed staging went (#4888 shape)."""
    landed = f"Commit {exc.commit_sha} did land." if exc.commit_sha else "No commit landed."
    stash = (
        f" Your staged changes were stashed at {exc.orphan_stash_ref!r}; restore them with `git stash pop --index {exc.orphan_stash_ref}`."
        if exc.orphan_stash_ref
        else ""
    )
    return f"committing the files init wrote could not restore your staging: {exc}. {landed}{stash}"


def _commit_init_writes(project_path: Path, baseline: set[str] | None) -> None:
    """Commit what init wrote in one commit, through the upgrade committer (#7555).

    The commit set is the git diff against ``baseline``, never a file list, so an
    operator's pre-existing edit or staged change is never swept in (#5905). The
    committer holds the one sanctioned capability for project-scaffold bookkeeping,
    so a protected branch is handled exactly as ``spec-kitty upgrade`` handles it.
    A commit that cannot be made is reported, never fatal: the files are already on disk.
    """
    if baseline is None:
        return
    from specify_cli import __version__
    from specify_cli.core.git_ops import has_unborn_head
    from specify_cli.git.commit_helpers import SafeCommitError, SafeCommitRecoveryFailed
    from specify_cli.git.baseline_commit import commit_touched_checkout

    assert _console is not None
    root_commit = has_unborn_head(project_path)
    if root_commit:
        identity_problem = _git_identity_problem(project_path)
        if identity_problem is not None:
            _note_root_commit_skipped_for_identity(project_path, baseline, identity_problem)
            return
        # #7612: on an unborn branch init's commit is the repository's root commit.
        committed, paths, warning = _commit_init_root(project_path, baseline)
        _report_init_commit(committed, paths, warning, baseline)
        return
    try:
        committed, paths, warning = commit_touched_checkout(project_path, baseline, __version__, __version__, message=_INIT_COMMIT_MESSAGE)
    except SafeCommitRecoveryFailed as exc:
        _console.print(f"[yellow]Note:[/yellow] {escape(_render_init_recovery_failed(exc))}")
        return
    except SafeCommitError as exc:
        _console.print(f"[yellow]Note:[/yellow] {escape(f'Could not commit the files init wrote: {exc}')}")
        return
    _report_init_commit(committed, paths, warning, baseline)


def _report_init_commit(committed: bool, paths: list[str], warning: str | None, baseline: set[str]) -> None:
    """Print the outcome of init's commit (#7555)."""
    assert _console is not None
    if committed:
        _console.print(f"[green]Committed {len(paths)} spec-kitty project files[/green] [dim](`{_INIT_COMMIT_MESSAGE}`; pass --no-commit to skip)[/dim]")
        if baseline:
            _console.print(f"[dim]{len(baseline)} path(s) that already had uncommitted changes before init were left out of that commit.[/dim]")
    if warning:
        _console.print(f"[yellow]Note:[/yellow] {escape(_init_commit_warning(warning))}")


def _commit_init_root(project_path: Path, baseline: set[str]) -> tuple[bool, list[str], str | None]:
    """Make the root commit of init's writes on an unborn branch (#7612).

    Every failure is named: a commit that did not land exits 1 with
    ``INIT_ROOT_COMMIT_FAILED`` whatever raised it (a rejecting hook, a failed
    staging restore, an unexpected error), and a commit that landed carrying paths
    a hook staged is reported as such (squad review of #7708).
    """
    from specify_cli import __version__
    from specify_cli.git.commit_helpers import SafeCommitRecoveryFailed, SafeCommitUnrequestedPaths
    from specify_cli.git.baseline_commit import commit_touched_checkout

    assert _console is not None
    try:
        return commit_touched_checkout(
            project_path,
            baseline,
            __version__,
            __version__,
            message=_INIT_COMMIT_MESSAGE,
            allow_root_commit=True,
            raise_commit_failure=True,
        )
    except SafeCommitUnrequestedPaths as exc:
        extra = ", ".join(exc.extra_paths)
        _console.print(
            f"[yellow]Note ({INIT_ROOT_COMMIT_EXTRA_PATHS}):[/yellow] init made this repository's first commit ({exc.commit_sha}), "
            f"but a pre-commit hook also staged path(s) init did not write, and they are in that commit: {escape(extra)}. "
            "If they do not belong there, remove them from the index (`git rm --cached <path>`) and record that in your next commit."
        )
        return False, [], None
    except SafeCommitRecoveryFailed as exc:
        if exc.commit_sha:
            _console.print(
                f"[yellow]Note ({INIT_ROOT_COMMIT_RECOVERY_FAILED}):[/yellow] init made this repository's first commit, "
                f"{escape(_render_init_recovery_failed(exc))} Check `git status` and re-stage anything missing before your next commit."
            )
            return False, [], None
        _refuse_failed_root_commit(project_path, baseline, str(exc))
    except Exception as exc:
        # Every root-commit failure is rendered as INIT_ROOT_COMMIT_FAILED, never a traceback.
        _refuse_failed_root_commit(project_path, baseline, str(exc))


def _init_written_paths_summary(project_path: Path, baseline: set[str]) -> str:
    """init's uncommitted files grouped by top-level entry, e.g. ``.kittify/ (12 files), .gitignore``."""
    from specify_cli.git.baseline_commit import prepare_upgrade_commit_files

    groups: dict[str, int] = {}
    for path in prepare_upgrade_commit_files(project_path, baseline):
        parts = path.as_posix().split("/")
        key = f"{parts[0]}/" if len(parts) > 1 else parts[0]
        groups[key] = groups.get(key, 0) + 1
    return ", ".join(f"{key} ({count} {'file' if count == 1 else 'files'})" if key.endswith("/") else key for key, count in sorted(groups.items()))


def _refuse_failed_root_commit(project_path: Path, baseline: set[str], detail: str) -> NoReturn:
    """git refused init's root commit (#7612): name the reason and the way out, exit 1.

    The files are already on disk and nothing was committed. Without a first commit
    the branch does not exist yet, so later spec-kitty commands cannot work; that is
    why this is a refusal rather than the non-fatal note of a failed commit on an
    existing branch.
    """
    assert _console is not None
    written = _init_written_paths_summary(project_path, baseline)
    _console.print(
        f"[red]Error ({INIT_ROOT_COMMIT_FAILED}):[/red] this repository has no commits yet and git refused the first commit "
        f"init made for its files (`{_INIT_COMMIT_MESSAGE}`). Nothing was committed; the files are on disk.\n"
        f"git said: {escape(detail)}\n"
        f"Files init wrote: {escape(written) if written else '(none found)'}\n"
        "Remedy: fix what refused the commit (for example a pre-commit or commit-msg hook, or branch protection), then "
        "commit exactly the files init wrote as your first commit (`git status` lists them) before running other "
        "spec-kitty commands."
    )
    raise typer.Exit(1)


def _save_vcs_config(config_path: Path, _detected_vcs: VCSBackend) -> None:
    """Save VCS preference to config.yaml.

    Args:
        config_path: Path to .kittify directory
        detected_vcs: The detected/selected VCS backend (always GIT)
    """
    config_file = config_path / "config.yaml"

    yaml = YAML()
    yaml.preserve_quotes = True

    # Load existing config or create new
    if config_file.exists():
        with open(config_file) as f:
            config = yaml.load(f) or {}
    else:
        config = {}
        config_path.mkdir(parents=True, exist_ok=True)

    # Add/update vcs section (git only)
    config["vcs"] = {
        "type": "git",
    }

    # Write back
    with open(config_file, "w") as f:
        yaml.dump(config, f)


_SUPPLY_COMMAND = "spec-kitty mission-type add <path>"


def _check_requested_mission_types(mission_types: list[Path] | None, *, initialized: bool, project_path: Path) -> None:
    """Refuse, before init writes anything, ``--mission-type`` sources that would not be supplied (FR-004).

    On an initialized project init does not re-run, so the operator is pointed at
    ``mission-type add`` instead of having the request ignored. In a project governed
    through Charter a local definition is refused (``MISSION_DEFINITION_GOVERNED``,
    Afterimage R2): Charter supplies them, so the operator is pointed at registering the
    pack and putting the type in force.
    """
    if not mission_types:
        return
    assert _console is not None
    from specify_cli.core.governance_provider import local_definition_refusal

    governed = local_definition_refusal(project_path, "spec-kitty init --mission-type")
    if governed is not None:
        _console.print(f"[red]Refused ({governed.error_code}):[/red] {escape(str(governed))}")
        raise typer.Exit(1)
    if initialized:
        _console.print(f"[red]Refused:[/red] this project is already initialized; supply a Mission Type with [cyan]{_SUPPLY_COMMAND}[/cyan]. Nothing was written.")
        raise typer.Exit(1)
    try:
        check_supply([path.expanduser() for path in mission_types])
    except MissionDefinitionError as exc:
        _console.print(f"[red]Refused ({exc.error_code}):[/red] {escape(str(exc))}")
        raise typer.Exit(1) from exc


def _supply_requested_mission_types(project_path: Path, mission_types: list[Path] | None, *, trust_assets: bool = False) -> tuple[str, ...]:
    """Place the ``--mission-type`` definitions into ``.kittify/mission-types/``; return the supplied ids.

    With ``trust_assets`` each is supplied with an execution grant for its pack at the revision supplied (FR-007).
    """
    if not mission_types:
        return ()
    assert _console is not None
    from specify_cli.core.execution_grants import supply_record
    from specify_cli.core.local_operator import local_actor

    try:
        record = supply_record(trust_assets=trust_assets, actor=local_actor())
        placed = supply_definitions(project_path, [path.expanduser() for path in mission_types], record=record)
    except MissionDefinitionError as exc:
        _console.print(f"[red]Mission Types not supplied ({exc.error_code}):[/red] {escape(str(exc))}")
        _console.print(f"Supply them with [cyan]{_SUPPLY_COMMAND}[/cyan].")
        raise typer.Exit(1) from exc
    for definition in placed:
        _console.print(f"Supplied Mission Type [cyan]{escape(definition.id)}[/cyan] – {escape(definition.title)} (.kittify/mission-types/{definition.id}/)")
        for line in notice_lines(definition):
            _console.print(f"[yellow]{escape(line)}[/yellow]")
    return tuple(definition.id for definition in placed)


def _mission_type_step(supplied: tuple[str, ...]) -> str:
    """The Next Steps line about Mission Types: what was supplied, or how to supply one (no default exists)."""
    if supplied:
        return f"Mission Types supplied: [cyan]{', '.join(supplied)}[/cyan] (.kittify/mission-types/)"
    return f"[yellow]Required before creating a Mission:[/yellow] supply a Mission Type with [cyan]{_SUPPLY_COMMAND}[/cyan] (none is defined by default)"


def init(  # noqa: C901
    project_name: str | None = typer.Argument(
        None,
        help="Name for your new project directory (omit to initialize current directory)",
    ),
    ai_assistant: str | None = typer.Option(None, "--ai", help="Comma-separated AI assistants (claude,codex,gemini,...)", rich_help_panel="Selection"),
    non_interactive: bool = typer.Option(False, "--non-interactive", "--yes", help="Run without interactive prompts (suitable for CI/CD)"),
    no_commit: bool = typer.Option(
        False,
        "--no-commit",
        help="Do not commit the files init writes (by default, inside a git repository init commits them in one commit)",
    ),
    mission_types: list[Path] | None = typer.Option(
        None,
        "--mission-type",
        help="A Mission Type definition to supply: a mission-type directory or a .tar.gz / .zip archive of them. Repeatable. None is supplied by default.",
        rich_help_panel="Selection",
    ),
    trust_assets: bool = typer.Option(
        False,
        "--trust-assets",
        help=(
            "Grant the --mission-type packs' assets execution in this project, at the revisions supplied. "
            "Without it, their asset guards refuse moves as unauthorised."
        ),
        rich_help_panel="Selection",
    ),
) -> None:
    """Initialize a new Spec Kitty project."""
    # Use the injected dependencies
    assert _console is not None
    assert _show_banner is not None
    assert _ensure_executable_scripts is not None

    _show_banner()
    non_interactive = _is_non_interactive_mode(non_interactive)

    # Handle '.' as shorthand for current directory
    if project_name == ".":
        project_name = None

    # Default behavior: no positional argument initializes in the current directory.
    here = project_name is None

    if here:
        try:
            project_path = Path.cwd()
            project_name = project_path.name
        except (OSError, FileNotFoundError) as e:
            _console.print("[red]Error:[/red] Cannot access current directory")
            _console.print(f"[dim]{e}[/dim]")
            _console.print("[yellow]Hint:[/yellow] Your current directory may have been deleted or is no longer accessible")
            raise typer.Exit(1) from e
    else:
        assert project_name is not None
        project_path = Path(project_name).resolve()
        if project_path.exists():
            error_panel = Panel(
                f"Directory '[cyan]{project_name}[/cyan]' already exists\nPlease choose a different project name or remove the existing directory.",
                title="[red]Directory Conflict[/red]",
                border_style="red",
                padding=(1, 2),
            )
            _console.print()
            _console.print(error_panel)
            raise typer.Exit(1)

    selected_agents_from_option: list[str] | None = None
    if ai_assistant:
        raw_agents = [part.strip().lower() for part in ai_assistant.replace(";", ",").split(",") if part.strip()]
        if not raw_agents:
            _console.print("[red]Error:[/red] --ai flag did not contain any valid agent identifiers")
            raise typer.Exit(1)
        selected_agents_from_option = []
        seen_agents: set[str] = set()
        invalid_agents: list[str] = []
        for key in raw_agents:
            if key not in AI_CHOICES:
                invalid_agents.append(key)
                continue
            if key not in seen_agents:
                selected_agents_from_option.append(key)
                seen_agents.add(key)
        if invalid_agents:
            _console.print(f"[red]Error:[/red] Invalid AI assistant(s): {', '.join(invalid_agents)}. Choose from: {', '.join(AI_CHOICES.keys())}")
            raise typer.Exit(1)

    # #8132 operator ruling 2026-12-13: an existing project whose recorded version is
    # below the upgrade floor, or is not a version at all, is refused before anything is
    # written. Re-running init there used to stamp this release's version, which let the
    # project pass the floor without the transformations this release no longer ships.
    # metadata.yaml that records NO usable spec_kitty.version is refused as
    # `spec-kitty upgrade` refuses it. Not closed: a .kittify/ with no metadata.yaml at all
    # (the FR-007 case) is not refused here; `spec-kitty upgrade` refuses it.
    _refuse_ineligible_project(project_path)
    _refuse_lost_project_config(project_path)
    _check_requested_mission_types(mission_types, initialized=(project_path / ".kittify" / "config.yaml").exists(), project_path=project_path)

    # T004 — Idempotency check: exit 0 cleanly if already initialized.
    # This prevents silent re-init and makes CI-driven init safe to re-run.
    # #4425: a re-run also verifies the requested agents' managed surfaces —
    # command-skill gaps are diagnosed (exit 1 with the recovery command),
    # NATIVE-root gaps are restored additively through the canonical installer.
    _config_yaml = project_path / ".kittify" / "config.yaml"
    if _config_yaml.exists():
        try:
            report = converge_existing_project(project_path, ai_assistant=ai_assistant, requested_agents=selected_agents_from_option)
        except (OSError, ValueError, AgentConfigError) as exc:
            _console.print(f"[red]Initialization incomplete:[/red] {exc}")
            raise typer.Exit(1) from exc
        if report.resumed:
            raise typer.Exit(0)
        _console.print(
            Panel(
                _already_initialized_message(report.stated_empty, selected_agents_from_option),
                title="[yellow]Already Initialized[/yellow]",
                border_style="yellow",
                padding=(1, 2),
            )
        )
        raise typer.Exit(0)

    try:
        for git_file in (".gitignore", ".gitattributes"):
            _refuse_linked_file(project_path, git_file)
    except ValueError as exc:
        _console.print(f"[red]Error:[/red] {escape(str(exc))}", soft_wrap=True)
        raise typer.Exit(1) from exc

    # FR-007: config.yaml alone is a correlated sentinel, not the cause --
    # a .kittify/ that is missing only config.yaml (deleted to reset
    # configuration, a prior init that failed mid-copy, or a legacy layout)
    # still carries operator-authored missions/memory and must not be
    # treated as blank. Operator decision (governed DM 01M2ZQ1G...):
    # back-up-then-proceed, not refuse -- there is nothing to "resume" from
    # without config.yaml, so this surfaces the finding and falls through to
    # the full scaffold below, which is now backup-safe at every destructive
    # site (T013/T014, #4759).
    if _has_operator_authored_content(project_path):
        _console.print(
            "[yellow]Existing operator-authored .kittify/ content found (missions/ or "
            "memory/) without config.yaml.[/yellow]\n"
            "[dim]Rebuilding scaffolding; existing content will be preserved in a "
            "timestamped .kittify/.backup-<ts>/ directory.[/dim]"
        )

    current_dir = Path.cwd()

    setup_lines = [
        "[cyan]Specify Project Setup[/cyan]",
        "",
        f"{'Project':<15} [green]{project_path.name}[/green]",
        f"{'Working Path':<15} [dim]{current_dir}[/dim]",
    ]

    # Add target path only if different from working dir
    if not here:
        setup_lines.append(f"{'Target Path':<15} [dim]{project_path}[/dim]")

    _console.print(Panel("\n".join(setup_lines), border_style="cyan", padding=(1, 2)))

    # Detect VCS (git only, jj support removed)
    selected_vcs: VCSBackend | None = None
    try:
        selected_vcs = _detect_default_vcs()
        _console.print()
        _display_vcs_info(selected_vcs, _console)
        _console.print()
        # FR-005 (#636): When the git binary IS available but the target
        # directory is not inside a git work tree, surface one actionable
        # info line. We probe the target if it exists, else its parent —
        # the question is "will the scaffold land inside a repo?".
        # The scaffold itself still completes (canonical invariant
        # 01KQ84P1AJ8H3FPJN9J5C12CBY: non-git init is allowed; silent
        # non-git init is not).
        probe_dir = project_path if project_path.exists() else project_path.parent
        if not _is_inside_git_work_tree(probe_dir):
            _console.print(
                "[yellow]Target is not a git repository.[/yellow] "
                "After init, run `git init` in the target before using "
                "`spec-kitty agent`, `dispatch`, `next`, or `implement` commands."
            )
    except VCSNotFoundError:
        # git not available - not an error, just informational
        selected_vcs = None
        _console.print("[yellow]ℹ git not detected[/yellow] - install git for version control")

    if ai_assistant:
        assert selected_agents_from_option is not None
        selected_agents = selected_agents_from_option
    else:
        if non_interactive:
            _console.print("[red]Error:[/red] --ai is required in non-interactive mode")
            raise typer.Exit(1)
        selected_agents = multi_select_with_arrows(
            AI_CHOICES,
            "Choose your AI assistant(s):",
            default_keys=["copilot"],
        )

    if not selected_agents:
        _console.print("[red]Error:[/red] No AI assistants selected")
        raise typer.Exit(1)

    # Build agent config to save later
    agent_config = AgentConfig(
        available=selected_agents,
        auto_commit=True,
    )

    template_mode = "package"
    local_repo = get_local_repo_root()
    if local_repo is not None:
        template_mode = "local"

    ai_display = ", ".join(AI_CHOICES[key] for key in selected_agents)
    _console.print(f"[cyan]Selected AI assistant(s):[/cyan] {ai_display}")

    # Download and set up project
    # New tree-based progress (no emojis); include earlier substeps
    tracker = StepTracker("Initialize Specify Project")
    # Pre steps recorded as completed before live rendering
    tracker.add("precheck", "Check required tools")
    tracker.complete("precheck", "ok")
    tracker.add("ai-select", "Select AI assistant(s)")
    tracker.complete("ai-select", ai_display)
    for agent_key in selected_agents:
        label = AI_CHOICES[agent_key]
        tracker.add(f"{agent_key}-fetch", f"{label}: fetch latest release")
        tracker.add(f"{agent_key}-download", f"{label}: download template")
        tracker.add(f"{agent_key}-extract", f"{label}: extract template")
        tracker.add(f"{agent_key}-zip-list", f"{label}: archive contents")
        tracker.add(f"{agent_key}-extracted-summary", f"{label}: extraction summary")
        tracker.add(f"{agent_key}-cleanup", f"{label}: cleanup")
        tracker.add(f"{agent_key}-skills", f"{label}: install skill pack")
    for key, label in [
        ("chmod", "Ensure scripts executable"),
        ("final", "Finalize"),
    ]:
        tracker.add(key, label)

    # #7555: the git state before init's first write, so its own commit at the end holds
    # exactly what this run wrote and never a file that was already uncommitted (#5905).
    init_commit_baseline = _capture_init_commit_baseline(project_path, enabled=not no_commit)

    if not here and not project_path.exists():
        project_path.mkdir(parents=True)

    templates_root: Path | None = None  # Track template source for later use
    base_prepared = False
    # FR-001(a)/#4931/R3: true only when THIS invocation's full-copy step
    # actually created .kittify/templates/ (copy_specify_base_from_local /
    # copy_specify_base_from_package). The global-runtime (`use_global`)
    # branch never creates it. Drives run_created provenance below, not a
    # by-name managed_relpaths shortcut (C-002) -- a false positive here
    # re-arms the #4931 deletion (R3).
    templates_dir_created_this_run = False
    command_skill_agents: list[str] = []

    with Live(tracker.render(), console=_console, refresh_per_second=8, transient=True) as live:
        tracker.attach_refresh(lambda: live.update(tracker.render()))
        try:
            # Global canonical skills are NOT installed by a phase of their
            # own: the per-agent loop below (``install_skills_for_agent``) and
            # the later tool-surface repair install each selected agent's
            # project skills and, in the same coordinated batch, that agent's
            # user-global skills. The CLI root callback no longer installs
            # them for every agent (DL6). The former standalone phase here imported
            # the removed private ``_sync_global_skill`` writer and failed
            # with an ImportError on every first run (#4166).
            # Skill pack installation state
            from specify_cli import __version__ as _sk_version

            _now_iso = now_utc_iso()
            skill_manifest = ManagedSkillManifest(
                created_at=_now_iso,
                updated_at=_now_iso,
                spec_kitty_version=_sk_version,
            )
            skill_registry_per_agent: SkillRegistry | None = None
            shared_root_installed: set[str] = set()

            for agent_key in selected_agents:
                source_detail = "local checkout" if template_mode == "local" else "packaged data"
                tracker.start(f"{agent_key}-fetch")
                tracker.complete(f"{agent_key}-fetch", source_detail)
                tracker.start(f"{agent_key}-download")
                tracker.complete(f"{agent_key}-download", "local files")
                tracker.start(f"{agent_key}-extract")
                try:
                    if not base_prepared:
                        if template_mode == "local":
                            # Invariant: template_mode is only set to "local"
                            # right after local_repo is confirmed non-None
                            # (see get_local_repo_root() above). An explicit
                            # raise (not assert) keeps this guard live under
                            # `python -O` and lets the surrounding
                            # `except Exception` translate it via
                            # tracker.error(...) + re-raise, same as before.
                            if local_repo is None:
                                raise RuntimeError("local_repo must be set when template_mode is 'local'")
                            _copy_result = copy_specify_base_from_local(local_repo, project_path)
                        else:
                            _copy_result = copy_specify_base_from_package(project_path)
                        # FR-001(a)/#4931 re-arm: provenance for the cleanup
                        # guard's run_created prover (R3) must reflect
                        # whether THIS invocation's full-copy step actually
                        # created/refreshed .kittify/templates/ -- never
                        # unconditionally True. When the templates SOURCE
                        # was absent, the copy functions' templates branch
                        # never ran (no backup, no copytree) and
                        # `templates_created` is False, so a pre-existing
                        # operator tree is never proven run-created.
                        templates_dir_created_this_run = _copy_result.templates_created
                        # Track templates root for later use (.claudeignore)
                        pkg_templates = _get_package_templates_root()
                        if pkg_templates is not None:
                            templates_root = pkg_templates
                        base_prepared = True
                except Exception as exc:
                    tracker.error(f"{agent_key}-extract", str(exc))
                    raise
                else:
                    tracker.complete(f"{agent_key}-extract", "agent configured (commands managed globally)")
                    tracker.start(f"{agent_key}-zip-list")
                    tracker.complete(f"{agent_key}-zip-list", "templates ready")
                    tracker.start(f"{agent_key}-extracted-summary")
                    tracker.complete(f"{agent_key}-extracted-summary", "commands ready")
                    tracker.start(f"{agent_key}-cleanup")
                    tracker.complete(f"{agent_key}-cleanup", "done")

                # Install skill pack for this agent (non-fatal).
                # T002: Only NATIVE-class agents install in this loop.
                # The later tool-surface repair step installs canonical project
                # skills for SHARED-class agents into .agents/skills/.
                tracker.start(f"{agent_key}-skills")
                try:
                    from specify_cli.core.config import AGENT_SKILL_CONFIG, SKILL_CLASS_SHARED, SKILL_CLASS_WRAPPER

                    agent_skill_class = (AGENT_SKILL_CONFIG.get(agent_key) or {}).get("class", "")
                    if agent_skill_class == SKILL_CLASS_WRAPPER:
                        # WRAPPER agents have no installable root.
                        tracker.complete(f"{agent_key}-skills", "skipped (wrapper)")
                    elif agent_key in _COMMAND_SKILL_AGENTS:
                        # Render only after config is finalized: an absent config
                        # intentionally has different REASONS activation semantics.
                        command_skill_agents.append(agent_key)
                        tracker.complete(
                            f"{agent_key}-skills",
                            "queued until project configuration is saved",
                        )
                    elif agent_skill_class == SKILL_CLASS_SHARED:
                        # Canonical project skills are installed by tool-surface
                        # repair after the agent configuration is saved.
                        tracker.complete(f"{agent_key}-skills", "queued until project configuration is saved")
                    else:
                        if skill_registry_per_agent is None:
                            skill_registry_per_agent = resolve_project_skill_catalog(
                                project_path,
                                local_repo=local_repo,
                                prefer_local=template_mode == "local" and local_repo is not None,
                            )
                        agent_skills = skill_registry_per_agent.discover_skills()
                        if agent_skills:
                            entries = install_skills_for_agent(
                                project_path,
                                agent_key,
                                agent_skills,
                                shared_root_installed=shared_root_installed,
                            )
                            for entry in entries:
                                skill_manifest.add_entry(entry)
                            tracker.complete(f"{agent_key}-skills", f"{len(agent_skills)} skills installed")
                        else:
                            tracker.complete(f"{agent_key}-skills", "no skills found")
                except Exception as exc:
                    tracker.error(f"{agent_key}-skills", str(exc))
                    _logger.warning("Skill installation failed for %s: %s", agent_key, exc)
                    # Non-fatal: wrappers are already installed

            # Save managed skill manifest
            if skill_manifest.entries:
                save_manifest(skill_manifest, project_path)

            # Ensure scripts are executable (POSIX)
            _ensure_executable_scripts(project_path, tracker)

            # Protect runtime roots before publishing project identity or
            # declaring initialization complete. A failed protection check
            # must remain resumable: config.yaml is the idempotency boundary.
            # The agent config is saved later, so pass the selection explicitly.
            manager = GitignoreManager(project_path)
            result = manager.protect_all_agents(agent_config.available)
            if result.modified:
                _console.print("[cyan]Updated .gitignore to exclude Spec Kitty's generated agent files and runtime state:[/cyan]")
                for entry in result.entries_added:
                    _console.print(f"  • {entry}")
                if result.entries_skipped:
                    _console.print(f"  ({len(result.entries_skipped)} already protected)")
            elif result.entries_skipped:
                _console.print(f"[dim]All {len(result.entries_skipped)} generated-file entries already in .gitignore[/dim]")
            for warning in result.warnings:
                _console.print(f"[yellow]⚠️  {warning}[/yellow]")
            for error in result.errors:
                _console.print(f"[red]❌ {error}[/red]")
            if not result.success:
                raise typer.Exit(1)

            # DL6: startup only refreshes global commands it already installed,
            # so init (an explicit install) writes the selected agents' own.
            _install_global_commands(configured_slash_agents(agent_config.available))

            # Config existence alone must not hide a newly interrupted command
            # delivery. Authored pre-existing config never reaches this boundary.
            _start_command_delivery(project_path, command_skill_agents)

            # T001: No git initialization: init never runs `git init`. Inside an
            # existing repository it commits only the files it wrote, at the end
            # (#7555, `_commit_init_writes`; `--no-commit` opts out).

            # Mint the project identity in .kittify/config.yaml. Init records no
            # project-level event: ProjectInitialized has no Events 13 variant and
            # was retired with its log `.kittify/canonical-events.jsonl` (Operator
            # ruling, Decision Moment 01MASGC2E0CR4T75DPBNMESCCK).
            try:
                from specify_cli.identity.project import ensure_identity

                # WRITE-AUTHORIZED BOUNDARY (#2263, FR-003): project init may persist
                # identity to .kittify/config.yaml.
                ensure_identity(project_path)
            except Exception as _identity_exc:  # noqa: BLE001 -- best-effort, as it always was: init does not fail on it
                _logger.debug("Project identity not persisted at init: %s", _identity_exc)

            tracker.complete("final", "project ready")
        except typer.Exit:
            raise
        except Exception as e:
            tracker.error("final", str(e))
            _console.print(Panel(f"Initialization failed: {e}", title="Failure", border_style="red"))
            _discard_failed_project_scaffold(project_path, here=here)
            raise typer.Exit(1) from e
        finally:
            # Force final render
            pass

    supplied_mission_types = _supply_requested_mission_types(project_path, mission_types, trust_assets=trust_assets)

    # Final static tree (ensures finished state visible after Live context ends)
    _console.print(tracker.render())
    _console.print("\n[bold green]Project ready.[/bold green]")

    # Agent folder security notice
    agent_folder_map = {
        "claude": ".claude/",
        "gemini": ".gemini/",
        "cursor": ".cursor/",
        "qwen": ".qwen/",
        "opencode": ".opencode/",
        "codex": ".agents/skills/",
        "vibe": ".vibe/",
        "windsurf": ".windsurf/",
        "kilocode": ".kilocode/",
        "auggie": ".augment/",
        "copilot": ".github/",
        "antigravity": ".agents/skills/",
        # "roo" removed — Roo Code shut down on 2026-05-15 (C-007)
        "q": ".amazonq/",
        "kiro": ".kiro/",
        "pi": ".agents/skills/",
        "letta": ".agents/skills/",
        "devin": ".agents/skills/",
        "llxprt": ".llxprt/",
    }

    notice_entries = []
    for agent_key in selected_agents:
        folder = agent_folder_map.get(agent_key)
        if folder:
            notice_entries.append((AI_CHOICES[agent_key], folder))

    if notice_entries:
        body_lines = [
            "Some agents may store credentials, auth tokens, or other identifying and private artifacts in the agent folder within your project.",  # noqa: E501
            "Consider adding the following folders (or subsets) to [cyan].gitignore[/cyan]:",
            "",
        ]
        body_lines.extend(f"- {display}: [cyan]{folder}[/cyan]" for display, folder in notice_entries)
        security_notice = Panel(
            "\n".join(body_lines),
            title="[yellow]Agent Folder Security[/yellow]",
            border_style="yellow",
            padding=(1, 2),
        )
        _console.print()
        _console.print(security_notice)

    # Boxed "Next steps" section. Keep first-run guidance short: immediate
    # setup blocker, first workflow command, then optional tools.
    steps_lines = [
        f"Project: [green]{project_path}[/green]",
        f"Agents: [cyan]{', '.join(selected_agents)}[/cyan]",
    ]
    # FR-005 (#636): when target is not inside a git work tree, make git init
    # a numbered required action. Recompute against the now-existing project_path.
    inside_git = _is_inside_git_work_tree(project_path)
    steps_lines.append("Git: [green]ready[/green]" if inside_git else "Git: [yellow]not initialized[/yellow]")
    steps_lines.append("")
    step_num = 1
    if not here:
        steps_lines.append(f"{step_num}. Enter the project: [cyan]cd {project_name}[/cyan]")
        step_num += 1
    else:
        steps_lines.append(f"{step_num}. Stay in this project directory.")
        step_num += 1
    if not inside_git:
        steps_lines.append(f"{step_num}. [yellow]Required:[/yellow] run [cyan]git init[/cyan] here before agent, dispatch, next, and implement commands")
        step_num += 1

    steps_lines.append(f"{step_num}. {_mission_type_step(supplied_mission_types)}")
    step_num += 1

    primary_agent = _primary_next_step_agent(selected_agents)
    workflow_heading, workflow_lines = _workflow_lines_for_agent(primary_agent)
    steps_lines.append(f"{step_num}. {workflow_heading} {' -> '.join(workflow_lines)}")
    step_num += 1

    steps_lines.append(f"{step_num}. Run the mission loop: [cyan]spec-kitty next --agent <agent> --mission <slug>[/cyan]")
    steps_lines.append("")
    steps_lines.append("[dim]Optional[/dim]")
    steps_lines.append("- [cyan]spec-kitty agent tasks status[/cyan] - show mission and work package status")
    steps_lines.append("- [cyan]spec-kitty retrospect summary[/cyan] - review learning status after merge")
    steps_lines.append(f"- [cyan]{_agent_command_token(primary_agent, 'analyze')}[/cyan] - check artifact alignment")
    steps_lines.append("")
    steps_lines.append(f"[dim]Docs: {DOCS_BASE_URL}/[/dim]")

    steps_panel = Panel("\n".join(steps_lines), title="Next Steps", border_style="cyan", padding=(1, 2))
    _console.print()
    _console.print(steps_panel)

    # Skill-agent next steps (shown per selected skill agent).
    if "vibe" in selected_agents:
        _print_skill_agent_panel(
            "Next Steps for Mistral Vibe",
            [
                "1. Install Vibe if you haven't already:",
                "     [cyan]curl -LsSf https://mistral.ai/vibe/install.sh | bash[/cyan]",
                "   or",
                "     [cyan]uv tool install mistral-vibe[/cyan]",
            ],
            ("Vibe", "vibe"),
            "Inside Vibe, invoke your first workflow",
            "vibe",
        )
    if "pi" in selected_agents:
        _print_skill_agent_panel(
            "Next Steps for Pi",
            ["1. Install Pi if you haven't already:", "     [cyan]curl -fsSL https://pi.dev/install.sh | sh[/cyan]"],
            ("Pi", "pi"),
            "Invoke your first Spec Kitty command skill",
            "pi",
        )
    if "letta" in selected_agents:
        _print_skill_agent_panel(
            "Next Steps for Letta Code",
            ["1. Install Letta Code if you haven't already:", "     [cyan]npm install -g @letta-ai/letta-code[/cyan]"],
            ("Letta Code", "letta"),
            "Ask Letta Code to use the Spec Kitty specify skill",
            "letta",
        )
    if "devin" in selected_agents:
        _print_skill_agent_panel(
            "Next Steps for Devin CLI / Devin Local",
            ["1. Install Devin CLI if you haven't already (see [cyan]https://docs.devin.ai/cli[/cyan])."],
            ("Devin CLI / Devin Local", "devin"),
            (
                "If your Devin version supports it, check discovery with [cyan]devin skills list[/cyan] "
                "(otherwise see [cyan]https://docs.devin.ai/cli[/cyan]), then ask Devin to use the Spec Kitty specify skill"
            ),
            "devin",
        )
    if _COMMAND_SKILL_AGENTS.intersection(selected_agents):
        _console.print()
        _console.print(_COMMAND_SKILL_RENAME_NOTICE, markup=False, highlight=False)

    enhancement_lines = [
        "Optional quality checks.",
        "",
        f"○ [cyan]{_agent_command_token(primary_agent, 'analyze')}[/] [bright_black](optional)[/bright_black] - "
        f"Cross-artifact consistency & alignment report (after [cyan]{_agent_command_token(primary_agent, 'tasks')}[/])",
    ]
    enhancements_panel = Panel("\n".join(enhancement_lines), title="Optional Enhancements", border_style="cyan", padding=(1, 2))
    _console.print()
    _console.print(enhancements_panel)

    if _ensure_merge_attributes(project_path):
        _console.print("[dim]Updated .gitattributes for Spec Kitty generated artifacts[/dim]")

    # #4146: the attribute mapping above is inert without its git-config half
    # (``merge.<key>.name`` / ``.driver``); install it so the union driver is
    # active from the very first lane claim.
    _wire_merge_driver_best_effort(project_path)

    # Generate .claudeignore from template source (always -- project-specific)
    if templates_root:
        claudeignore_template = templates_root / "claudeignore-template"
        claudeignore_dest = project_path / ".claudeignore"
        if claudeignore_template.exists() and not claudeignore_dest.exists() and not claudeignore_dest.is_symlink():
            shutil.copy2(claudeignore_template, claudeignore_dest)
            _console.print("[dim]Created .claudeignore to optimize AI assistant scanning[/dim]")

    # Create project metadata for upgrade tracking
    try:
        from specify_cli import __version__
        from specify_cli.core.project_metadata import ProjectMetadata

        metadata = ProjectMetadata(
            version=__version__,
            initialized_at=now_utc(),
        )
        metadata.save(project_path / ".kittify")
    except Exception as e:
        # Don't fail init if metadata creation fails
        _console.print(f"[dim]Note: Could not create project metadata: {e}[/dim]")

    # Stamp schema_version + schema_capabilities into metadata.yaml so
    # downstream commands (charter setup, next, etc.) work without operators
    # hand-editing the file. See issue #840.
    try:
        _stamp_schema_metadata(project_path / ".kittify")
    except Exception as e:
        # Stamp is additive and best-effort: never fail init.
        _console.print(f"[dim]Note: Could not stamp schema metadata: {e}[/dim]")

    # Save VCS preference to config.yaml
    if selected_vcs:
        try:
            _save_vcs_config(project_path / ".kittify", selected_vcs)
        except Exception as e:
            # Don't fail init if VCS config creation fails
            _console.print(f"[dim]Note: Could not save VCS config: {e}[/dim]")

    # Save agent configuration to config.yaml
    agent_config_saved = False
    try:
        save_agent_config(project_path, agent_config)
        agent_config_saved = True
        _console.print("[dim]Saved agent configuration[/dim]")
    except Exception as e:
        # Don't fail init if agent config creation fails
        _console.print(f"[dim]Note: Could not save agent config: {e}[/dim]")

    # Install each selected command-skill owner once, with final render inputs.
    # Keep config creation after runtime-root protection (the resumability gate),
    # and reuse the installer for shared-root ownership and collision protection.
    commands_complete = _install_command_skill_agents(project_path, command_skill_agents)
    if agent_config_saved and commands_complete:
        _finish_command_delivery(project_path, command_skill_agents)
    elif command_skill_agents:
        _console.print("[yellow]Command delivery is incomplete; retry init after resolving the reported error.[/yellow]")

    # Write session presence orientation for each configured agent (FR-003).
    try:
        from specify_cli.session_presence.manager import SessionPresenceManager

        sp_result = SessionPresenceManager(project_path, agent_config).install()
        for change in sp_result.changes:
            _console.print(f"[dim]{change}[/dim]")
        for warning in sp_result.warnings:
            _console.print(f"[yellow]Note:[/yellow] {escape(warning)}")
    except Exception as e:
        # Never fail init due to session presence errors
        _console.print(f"[dim]Note: Could not write session presence: {e}[/dim]")

    # Run tool-surface repair after all agent config has been flushed to disk.
    # NFR-007: --yes (non_interactive) does NOT imply --repair-drift; drifted
    # files are only reported, never overwritten, unless the caller explicitly
    # passes --repair-drift=overwrite (not yet exposed on init; defaults False).
    try:
        from specify_cli.tool_surface.repair import (
            render_surface_summary_lines,
            run_surface_repair,
        )

        _surface_summary = run_surface_repair(
            project_path,
            interactive=not non_interactive,
            repair_drift=False,
        )
        for _line in render_surface_summary_lines(_surface_summary):
            _console.print(_line)
        if _surface_summary.drifted_reported and non_interactive:
            raise typer.Exit(1)
    except typer.Exit:
        raise
    except Exception as e:
        # Never fail init due to surface repair errors.
        _console.print(f"[dim]Note: Could not run tool surface repair: {e}[/dim]")

    # Clean up temporary directories used during init.
    # In full-copy mode: .kittify/templates/ holds the copied base templates.
    # In global-runtime mode: .kittify/.scratch/ holds base command templates
    # and .kittify/.resolved-* / .kittify/.merged-* hold resolver output.
    # User projects should only have the generated agent commands, not the sources.
    # Ownership-proof rationale (FR-001(a)/#4931, C-002): name is not proof of
    # ownership. `.kittify/templates` is owned only when THIS invocation's
    # full-copy step actually created it (`templates_dir_created_this_run`,
    # set above) -- a pre-existing operator tree this run never touched is
    # unprovable and the guard preserves it in place, same diagnostic as the
    # sibling `command-templates` case below (#4861). `.kittify/.scratch` has
    # no writer left anywhere in this module (dead legacy resolver-scratch
    # tier); it is therefore never proven by name either -- only a future
    # writer that adds its own path to `_run_created` at the point it creates
    # it could prove it owned. `.kittify/command-templates` is the
    # operator-authorable LEGACY resolver tier (no longer package-shipped) —
    # it is never owned by name and the guard preserves it in place instead of
    # deleting user content (#4861). Routing the single removal through the
    # guard leaves no raw rmtree literal at the site.
    _run_created: set[Path] = set()
    if templates_dir_created_this_run:
        _run_created.add(project_path / ".kittify" / "templates")
    _cleanup_prover = ManagedPathProver(run_created=_run_created)
    for cleanup_name in ("templates", "command-templates", ".scratch"):
        cleanup_dir = project_path / ".kittify" / cleanup_name
        if cleanup_dir.exists():
            try:
                verdict = guard_destructive_removal(
                    cleanup_dir,
                    project_path,
                    prover=_cleanup_prover,
                    is_tree=True,
                )
                if not verdict.owned:
                    _console.print(f"[dim]{verdict.diagnostic}[/dim]")
            except PermissionError:
                _console.print(f"[dim]Note: Could not remove .kittify/{cleanup_name}/ (permission denied)[/dim]")
            except Exception as e:
                _console.print(f"[dim]Note: Could not remove .kittify/{cleanup_name}/: {e}[/dim]")
    # Also clean up resolver scratch dirs (.resolved-* and .merged-*)
    kittify_dir = project_path / ".kittify"
    if kittify_dir.is_dir():
        for scratch in kittify_dir.iterdir():
            if scratch.is_dir() and (scratch.name.startswith(".resolved-") or scratch.name.startswith(".merged-")):
                _remove_init_scratch(scratch, reason="init resolver scratch dir", best_effort=True)

    _commit_init_writes(project_path, init_commit_baseline)


def register_init_command(
    app: typer.Typer,
    *,
    console: Console,
    show_banner: Callable[[], None],
    ensure_executable_scripts: Callable[[Path, StepTracker | None], None],
) -> None:
    """Register the init command with injected dependencies."""
    global _console, _show_banner, _ensure_executable_scripts

    # Store the dependencies
    _console = console
    _show_banner = show_banner
    _ensure_executable_scripts = ensure_executable_scripts

    # Set the docstring
    init.__doc__ = INIT_COMMAND_DOC

    # Ensure app is in multi-command mode by checking if there are existing commands
    # If not, add a hidden dummy command to force subcommand mode
    if not hasattr(app, "registered_commands") or not app.registered_commands:

        @app.command("__force_multi_command_mode__", hidden=True)
        def _dummy() -> None:
            pass

    # Register the command with explicit name to ensure it's always a subcommand
    app.command("init")(init)
