"""``spec-kitty config --show-origin``: where a Mission's templates come from, through the command.

The origin listing itself is covered in ``test_template_origins.py``; these tests
cover what the command adds: resolving ``--mission`` to the Mission whose recorded
definition is listed, refusing a Mission it cannot find, and never honouring a
version pin in silence.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
import typer
from typer.testing import CliRunner

from specify_cli.cli.commands.config_cmd import config
from tests._support.mission_definition import record_mission_type

pytestmark = [pytest.mark.unit]

_SLUG = "origin-demo-01MA3P9W"
_MISSION_ID = "01MA3P9WK5ZC2000000000000A"


def _app() -> typer.Typer:
    app = typer.Typer()
    app.command()(config)
    return app


def _project(tmp_path: Path) -> Path:
    project = tmp_path / "project"
    (project / ".kittify").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(project)], check=True)
    mission_dir = project / "kitty-specs" / _SLUG
    mission_dir.mkdir(parents=True)
    meta = {"mission_id": _MISSION_ID, "mission_slug": _SLUG, "mission_type": "software-dev", "target_branch": "main"}
    (mission_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    record_mission_type(mission_dir)
    return project


def _run(project: Path, monkeypatch: pytest.MonkeyPatch, *args: str) -> tuple[int, str]:
    monkeypatch.chdir(project)
    result = CliRunner().invoke(_app(), list(args), terminal_width=400)
    return result.exit_code, result.output


def test_a_mission_lists_the_templates_its_recorded_definition_carries(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project = _project(tmp_path)

    code, output = _run(project, monkeypatch, "--show-origin", "--mission", _SLUG)

    assert code == 0, output
    assert "plan-template.md" in output
    assert "recorded" in output
    assert f"kitty-specs/{_SLUG}/mission-type/templates/plan-template.md" in output


def test_a_project_override_file_is_not_named_as_a_source(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Ruling (b): the override tier is retired; the recorded copy is the source and the user's file is left alone."""
    project = _project(tmp_path)
    override = project / ".kittify" / "overrides" / "templates" / "plan-template.md"
    override.parent.mkdir(parents=True)
    override.write_text("# ours\n", encoding="utf-8")

    code, output = _run(project, monkeypatch, "--show-origin", "--mission", _SLUG)

    assert code == 0, output
    assert ".kittify/overrides" not in output
    assert f"kitty-specs/{_SLUG}/mission-type/templates/plan-template.md" in output
    assert override.read_text(encoding="utf-8") == "# ours\n"


def test_an_unknown_mission_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project = _project(tmp_path)

    code, output = _run(project, monkeypatch, "--show-origin", "--mission", "no-such-mission")

    assert code == 1
    assert "no-such-mission" in output
    assert "Template Origins" not in output


def test_a_version_pin_is_never_honoured_in_silence(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project = _project(tmp_path)
    (project / ".kittify" / "config.yaml").write_text("runtime:\n  pin_version: 3.0.0\n", encoding="utf-8")

    with pytest.warns(UserWarning, match=r"pin_version=3\.0\.0 .*will NOT be honored"):
        code, output = _run(project, monkeypatch, "--show-origin")

    assert code == 0, output
