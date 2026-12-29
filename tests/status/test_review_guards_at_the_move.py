"""Open Packs v0.6.0's approving guards decided at the move, through the real ``move-task`` door (FR-020, FR-025).

The rework-loop Mission records the pinned software-dev (Open Packs v0.6.0), whose approving
edges name ``implementation-ready``, ``review-approved`` and ``review-independent``. Its
reviewer independence and owned-file evidence are judged by those guards; Core's interim checks
are retired for every definition (Operator ruling, 28 Dec 2026).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner, Result

from specify_cli.cli.commands.agent.tasks import app as tasks_app
from tests.specify_cli.cli.commands.agent import _rework_loop_harness as h

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

#: The implementer's own tool and profile, claiming the review in the reviewer's role.
SELF_REVIEW = "claude:opus:implementer-ivan"


@pytest.fixture(autouse=True)
def _disable_emit_side_effects(monkeypatch: pytest.MonkeyPatch) -> None:
    import specify_cli.status.emit as status_emit

    monkeypatch.setattr(status_emit, "_status_fan_out", lambda *args, **kwargs: None)


def _move(m: h.ReworkMission, to: str, *extra: str) -> Result:
    """``move-task WP01 --to <to>``; without ``--agent`` in *extra* a person moves it."""
    return CliRunner().invoke(tasks_app, ["move-task", h.WP, "--to", to, "--mission", m.mission_slug, *extra])


def _moves(m: h.ReworkMission) -> list[dict[str, Any]]:
    return [event for event in h.events(m) if "from_lane" in event]


def _in_review(m: h.ReworkMission, reviewer: str | None) -> None:
    h.drive_to_for_review(m)
    claimed = _move(m, "in_review", *(("--agent", reviewer) if reviewer else ()))
    assert claimed.exit_code == 0, claimed.output


def test_the_implementer_approving_its_own_work_is_refused_by_the_guard(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Same tool and profile in the reviewer's role: a role difference alone never separates; nothing is written."""
    m = h.build_mission(tmp_path, monkeypatch)
    _in_review(m, SELF_REVIEW)
    before = h.events(m)

    result = _move(m, "approved", "--agent", SELF_REVIEW)

    assert result.exit_code != 0, result.output
    assert "guard 'review-independent' fail" in result.output
    assert "REVIEW_NOT_INDEPENDENT" not in result.output, "Core's interim check is retired"
    assert h.events(m) == before


def test_a_reviewer_with_another_profile_and_tool_is_admitted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    m = h.build_mission(tmp_path, monkeypatch)
    _in_review(m, h.REVIEWER)

    result = _move(m, "approved", "--agent", h.REVIEWER)

    assert result.exit_code == 0, result.output
    assert (_moves(m)[-1]["to_lane"], _moves(m)[-1]["actor"]["profile"]) == ("approved", "reviewer-renata")


def test_a_person_reviewing_with_no_agent_records_profile_human_and_is_admitted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """DM 01MAVAQ05FVZTF92BXMWVY8KN1: a person records profile ``human``, separated from the agent implementer."""
    m = h.build_mission(tmp_path, monkeypatch)
    _in_review(m, None)

    result = _move(m, "approved")

    assert result.exit_code == 0, result.output
    review_claim, approval = _moves(m)[-2:]
    for event in (review_claim, approval):
        assert (event["actor"]["tool"], event["actor"]["role"], event["actor"]["profile"]) == ("user", "reviewer", "human")


def _own_nothing_committed(m: h.ReworkMission) -> None:
    """WP01 owns ``docs/**``; its lane commit touched only ``src/lane_impl.py``."""
    task = m.wp_dir / "WP01-core.md"
    task.write_text(task.read_text(encoding="utf-8").replace("  - src/**", "  - docs/**"), encoding="utf-8")


def test_a_move_to_review_with_no_owned_change_is_refused_by_implementation_ready(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    m = h.build_mission(tmp_path, monkeypatch)
    _own_nothing_committed(m)
    for target in ("claimed", "in_progress"):
        assert h.move(m, h.WP, target, h.IMPLEMENTER).exit_code == 0
    before = h.events(m)

    result = h.move(m, h.WP, "for_review", h.IMPLEMENTER)

    assert result.exit_code != 0, result.output
    assert "guard 'implementation-ready' fail: IMPLEMENTATION_MISSING" in result.output
    assert h.events(m) == before


def test_an_approval_with_no_owned_change_is_refused_although_review_was_forced(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """v0.6.0 guards the approving edge too, so forcing the hand-off to review does not carry an empty package to approval."""
    m = h.build_mission(tmp_path, monkeypatch)
    _own_nothing_committed(m)
    for target in ("claimed", "in_progress"):
        assert h.move(m, h.WP, target, h.IMPLEMENTER).exit_code == 0
    assert h.move(m, h.WP, "for_review", h.IMPLEMENTER, "--force", "--note", "hand off").exit_code == 0
    assert _move(m, "in_review", "--agent", h.REVIEWER).exit_code == 0
    before = h.events(m)

    result = _move(m, "approved", "--agent", h.REVIEWER)

    assert result.exit_code != 0, result.output
    assert "guard 'implementation-ready' fail: IMPLEMENTATION_MISSING" in result.output
    assert h.events(m) == before
