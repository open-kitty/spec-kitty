"""Where Core reads a template from: only the Mission's recorded definition.

Backs ``spec-kitty config --show-origin``. The project override tier
(``.kittify/overrides/...``) is retired (Operator ruling (b)): an override file is
neither read nor named as a source, and it is left exactly as the user wrote it.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from specify_cli.runtime.resolver import ResolutionTier, resolve_template
from specify_cli.runtime.show_origin import collect_origins
from tests._support.mission_definition import record_mission_type

pytestmark = [pytest.mark.unit, pytest.mark.fast]

_OVERRIDE_TEXT = "# mine\n"


def _mission(project: Path) -> Path:
    mission_dir = project / "kitty-specs" / "m1"
    mission_dir.mkdir(parents=True)
    record_mission_type(mission_dir)
    return mission_dir


def _override(project: Path, relative: str) -> Path:
    override = project / ".kittify" / "overrides" / relative
    override.parent.mkdir(parents=True)
    override.write_text(_OVERRIDE_TEXT, encoding="utf-8")
    return override


def test_the_recorded_definition_supplies_a_template(tmp_path: Path) -> None:
    mission_dir = _mission(tmp_path)

    result = resolve_template("plan-template.md", mission_dir)

    assert result.tier is ResolutionTier.RECORDED
    assert result.path == mission_dir / "mission-type" / "templates" / "plan-template.md"


@pytest.mark.parametrize("relative", ["missions/software-dev/templates/plan-template.md", "templates/plan-template.md"])
def test_a_project_override_file_is_neither_read_nor_touched(tmp_path: Path, relative: str) -> None:
    mission_dir = _mission(tmp_path)
    override = _override(tmp_path, relative)

    result = resolve_template("plan-template.md", mission_dir)
    entries = collect_origins(tmp_path, mission_dir=mission_dir)

    assert result.path == mission_dir / "mission-type" / "templates" / "plan-template.md"
    assert all(entry.resolved_path != override for entry in entries)
    assert override.read_text(encoding="utf-8") == _OVERRIDE_TEXT


def test_a_template_only_an_override_carries_is_not_found(tmp_path: Path) -> None:
    mission_dir = _mission(tmp_path)
    _override(tmp_path, "templates/only-mine.md")

    with pytest.raises(FileNotFoundError, match="not in the recorded definition of m1"):
        resolve_template("only-mine.md", mission_dir)
    assert ("template", "only-mine.md") not in {(entry.asset_type, entry.name) for entry in collect_origins(tmp_path, mission_dir=mission_dir)}


def test_origins_name_the_recorded_source_and_say_plainly_when_there_is_none(tmp_path: Path) -> None:
    mission_dir = _mission(tmp_path)

    entries = {(entry.asset_type, entry.name): entry for entry in collect_origins(tmp_path, mission_dir=mission_dir)}

    assert entries[("template", "plan-template.md")].tier == "recorded"
    none = entries[("command", "(none)")]
    assert none.resolved_path is None and "recorded definition of m1" in str(none.error)


def test_origins_without_a_mission_list_nothing(tmp_path: Path) -> None:
    _override(tmp_path, "templates/spec-template.md")

    entries = collect_origins(tmp_path)

    assert [(entry.asset_type, entry.name, entry.tier) for entry in entries] == [("template", "(none)", None), ("command", "(none)", None)]
    assert all("--mission" in str(entry.error) for entry in entries)
