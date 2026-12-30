"""#5668 -- an approval that recorded no lane head refuses, and only a new approval lifts that.

``consolidate`` refuses a work package in the approved claim whose approval carries no
``lane_head`` stamp (``APPROVAL_STAMP_MISSING``): without a stamp nothing bounds the claim.
Approving the work package again records one.

Driven through the REAL ``spec-kitty consolidate`` CLI (a subprocess);
:func:`tests.terminus.post_approval_support.strip_approval_stamps` removes the stamps.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests._support.status_seed import edit_status_rows
from tests.terminus.canceled_dependency_support import LANE_A
from tests.terminus.conftest import CoordMission, blob_present_at, git_rev, run_terminus
from tests.terminus.conftest import _git as run_git
from tests.terminus.mixed_lane_support import collapse
from tests.terminus.post_approval_support import (
    WP01_PATH,
    WP02_PATH,
    Topology,
    build_post_approval_mission,
    lane_worktree,
    strip_approval_stamps,
)

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

_BANNER = "Reconciliation verified"
_MISSING = "APPROVAL_STAMP_MISSING"
_WARNING_PREFIX = "Warning: no lane head could be recorded"


_REVIEWER = "canceled-dependency-reviewer"


def _emit(mission: CoordMission, to: str, actor: str, *flags: str) -> str:
    """``agent status emit WP01 --to <to>``; its stderr."""
    moved = run_terminus(mission, ["agent", "status", "emit", "WP01", "--to", to, "--actor", actor, *flags, "--mission", mission.slug])
    assert moved.returncode == 0, moved.stderr
    return str(moved.stderr)


def _approve_again(mission: CoordMission) -> str:
    """Send WP01 back, resubmit it, claim the review and approve it; the approval's stderr.

    The verdict is forced: once the lane branch is gone, ``implementation-ready`` has no window to read and refuses it.
    """
    again = ("--force", "--reason", "review again")
    _emit(mission, "in_progress", _REVIEWER, *again, "--review-ref", "review-again")
    _emit(mission, "for_review", "implementer-bot", *again)
    _emit(mission, "in_review", _REVIEWER)
    verdict = json.dumps({"reviewer": _REVIEWER, "verdict": "approved", "reference": "review-again"})
    return _emit(mission, "approved", _REVIEWER, "--force", "--reason", "approve again", "--review-result-json", verdict)


def _consolidate(mission: CoordMission, *flags: str) -> tuple[int, str]:
    result = run_terminus(mission, ["consolidate", "--mission", mission.slug, "--yes", *flags])
    return result.returncode, collapse(result.stdout + "\n" + result.stderr)


@pytest.mark.parametrize("topology", ["lanes", "coord"])
def test_an_unstamped_approval_refuses_until_it_is_approved_again(tmp_path: Path, topology: Topology) -> None:
    mission = build_post_approval_mission(tmp_path, topology)
    strip_approval_stamps(mission, "WP01")
    target = git_rev(mission.repo, mission.target_branch)

    rc, flat = _consolidate(mission)
    assert rc != 0 and _MISSING in flat, f"an unstamped approval must refuse:\n{flat}"
    assert f"move-task WP01 --to in_progress --mission {mission.slug}" in flat, f"the re-review remedy must be a full command:\n{flat}"
    assert _BANNER not in flat
    assert git_rev(mission.repo, mission.target_branch) == target

    _approve_again(mission)
    rc, flat = _consolidate(mission)

    assert rc == 0 and _BANNER in flat, f"the new approval records the lane head:\n{flat}"
    assert blob_present_at(mission.repo, mission.target_branch, WP01_PATH)
    assert blob_present_at(mission.repo, mission.target_branch, WP02_PATH)


def test_an_approval_recorded_without_a_lane_head_warns_at_approval_time(tmp_path: Path) -> None:
    """The stamp is best-effort at approval time; ``consolidate`` is not. The approver is told when none was taken."""
    mission = build_post_approval_mission(tmp_path, "lanes")
    assert _WARNING_PREFIX not in _approve_again(mission)

    run_git(mission.repo, "worktree", "remove", "--force", str(lane_worktree(mission, LANE_A)))
    run_git(mission.repo, "branch", "-D", mission.lane_branches["WP01"])

    warning = f"{_WARNING_PREFIX} for WP01's approval; `spec-kitty consolidate` will refuse it ({_MISSING}) until it is approved again."
    assert warning in _approve_again(mission)


def test_done_without_an_approval_refuses_as_unstamped(tmp_path: Path) -> None:
    """A work package that counts as approved without any ``approved`` transition has no stamp; the ``done`` record is never the bound.

    No writer makes this move now (FR-009); the row is one an earlier release could leave in the log.
    """
    mission = build_post_approval_mission(tmp_path, "lanes")

    def forced_to_done(row: dict[str, object]) -> dict[str, object]:
        if row["wp_id"] == "WP01" and row["to_lane"] == "approved":
            return {**row, "to_lane": "done", "force": True, "reason": "forced to done with no approval"}
        return row

    edit_status_rows(mission.feature_dir, forced_to_done)

    rc, flat = _consolidate(mission)

    assert rc != 0 and _MISSING in flat and "WP01" in flat, f"a forced done is not an approval:\n{flat}"
