"""Crash recovery: which moves it may still make, and that a scan and a reconcile run on a real repository."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import Mock

import pytest

from specify_cli.lanes.recovery import (
    RECOVERY_ACTOR,
    _recovery_path,
    reconcile_status,
    scan_recovery_state,
)
from specify_cli.status.models import Lane
from tests._support.mission_definition import ensure_recorded_lifecycle, foundation_lifecycle
from tests._support.standing import pinned_work

pytestmark = [pytest.mark.non_sandbox, pytest.mark.integration, pytest.mark.git_repo]


_PATHS = {"planned": ("claimed", "in_progress"), "claimed": ("in_progress",)}


@pytest.mark.parametrize("state", sorted(foundation_lifecycle().state_ids))
def test_recovery_finishes_an_interrupted_claim_and_nothing_else(state: str) -> None:
    """It walks the claiming step's own moves, and stops where that step works."""
    assert _recovery_path(state, pinned_work()) == _PATHS.get(state, ())


# ---------------------------------------------------------------------------
# T017: scan_recovery_state() live integration test
# ---------------------------------------------------------------------------


def test_scan_recovery_state_returns_list(tmp_path: Path) -> None:
    """scan_recovery_state() is callable and returns a list."""
    import subprocess

    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    subprocess.run(["git", "init", str(repo_root)], capture_output=True, check=True)
    subprocess.run(
        ["git", "config", "user.email", "test@test.com"],
        cwd=str(repo_root),
        capture_output=True,
        check=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Test User"],
        cwd=str(repo_root),
        capture_output=True,
        check=True,
    )
    # Create initial commit
    (repo_root / "README.md").write_text("init")
    subprocess.run(["git", "add", "."], cwd=str(repo_root), capture_output=True, check=True)
    subprocess.run(
        ["git", "commit", "-m", "init"],
        cwd=str(repo_root),
        capture_output=True,
        check=True,
    )

    # Call scan_recovery_state (no mission branches → empty list)
    states = scan_recovery_state(repo_root, "080-test-feature")
    assert isinstance(states, list), "scan_recovery_state must return a list"


def test_scan_recovery_state_with_status_events_false_returns_list(
    tmp_path: Path,
) -> None:
    """scan_recovery_state(consult_status_events=False) returns a list (legacy path)."""
    import subprocess

    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    subprocess.run(["git", "init", str(repo_root)], capture_output=True, check=True)
    subprocess.run(
        ["git", "config", "user.email", "test@test.com"],
        cwd=str(repo_root),
        capture_output=True,
        check=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Test User"],
        cwd=str(repo_root),
        capture_output=True,
        check=True,
    )
    (repo_root / "README.md").write_text("init")
    subprocess.run(["git", "add", "."], cwd=str(repo_root), capture_output=True, check=True)
    subprocess.run(
        ["git", "commit", "-m", "init"],
        cwd=str(repo_root),
        capture_output=True,
        check=True,
    )

    states = scan_recovery_state(repo_root, "080-test-feature", consult_status_events=False)
    assert isinstance(states, list), "legacy path must also return a list"


# ---------------------------------------------------------------------------
# T017: reconcile_status() live integration test
# ---------------------------------------------------------------------------


def test_reconcile_status_returns_zero_for_non_recovery_lane(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """reconcile_status returns 0 when status_lane is not in recovery progression."""
    from specify_cli.lanes.recovery import RecoveryState

    state = RecoveryState(
        wp_id="WP01",
        lane_id="lane-a",
        branch_name="kitty/mission-080-test-lane-a",
        branch_exists=True,
        worktree_exists=True,
        context_exists=True,
        status_lane=Lane.FOR_REVIEW.value,  # Not in recovery progression
        has_commits=True,
        recovery_action="emit_transitions",
    )

    mission_slug = "080-test"
    feature_dir = tmp_path / "kitty-specs" / mission_slug
    feature_dir.mkdir(parents=True)
    ensure_recorded_lifecycle(feature_dir)

    result = reconcile_status(tmp_path, mission_slug, state)
    assert result == 0, "for_review lane should return 0 (not in recovery progression)"


def test_reconcile_status_returns_zero_for_done_lane(
    tmp_path: Path,
) -> None:
    """reconcile_status returns 0 when status_lane is done (terminal, not recovery)."""
    from specify_cli.lanes.recovery import RecoveryState

    state = RecoveryState(
        wp_id="WP01",
        lane_id="lane-a",
        branch_name="kitty/mission-080-test-lane-a",
        branch_exists=True,
        worktree_exists=True,
        context_exists=True,
        status_lane=Lane.DONE.value,
        has_commits=True,
        recovery_action="no_action",
    )

    mission_slug = "080-test"
    feature_dir = tmp_path / "kitty-specs" / mission_slug
    feature_dir.mkdir(parents=True)
    ensure_recorded_lifecycle(feature_dir)

    result = reconcile_status(tmp_path, mission_slug, state)
    assert result == 0, "done lane should return 0 (terminal, above recovery ceiling)"


def test_reconcile_status_returns_zero_when_no_commits_and_no_context(
    tmp_path: Path,
) -> None:
    """reconcile_status returns 0 when neither has_commits nor context_exists."""
    from specify_cli.lanes.recovery import RecoveryState

    state = RecoveryState(
        wp_id="WP01",
        lane_id="lane-a",
        branch_name="kitty/mission-080-test-lane-a",
        branch_exists=True,
        worktree_exists=False,
        context_exists=False,
        status_lane=Lane.PLANNED.value,
        has_commits=False,
        recovery_action="recreate_worktree",
    )

    mission_slug = "080-test"
    feature_dir = tmp_path / "kitty-specs" / mission_slug
    feature_dir.mkdir(parents=True)
    ensure_recorded_lifecycle(feature_dir)

    result = reconcile_status(tmp_path, mission_slug, state)
    assert result == 0, "no commits + no context → cannot determine target → return 0"


def test_reconcile_status_refuses_an_altered_record_by_name_and_emits_nothing(tmp_path: Path) -> None:
    """One reading policy: a record that no longer matches its fingerprint is refused."""
    from runtime.next.mission_definition import MissionDefinitionAlteredError
    from specify_cli.lanes.recovery import RecoveryState
    from specify_cli.status.store import read_events
    from tests._support.mission_definition import record_mission_type
    from tests._support.status_seed import start_ledger
    from tests.lane_test_utils import write_mission_meta

    mission_slug = "080-test"
    feature_dir = tmp_path / "kitty-specs" / mission_slug
    feature_dir.mkdir(parents=True)
    write_mission_meta(feature_dir)
    start_ledger(feature_dir)
    ensure_recorded_lifecycle(feature_dir)
    record_mission_type(feature_dir)
    recorded = next((feature_dir / "mission-type").rglob("*.mission-type.yaml"))
    recorded.write_text(recorded.read_text(encoding="utf-8") + "# altered\n", encoding="utf-8")
    state = RecoveryState(
        wp_id="WP01",
        lane_id="lane-a",
        branch_name="kitty/mission-080-test-lane-a",
        branch_exists=True,
        worktree_exists=True,
        context_exists=True,
        status_lane=Lane.PLANNED.value,
        has_commits=True,
        recovery_action="emit_transitions",
    )

    with pytest.raises(MissionDefinitionAlteredError) as exc_info:
        reconcile_status(tmp_path, mission_slug, state)

    assert exc_info.value.error_code == "MISSION_DEFINITION_ALTERED"
    assert read_events(feature_dir) == []
