"""Consolidation follows what the recorded lifecycle declares about a state, never what the state is called.

Every Mission here runs the foundation lifecycle with its state names swapped
(:data:`tests._support.mission_definition.SWAPPED_NAMES`): accepted work is ``blocked``, landed work
``approved`` and work kept out of the landing ``done``. Core that went by a name would land what is
excluded or refuse what is accepted. Driven through the REAL CLI and the real Events services.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from specify_cli.status import ReviewResult, Standing, materialize_snapshot, recorded_standing
from specify_cli.lanes.worktree_allocator import allocate_lane_worktree
from tests._support.mission_definition import record_renamed
from tests._support.status_seed import start_ledger
from tests.terminus import lanes_fixture, post_approval_support
from tests.terminus.canceled_dependency_support import _commit_in
from tests.terminus.conftest import CoordMission, _git, blob_present_at, pin_planning_commit, run_terminus
from tests.terminus.mixed_lane_support import transition
from tests.terminus.post_approval_support import WP01_PATH, WP02_PATH
from specify_cli.lanes.branch_naming import mission_branch_name
from specify_cli.lanes.models import ExecutionLane
from specify_cli.lanes.persistence import write_lanes_json

pytestmark = [pytest.mark.integration, pytest.mark.git_repo, pytest.mark.usefixtures("real_events")]

ACCEPTED, LANDED, EXCLUDED = "blocked", "approved", "done"
_PATHS = {"WP01": WP01_PATH, "WP02": WP02_PATH}


def _mission(tmp_path: Path, *, shared_lane: bool = False, wp02_depends_on_wp01: bool = False, declares_exclusion: bool = True) -> CoordMission:
    """Two work packages, claimed and with one commit each; nothing is submitted yet."""
    mid8 = "01M8702Z"
    mission_id, slug = (mid8 + "0" * 26)[:26], f"terminus-{mid8}"
    branch = mission_branch_name(slug, mission_id=mission_id)
    repo, home = tmp_path / "repo", tmp_path / "home"
    home.mkdir()
    mission = CoordMission(
        repo=repo,
        home=home,
        feature_dir=repo / "kitty-specs" / slug,
        slug=slug,
        mission_id=mission_id,
        mid8=mid8,
        coord_branch=branch,
        target_branch="develop",
    )
    lanes_fixture._init_repo(repo, "develop")
    (repo / ".gitignore").write_text(".worktrees/\n", encoding="utf-8")
    (mission.feature_dir / "tasks").mkdir(parents=True)
    record_renamed(mission.feature_dir, declares_exclusion=declares_exclusion)
    lanes_fixture._write_meta(mission, "develop")
    manifest = post_approval_support._lane_manifest(slug, mission_id, branch, "develop")
    if shared_lane or wp02_depends_on_wp01:

        def lane(lane_id: str, wp_ids: tuple[str, ...], depends_on: tuple[str, ...] = ()) -> ExecutionLane:
            return ExecutionLane(
                lane_id=lane_id, wp_ids=wp_ids, write_scope=("src/pkg",), predicted_surfaces=("code",), depends_on_lanes=depends_on, parallel_group=0
            )

        manifest.lanes = [lane("lane-a", ("WP01", "WP02"))] if shared_lane else [lane("lane-a", ("WP01",)), lane("lane-b", ("WP02",), ("lane-a",))]
    write_lanes_json(mission.feature_dir, manifest)
    pin_planning_commit(repo, mission.feature_dir)
    for wp in _PATHS:
        (mission.feature_dir / "tasks" / f"{wp}-work.md").write_text(post_approval_support._wp_file(wp), encoding="utf-8")
    start_ledger(mission.feature_dir)
    _git(repo, "add", ".gitignore", f"kitty-specs/{slug}")
    _git(repo, "commit", "-qm", f"chore({slug}): bootstrap")
    _git(repo, "branch", branch)
    for wp, path in _PATHS.items():
        tree, mission.lane_branches[wp] = allocate_lane_worktree(repo, slug, wp, manifest)
        for state in ("planned", "claimed", "in_progress"):
            transition(mission, wp, state, actor="implementer")
        _commit_in(tree, path, f"def {wp.lower()}() -> int:\n    return 1\n", f"feat({slug}): {wp}")
        transition(mission, wp, "for_review", actor="implementer", subtasks_complete=True)
        _accept(mission, wp)
    return mission


def _accept(mission: CoordMission, wp: str) -> None:
    transition(mission, wp, "in_review", actor="reviewer")
    verdict = ReviewResult(reviewer="reviewer", verdict="approved", reference=f"review-{wp}")
    transition(mission, wp, ACCEPTED, actor="reviewer", review_ref=f"review-{wp}", review_result=verdict)


def _exclude(mission: CoordMission, wp: str) -> None:
    transition(mission, wp, EXCLUDED, actor="someone", reason_source="operator", reason="operator: scope removed")


def _consolidate(mission: CoordMission) -> tuple[int, str]:
    run = run_terminus(mission, ["consolidate", "--mission", mission.slug])
    return run.returncode, run.stdout + run.stderr


def _state(mission: CoordMission, wp: str) -> tuple[str, Standing | None]:
    row = materialize_snapshot(mission.feature_dir).work_packages[wp]
    return row["lane"], recorded_standing(row)


def _on_target(mission: CoordMission, wp: str) -> bool:
    return blob_present_at(mission.repo, mission.target_branch, _PATHS[wp])


def test_accepted_work_lands_and_excluded_work_stays_out(tmp_path: Path) -> None:
    mission = _mission(tmp_path)
    _exclude(mission, "WP02")

    code, output = _consolidate(mission)

    assert code == 0, output
    assert (_on_target(mission, "WP01"), _on_target(mission, "WP02")) == (True, False)
    assert (_state(mission, "WP01"), _state(mission, "WP02")) == ((LANDED, Standing.LANDED), (EXCLUDED, Standing.EXCLUDED))
    accepted = run_terminus(mission, ["accept", "--mission", mission.slug, "--mode", "checklist", "--json", "--lenient"])
    assert "not a finished state" not in accepted.stdout + accepted.stderr


def _discontinue(mission: CoordMission, wp: str) -> None:
    done = run_terminus(mission, ["agent", "tasks", "discontinue", wp, "--mission", mission.slug, "--reason", "scope removed"])
    assert done.returncode == 0, done.stdout + done.stderr


@pytest.mark.parametrize(("stop", "state"), [pytest.param(_exclude, EXCLUDED, id="excluded"), pytest.param(_discontinue, "discontinued", id="discontinued")])
@pytest.mark.parametrize("arrangement", ["shared_lane", "wp02_depends_on_wp01"])
def test_work_kept_out_that_an_accepted_branch_carries_is_refused(tmp_path: Path, arrangement: str, stop: Callable[[CoordMission, str], None], state: str) -> None:
    mission = _mission(tmp_path, **{arrangement: True})
    before = mission.rev("develop")
    stop(mission, "WP01")

    code, output = _consolidate(mission)

    assert code != 0, output
    if arrangement == "wp02_depends_on_wp01":
        assert f"is work of WP01, which is in {state!r} and is kept out of the landing" in output, output
    assert "WP01" in output
    assert (mission.rev("develop"), _state(mission, "WP02")) == (before, (ACCEPTED, Standing.ACCEPTED))


@pytest.mark.parametrize("arrangement", ["shared_lane", "wp02_depends_on_wp01"])
def test_work_that_ended_undeclared_is_refused_while_a_branch_holds_it(tmp_path: Path, arrangement: str) -> None:
    """Charter ADR-0099, decision 3: no landing, no landing step in this run and no declared exclusion; the refusal names it."""
    mission = _mission(tmp_path, declares_exclusion=False, **{arrangement: True})
    before = mission.rev("develop")
    _exclude(mission, "WP01")

    code, output = _consolidate(mission)

    assert code == 1, output
    assert f"INCORPORATION_UNDECLARED: WP01 is in state {EXCLUDED!r}" in output, output
    assert WP01_PATH in output
    assert (mission.rev("develop"), _state(mission, "WP02")) == (before, (ACCEPTED, Standing.ACCEPTED))


def test_work_that_ended_undeclared_off_the_landing_branches_does_not_stop_it(tmp_path: Path) -> None:
    mission = _mission(tmp_path, declares_exclusion=False)
    _exclude(mission, "WP02")

    code, output = _consolidate(mission)

    assert code == 0, output
    assert (_on_target(mission, "WP01"), _on_target(mission, "WP02")) == (True, False)


def test_a_commit_after_acceptance_is_refused(tmp_path: Path) -> None:
    mission = _mission(tmp_path)
    late = post_approval_support.add_post_approval_commit(mission)

    code, output = _consolidate(mission)

    assert code != 0, output
    assert "LANE_MOVED_AFTER_APPROVAL" in output
    assert late[:7] in output
    assert not _on_target(mission, "WP01")


def test_a_merge_nobody_reviewed_is_refused(tmp_path: Path) -> None:
    mission = _mission(tmp_path)
    tree = post_approval_support.lane_worktree(mission, "lane-a")
    _git(tree, "merge", "--no-commit", "--no-ff", "develop", "-q")
    (tree / "src" / "pkg" / "smuggled.py").write_text("SMUGGLED = True\n", encoding="utf-8")
    _git(tree, "add", "src/pkg/smuggled.py")
    _git(tree, "commit", "-qm", "merge develop", "--allow-empty")

    code, output = _consolidate(mission)

    assert code != 0, output
    assert not _on_target(mission, "WP01")


def test_unfinished_work_on_a_branch_is_refused_by_its_state(tmp_path: Path) -> None:
    mission = _mission(tmp_path)
    transition(mission, "WP02", "in_progress", actor="implementer", review_ref="review-WP02-rejected")

    code, output = _consolidate(mission)

    assert code != 0, output
    assert "WP02" in output
    assert "in_progress" in output
    assert not _on_target(mission, "WP01")
