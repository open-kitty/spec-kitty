"""A Mission whose lifecycle names every state in its own words is planned, worked, reviewed and landed (#8712).

The definition is the pinned software-dev with each state renamed, the initial one included, and nothing else
changed: Core has never heard of any of the names. The real ``spec-kitty`` CLI drives it, a subprocess on this
checkout's source. Before, supplying such a definition was refused with ``LIFECYCLE_NOT_RECORDABLE``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tests._meta_write_support import record_fixture_acceptance
from tests._support.mission_definition import record_renamed
from tests.integration.test_default_mission_consolidate_lands_primary import _ANALYSIS
from tests.integration.test_default_mission_implement_claim import _cli, _ok
from tests.specify_cli.cli.commands.agent.test_finalize_topology_settlement import DefaultMission, git, make_default_mission

pytestmark = [pytest.mark.usefixtures("module_real_events"), pytest.mark.integration, pytest.mark.git_repo, pytest.mark.non_sandbox, pytest.mark.slow]

_NAMES = {
    "planned": "in-its-crate",
    "claimed": "spoken-for",
    "in_progress": "being-hung",
    "for_review": "ready-to-view",
    "in_review": "being-viewed",
    "approved": "passed",
    "done": "on-show",
    "blocked": "awaiting-parts",
    "canceled": "sent-back",
}


def _board(mission: DefaultMission) -> dict[str, Any]:
    payload: dict[str, Any] = json.loads(_ok(_cli(mission, "agent", "tasks", "status", "--mission", mission.slug, "--json")).stdout)
    return payload


def _states(mission: DefaultMission) -> dict[str, str]:
    return {row["id"]: row["lane"] for row in _board(mission)["work_packages"]}


def _move(mission: DefaultMission, wp_id: str, state: str, agent: str, *extra: str) -> None:
    _ok(_cli(mission, "agent", "tasks", "move-task", wp_id, "--to", state, "--mission", mission.slug, "--agent", agent, *extra))


def test_a_mission_runs_in_its_own_words(tmp_path: Path) -> None:
    mission = make_default_mission(tmp_path, ("src/a.py",), standing_on="work")
    record_renamed(mission.root_mission_dir, _NAMES)
    (mission.root_mission_dir / "plan.md").write_text("# Plan\n", encoding="utf-8")
    git(mission.root, "add", "-A")
    git(mission.root, "commit", "-qm", "the gallery's own lifecycle")

    _ok(_cli(mission, "agent", "mission", "finalize-tasks", "--mission", mission.slug, "--json"))
    analysis = tmp_path / "analysis.md"
    analysis.write_text(_ANALYSIS, encoding="utf-8")
    _ok(_cli(mission, "agent", "mission", "record-analysis", "--mission", mission.slug, "--input-file", str(analysis)))
    assert _states(mission) == {"WP01": "in-its-crate"}

    _ok(_cli(mission, "agent", "action", "implement", "WP01", "--agent", "impl", "--mission", mission.slug))
    working = _board(mission)
    assert [row["lane"] for row in working["work_packages"]] == ["being-hung"]
    assert working["weighted_percentage"] == 30.0

    owned = mission.root / "src" / "a.py"
    owned.parent.mkdir(parents=True, exist_ok=True)
    owned.write_text("A = 1\n", encoding="utf-8")
    git(mission.root, "add", "src/a.py")
    git(mission.root, "commit", "-qm", "feat(WP01): hang the picture")
    _move(mission, "WP01", "ready-to-view", "impl", "--note", "ready")

    _ok(_cli(mission, "agent", "action", "review", "WP01", "--agent", "viewer", "--mission", mission.slug))
    assert _states(mission) == {"WP01": "being-viewed"}
    _move(mission, "WP01", "passed", "viewer", "--note", "it hangs straight")
    assert _states(mission) == {"WP01": "passed"}

    board = _ok(_cli(mission, "agent", "tasks", "status", "--mission", mission.slug)).stdout
    assert "Approved (merge when all WPs approved)" in board
    assert "Passed" in board  # its own column

    record_fixture_acceptance(mission.root, mission.slug)
    _ok(_cli(mission, "consolidate", "--mission", mission.slug))
    assert git(mission.root, "show", "work:src/a.py") == "A = 1"
    landed = _board(mission)
    assert [row["lane"] for row in landed["work_packages"]] == ["on-show"]
    assert (landed["done_count"], landed["weighted_percentage"]) == (1, 100.0)
