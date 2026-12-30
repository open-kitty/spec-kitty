"""The consolidation status readers read through the one status read door (WP07, FR-005).

Mission lane-worktree-model-hardening, ADR ``2026-11-06-2-one-status-read-contract``. One pin
per topology and checkout state, on real git fixtures from the WP04 matrix builder (no resolver is
patched). Status is the Mission's one ledger, so every state answers the same: an unmaterialized or
empty coordination worktree never reads as a Mission with no work package.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
import typer

from specify_cli.consolidation import done_bookkeeping, forecast, phase_advance, preflight
from tests._support.status_seed import seed_status_rows
from tests.consolidation.served_lanes import wp_lane
from tests.status.test_status_read_matrix import (
    COORD_BRANCH,
    EMPTY,
    KITTY_SPECS,
    LANES,
    LANES_WITH_COORD,
    MATERIALIZED,
    SINGLE_BRANCH,
    SLUG,
    UNMATERIALIZED,
    MatrixMission,
    build_matrix_mission,
    git,
)

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

STATE_SINGLE_BRANCH = "single_branch"
STATE_LANES = "lanes"
STATE_COORD_MATERIALIZED = "coord-materialized"
STATE_COORD_EMPTY = "coord-empty-worktree"
STATE_COORD_UNMATERIALIZED = "coord-unmaterialized"
STATE_COORD_PRESEED = "coord-preseed"
STATE_CONSOLIDATED = "consolidated"

ALL_STATES = [
    STATE_SINGLE_BRANCH,
    STATE_LANES,
    STATE_COORD_MATERIALIZED,
    STATE_COORD_EMPTY,
    STATE_COORD_UNMATERIALIZED,
    STATE_COORD_PRESEED,
    STATE_CONSOLIDATED,
]

#: The state the Mission's ledger holds for WP01, whatever is checked out.
EXPECTED_LANE = "in_progress"


def _seed_landing(mission: MatrixMission) -> None:
    """Record WP01's approval and landing in the Mission's ledger."""
    seed_status_rows(
        mission.root_mission_dir,
        [
            {
                "event_id": f"01M1LAND{number:018d}",
                "mission_slug": SLUG,
                "wp_id": "WP01",
                "from_lane": source,
                "to_lane": target,
                "at": f"2026-11-06T02:00:0{number}+00:00",
                "actor": "merge",
                "force": True,
                "execution_mode": "worktree",
            }
            for number, (source, target) in enumerate([("in_progress", "approved"), ("approved", "done")])
        ],
    )


def _build(tmp_path: Path, state: str) -> MatrixMission:
    if state == STATE_SINGLE_BRANCH:
        return build_matrix_mission(tmp_path, SINGLE_BRANCH)
    if state == STATE_LANES:
        return build_matrix_mission(tmp_path, LANES)
    if state == STATE_COORD_MATERIALIZED:
        return build_matrix_mission(tmp_path, LANES_WITH_COORD, MATERIALIZED)
    if state == STATE_COORD_PRESEED:
        return build_matrix_mission(tmp_path, LANES_WITH_COORD, EMPTY)
    mission = build_matrix_mission(tmp_path, LANES_WITH_COORD, UNMATERIALIZED)
    if state == STATE_COORD_EMPTY:
        coord_worktree = mission.repo / ".worktrees" / f"{SLUG}-coord"
        git(mission.repo, "worktree", "add", "-q", str(coord_worktree), COORD_BRANCH)
        shutil.rmtree(coord_worktree / KITTY_SPECS / SLUG)
    elif state == STATE_CONSOLIDATED:
        meta_path = mission.root_mission_dir / "meta.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        meta["merged_at"] = "2026-11-06T01:00:00+00:00"
        meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
        git(mission.repo, "branch", "-D", COORD_BRANCH)
    return mission


@pytest.mark.parametrize("state", ALL_STATES)
def test_unmaterialized_preflight_reports_real_lanes(tmp_path: Path, state: str) -> None:
    """The bookkeeping preflight reads the recorded states, never an empty history."""
    mission = _build(tmp_path, state)

    rows = preflight._current_rows_or_empty(mission.repo, SLUG)

    assert {wp_id: row["lane"] for wp_id, row in rows.items()} == {"WP01": EXPECTED_LANE}


@pytest.mark.parametrize("state", ALL_STATES)
def test_post_merge_validator_reports_the_real_lane(tmp_path: Path, state: str, capsys: pytest.CaptureFixture[str]) -> None:
    """The post-merge done check names the recorded state, not a missing ledger."""
    mission = _build(tmp_path, state)

    with pytest.raises(typer.Exit):
        done_bookkeeping._assert_merged_wps_landed(mission.repo, SLUG, ["WP01"])

    assert f"WP01={EXPECTED_LANE}" in capsys.readouterr().out.replace("\n", "")


@pytest.mark.parametrize("state", ALL_STATES)
def test_resume_confirms_a_landing_from_the_ledger(tmp_path: Path, state: str) -> None:
    """The resume authority reads the recorded state, whatever is checked out: WP01 landed, WP02 is unknown to the ledger."""
    mission = _build(tmp_path, state)
    _seed_landing(mission)

    assert done_bookkeeping._durably_landed(repo_root=mission.repo, mission_slug=SLUG, candidate_wps=["WP01", "WP02"]) == ["WP01"]


@pytest.mark.parametrize("state", ALL_STATES)
def test_forecast_claim_dir_names_the_mission_from_every_state(tmp_path: Path, state: str) -> None:
    """The dry-run claim reads the Mission's status with nothing materialized for it."""
    mission = _build(tmp_path, state)
    worktrees = git(mission.repo, "worktree", "list")

    status_dir = forecast._forecast_claim_status_dir(mission.repo, SLUG)

    assert wp_lane(status_dir, "WP01") == EXPECTED_LANE
    assert git(mission.repo, "worktree", "list") == worktrees


def test_phase_advance_has_no_landed_reader_copy() -> None:
    """The landed signal is ``mission_runtime.mission_has_landed`` alone (no third copy)."""
    assert not hasattr(phase_advance, "_primary_mission_is_merged")
