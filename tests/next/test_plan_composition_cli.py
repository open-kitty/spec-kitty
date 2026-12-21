"""A populated built-in plan advances through its four real CLI actions."""

import json
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from specify_cli import app
from tests.next.test_next_command_integration import _scaffold_project

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]


_FILLED_PLAN = """\
# Implementation Plan

## Technical Context
Language/Version: Python 3.11
Primary Dependencies: typer, rich
Storage: filesystem
"""


def _scaffold_mission(tmp_path: Path, slug: str, *, mission_type: str = "software-dev", filled_plan: bool = False) -> Path:
    """A project with one Mission recording its pinned definition (FR-003), optionally with a filled plan."""
    root = _scaffold_project(tmp_path, mission_slug=slug, mission_type=mission_type)
    if filled_plan:
        (root / "kitty-specs" / slug / "plan.md").write_text(_FILLED_PLAN, encoding="utf-8")
    return root


def test_populated_plan_advances_without_profile_overrides(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    slug = "plan-composition-regression"
    root = _scaffold_mission(tmp_path, slug, mission_type="plan", filled_plan=True)
    mission_dir = root / "kitty-specs" / slug
    (mission_dir / "spec.md").write_text(
        "# Plan problem\n\n## Functional Requirements\n\n- **FR-001**: Choose a reversible integration order.\n",
        encoding="utf-8",
    )
    (mission_dir / "research.md").write_text("# Research\n\nSource-backed alternatives.\n", encoding="utf-8")
    subprocess.run(["git", "add", str(mission_dir.relative_to(root))], cwd=root, check=True)
    subprocess.run(["git", "commit", "-qm", "populated planning artifacts"], cwd=root, check=True)
    monkeypatch.chdir(root)

    observed = []
    for expected in ("specify", "research", "plan", "review"):
        result = CliRunner().invoke(app, ["next", "--agent", "codex", "--mission", slug, "--result", "success", "--json"])
        assert result.exit_code == 0, result.output
        payload = json.loads(result.stdout)
        assert payload["kind"] == "step", payload
        assert payload["action"] == expected, payload
        assert payload["guard_failures"] == [], payload
        observed.append(payload["action"])
    assert observed == ["specify", "research", "plan", "review"]
