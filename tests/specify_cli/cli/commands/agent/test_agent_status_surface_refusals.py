"""``agent status validate``, ``doctor`` and ``lifecycle`` on a Mission with no ledger (WP06, FR-004).

None of them reads it as an empty history: they exit 1 with a structured error,
a ``{"error": ...}`` envelope under ``--json``, and never let the refusal escape as a traceback.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from tests._support.default_ledger import use_empty_services
from tests.lane_test_utils import write_mission_meta

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

SLUG = "no-ledger-demo"


@pytest.mark.parametrize("json_output", [True, False], ids=["json", "human"])
@pytest.mark.parametrize("command", ["validate", "doctor", "lifecycle"])
def test_a_mission_without_a_ledger_is_a_structured_refusal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, command: str, json_output: bool) -> None:
    from specify_cli.cli.commands.agent.status import app

    mission_dir = tmp_path / "kitty-specs" / SLUG
    (mission_dir / "tasks").mkdir(parents=True)
    write_mission_meta(mission_dir)
    (tmp_path / ".kittify").mkdir()
    use_empty_services()
    monkeypatch.chdir(tmp_path)

    result = CliRunner().invoke(app, [command, "--mission", SLUG, *(["--json"] if json_output else [])])

    assert isinstance(result.exception, SystemExit), repr(result.exception)
    assert result.exit_code == 1, result.output
    assert "MISSION_LEDGER_NOT_FOUND" in result.output, result.output
    if json_output:
        json.loads(result.output)
