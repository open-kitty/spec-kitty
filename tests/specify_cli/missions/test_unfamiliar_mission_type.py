"""A genuinely unfamiliar Mission Type is judged by what its definition declares.

Operator answer, 21 December 2026 (pre-PR review): Core's plan-filled-in check
must not depend on known Mission Type ids; it reads the requirements the
recorded definition declares, invents none where none are declared, and never
silently accepts an incomplete required output. Core also has no authority to
label a definition experimental or inferior by its id.

The qualifying type is ``field-survey`` (``tests/_support/mission_definition.py``):
its own step ids, prompts, templates and declared outputs, valid against the
closed-world reader, and not a renamed copy of any Open Packs definition.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from runtime.next.mission_definition import freeze_definition, load_mission_definition
from specify_cli.missions._substantive import describe_plan_gap, is_substantive
from tests._support.mission_definition import (
    UNFAMILIAR_MISSION_TYPE,
    record_mission_type,
    supply_mission_types,
    write_definition,
    write_unfamiliar_definition,
)

pytestmark = [pytest.mark.fast]

_COMPLETE_PLAN = """\
# Survey Design: River banks

## Sites

**Site Count**: Twelve bank sections along the lower river.
**Selection Rule**: Every second access point, starting at the weir.

## Instruments

| Instrument | Purpose |
|------------|---------|
| Turbidity meter | Water clarity at each section |
"""

_PLAN_KEEPING_A_PLACEHOLDER = """\
# Survey Design: River banks

## Sites

**Site Count**: Twelve bank sections along the lower river.
**Selection Rule**: [How sites are chosen]
"""

_PLAN_WITH_ONLY_EMPTIED_FIELDS = """\
# Survey Design: River banks

## Sites

**Site Count**:
**Selection Rule**: [to be decided]
"""


def _recorded_mission(tmp_path: Path) -> Path:
    """A Mission directory that recorded the unfamiliar definition at create."""
    mission_dir = tmp_path / "kitty-specs" / "river-survey"
    mission_dir.mkdir(parents=True)
    definition = write_unfamiliar_definition(tmp_path / "source" / UNFAMILIAR_MISSION_TYPE)
    record_mission_type(mission_dir, UNFAMILIAR_MISSION_TYPE, source=definition)
    return mission_dir


def _plan(mission_dir: Path, body: str) -> Path:
    plan = mission_dir / "plan.md"
    plan.write_text(body, encoding="utf-8")
    return plan


def test_a_complete_plan_meets_the_declared_requirement(tmp_path: Path) -> None:
    mission_dir = _recorded_mission(tmp_path)
    plan = _plan(mission_dir, _COMPLETE_PLAN)
    assert is_substantive(plan, "plan", mission_dir=mission_dir) is True


@pytest.mark.parametrize(
    ("body", "reason"),
    [
        (_PLAN_KEEPING_A_PLACEHOLDER, "**Selection Rule**: [How sites are chosen]"),
        (_PLAN_WITH_ONLY_EMPTIED_FIELDS, "no content of its own"),
    ],
    ids=["template-placeholder-kept", "fields-emptied"],
)
def test_an_incomplete_required_plan_is_not_accepted(tmp_path: Path, body: str, reason: str) -> None:
    mission_dir = _recorded_mission(tmp_path)
    plan = _plan(mission_dir, body)
    assert is_substantive(plan, "plan", mission_dir=mission_dir) is False
    gap = describe_plan_gap(plan, load_mission_definition(mission_dir / "mission-type"))
    assert gap is not None and reason in gap


def test_the_pristine_scaffold_is_not_accepted(tmp_path: Path) -> None:
    mission_dir = _recorded_mission(tmp_path)
    template = (tmp_path / "source" / UNFAMILIAR_MISSION_TYPE / "templates" / "design.md").read_text(encoding="utf-8")
    plan = _plan(mission_dir, template)
    assert is_substantive(plan, "plan", mission_dir=mission_dir) is False


def test_a_missing_required_plan_names_the_declaring_step(tmp_path: Path) -> None:
    mission_dir = _recorded_mission(tmp_path)
    gap = describe_plan_gap(mission_dir / "plan.md", load_mission_definition(mission_dir / "mission-type"))
    assert gap is not None and "'design'" in gap and "does not exist" in gap


def test_a_definition_that_declares_no_plan_requirement_gets_none_invented(tmp_path: Path) -> None:
    mission_dir = tmp_path / "kitty-specs" / "bare"
    mission_dir.mkdir(parents=True)
    source = write_definition(tmp_path / "source" / "bare-survey", "bare-survey", ("walk", "write-up"))
    freeze_definition(load_mission_definition(source), mission_dir, {"source": "project", "location": ".kittify/mission-types/bare-survey"})
    plan = _plan(mission_dir, "# Notes\n")
    assert is_substantive(plan, "plan", mission_dir=mission_dir) is True


def test_without_a_recorded_definition_the_plan_is_not_accepted(tmp_path: Path) -> None:
    plan = _plan(tmp_path, _COMPLETE_PLAN)
    assert is_substantive(plan, "plan", mission_dir=tmp_path) is False


@pytest.mark.parametrize("mission_type", ["research", "documentation", UNFAMILIAR_MISSION_TYPE])
def test_mission_type_show_labels_no_definition_experimental(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mission_type: str) -> None:
    """Core does not judge a supplied definition by its id (no experimental label)."""
    from specify_cli.cli.commands import mission_type as mission_type_module

    (tmp_path / ".kittify").mkdir()
    if mission_type == UNFAMILIAR_MISSION_TYPE:
        write_unfamiliar_definition(tmp_path / ".kittify" / "mission-types" / mission_type)
    else:
        supply_mission_types(tmp_path, (mission_type,))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(mission_type_module, "locate_project_root", lambda *_a, **_k: tmp_path, raising=False)

    result = CliRunner().invoke(mission_type_module.app, ["show", mission_type])

    assert result.exit_code == 0, result.output
    assert "experimental" not in result.output.lower()
    json_result = CliRunner().invoke(mission_type_module.app, ["show", mission_type, "--json"])
    assert json_result.exit_code == 0, json_result.output
    assert json.loads(json_result.output)["id"] == mission_type


_COMPLETE_BRIEF = """\
# Survey Brief: River banks

## Functional Requirements

- **FR-001**: The survey establishes bank erosion at each visited section.
"""


def _git(repo: Path, *args: str) -> None:
    import subprocess

    subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True)


def _setup_plan(repo: Path, handle: str) -> dict[str, object]:
    import os
    from unittest.mock import patch

    from specify_cli.cli.commands.agent import mission as mission_module

    with (
        patch.dict(os.environ, {"SPEC_KITTY_ALLOW_PROTECTED_BRANCH_COMMITS": "1"}),
        patch.object(mission_module, "locate_project_root", return_value=repo),
        patch.object(mission_module, "get_main_repo_root", return_value=repo),
        patch.object(mission_module, "_enforce_git_preflight"),
        patch.object(mission_module, "_show_branch_context", return_value=("main", "main")),
        patch.object(mission_module, "get_current_branch", return_value="main"),
        patch.object(mission_module, "_resolve_feature_target_branch", return_value="main"),
    ):
        result = CliRunner().invoke(mission_module.app, ["setup-plan", "--json", "--mission", handle], catch_exceptions=False)
    output = result.output
    payload: dict[str, object] = json.loads(output[output.find("{") : output.rfind("}") + 1])
    return payload


@pytest.mark.git_repo
@pytest.mark.integration
def test_setup_plan_judges_an_unfamiliar_type_by_its_declared_plan(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """setup-plan scaffolds, blocks on an incomplete plan, and commits a complete one (no id rule)."""
    from contextlib import chdir

    from specify_cli.core.mission_creation import create_mission_core

    import subprocess

    subprocess.run(["git", "init", "-b", "main"], cwd=tmp_path, capture_output=True, check=True)
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Test")
    write_unfamiliar_definition(tmp_path / ".kittify" / "mission-types" / UNFAMILIAR_MISSION_TYPE)
    (tmp_path / "kitty-specs").mkdir()
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-m", "init")
    with chdir(tmp_path):
        result = create_mission_core(
            tmp_path,
            "river-survey",
            mission=UNFAMILIAR_MISSION_TYPE,
            friendly_name="River Survey",
            purpose_tldr="Survey the river banks for erosion.",
            purpose_context="The survey records bank erosion so the river trust can plan repairs.",
        )
    mission_dir = result.feature_dir
    handle = mission_dir.name
    (mission_dir / "spec.md").write_text(_COMPLETE_BRIEF, encoding="utf-8")
    _git(tmp_path, "add", str(mission_dir / "spec.md"))
    _git(tmp_path, "commit", "-m", "brief")

    scaffolded = _setup_plan(tmp_path, handle)
    assert scaffolded.get("scaffold_only") is True, scaffolded

    (mission_dir / "plan.md").write_text(_PLAN_KEEPING_A_PLACEHOLDER, encoding="utf-8")
    blocked = _setup_plan(tmp_path, handle)
    assert blocked.get("result") == "blocked", blocked
    assert "[How sites are chosen]" in str(blocked.get("blocked_reason")), blocked

    (mission_dir / "plan.md").write_text(_COMPLETE_PLAN, encoding="utf-8")
    completed = _setup_plan(tmp_path, handle)
    assert completed.get("result") == "success", completed
    assert completed.get("phase_complete") is True, completed
