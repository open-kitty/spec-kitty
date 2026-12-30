"""The forecast reports the claim verdict the fresh run reaches (FR-013, US5, NFR-010; WP17).

``consolidate --dry-run --json`` builds the same reconciliation claim the fresh run builds. These
tests run both on one unmutated Mission (two copies of one template) and compare their claim-time
verdicts through the entry point, not through the claim inputs (the field-level parity lives in
``test_claim_inputs_parity.py``).

A fixture that cannot reach the state under test raises :class:`FixtureNotReached` (a
``RuntimeError``), never an ``AssertionError``.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from tests.consolidation import characterization_support as cs
from tests.terminus import rollback_harness
from tests.terminus.canceled_dependency_support import WP01_PATH
from tests.terminus.conftest import PlantedChange, build_coord_mission_mixed_lane_canceled

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

CLAIM_REFUSED_FORECAST = "CLAIM_REFUSED_FORECAST"
CANCELED_REFUSAL = "canceled WP02 cannot be attributed"


class FixtureNotReached(RuntimeError):
    """The fixture never reached the state under test: an error, never the asserted divergence."""


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "core.hooksPath=/dev/null", *args], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


def _canceled_wp_without_attribution(tmp_path: Path) -> cs.ShapeMission:
    """A mixed lane (approved WP01 + WP02 canceled with operator provenance) whose canceled WP has no commit attribution."""
    built = build_coord_mission_mixed_lane_canceled(
        tmp_path / "m",
        canceled_changes=(PlantedChange("src/canceled/c.py", "CANCELED = True\n"),),
        survivor_before=(PlantedChange(WP01_PATH, "def wp01() -> int:\n    return 1\n"),),
        stamp_attribution=False,
        mid8="01M6Y8F1",
    )
    return cs._from_coord(built, "coord", subject_wp="WP01", window_wps=("WP01",))


def _forecast_payload(result: cs.CellResult) -> dict[str, Any]:
    """The forecast's ``--json`` refusal object (its last JSON line)."""
    for line in reversed(result.output.splitlines()):
        if line.startswith("{"):
            payload: dict[str, Any] = json.loads(line)
            return payload
    raise FixtureNotReached(f"the forecast printed no JSON object:\n{result.output}")


def _observable_state(mission: cs.ShapeMission) -> tuple[dict[str, str], str, str]:
    """Every branch the run could move, the worktree list, and the coordination branch's commit count."""
    refs = rollback_harness.ref_shas(mission.coord_mission())
    worktrees = _git(mission.repo, "worktree", "list", "--porcelain")
    coord_commits = _git(mission.repo, "rev-list", "--count", mission.mission_branch)
    return refs, worktrees, coord_commits


def test_forecast_reports_the_fresh_runs_claim_verdict_with_an_excluded_canceled_wp(tmp_path: Path) -> None:
    """US5-3: the fresh run excludes the canceled WP02 and refuses its attribution at claim time; the forecast must too.

    Before WP17 the forecast passed no excluded canceled work packages, so WP02 was invisible to its claim and it never
    named the refusal the real run reaches.
    """
    template = _canceled_wp_without_attribution(tmp_path)
    fresh = cs.copy_mission(template, tmp_path / "fresh")
    forecast = cs.copy_mission(template, tmp_path / "forecast")

    fresh_result = cs.run_in_process(fresh, cs.consolidate_args(fresh, "fresh"))
    if fresh_result.exit_code == 0 or fresh_result.status != "refuse" or CANCELED_REFUSAL not in fresh_result.output:
        raise FixtureNotReached(f"the fresh run must refuse WP02's attribution at claim time:\n{fresh_result.output}")

    before = _observable_state(forecast)
    forecast_result = cs.run_in_process(forecast, cs.consolidate_args(forecast, "forecast"))
    after = _observable_state(forecast)
    payload = _forecast_payload(forecast_result)

    assert forecast_result.exit_code != 0, forecast_result.output
    assert payload.get("error_code") == CLAIM_REFUSED_FORECAST, payload
    assert CANCELED_REFUSAL in str(payload.get("error", "")), f"the forecast must report the fresh run's claim-time refusal: {payload}"
    assert set(cs.refusal_codes(str(payload.get("error", "")))) == set(fresh_result.codes), (payload, fresh_result.codes)
    assert after == before, "the dry run must move no branch, add no worktree and commit nothing to the coordination branch"
