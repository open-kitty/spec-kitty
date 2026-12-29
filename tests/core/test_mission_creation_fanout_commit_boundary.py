"""Real create on a disclosed bootstrap skip; the Events write seam is the predetermined ledger, which records the command."""

import pytest
import subprocess
from pathlib import Path

from specify_cli.core.mission_creation import MissionCreationResult
from tests._support.ledger_harness import PredeterminedLedger


def _git(repo: Path, *args: str):
    return subprocess.run(["git", *args], cwd=repo, text=True, capture_output=True, check=True)


pytestmark = [pytest.mark.integration, pytest.mark.git_repo]


def _sent_types(ledger: PredeterminedLedger) -> list[str]:
    rows = [row.actual_instance for _what, _mission, request, _key in ledger.writes for row in request.rows]
    return [str(getattr(row.event_type, "value", row.event_type)) for row in rows]


def _assert_no_status_log_anywhere(repo: Path, result: MissionCreationResult) -> None:
    """Status is in the Mission's ledger: no checkout and no branch holds a status log, and the
    disclosed bootstrap skip covers the target scaffold only."""
    assert not list(repo.rglob("status.events.jsonl"))
    coordination_branch = result.meta["coordination_branch"]
    coord_tree = _git(repo, "ls-tree", "-r", "--name-only", coordination_branch).stdout.splitlines()
    assert not [path for path in coord_tree if result.mission_slug in path], coord_tree
    assert result.feature_dir / "meta.json" in result.uncommitted_files


def test_protected_bootstrap_preserves_disclosed_local_source(tmp_path, predetermined_ledger):
    """T032/FR-002a: a disclosed bootstrap skip of the target scaffold commit on a protected primary
    branch does not keep the default (coord) create from starting the Mission's ledger.
    """
    from specify_cli.core.mission_creation import create_mission_core
    from tests.core.test_mission_create_scaffold_rollback import _init_git_repo, _mission_summary

    _init_git_repo(tmp_path)
    _git(tmp_path, "branch", "-M", "main")
    result = create_mission_core(tmp_path, "bootstrap", allow_worktree_context=True, **{"mission": "software-dev", **_mission_summary("bootstrap")})
    assert _sent_types(predetermined_ledger) == ["MissionCreated", "SpecifyStarted"]
    _assert_no_status_log_anywhere(tmp_path, result)


def test_head_mismatch_bootstrap_keeps_planning_target_and_disclosure(tmp_path, predetermined_ledger):
    """T032/FR-002a: the same when the bootstrap skip comes from a HEAD/destination mismatch."""
    from specify_cli.core.mission_creation import create_mission_core
    from tests.core.test_mission_create_scaffold_rollback import _init_git_repo, _mission_summary

    _init_git_repo(tmp_path)
    _git(tmp_path, "branch", "planning-work")
    result = create_mission_core(
        tmp_path, "other-target", target_branch="planning-work", allow_worktree_context=True, **{"mission": "software-dev", **_mission_summary("other-target")}
    )
    assert result.target_branch == "planning-work"
    assert result.current_branch == "operator-work"
    assert _sent_types(predetermined_ledger) == ["MissionCreated", "SpecifyStarted"]
    _assert_no_status_log_anywhere(tmp_path, result)
    assert _git(tmp_path, "branch", "--show-current").stdout.strip() == "operator-work"
