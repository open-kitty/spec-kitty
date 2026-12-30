"""Work that cannot be handed out is a structured block, never a traceback (ruling plan.next.missing_lanes_fold).

Mission ``next-lifecycle-integrity-01M77BWP`` wrap-up fold. A step that moves work packages
resolves the next package's workspace through ``lanes.json``; with the manifest deleted the
dispatch raised an uncaught ``MissingLanesError`` (exit 1, empty stdout). Advancing ``next``
answers ``kind=blocked`` ``LANES_MANIFEST_MISSING`` carrying the error's own message and the
one runnable remedy: ``finalize-tasks`` before execution has begun, ``doctor mission-state
--fix`` once any WP has left ``planned``. The run stays where it is, both when it already
stands at the step and when the advance would have entered it.
"""

from __future__ import annotations

from pathlib import Path
from typing import cast

import pytest

from runtime.next.decision import DecisionKind
from specify_cli.status.models import Lane
from tests.next.test_position_comes_from_the_run import (
    _board,
    _bridge,
    _commit,
    _unmoved_bridge_call,
    _unmoved_cli_call,
    _run_position,
    _seed_run_at,
)

pytestmark = [pytest.mark.git_repo, pytest.mark.regression]

_LANES_MISSING = "LANES_MANIFEST_MISSING"


def _drop_lanes(repo: Path, feature_dir: Path) -> None:
    (feature_dir / "lanes.json").unlink()
    _commit(repo, "lose lanes.json")


def _finalize_command(slug: str) -> str:
    return f"spec-kitty agent mission finalize-tasks --mission {slug}"


def _doctor_command(slug: str) -> str:
    return f"spec-kitty doctor mission-state --fix --mission {slug}"


def _assert_lanes_missing(payload: dict[str, object], command: str) -> None:
    assert payload["kind"] == DecisionKind.blocked, payload
    assert payload["error_code"] == _LANES_MISSING, payload
    assert payload["next_command"] == command, payload
    reason = str(payload["reason"])
    assert "lanes.json is required" in reason, payload
    assert "finalize-tasks" in reason and "doctor mission-state --fix" in reason, payload


def _assert_named_block(payload: dict[str, object], slug: str) -> None:
    assert payload["kind"] == DecisionKind.blocked, payload
    assert "cannot be dispatched" in str(payload["reason"]), payload
    assert payload["next_command"] == f"spec-kitty agent tasks status --mission {slug}", payload


@pytest.mark.parametrize("standing", ["analyze", "implement"])
def test_planned_board_without_lanes_is_blocked_with_the_finalize_remedy(standing: str, tmp_path: Path) -> None:
    """Entering the step and standing at it both answer the block, and neither moves the run."""
    repo, slug, feature_dir = _board(tmp_path, {"WP01": Lane.PLANNED})
    run_dir = _seed_run_at(repo, slug, standing)
    position = _run_position(run_dir)
    _drop_lanes(repo, feature_dir)

    decision = _unmoved_bridge_call(repo, slug)

    _assert_lanes_missing(decision.to_dict(), _finalize_command(slug))
    assert decision.mission_state == standing
    assert _run_position(run_dir) == position


def test_execution_begun_without_lanes_is_blocked_with_the_doctor_remedy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, slug, feature_dir = _board(tmp_path, {"WP01": Lane.APPROVED, "WP02": Lane.PLANNED})
    _seed_run_at(repo, slug, "implement")
    _drop_lanes(repo, feature_dir)

    code, payload = _unmoved_cli_call(repo, slug, "success", monkeypatch)

    assert code == 1
    _assert_lanes_missing(payload, _doctor_command(slug))


def test_review_dispatch_without_lanes_is_blocked(tmp_path: Path) -> None:
    repo, slug, feature_dir = _board(tmp_path, {"WP01": Lane.FOR_REVIEW})
    _seed_run_at(repo, slug, "review")
    _drop_lanes(repo, feature_dir)

    decision = _unmoved_bridge_call(repo, slug)

    _assert_lanes_missing(decision.to_dict(), _doctor_command(slug))
    assert decision.mission_state == "review"


@pytest.mark.parametrize("standing", ["analyze", "implement"])
def test_corrupt_lanes_is_a_named_block(standing: str, tmp_path: Path) -> None:
    repo, slug, feature_dir = _board(tmp_path, {"WP01": Lane.PLANNED})
    run_dir = _seed_run_at(repo, slug, standing)
    position = _run_position(run_dir)
    (feature_dir / "lanes.json").write_text("{not json", encoding="utf-8")
    _commit(repo, "corrupt lanes.json")

    decision = _unmoved_bridge_call(repo, slug)

    assert (decision.kind, decision.next_command) == (DecisionKind.blocked, f"git log --oneline -- kitty-specs/{slug}/lanes.json"), decision.to_dict()
    assert decision.reason is not None and "is corrupt or malformed" in decision.reason
    assert _run_position(run_dir) == position

    (feature_dir / "lanes.json").unlink()
    _commit(repo, "the other remedy the reason names")
    assert _bridge(repo, slug).error_code == "LANES_MANIFEST_MISSING"


@pytest.mark.parametrize(
    "error",
    [
        pytest.param(ValueError("WP01 is not assigned to any lane"), id="unassigned-wp"),
        pytest.param(FileNotFoundError("tasks/WP01.md"), id="unreadable-file"),
    ],
)
def test_every_unresolvable_dispatch_is_a_named_block(error: Exception, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from runtime.next import runtime_bridge_decision_mapping as mapping

    repo, slug, _ = _board(tmp_path, {"WP01": Lane.PLANNED})
    _seed_run_at(repo, slug, "implement")

    def _unresolvable(*_a: object, **_k: object) -> None:
        raise error

    monkeypatch.setattr(mapping, "_board_step_action", _unresolvable)

    _assert_named_block(_bridge(repo, slug).to_dict(), slug)


@pytest.mark.parametrize("error", [RuntimeError("defect"), KeyError("defect")], ids=["runtime-error", "key-error"])
def test_an_unexpected_dispatch_error_propagates(error: Exception, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The catch is narrow: a defect is never silently turned into a block."""
    from runtime.next import runtime_bridge_decision_mapping as mapping

    repo, slug, _ = _board(tmp_path, {"WP01": Lane.PLANNED})
    _seed_run_at(repo, slug, "implement")

    def _defect(*_a: object, **_k: object) -> None:
        raise error

    monkeypatch.setattr(mapping, "_board_step_action", _defect)

    with pytest.raises(type(error)):
        _bridge(repo, slug)


def test_execution_has_begun_reads_any_lane_past_planned() -> None:
    from runtime.next import runtime_bridge as bridge
    from runtime.next.board_status import BoardStatus

    def board(*lanes: Lane) -> BoardStatus:
        return BoardStatus(lanes={f"WP0{i}": lane for i, lane in enumerate(lanes)}, wp_states={}, weighted_percentage=None, source="path")

    assert bridge._board_execution_has_begun(board(Lane.PLANNED, Lane.PLANNED), initial="planned") is False
    assert bridge._board_execution_has_begun(board(), initial="planned") is False
    assert bridge._board_execution_has_begun(board(Lane.PLANNED, Lane.CANCELED), initial="planned") is True
    assert bridge._board_execution_has_begun(cast("BoardStatus", None), initial="planned") is False


def test_a_rejected_board_still_points_at_doctor(tmp_path: Path) -> None:
    """#7793 / Tier R N2: every WP back in planned after a rejection is the wedge finalize refuses.

    The board shows only planned lanes, but the log records WP01 leaving planned; ``next`` must name
    ``doctor mission-state --fix`` (finalize refuses that Mission as wedged), not ``finalize-tasks``.
    """
    from runtime.next import runtime_bridge as bridge
    from specify_cli.status import emit_status_transition

    repo, slug, feature_dir = _board(tmp_path, {"WP01": Lane.PLANNED})
    assert bridge._history_execution_has_begun(slug, repo, None) is False
    emit_status_transition(feature_dir, wp_id="WP01", to_lane="claimed", actor="claude", mission_slug=slug, repo_root=repo)
    # The recorded lifecycle resets from in_progress (event reset); force bridges guards along declared edges only (FR-009).
    emit_status_transition(feature_dir, wp_id="WP01", to_lane="in_progress", actor="claude", mission_slug=slug, repo_root=repo)
    emit_status_transition(feature_dir, wp_id="WP01", to_lane="planned", actor="reviewer", mission_slug=slug, repo_root=repo, force=True, reason="rejected")

    assert bridge._history_execution_has_begun(slug, repo, None) is True
    assert bridge._history_execution_has_begun("no-such-mission", repo, None) is False
