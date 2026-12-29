"""A status event carries the Mission's ``mission_id`` (ULID) as its machine identity (FR-023).

A move recorded through the emit pipeline is read back with the ``mission_id`` that ``meta.json`` records.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from specify_cli.status.emit import emit_status_transition
from specify_cli.status.models import ULID_PATTERN, Lane, StatusEvent, TransitionRequest
from specify_cli.status.served_status import served_rows
from specify_cli.status.store import read_events

pytestmark = pytest.mark.fast

# ---------------------------------------------------------------------------
# Helpers / shared constants
# ---------------------------------------------------------------------------

_MISSION_SLUG = "083-mission-id-canonical-identity-migration"
_MISSION_ID = "01KNXQS9ATWWFXS3K5ZJ9E5008"  # example ULID (26 chars, valid Crockford base32)
_META_JSON = {
    "mission_id": _MISSION_ID,
    "mission_slug": _MISSION_SLUG,
    "mission_number": 83,
    "mission_type": "software-dev",
}


from tests.status.conftest import seed_wp_to_planned as _seed_planned


def _make_feature_dir(tmp_path: Path, slug: str = _MISSION_SLUG, with_meta: bool = True) -> Path:
    """Create a minimal feature directory under kitty-specs/<slug>/."""
    kitty_specs = tmp_path / "kitty-specs"
    feature_dir = kitty_specs / slug
    feature_dir.mkdir(parents=True)
    if with_meta:
        meta_path = feature_dir / "meta.json"
        meta_path.write_text(json.dumps(_META_JSON, indent=2), encoding="utf-8")
    return feature_dir


class TestNewEventSerialization:
    """Verify the on-disk shape for new events (mission_id present)."""

    def test_to_dict_includes_mission_id(self) -> None:
        event = StatusEvent(
            event_id="01KNXQS9ATWWFXS3K5ZJ9E5001",
            mission_slug=_MISSION_SLUG,
            mission_id=_MISSION_ID,
            wp_id="WP01",
            from_lane=Lane.PLANNED,
            to_lane=Lane.CLAIMED,
            at="2026-01-01T00:00:00+00:00",
            actor="claude",
            force=False,
            execution_mode="worktree",
        )
        d = event.to_dict()
        assert d["mission_id"] == _MISSION_ID

    def test_to_dict_omits_legacy_aggregate_id_after_drift_window_closure(self) -> None:
        """After drift-window closure, legacy_aggregate_id must not appear in new events."""
        event = StatusEvent(
            event_id="01KNXQS9ATWWFXS3K5ZJ9E5001",
            mission_slug=_MISSION_SLUG,
            mission_id=_MISSION_ID,
            wp_id="WP01",
            from_lane=Lane.PLANNED,
            to_lane=Lane.CLAIMED,
            at="2026-01-01T00:00:00+00:00",
            actor="claude",
            force=False,
            execution_mode="worktree",
        )
        d = event.to_dict()
        assert "legacy_aggregate_id" not in d
        assert d["mission_id"] == _MISSION_ID

    def test_to_dict_omits_legacy_aggregate_id_for_legacy_events(self) -> None:
        """Events without mission_id must not carry legacy_aggregate_id."""
        event = StatusEvent(
            event_id="01KNXQS9ATWWFXS3K5ZJ9E5002",
            mission_slug=_MISSION_SLUG,
            mission_id=None,  # legacy: no mission_id
            wp_id="WP01",
            from_lane=Lane.PLANNED,
            to_lane=Lane.CLAIMED,
            at="2026-01-01T00:00:00+00:00",
            actor="claude",
            force=False,
            execution_mode="worktree",
        )
        d = event.to_dict()
        assert "mission_id" not in d
        assert "legacy_aggregate_id" not in d


# ---------------------------------------------------------------------------
# T028 — Round-trip: emit → read → assert aggregate_id == meta.json.mission_id
# ---------------------------------------------------------------------------


class TestRoundTripMissionId:
    """T028: emit a new event, read it back, confirm mission_id matches meta.json."""

    @pytest.fixture
    def feature_dir_with_meta(self, tmp_path: Path) -> Path:
        """Feature directory with meta.json containing mission_id, WP01 seeded to planned."""
        feature_dir = _make_feature_dir(tmp_path)
        _seed_planned(feature_dir, "WP01", slug=_MISSION_SLUG)
        return feature_dir

    def test_emitted_event_carries_mission_id_from_meta(self, feature_dir_with_meta: Path) -> None:
        """New events emitted by the pipeline must have mission_id == meta.json.mission_id."""
        feature_dir = feature_dir_with_meta

        with patch("specify_cli.status.emit._status_fan_out"):
            emit_status_transition(
                TransitionRequest(
                    feature_dir=feature_dir,
                    mission_slug=_MISSION_SLUG,
                    wp_id="WP01",
                    to_lane="claimed",
                    actor="claude",
                )
            )

        events = read_events(feature_dir)
        # Filter to the WP01 claimed transition (bootstrap may already exist)
        claimed_events = [e for e in events if e.wp_id == "WP01" and str(e.to_lane) == "claimed"]
        assert claimed_events, "Expected at least one claimed event for WP01"

        event = claimed_events[-1]
        assert event.mission_id == _MISSION_ID, f"Expected mission_id={_MISSION_ID!r}, got {event.mission_id!r}"

    def test_emitted_event_aggregate_id_is_ulid(self, feature_dir_with_meta: Path) -> None:
        """T028: aggregate identity of new events (mission_id) must be a valid ULID."""
        feature_dir = feature_dir_with_meta

        with patch("specify_cli.status.emit._status_fan_out"):
            emit_status_transition(
                TransitionRequest(
                    feature_dir=feature_dir,
                    mission_slug=_MISSION_SLUG,
                    wp_id="WP01",
                    to_lane="claimed",
                    actor="claude",
                )
            )

        events = read_events(feature_dir)
        claimed_events = [e for e in events if e.wp_id == "WP01" and str(e.to_lane) == "claimed"]
        assert claimed_events

        event = claimed_events[-1]
        assert event.mission_id is not None
        assert ULID_PATTERN.match(event.mission_id), f"mission_id {event.mission_id!r} does not match ULID pattern"

    def test_emitted_event_omits_legacy_aggregate_id(self, feature_dir_with_meta: Path) -> None:
        """The recorded row must not carry legacy_aggregate_id after drift-window closure."""
        feature_dir = feature_dir_with_meta

        with patch("specify_cli.status.emit._status_fan_out"):
            emit_status_transition(
                TransitionRequest(
                    feature_dir=feature_dir,
                    mission_slug=_MISSION_SLUG,
                    wp_id="WP01",
                    to_lane="claimed",
                    actor="claude",
                )
            )

        claimed_raw = [row for row in served_rows(feature_dir) if row["wp_id"] == "WP01" and row.get("to_lane") == "claimed"]
        assert claimed_raw, "Expected at least one claimed row for WP01"

        raw_event = claimed_raw[-1]
        assert "legacy_aggregate_id" not in raw_event

    def test_emitted_event_mission_id_matches_meta_json(self, feature_dir_with_meta: Path) -> None:
        """T028: Complete round-trip verification — emitted mission_id == meta.json.mission_id."""
        import json as _json

        feature_dir = feature_dir_with_meta

        # Verify meta.json value
        meta = _json.loads((feature_dir / "meta.json").read_text())
        expected_mission_id = meta["mission_id"]
        expected_slug = meta["mission_slug"]

        with patch("specify_cli.status.emit._status_fan_out"):
            emit_status_transition(
                TransitionRequest(
                    feature_dir=feature_dir,
                    mission_slug=_MISSION_SLUG,
                    wp_id="WP01",
                    to_lane="claimed",
                    actor="claude",
                )
            )

        events = read_events(feature_dir)
        claimed_events = [e for e in events if e.wp_id == "WP01" and str(e.to_lane) == "claimed"]
        assert claimed_events

        event = claimed_events[-1]
        # Primary assertion: aggregate identity matches meta.json
        assert event.mission_id == expected_mission_id
        # Slug consistency: mission_slug field still matches
        assert event.mission_slug == expected_slug
