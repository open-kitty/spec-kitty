"""Integration tests for agent config add/remove devin."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from specify_cli.cli.commands.agent.config import app
from specify_cli.core.agent_config import AgentConfig, load_agent_config, save_agent_config
from specify_cli.skills import command_installer, manifest_store

pytestmark = [pytest.mark.integration, pytest.mark.non_sandbox]
runner = CliRunner()


def _write_config(tmp_path: Path, agents: list[str]) -> None:
    (tmp_path / ".kittify").mkdir(parents=True, exist_ok=True)
    save_agent_config(tmp_path, AgentConfig(available=agents))


def test_add_devin_updates_config_and_installs_skills(tmp_path: Path) -> None:
    _write_config(tmp_path, [])

    with patch("specify_cli.cli.commands.agent.config.find_repo_root", return_value=tmp_path):
        result = runner.invoke(app, ["add", "devin"])

    assert result.exit_code == 0, result.output
    assert "devin" in load_agent_config(tmp_path).available

    manifest = manifest_store.load(tmp_path)
    assert len(manifest.entries) == len(command_installer.RENDERED_COMMANDS)
    for entry in manifest.entries:
        assert entry.agents == ("devin",)


def test_remove_devin_preserves_shared_skills_owned_by_codex(tmp_path: Path) -> None:
    _write_config(tmp_path, ["codex", "devin"])
    command_installer.install(tmp_path, "codex")
    command_installer.install(tmp_path, "devin")

    with patch("specify_cli.cli.commands.agent.config.find_repo_root", return_value=tmp_path):
        result = runner.invoke(app, ["remove", "devin"])

    assert result.exit_code == 0, result.output
    config = load_agent_config(tmp_path)
    assert "devin" not in config.available
    assert "codex" in config.available

    manifest = manifest_store.load(tmp_path)
    assert len(manifest.entries) == len(command_installer.RENDERED_COMMANDS)
    for entry in manifest.entries:
        assert entry.agents == ("codex",)
        assert (tmp_path / entry.path).is_file()


def test_remove_devin_last_owner_removes_skill_claims(tmp_path: Path) -> None:
    _write_config(tmp_path, ["devin"])
    command_installer.install(tmp_path, "devin")

    with patch("specify_cli.cli.commands.agent.config.find_repo_root", return_value=tmp_path):
        result = runner.invoke(app, ["remove", "devin"])

    assert result.exit_code == 0, result.output
    assert "devin" not in load_agent_config(tmp_path).available
    assert manifest_store.load(tmp_path).entries == []
