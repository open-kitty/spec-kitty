"""FR-009: the rules Events 13 no longer holds are Core's.

* The decision-point reopen pair ``(deferred, resolved)`` is defined once in Core
  (``decisions.index_fold.TERMINAL_REOPEN``). Driven through the decision service's
  public entry points: of the six moves between two different terminal outcomes,
  only a deferred decision being resolved is accepted; every other one, a canceled
  or resolved decision above all, is refused with ``TERMINAL_CONFLICT`` and leaves
  the decision where it was.
* A forced work-package move needs an actor and a reason. That is Core's integrity
  check, whatever the Mission's recorded lifecycle declares; it is checked here
  against the recorded foundation lifecycle. Force bridges the guards of a declared
  edge, never a move the lifecycle has no edge for (FR-009).
"""

from __future__ import annotations

import json
import shutil
from collections.abc import Callable
from pathlib import Path

import pytest

from runtime.next.lifecycle_definition import RecordedLifecycle
from runtime.next.mission_definition import load_mission_definition
from specify_cli.decisions import store as _store
from specify_cli.decisions.models import DecisionError, DecisionErrorCode, DecisionStatus, OriginFlow
from specify_cli.decisions.service import cancel_decision, defer_decision, open_decision, resolve_decision
from specify_cli.status import GuardContext, validate_transition

pytestmark = [pytest.mark.unit, pytest.mark.fast]

MISSION_ID = "01KTEST_REOPEN_PAIR_MISSION0"
MISSION_SLUG = "reopen-pair-in-core"
_ACTOR = "alice"

_FOUNDATION = Path(__file__).resolve().parents[1] / "next" / "fixtures" / "lifecycles" / "foundation"

Move = Callable[[Path, str], object]


def _defer(repo_root: Path, decision_id: str) -> object:
    return defer_decision(repo_root, MISSION_SLUG, decision_id, rationale="later", actor=_ACTOR)


def _resolve(repo_root: Path, decision_id: str) -> object:
    return resolve_decision(repo_root, MISSION_SLUG, decision_id, final_answer="42", actor=_ACTOR)


def _cancel(repo_root: Path, decision_id: str) -> object:
    return cancel_decision(repo_root, MISSION_SLUG, decision_id, rationale="no longer relevant", actor=_ACTOR)


_MOVES: dict[DecisionStatus, Move] = {
    DecisionStatus.DEFERRED: _defer,
    DecisionStatus.RESOLVED: _resolve,
    DecisionStatus.CANCELED: _cancel,
}

_TERMINAL_PAIRS = [(current, target) for current in _MOVES for target in _MOVES if current != target]


def _open(repo_root: Path) -> str:
    (repo_root / ".kittify").mkdir(parents=True, exist_ok=True)
    mission_dir = repo_root / "kitty-specs" / MISSION_SLUG
    mission_dir.mkdir(parents=True, exist_ok=True)
    meta = {"mission_id": MISSION_ID, "mission_slug": MISSION_SLUG, "mission_type": "software-dev"}
    (mission_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    response = open_decision(
        repo_root,
        MISSION_SLUG,
        origin_flow=OriginFlow.CHARTER,
        step_id="reopen-step",
        input_key="reopen-input",
        question="Reopen?",
        actor=_ACTOR,
    )
    return str(response.decision_id)


def _status(repo_root: Path, decision_id: str) -> DecisionStatus:
    index = _store.load_index(repo_root / "kitty-specs" / MISSION_SLUG)
    return DecisionStatus(next(entry.status for entry in index.entries if entry.decision_id == decision_id))


@pytest.mark.parametrize(("current", "target"), _TERMINAL_PAIRS, ids=[f"{c.value}->{t.value}" for c, t in _TERMINAL_PAIRS])
def test_only_a_deferred_decision_reopens_and_only_to_resolved(tmp_path: Path, current: DecisionStatus, target: DecisionStatus) -> None:
    decision_id = _open(tmp_path)
    _MOVES[current](tmp_path, decision_id)
    assert _status(tmp_path, decision_id) == current

    if (current, target) == (DecisionStatus.DEFERRED, DecisionStatus.RESOLVED):
        _MOVES[target](tmp_path, decision_id)
        assert _status(tmp_path, decision_id) == DecisionStatus.RESOLVED
        return

    with pytest.raises(DecisionError) as refused:
        _MOVES[target](tmp_path, decision_id)
    assert refused.value.code == DecisionErrorCode.TERMINAL_CONFLICT
    assert _status(tmp_path, decision_id) == current


# -- force needs an actor and a reason, whatever the recorded lifecycle declares ----------


@pytest.fixture
def foundation_lifecycle(tmp_path: Path) -> RecordedLifecycle:
    definition = tmp_path / "software-dev"
    shutil.copytree(_FOUNDATION / "missions" / "software-dev", definition)
    shutil.copytree(_FOUNDATION / "lifecycles", definition / "lifecycles")
    shutil.copytree(_FOUNDATION / "guards", definition / "guards")
    lifecycle = load_mission_definition(definition).lifecycle
    assert lifecycle is not None
    return lifecycle


def test_force_with_an_actor_and_a_reason_does_not_bridge_a_missing_edge(foundation_lifecycle: RecordedLifecycle) -> None:
    """Force bridges guards only (DM 01MASSDEFA844XX33R5JWQA7AR); terminal means terminal (DM 01MASVE6ABTG14NRCDNFDK1V94)."""
    refused = (False, "Illegal transition: done -> planned is not an edge of the lifecycle 'work-package'")
    assert validate_transition("done", "planned", GuardContext(actor="op", reason="reopen"), lifecycle=foundation_lifecycle) == refused
    forced = GuardContext(actor="op", reason="reopen", force=True)
    assert validate_transition("done", "planned", forced, lifecycle=foundation_lifecycle) == refused


def test_force_with_an_actor_and_a_reason_bridges_the_guards_of_a_declared_edge(foundation_lifecycle: RecordedLifecycle) -> None:
    """``in_progress -> for_review`` is declared and guarded: unforced it fails its guards here, forced it is admitted."""
    assert foundation_lifecycle.edges[("in_progress", "for_review")].guards
    assert validate_transition("in_progress", "for_review", GuardContext(actor="op"), lifecycle=foundation_lifecycle)[0] is False
    forced = GuardContext(actor="op", reason="the gate is down", force=True)
    assert validate_transition("in_progress", "for_review", forced, lifecycle=foundation_lifecycle) == (True, None)


@pytest.mark.parametrize(
    "ctx",
    [
        GuardContext(reason="reopen", force=True),
        GuardContext(actor="  ", reason="reopen", force=True),
        GuardContext(actor="op", force=True),
        GuardContext(actor="op", reason="  ", force=True),
    ],
    ids=["no-actor", "blank-actor", "no-reason", "blank-reason"],
)
def test_force_without_an_actor_or_a_reason_is_refused(foundation_lifecycle: RecordedLifecycle, ctx: GuardContext) -> None:
    ok, error = validate_transition("done", "planned", ctx, lifecycle=foundation_lifecycle)
    assert ok is False
    assert error == "Force transitions require actor and reason"
