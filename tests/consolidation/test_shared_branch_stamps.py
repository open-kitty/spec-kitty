"""Which recorded window stamps consolidation reads: all but those of a planning lane, whose branch is shared (#8630)."""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path
from typing import Any

import pytest

from specify_cli.consolidation.shared_branch_stamps import (
    consolidation_events,
    without_shared_branch_stamps,
)
from specify_cli.lanes.compute import PLANNING_LANE_ID
from specify_cli.lanes.models import ExecutionLane, LanesManifest
from specify_cli.status import LANE_HEAD_KEY, WP_WINDOW_KEY, Lane, StatusEvent
from tests._support.status_seed import seed_status_events

pytestmark = [pytest.mark.fast]

_TARGET = "main"
_SHA = "3f1c0d9e8b7a6f5e4d3c2b1a0f9e8d7c6b5a4f3e"
_SLUG = "ctt-01CTTFIX"
_CTT_META: dict[str, Any] = {"topology": "single_branch", "target_branch": _TARGET}
_MINTED_META: dict[str, Any] = {"topology": "single_branch", "target_branch": _TARGET, "mission_branch": "kitty/mission-x"}
_LANES_META: dict[str, Any] = {"topology": "lanes_with_coord", "target_branch": _TARGET, "mission_branch": "kitty/mission-x"}


def _event(event_id: str, to_lane: Lane, from_lane: Lane, metadata: dict[str, Any] | None) -> StatusEvent:
    return StatusEvent(
        event_id=event_id,
        mission_slug=_SLUG,
        wp_id="WP01",
        from_lane=from_lane,
        to_lane=to_lane,
        at="2026-11-12T00:00:00+00:00",
        actor="alice",
        force=False,
        execution_mode="direct_repo",
        policy_metadata=metadata,
    )


_STAMPED_OPEN = _event("01KZ0000000000000000000001", Lane.CLAIMED, Lane.PLANNED, {LANE_HEAD_KEY: _SHA, WP_WINDOW_KEY: {"schema_version": 1, "open_sha": _SHA}})
_STAMPED_APPROVAL = _event("01KZ0000000000000000000002", Lane.APPROVED, Lane.CLAIMED, {LANE_HEAD_KEY: _SHA, "agent": "bob"})


def _mission_dir(tmp_path: Path, meta: dict[str, Any] | None, events: list[StatusEvent]) -> Path:
    feature_dir = tmp_path / "kitty-specs" / _SLUG
    feature_dir.mkdir(parents=True)
    if meta is not None:
        (feature_dir / "meta.json").write_text(json.dumps({"mission_slug": _SLUG, **meta}), encoding="utf-8")
    seed_status_events(feature_dir, events)
    return feature_dir


@pytest.mark.parametrize(
    ("meta", "lane_id", "stamped"),
    [
        pytest.param(_LANES_META, PLANNING_LANE_ID, False, id="planning-lane"),
        pytest.param(_LANES_META, "lane-a", True, id="code-lane"),
        pytest.param(_MINTED_META, PLANNING_LANE_ID, True, id="minted-single-branch"),
        pytest.param(_CTT_META, PLANNING_LANE_ID, True, id="commit-to-target"),
    ],
)
def test_consolidation_events_reads_no_stamp_of_a_planning_lane(tmp_path: Path, meta: dict[str, Any], lane_id: str, stamped: bool) -> None:
    """A planning lane's branch is shared, so its stamps never attribute content (#8630); a ``single_branch`` lane has the same id and keeps them."""
    lane = ExecutionLane(lane_id, (_STAMPED_OPEN.wp_id,), (), (), (), 0)
    manifest = LanesManifest(1, "m", "m", "kitty/mission-m", "main", [lane], "2026-12-28T00:00:00+00:00", "t")

    events = consolidation_events(_mission_dir(tmp_path, meta, [_STAMPED_OPEN, _STAMPED_APPROVAL]), manifest)

    assert any(LANE_HEAD_KEY in (event.policy_metadata or {}) for event in events) is stamped
    assert any(WP_WINDOW_KEY in (event.policy_metadata or {}) for event in events) is stamped


def test_only_the_stamps_of_a_planning_lane_row_are_dropped(tmp_path: Path) -> None:
    lane = ExecutionLane(PLANNING_LANE_ID, (_STAMPED_OPEN.wp_id,), (), (), (), 0)
    manifest = LanesManifest(1, "m", "m", "kitty/mission-m", "main", [lane], "2026-12-28T00:00:00+00:00", "t")

    opened, approved = without_shared_branch_stamps([_STAMPED_OPEN, _STAMPED_APPROVAL], _mission_dir(tmp_path, _LANES_META, []), manifest)

    assert opened == dataclasses.replace(_STAMPED_OPEN, policy_metadata=None)
    assert approved == dataclasses.replace(_STAMPED_APPROVAL, policy_metadata={"agent": "bob"})
