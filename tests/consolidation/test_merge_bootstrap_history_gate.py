"""Merge gate: refuse missions whose canonical status log is bootstrap-only.

Regression coverage for issue #1069: a mission whose
recorded history contains nothing but the first placement of each work
package in ``planned`` cannot be merged, even when WP frontmatter or the dashboard
looks done, because TeamSpace replay would silently collapse every WP
back to planned.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

pytestmark = [pytest.mark.integration]

import typer
from ulid import ULID

from specify_cli.cli.commands.consolidate import _enforce_canonical_status_history
from specify_cli.status import InnerStateChanged, WPInnerStateDelta
from tests._support.status_seed import seed_status_event, seed_status_rows


def _placement(mission_slug: str) -> dict[str, Any]:
    """What ``finalize-tasks`` records for WP01: its first placement in ``planned``."""
    return {
        "event_id": str(ULID()),
        "at": "2026-05-01T00:00:00+00:00",
        "wp_id": "WP01",
        "from_lane": "genesis",
        "to_lane": "planned",
        "force": True,
        "reason": "bootstrap",
        "actor": "finalize-tasks",
        "execution_mode": "worktree",
        "mission_slug": mission_slug,
    }


def test_gate_blocks_bootstrap_only_history(tmp_path: Path) -> None:
    feature_dir = tmp_path / "kitty-specs" / "demo-mission"
    feature_dir.mkdir(parents=True)
    seed_status_rows(
        feature_dir,
        [_placement("demo-mission")],
    )

    with pytest.raises(typer.Exit):
        _enforce_canonical_status_history(
            feature_dir=feature_dir,
            mission_slug="demo-mission",
            wp_ids=["WP01"],
        )


def test_gate_allows_real_lane_transition(tmp_path: Path) -> None:
    feature_dir = tmp_path / "kitty-specs" / "demo-mission"
    feature_dir.mkdir(parents=True)
    seed_status_rows(
        feature_dir,
        [
            _placement("demo-mission"),
            {
                **_placement("demo-mission"),
                "event_id": str(ULID()),
                "at": "2026-05-01T00:01:00+00:00",
                "from_lane": "planned",
                "to_lane": "claimed",
                "force": False,
                "reason": None,
                "actor": "claude",
            },
        ],
    )

    # Should NOT raise — real transition present.
    _enforce_canonical_status_history(
        feature_dir=feature_dir,
        mission_slug="demo-mission",
        wp_ids=["WP01"],
    )


def test_gate_blocks_annotations_plus_bootstrap_only_status(tmp_path: Path) -> None:
    """A row that moves no work package (a subtask marked done) is no proof that one advanced."""
    feature_dir = tmp_path / "kitty-specs" / "demo-mission"
    feature_dir.mkdir(parents=True)
    seed_status_rows(feature_dir, [_placement("demo-mission")])
    subtask_done = InnerStateChanged(
        wp_id="WP01",
        actor="claude",
        at="2026-05-01T00:01:00+00:00",
        event_id=str(ULID()),
        delta=WPInnerStateDelta(subtasks={"T001": "done"}),
    )
    seed_status_event(feature_dir, subtask_done)

    with pytest.raises(typer.Exit):
        _enforce_canonical_status_history(
            feature_dir=feature_dir,
            mission_slug="demo-mission",
            wp_ids=["WP01"],
        )


def test_gate_skips_when_no_wp_ids(tmp_path: Path) -> None:
    """A mission with no WPs has nothing that must have advanced past planned.

    The log is the bootstrap-only one the gate refuses for a mission WITH work
    packages, so only the empty-``wp_ids`` early return keeps this a no-op
    (an absent log would short-circuit on the log-exists guard instead).
    """
    feature_dir = tmp_path / "kitty-specs" / "empty-mission"
    feature_dir.mkdir(parents=True)
    seed_status_rows(
        feature_dir,
        [_placement("empty-mission")],
    )
    _enforce_canonical_status_history(
        feature_dir=feature_dir,
        mission_slug="empty-mission",
        wp_ids=[],
    )
