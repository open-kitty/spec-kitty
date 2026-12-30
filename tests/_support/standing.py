"""Status rows as the read service serves them for a Mission recorded from the pinned Open Packs software-dev.

A served row carries where its work package stands towards incorporation, decided from the recorded lifecycle
(``specify_cli.status.standing``). A test that hands rows to consolidation, a lane check or acceptance builds
them here, so the standing is the one the production rule gives for that state and never a second table.
"""

from __future__ import annotations

import functools
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from specify_cli.status import INCORPORATION_KEY
from specify_cli.status.standing import Standing, standing_of
from tests._support.mission_definition import pinned_definitions

if TYPE_CHECKING:
    from runtime.next.lifecycle_definition import RecordedLifecycle


@functools.cache
def pinned_lifecycle() -> RecordedLifecycle:
    """The work-package lifecycle the pinned software-dev declares."""
    from runtime.next.lifecycle_definition import work_package_lifecycle
    from runtime.next.mission_definition import load_mission_definition

    lifecycle = work_package_lifecycle(load_mission_definition(pinned_definitions() / "software-dev"))
    assert lifecycle is not None
    return lifecycle


def standing_in(state: str) -> Standing:
    """The standing the pinned lifecycle gives a work package in *state*."""
    return standing_of(pinned_lifecycle(), state)


def served_row(state: str, **fields: Any) -> dict[str, Any]:
    """One work package's row in *state*, with any further *fields*."""
    return {"lane": state, INCORPORATION_KEY: standing_in(state).value, **fields}


def served_rows(states: Mapping[str, str]) -> dict[str, dict[str, Any]]:
    """The rows of the work packages in *states* (``{wp_id: state}``)."""
    return {wp_id: served_row(state) for wp_id, state in states.items()}
