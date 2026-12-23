"""Integration tests for hybrid init: full prompts + thin shims.

WP03: Verify that after init, prompt-driven commands get full prompt files
(100+ lines) and CLI-driven commands get thin shim files (<5 lines).

Subtasks: T012, T013, T014, T015
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = pytest.mark.fast


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_package_asset_root_with_templates(pkg_root: Path) -> Path:
    """Create a fake package mission root with 9 command-template files.

    Returns the missions directory path (suitable for SPEC_KITTY_TEMPLATE_ROOT).
    Command templates are multi-line realistic files (>10 lines each).
    """
    cmd_templates = pkg_root / "software-dev" / "command-templates"
    cmd_templates.mkdir(parents=True, exist_ok=True)

    # Create 9 realistic multi-line prompt-driven command templates.
    # Each file must have frontmatter-compatible content (no scripts: block).
    prompt_commands = [
        "specify",
        "plan",
        "tasks",
        "tasks-outline",
        "tasks-packages",
        "checklist",
        "analyze",
        "research",
        "charter",
    ]

    for cmd in prompt_commands:
        lines = [f"# Spec Kitty — {cmd}"]
        lines.append("")
        lines.append("You are a senior software architect.")
        lines.append("Follow these steps to complete the task.")
        lines.append("")
        for i in range(1, 20):
            lines.append(f"## Step {i}: Do important thing {i}")
            lines.append("")
            lines.append(f"Perform detailed analysis for step {i}.")
            lines.append(f"Consider edge cases in step {i}.")
            lines.append("")
        lines.append("---END---")
        content = "\n".join(lines)
        # Must have > 100 lines for the integration assertion
        assert len(content.splitlines()) >= 100, f"Test template for {cmd} must have >=100 lines, got {len(content.splitlines())}"
        (cmd_templates / f"{cmd}.md").write_text(content, encoding="utf-8")

    return pkg_root


# ---------------------------------------------------------------------------
# T013: _resolve_mission_command_templates_dir was removed in feature 076.
# The 4-tier resolution class (TestResolveMissionCommandTemplatesDir) is deleted.
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# T015: Integration test — hybrid install produces correct file types
# ---------------------------------------------------------------------------


class TestHybridInstallOutputShape:
    """Verify generate_all_shims produces the hybrid layout (thin CLI shims)."""

    def test_generate_all_shims_produces_thin_cli_shims(self, tmp_path: Path) -> None:
        """generate_all_shims() writes one thin shim file per CLI-driven command.

        The expected set is the shim registry's ``CLI_DRIVEN_COMMANDS``, so the
        census follows the registry instead of a hand-counted literal.
        """
        from specify_cli.core.agent_config import AgentConfig, save_agent_config
        from specify_cli.shims.generator import generate_all_shims
        from specify_cli.shims.registry import CLI_DRIVEN_COMMANDS

        project = tmp_path / "project"
        project.mkdir()
        (project / ".kittify").mkdir()

        # Configure only claude agent
        save_agent_config(project, AgentConfig(available=["claude"]))

        generate_all_shims(project)

        claude_dir = project / ".claude" / "commands"
        shim_files = list(claude_dir.glob("spec-kitty.*.md"))
        assert {f.stem.removeprefix("spec-kitty.") for f in shim_files} == set(CLI_DRIVEN_COMMANDS)

        for f in shim_files:
            lines = f.read_text().splitlines()
            assert len(lines) < 10, f"{f.name} is too long for a shim: {len(lines)} lines"

    def test_implement_md_is_thin_shim(self, tmp_path: Path) -> None:
        """spec-kitty.implement.md must be a thin shim (<=10 lines).

        The threshold accommodates the YAML frontmatter (``---``,
        ``description: ...``, ``---``) that the shim now emits so the
        slash-command picker UI has a real description to display.
        """
        from specify_cli.core.agent_config import AgentConfig, save_agent_config
        from specify_cli.shims.generator import generate_all_shims

        project = tmp_path / "project"
        project.mkdir()
        (project / ".kittify").mkdir()
        save_agent_config(project, AgentConfig(available=["claude"]))

        generate_all_shims(project)

        implement_file = project / ".claude" / "commands" / "spec-kitty.implement.md"
        assert implement_file.exists(), "spec-kitty.implement.md must exist"
        content = implement_file.read_text()
        lines = content.splitlines()
        assert len(lines) <= 10, f"spec-kitty.implement.md should be a thin shim (<=10 lines), got {len(lines)}"
        # The frontmatter must be on line 1 so Claude Code's picker can read it.
        assert lines[0] == "---"
        assert lines[1].startswith("description:")
        assert lines[2] == "---"
