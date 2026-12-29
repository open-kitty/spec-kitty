"""The stored-row parser treats every registered authoritative event type as non-lane (#4897, #4993).

Only a ledger an earlier release committed holds these rows; a reader that took one for a lane move
would refuse the whole file.
"""

from __future__ import annotations

import pytest

from specify_cli.status.lifecycle_events import (
    AUTHORITATIVE_NON_LANE_EVENT_TYPES,
    is_authoritative_non_lane_event_type,
)
from specify_cli.status.store import is_non_lane_event

pytestmark = [pytest.mark.integration, pytest.mark.regression]


@pytest.mark.parametrize("event_type", sorted(AUTHORITATIVE_NON_LANE_EVENT_TYPES))
def test_registry_members_are_non_lane_rows(event_type: str) -> None:
    row = {"event_id": "01REGISTRYAGREEMENTTEST00", "event_type": event_type, "payload": {}}

    assert is_authoritative_non_lane_event_type(event_type) is True
    assert is_non_lane_event(row) is True


def test_an_unregistered_event_type_is_a_non_lane_row_too() -> None:
    """#4993: a type the parser has never seen is skipped, not refused; no registry update is required."""
    row = {"event_id": "01UNKNOWNEVENTTYPETEST000", "event_type": "SomeFutureUnregisteredEvent", "payload": {}}

    assert is_authoritative_non_lane_event_type(row["event_type"]) is False
    assert is_non_lane_event(row) is True


def test_registry_contains_all_five_documented_decision_point_types() -> None:
    """Pins the WP02 floor: the registry contains at least the five
    ``DecisionPoint*`` types named in #4897 and in
    ``status/store.py``'s historical comment.
    """
    expected = {
        "DecisionPointOpened",
        "DecisionPointResolved",
        "DecisionPointDeferred",
        "DecisionPointCanceled",
        "DecisionPointWidened",
    }
    assert expected <= AUTHORITATIVE_NON_LANE_EVENT_TYPES
