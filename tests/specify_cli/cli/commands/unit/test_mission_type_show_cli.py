"""CLI tests for ``mission-type show`` over a supplied Mission Type definition.

Core defines no Mission Type (FR-003): ``show`` reads the definition the project
supplies in ``.kittify/mission-types/<id>/`` and reports its steps, expected
artifacts and path conventions. The charter-resolved ``template_set`` mapping,
the org-layer ``source_layer`` and the action-sequence checks these tests once
covered left with the charter (FR-001).

Owner: ``src/specify_cli/cli/commands/mission_type.py`` (``show_mission_type``).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from runtime.next.mission_definition import load_mission_definition
from specify_cli.cli.commands.mission_type import app as mission_type_app
from tests._support.mission_definition import PINNED_DEFINITIONS, supply_mission_types

runner = CliRunner()

pytestmark = [pytest.mark.unit, pytest.mark.fast]


@pytest.fixture()
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A project that supplies the pinned software-dev definition."""
    (tmp_path / ".kittify").mkdir()
    supply_mission_types(tmp_path, ("software-dev",))
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_show_json_reports_the_supplied_definition(project: Path) -> None:
    """``--json`` carries the definition's steps in its own order and its declared artifacts."""
    definition = load_mission_definition(PINNED_DEFINITIONS / "software-dev")
    result = runner.invoke(mission_type_app, ["show", "software-dev", "--json"])
    assert result.exit_code == 0, result.output
    data = json.loads(result.output.strip())
    assert data["id"] == "software-dev"
    assert data["steps"] == [step.id for step in definition.steps]
    assert "spec.md" in data["expected_artifacts"] and "plan.md" in data["expected_artifacts"]
    assert data["expected_artifacts"] == sorted(data["expected_artifacts"])
    assert isinstance(data["path_conventions"], dict)
    assert Path(data["path"]) == project / ".kittify" / "mission-types" / "software-dev"


def test_show_panel_lists_the_steps(project: Path) -> None:
    """The human panel names every step of the supplied definition."""
    result = runner.invoke(mission_type_app, ["show", "software-dev"])
    assert result.exit_code == 0, result.output
    assert "Steps:" in result.output
    for step_id in ("specify", "plan", "implement", "review"):
        assert f"• {step_id} " in result.output


def test_show_refuses_a_type_the_project_does_not_supply(project: Path) -> None:
    """A Mission Type with no supplied definition exits 1 cleanly; none is built in."""
    result = runner.invoke(mission_type_app, ["show", "research"])
    assert result.exit_code == 1, result.output
    assert isinstance(result.exception, SystemExit)
    assert "Mission Type not supplied" in result.output


def test_show_exits_cleanly_for_an_unreadable_definition(project: Path) -> None:
    """An unreadable supplied definition exits 1 with a message, never a traceback."""
    broken = project / ".kittify" / "mission-types" / "broken"
    broken.mkdir(parents=True)
    (broken / "broken.mission-type.yaml").write_text("id: [not, a, string\n", encoding="utf-8")
    result = runner.invoke(mission_type_app, ["show", "broken"])
    assert result.exit_code == 1, result.output
    assert isinstance(result.exception, SystemExit), repr(result.exception)
    assert "Error reading Mission Type 'broken'" in result.output


def _break(project: Path, type_id: str) -> None:
    broken = project / ".kittify" / "mission-types" / type_id
    broken.mkdir(parents=True)
    (broken / f"{type_id}.mission-type.yaml").write_text("id: [not, a, string\n", encoding="utf-8")


def test_list_json_names_each_supplied_type_and_any_that_cannot_be_read(project: Path) -> None:
    """``list --json`` reports every supplied definition; an unreadable one is named with its error, not dropped."""
    _break(project, "broken")
    result = runner.invoke(mission_type_app, ["list", "--json"])
    assert result.exit_code == 0, result.output
    rows = {row["id"]: row for row in json.loads(result.output)["mission_types"]}
    assert set(rows) == {"software-dev", "broken"}
    assert rows["software-dev"]["error"] is None and rows["software-dev"]["title"]
    assert rows["broken"]["title"] is None and rows["broken"]["error"]


def test_list_says_plainly_when_the_project_supplies_none(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """No built-in type is listed in place of a supplied one (FR-003)."""
    (tmp_path / ".kittify").mkdir()
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(mission_type_app, ["list"])
    assert result.exit_code == 0, result.output
    assert "supplies no Mission Type" in result.output
    assert "software-dev" not in result.output


def test_list_marks_an_unreadable_definition_in_the_human_listing(project: Path) -> None:
    _break(project, "broken")
    result = runner.invoke(mission_type_app, ["list"], terminal_width=400)
    assert result.exit_code == 0, result.output
    assert "software-dev" in result.output
    assert "broken (unreadable:" in result.output


def test_info_refuses_an_unsupplied_type_and_lists_what_is_supplied(project: Path) -> None:
    result = runner.invoke(mission_type_app, ["info", "research"])
    assert result.exit_code == 1, result.output
    assert "Mission Type not supplied" in result.output
    assert "• software-dev" in result.output


def test_info_exits_cleanly_for_an_unreadable_definition(project: Path) -> None:
    _break(project, "broken")
    result = runner.invoke(mission_type_app, ["info", "broken"])
    assert result.exit_code == 1, result.output
    assert isinstance(result.exception, SystemExit), repr(result.exception)
    assert "Error reading Mission Type 'broken'" in result.output


def test_info_shows_the_supplied_definition(project: Path) -> None:
    result = runner.invoke(mission_type_app, ["info", "software-dev"])
    assert result.exit_code == 0, result.output
    assert "Mission Type · software-dev" in result.output
