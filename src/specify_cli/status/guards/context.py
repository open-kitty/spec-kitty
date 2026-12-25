"""What a guard is evaluated against: the move being attempted and the facts the caller already holds.

:class:`GuardInputs` is built by the caller from what it has when it attempts a move:
for a Work Package move, what ``status.transition_pipeline.prepare_transition``
already holds (its ``GuardContext`` inputs, the dependency readiness and, for the
move to review, the pre-review gate's verdict); for a step transition, the edge and
the actor. A built-in guard reads only these values. It reads no git, no file and no
event log, and it writes nothing.

An asset guard is run before the move is decided (``evaluation.run_asset_guard_on``,
outside any lock); the move then reads its verdict from :attr:`GuardInputs.asset_verdicts`.
What it is run with comes from the generic execution facts here
(:meth:`GuardInputs.parameters`: ``repository_root``, ``mission_directory``,
``work_package_id``, ``workspace``; a fact the caller lacks is left out, and no key is
specific to a Mission Type, C-004) and from the Mission's recorded copy
(:attr:`GuardInputs.definition`: its assets and its execution grant).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from pathlib import Path

    from runtime.next.mission_definition import MissionDefinition
    from specify_cli.core.dependency_graph import DependencyReadiness
    from specify_cli.status.guards.evaluation import AssetVerdict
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
    and ``pre_review_verdict`` ``None`` (the gate found neither new failures nor a clean
    run, for example because it was skipped) is indeterminate.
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
    #: What the pre-review gate found on this move (:func:`pre_review_verdict`): ``False``
    #: when its run found new failures, ``True`` when it found none, ``None`` otherwise.
    pre_review_verdict: bool | None = None
    #: The repository root (the guard/1 parameter ``repository_root``).
    repo_root: Path | None = None
    mission_type: str | None = None
    step: str | None = None
    #: The Mission's PRIMARY planning directory, the one its recorded definition is read from.
    mission_directory: Path | None = None
    #: The Work Package's resolved workspace, when one exists.
    workspace: Path | None = None
    #: The Mission's recorded copy of its definition: the assets an asset guard runs and the execution grant.
    definition: MissionDefinition | None = None
    #: The asset guards of this edge, run before the move was decided, by guard id; ``None`` when none was run.
    asset_verdicts: Mapping[str, AssetVerdict] | None = None

    def parameters(self) -> dict[str, str]:
        """The guard/1 ``parameters``: Core's generic execution facts this caller holds, as strings."""
        facts = {
            "repository_root": self.repo_root,
            "mission_directory": self.mission_directory,
            "work_package_id": self.wp_id,
            "workspace": self.workspace,
        }
        return {key: str(value) for key, value in facts.items() if value is not None and str(value)}


__all__ = ["GuardInputs", "TransitionEdge"]


#: Where ``move-task`` records the pre-review gate's result on the move to review (``policy_metadata``).
PRE_REVIEW_GATE_RECORD = "pre_review_gate"
#: The gate's findings that decide the guard (``review.pre_review_gate.GateOutcome`` values):
#: a run that found new failures against the baseline, and a run that found none.
_PRE_REVIEW_FOUND_NEW_FAILURES = "new_failures"
_PRE_REVIEW_FOUND_NO_NEW_FAILURES = "no_new_failures"


def pre_review_verdict(policy_metadata: Mapping[str, Any] | None) -> bool | None:
    """What the pre-review gate found on a move, read from the record ``move-task`` put on it.

    The guard reads the gate's finding (the record's ``outcome``), not what the gate did
    with it: ``False`` when the gate's run found new failures against the baseline,
    whether or not the repository opted into blocking on them
    (``review.fail_on_pre_review_regression``) and whether or not ``--force`` passed a
    block; ``True`` when its run found none. Every other record is ``None``
    (indeterminate, decided by the guard's ``on_indeterminate``): no record (the gate did
    not judge the move: ``agent status emit``, ``orchestrator-api``), a skip (an
    undeclared gate, or the operator's escape hatch, which records ``no_coverage`` with
    the reason ``gate skipped — ...``), no coverage, an unverified baseline, a source
    mismatch, an oversized scope, a forced-past foreign tree.
    """
    record = (policy_metadata or {}).get(PRE_REVIEW_GATE_RECORD)
    if not isinstance(record, Mapping):
        return None
    outcome = record.get("outcome")
    if outcome == _PRE_REVIEW_FOUND_NEW_FAILURES:
        return False
    if outcome == _PRE_REVIEW_FOUND_NO_NEW_FAILURES:
        return True
    return None
