"""#8030 WP04: the pre-claim step windows fail closed (FR-005, FR-006, SC-002; squad S9, S10).

The operator attestations run inside a step-scoped advance-intent collector
(``executor._chains_from_reports``), and ``executor._own_moves_after_step`` adopts a branch's
move as this process's own only when the step's chain proves it
(``rollback.intent_chain_proves``). An attestation is a ledger row and moves no branch, so any
branch move in its window is somebody else's: the claim refuses it and keeps it. That an honest
attestation re-run moves no branch and lands is ``test_in_span_intent_gate_8030.py``'s
``test_attestation_window_on_a_rerun_moves_no_branch``.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
import typer

from specify_cli.consolidation import executor, phase_advance, rollback
from specify_cli.consolidation.run_state import _MergeRunState
from specify_cli.consolidation.state import ConsolidationState, load_state
from tests.consolidation.test_rollback_authority import _MISSION_BRANCH, _TARGET, _commit_on, _rev, make_env
from tests.terminus.conftest import CoordMission
from tests.terminus.foreign_commit_injection import branch_tip, land_foreign_commit
from tests.terminus.post_approval_support import build_post_approval_mission, strip_approval_stamps

_CODE_LINE = "Error code: UNEXPLAINED_BRANCH_MOVE."
_REFUSAL_HEAD = "Refusing to continue this consolidation"
_REASON = "read every line of lane-a; it is the reviewed work"
_FIRST_ATTEMPT = "planted: the first attempt dies after the lane merge"

pytestmark = [pytest.mark.git_repo]


# =========================================================================== unit: _chains_from_reports


@pytest.mark.fast
@pytest.mark.parametrize(
    ("reports", "expected"),
    [
        pytest.param([], {}, id="no_report_no_chain"),
        pytest.param([("t", "a", "b")], {"t": ["a", "b"]}, id="one_advance"),
        pytest.param([("t", "a", "b"), ("t", "b", "c")], {"t": ["a", "b", "c"]}, id="a_continuing_advance_extends"),
        pytest.param([("t", "a", "b"), ("t", "x", "y")], {"t": ["x", "y"]}, id="a_disjoint_advance_restarts"),
        pytest.param([("refs/heads/t", "a", "b"), ("t", "b", "c")], {"t": ["a", "b", "c"]}, id="long_spelling_is_the_same_branch"),
        pytest.param([("t", "a", "b"), ("o", "p", "q")], {"t": ["a", "b"], "o": ["p", "q"]}, id="per_branch_chains"),
    ],
)
def test_chains_from_reports(reports: list[tuple[str, str, str]], expected: dict[str, list[str]]) -> None:
    assert executor._chains_from_reports(reports) == expected


# =========================================================================== unit: _own_moves_after_step


@pytest.mark.fast
def test_a_move_the_step_chain_proves_is_an_own_move(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    start = _rev(env.repo, _TARGET)
    attested = _commit_on(env.repo, _TARGET, "attestation")

    own = executor._own_moves_after_step(env.repo, {}, {_TARGET: start}, writes=(_TARGET,), chains={_TARGET: [start, attested]})

    assert own == {_TARGET: rollback.OwnMove(start, attested)}


@pytest.mark.fast
def test_an_undoable_step_marks_its_proven_move_undo(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    start = _rev(env.repo, _TARGET)
    attested = _commit_on(env.repo, _TARGET, "attestation")

    own = executor._own_moves_after_step(env.repo, {}, {_TARGET: start}, writes=(_TARGET,), chains={_TARGET: [start, attested]}, undo=True)

    assert own == {_TARGET: rollback.OwnMove(start, attested, undo=True)}


@pytest.mark.fast
@pytest.mark.parametrize("chain_kind", ["none", "foreign_on_top", "other_base"])
def test_an_unproven_move_is_never_an_own_move(tmp_path: Path, chain_kind: str) -> None:
    """No intent, a commit on top of the step's own one, or a chain from another base: nothing is adopted."""
    env = make_env(tmp_path)
    start = _rev(env.repo, _TARGET)
    attested = _commit_on(env.repo, _TARGET, "attestation")
    chains: dict[str, list[str]] = {}
    if chain_kind == "foreign_on_top":
        _commit_on(env.repo, _TARGET, "teammate")
        chains = {_TARGET: [start, attested]}
    elif chain_kind == "other_base":
        chains = {_TARGET: ["c" * 40, attested]}
    prior = {_MISSION_BRANCH: rollback.OwnMove("a" * 40, "b" * 40)}

    own = executor._own_moves_after_step(env.repo, prior, {_TARGET: start}, writes=(_TARGET,), chains=chains)

    assert own == prior, f"an unproven move must leave the own moves unchanged: {own}"


@pytest.mark.fast
def test_a_branch_outside_before_or_writes_is_never_folded(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    start = _rev(env.repo, _TARGET)
    attested = _commit_on(env.repo, _TARGET, "attestation")
    chains = {_TARGET: [start, attested]}

    assert executor._own_moves_after_step(env.repo, {}, {}, writes=(_TARGET,), chains=chains) == {}, "a fresh run has no before tips"
    assert executor._own_moves_after_step(env.repo, {}, {_TARGET: start}, writes=(None,), chains=chains) == {}, "no status surface"


# =========================================================================== integration harness


@dataclass
class _Observed:
    own_moves: dict[str, rollback.OwnMove] = field(default_factory=dict)
    calls: int = 0


def _consolidate(mission: CoordMission, monkeypatch: pytest.MonkeyPatch, **flags: Any) -> None:
    monkeypatch.setenv("HOME", str(mission.home))
    monkeypatch.chdir(mission.repo)
    executor._run_lane_based_consolidation(mission.repo, mission.slug, push=False, delete_branch=None, remove_worktree=None, assume_yes=True, **flags)


def _attest_flags() -> dict[str, Any]:
    return {"attest_approved_reviewed": ("WP01",), "attest_reason": _REASON}


def _first_attempt_dies(mission: CoordMission, monkeypatch: pytest.MonkeyPatch, **flags: Any) -> None:
    """A hard kill after ``_phase_merge_lanes``: no rollback door runs, the record stays."""
    with monkeypatch.context() as patch:
        original = phase_advance._phase_merge_lanes  # the executor calls this same function

        def merge_then_die(run: _MergeRunState) -> None:
            original(run)
            raise RuntimeError(_FIRST_ATTEMPT)

        patch.setattr(executor, "_phase_merge_lanes", merge_then_die)
        patch.setattr(executor, "_report_rollback", lambda *_args, **_kwargs: None)
        with pytest.raises(RuntimeError, match=_FIRST_ATTEMPT):
            _consolidate(mission, patch, **flags)
    assert load_state(mission.repo, mission.mission_id) is not None, "fixture: the dead attempt leaves its record"


def _observe_claim(monkeypatch: pytest.MonkeyPatch) -> _Observed:
    observed = _Observed()
    original = rollback.begin_attempt

    def observing(repo_root: Path, state: ConsolidationState, *, own_moves: Mapping[str, rollback.OwnMove] | None = None) -> list[str]:
        observed.calls += 1
        observed.own_moves = dict(own_moves or {})
        unexplained: list[str] = original(repo_root, state, own_moves=own_moves)
        return unexplained

    monkeypatch.setattr(rollback, "begin_attempt", observing)
    return observed


def _wrap_attestation(monkeypatch: pytest.MonkeyPatch, mission: CoordMission, surface: str, *, land: bool) -> dict[str, str]:
    seen: dict[str, str] = {}
    original = executor._record_operator_attestations

    def attest(*args: Any, **kwargs: Any) -> tuple[str, ...]:
        seen["before"] = branch_tip(mission.repo, surface) or ""
        recorded: tuple[str, ...] = original(*args, **kwargs)
        seen["step_tip"] = branch_tip(mission.repo, surface) or ""
        assert recorded and seen["step_tip"] == seen["before"], "the attestation is a ledger row and moves no branch"
        if land:
            seen["foreign"] = land_foreign_commit(mission.repo, surface, seen["step_tip"], "foreign-attestation-window")
        return recorded

    monkeypatch.setattr(executor, "_record_operator_attestations", attest)
    return seen


def _refusal_block(output: str) -> str:
    end = output.rfind(_CODE_LINE)
    start = output.rfind(_REFUSAL_HEAD, 0, end) if end >= 0 else -1
    return output[start : end + len(_CODE_LINE)] if start >= 0 else ""


def _assert_refusal_text(output: str, excinfo: pytest.ExceptionInfo[typer.Exit], branch: str, live: str) -> None:
    """S10: a refusal before the claim prints the named refusal (heading, branch row, code line), never a traceback."""
    block = _refusal_block(output)
    assert excinfo.value.exit_code == 1, output
    assert block and re.search(rf"(^| ){re.escape(branch)}: restore target [0-9a-f]+, live {live}", block), f"refusal must name {branch} at {live}: {output}"
    assert "Traceback" not in output and "Reconciliation FAILED" not in output, output


# =========================================================================== attestation step


@pytest.mark.integration
def test_foreign_commit_inside_a_lanes_attestation_refuses_the_claim(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """Negative, LANES: a foreign commit landing on the target while the attestation is recorded is not adopted; the claim refuses and keeps it."""
    mission = build_post_approval_mission(tmp_path, "lanes")
    strip_approval_stamps(mission, "WP01")
    _first_attempt_dies(mission, monkeypatch, **_attest_flags())
    capsys.readouterr()
    seen = _wrap_attestation(monkeypatch, mission, mission.target_branch, land=True)
    observed = _observe_claim(monkeypatch)

    with pytest.raises(typer.Exit) as excinfo:
        _consolidate(mission, monkeypatch, **_attest_flags())

    output = " ".join(capsys.readouterr().out.split())
    foreign = seen["foreign"]
    assert mission.target_branch not in observed.own_moves, f"F is never this process's own move: {observed.own_moves}"
    assert branch_tip(mission.repo, mission.target_branch) == foreign, "F stays the tip"
    _assert_refusal_text(output, excinfo, mission.target_branch, foreign)
