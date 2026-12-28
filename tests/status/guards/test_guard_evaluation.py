"""Core evaluates the six contract builtins and decides a move from their outcomes (WP03, FR-004).

Each builtin is exercised through :func:`evaluate`, with a passing and a failing
case. Where a builtin stands in for one of today's ``WPState.guard_for`` checks, a
parity case runs the incumbent machine on the same inputs: the builtin must agree
with it (US1, "behave as today"). :func:`decide` is exercised for blocking,
non-blocking and indeterminate outcomes.
"""

from __future__ import annotations

from typing import Any

import pytest

from runtime.next.lifecycle_definition import BUILTIN_GUARDS, GuardBuiltinUnknownError, GuardDefinition, GuardEntry
from specify_cli.core.dependency_graph import DependencyReadiness
from specify_cli.status.guards import BUILTINS, AssetVerdict, GuardInputs, GuardOutcome, GuardResult, TransitionEdge, decide, evaluate
from specify_cli.status.models import DoneEvidence, GuardContext, ReviewApproval, ReviewResult
from specify_cli.status.wp_state import wp_state_for

pytestmark = [pytest.mark.unit, pytest.mark.fast]

APPROVAL = ReviewApproval(reviewer="reviewer-rita", verdict="approved", reference="review-cycle://WP01/1")
APPROVED_RESULT = ReviewResult(reviewer="reviewer-rita", verdict="approved", reference="review-cycle://WP01/1")


def _run(builtin: str, edge: tuple[str, str, str | None], **facts: Any) -> GuardOutcome:
    definition = GuardDefinition(id=builtin, implemented_by=f"builtin:{builtin}")
    inputs = GuardInputs(edge=TransitionEdge(*edge), **facts)
    return evaluate(GuardEntry(ref=builtin), definition, inputs)


def _incumbent_allows(edge: tuple[str, str, str | None], **facts: Any) -> bool:
    """Today's machine on the same edge and facts (``GuardContext`` is its input shape)."""
    readiness = facts.pop("dependency_readiness", None)
    context = GuardContext(dependency_ready=None if readiness is None else readiness.satisfied, **facts)
    allowed, _ = wp_state_for(edge[0]).guard_for(wp_state_for(edge[1]).lane, context)
    return bool(allowed)


def test_core_evaluates_exactly_the_builtins_the_loader_admits() -> None:
    assert set(BUILTINS) == BUILTIN_GUARDS


# (builtin, edge, passing facts, failing facts)
CASES: list[tuple[str, tuple[str, str, str | None], dict[str, Any], dict[str, Any]]] = [
    (
        "transition-context-complete",
        ("planned", "claimed", "claim"),
        {"actor": "implementer-ivan"},
        {"actor": "  "},
    ),
    (
        "transition-context-complete",
        ("claimed", "in_progress", "start"),
        {"actor": "implementer-ivan", "workspace_context": "lane-a"},
        {"actor": "implementer-ivan", "workspace_context": None},
    ),
    (
        "transition-context-complete",
        ("in_progress", "planned", "reset"),
        {"actor": "implementer-ivan", "reason": "rescoped"},
        {"actor": "implementer-ivan", "reason": " "},
    ),
    (
        "dependency-ready",
        ("planned", "claimed", "claim"),
        {"actor": "implementer-ivan", "dependency_readiness": DependencyReadiness(wp_id="WP02", dependencies=("WP01",), unsatisfied=())},
        {"actor": "implementer-ivan", "dependency_readiness": DependencyReadiness(wp_id="WP02", dependencies=("WP01",), unsatisfied=("WP01",))},
    ),
    (
        "implementation-ready",
        ("in_progress", "for_review", None),
        {"subtasks_complete": True, "implementation_evidence_present": True},
        {"subtasks_complete": True, "implementation_evidence_present": None},
    ),
    (
        "implementation-ready",
        ("in_progress", "for_review", None),
        {"subtasks_complete": True, "implementation_evidence_present": True},
        {"subtasks_complete": False, "implementation_evidence_present": True},
    ),
    (
        "review-approved",
        ("in_progress", "approved", "approve"),
        {"evidence": DoneEvidence(review=APPROVAL)},
        {"evidence": None, "review_result": APPROVED_RESULT},
    ),
    (
        "review-approved",
        ("approved", "done", "complete"),
        {"evidence": DoneEvidence(review=APPROVAL)},
        {"evidence": DoneEvidence(review=ReviewApproval(reviewer="reviewer-rita", verdict="rejected", reference="r"))},
    ),
    (
        "review-approved",
        ("in_review", "approved", "approve"),
        {"review_result": APPROVED_RESULT, "review_ref": APPROVED_RESULT.reference},
        {"review_result": ReviewResult(reviewer="reviewer-rita", verdict="changes_requested", reference="r"), "review_ref": "r"},
    ),
    (
        "review-ref",
        ("approved", "planned", "reset"),
        {"review_ref": "review-cycle://WP01/2"},
        {"review_ref": "   "},
    ),
]


@pytest.mark.parametrize(("builtin", "edge", "passing", "failing"), CASES, ids=[f"{c[0]}:{c[1][0]}->{c[1][1]}" for c in CASES])
def test_builtin_passes_and_fails_as_todays_machine_does(builtin: str, edge: tuple[str, str, str | None], passing: dict[str, Any], failing: dict[str, Any]) -> None:
    passed = _run(builtin, edge, **passing)
    failed = _run(builtin, edge, **failing)

    assert passed.result is GuardResult.PASS
    assert passed.findings == ()
    assert failed.result is GuardResult.FAIL
    assert failed.findings, "a failure says why"
    # Parity with the incumbent guard on the same edge (US1).
    assert _incumbent_allows(edge, **passing) is True
    assert _incumbent_allows(edge, **failing) is False


def test_dependency_ready_passes_when_no_verdict_is_supplied() -> None:
    """Fail-open on ``None``, as ``PlannedState.guard_for`` is today (C-004, the S1 interim)."""
    outcome = _run("dependency-ready", ("claimed", "in_progress", "start"), dependency_readiness=None)
    assert outcome.result is GuardResult.PASS


def test_dependency_ready_names_the_unsatisfied_dependencies() -> None:
    readiness = DependencyReadiness(wp_id="WP03", dependencies=("WP01", "WP02"), unsatisfied=("WP02",))
    outcome = _run("dependency-ready", ("planned", "claimed", "claim"), dependency_readiness=readiness)
    assert outcome.result is GuardResult.FAIL
    assert "WP02" in outcome.findings


def test_review_approved_reads_no_independence() -> None:
    """C-007: an approval recorded by the implementer itself passes at the move; independence is consolidation's."""
    self_approval = ReviewApproval(reviewer="implementer-ivan", verdict="approved", reference="review-cycle://WP01/1")
    outcome = _run("review-approved", ("in_progress", "approved", "approve"), actor="implementer-ivan", evidence=DoneEvidence(review=self_approval))
    assert outcome.result is GuardResult.PASS


@pytest.mark.parametrize(("verdict", "expected"), [(True, GuardResult.PASS), (False, GuardResult.FAIL), (None, GuardResult.INDETERMINATE)])
def test_pre_review_reports_the_gates_verdict(verdict: bool | None, expected: GuardResult) -> None:
    outcome = _run("spec-kitty-pre-review", ("in_progress", "for_review", None), pre_review_verdict=verdict)
    assert outcome.result is expected


def test_transition_context_complete_on_a_step_transition_needs_only_an_actor() -> None:
    edge = ("specify", "plan", "next")
    assert _run("transition-context-complete", edge, actor="planner-priti").result is GuardResult.PASS
    assert _run("transition-context-complete", edge, actor=None).result is GuardResult.FAIL


@pytest.mark.parametrize("on_indeterminate", ["block", "pass"])
def test_an_asset_guard_no_door_ran_refuses_whatever_on_indeterminate_says(on_indeterminate: str) -> None:
    # evaluate never runs pack code: a guard without a verdict taken before the move was not evaluated at all.
    definition = GuardDefinition(id="opposed-review", implemented_by="research::asset:guards/opposed.py", on_indeterminate=on_indeterminate)
    outcome = evaluate(GuardEntry(ref="opposed-review"), definition, GuardInputs(edge=TransitionEdge("a", "b")))
    assert (outcome.result, outcome.refusal_code) == (GuardResult.INDETERMINATE, "GUARD_UNAVAILABLE")
    assert decide([outcome])[0] is False


@pytest.mark.parametrize(
    ("result", "on_indeterminate", "allowed", "code"),
    [
        (GuardResult.PASS, "block", True, None),
        (GuardResult.FAIL, "pass", False, "GUARD_FAILED"),
        (GuardResult.INDETERMINATE, "pass", True, "GUARD_UNAVAILABLE"),
        (GuardResult.INDETERMINATE, "block", False, "GUARD_UNAVAILABLE"),
        # on_indeterminate applies to unavailable only, never to unauthorised.
        (GuardResult.UNAUTHORISED, "pass", False, "GUARD_UNAUTHORISED"),
    ],
)
def test_an_asset_guards_verdict_decides_by_its_outcome(result: GuardResult, on_indeterminate: str, allowed: bool, code: str | None) -> None:
    definition = GuardDefinition(id="evidence-cited", implemented_by="asset:evidence-cited", on_indeterminate=on_indeterminate)
    inputs = GuardInputs(edge=TransitionEdge("a", "b"), asset_verdicts={"evidence-cited": AssetVerdict(result, cause="why")})
    outcome = evaluate(GuardEntry(ref="evidence-cited"), definition, inputs)
    assert decide([outcome])[0] is allowed
    assert outcome.refusal_code == code


def test_an_unknown_builtin_is_refused() -> None:
    definition = GuardDefinition(id="evidence-cited", implemented_by="builtin:evidence-cited")
    with pytest.raises(GuardBuiltinUnknownError, match="evidence-cited"):
        evaluate(GuardEntry(ref="evidence-cited"), definition, GuardInputs(edge=TransitionEdge("a", "b")))


def test_outcome_carries_the_entry_and_definition_terms() -> None:
    definition = GuardDefinition(id="spec-kitty-pre-review", implemented_by="builtin:spec-kitty-pre-review", on_indeterminate="pass")
    outcome = evaluate(GuardEntry(ref="spec-kitty-pre-review", blocking=False), definition, GuardInputs(edge=TransitionEdge("a", "b")))
    assert (outcome.guard, outcome.blocking, outcome.on_indeterminate) == ("spec-kitty-pre-review", False, "pass")


# --- decide -----------------------------------------------------------------


def _outcome(result: GuardResult, *, blocking: bool = True, on_indeterminate: str | None = None) -> GuardOutcome:
    return GuardOutcome(guard="g", result=result, findings=("why",), blocking=blocking, on_indeterminate=on_indeterminate)


def test_decide_allows_when_every_guard_passes() -> None:
    assert decide([_outcome(GuardResult.PASS), _outcome(GuardResult.PASS)]) == (True, ())


def test_decide_allows_a_move_with_no_guards() -> None:
    assert decide([]) == (True, ())


def test_a_blocking_failure_refuses() -> None:
    failure = _outcome(GuardResult.FAIL)
    assert decide([_outcome(GuardResult.PASS), failure]) == (False, (failure,))


def test_a_non_blocking_failure_does_not_refuse() -> None:
    assert decide([_outcome(GuardResult.FAIL, blocking=False)]) == (True, ())


@pytest.mark.parametrize(("on_indeterminate", "allowed"), [(None, False), ("block", False), ("pass", True)])
def test_indeterminate_counts_as_on_indeterminate_says_and_blocks_when_absent(on_indeterminate: str | None, allowed: bool) -> None:
    allowed_, refusals = decide([_outcome(GuardResult.INDETERMINATE, on_indeterminate=on_indeterminate)])
    assert allowed_ is allowed
    assert len(refusals) == (0 if allowed else 1)


def test_a_non_blocking_indeterminate_does_not_refuse() -> None:
    assert decide([_outcome(GuardResult.INDETERMINATE, blocking=False, on_indeterminate="block")]) == (True, ())


def test_decide_from_evaluated_guards_end_to_end() -> None:
    """A move guarded by implementation-ready and an unset pre-review gate whose definition says ``pass``."""
    inputs = GuardInputs(edge=TransitionEdge("in_progress", "for_review"), subtasks_complete=True, implementation_evidence_present=True)
    outcomes = [
        evaluate(GuardEntry(ref="implementation-ready"), GuardDefinition(id="implementation-ready", implemented_by="builtin:implementation-ready"), inputs),
        evaluate(
            GuardEntry(ref="spec-kitty-pre-review"),
            GuardDefinition(id="spec-kitty-pre-review", implemented_by="builtin:spec-kitty-pre-review", on_indeterminate="pass"),
            inputs,
        ),
    ]
    assert decide(outcomes) == (True, ())
