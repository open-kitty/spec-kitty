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
    """``planned -> ... -> in_review`` unforced, then ``approved`` and ``done`` forced along their declared, guarded edges."""
    h.drive_to_for_review(m)
    assert h.move(m, h.WP, "in_review", h.REVIEWER).exit_code == 0
    for target, extra in (("approved", ()), ("done", ("--done-override-reason", "landed out of band"))):
        result = h.move(m, h.WP, target, h.REVIEWER, "--force", "--note", "reviewed out of band", *extra)
        assert result.exit_code == 0, f"{target}: {result.output}"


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


# --- Transitional exemption: the three consolidate attestations (DM 01MAY7F27C9E4TD84E2CVVYDGG) ---
#
# Operator ruling "Exempt attestations now": each consolidate attestation is recorded as a forced
# self-transition carrying its own ``policy_metadata["attestation"]`` marker, and passes the
# declared-edge check until T105 moves it onto the accepting move or an annotation. Nothing else does.


def _record_attestation(m: h.ReworkMission, which: str, lane: str) -> None:
    """Record one attestation through the seam ``consolidate`` itself calls."""
    from specify_cli.consolidation.approved_attestation import record_approved_reviewed_attestation
    from specify_cli.consolidation.canceled_attestation import record_canceled_superseded_attestation

    common = {"repo_root": m.repo, "feature_dir": m.feature_dir, "mission_slug": m.mission_slug, "wp_id": h.WP, "actor": _OPERATOR}
    if which == "approved_reviewed":
        record_approved_reviewed_attestation(current_lane=lane, reason="reviewed in PR #123", **common)
    else:
        record_canceled_superseded_attestation(reason="content superseded by WP02", **common)


def _forced_with_marker(m: h.ReworkMission, to: str, marker: str) -> None:
    """A forced move carrying an attestation marker, through the same transactional seam."""
    from specify_cli.coordination.status_transition import emit_status_transition_transactional
    from specify_cli.status import Lane, TransitionRequest

    emit_status_transition_transactional(
        TransitionRequest(
            feature_dir=m.feature_dir,
            mission_slug=m.mission_slug,
            wp_id=h.WP,
            to_lane=Lane(to),
            actor=_OPERATOR,
            repo_root=m.repo,
            force=True,
            reason="not an attestation of this lane",
            reason_source="operator",
            review_ref="review-cycle://WP01/1",
            policy_metadata={"attestation": marker},
        )
    )


def _to_approved(m: h.ReworkMission) -> None:
    h.drive_to_for_review(m)
    assert h.move(m, h.WP, "in_review", h.REVIEWER).exit_code == 0
    result = h.move(m, h.WP, "approved", h.REVIEWER, "--force", "--note", "reviewed out of band")
    assert result.exit_code == 0, result.output


@pytest.mark.parametrize(
    ("which", "lane"),
    [
        ("approved_reviewed", "approved"),
        ("approved_reviewed", "done"),
        ("canceled_superseded", "canceled"),
    ],
)
def test_each_consolidate_attestation_is_admitted_on_a_recorded_lifecycle(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, which: str, lane: str) -> None:
    m = h.build_mission(tmp_path, monkeypatch)
    if lane == "canceled":
        code, out = _emit(m, "canceled", "--reason", "dropped")
        assert code == 0, out
    elif lane == "done":
        _to_done(m)
    else:
        _to_approved(m)

    _record_attestation(m, which, lane)

    last = _lane_events(m)[-1]
    assert (last["from_lane"], last["to_lane"], last["force"]) == (lane, lane, True)
    assert (last.get("policy_metadata") or {}).get("attestation") == which


def test_a_plain_forced_self_transition_is_still_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """``approved -> approved`` forced, with no attestation marker: no edge, so refused with nothing written."""
    m = h.build_mission(tmp_path, monkeypatch)
    _to_approved(m)
    before = h.events(m)

    code, out = _emit(m, "approved", "--force", "--reason", "re-stamp it", "--review-ref", "review-cycle://WP01/1")

    assert code != 0, out
    assert "approved -> approved is not an edge of the lifecycle 'work-package'" in out
    assert h.events(m) == before


@pytest.mark.parametrize(
    ("setup", "to", "marker"),
    [
        # The marker does not lift an undeclared edge that is not a self-transition.
        ("canceled", "planned", "canceled_superseded"),
        ("done", "planned", "approved_reviewed"),
        ("done", "in_progress", "no_implementation"),
        # Nor a self-transition in a lane the marker's attestation does not record.
        ("done", "done", "canceled_superseded"),
        ("canceled", "canceled", "approved_reviewed"),
        # Nor an unknown marker, nor the retired no-implementation marker (no longer recorded).
        ("approved", "approved", "anything_else"),
        ("approved", "approved", "no_implementation"),
    ],
)
def test_the_marker_admits_only_its_own_self_transition(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, setup: str, to: str, marker: str) -> None:
    from specify_cli.status import TransitionError

    m = h.build_mission(tmp_path, monkeypatch)
    if setup == "canceled":
        code, out = _emit(m, "canceled", "--reason", "dropped")
        assert code == 0, out
    elif setup == "done":
        _to_done(m)
    else:
        _to_approved(m)
    before = h.events(m)

    with pytest.raises(TransitionError, match="is not an edge of the lifecycle 'work-package'"):
        _forced_with_marker(m, to, marker)

    assert h.events(m) == before


def test_exempt_marker_values_mirror_the_consolidate_attestations() -> None:
    """The status layer names the markers literally (it does not import consolidation); they must stay equal."""
    from specify_cli.consolidation.approved_bound import APPROVED_REVIEWED
    from specify_cli.consolidation.canceled_attestation import ATTESTATION_KEY, CANCELED_SUPERSEDED
    from specify_cli.consolidation.wp_evidence import LOST_WINDOW
    from specify_cli.status import transitions

    assert transitions._ATTESTATION_KEY == ATTESTATION_KEY
    assert set(transitions._CONSOLIDATE_ATTESTATION_SELF_TRANSITIONS) == {APPROVED_REVIEWED, CANCELED_SUPERSEDED, LOST_WINDOW}
