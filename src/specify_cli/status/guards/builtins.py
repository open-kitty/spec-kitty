"""The six builtin guards of the packs contract (``guard.schema.json``), as Core evaluates them.

Each builtin keeps today's predicate, so a Mission behaves as it does under Core's
incumbent work-package machine (``status.wp_state``), and calls it rather than
restating it where the predicate is a function there:

* ``transition-context-complete``: an actor (``wp_state._has_actor``, as ``PlannedState``
  and ``ForReviewState`` check it); a workspace on ``start`` (as ``ClaimedState`` checks it);
  a reason on ``reset`` (as ``InProgressState`` checks it).
* ``dependency-ready``: ``DependencyReadiness.satisfied``, passing when no verdict is
  supplied, as ``PlannedState`` / ``ClaimedState`` do (fail-open, C-004). This is the S1 interim.
* ``implementation-ready``: subtasks complete and implementation evidence present
  (``InProgressState``, the move to review).
* ``review-approved``: ``wp_state._check_in_review_approval`` on a move out of ``in_review``,
  ``wp_state._check_reviewer_approval`` on any other move. Today's predicate only: there is
  no independence check at the move (spec C-007); independence stays at consolidation (#6715).
* ``review-ref``: ``wp_state.has_review_ref``.
* ``spec-kitty-pre-review``: what the pre-review gate already found on the move
  (``cli.commands.agent.tasks_move_task_gates._mt_run_transition_gates``, read by
  ``guards.context.pre_review_verdict``): new failures fail, a clean run passes, anything
  else (no record, a skip, no coverage) is indeterminate.

No builtin reads a role. The only state name one reads is ``in_review`` in
``review-approved``, which is how today's machine chooses between its two approval
predicates; the only event names are ``start`` and ``reset``, the moves
``transition-context-complete`` asks a workspace and a reason of.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from enum import StrEnum
from types import MappingProxyType

from specify_cli.status.guards.context import GuardInputs
from specify_cli.status.models import GuardContext, Lane
from specify_cli.status.wp_state import (
    _DEPENDENCIES_UNSATISFIED,
    _check_in_review_approval,
    _check_reviewer_approval,
    _has_actor,
    has_review_ref,
)


class GuardResult(StrEnum):
    """A guard's verdict on a move."""

    PASS = "pass"  # noqa: S105 - a verdict, not a password
    FAIL = "fail"
    #: Could not be evaluated: the guard's ``on_indeterminate`` decides (an asset guard's ``unavailable``).
    INDETERMINATE = "indeterminate"
    #: An asset guard the project has not granted execution: it did not run, and it never counts as a pass.
    UNAUTHORISED = "unauthorised"


#: A builtin's verdict and the findings that explain it (empty on a pass).
BuiltinVerdict = tuple[GuardResult, tuple[str, ...]]
Builtin = Callable[[GuardInputs], BuiltinVerdict]

#: The event a move starts work on, and the one that resets it (the foundation ``work-package`` lifecycle's names).
START_EVENT = "start"
RESET_EVENT = "reset"

_PASSED: BuiltinVerdict = (GuardResult.PASS, ())


def _failed(*findings: str) -> BuiltinVerdict:
    return GuardResult.FAIL, findings


def _non_blank(value: str | None) -> bool:
    return bool(value and value.strip())


def _incumbent_context(inputs: GuardInputs) -> GuardContext:
    """The incumbent predicates' input shape, carrying the facts they read."""
    return GuardContext(
        actor=inputs.actor,
        workspace_context=inputs.workspace_context,
        subtasks_complete=inputs.subtasks_complete,
        implementation_evidence_present=inputs.implementation_evidence_present,
        reason=inputs.reason,
        review_ref=inputs.review_ref,
        evidence=inputs.evidence,
        review_result=inputs.review_result,
    )


def transition_context_complete(inputs: GuardInputs) -> BuiltinVerdict:
    """An actor on every move; a workspace on ``start``; a reason on ``reset``."""
    edge = inputs.edge
    if not _has_actor(_incumbent_context(inputs)):
        return _failed("Transition requires actor identity")
    if edge.event == START_EVENT and not _non_blank(inputs.workspace_context):
        return _failed(f"Transition {edge.source} -> {edge.target} requires workspace context")
    if edge.event == RESET_EVENT and not _non_blank(inputs.reason):
        return _failed(f"Transition {edge.source} -> {edge.target} requires reason")
    return _PASSED


def dependency_ready(inputs: GuardInputs) -> BuiltinVerdict:
    """Every declared dependency is satisfied; no verdict supplied passes (fail-open, as today)."""
    readiness = inputs.dependency_readiness
    if readiness is None or readiness.satisfied:
        return _PASSED
    edge = inputs.edge
    return _failed(_DEPENDENCIES_UNSATISFIED.format(source=edge.source, target=edge.target), *readiness.unsatisfied)


def implementation_ready(inputs: GuardInputs) -> BuiltinVerdict:
    """The subtasks are complete and implementation evidence is present."""
    edge = inputs.edge
    if inputs.subtasks_complete is not True:
        return _failed(f"Transition {edge.source} -> {edge.target} requires completed subtasks or force with reason")
    if inputs.implementation_evidence_present is not True:
        return _failed(f"Transition {edge.source} -> {edge.target} requires implementation evidence or force with reason")
    return _PASSED


def review_approved(inputs: GuardInputs) -> BuiltinVerdict:
    """A recorded approval: today's predicate, with no independence check (spec C-007)."""
    context = _incumbent_context(inputs)
    if inputs.edge.source == Lane.IN_REVIEW.value:
        ok, error = _check_in_review_approval(context)
    else:
        ok, error = _check_reviewer_approval(context)
    return _PASSED if ok else _failed(*((error,) if error else ()))


def review_ref(inputs: GuardInputs) -> BuiltinVerdict:
    """The move carries a review reference."""
    if has_review_ref(inputs.review_ref):
        return _PASSED
    return _failed("Transition requires review_ref (review feedback reference)")


def spec_kitty_pre_review(inputs: GuardInputs) -> BuiltinVerdict:
    """What the pre-review gate found on the move; no finding is indeterminate."""
    if inputs.pre_review_verdict is None:
        return GuardResult.INDETERMINATE, ("The pre-review gate found neither new failures nor a clean run for this move",)
    if inputs.pre_review_verdict:
        return _PASSED
    return _failed("The pre-review gate found new failures on this move")


#: The builtins Core evaluates, by name: exactly ``lifecycle_definition.BUILTIN_GUARDS``.
BUILTINS: Mapping[str, Builtin] = MappingProxyType(
    {
        "transition-context-complete": transition_context_complete,
        "dependency-ready": dependency_ready,
        "implementation-ready": implementation_ready,
        "review-approved": review_approved,
        "review-ref": review_ref,
        "spec-kitty-pre-review": spec_kitty_pre_review,
    }
)


__all__ = ["BUILTINS", "GuardResult"]
