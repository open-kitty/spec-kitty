"""An agent's own top-level folder may be a link; no other linked folder is written through."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

import specify_cli.runtime.agent_commands as ac
from specify_cli.runtime.agent_skills import assess_global_agent_skills, ensure_global_agent_skills
from specify_cli.runtime.asset_preparation import apply_assets
from specify_cli.tool_surface.operations import ApplyConsent

pytestmark = [pytest.mark.unit, pytest.mark.fast]


@pytest.fixture()
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("SPEC_KITTY_HOME", str(tmp_path / "kittify"))
    for name in ("CLAUDE_CONFIG_DIR", "OPENCODE_CONFIG_DIR", "XDG_CONFIG_HOME", "LLXPRT_CONFIG_HOME"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)
    return home


def _link(link: Path, target: Path) -> Path:
    target.mkdir(parents=True)
    link.symlink_to(target, target_is_directory=True)
    return target


def _refusal(agent: str) -> str:
    assessment = ac.assess_global_agent_commands(agent_keys=[agent])
    assert not assessment.complete and not assessment.effects
    return "\n".join(diagnostic.message for diagnostic in assessment.diagnostics)


def test_commands_are_written_and_refreshed_through_a_linked_agent_folder(home: Path, tmp_path: Path) -> None:
    kept = _link(home / ".cursor", tmp_path / "accounts" / "cursor")
    (kept / "settings.json").write_text("mine", encoding="utf-8")

    ac.ensure_global_agent_commands(agent_keys=["cursor"])
    command = kept / "commands" / "spec-kitty.specify.md"
    canonical = command.read_bytes()
    command.unlink()
    (tmp_path / "kittify" / "cache" / ac._FRESHNESS_STAMP_FILENAME).unlink()
    ac.ensure_global_agent_commands(agent_keys=["cursor"])

    assert command.read_bytes() == canonical
    assert (home / ".cursor").is_symlink()
    assert (kept / "settings.json").read_text(encoding="utf-8") == "mine"


def test_skills_are_written_through_a_linked_agent_folder(home: Path, tmp_path: Path) -> None:
    kept = _link(home / ".claude", tmp_path / "accounts" / "claude")

    ensure_global_agent_skills()

    assert (kept / "skills" / "spk-start-here" / "SKILL.md").is_file()
    assert (home / ".claude").is_symlink()
    settled = assess_global_agent_skills()
    assert settled.complete and not settled.effects


@pytest.mark.parametrize("target", ["missing", "file"])
def test_a_link_that_does_not_reach_a_directory_is_refused(home: Path, tmp_path: Path, target: str) -> None:
    if target == "file":
        (tmp_path / target).write_text("mine", encoding="utf-8")
    (home / ".cursor").symlink_to(tmp_path / target)

    assert f"Asset parent is not a directory: {home / '.cursor'}" in _refusal("cursor")


def test_another_linked_folder_above_the_files_is_refused(home: Path, tmp_path: Path) -> None:
    elsewhere = _link(home / ".config", tmp_path / "elsewhere")

    assert f"Asset parent is not a directory: {home / '.config'}" in _refusal("opencode")
    assert list(elsewhere.iterdir()) == []


@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0, reason="needs a directory this user cannot search")
def test_a_users_own_unreachable_link_does_not_stop_the_write(home: Path, tmp_path: Path) -> None:
    private = tmp_path / "private"
    commands = home / ".cursor" / "commands"
    commands.mkdir(parents=True)
    _link(commands / "team", private / "team")
    private.chmod(0)
    try:
        ac.ensure_global_agent_commands(agent_keys=["cursor"])
    finally:
        private.chmod(0o700)

    assert (commands / "spec-kitty.specify.md").is_file()


@pytest.mark.parametrize(("linked", "agent", "shared"), [(".cursor", "cursor", ".claude"), (".windsurf", "windsurf", ".agent")])
def test_two_agent_folders_reaching_one_directory_are_refused(home: Path, linked: str, agent: str, shared: str) -> None:
    (home / shared).mkdir()
    (home / linked).symlink_to(home / shared, target_is_directory=True)

    assert "Two agent folders are the same directory" in _refusal(agent)
    assert list((home / shared).iterdir()) == []


@pytest.mark.parametrize("moved", ["link", "link behind the link"])
def test_a_link_moved_after_the_assessment_stops_the_write(home: Path, tmp_path: Path, moved: str) -> None:
    first = _link(tmp_path / "account", tmp_path / "first")
    (home / ".cursor").symlink_to(tmp_path / "account", target_is_directory=True)
    assessment = ac.assess_global_agent_commands(agent_keys=["cursor"])
    assert assessment.complete and assessment.effects

    second = tmp_path / "second"
    second.mkdir()
    link = home / ".cursor" if moved == "link" else tmp_path / "account"
    link.unlink()
    link.symlink_to(second, target_is_directory=True)
    result = apply_assets(assessment, ApplyConsent(automatic=True))

    assert result.outcome == "precondition_changed"
    assert list(first.iterdir()) == list(second.iterdir()) == []
