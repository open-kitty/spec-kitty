"""Consolidation reads no window stamp of a branch the work package shares with others (#7578, ruling Q8; #8630).

A commit-to-target ``single_branch`` Mission (STORED topology ``single_branch``, write branch == target)
records ``policy_metadata.lane_head`` and ``policy_metadata.wp_window`` at the target head since #7578, so
the review range has a recorded window on every topology. Consolidation verdicts must stay what they were
before those stamps existed (operator ruling Q8, ADR ``2026-11-08-2`` Amendment 2026-11-12): the claim's
canceled-work attribution and the ``--dependency-ref`` "names Mission work" guard read the Mission's status events through
:func:`consolidation_events`, the one consolidation event-loading door: it reads the log and drops both
keys for such a Mission, and passes every other Mission's events through unchanged. Any other
``read_events*`` call in ``consolidation/`` is allowlisted, with a reason, in
``tests/consolidation/test_single_consolidation_event_door.py``.

The one predicate is :func:`~specify_cli.lanes.single_branch_landing.is_commit_to_target_meta`, over
``meta.json`` and the ``single_branch_landing`` rules (the same
:func:`~specify_cli.lanes.single_branch_landing.single_branch_branches` reading the lane-head stamp uses). A status directory with no readable
``meta.json`` is not a commit-to-target Mission, so its events pass through unchanged.

The planning lane of a lane Mission is the same case (#8630): since FR-022 its moves record both keys
at the planning lane's write branch, for the ``implementation-ready`` guard. That branch is the target
or the Mission branch, so a window on it also holds other people's commits, and attributing them to a
canceled planning work package would refuse content it never wrote. Its stamps are dropped too, for
every work package ``lanes.json`` puts in the planning lane, and consolidation judges the lane as it
did before they existed. A stored ``single_branch`` Mission keeps its stamps (its one lane has the
planning lane's id): the write-branch bound reads them.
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

#: The ``policy_metadata`` keys consolidation ignores on a commit-to-target Mission's events (the
#: #7802 pre-sync stamp travels with ``lane_head``, so it is dropped with it).
WINDOW_STAMP_KEYS: Final = frozenset({LANE_HEAD_KEY, LANE_HEAD_PRESYNC_KEY, WP_WINDOW_KEY})


def is_commit_to_target_mission(feature_dir: Path) -> bool:
    """:func:`~specify_cli.lanes.single_branch_landing.is_commit_to_target_meta` over the ``meta.json`` in *feature_dir* (``False`` when absent or malformed)."""
    from specify_cli.lanes.single_branch_landing import is_commit_to_target_meta
    from specify_cli.mission_metadata import load_meta_or_empty

    return bool(is_commit_to_target_meta(load_meta_or_empty(feature_dir)))


def without_window_stamps(event: _Row) -> _Row:
    """*event* with ``lane_head``, ``lane_head_presync`` and ``wp_window`` removed from its ``policy_metadata`` (``None`` when nothing is left)."""
    metadata = event.policy_metadata
    if not metadata or WINDOW_STAMP_KEYS.isdisjoint(metadata):
        return event
    kept = {key: value for key, value in metadata.items() if key not in WINDOW_STAMP_KEYS}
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
    """The status events consolidation reads for the Mission in *feature_dir* (``StoreError`` when the log is unreadable).

    Window stamps are dropped for a commit-to-target Mission, and for the planning-lane work packages
    *lanes_manifest* names on a lane Mission; every other event is returned unchanged.
    """
    from specify_cli.status import read_events  # looked up per call, so a test patching ``specify_cli.status.read_events`` reaches the door

    return without_shared_branch_stamps(read_events(feature_dir), feature_dir, lanes_manifest)


def without_shared_branch_stamps(events: Sequence[_Row], feature_dir: Path, lanes_manifest: LanesManifest | None) -> list[_Row]:
    """*events* as consolidation reads them: the rule :func:`consolidation_events` applies to a history already read."""
    if is_commit_to_target_mission(feature_dir):
        return [without_window_stamps(event) for event in events]
    shared = _shared_branch_wp_ids(feature_dir, lanes_manifest)
    return [without_window_stamps(event) if event.wp_id in shared else event for event in events]


__all__ = ["consolidation_events", "without_shared_branch_stamps"]
