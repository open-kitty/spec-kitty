"""``rendering_inputs`` names only the agent configuration (FR-001).

Command rendering depends on which agents are configured; no governance file
(an activation ledger or a charter pointer) is a rendering input, so a
governance file Core no longer reads cannot change rendering identity.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from specify_cli.core.agent_config import AgentConfigError
from specify_cli.skills.command_renderer import rendering_inputs

pytestmark = [pytest.mark.fast]


def _project(tmp_path: Path) -> Path:
    (tmp_path / ".kittify").mkdir()
    (tmp_path / ".kittify" / "config.yaml").write_text("{}\n", encoding="utf-8")
    return tmp_path


def test_rendering_inputs_are_the_agent_configuration(tmp_path: Path) -> None:
    project = _project(tmp_path)

    assert rendering_inputs(project) == (project / ".kittify" / "config.yaml",)


def test_a_governance_file_is_not_a_rendering_input(tmp_path: Path) -> None:
    project = _project(tmp_path)
    charter = project / ".kittify" / "charter"
    charter.mkdir()
    (charter / "activation.yaml").write_text("activated_tactics: not-a-list\n", encoding="utf-8")
    (charter / "charter.yaml").write_text("{}\n", encoding="utf-8")

    assert rendering_inputs(project) == (project / ".kittify" / "config.yaml",)


def test_a_malformed_agent_configuration_is_refused(tmp_path: Path) -> None:
    project = _project(tmp_path)
    (project / ".kittify" / "config.yaml").write_text("agents: 3\n", encoding="utf-8")

    with pytest.raises(AgentConfigError):
        rendering_inputs(project)
