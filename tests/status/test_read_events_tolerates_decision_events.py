"""FR-010: the parser of a stored ``status.events.jsonl`` skips rows that are not lane transitions.

Earlier releases wrote lane transitions (``wp_id``, ``from_lane``, ``to_lane``) and Mission-level rows (an
``event_type``, for example ``DecisionPointOpened``) to one file. The parser discriminates on the PRESENCE of
``event_type``, not on a list of values, and still fails loud on a malformed lane row that has neither key.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from specify_cli.status.models import StatusEvent
from specify_cli.status.store import StoreError, read_events_from_text

pytestmark = [pytest.mark.unit]


def _parse(events: list[dict[str, Any]]) -> list[StatusEvent]:
    parsed: list[StatusEvent] = read_events_from_text(Path("feature"), "".join(json.dumps(event, sort_keys=True) + "\n" for event in events))
    return parsed


def _make_lane_event(event_id: str, wp_id: str, to_lane: str = "claimed") -> dict[str, Any]:
    return {
        "event_id": event_id,
        "mission_slug": "demo",
        "wp_id": wp_id,
        "from_lane": "planned",
        "to_lane": to_lane,
        "at": "2026-04-27T12:00:00+00:00",
        "actor": "test",
        "force": False,
        "execution_mode": "worktree",
    }


def _make_decision_opened(event_id: str) -> dict[str, Any]:
    # canonical-event-exempt(exception-flow): a Decision Moment Protocol wire shape from another subsystem that read_events must TOLERATE (skip); not a lane payload
    return {
        "event_id": event_id,
        "event_type": "DecisionPointOpened",
        "at": "2026-04-27T11:00:00+00:00",
        "payload": {
            "decision_point_id": "01TESTDECISION0000000000",
            "mission_slug": "demo",
            "input_key": "demo_question",
            "question": "demo?",
        },
    }


def _make_decision_resolved(event_id: str) -> dict[str, Any]:
    # canonical-event-exempt(exception-flow): a Decision Moment Protocol wire shape from another subsystem that read_events must TOLERATE (skip); not a lane payload
    return {
        "event_id": event_id,
        "event_type": "DecisionPointResolved",
        "at": "2026-04-27T11:30:00+00:00",
        "payload": {
            "decision_point_id": "01TESTDECISION0000000000",
            "mission_slug": "demo",
            "final_answer": "yes",
        },
    }


def test_read_events_skips_decision_point_events_returns_lane_events() -> None:
    """Mixed event log: skip DecisionPoint events, preserve lane events in order."""
    events: list[dict[str, Any]] = [
        _make_decision_opened("01EVT0001"),
        _make_lane_event("01EVT0002", "WP01"),
        _make_decision_resolved("01EVT0003"),
        _make_lane_event("01EVT0004", "WP02"),
    ]
    result = _parse(events)

    assert len(result) == 2, [e.event_id for e in result]
    assert [e.event_id for e in result] == ["01EVT0002", "01EVT0004"]
    assert [e.wp_id for e in result] == ["WP01", "WP02"]


def test_read_events_with_only_decision_events_returns_empty() -> None:
    """Decision-only event log returns empty list (no lane transitions to surface)."""
    assert _parse([_make_decision_opened("01EVT0001"), _make_decision_resolved("01EVT0002")]) == []


def test_read_events_skips_retrospective_lifecycle_type_events() -> None:
    """Retrospective lifecycle records share status.events.jsonl but are not lanes."""
    result = _parse([{"type": "RetrospectiveCaptured", "mission_id": "01KQRETRO"}, _make_lane_event("01EVT0002", "WP01")])

    assert [event.event_id for event in result] == ["01EVT0002"]


def test_read_events_still_raises_on_invalid_json() -> None:
    """Preserve existing fail-loud contract for malformed JSON."""
    with pytest.raises(StoreError, match="Invalid JSON on line 1"):
        read_events_from_text(Path("feature"), "{not json")


def test_read_events_still_raises_on_event_missing_wp_id_AND_event_type() -> None:
    """A corrupted lane-transition event missing wp_id MUST still raise.

    The event_type-presence guard intentionally only skips events whose
    wire format identifies them as non-lane-transition. A lane-transition
    event missing wp_id but ALSO missing event_type is corrupted and must
    surface, not silently disappear. Preserves the contract that malformed
    lane events fail loudly.
    """
    # Has neither wp_id nor event_type — a corrupted lane event.
    corrupted = _make_lane_event("01EVT0006", "WP04")
    del corrupted["wp_id"]

    with pytest.raises(StoreError, match="Invalid event structure on line 1"):
        _parse([corrupted])


def test_read_events_still_raises_on_malformed_lane_event() -> None:
    """A lane-transition event with a bad from_lane MUST still raise.

    Pins the discriminator choice (event_type PRESENCE, not wp_id ABSENCE).
    A future regression to ``if "wp_id" not in obj: continue`` would silently
    swallow this malformed lane event instead of preserving the existing
    fail-loud contract for malformed lane fields.
    """
    # has wp_id (so passes the event_type-presence guard) but bad lane name
    bad = _make_lane_event("01EVT0005", "WP03")
    bad["from_lane"] = "not_a_lane"

    with pytest.raises(StoreError, match="Invalid event structure on line 1"):
        _parse([bad])
