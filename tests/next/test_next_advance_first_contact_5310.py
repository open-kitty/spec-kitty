"""Issue-pinned regression for #5310: advance and query agree on the work and the position.

An advancing ``next`` and a query used to select from two authorities: the query from the
finalized board, the advance from a fresh run. Both now read the position from the run and
the work from the one board reading. A Mission whose board was finalized outside ``next``
starts at its definition's first step (Operator ruling, 29 December 2026; pinned in
``test_position_comes_from_the_run.py``).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from runtime.next.decision import Decision, DecisionKind
from specify_cli.status.models import Lane
from tests.next.test_finalized_task_routing import _scaffold
from tests.runtime._next_mission_scaffold import advance_to_step, analysis_is_current

pytestmark = [pytest.mark.git_repo, pytest.mark.regression]

_WALLED_BOARD_DEPS = {"WP02": ["WP01"]}


def _finalized_board(
    repo: Path,
    wps: dict[str, Lane],
    *,
    dependencies: dict[str, list[str]] | None = None,
) -> tuple[Path, str]:
    """Finalized board at ``implement`` whose Mission recorded its definition (prompt resolution is real)."""
    repo.mkdir()
    feature_dir, mission_slug = _scaffold(repo, wps, dependencies=dependencies)
    advance_to_step(repo, mission_slug, "software-dev", "implement")
    return feature_dir, mission_slug


def _advance_and_query(repo: Path, mission_slug: str) -> tuple[Decision, Decision]:
    from runtime.next.runtime_bridge import decide_next_via_runtime, query_current_state

    advance = decide_next_via_runtime("codex", mission_slug, "success", repo, analysis_currency=analysis_is_current)
    query = query_current_state("codex", mission_slug, repo)
    return advance, query


def test_advance_agrees_with_query_on_all_planned_finalized_board_5310(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    _, mission_slug = _finalized_board(repo, {"WP01": Lane.PLANNED})

    advance, query = _advance_and_query(repo, mission_slug)

    assert query.preview_step == "implement"
    assert advance.kind == DecisionKind.step, advance.reason
    assert advance.action == query.preview_step
    assert advance.mission_state == query.mission_state
    assert advance.wp_id == "WP01"


def test_advance_agrees_with_query_on_dependency_walled_board_5310(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    _, mission_slug = _finalized_board(
        repo,
        {"WP01": Lane.FOR_REVIEW, "WP02": Lane.PLANNED},
        dependencies=_WALLED_BOARD_DEPS,
    )

    advance, query = _advance_and_query(repo, mission_slug)

    assert query.preview_step == "review"
    assert advance.kind == DecisionKind.step
    assert advance.action == query.preview_step
    assert advance.mission_state == query.mission_state
    assert advance.wp_id == "WP01"


def test_advance_agrees_with_query_on_blocked_finalized_board_5310(tmp_path: Path) -> None:
    """A board with no actionable work is named by advance too."""
    repo = tmp_path / "repo"
    _, mission_slug = _finalized_board(repo, {"WP01": Lane.BLOCKED})

    advance, query = _advance_and_query(repo, mission_slug)

    assert query.mission_state == "implement"
    assert query.reason == "no actionable wp"
    assert advance.kind == DecisionKind.blocked
    assert advance.mission_state == query.mission_state
    assert f"spec-kitty agent tasks status --mission {mission_slug}" in (advance.reason or "")


def test_advance_of_an_already_walked_run_keeps_dag_progression(tmp_path: Path) -> None:
    """The issued decision and the persisted run state advance together
    (never a decision with the run left behind)."""
    from runtime.next._internal_runtime.engine import _read_snapshot
    from runtime.next.runtime_bridge import decide_next_via_runtime, get_or_start_run
    from tests.runtime._next_mission_scaffold import scaffold_software_dev

    repo = tmp_path / "walked"
    slug = "042-walked-run"
    scaffold_software_dev(repo, slug, with_spec=True, with_plan=True, with_tasks_md=True, wps={"WP01": "planned"})
    advance_to_step(repo, slug, "software-dev", "tasks")

    # WP07: the walk now passes through the analyze step between tasks and
    # implement; the issued decision and the persisted run state still advance together.
    to_analyze = decide_next_via_runtime("codex", slug, "success", repo, analysis_currency=analysis_is_current)
    assert to_analyze.kind == DecisionKind.step, to_analyze.reason
    assert to_analyze.action == "analyze"
    run_ref = get_or_start_run(slug, repo, "software-dev")
    assert _read_snapshot(Path(run_ref.run_dir)).issued_step_id == "analyze"

    advance = decide_next_via_runtime("codex", slug, "success", repo, analysis_currency=analysis_is_current)

    assert advance.kind == DecisionKind.step, advance.reason
    assert advance.action == "implement"
    assert _read_snapshot(Path(run_ref.run_dir)).issued_step_id == "implement"
