"""Tests for the test-only status seeding helper (``tests/_support/status_seed``)."""

from __future__ import annotations

from pathlib import Path

import pytest

from specify_cli.status import store
from specify_cli.status.models import Lane, StatusEvent
from tests._support.status_seed import seed_status_events

pytestmark = pytest.mark.fast


def _event(event_id: str, wp_id: str, from_lane: Lane, to_lane: Lane) -> StatusEvent:
    return StatusEvent(
        event_id=event_id,
        mission_slug="034-feature-name",
        wp_id=wp_id,
        from_lane=from_lane,
        to_lane=to_lane,
        at="2026-02-08T12:00:00Z",
        actor="claude-opus",
        force=False,
        execution_mode="worktree",
    )


@pytest.fixture
def events() -> list[StatusEvent]:
    return [
        _event("01HXYZ0123456789ABCDEFGH01", "WP01", Lane.PLANNED, Lane.CLAIMED),
        _event("01HXYZ0123456789ABCDEFGH02", "WP01", Lane.CLAIMED, Lane.IN_PROGRESS),
        _event("01HXYZ0123456789ABCDEFGH03", "WP02", Lane.PLANNED, Lane.CLAIMED),
    ]


def test_empty_batch_creates_no_file(tmp_path: Path) -> None:
    seed_status_events(tmp_path, [])

    assert not (tmp_path / store.EVENTS_FILENAME).exists()
