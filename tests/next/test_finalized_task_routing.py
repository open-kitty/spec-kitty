from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from tests._support.mission_definition import record_mission_type
from runtime.next.decision import DecisionKind
from specify_cli.status.models import Lane, StatusEvent
from tests._support.status_seed import seed_status_event, start_ledger
from tests.lane_test_utils import write_single_lane_manifest
from tests.runtime._next_mission_scaffold import advance_to_step, direct_on_main_meta

pytestmark = pytest.mark.git_repo


def _init_repo(repo: Path) -> None:
    subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=repo, check=True, capture_output=True)


def _scaffold(
    repo: Path,
    wps: dict[str, Lane],
    *,
    canceled_reason_source: str | None = None,
    dependencies: dict[str, list[str]] | None = None,
) -> tuple[Path, str]:
    _init_repo(repo)
    (repo / ".kittify").mkdir()
    mission_slug = "001-finalized-routing"
    feature_dir = repo / "kitty-specs" / mission_slug
    tasks_dir = feature_dir / "tasks"
    tasks_dir.mkdir(parents=True)
    (feature_dir / "meta.json").write_text(json.dumps(direct_on_main_meta("software-dev")), encoding="utf-8")
    record_mission_type(feature_dir)
    (feature_dir / "spec.md").write_text("# Spec\n", encoding="utf-8")
    (feature_dir / "plan.md").write_text("# Plan\n", encoding="utf-8")
    (feature_dir / "tasks.md").write_text("# Tasks\n", encoding="utf-8")
    write_single_lane_manifest(feature_dir, wp_ids=tuple(wps.keys()))
    start_ledger(feature_dir)
    for wp_id, lane in wps.items():
        deps_literal = json.dumps((dependencies or {}).get(wp_id, []))
        (tasks_dir / f"{wp_id}.md").write_text(
            f"---\nwork_package_id: {wp_id}\ndependencies: {deps_literal}\ntitle: {wp_id}\n---\n# {wp_id}\n",
            encoding="utf-8",
        )
        seed_status_event(
            feature_dir,
            StatusEvent(
                event_id=f"seed-{wp_id}-{lane}",
                mission_slug=mission_slug,
                wp_id=wp_id,
                from_lane=Lane.PLANNED,
                to_lane=lane,
                at="2026-01-01T00:00:00+00:00",
                actor="fixture",
                force=True,
                execution_mode="worktree",
                reason=("Operator chose to drop this work package" if lane is Lane.CANCELED else None),
                reason_source=canceled_reason_source if lane is Lane.CANCELED else None,
            ),
        )
    subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "seed finalized routing"], cwd=repo, check=True, capture_output=True)
    return feature_dir, mission_slug


def _at_implement(repo: Path, mission_slug: str) -> None:
    advance_to_step(repo, mission_slug, "software-dev", "implement")


@pytest.mark.parametrize(
    ("lanes", "preview", "reason"),
    [
        pytest.param({"WP01": Lane.PLANNED}, "implement", None, id="planned"),
        pytest.param({"WP01": Lane.FOR_REVIEW}, "review", None, id="for_review"),
        pytest.param({"WP01": Lane.IN_REVIEW}, "review", None, id="in_review"),
        pytest.param({"WP01": Lane.BLOCKED}, None, "no actionable wp", id="blocked"),
        pytest.param({"WP01": Lane.DONE, "WP02": Lane.DONE}, None, None, id="all-done"),
    ],
)
def test_query_names_the_board_work_at_the_run_position(lanes: dict[str, Lane], preview: str | None, reason: str | None, tmp_path: Path) -> None:
    """The query stands at the run's step; the board only says which work it would hand out."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _, mission_slug = _scaffold(repo, lanes)
    _at_implement(repo, mission_slug)

    from runtime.next.runtime_bridge import query_current_state

    decision = query_current_state("codex", mission_slug, repo)

    assert decision.kind == DecisionKind.query
    assert decision.mission_state == "implement"
    assert (decision.preview_step, decision.reason) == (preview, reason)


@pytest.mark.parametrize(
    ("lanes", "expected"),
    [
        pytest.param({"WP01": Lane.PLANNED}, "implement", id="planned"),
        pytest.param({"WP01": Lane.CLAIMED}, "implement", id="claimed"),
        pytest.param({"WP01": Lane.IN_PROGRESS}, "implement", id="in_progress"),
        pytest.param({"WP01": Lane.FOR_REVIEW}, "review", id="for_review"),
        pytest.param({"WP01": Lane.IN_REVIEW}, "review", id="in_review"),
        pytest.param({"WP01": Lane.BLOCKED}, "blocked:no_actionable_wp", id="blocked"),
        pytest.param({"WP01": Lane.APPROVED, "WP02": Lane.DONE}, None, id="approved-and-done"),
        pytest.param({"WP01": Lane.DONE, "WP02": Lane.DONE}, None, id="all-done"),
    ],
)
def test_board_work_step_names_the_step_whose_work_is_open(lanes: dict[str, Lane], expected: str | None, tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    feature_dir, _ = _scaffold(repo, lanes)

    from runtime.next.decision import _compute_wp_progress
    from runtime.next.runtime_bridge_decision_mapping import board_work_step

    assert board_work_step(feature_dir, _compute_wp_progress(feature_dir)) == expected


@pytest.mark.parametrize("progress", [None, {"total_wps": 0}, {"total_wps": 1}], ids=["no-progress", "no-packages", "no-task-artifacts"])
def test_board_work_step_is_silent_before_the_board_is_finalized(progress: dict[str, int | float] | None, tmp_path: Path) -> None:
    from runtime.next.runtime_bridge_decision_mapping import board_work_step

    assert board_work_step(tmp_path, progress) is None


@pytest.mark.parametrize(
    ("reason_source", "expected"),
    [
        pytest.param("operator", None, id="operator-canceled-is-an-ending"),
        pytest.param("synthetic", "blocked:no_actionable_wp", id="synthetic-cancel-is-not"),
    ],
)
def test_only_an_operator_cancellation_finishes_the_board(reason_source: str, expected: str | None, tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    feature_dir, _ = _scaffold(repo, {"WP01": Lane.DONE, "WP02": Lane.CANCELED}, canceled_reason_source=reason_source)

    from runtime.next.decision import _compute_wp_progress
    from runtime.next.runtime_bridge_decision_mapping import board_work_step

    assert board_work_step(feature_dir, _compute_wp_progress(feature_dir)) == expected


# ===========================================================================
# advancing-next-board-unification-01M3BGQ0 T006 -- mapping pin (CT-7):
# the advancing board-authority selector (_resolve_wp_board_action) MUST
# derive the SAME lane->step->action mapping as
# board_work_step / query mode, over the identical lane
# fixtures already pinned above. Distinct from the NFR-002 negative
# single-authority test in tests/runtime/test_next_board_authority.py::
# test_no_advancing_path_emits_unauthorized_step -- both are required.
# ===========================================================================


def test_advance_authority_matches_finalized_step_for_planned_wp(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _, mission_slug = _scaffold(repo, {"WP01": Lane.PLANNED})

    from runtime.next.runtime_bridge_decision_mapping import _resolve_wp_board_action

    result = _resolve_wp_board_action(mission_slug=mission_slug, repo_root=repo)

    assert result.board_step == "implement"
    assert result.action == "implement"
    assert result.wp_id == "WP01"
    assert result.blocked_reason is None


def test_advance_authority_matches_finalized_step_for_review_wp(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _, mission_slug = _scaffold(repo, {"WP01": Lane.FOR_REVIEW})

    from runtime.next.runtime_bridge_decision_mapping import _resolve_wp_board_action

    result = _resolve_wp_board_action(mission_slug=mission_slug, repo_root=repo)

    assert result.board_step == "review"
    assert result.action == "review"
    assert result.wp_id == "WP01"
    assert result.blocked_reason is None


@pytest.mark.parametrize("lane", [Lane.CLAIMED, Lane.IN_PROGRESS])
def test_advance_authority_matches_finalized_step_for_active_implementation_lanes(tmp_path: Path, lane: Lane) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _, mission_slug = _scaffold(repo, {"WP01": lane})

    from runtime.next.runtime_bridge_decision_mapping import _resolve_wp_board_action

    result = _resolve_wp_board_action(mission_slug=mission_slug, repo_root=repo)

    assert result.board_step == "implement"


def test_advance_authority_stands_at_review_for_an_in_review_wp(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _, mission_slug = _scaffold(repo, {"WP01": Lane.IN_REVIEW})

    from runtime.next.runtime_bridge_decision_mapping import _resolve_wp_board_action

    result = _resolve_wp_board_action(mission_slug=mission_slug, repo_root=repo)

    # The recorded review step declares moves out of in_review: the board stands at review.
    assert result.board_step == "review"


def test_advance_authority_blocks_on_no_actionable_wp_with_named_recovery(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _, mission_slug = _scaffold(repo, {"WP01": Lane.BLOCKED})

    from runtime.next.runtime_bridge_decision_mapping import _resolve_wp_board_action

    result = _resolve_wp_board_action(mission_slug=mission_slug, repo_root=repo)

    assert result.board_step == "blocked:no_actionable_wp"
    assert result.action is None
    assert result.blocked_reason is not None
    assert f"spec-kitty agent tasks status --mission {mission_slug}" in result.blocked_reason


def test_advance_authority_declines_on_accept_board_step(tmp_path: Path) -> None:
    """The selector DECLINES (returns a fully-None result with
    ``board_step=None``) when the board says ``accept``/``done`` -- that
    transition is owned by the leave-step boolean
    (``_should_advance_wp_step``), not the WP-iteration action selector
    (FR-006 preservation of the pre-existing DAG-advance shape)."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _, mission_slug = _scaffold(repo, {"WP01": Lane.APPROVED, "WP02": Lane.DONE})

    from runtime.next.runtime_bridge_decision_mapping import _resolve_wp_board_action

    result = _resolve_wp_board_action(mission_slug=mission_slug, repo_root=repo)

    assert result.board_step is None
    assert result.action is None
    assert result.blocked_reason is None
