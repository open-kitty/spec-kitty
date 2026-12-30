"""An operator discontinues a work package: a record of the decision, not a move, that keeps its work out.

Driven through the REAL CLI (a subprocess) and the real Events services.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from runtime.next.decision import _find_first_wp_by_lane
from runtime.next.runtime_bridge_decision_mapping import _count_acceptable_endings
from runtime.next.runtime_bridge_guards import _should_advance_wp_step
from specify_cli.status import Standing, materialize_snapshot, read_event_stream, recorded_standing
from tests.terminus.conftest import CoordMission, blob_present_at, run_terminus
from tests.terminus.post_approval_support import WP01_PATH, WP02_PATH, build_post_approval_mission

pytestmark = [pytest.mark.integration, pytest.mark.git_repo, pytest.mark.usefixtures("real_events")]


def _discontinue(mission: CoordMission, *flags: str, reason: str = "WP01 covers it") -> tuple[int, dict[str, object]]:
    done = run_terminus(mission, ["agent", "tasks", "discontinue", "WP02", "--mission", mission.slug, "--reason", reason, "--json", *flags])
    assert done.stdout, done.stderr
    return done.returncode, json.loads(done.stdout)


def _move(mission: CoordMission, to: str, *flags: str) -> tuple[int, str]:
    moved = run_terminus(mission, ["agent", "status", "emit", "WP02", "--to", to, "--actor", "someone", *flags, "--mission", mission.slug])
    return moved.returncode, moved.stdout + moved.stderr


def test_a_discontinued_work_package_keeps_its_state_and_stays_out_of_the_landing(tmp_path: Path) -> None:
    mission = build_post_approval_mission(tmp_path, "lanes")

    code, answer = _discontinue(mission)

    assert code == 0, answer
    assert answer["authority"] == {**answer["authority"], "basis": "asserted"}  # type: ignore[dict-item]
    row = materialize_snapshot(mission.feature_dir).work_packages["WP02"]
    assert (row["lane"], recorded_standing(row), row["cancellation_reason"]) == ("approved", Standing.DISCONTINUED, "WP01 covers it")
    act = read_event_stream(mission.feature_dir).annotations[-1]
    assert act.authority == {"kind": "operator", "basis": "asserted"}
    assert act.policy_metadata == {"discontinued": True, "lane_head": mission.rev(mission.lane_branches["WP02"])}

    refused, message = _move(mission, "in_progress", "--force", "--reason", "carry on")
    assert refused != 0
    assert "WORK_PACKAGE_DISCONTINUED" in message

    landed = run_terminus(mission, ["consolidate", "--mission", mission.slug])
    assert landed.returncode == 0, landed.stdout + landed.stderr
    assert blob_present_at(mission.repo, mission.target_branch, WP01_PATH)
    assert not blob_present_at(mission.repo, mission.target_branch, WP02_PATH)
    states = materialize_snapshot(mission.feature_dir).work_packages
    assert (states["WP01"]["lane"], states["WP02"]["lane"]) == ("done", "approved")


def test_an_operator_takes_a_discontinued_work_package_up_again(tmp_path: Path) -> None:
    mission = build_post_approval_mission(tmp_path, "lanes")
    assert _discontinue(mission)[0] == 0

    assert _discontinue(mission, "--resume", reason="WP01 does not cover it")[0] == 0

    assert recorded_standing(materialize_snapshot(mission.feature_dir).work_packages["WP02"]) is Standing.ACCEPTED
    assert _move(mission, "in_progress", "--force", "--reason", "carry on")[0] == 0


def test_an_act_that_says_nothing_new_or_too_late_is_refused(tmp_path: Path) -> None:
    mission = build_post_approval_mission(tmp_path, "lanes")

    code, answer = _discontinue(mission, "--resume")
    assert code == 1
    assert "WP02 is not discontinued" in str(answer)

    assert run_terminus(mission, ["consolidate", "--mission", mission.slug]).returncode == 0
    code, answer = _discontinue(mission)
    assert code == 1
    assert "WP02's work has landed" in str(answer)


@pytest.mark.parametrize("state", ["in_progress", "for_review"])
def test_nobody_waits_for_a_discontinued_work_package_that_was_started(tmp_path: Path, state: str) -> None:
    """The board says it was stopped and why; ``next`` neither hands it out nor waits for it; ``accept`` holds nothing against it."""
    mission = build_post_approval_mission(tmp_path, "lanes")
    assert _move(mission, "in_progress", "--force", "--reason", "rework")[0] == 0
    if state == "for_review":
        assert _move(mission, "for_review", "--force", "--reason", "ready")[0] == 0
    assert _find_first_wp_by_lane(mission.feature_dir, state) == "WP02"
    assert _discontinue(mission)[0] == 0

    assert _find_first_wp_by_lane(mission.feature_dir, state) is None
    assert _count_acceptable_endings(mission.feature_dir) == 2
    assert _should_advance_wp_step("review", mission.feature_dir) is True

    status = json.loads(run_terminus(mission, ["agent", "tasks", "status", "--mission", mission.slug, "--json"]).stdout)
    assert [(row["id"], row["lane"], row["discontinued_reason"]) for row in status["work_packages"]] == [
        ("WP01", "approved", None),
        ("WP02", state, "WP01 covers it"),
    ]
    accepted = json.loads(run_terminus(mission, ["accept", "--mission", mission.slug, "--no-commit", "--json"]).stdout)
    assert accepted["all_done"] is True
    # The fixture has no planning files, so accept stops on those; none of its findings is about WP02.
    assert not [check for check in accepted["failed_checks"] if "WP02" in check["detail"]], accepted["failed_checks"]
