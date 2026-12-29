"""Tests confirming session fields that cannot be paired are dropped by ``store.serialize_event_line``.

Decision rows no longer reach a local log: they are written to the Events services as the generated
client's closed payload forms (WP15), which carry no field beyond the contract's.
"""

from __future__ import annotations

import json

import pytest

from specify_cli.status.models import Lane, StatusEvent

pytestmark = [pytest.mark.unit, pytest.mark.fast]

_BASE_ULID = "01HXYZ0123456789ABCDEFGHJK"
_MISSION_SLUG = "test-mission"


def _make_event(
    event_id: str = _BASE_ULID,
    mission_slug: str = _MISSION_SLUG,
) -> StatusEvent:
    """Build a minimal StatusEvent (model has no PII fields currently)."""
    return StatusEvent(
        event_id=event_id,
        mission_slug=mission_slug,
        wp_id="WP01",
        from_lane=Lane.PLANNED,
        to_lane=Lane.CLAIMED,
        at="2026-06-01T10:00:00Z",
        actor="claude",
        force=False,
        execution_mode="worktree",
    )


def test_mixed_naive_and_aware_session_pair_is_dropped_without_error() -> None:
    """#7440: a naive/aware session pair cannot be subtracted; both fields go and no duration is invented."""
    from specify_cli.status.store import serialize_event_line

    row = {
        **_make_event().to_dict(),
        "session_started_at": "2026-06-01T10:00:00",
        "session_ended_at": "2026-06-01T10:05:00+00:00",
    }

    written = json.loads(serialize_event_line(row))

    assert not {"session_started_at", "session_ended_at", "session_duration_s"} & written.keys()
