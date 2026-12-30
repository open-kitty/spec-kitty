"""``next`` and the work an operator stopped: a discontinued work package, a cancelled Mission."""

from __future__ import annotations

from pathlib import Path

import pytest

from runtime.next.decision import DecisionKind
from specify_cli.coordination.operator_act import cancel_mission, record_discontinuation
from specify_cli.status.models import Lane
from tests.next.test_definition_driven_steps import _RENAMED, _SOFTWARE_DEV, _STEP_NAMES, _advance, _mission, _query, _repo
from tests.runtime._next_mission_scaffold import advance_to_step

pytestmark = [pytest.mark.git_repo]

_OPERATOR = "olga"


def _discontinue(repo: Path, feature_dir: Path, wp_id: str, reason: str) -> None:
    record_discontinuation(repo_root=repo, feature_dir=feature_dir, mission_slug=feature_dir.name, wp_id=wp_id, reason=reason, actor=_OPERATOR)


@pytest.mark.parametrize("mission_type", [_SOFTWARE_DEV, _RENAMED])
def test_a_discontinued_work_package_is_passed_over(tmp_path: Path, mission_type: str) -> None:
    build = _STEP_NAMES[mission_type][0]
    repo = _repo(tmp_path)
    feature_dir, slug = _mission(repo, {"WP01": Lane.PLANNED, "WP02": Lane.PLANNED}, mission_type)
    advance_to_step(repo, slug, mission_type, build)
    assert _query(repo, slug).wp_id == "WP01"

    _discontinue(repo, feature_dir, "WP01", "WP02 covers it")

    assert _query(repo, slug).wp_id == "WP02"


def test_the_mission_goes_on_when_only_discontinued_work_is_left(tmp_path: Path) -> None:
    """Its state never reaches what the step's ``completes_when`` names, and no one can move it."""
    inspect = _STEP_NAMES[_SOFTWARE_DEV][1]
    repo = _repo(tmp_path)
    feature_dir, slug = _mission(repo, {"WP01": Lane.APPROVED, "WP02": Lane.FOR_REVIEW}, _SOFTWARE_DEV)
    advance_to_step(repo, slug, _SOFTWARE_DEV, inspect)

    _discontinue(repo, feature_dir, "WP02", "WP01 covers it")

    assert _query(repo, slug).preview_step is None
    assert _advance(repo, slug).mission_state == "accept"


def test_a_cancelled_mission_is_answered_with_its_cancellation(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    feature_dir, slug = _mission(repo, {"WP01": Lane.PLANNED}, _SOFTWARE_DEV)
    advance_to_step(repo, slug, _SOFTWARE_DEV, "implement")

    cancel_mission(repo_root=repo, feature_dir=feature_dir, reason="the customer left", actor=_OPERATOR)

    asked, advanced = _query(repo, slug), _advance(repo, slug)
    assert (asked.kind, advanced.kind) == (DecisionKind.query, DecisionKind.blocked)
    for decision in (asked, advanced):
        assert decision.wp_id is None
        assert decision.reason is not None and "[MISSION_CANCELLED]" in decision.reason and "the customer left" in decision.reason
