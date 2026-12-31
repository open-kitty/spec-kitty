"""#8770: the implementer cannot claim the review of its own work, and a review it already claimed has a way out.

The recorded lifecycle's ``review-independent`` guard counts every review claim since the work
last restarted, so a claim by the implementer blocks every later approval. Real CLI, isolated HOME.
"""

from __future__ import annotations

import shlex
import subprocess
from pathlib import Path

import pytest

from tests._support.status_seed import status_rows
from tests.integration.test_6715_consolidate_lane_evidence import _Mission, _sk, lanes_of, setup_mission
from tests.integration.test_6715_squad_identity_and_evidence import _implement

pytestmark = [pytest.mark.usefixtures("real_events"), pytest.mark.integration, pytest.mark.git_repo, pytest.mark.timeout(600)]

_PEDRO = "claude::python-pedro"
_RENATA = "claude::reviewer-renata"
_CLAIMED = "✓ Claimed"


def _handed_in(tmp_path: Path) -> _Mission:
    mission = setup_mission(tmp_path, "lanes")
    _implement(mission, _PEDRO)
    _move(mission, "for_review", _PEDRO)
    return mission


def _move(mission: _Mission, to: str, agent: str) -> None:
    _sk(mission, "agent", "tasks", "move-task", "WP01", "--to", to, "--agent", agent, "--note", "n", "--mission", mission.slug, check=True)


def _review(mission: _Mission, agent: str) -> subprocess.CompletedProcess[str]:
    return _sk(mission, "agent", "action", "review", "WP01", "--agent", agent, "--mission", mission.slug)


def test_the_implementers_claim_is_refused_and_a_resume_records_no_claim(tmp_path: Path) -> None:
    mission = _handed_in(tmp_path)
    before = status_rows(mission.feature_dir)

    own = _review(mission, _PEDRO)

    assert own.returncode == 1, own.stdout
    assert "REVIEW_CLAIM_NOT_SEPARATED" in own.stdout and "Another profile or tool must claim" in own.stdout
    assert status_rows(mission.feature_dir) == before

    assert _CLAIMED in _review(mission, _RENATA).stdout

    resumed = _review(mission, _RENATA)
    assert resumed.returncode == 0 and _CLAIMED not in resumed.stdout
    assert f"Resuming the review of WP01, claimed by {_RENATA}" in resumed.stdout

    claimed = status_rows(mission.feature_dir)
    other = _review(mission, "claude::reviewer-rob")
    assert other.returncode == 0 and _CLAIMED not in other.stdout
    assert f"already under review by {_RENATA}" in other.stdout
    assert status_rows(mission.feature_dir) == claimed


@pytest.mark.parametrize("reviewer", [_RENATA, "codex::reviewer-renata"], ids=["same-tool", "other-tool"])
def test_a_review_the_implementer_holds_starts_again_with_the_printed_commands(tmp_path: Path, reviewer: str) -> None:
    mission = _handed_in(tmp_path)
    _move(mission, "in_review", _PEDRO)  # how a Mission already in this state looks

    blocked = _review(mission, reviewer)

    assert blocked.returncode == 1 and _CLAIMED not in blocked.stdout, blocked.stdout
    assert f"held by {_PEDRO}" in blocked.stdout
    printed = [shlex.split(line)[1:] for line in blocked.stdout.splitlines() if line.strip().startswith("spec-kitty ")]
    assert printed, blocked.stdout
    for command in printed:
        _sk(mission, *command, check=True)
    _move(mission, "approved", reviewer)
    assert lanes_of(mission)["WP01"] == "approved"
