"""#3933: ``mark-status`` leaves the coordination worktree clean: the subtask record goes to the ledger, no file waits for a commit."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.integration.cli_mission_fixture_7545 import create_mission, dirty, flat, init_repo

pytestmark = [pytest.mark.usefixtures("real_events"), pytest.mark.integration, pytest.mark.git_repo, pytest.mark.timeout(900)]


@pytest.fixture()
def mission(tmp_path: Path):
    repo, env = init_repo(tmp_path)
    mission = create_mission(repo, env, "delta", topology="coord")
    mission.run("agent", "action", "implement", "WP01", "--agent", "claude", "--mission", mission.slug, check=True)
    return mission


def test_mark_status_leaves_the_coordination_worktree_clean(mission) -> None:
    coord = mission.coordination_worktree()

    proc = mission.run("agent", "tasks", "mark-status", "T001", "--status", "done", "--mission", mission.slug)

    assert proc.returncode == 0, flat(proc)[-2000:]
    assert dirty(coord) == []
