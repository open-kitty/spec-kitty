"""Tests confirming zero PII fields survive the status write paths.

Covers T014 (WP03):
- ``store.serialize_event_line`` strips PII

Decision rows no longer reach a local log: they are written to the Events services as the generated
client's closed payload forms (WP15), which carry no field beyond the contract's.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from specify_cli.status.models import Lane, StatusEvent

pytestmark = [pytest.mark.unit, pytest.mark.fast]

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

PII_FIELDS = [
    "machine_name",
    "hostname",
    "workspace_path",
    "developer_name",
    "developer_email",
    "session_started_at",
]

NON_PII_FIELDS = [
    "event_id",
    "mission_slug",
    "wp_id",
    "at",
    "actor",
    "from_lane",
    "to_lane",
    "force",
    "execution_mode",
]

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


def _read_written_lines(feature_dir: Path) -> list[dict]:
    """Read all JSON lines from status.events.jsonl in feature_dir."""
    events_path = feature_dir / "status.events.jsonl"
    if not events_path.exists():
        return []
    lines = []
    for raw in events_path.read_text(encoding="utf-8").splitlines():
        stripped = raw.strip()
        if stripped:
            lines.append(json.loads(stripped))
    return lines


def _all_keys_recursive(obj: object) -> set[str]:
    """Collect all dict keys at every nesting level."""
    keys: set[str] = set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            keys.add(k)
            keys.update(_all_keys_recursive(v))
    elif isinstance(obj, (list, tuple)):
        for item in obj:
            keys.update(_all_keys_recursive(item))
    return keys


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
