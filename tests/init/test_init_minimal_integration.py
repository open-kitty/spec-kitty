"""Integration tests for init: package templates, rc9's global catalogue, shims.

Afterimage R3: rc9's global Mission Type catalogue (``~/.kittify/missions/``)
no longer changes what ``init`` writes. The 4-tier resolver it served is gone.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytestmark = pytest.mark.git_repo


def _configure_claude(project: Path) -> None:
    """Record ``agents.available: [claude]`` the way ``init --ai claude`` does (#7235).

    ``.kittify/config.yaml`` is the single source of truth for agents: without an
    ``available`` list, ``generate_all_shims`` writes shims only for agent surfaces
    that already exist, so a bare project correctly gets none.
    """
    from specify_cli.core.agent_config import AgentConfig, save_agent_config

    save_agent_config(project, AgentConfig(available=["claude"]))


# ---------------------------------------------------------------------------
# Helpers for setting up a fake global runtime
# ---------------------------------------------------------------------------


def _populate_global_runtime(global_home: Path) -> None:
    """Create a realistic global runtime directory structure.

    Mimics the global catalogue rc9 and earlier wrote at ``~/.kittify/``.
    WP10: command-templates are not present; shim generation replaces them.
    """
    for mission in ("software-dev", "research", "documentation"):
        mission_yaml = global_home / "missions" / mission / "mission.yaml"
        mission_yaml.parent.mkdir(parents=True, exist_ok=True)
        mission_yaml.write_text(f"name: {mission}\ndescription: test\n")

        # Add templates (spec-template etc.)
        templates = global_home / "missions" / mission / "templates"
        templates.mkdir(parents=True, exist_ok=True)
        (templates / "spec-template.md").write_text(f"# Spec template for {mission}\n")

    # Scripts
    scripts = global_home / "scripts" / "bash"
    scripts.mkdir(parents=True, exist_ok=True)
    (scripts / "run.sh").write_text("#!/bin/bash\necho hello\n")

    # AGENTS.md
    (global_home / "AGENTS.md").write_text("# Agents\n")

    # Version lock (indicates ensure_runtime has been called)
    cache = global_home / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    (cache / "version.lock").write_text("0.99.0")


def _populate_package_templates(pkg_root: Path) -> None:
    """Create a fake package templates directory tree.

    Mimics ``src/specify_cli/templates/`` which contains AGENTS.md, etc.
    WP10: command-templates were deleted; shim generation replaces them.
    """
    # AGENTS.md
    (pkg_root / "templates").mkdir(parents=True, exist_ok=True)
    (pkg_root / "templates" / "AGENTS.md").write_text("# Package AGENTS\n")

    # claudeignore
    (pkg_root / "templates" / "claudeignore-template").write_text("*.pyc\n")

    # Missions (as package asset root)
    missions = pkg_root / "missions"
    missions.mkdir(parents=True, exist_ok=True)
    # WP10: mission directories have no command-templates/ subdirectory
    software_dev = missions / "software-dev"
    software_dev.mkdir(parents=True, exist_ok=True)
    (software_dev / "mission.yaml").write_text("name: software-dev\n")
    templates = software_dev / "templates"
    templates.mkdir()
    (templates / "spec-template.md").write_text("# Package spec template\n")


# ---------------------------------------------------------------------------
# Init does not depend on rc9's global Mission Type catalogue (Afterimage R3)
# ---------------------------------------------------------------------------


def _project_files(project: Path) -> set[str]:
    return {str(p.relative_to(project)) for p in project.rglob("*") if p.is_file() and ".git" not in p.parts}


class TestInitIgnoresRc9GlobalCatalogue:
    """``~/.kittify/missions/`` is rc9's global catalogue; no rc10 path writes or reads it.

    A machine that once ran rc9 keeps that directory (co-installed versions may
    still use it), so ``init`` must give the same project there as on a clean
    home. Before Afterimage R3 it silently skipped ``.kittify/AGENTS.md`` when
    the directory held a Mission Type.
    """

    def test_get_package_templates_root(self, tmp_path, monkeypatch):
        """_get_package_templates_root returns the package templates directory."""
        pkg_root = tmp_path / "pkg"
        _populate_package_templates(pkg_root)

        monkeypatch.setenv("SPEC_KITTY_TEMPLATE_ROOT", str(pkg_root / "missions"))

        from specify_cli.cli.commands.init import _get_package_templates_root

        result = _get_package_templates_root()
        assert result is not None
        assert result.name == "templates"
        # WP10: command-templates were deleted; the templates dir has other files (AGENTS.md, etc.)
        assert not (result / "command-templates").exists()

    def test_package_init_is_the_same_with_an_rc9_global_catalogue(self, tmp_path, monkeypatch):
        """Package-mode init writes the same project files whether or not rc9's catalogue is present."""
        app = _make_init_app(monkeypatch)
        monkeypatch.setattr(_init_module, "get_local_repo_root", lambda override_path=None: None)

        clean_home = tmp_path / "clean-home"
        clean_home.mkdir()
        rc9_home = tmp_path / "rc9-home"
        _populate_global_runtime(rc9_home)

        projects: dict[str, Path] = {}
        for label, home in (("clean", clean_home), ("rc9", rc9_home)):
            workdir = tmp_path / label
            workdir.mkdir()
            monkeypatch.chdir(workdir)
            monkeypatch.setenv("SPEC_KITTY_HOME", str(home))
            result = CliRunner().invoke(app, ["init", "proj", "--ai", "claude", "--non-interactive"])
            assert result.exit_code == 0, f"init ({label} home) failed: {result.output}"
            projects[label] = workdir / "proj"

        # Afterimage R4 / Q10: init writes no .kittify/AGENTS.md scaffold, with or without an rc9 home.
        assert not (projects["clean"] / ".kittify" / "AGENTS.md").exists()
        assert not (projects["rc9"] / ".kittify" / "AGENTS.md").exists()
        assert _project_files(projects["rc9"]) == _project_files(projects["clean"])
        # The co-installed version's catalogue is left alone.
        assert (rc9_home / "missions" / "software-dev" / "mission.yaml").is_file()


# ---------------------------------------------------------------------------
# Scratch directory does not shadow legacy tier
# ---------------------------------------------------------------------------


class TestScratchDirNotLegacy:
    """WP10: Scratch command-template workflow replaced by shim generation.

    These tests verify the WP10 state: no scratch dir, no command-templates,
    shims are generated directly to agent directories.
    """

    def test_no_scratch_dir_after_init(self, tmp_path, monkeypatch):
        """WP10: Init does not create .kittify/.scratch/ (no command-templates to stage)."""
        project = tmp_path / "project"
        (project / ".kittify" / "memory").mkdir(parents=True)

        from specify_cli.shims.generator import generate_all_shims

        _configure_claude(project)
        generate_all_shims(project)

        # WP10: No scratch directory should exist
        assert not (project / ".kittify" / ".scratch").exists(), ".kittify/.scratch/ should not exist in WP10 (command-templates deleted)"
        assert not (project / ".kittify" / "command-templates").exists(), ".kittify/command-templates/ should not exist in WP10"

    def test_shim_files_written_to_agent_directory(self, tmp_path, monkeypatch):
        """WP10: Shim files are written directly to agent directories, not via scratch."""
        project = tmp_path / "project"
        (project / ".kittify").mkdir(parents=True)

        from specify_cli.shims.generator import generate_all_shims

        _configure_claude(project)
        generate_all_shims(project)

        # Verify shim files were written to agent directories
        claude_dir = project / ".claude" / "commands"
        assert claude_dir.is_dir()
        shim_files = list(claude_dir.glob("spec-kitty.*.md"))
        assert len(shim_files) > 0, "Shim files should be generated for claude agent"

    def test_scratch_cleanup_after_init(self, tmp_path, monkeypatch):
        """After init completes, .kittify/.scratch/ should be cleaned up."""
        project = tmp_path / "project"
        (project / ".kittify" / "memory").mkdir(parents=True)

        from specify_cli.shims.generator import generate_all_shims

        # WP10: Shim generation replaces the old command-template copy + render flow.
        # No scratch directory is created.
        _configure_claude(project)
        generate_all_shims(project)

        # Verify no scratch or command-templates dirs exist (WP10: nothing to clean up)
        assert not (project / ".kittify" / ".scratch").exists(), ".scratch should not exist in WP10"
        assert not (project / ".kittify" / "command-templates").exists(), "command-templates should not exist"

        # Verify agent shims WERE generated (survived - nothing to clean up)
        claude_dir = project / ".claude" / "commands"
        assert claude_dir.is_dir()
        assert any(claude_dir.iterdir())


# ---------------------------------------------------------------------------
# T1.1 / T1.2 / T1.3 — WP01 (079-post-555-release-hardening) regressions
#
# These tests use the CLI runner to verify that the full `init` command path
# does not create .git/, does not produce an "Initial commit" string anywhere,
# and does not create .agents/skills/.
# ---------------------------------------------------------------------------

import io  # noqa: E402 (local import for this block)

from rich.console import Console  # noqa: E402
from typer import Typer  # noqa: E402
from typer.testing import CliRunner  # noqa: E402

from specify_cli.cli.commands import init as _init_module  # noqa: E402
from specify_cli.cli.commands.init import register_init_command  # noqa: E402
from specify_cli.template.manager import TemplateCopyResult  # noqa: E402


def _make_init_app(monkeypatch: pytest.MonkeyPatch) -> Typer:
    """Return a minimal Typer app with the init command registered."""
    app = Typer()
    console = Console(file=io.StringIO(), force_terminal=False)

    register_init_command(
        app,
        console=console,
        show_banner=lambda: None,
        ensure_executable_scripts=lambda path, tracker=None: None,
    )
    return app


def _fake_copy_pkg(project_path: Path) -> TemplateCopyResult:
    kittify = project_path / ".kittify"
    kittify.mkdir(parents=True, exist_ok=True)
    return TemplateCopyResult(kittify / "templates" / "command-templates", templates_created=True)


class TestWP01InitCoherence:
    """WP01 regressions: init must be file-creation-only."""

    def test_cursor_installs_project_canonical_skills(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        """Fresh Cursor init repairs shared project skills after agent setup."""
        app = _make_init_app(monkeypatch)
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(_init_module, "get_local_repo_root", lambda override_path=None: None)
        monkeypatch.setattr(_init_module, "copy_specify_base_from_package", _fake_copy_pkg)

        result = CliRunner().invoke(app, ["init", "cursor-skills-proj", "--ai", "cursor", "--non-interactive"])

        assert result.exit_code == 0, f"init failed: {result.output}"
        project = tmp_path / "cursor-skills-proj"
        manifest = json.loads((project / ".kittify" / "skills-manifest.json").read_text())
        cursor_entries = [entry for entry in manifest["entries"] if entry["agent_key"] == "cursor"]
        assert cursor_entries
        assert all((project / entry["installed_path"]).is_file() for entry in cursor_entries)

    def test_init_does_not_create_git_dir(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        """T1.1: init must not create a .git/ directory in the project."""
        app = _make_init_app(monkeypatch)
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(_init_module, "get_local_repo_root", lambda override_path=None: None)
        monkeypatch.setattr(_init_module, "copy_specify_base_from_package", _fake_copy_pkg)

        runner = CliRunner()
        result = runner.invoke(app, ["init", "no-git-proj", "--ai", "codex", "--non-interactive"])

        assert result.exit_code == 0, f"init failed: {result.output}"
        assert not (tmp_path / "no-git-proj" / ".git").exists(), "init created a .git/ directory — init must be file-creation-only (T001)."

    def test_init_does_not_create_commit(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        """T1.2: init must not create any git commits.

        Run init in a fresh directory (no pre-existing repo).  Because init
        must never call `git init`, running `git log` in the project directory
        must either fail (no repo) or return no commits.
        """
        import subprocess

        app = _make_init_app(monkeypatch)
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(_init_module, "get_local_repo_root", lambda override_path=None: None)
        monkeypatch.setattr(_init_module, "copy_specify_base_from_package", _fake_copy_pkg)

        runner = CliRunner()
        result = runner.invoke(app, ["init", "no-commit-proj", "--ai", "codex", "--non-interactive"])

        assert result.exit_code == 0, f"init failed: {result.output}"

        project = tmp_path / "no-commit-proj"

        # No .git/ → no commits possible
        if not (project / ".git").exists():
            return  # Pass — no git repo means no commits.

        # If somehow .git/ was created, make sure no commits exist
        git_log = subprocess.run(
            ["git", "log", "--oneline"],
            cwd=project,
            capture_output=True,
            text=True,
            check=False,
        )
        assert git_log.stdout.strip() == "", f"init created git commits — this must not happen (T001).\ngit log output: {git_log.stdout}"

    def test_init_creates_agents_skills_for_codex(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        """T1.3: init creates .agents/skills/ when a skills-pipeline agent is chosen.

        Mission 083 migrated Codex from the slash-command pipeline to the Agent Skills
        pipeline. The correct post-083 behavior is: if a skills agent is configured
        (codex, vibe), init MUST populate .agents/skills/spec-kitty-<command>/SKILL.md
        for every canonical command. See CLAUDE.md "Agent Skills Agents" section.

        The earlier form of this test asserted the *inverse* (no .agents/skills/) — that
        was correct for the brief window between #555 and mission 083 when shared-skills
        seeding was temporarily disabled. Mission 083 restored it.
        """
        app = _make_init_app(monkeypatch)
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(_init_module, "get_local_repo_root", lambda override_path=None: None)
        monkeypatch.setattr(_init_module, "copy_specify_base_from_package", _fake_copy_pkg)

        runner = CliRunner()
        result = runner.invoke(
            app,
            ["init", "agents-skills-proj", "--ai", "codex", "--non-interactive"],
        )

        assert result.exit_code == 0, f"init failed: {result.output}"
        project = tmp_path / "agents-skills-proj"

        skills_root = project / ".agents" / "skills"
        assert skills_root.exists(), (
            "init failed to create .agents/skills/ for the codex agent.\nPost-083 codex uses the Agent Skills pipeline; the shared root must exist."
        )

        # Every canonical command should have a skill package with SKILL.md
        # The command skills Core renders: every consumer command but charter (FR-011).
        from specify_cli.skills.command_installer import RENDERED_COMMANDS

        expected_commands = set(RENDERED_COMMANDS)
        assert expected_commands, "Core renders at least the CLI-wrapper command skills"
        packages = {p.name for p in skills_root.iterdir() if p.is_dir()}
        missing = {f"spec-kitty-{c}" for c in expected_commands} - packages
        assert not missing, f"Missing skill packages: {missing}"
