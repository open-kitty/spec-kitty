"""An operator cancels a whole Mission: a recorded decision that moves nothing and stops all of its work.

Driven through the REAL CLI (a subprocess) and the real Events services.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from specify_cli.status import derive_mission_lifecycle, materialize_snapshot
from specify_cli.status.mission_rows import MissionRowType, mission_history
from specify_cli.status.served_status import mission_id_of
from tests.terminus.conftest import CoordMission, blob_present_at, run_terminus
from tests.terminus.post_approval_support import WP01_PATH, build_post_approval_mission

pytestmark = [pytest.mark.integration, pytest.mark.git_repo, pytest.mark.usefixtures("real_events")]


def _run(mission: CoordMission, *args: str) -> tuple[int, str]:
    done = run_terminus(mission, list(args))
    return done.returncode, done.stdout + done.stderr


def _cancel(mission: CoordMission, reason: str = "the customer left") -> tuple[int, dict[str, object]]:
    done = run_terminus(mission, ["mission", "cancel", mission.slug, "--reason", reason, "--json"])
    assert done.stdout, done.stderr
    return done.returncode, json.loads(done.stdout)


def _lanes(mission: CoordMission) -> dict[str, str]:
    return {wp_id: row["lane"] for wp_id, row in materialize_snapshot(mission.feature_dir).work_packages.items()}


@pytest.mark.parametrize("topology", ["lanes", "coord"])
def test_nothing_of_a_cancelled_mission_goes_on(tmp_path: Path, topology: str) -> None:
    mission = build_post_approval_mission(tmp_path, topology)
    before, target = _lanes(mission), mission.rev(mission.target_branch)

    code, answer = _cancel(mission)

    assert code == 0, answer
    assert answer["authority"]["basis"] == "asserted"  # type: ignore[index]
    (item,) = mission_history(mission.repo, mission_id_of(mission.feature_dir), [MissionRowType.MISSION_CANCELLED]).rows
    assert item.row.actual_instance.payload.reason == "the customer left"
    assert derive_mission_lifecycle(mission.feature_dir).state == "cancelled"

    attempts = [
        ("agent", "status", "emit", "WP02", "--to", "in_progress", "--actor", "someone", "--force", "--reason", "carry on", "--mission", mission.slug),
        ("agent", "tasks", "move-task", "WP02", "--to", "in_progress", "--force", "--note", "carry on", "--mission", mission.slug),
        ("agent", "tasks", "discontinue", "WP02", "--reason", "not needed", "--mission", mission.slug),
        ("agent", "action", "implement", "WP02", "--agent", "someone", "--mission", mission.slug),
        ("accept", "--mission", mission.slug),
        ("consolidate", "--mission", mission.slug),
        ("consolidate", "--mission", mission.slug, "--dry-run", "--json"),
    ]
    for attempt in attempts:
        refused, output = _run(mission, *attempt)
        assert refused != 0, attempt
        assert "MISSION_CANCELLED" in output and "Traceback" not in output, (attempt, output)
    assert (_lanes(mission), mission.rev(mission.target_branch)) == (before, target)


def test_an_operator_takes_a_cancelled_mission_up_again(tmp_path: Path) -> None:
    mission = build_post_approval_mission(tmp_path, "lanes")
    assert _cancel(mission)[0] == 0

    code, output = _run(mission, "mission", "reopen", mission.slug, "--reason", "they came back")
    assert code == 0, output

    landed, output = _run(mission, "consolidate", "--mission", mission.slug)
    assert landed == 0, output
    assert blob_present_at(mission.repo, mission.target_branch, WP01_PATH)


def test_a_cancellation_that_says_nothing_new_or_comes_too_late_is_refused(tmp_path: Path) -> None:
    mission = build_post_approval_mission(tmp_path, "lanes")
    code, answer = _cancel(mission, reason=" ")
    assert (code, "Give the reason" in str(answer)) == (1, True)

    assert _run(mission, "consolidate", "--mission", mission.slug)[0] == 0
    code, answer = _cancel(mission)
    assert (code, "has landed" in str(answer)) == (1, True)
