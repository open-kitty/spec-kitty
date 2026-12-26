"""Integration tests for spec-kitty init --ai devin and windsurf backward compatibility."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest
from rich.console import Console
from typer import Typer
from typer.testing import CliRunner

from specify_cli.cli.commands import init as init_module
from specify_cli.cli.commands.init import register_init_command
from specify_cli.core.agent_config import load_agent_config
from specify_cli.skills.command_installer import RENDERED_COMMANDS
from specify_cli.template.manager import TemplateCopyResult

pytestmark = pytest.mark.integration


def _make_app() -> tuple[Typer, io.StringIO]:
    buf = io.StringIO()
    console = Console(file=buf, force_terminal=False)
    app = Typer()

    register_init_command(
        app,
        console=console,
        show_banner=lambda: None,
        ensure_executable_scripts=lambda path, tracker=None: None,
    )
    return app, buf


def _run(app: Typer, args: list[str]) -> object:
    return CliRunner().invoke(app, args, catch_exceptions=True)


def _fake_copy_package(project_path: Path) -> TemplateCopyResult:
    kittify = project_path / ".kittify"
    kittify.mkdir(parents=True, exist_ok=True)
    return TemplateCopyResult(kittify / "templates" / "command-templates", templates_created=True)


def test_init_devin_installs_shared_skills_and_agents_md(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    app, output = _make_app()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(init_module, "get_local_repo_root", lambda override_path=None: None)
    monkeypatch.setattr(init_module, "copy_specify_base_from_package", _fake_copy_package)

    result = _run(app, ["init", "devin-proj", "--ai", "devin", "--non-interactive"])

    assert result.exit_code == 0, result.output
    project_path = tmp_path / "devin-proj"
    assert "devin" in load_agent_config(project_path).available

    skills_root = project_path / ".agents" / "skills"
    for command in RENDERED_COMMANDS:
        assert (skills_root / f"spec-kitty-{command}" / "SKILL.md").is_file()

    manifest = json.loads((project_path / ".kittify" / "command-skills-manifest.json").read_text(encoding="utf-8"))
    assert len(manifest["entries"]) == len(RENDERED_COMMANDS)
    for entry in manifest["entries"]:
        assert entry["agents"] == ["devin"]

    agents_md = project_path / "AGENTS.md"
    assert agents_md.is_file()
    assert "spec-kitty" in agents_md.read_text(encoding="utf-8").lower()
    assert not (project_path / ".windsurf" / "workflows").exists()

    # The Next Steps panel wraps at the console width; compare its text with the
    # panel borders and line breaks collapsed.
    rendered = " ".join(output.getvalue().replace("│", " ").split())
    assert "https://docs.devin.ai/cli" in rendered
    assert "devin skills list" in rendered


def test_init_windsurf_remains_backward_compatible(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from specify_cli.core.config import AGENT_COMMAND_CONFIG
    from specify_cli.session_presence.writers.registry import get_writer

    app, _output = _make_app()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(init_module, "get_local_repo_root", lambda override_path=None: None)
    monkeypatch.setattr(init_module, "copy_specify_base_from_package", _fake_copy_package)

    result = _run(app, ["init", "windsurf-proj", "--ai", "windsurf", "--non-interactive"])

    assert result.exit_code == 0, result.output
    project_path = tmp_path / "windsurf-proj"
    assert "windsurf" in load_agent_config(project_path).available
    assert AGENT_COMMAND_CONFIG["windsurf"]["dir"] == ".windsurf/workflows"
    assert ".windsurf/rules/spec-kitty.md" in get_writer("windsurf").owned_paths()
