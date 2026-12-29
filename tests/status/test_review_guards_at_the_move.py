"""Open Packs v0.6.0's approving guards decided at the move, through the real ``move-task`` door (FR-020, FR-025).

The rework-loop Mission records the pinned software-dev (Open Packs v0.6.0), whose approving
edges name ``implementation-ready``, ``review-approved`` and ``review-independent``. Its
reviewer independence and owned-file evidence are judged by those guards; Core's interim checks
are retired for every definition (Operator ruling, 28 Dec 2026).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner, Result

from specify_cli.cli.commands.agent.status import app as status_app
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


@pytest.mark.parametrize("review_claimed", [True, False])
def test_an_approval_that_names_no_reviewer_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, review_claimed: bool) -> None:
    """Operator ruling "Refuse unless named", 29 Dec 2026: no ``--agent``, and no named review claim to take the reviewer from."""
    m = h.build_mission(tmp_path, monkeypatch)
    if review_claimed:
        _in_review(m, None)
    else:
        h.drive_to_for_review(m)
    before = h.events(m)

    result = _move(m, "approved")

    assert result.exit_code != 0, result.output
    message = " ".join(result.output.split())
    assert "REVIEWER_NOT_NAMED: WP01 cannot be approved without a reviewer identity" in message
    assert "--agent <their name>" in message
    assert h.events(m) == before


@pytest.mark.parametrize(("actor", "admitted"), [("user", False), ("unknown", False), ("alice", True)])
def test_status_emit_asks_an_approval_for_its_reviewer_too(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, actor: str, admitted: bool) -> None:
    """The check is in the shared pipeline, so the generic door cannot go round it."""
    m = h.build_mission(tmp_path, monkeypatch)
    _in_review(m, None)
    before = h.events(m)
    review = json.dumps({"reviewer": actor, "verdict": "approved", "reference": "PR#1"})

    result = CliRunner().invoke(status_app, ["emit", h.WP, "--to", "approved", "--actor", actor, "--mission", m.mission_slug, "--review-result-json", review])

    assert (result.exit_code == 0) is admitted, result.output
    assert admitted or ("REVIEWER_NOT_NAMED" in result.output and h.events(m) == before)


def test_a_person_who_names_themselves_approves_an_agents_work(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The way in the refusal names works as printed."""
    m = h.build_mission(tmp_path, monkeypatch)
    _in_review(m, None)

    result = _move(m, "approved", "--agent", "alice")

    assert result.exit_code == 0, result.output
    assert (_moves(m)[-1]["to_lane"], _moves(m)[-1]["actor"]["tool"]) == ("approved", "alice")


def test_an_approval_takes_the_reviewer_from_a_named_review_claim(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    m = h.build_mission(tmp_path, monkeypatch)
    _in_review(m, h.REVIEWER)

    result = _move(m, "approved")

    assert result.exit_code == 0, result.output
    assert _moves(m)[-1]["actor"]["profile"] == "reviewer-renata"


def test_the_route_the_bare_claim_warning_names_lets_a_same_tool_reviewer_approve(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Back to ``planned``, claimed again with a full identity: the bare claim no longer counts."""
    m = h.build_mission(tmp_path, monkeypatch)
    for target in ("claimed", "in_progress"):
        assert h.move(m, h.WP, target, "claude").exit_code == 0
    feedback = tmp_path / "feedback.md"
    feedback.write_text("Claimed without an identity.\n", encoding="utf-8")

    reset = _move(m, "planned", "--review-feedback-file", str(feedback))
    assert reset.exit_code == 0, reset.output
    h.drive_to_for_review(m)
    assert _move(m, "in_review", "--agent", "claude:opus:reviewer-renata").exit_code == 0
    result = _move(m, "approved", "--agent", "claude:opus:reviewer-renata")

    assert result.exit_code == 0, result.output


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
