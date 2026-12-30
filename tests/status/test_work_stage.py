"""How far along a work package is, from what the Mission's steps do in its state, whatever the state is called."""

from __future__ import annotations

from pathlib import Path

import pytest

from runtime.next.lifecycle_definition import MissionWork, mission_work
from runtime.next.mission_definition import frozen_definition, load_mission_definition
from specify_cli.status.standing import WorkStage, stage_of, standing_of
from tests._support.mission_definition import pinned_definitions, record_renamed

pytestmark = [pytest.mark.fast]

_RESEARCH = Path(__file__).resolve().parents[1] / "next" / "fixtures" / "lifecycles" / "research-inquiry" / "lifecycles"
_FOUNDATION_STAGES = {
    "planned": WorkStage.NOT_STARTED,
    "claimed": WorkStage.CLAIMED,
    "in_progress": WorkStage.WORKING,
    "for_review": WorkStage.WAITING,
    "in_review": WorkStage.REVIEWING,
    "approved": WorkStage.APPROVED,
    "done": WorkStage.FINISHED,
    "blocked": WorkStage.HELD,
    "canceled": WorkStage.DROPPED,
}


def _stages(work: MissionWork) -> dict[str, WorkStage]:
    assert work.lifecycle is not None
    return {state.id: stage_of(work, state.id, standing_of(work.lifecycle, state.id)) for state in work.lifecycle.states}


def test_the_foundation_software_dev_gives_each_of_its_states_a_stage() -> None:
    assert _stages(mission_work(load_mission_definition(pinned_definitions() / "software-dev"))) == _FOUNDATION_STAGES


def test_the_stage_follows_the_state_when_every_state_has_another_name(tmp_path: Path) -> None:
    """Swapped as well as foreign: ``done`` is what the claimed work is called here."""
    names = {state: f"x-{state}" for state in _FOUNDATION_STAGES} | {"claimed": "done", "done": "claimed"}
    record_renamed(tmp_path, names)
    definition = frozen_definition(tmp_path)
    assert definition is not None

    assert _stages(mission_work(definition)) == {names[state]: stage for state, stage in _FOUNDATION_STAGES.items()}


def test_a_lifecycle_whose_steps_move_no_work_says_only_what_started_and_what_ended(tmp_path: Path) -> None:
    import shutil

    directory = tmp_path / "architectural-research"
    shutil.copytree(_RESEARCH.parent / "missions" / "architectural-research", directory)
    shutil.copytree(_RESEARCH, directory / "lifecycles")
    shutil.copytree(_RESEARCH.parent / "guards", directory / "guards")

    assert _stages(mission_work(load_mission_definition(directory))) == {
        "proposed": WorkStage.NOT_STARTED,
        "investigating": WorkStage.UNDER_WAY,
        "challenged": WorkStage.UNDER_WAY,
        "accepted": WorkStage.FINISHED,
        "rejected": WorkStage.FINISHED,
    }
