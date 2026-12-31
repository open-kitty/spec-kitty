"""#8746: a resume never finishes a verified landing that Mission work moved past.

The first ``consolidate`` lands and passes its reconciliation gate, then stops before the work packages
are recorded as landed (here: the recording step is refused, one of the ways the issue names). Work then
moves: a work package is reworked and approved again, or a commit is added without review. The second
``consolidate`` used to skip the lanes, record every work package ``done`` at the moved tip and exit 0,
with the later commits on no landing; on ``single_branch`` it also deleted the Mission branch that held them.

Every run goes through the ``spec-kitty consolidate`` command in this process (``CliRunner``) on a real
repository with the real Events services. The unmoved controls for coordination and ``single_branch`` are here; the one for ``lanes`` is
``test_done_recorded_after_the_gate.py::test_resume_records_the_done_a_verified_landing_lacks``.
"""

from __future__ import annotations

import re
import shlex
import subprocess
from pathlib import Path
from typing import Any

import pytest
import typer

from specify_cli.consolidation import executor, moved_work, phase_bookkeeping
from specify_cli.consolidation.state import load_state
from specify_cli.status import StoreError
from tests._support.status_seed import status_rows
from tests.consolidation import characterization_support as cs
from tests.terminus.canceled_dependency_support import LANE_A, _commit_in
from tests.terminus.post_approval_support import (
    LATE_PATH,
    REWORK_PATH,
    add_post_approval_commit,
    build_post_approval_mission,
    rework_and_reapprove,
)

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

_CODE = "WORK_MOVED_AFTER_VERIFIED_LANDING"
_LATER_PATH = {"approved rework": REWORK_PATH, "unreviewed commit": LATE_PATH}


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=False)


def _tip(repo: Path, branch: str) -> str | None:
    found = _git(repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}")
    return found.stdout.strip() if found.returncode == 0 else None


def _on_target(mission: cs.ShapeMission, path: str) -> bool:
    return _git(mission.repo, "cat-file", "-e", f"{mission.target_branch}:{path}").returncode == 0


def _done(mission: cs.ShapeMission) -> list[str]:
    return sorted(str(row["wp_id"]) for row in status_rows(mission.feature_dir) if row.get("to_lane") == "done")


def _stopped(*_args: Any, **_kwargs: Any) -> None:
    raise typer.Exit(1)


def _land_without_recording(mission: cs.ShapeMission) -> str:
    """Consolidate up to the verified landing; the recording of its work packages is refused. Returns the landed tip."""
    before = _tip(mission.repo, mission.target_branch)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(phase_bookkeeping, "_record_merged_wps_done_for_merge", _stopped)
        first = cs.run_in_process(mission, cs.consolidate_args(mission, "run"))
    landed = _tip(mission.repo, mission.target_branch)
    state = load_state(mission.repo, mission.mission_id)
    assert first.exit_code == 1 and landed and landed != before, first.output[-3000:]
    assert state is not None and state.reconciliation_passed_target_sha == landed and _done(mission) == [], "fixture: verified, nothing recorded"
    return landed


def _lane_mission(tmp_path: Path, topology: Any) -> cs.ShapeMission:
    return cs._from_coord(build_post_approval_mission(tmp_path, topology), topology, subject_wp="WP01", window_wps=("WP01", "WP02"))


def _move_lane_a(mission: cs.ShapeMission, moved_by: str) -> str:
    if moved_by == "approved rework":
        return rework_and_reapprove(mission.coord_mission(), "WP01")
    return add_post_approval_commit(mission.coord_mission(), LANE_A)


def _follow_printed_git_commands(mission: cs.ShapeMission, refusal: str) -> None:
    """Run, from the repository root, every ``git`` command the refusal printed that changes something, as printed."""
    commands = [line.strip() for line in refusal.splitlines() if line.strip().startswith("git ") and " log " not in line]
    assert commands, refusal
    for command in commands:
        ran = subprocess.run(shlex.split(command), cwd=mission.repo, capture_output=True, text=True, check=False)
        assert ran.returncode == 0, f"{command}\n{ran.stderr}"


@pytest.mark.parametrize("topology", ["lanes", "coord"])
@pytest.mark.parametrize("moved_by", ["approved rework", "unreviewed commit"])
def test_resume_refuses_a_verified_landing_its_lane_moved_past(topology: Any, moved_by: str, tmp_path: Path) -> None:
    mission = _lane_mission(tmp_path, topology)
    lane = mission.lane_branches["WP01"]
    landed = _land_without_recording(mission)
    moved_tip = _move_lane_a(mission, moved_by)

    resumed = cs.run_in_process(mission, cs.consolidate_args(mission, "resume"))

    assert resumed.exit_code == 1 and _CODE in resumed.codes, resumed.output[-3000:]
    assert _done(mission) == [], "work that is not on the target is never recorded as landed"
    assert _tip(mission.repo, lane) == moved_tip and _tip(mission.repo, mission.lane_branches["WP02"]), "no lane was removed"
    assert _tip(mission.repo, mission.target_branch) == landed and not _on_target(mission, _LATER_PATH[moved_by])


@pytest.mark.parametrize("topology", ["lanes", "coord"])
def test_the_printed_route_finishes_the_landing_and_keeps_the_later_commits(topology: Any, tmp_path: Path) -> None:
    mission = _lane_mission(tmp_path, topology)
    landed = _land_without_recording(mission)
    rework_tip = rework_and_reapprove(mission.coord_mission(), "WP01")
    refusal = cs.run_in_process(mission, cs.consolidate_args(mission, "resume"))
    assert _CODE in refusal.codes, refusal.output[-3000:]

    _follow_printed_git_commands(mission, refusal.output)
    finished = cs.run_in_process(mission, cs.consolidate_args(mission, "resume"))

    assert finished.exit_code == 0, finished.output[-3000:]
    assert _done(mission) == ["WP01", "WP02"] and load_state(mission.repo, mission.mission_id) is None, "the Mission is finished and no record is left"
    assert _git(mission.repo, "merge-base", "--is-ancestor", landed, mission.target_branch).returncode == 0, "the verified landing stays"
    assert _git(mission.repo, "branch", "--format=%(refname:short)", "--points-at", rework_tip).stdout.split(), "the later commits are still on a branch"
    assert not _on_target(mission, REWORK_PATH), "the route does not land them: that is a change of its own"


def test_resume_refuses_when_a_reworked_lane_branch_is_gone(tmp_path: Path) -> None:
    """The lane was reworked, then its branch deleted: nothing is recorded, and the route keeps the rework before it finishes."""
    mission = _lane_mission(tmp_path, "coord")
    lane = mission.lane_branches["WP01"]
    _land_without_recording(mission)
    rework_tip = rework_and_reapprove(mission.coord_mission(), "WP01")
    for checkout in _git(mission.repo, "worktree", "list", "--porcelain").stdout.split("\n\n"):
        if f"branch refs/heads/{lane}" in checkout:
            assert _git(mission.repo, "worktree", "remove", "--force", checkout.splitlines()[0].removeprefix("worktree ")).returncode == 0
    assert _git(mission.repo, "branch", "-D", lane).returncode == 0 and _tip(mission.repo, lane) is None

    refusal = cs.run_in_process(mission, cs.consolidate_args(mission, "resume"))

    assert refusal.exit_code == 1 and _CODE in refusal.codes, refusal.output[-3000:]
    assert _done(mission) == [] and not _on_target(mission, REWORK_PATH), "work that is on no landing is never recorded as landed"

    _follow_printed_git_commands(mission, refusal.output)
    finished = cs.run_in_process(mission, cs.consolidate_args(mission, "resume"))

    assert finished.exit_code == 0 and _done(mission) == ["WP01", "WP02"], finished.output[-3000:]
    assert _git(mission.repo, "branch", "--format=%(refname:short)", "--points-at", rework_tip).stdout.split(), "the rework is still on a branch"


def test_resume_refuses_when_the_status_cannot_be_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    mission = _lane_mission(tmp_path, "coord")
    landed = _land_without_recording(mission)
    record = load_state(mission.repo, mission.mission_id)

    def _unreadable(*_args: Any, **_kwargs: Any) -> None:
        raise StoreError("the read service did not answer")

    with monkeypatch.context() as patch:
        patch.setattr(moved_work, "current_wp_rows", _unreadable)
        resumed = cs.run_in_process(mission, cs.consolidate_args(mission, "resume"))

    assert resumed.exit_code == 1 and "could not be read" in resumed.output and "consolidate --resume" in resumed.output, resumed.output[-3000:]
    assert _done(mission) == [] and _tip(mission.repo, mission.target_branch) == landed and _tip(mission.repo, mission.lane_branches["WP01"])
    assert load_state(mission.repo, mission.mission_id) == record, "the record is as it was, so the resume can be run again"


@pytest.fixture(scope="module")
def single_branch_template(module_real_events: None, tmp_path_factory: pytest.TempPathFactory) -> cs.ShapeMission:
    """One approved ``single_branch`` Mission on its own Mission branch, built once and copied per test."""
    return cs.as_template(cs.build_shape(tmp_path_factory.mktemp("sb-8746"), "single_branch"))


def _commit_on_mission_branch(mission: cs.ShapeMission) -> str:
    with cs.lane_checkout(mission, mission.mission_branch) as checkout:
        return _commit_in(checkout, LATE_PATH, "LATE = True\n", "a commit on the Mission branch after the landing")


def test_single_branch_resume_refuses_and_keeps_the_mission_branch(single_branch_template: cs.ShapeMission, tmp_path: Path) -> None:
    mission = cs.copy_mission(single_branch_template, tmp_path / "m")
    _land_without_recording(mission)
    late = _commit_on_mission_branch(mission)

    resumed = cs.run_in_process(mission, cs.consolidate_args(mission, "resume"))

    assert resumed.exit_code == 1 and _CODE in resumed.codes, resumed.output[-3000:]
    assert _done(mission) == [] and _tip(mission.repo, mission.mission_branch) == late, "nothing recorded, and the branch that holds the commit stays"


@pytest.mark.parametrize("target_checked_out_elsewhere", [False, True])
def test_single_branch_route_from_the_mission_branch_checkout_finishes_the_landing(
    target_checked_out_elsewhere: bool, single_branch_template: cs.ShapeMission, tmp_path: Path
) -> None:
    """The rework is committed in the repository root checkout, on the Mission branch, where a single_branch Mission works.

    With the target checked out in another worktree git refuses to switch the root to it, so the route resets in place.
    """
    mission = cs.copy_mission(single_branch_template, tmp_path / "m")
    _land_without_recording(mission)
    assert _git(mission.repo, "checkout", "-q", mission.mission_branch).returncode == 0
    if target_checked_out_elsewhere:
        assert _git(mission.repo, "worktree", "add", "-q", str(tmp_path / "target-checkout"), mission.target_branch).returncode == 0
    late = _commit_in(mission.repo, LATE_PATH, "LATE = True\n", "rework on the Mission branch after the landing")
    refusal = cs.run_in_process(mission, cs.consolidate_args(mission, "resume"))
    assert refusal.exit_code == 1 and _CODE in refusal.codes, refusal.output[-3000:]

    _follow_printed_git_commands(mission, refusal.output)
    finished = cs.run_in_process(mission, cs.consolidate_args(mission, "resume"))

    assert finished.exit_code == 0, finished.output[-3000:]
    assert _done(mission) == ["WP01", "WP02"] and load_state(mission.repo, mission.mission_id) is None
    assert _git(mission.repo, "branch", "--format=%(refname:short)", "--points-at", late).stdout.split(), "the later commit is still on a branch"
    if not target_checked_out_elsewhere:  # held elsewhere, the root stays on the Mission branch: the known single_branch leftover
        assert _git(mission.repo, "status", "--porcelain", "--untracked-files=no").stdout == "", "the checkout is left clean, on the target"


def test_single_branch_mission_branch_is_deleted_only_at_its_recorded_tip(single_branch_template: cs.ShapeMission, tmp_path: Path) -> None:
    """The landing is recorded, then the run stops (a rejected push); a commit made on the Mission branch after that is not deleted with it."""
    mission = cs.copy_mission(single_branch_template, tmp_path / "m")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(executor, "_phase_push", _stopped)
        cs.run_in_process(mission, cs.consolidate_args(mission, "run"))
    assert _done(mission) == ["WP01", "WP02"], "fixture: the landing is recorded"
    late = _commit_on_mission_branch(mission)

    resumed = cs.run_in_process(mission, cs.consolidate_args(mission, "resume"))

    assert resumed.exit_code == 75 and "COORD_MOVED_AFTER_LANDING" in resumed.codes, resumed.output[-3000:]
    assert _tip(mission.repo, mission.mission_branch) == late
    # #8825: the commit was made before this resume started, so the refusal may not place it in the teardown,
    # and the listing it prints shows that commit.
    refusal = " ".join(resumed.output.split())
    assert "during teardown" not in refusal and "while teardown" not in refusal, refusal[-1500:]
    [listing] = re.findall(r"`(git log [^`]+)`", refusal)
    listed = subprocess.run(shlex.split(listing), cwd=mission.repo, capture_output=True, text=True, check=False)
    assert listed.returncode == 0 and f"commit {late}" in listed.stdout, f"{listing}\n{listed.stdout}{listed.stderr}"


def test_an_unmoved_coordination_landing_resumes(tmp_path: Path) -> None:
    mission = _lane_mission(tmp_path, "coord")
    _land_without_recording(mission)

    resumed = cs.run_in_process(mission, cs.consolidate_args(mission, "resume"))

    assert resumed.exit_code == 0 and _done(mission) == ["WP01", "WP02"], resumed.output[-3000:]


def test_an_unmoved_single_branch_landing_resumes_and_removes_its_branch(single_branch_template: cs.ShapeMission, tmp_path: Path) -> None:
    mission = cs.copy_mission(single_branch_template, tmp_path / "m")
    _land_without_recording(mission)

    resumed = cs.run_in_process(mission, cs.consolidate_args(mission, "resume"))

    assert resumed.exit_code == 0, resumed.output[-3000:]
    assert _done(mission) == ["WP01", "WP02"] and _tip(mission.repo, mission.mission_branch) is None
