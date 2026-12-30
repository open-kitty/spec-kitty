"""The seven builtin guards of the packs contract (``guard.schema.json``), as Core evaluates them.

They run only where a Mission's recorded lifecycle names them. Where ``status.wp_state``
holds the predicate as a function, the builtin calls it rather than restating it:

* ``transition-context-complete``: an actor (``wp_state._has_actor``); a workspace on
  ``start``; a reason on ``reset``.
* ``dependency-ready``: ``DependencyReadiness.satisfied``; with no verdict it refuses, as the
  packs definition says (Operator ruling, 30 December 2026).
* ``implementation-ready``: subtasks complete and implementation evidence present, and, when
  the caller read it, a change to the Work Package's ``owned_files`` in its recorded work
  window (:attr:`GuardInputs.owned_change`, ``consolidation.wp_evidence.owned_change_verdict``):
  none found fails (``IMPLEMENTATION_MISSING``); a window that cannot be read or computed, or
  ownership that cannot be resolved, is indeterminate. This carries the guarantee of the
  interim ``IMPLEMENTATION_MISSING`` check (FR-025).
* ``review-approved``: ``wp_state._check_in_review_approval`` on a move out of ``in_review``,
  ``wp_state._check_reviewer_approval`` on any other move. It
  checks no independence (spec C-007): that is ``review-independent``, below.
* ``review-ref``: ``wp_state.has_review_ref``.
* ``review-independent`` (packs contract 0.1.0-rc.8): every reviewer of the work package is
  separated from every implementer under the entry's ``separation`` rule, over the window of
  its recorded transitions (:attr:`GuardInputs.history`, the move being decided counted last)
  that starts after the last ``since_events`` transition. The config names the events; the
  guard knows no lifecycle word. A dimension recorded on one side only never separates.
* ``spec-kitty-pre-review``: what the pre-review gate already found on the move
  (``cli.commands.agent.tasks_move_task_gates._mt_run_transition_gates``, read by
  ``guards.context.pre_review_verdict``): new failures fail, a clean run passes, anything
  else (no record, a skip, no coverage) is indeterminate.

Only ``review-independent`` reads a role, as the config's separation rule names it. The only
state name one reads is ``in_review`` in ``review-approved``, to choose between the two approval
predicates; the only event names are ``start`` and ``reset``, the moves
``transition-context-complete`` asks a workspace and a reason of.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from enum import StrEnum
from types import MappingProxyType

from specify_cli.status.guards.context import ActorDimensions, GuardInputs, RecordedAct
from specify_cli.status.models import GuardContext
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

#: The evidence code of a window read with no change to the owned files (``consolidation.wp_evidence``), its alias included.
_IMPLEMENTATION_MISSING = "IMPLEMENTATION_MISSING"

#: The event a move starts work on, and the one that resets it (the foundation ``work-package`` lifecycle's names).
START_EVENT = "start"
RESET_EVENT = "reset"

_PASSED: BuiltinVerdict = (GuardResult.PASS, ())


def _failed(*findings: str) -> BuiltinVerdict:
    return GuardResult.FAIL, findings


def _non_blank(value: str | None) -> bool:
    return bool(value and value.strip())


def _predicate_context(inputs: GuardInputs) -> GuardContext:
    """The ``wp_state`` predicates' input shape, carrying the facts they read."""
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
    if not _has_actor(_predicate_context(inputs)):
        return _failed("Transition requires actor identity")
    if edge.event == START_EVENT and not _non_blank(inputs.workspace_context):
        return _failed(f"Transition {edge.source} -> {edge.target} requires workspace context")
    if edge.event == RESET_EVENT and not _non_blank(inputs.reason):
        return _failed(f"Transition {edge.source} -> {edge.target} requires reason")
    return _PASSED


def dependency_ready(inputs: GuardInputs) -> BuiltinVerdict:
    """Every declared dependency is satisfied; dependencies nobody could judge are not ready."""
    readiness = inputs.dependency_readiness
    edge = inputs.edge
    if readiness is None:
        return _failed(f"Transition {edge.source} -> {edge.target} requires its dependencies to be read, and no verdict on them was supplied")
    if readiness.satisfied:
        return _PASSED
    return _failed(_DEPENDENCIES_UNSATISFIED.format(source=edge.source, target=edge.target), *readiness.unsatisfied)


def implementation_ready(inputs: GuardInputs) -> BuiltinVerdict:
    """The subtasks are complete and implementation evidence is present."""
    edge = inputs.edge
    if inputs.subtasks_complete is not True:
        return _failed(f"Transition {edge.source} -> {edge.target} requires completed subtasks or force with reason")
    owned = inputs.owned_change
    if owned is not None and owned.code is not None:
        finding = f"{owned.code}: {owned.detail}" if owned.detail else owned.code
        if owned.code.endswith(_IMPLEMENTATION_MISSING):
            return _failed(finding)
        return GuardResult.INDETERMINATE, (finding,)
    if inputs.implementation_evidence_present is not True:
        return _failed(f"Transition {edge.source} -> {edge.target} requires implementation evidence or force with reason")
    return _PASSED


def review_approved(inputs: GuardInputs) -> BuiltinVerdict:
    """A recorded approval, with no independence check (spec C-007).

    On a move out of a state the entry's ``review_states`` lists, the review result itself is
    judged; elsewhere the reviewer, the verdict and its reference (packs ``review-approved``).
    """
    context = _predicate_context(inputs)
    if inputs.edge.source in inputs.config.get("review_states", ()):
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


#: The event a transition authored without one is taken on (guard/1 ``definition.event``, the default applied).
NEXT_EVENT = "next"


def _window(history: Sequence[RecordedAct], since: Iterable[str]) -> Sequence[RecordedAct]:
    """The transitions after the last one taken on a ``since`` event; the whole history when there is none."""
    restarting = frozenset(since)
    start = 0
    for index, act in enumerate(history):
        if act.event is not None and act.event in restarting:
            start = index + 1
    return history[start:]


def _separated(reviewer: ActorDimensions, implementer: ActorDimensions, separation: Sequence[Sequence[str]]) -> bool:
    """Every clause holds: at least one of its dimensions is recorded on both actors with different values."""

    def differs(dimension: str) -> bool:
        mine, theirs = reviewer.value(dimension), implementer.value(dimension)
        return mine is not None and theirs is not None and mine != theirs

    return all(any(differs(dimension) for dimension in clause) for clause in separation)


def _describe(actor: ActorDimensions) -> str:
    recorded = ", ".join(f"{dimension} {value!r}" for dimension in ("role", "profile", "tool") if (value := actor.value(dimension)) is not None)
    return f"({recorded or 'nothing recorded'})"


def review_independent(inputs: GuardInputs) -> BuiltinVerdict:
    """Every reviewer is separated from every implementer under the config's rule (packs contract 0.1.0-rc.8).

    The window is the Work Package's recorded transitions with the move being decided counted
    last, starting after the last transition taken on a ``since_events`` event. Reviewers are the
    actors of its transitions taken on a ``reviewer_events`` event, implementers those of an
    ``implementer_events`` event. Indeterminate when the history was not read, or the window
    has no reviewer or no implementer.
    """
    config = inputs.config
    if inputs.history is None:
        return GuardResult.INDETERMINATE, ("The work package's recorded transitions were not read for this move",)
    guarded = RecordedAct(event=inputs.edge.event or NEXT_EVENT, actor=inputs.actor_dimensions or ActorDimensions())
    window = _window((*inputs.history, guarded), config.get("since_events", ()))
    reviewer_events = frozenset(config.get("reviewer_events", ()))
    implementer_events = frozenset(config.get("implementer_events", ()))
    reviewers = list(dict.fromkeys(act.actor for act in window if act.event in reviewer_events))
    implementers = list(dict.fromkeys(act.actor for act in window if act.event in implementer_events))
    if not reviewers or not implementers:
        missing = "reviewer" if not reviewers else "implementer"
        return GuardResult.INDETERMINATE, (f"No {missing} is recorded in the work package's history since it last restarted",)
    separation = config.get("separation", ())
    for reviewer in reviewers:
        for implementer in implementers:
            if not _separated(reviewer, implementer, separation):
                return _failed(
                    f"The reviewer {_describe(reviewer)} is not separated from the implementer {_describe(implementer)}: "
                    f"for each of {_clauses(separation)}, at least one must be recorded on both and differ"
                )
    return _PASSED


def _clauses(separation: Sequence[Sequence[str]]) -> str:
    return " and ".join("(" + " or ".join(clause) + ")" for clause in separation)


#: The builtins Core evaluates, by name: exactly ``lifecycle_definition.BUILTIN_GUARDS``.
BUILTINS: Mapping[str, Builtin] = MappingProxyType(
    {
        "transition-context-complete": transition_context_complete,
        "dependency-ready": dependency_ready,
        "implementation-ready": implementation_ready,
        "review-approved": review_approved,
        "review-independent": review_independent,
        "review-ref": review_ref,
        "spec-kitty-pre-review": spec_kitty_pre_review,
    }
)


__all__ = ["BUILTINS", "GuardResult"]
