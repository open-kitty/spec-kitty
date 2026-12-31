"""#8770: the implementer cannot claim the review of its own work, and a review that cannot end in an approval has a way out.

The recorded lifecycle's ``review-independent`` guard counts every review claim since the work
last restarted, so a claim by the implementer blocks every later approval. Real CLI, isolated HOME.
Who is refused is tested in ``tests/status/test_review_claim_refusal.py``.
"""

from __future__ import annotations

import shlex
import subprocess
from pathlib import Path

import pytest

from tests._support.status_seed import status_rows
from tests.integration.test_6715_consolidate_lane_evidence import _Mission, _sk, setup_mission
from tests.integration.test_6715_squad_identity_and_evidence import _implement

pytestmark = [pytest.mark.usefixtures("real_events"), pytest.mark.integration, pytest.mark.git_repo, pytest.mark.timeout(600)]

_PEDRO = "claude::python-pedro"
_RENATA = "claude::reviewer-renata"
_ROB = "claude::reviewer-rob"
_CLAIMED = "✓ Claimed"


def _handed_in(tmp_path: Path, implementer: str) -> _Mission:
    mission = setup_mission(tmp_path, "lanes")
    _implement(mission, implementer)
    _move(mission, "for_review", implementer)
    return mission


def _move(mission: _Mission, to: str, agent: str) -> None:
    _sk(mission, "agent", "tasks", "move-task", "WP01", "--to", to, "--agent", agent, "--note", "n", "--mission", mission.slug, check=True)


def _review(mission: _Mission, agent: str) -> subprocess.CompletedProcess[str]:
    return _sk(mission, "agent", "action", "review", "WP01", "--agent", agent, "--mission", mission.slug)


def _printed(output: str) -> list[list[str]]:
    return [shlex.split(line)[1:] for line in output.replace("<reason-file>", "why.md").splitlines() if line.startswith("  spec-kitty ")]


def test_claimed_is_said_once_and_each_reviewer_gets_their_own_commands(tmp_path: Path) -> None:
    mission = _handed_in(tmp_path, _PEDRO)

    assert _CLAIMED in _review(mission, _RENATA).stdout
    resumed = _review(mission, _RENATA)
    assert resumed.returncode == 0 and _CLAIMED not in resumed.stdout
    assert f"Resuming the review of WP01, claimed by {_RENATA}" in resumed.stdout

    claimed = status_rows(mission.feature_dir)
    implementer = _review(mission, _PEDRO)
    assert implementer.returncode == 1 and "REVIEW_CLAIM_NOT_SEPARATED" in implementer.stdout
    assert "--to approved" not in implementer.stdout and f"{_RENATA} holds this review" in implementer.stdout
    other = _review(mission, _ROB)
    assert other.returncode == 0 and _CLAIMED not in other.stdout
    assert f"already under review by {_RENATA}" in other.stdout
    assert status_rows(mission.feature_dir) == claimed
    approve = next(line for line in other.stdout.splitlines() if "--to approved" in line)
    assert f"--agent {_ROB}" in approve
    _sk(mission, *shlex.split(approve)[2:], check=True)


def test_a_bare_implementer_gets_a_way_out_that_works_as_printed(tmp_path: Path) -> None:
    """The implementer recorded only its tool, so no other profile of that tool can approve."""
    mission = _handed_in(tmp_path, "claude")
    (mission.repo / "why.md").write_text("Claim it under a profile.\n", encoding="utf-8")

    refused = _review(mission, _RENATA)

    assert refused.returncode == 1 and "REVIEW_CLAIM_NOT_SEPARATED" in refused.stdout, refused.stdout
    *send_back, implement = _printed(refused.stdout)
    assert send_back, refused.stdout
    for command in send_back:
        _sk(mission, *command, check=True)
    _sk(mission, *implement[:-1], _PEDRO, check=True)
    _sk(mission, "agent", "tasks", "mark-status", "T1", "--status", "done", "--mission", mission.slug, check=True)
    _move(mission, "for_review", _PEDRO)
    assert _CLAIMED in _review(mission, _RENATA).stdout
    _move(mission, "approved", _RENATA)
