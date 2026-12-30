"""Status rows as the read service serves them for a Mission recorded from the pinned Open Packs software-dev.

A served row carries where its work package stands towards incorporation, decided from the recorded lifecycle
(``specify_cli.status.standing``). A test that hands rows to consolidation, a lane check or acceptance builds
them here, so the standing is the one the production rule gives for that state and never a second table.
"""

from __future__ import annotations

import functools
from collections.abc import Collection, Mapping, Sequence
from typing import TYPE_CHECKING, Any

from specify_cli.status import INCORPORATION_KEY, STAGE_KEY, WorkStates, work_states
from specify_cli.status.standing import Standing, WorkStage, stage_of, standing_of
from tests._support.mission_definition import pinned_definitions

if TYPE_CHECKING:
    from runtime.next.lifecycle_definition import MissionWork, RecordedLifecycle
    from specify_cli.acceptance.summary_core import WorkPackageState


@functools.cache
def pinned_lifecycle() -> RecordedLifecycle:
    """The work-package lifecycle the pinned software-dev declares."""
    from runtime.next.lifecycle_definition import work_package_lifecycle
    from runtime.next.mission_definition import load_mission_definition

    lifecycle = work_package_lifecycle(load_mission_definition(pinned_definitions() / "software-dev"))
    assert lifecycle is not None
    return lifecycle


@functools.cache
def pinned_work() -> MissionWork:
    """What the steps of the pinned software-dev do with a work package."""
    from runtime.next.lifecycle_definition import mission_work
    from runtime.next.mission_definition import load_mission_definition

    return mission_work(load_mission_definition(pinned_definitions() / "software-dev"))


@functools.cache
def foundation_work_states() -> WorkStates:
    """What each state of the pinned software-dev means for a work window."""
    return work_states(pinned_work())


#: The states the foundation lifecycle lands work from: a move into one is an acceptance.
FOUNDATION_ACCEPTING = frozenset({"approved"})


def standing_in(state: str) -> Standing:
    """The standing the pinned lifecycle gives a work package in *state*."""
    return standing_of(pinned_lifecycle(), state)


def stage_in(state: str) -> WorkStage | None:
    """The stage the pinned software-dev gives a work package in *state*; none for one never seeded."""
    return stage_of(pinned_work(), state, standing_in(state)) if state in pinned_lifecycle().state_ids else None


def served_row(state: str, **fields: Any) -> dict[str, Any]:
    """One work package's row in *state*, with any further *fields*."""
    stage = stage_in(state)
    return {"lane": state, INCORPORATION_KEY: standing_in(state).value, **({STAGE_KEY: stage.value} if stage is not None else {}), **fields}


def served_rows(states: Mapping[str, str]) -> dict[str, dict[str, Any]]:
    """The rows of the work packages in *states* (``{wp_id: state}``)."""
    return {wp_id: served_row(state) for wp_id, state in states.items()}


def work_package_states(states: Mapping[str, Sequence[str]], *, operator_reason: Collection[str] = ()) -> list[WorkPackageState]:
    """Acceptance's record of each work package in *states* (``{state: [wp_id]}``); an operator ended the ones in *operator_reason*."""
    from specify_cli.acceptance.summary_core import WorkPackageState

    return [
        WorkPackageState(
            work_package_id=wp_id,
            lane=state,
            title=wp_id,
            path=f"tasks/{wp_id}.md",
            has_lane_entry=True,
            latest_lane=state,
            metadata={"agent": "test-agent"},
            has_operator_provenance=wp_id in operator_reason,
            standing=standing_in(state),
        )
        for state, wp_ids in states.items()
        for wp_id in wp_ids
    ]
