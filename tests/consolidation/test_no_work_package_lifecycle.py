"""Commands that land or recover Work Packages refuse a Mission that records no lifecycle, before they write (FR-005).

``consolidate`` records each landed Work Package ``done`` and ``implement --recover`` recreates
lane checkouts and moves Work Packages: both need the lifecycle the Mission's recorded definition
authors. Each journey runs the real CLI on a coordination Mission with two approved lanes whose
record was removed (no definition) or authors no lifecycle, and must refuse by that record's own
code with every branch, checkout and untracked file as it was. The last two tests are the positive
controls: the same Mission, with its record, forecasts cleanly and is recovered.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from tests._support.mission_definition import record_without_lifecycle
from tests.consolidation.stale_sibling_lane_support import StaleSiblingMission, build_stale_sibling_mission
from tests.integration.test_default_mission_consolidate_lands_primary import build as build_default_mission
from tests.integration.test_default_mission_consolidate_lands_primary import consolidate as consolidate_default_mission
from tests.terminus.conftest import CoordMission, git_out, run_terminus

pytestmark = [pytest.mark.integration, pytest.mark.git_repo, pytest.mark.slow]

_NO_LIFECYCLE = "MISSION_HAS_NO_WORK_PACKAGES"
_NO_DEFINITION = "MISSION_DEFINITION_NOT_FOUND"


def _without_lifecycle(mission: CoordMission, code: str) -> None:
    """Commit the Mission's record as the one that gives ``code``."""
    shutil.rmtree(mission.feature_dir / "mission-type", ignore_errors=True)
    if code == _NO_LIFECYCLE:
        record_without_lifecycle(mission.feature_dir)
    git_out(mission.repo, "add", "-A", "--", str(mission.feature_dir))
    git_out(mission.repo, "commit", "-qm", "record")


def _state(repo: Path) -> dict[str, str]:
    """Every ref, every worktree, and the uncommitted and ignored paths of the repository root checkout."""
    return {
        "refs": git_out(repo, "for-each-ref", "--format=%(refname) %(objectname)"),
        "worktrees": git_out(repo, "worktree", "list", "--porcelain"),
        "files": git_out(repo, "status", "--porcelain", "--ignored", "--untracked-files=all"),
    }


def _output(result: subprocess.CompletedProcess[str]) -> str:
    return (result.stdout or "") + (result.stderr or "")


@pytest.mark.parametrize("code", [_NO_DEFINITION, _NO_LIFECYCLE])
def test_consolidate_refuses_before_it_writes(tmp_path: Path, code: str) -> None:
    mission = build_stale_sibling_mission(tmp_path).mission
    _without_lifecycle(mission, code)
    before = _state(mission.repo)

    runs = {
        "dry-run": ("--dry-run",),
        "real": (),
        "attest": ("--attest-canceled-superseded", "WP01", "--attest-reason", "checked by hand"),
    }
    for name, extra in runs.items():
        result = run_terminus(mission, ["consolidate", "--mission", mission.slug, *extra])
        output = _output(result)
        assert result.returncode == 1, (name, output)
        assert code in output and "Traceback" not in output, (name, output)
        assert _state(mission.repo) == before, (name, output)

    # The missing lifecycle explains a missing lanes.json, so it is named first.
    (mission.repo / "kitty-specs" / mission.slug / "lanes.json").unlink()
    for name in ("dry-run", "real"):
        output = _output(run_terminus(mission, ["consolidate", "--mission", mission.slug, *runs[name]]))
        assert code in output and output.count(f"{code}:") == 1, (name, output)


@pytest.mark.usefixtures("real_events")
def test_consolidate_asks_again_once_it_restores_the_coordination_worktree(tmp_path: Path) -> None:
    """A Mission whose files live only on its coordination branch has no record to read until its worktree is back."""
    built = build_default_mission(tmp_path)
    mission_dir = built.coord_worktree / built.rel
    shutil.rmtree(mission_dir / "mission-type")
    record_without_lifecycle(mission_dir)
    git_out(built.coord_worktree, "add", "-A")
    git_out(built.coord_worktree, "commit", "-qm", "record")
    git_out(built.root, "worktree", "remove", "--force", str(built.coord_worktree))
    refs = git_out(built.root, "for-each-ref", "--format=%(refname) %(objectname)")

    result = consolidate_default_mission(built)

    output = _output(result)
    assert result.returncode == 1 and _NO_LIFECYCLE in output and "Traceback" not in output, output
    assert git_out(built.root, "for-each-ref", "--format=%(refname) %(objectname)") == refs, output


def _lose_a_lane_checkout(scenario: StaleSiblingMission) -> Path:
    git_out(scenario.mission.repo, "worktree", "remove", "--force", str(scenario.lane_a_worktree))
    return scenario.lane_a_worktree


@pytest.mark.parametrize("code", [_NO_DEFINITION, _NO_LIFECYCLE])
def test_recover_refuses_before_it_writes(tmp_path: Path, code: str) -> None:
    scenario = build_stale_sibling_mission(tmp_path)
    mission = scenario.mission
    _without_lifecycle(mission, code)
    _lose_a_lane_checkout(scenario)
    before = _state(mission.repo)

    result = run_terminus(mission, ["implement", "WP01", "--mission", mission.slug, "--recover", "--json"])

    assert result.returncode == 1, _output(result)
    payload = json.loads(result.stdout)
    assert payload["status"] == "error" and code in payload["error"], payload
    assert _state(mission.repo) == before


def test_a_recorded_lifecycle_lets_the_forecast_run(tmp_path: Path) -> None:
    mission = build_stale_sibling_mission(tmp_path).mission
    output = _output(run_terminus(mission, ["consolidate", "--mission", mission.slug, "--dry-run"]))
    assert _NO_DEFINITION not in output and _NO_LIFECYCLE not in output, output


def test_a_recorded_lifecycle_lets_recovery_restore_the_checkout(tmp_path: Path) -> None:
    scenario = build_stale_sibling_mission(tmp_path)
    lost = _lose_a_lane_checkout(scenario)

    result = run_terminus(scenario.mission, ["implement", "WP01", "--mission", scenario.mission.slug, "--recover", "--json"])

    assert result.returncode == 0, _output(result)
    assert json.loads(result.stdout)["worktrees_recreated"] == 1
    assert lost.is_dir()
