"""FR-009, T104: force bridges the guards of a declared edge, never the edge.

Operator rulings "No: force bridges guards only" (DM 01MASSDEFA844XX33R5JWQA7AR) and "terminal means
terminal" (DM 01MASVE6ABTG14NRCDNFDK1V94). Driven through the two operator doors, ``move-task`` and
``agent status emit``, on a Mission that records the released foundation ``work-package`` lifecycle
(Open Packs v0.5.0): a forced move out of ``done`` or ``canceled``, a forced terminal self-transition
and a forced move along an undeclared edge are refused with nothing written; a forced move along a
declared, guarded edge is admitted.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from specify_cli.cli.commands.agent.status import app as status_app
from tests.specify_cli.cli.commands.agent import _rework_loop_harness as h

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

_OPERATOR = "operator-olga"


def _lane_events(m: h.ReworkMission) -> list[dict[str, object]]:
    return [event for event in h.events(m) if "from_lane" in event]


def _emit(m: h.ReworkMission, to: str, *extra: str) -> tuple[int, str]:
    result = CliRunner().invoke(status_app, ["emit", h.WP, "--to", to, "--actor", _OPERATOR, "--mission", m.mission_slug, *extra])
    return result.exit_code, result.output


def _to_done(m: h.ReworkMission) -> None:
    """``planned -> ... -> in_review`` unforced, then ``approved`` and the landing forced along their declared, guarded edges."""
    h.drive_to_for_review(m)
    assert h.move(m, h.WP, "in_review", h.REVIEWER).exit_code == 0
    result = h.move(m, h.WP, "approved", h.REVIEWER, "--force", "--note", "reviewed out of band")
    assert result.exit_code == 0, result.output
    h.land(m, force=True)


def test_a_forced_move_along_a_declared_guarded_edge_is_admitted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """``in_review -> approved`` declares ``review-approved``: force skips it, with the actor and reason on the row."""
    m = h.build_mission(tmp_path, monkeypatch)
    h.drive_to_for_review(m)
    assert h.move(m, h.WP, "in_review", h.REVIEWER).exit_code == 0

    result = h.move(m, h.WP, "approved", h.REVIEWER, "--force", "--note", "reviewed out of band")

    assert result.exit_code == 0, result.output
    last = _lane_events(m)[-1]
    assert (last["from_lane"], last["to_lane"], last["force"]) == ("in_review", "approved", True)
    assert last["reason"] == "reviewed out of band"


@pytest.mark.parametrize("target", ["planned", "in_progress", "done"])
def test_move_task_never_leaves_done_forced_or_not(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target: str) -> None:
    m = h.build_mission(tmp_path, monkeypatch)
    _to_done(m)
    before = h.events(m)
    feedback = m.repo / "why.md"
    feedback.write_text("## Reopen\n\nIt regressed.\n", encoding="utf-8")

    result = h.move(m, h.WP, target, _OPERATOR, "--force", "--note", "reopen it", "--review-feedback-file", str(feedback))

    assert result.exit_code != 0, result.output
    assert h.events(m) == before, "a refused move writes no row"


@pytest.mark.parametrize("target", ["planned", "canceled"])
def test_agent_status_emit_never_leaves_canceled_forced_or_not(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target: str) -> None:
    m = h.build_mission(tmp_path, monkeypatch)
    code, out = _emit(m, "canceled", "--reason", "dropped")
    assert code == 0, out
    before = h.events(m)

    code, out = _emit(m, target, "--force", "--reason", "bring it back", "--review-ref", "review-cycle://WP01/1")

    assert code != 0, out
    assert f"canceled -> {target} is not an edge of the lifecycle 'work-package'" in out
    assert h.events(m) == before, "a refused move writes no row"


def test_agent_status_emit_never_leaves_done(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    m = h.build_mission(tmp_path, monkeypatch)
    _to_done(m)
    before = h.events(m)

    code, out = _emit(m, "planned", "--force", "--reason", "reopen it", "--review-ref", "review-cycle://WP01/1")

    assert code != 0, out
    assert "done -> planned is not an edge of the lifecycle 'work-package'" in out
    assert h.events(m) == before


def _to_approved(m: h.ReworkMission) -> None:
    h.drive_to_for_review(m)
    assert h.move(m, h.WP, "in_review", h.REVIEWER).exit_code == 0
    result = h.move(m, h.WP, "approved", h.REVIEWER, "--force", "--note", "reviewed out of band")
    assert result.exit_code == 0, result.output


@pytest.mark.parametrize("state", ["approved", "canceled"])
def test_a_forced_self_transition_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, state: str) -> None:
    """No edge, so refused with nothing written, an attestation's marker included: an operator's attestation is an annotation and moves nothing."""
    from specify_cli.coordination.status_transition import emit_status_transition_transactional
    from specify_cli.status import Lane, TransitionError, TransitionRequest

    m = h.build_mission(tmp_path, monkeypatch)
    if state == "canceled":
        code, out = _emit(m, "canceled", "--reason", "dropped")
        assert code == 0, out
    else:
        _to_approved(m)
    before = h.events(m)
    request = TransitionRequest(
        feature_dir=m.feature_dir,
        mission_slug=m.mission_slug,
        wp_id=h.WP,
        to_lane=Lane(state),
        actor=_OPERATOR,
        repo_root=m.repo,
        force=True,
        reason="content superseded",
        reason_source="operator",
        policy_metadata={"attestation": "canceled_superseded"},
    )

    with pytest.raises(TransitionError, match=f"{state} -> {state} is not an edge of the lifecycle 'work-package'"):
        emit_status_transition_transactional(request)

    assert h.events(m) == before
