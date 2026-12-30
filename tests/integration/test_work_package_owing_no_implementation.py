"""A work package authored with ``owned_files: []`` reaches ``done`` with no commit of its own (#8630).

Operator ruling, 28 December 2026: a work package that owes no implementation says so in its task
file, and Open Packs v0.6.0's ``implementation-ready`` then passes it on every move it guards,
``approved -> done`` included, which ``consolidate`` records unforced. Driven through the real CLI
from ``finalize-tasks``, which must accept the declaration and give the work package a lane.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.integration.test_6715_consolidate_lane_evidence import _BANNER, _commit_specs, _sk, drive, lanes_of, on_target
from tests.integration.test_accept_consolidate_canceled_lane_7881 import _setup

pytestmark = [pytest.mark.usefixtures("real_events"), pytest.mark.integration, pytest.mark.git_repo, pytest.mark.timeout(1200)]


def test_a_declared_empty_work_package_is_finalized_reviewed_and_landed(tmp_path: Path) -> None:
    mission = _setup(tmp_path, wp02_depends_on_wp01=True, wp01_owes_none=True)
    lanes = json.loads((mission.feature_dir / "lanes.json").read_text(encoding="utf-8"))["lanes"]
    assert [lane["lane_id"] for lane in lanes if "WP01" in lane["wp_ids"]] == ["lane-planning"]
    _sk(mission, "agent", "mission", "finalize-tasks", "--mission", mission.slug, "--json", check=True)
    _commit_specs(mission.repo)

    slug = mission.slug
    _sk(mission, "agent", "action", "implement", "WP01", "--agent", "alice", "--mission", slug, check=True)
    _sk(mission, "agent", "tasks", "mark-status", "T1", "--status", "done", "--mission", slug)
    _sk(mission, "agent", "tasks", "move-task", "WP01", "--to", "for_review", "--agent", "alice", "--note", "decided", "--mission", slug, check=True)
    _sk(mission, "agent", "action", "review", "WP01", "--agent", "bob", "--mission", slug, check=True)
    _sk(mission, "agent", "tasks", "move-task", "WP01", "--to", "approved", "--agent", "bob", "--note", "agreed", "--mission", slug, check=True)
    _commit_specs(mission.repo)
    drive(mission, "WP02", "T2", implementer="alice", reviewer="bob", owned_path="src/m2/real.py")

    landed = _sk(mission, "consolidate", "--mission", slug)

    output = landed.stdout + landed.stderr
    assert landed.returncode == 0 and _BANNER in output, output[-3000:]
    assert lanes_of(mission) == {"WP01": "done", "WP02": "done"}
    assert on_target(mission, "src/m2/real.py")
