"""Consolidation reads no window stamp of a planning lane, whose branch the work package shares with others (#8630).

A planning-lane move records ``lane_head`` and ``wp_window`` at the lane's write branch, for the
``implementation-ready`` guard. That branch is the target or the Mission branch, so a window on it also
holds other people's commits, and attributing them to a planning work package kept out of the landing
would refuse content it never wrote. Its stamps are dropped for every work package ``lanes.json`` puts in
the planning lane. A stored ``single_branch`` Mission keeps its stamps, on a minted branch and on the
target alike: its one lane has the planning lane's id, and its work packages take turns in it.

:func:`consolidation_events` is the one consolidation event-loading door. Any other ``read_events*`` call
in ``consolidation/`` is allowlisted, with a reason, in
``tests/consolidation/test_single_consolidation_event_door.py``.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Final, TypeVar

from specify_cli.status import LANE_HEAD_KEY, LANE_HEAD_PRESYNC_KEY, WP_WINDOW_KEY, InnerStateChanged, StatusEvent

if TYPE_CHECKING:
    from specify_cli.lanes.models import LanesManifest

#: A recorded move, or an annotation (an operator's act carries ``lane_head`` too).
_Row = TypeVar("_Row", StatusEvent, InnerStateChanged)

#: The ``policy_metadata`` keys consolidation ignores on a planning lane's rows (the #7802 pre-sync
#: stamp travels with ``lane_head``, so it is dropped with it).
_WINDOW_STAMP_KEYS: Final = frozenset({LANE_HEAD_KEY, LANE_HEAD_PRESYNC_KEY, WP_WINDOW_KEY})


def _without_window_stamps(event: _Row) -> _Row:
    """*event* with its window stamps removed from ``policy_metadata`` (``None`` when nothing is left)."""
    metadata = event.policy_metadata
    if not metadata or _WINDOW_STAMP_KEYS.isdisjoint(metadata):
        return event
    kept = {key: value for key, value in metadata.items() if key not in _WINDOW_STAMP_KEYS}
    return dataclasses.replace(event, policy_metadata=kept or None)


def _shared_branch_wp_ids(feature_dir: Path, lanes_manifest: LanesManifest | None) -> frozenset[str]:
    """The planning-lane work packages of a lane Mission; empty for a stored ``single_branch`` one and with no manifest."""
    from specify_cli.lanes.compute import is_planning_lane
    from specify_cli.lanes.single_branch_landing import single_branch_branches
    from specify_cli.mission_metadata import load_meta_or_empty

    if lanes_manifest is None or single_branch_branches(load_meta_or_empty(feature_dir)) is not None:
        return frozenset()
    return frozenset(wp_id for lane in lanes_manifest.lanes if is_planning_lane(lane) for wp_id in lane.wp_ids)


def consolidation_events(feature_dir: Path, lanes_manifest: LanesManifest | None) -> list[StatusEvent]:
    """The status events consolidation reads for the Mission in *feature_dir* (``StoreError`` when the log is unreadable)."""
    from specify_cli.status import read_events  # looked up per call, so a test patching ``specify_cli.status.read_events`` reaches the door

    return without_shared_branch_stamps(read_events(feature_dir), feature_dir, lanes_manifest)


def without_shared_branch_stamps(events: Sequence[_Row], feature_dir: Path, lanes_manifest: LanesManifest | None) -> list[_Row]:
    """*events* as consolidation reads them: the rule :func:`consolidation_events` applies to a history already read."""
    shared = _shared_branch_wp_ids(feature_dir, lanes_manifest)
    return [_without_window_stamps(event) if event.wp_id in shared else event for event in events]


__all__ = ["consolidation_events", "without_shared_branch_stamps"]
