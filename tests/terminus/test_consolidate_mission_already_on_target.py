"""A fresh ``consolidate`` of a Mission whose change is already on the target finishes; anything less still refuses.

The route: the first run lands and verifies, its teardown refuses a late coordination commit
(#7300), the operator follows the printed release sequence, then brings the Mission branch's
remaining change onto the target by hand before re-running. The re-run's mission->target
integration then has nothing to land. It used to refuse with FR-037 ("produced no changes ...
this run did not prove it landed it"), although the approved content was on the target. Landing
nothing is the right outcome, but only when the target holds the approved content and the Mission
carries nothing else: a landing removed again by hand and unapproved content both still refuse.

Each case drives the real CLI; the only seam is the #7300 concurrency injection.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from tests.terminus.conftest import CoordMission, build_coord_mission
from tests.terminus.test_7300_first_run_projection_window import _run
from tests.terminus.test_7300_release_sequence_recovery import _BANNER, _exec, _flat, _holder, _on_target, _steps

pytestmark = [pytest.mark.integration, pytest.mark.git_repo, pytest.mark.timeout(900)]


@pytest.fixture(autouse=True)
def _wide_terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    """Read the refusal at a wide terminal: Rich wraps at the width, which would split a long path inside a command."""
    monkeypatch.setenv("COLUMNS", "2000")


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def _released_after_late_commit(tmp_path: Path, mid8: str) -> tuple[CoordMission, str]:
    """A verified landing whose teardown refused, released as printed; returns the Mission and the printed re-run."""
    mission = build_coord_mission(tmp_path, wps=("WP01",), mid8=mid8)
    refused = _run(mission, rel=f"kitty-specs/{mission.slug}/notes/late.md", payload="late note\n", mode="worktree")
    assert refused.returncode != 0, _flat(refused)[-3000:]
    steps = _steps(_flat(refused))
    for command in steps[1]:
        _exec(mission, command, _holder(mission.repo, mission.target_branch))
    _exec(mission, steps[2][2], _holder(mission.repo, mission.coord_branch))
    (abort,) = steps[3]
    _exec(mission, abort, mission.repo)
    return mission, steps[4][0]


def _land_mission_change_by_hand(mission: CoordMission) -> None:
    """Give the target the Mission branch's version of every path the Mission changed, in one commit."""
    target_checkout = _holder(mission.repo, mission.target_branch)
    branch = mission.coord_branch
    shared = _git(target_checkout, "merge-base", mission.target_branch, branch)
    for line in _git(target_checkout, "diff", "--no-renames", "--name-status", shared, branch).splitlines():
        status, path = line.split("\t", 1)
        if status.startswith("D"):
            _git(target_checkout, "rm", "-q", "--ignore-unmatch", "--", path)
        else:
            _git(target_checkout, "checkout", branch, "--", path)
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=target_checkout, check=False).returncode == 1:
        _git(target_checkout, "commit", "-qm", "Land the Mission change by hand")
    probe = subprocess.run(
        ["git", "merge-tree", "--write-tree", mission.target_branch, branch], cwd=mission.repo, capture_output=True, text=True, check=False
    ).stdout.split("\n", 1)[0]
    assert probe == _git(mission.repo, "rev-parse", f"{mission.target_branch}^{{tree}}"), "fixture: landing the Mission must change nothing"


def test_fresh_consolidate_finishes_when_the_mission_is_already_on_the_target(tmp_path: Path) -> None:
    mission, rerun = _released_after_late_commit(tmp_path, "01M8665A")
    lane_tip = mission.rev(mission.lane_branch("WP01"))
    _land_mission_change_by_hand(mission)

    landed = _exec(mission, rerun, mission.repo)

    text = _flat(landed)
    assert "Mission changes already present on target" in text, text[-4000:]
    assert "produced no changes" not in text, text[-4000:]
    assert _BANNER in text, text[-4000:]
    drift = _git(mission.repo, "diff", "--stat", lane_tip, mission.target_branch, "--", "src")
    assert not drift, f"the approved lane's work must be on the target:\n{drift}"


def test_unapproved_content_already_on_the_target_still_refuses(tmp_path: Path) -> None:
    mission, rerun = _released_after_late_commit(tmp_path, "01M8665B")
    coord_checkout = _holder(mission.repo, mission.coord_branch)
    (coord_checkout / "src" / "pkg").mkdir(parents=True, exist_ok=True)
    (coord_checkout / "src" / "pkg" / "unapproved.py").write_text("UNAPPROVED = True\n", encoding="utf-8")
    _git(coord_checkout, "add", "src/pkg/unapproved.py")
    _git(coord_checkout, "commit", "-qm", "content no work package carries")
    _land_mission_change_by_hand(mission)
    assert _on_target(mission, "src/pkg/unapproved.py", "UNAPPROVED"), "fixture: the unapproved file is on the target"

    refused = _exec(mission, rerun, mission.repo, expect_ok=False)

    text = _flat(refused)
    assert refused.returncode != 0, text[-4000:]
    assert "src/pkg/unapproved.py" in text, text[-4000:]
    assert _BANNER not in text, text[-4000:]


@pytest.mark.parametrize("strategy", ["squash", "merge"])
def test_a_landing_removed_from_the_target_still_refuses(tmp_path: Path, strategy: str) -> None:
    """Landed by a plain git merge, removed on the target, Mission branch brought up to date: nothing to land, nothing there."""
    mission, rerun = _released_after_late_commit(tmp_path, "01M8665C")
    target_checkout = _holder(mission.repo, mission.target_branch)
    approved = _git(target_checkout, "ls-files", "--", "src").splitlines()
    assert approved, "fixture: the approved work landed"
    _git(target_checkout, "merge", "-q", "--no-ff", "--no-edit", "-X", "ours", mission.coord_branch)
    _git(target_checkout, "rm", "-q", "--", *approved)
    _git(target_checkout, "commit", "-qm", "Remove the landed work")
    _git(_holder(mission.repo, mission.coord_branch), "merge", "-q", "--ff-only", mission.target_branch)
    target_tip = mission.rev(mission.target_branch)

    refused = _exec(mission, f"{rerun} --strategy {strategy}", mission.repo, expect_ok=False)

    text = _flat(refused)
    assert refused.returncode != 0, text[-4000:]
    assert _BANNER not in text, text[-4000:]
    assert mission.rev(mission.target_branch) == target_tip
    assert mission.rev(mission.coord_branch), "the Mission branch is kept"
