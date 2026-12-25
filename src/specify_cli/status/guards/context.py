"""What a guard is evaluated against: the move being attempted and the facts the caller already holds.

:class:`GuardInputs` is built by the caller from what it has when it attempts a move:
for a Work Package move, what ``status.transition_pipeline.prepare_transition``
already holds (its ``GuardContext`` inputs, the dependency readiness and, for the
move to review, the pre-review gate's verdict); for a step transition, the edge and
the actor. A guard reads only these values. It reads no git, no file and no event
log, and it writes nothing.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from pathlib import Path

    from specify_cli.core.dependency_graph import DependencyReadiness
    from specify_cli.status.models import DoneEvidence, ReviewResult


@dataclass(frozen=True)
class TransitionEdge:
    """The move being attempted: from ``source`` to ``target``, taken on ``event`` (``None`` for ``next``).

    For a Work Package move these are lifecycle state ids; for a step transition, step ids.
    """

    source: str
    target: str
    event: str | None = None


@dataclass(frozen=True)
class GuardInputs:
    """The facts a guard is evaluated against, as the caller supplies them.

    A value the caller does not hold stays ``None``; each builtin says what it does then.
    ``dependency_readiness`` ``None`` passes (the fail-open of today's dependency gate),
    and ``pre_review_verdict`` ``None`` (the gate produced no verdict, for example because
    it was skipped) is indeterminate.
    """

    edge: TransitionEdge
    actor: str | None = None
    #: The Work Package moved and its standing; ``None`` on a step transition.
    wp_id: str | None = None
    standing: str | None = None
    workspace_context: str | None = None
    reason: str | None = None
    review_ref: str | None = None
    evidence: DoneEvidence | None = None
    review_result: ReviewResult | None = None
    subtasks_complete: bool | None = None
    implementation_evidence_present: bool | None = None
    dependency_readiness: DependencyReadiness | None = None
    #: The pre-review gate's verdict on this move: ``True`` when it lets the move proceed,
    #: ``False`` when it stops it, ``None`` when it produced none.
    pre_review_verdict: bool | None = None
    repo_root: Path | None = None
    mission_type: str | None = None
    step: str | None = None


__all__ = ["GuardInputs", "TransitionEdge"]


#: Where ``move-task`` records the pre-review gate's result on the move to review (``policy_metadata``).
PRE_REVIEW_GATE_RECORD = "pre_review_gate"
#: The gate's outcome when it did not run (no gate declared, or an operator escape hatch): no verdict.
_PRE_REVIEW_SKIPPED = "skipped"


def pre_review_verdict(policy_metadata: Mapping[str, Any] | None) -> bool | None:
    """The pre-review gate's verdict on a move, read from the record the gate put on it.

    ``None`` when the gate left no record (it did not run on this move: ``agent status
    emit``, ``orchestrator-api``) or recorded a skip. Otherwise ``False`` when it stopped
    the move (blocked it, or refused it and ``--force`` passed it) and ``True`` when it
    let it through. The move only reaches the pipeline once the gate has let it
    through or ``--force`` passed it, so the record is the gate's own decision.
    """
    record = (policy_metadata or {}).get(PRE_REVIEW_GATE_RECORD)
    if not isinstance(record, Mapping) or record.get("outcome") == _PRE_REVIEW_SKIPPED:
        return None
    stopped = bool(record.get("blocked")) or bool(record.get("force_bypassed")) or record.get("transition_applied") is False
    return not stopped
