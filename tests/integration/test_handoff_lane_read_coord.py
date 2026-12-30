"""The review handoff shows each work package's lane from the Mission's ledger (FR-006, #2698).

The generated review handoff embeds a per-WP lane. On a multi-WP coordination Mission that lane was once
read from the primary checkout's stale status copy, so every WP rendered as ``planned``. These tests hold
:func:`materialize_worktree_topology` (what the handoff renderer consumes) to the recorded lanes, while
identity, lanes.json and tasks keep coming from PRIMARY (C-002).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from specify_cli.coordination.workspace import CoordinationWorkspace
from specify_cli.core.worktree_topology import materialize_worktree_topology
from tests._support.status_seed import seed_status_rows
from tests.integration.coord_topology_fixture import (
    FlatTopologyContext,
    _git,
    _make_git_repo,
    _write_meta,
    _write_wp_task,
    record_fixture_status,
)

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]


# ---------------------------------------------------------------------------
# Multi-WP coord-topology builder (mixed lanes) — the shared fixtures are
# single-WP, so WP04 materialises its own multi-WP mission here.
# ---------------------------------------------------------------------------

_MISSION_ID = "01KW2E7CFC0000000000000001"
_MID8 = "01KW2E7C"


def _row(slug: str, wp_id: str, from_lane: str, to_lane: str, number: int) -> dict[str, object]:
    return {
        "actor": "claude",
        "at": "2026-06-26T00:00:00+00:00",
        "event_id": f"01KW2E7C000000000000000{number:03d}",
        "evidence": None,
        "execution_mode": "worktree",
        "force": False,
        "from_lane": from_lane,
        "mission_slug": slug,
        "reason": None,
        "review_ref": None,
        "to_lane": to_lane,
        "wp_id": wp_id,
    }


def _write_two_lane_manifest(feature_dir: Path, *, slug: str, mission_id: str) -> None:
    """Write a 2-lane ``lanes.json`` (lane-a→WP01, lane-b→WP02) to *feature_dir*."""
    payload = {
        "version": 1,
        "mission_slug": slug,
        "mission_id": mission_id,
        "mission_branch": f"kitty/mission-{slug}",
        "target_branch": "main",
        "lanes": [
            {
                "lane_id": "lane-a",
                "wp_ids": ["WP01"],
                "write_scope": [],
                "predicted_surfaces": [],
                "depends_on_lanes": [],
                "parallel_group": 0,
            },
            {
                "lane_id": "lane-b",
                "wp_ids": ["WP02"],
                "write_scope": [],
                "predicted_surfaces": [],
                "depends_on_lanes": [],
                "parallel_group": 0,
            },
        ],
        "computed_at": "2026-06-26T00:00:00+00:00",
        "computed_from": "wp04-handoff-lane-read-fixture",
        "planning_artifact_wps": [],
    }
    (feature_dir / "lanes.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")


@pytest.fixture()
def multi_wp_coord_mission(tmp_path: Path) -> tuple[Path, str, Path, Path]:
    """A REAL multi-WP coord-topology mission with WPs in MIXED lanes.

    Shape on disk (no resolver patched):

    * ``<repo>/kitty-specs/<slug>/`` (PRIMARY):
      - ``meta.json`` (``topology=coord``, ``coordination_branch`` set)
      - ``tasks/WP01.md`` + ``tasks/WP02.md``
      - ``lanes.json`` (lane-a→WP01, lane-b→WP02)
    * ``<repo>/.worktrees/<slug>-coord/kitty-specs/<slug>/`` (coord husk): no planning artifact

    The Mission's ledger holds WP01 ``in_progress`` and WP02 ``claimed``.

    Returns ``(repo, slug, primary_feature_dir, coord_feature_dir)``.
    """
    slug = f"multi-wp-coord-{_MID8}"
    coord_branch = f"kitty/mission-{slug}"

    repo = _make_git_repo(tmp_path / "multi-wp-coord")
    _git(repo, "branch", coord_branch)

    primary_feature_dir = repo / "kitty-specs" / slug
    primary_feature_dir.mkdir(parents=True)
    _write_meta(
        primary_feature_dir,
        slug=slug,
        mission_id=_MISSION_ID,
        topology="coord",
        coordination_branch=coord_branch,
    )
    tasks_dir = primary_feature_dir / "tasks"
    tasks_dir.mkdir()
    _write_wp_task(tasks_dir, "WP01")
    _write_wp_task(tasks_dir, "WP02")
    _write_two_lane_manifest(primary_feature_dir, slug=slug, mission_id=_MISSION_ID)

    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "feat: multi-wp coord-topology primary planning artifacts")

    # Coord husk via the REAL CoordinationWorkspace helper (no stub).
    coord_root = CoordinationWorkspace.resolve(repo, slug, _MID8)
    coord_feature_dir = coord_root / "kitty-specs" / slug
    coord_feature_dir.mkdir(parents=True)
    seed_status_rows(
        primary_feature_dir,
        [
            _row(slug, "WP01", "planned", "claimed", 1),
            _row(slug, "WP01", "claimed", "in_progress", 2),
            _row(slug, "WP02", "planned", "claimed", 3),
        ],
    )

    # Divergence precondition: the coord husk carries NO tasks/ or lanes.json —
    # those stay PRIMARY-only, so a PRIMARY-vs-coord routing bug is falsifiable.
    assert not (coord_feature_dir / "tasks").exists()
    assert not (coord_feature_dir / "lanes.json").exists()

    return repo, slug, primary_feature_dir, coord_feature_dir


def test_handoff_renders_the_recorded_lane_per_wp(multi_wp_coord_mission: tuple[Path, str, Path, Path]) -> None:
    """Every WP appears (from PRIMARY's tasks and lanes.json) with the lane the ledger holds for it."""
    repo, slug, _primary_feature_dir, _coord_feature_dir = multi_wp_coord_mission

    topo = materialize_worktree_topology(repo, slug)

    assert {entry.wp_id: entry.lane for entry in topo.entries} == {"WP01": "in_progress", "WP02": "claimed"}


def test_flat_topology_lane_read(flat_topology_mission: FlatTopologyContext) -> None:
    """On a Mission without a coordination branch the same read answers."""
    ctx = flat_topology_mission
    record_fixture_status(ctx)

    topo = materialize_worktree_topology(ctx.repo, ctx.slug)

    assert {entry.wp_id: entry.lane for entry in topo.entries} == {"WP01": "claimed"}
