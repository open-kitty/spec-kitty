"""A forced acceptance is an acceptance: its ``lane_head`` bounds the claim like any other.

Who may force one is the recorded lifecycle's business (its edge and its authority), decided when the
move is made; ``consolidate`` keeps no second opinion on what kind of approval it was.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from tests.terminus.conftest import _git as git
from tests.terminus.conftest import CoordMission, blob_present_at, build_coord_mission_mixed_lane_canceled, run_terminus
from tests.terminus.mixed_lane_support import ATTEST_FLAG, collapse

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

_LATE = "src/pkg/late.py"
#: The foundation lifecycle declares no such move and force opens none (FR-009), so the Mission records one that does.
_REAPPROVAL_EDGES = (("approved", "approved"),)


def _mission_with_late_commit(tmp_path: Path) -> CoordMission:
    mission = build_coord_mission_mixed_lane_canceled(tmp_path, canceled_changes=(), stamp_attribution=True, extra_edges=_REAPPROVAL_EDGES, mid8="01M5721X")
    repo = mission.repo
    git(repo, "config", "user.name", "Real Operator")
    git(repo, "checkout", "-q", mission.lane_branches["WP02"])
    (repo / _LATE).parent.mkdir(parents=True, exist_ok=True)
    (repo / _LATE).write_text("x\n", encoding="utf-8")
    git(repo, "add", _LATE)
    git(repo, "commit", "-qm", "late")
    git(repo, "checkout", "-q", mission.target_branch)
    return mission


def _move(mission: CoordMission, *args: str) -> subprocess.CompletedProcess[str]:
    """``move-task`` with auto-commit on (the default), run from an operator branch: the protected target refuses metadata writes."""
    git(mission.repo, "checkout", "-q", "-B", "operator")
    try:
        return run_terminus(mission, ["agent", "tasks", "move-task", "WP01", *args, "--mission", mission.slug])
    finally:
        git(mission.repo, "checkout", "-q", mission.target_branch)


def _consolidate(mission: CoordMission) -> subprocess.CompletedProcess[str]:
    return run_terminus(mission, ["consolidate", "--mission", mission.slug, "--yes", ATTEST_FLAG, "WP02", "--attest-reason", "checked"])


def test_a_forced_reapproval_takes_in_the_commit_made_after_the_first_one(tmp_path: Path) -> None:
    mission = _mission_with_late_commit(tmp_path)

    refused = _consolidate(mission)
    flat = collapse(refused.stdout + "\n" + refused.stderr)
    assert refused.returncode != 0 and "LANE_MOVED_AFTER_APPROVAL" in flat and _LATE in flat, flat[-1500:]

    moved = _move(mission, "--to", "approved", "--force", "--note", "read the late commit")
    assert moved.returncode == 0, collapse(moved.stdout + moved.stderr)[-800:]
    consolidated = _consolidate(mission)

    assert consolidated.returncode == 0, collapse(consolidated.stdout + "\n" + consolidated.stderr)[-1500:]
    assert blob_present_at(mission.repo, mission.target_branch, _LATE)
