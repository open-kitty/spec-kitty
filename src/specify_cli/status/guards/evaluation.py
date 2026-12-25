"""Evaluating a guard a transition names, and deciding a move from the outcomes.

:func:`evaluate` runs one guard entry against :class:`GuardInputs` and returns a
:class:`GuardOutcome`. It is pure and records nothing: recording outcomes, where a
caller does, is the caller's. Only builtins are evaluated; Core runs no asset guard
in this slice (spec C-006), and the loader has already refused a definition that
names one.

:func:`decide` applies each entry's ``blocking`` flag and each guard's
``on_indeterminate`` to the outcomes of one move: a blocking guard that fails, or
that is indeterminate when its definition does not say ``pass``, refuses the move.
An absent ``on_indeterminate`` blocks.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from specify_cli.status.guards.builtins import BUILTINS, GuardResult
from specify_cli.status.guards.context import GuardInputs

if TYPE_CHECKING:
    from runtime.next.lifecycle_definition import GuardDefinition, GuardEntry

#: The ``on_indeterminate`` value under which an indeterminate result lets the move proceed.
INDETERMINATE_PASSES = "pass"


@dataclass(frozen=True)
class GuardOutcome:
    """One guard's verdict on a move, with the terms :func:`decide` judges it under.

    ``findings`` explain a failure or an indeterminate result (empty on a pass).
    ``blocking`` is the entry's; ``on_indeterminate`` is the guard definition's
    (``None`` when it declares none, which blocks).
    """

    guard: str
    result: GuardResult
    findings: tuple[str, ...] = ()
    blocking: bool = True
    on_indeterminate: str | None = None

    @property
    def counts_as_pass(self) -> bool:
        """True when the move may proceed as far as this guard is concerned, blocking or not."""
        if self.result is GuardResult.PASS:
            return True
        return self.result is GuardResult.INDETERMINATE and self.on_indeterminate == INDETERMINATE_PASSES


def evaluate(entry: GuardEntry, definition: GuardDefinition, inputs: GuardInputs) -> GuardOutcome:
    """Evaluate the guard *entry* names, implemented as *definition* says, against *inputs*.

    Raises ``GuardAssetUnsupportedError`` for a guard not implemented by a builtin
    (C-006) and ``GuardBuiltinUnknownError`` for a builtin this Core does not implement;
    a recorded definition that passed the loader carries neither.
    """
    # Imported here, not at module level: the ``specify_cli.status`` facade re-exports this
    # module (SR-2), and ``runtime.next.lifecycle_definition`` imports that facade while it loads.
    from runtime.next.lifecycle_definition import GuardAssetUnsupportedError, GuardBuiltinUnknownError

    if entry.ref != definition.id:
        raise ValueError(f"guard entry {entry.ref!r} is evaluated against the definition of {definition.id!r}")
    if not definition.implemented_by.startswith("builtin:"):
        raise GuardAssetUnsupportedError(f"guard {definition.id!r} is implemented by {definition.implemented_by!r}: this Core runs no asset guard")
    builtin = BUILTINS.get(definition.builtin)
    if builtin is None:
        raise GuardBuiltinUnknownError(f"guard {definition.id!r} is implemented by {definition.implemented_by!r}, which is not a builtin this Core implements")
    result, findings = builtin(inputs)
    return GuardOutcome(
        guard=entry.ref,
        result=result,
        findings=findings,
        blocking=entry.blocking,
        on_indeterminate=definition.on_indeterminate or None,
    )


def decide(outcomes: Iterable[GuardOutcome]) -> tuple[bool, tuple[GuardOutcome, ...]]:
    """Whether the move is allowed, and the outcomes that refuse it.

    A non-blocking guard never refuses the move, whatever its result.
    """
    refusals = tuple(outcome for outcome in outcomes if outcome.blocking and not outcome.counts_as_pass)
    return not refusals, refusals


__all__ = ["INDETERMINATE_PASSES", "GuardOutcome", "decide", "evaluate"]
