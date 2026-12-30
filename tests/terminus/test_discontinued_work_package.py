"""An operator discontinues a work package: a record of the decision, not a move, that keeps its work out.

Driven through the REAL CLI (a subprocess) and the real Events services.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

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
