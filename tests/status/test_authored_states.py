"""A Work Package stands in any state its Mission's lifecycle names (#8712).

``Lane`` keeps the names Core still spells; every other valid Events ``StateName`` is a value of
the same type, so an authored state is read, compared and shown like a declared one.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from specify_cli.status import get_wp_lane
from specify_cli.status.models import Lane, get_all_lanes
from specify_cli.status.store import read_events
from specify_cli.status.wp_state import state_label, wp_state_for
from tests._support.status_seed import seed_status_rows

pytestmark = [pytest.mark.unit, pytest.mark.fast]


def test_an_authored_state_is_one_value_per_name_and_is_not_listed_as_cores() -> None:
    hung = Lane("being-hung")

    assert hung is Lane("being-hung")
    assert hung == "being-hung" and hung.value == "being-hung" and str(hung) == str(Lane("being-hung"))
    assert hung is not Lane("hung")
    assert hung not in get_all_lanes()


@pytest.mark.parametrize("name", ["", " ", "two words", "tab\tbed", "bell\x07", "zero\u200bwidth", "x" * 65, 7, None])
def test_what_the_events_contract_does_not_accept_as_a_state_name_is_refused(name: object) -> None:
    with pytest.raises(ValueError, match="is not a valid Lane"):
        Lane(name)


def test_a_name_at_the_contracts_length_limit_is_accepted() -> None:
    assert Lane("é" * 64).value == "é" * 64


def test_an_authored_state_is_shown_under_its_own_name() -> None:
    state = wp_state_for("being-hung")

    assert state.lane is Lane("being-hung")
    assert state_label(state.lane) == "Being Hung"


def test_the_events_services_record_and_serve_an_authored_state(tmp_path: Path) -> None:
    """The write service takes a state Core has no name for, and the read service serves it back unchanged."""
    mission_dir = tmp_path / "kitty-specs" / "001-museum"
    mission_dir.mkdir(parents=True)
    seed_status_rows(
        mission_dir,
        [
            {"wp_id": "WP01", "from_lane": "genesis", "to_lane": "in-its-crate"},
            {"wp_id": "WP01", "from_lane": "in-its-crate", "to_lane": "being-hung"},
        ],
    )

    assert get_wp_lane(mission_dir, "WP01") == Lane("being-hung")
    assert [(event.from_lane, event.to_lane) for event in read_events(mission_dir)][-1] == (Lane("in-its-crate"), Lane("being-hung"))
