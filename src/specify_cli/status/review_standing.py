"""Whether an actor could approve a work package in the review it is in, asked of the recorded lifecycle's own guard (#8770).

The approving moves of the Mission's recorded lifecycle may name the ``review-independent``
guard. It judges every reviewer since the work last restarted, a review claim included, so a
claim by the implementer settles the review: nobody can approve it afterwards, whoever reviews.
:func:`judge_review` asks the guard ahead of the approval, with the acts that would then be on
record. It compares no identities itself, and finds nothing where no approving move names the guard.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from specify_cli.status.guards.context import ActorDimensions, GuardInputs, RecordedAct, TransitionEdge
from specify_cli.status.models import StatusEvent
from specify_cli.status.transitions import recorded_acts

if TYPE_CHECKING:
    from runtime.next.lifecycle_definition import MissionWork

#: A review claim the approving move's ``review-independent`` guard could never let through.
REVIEW_CLAIM_NOT_SEPARATED = "REVIEW_CLAIM_NOT_SEPARATED"

#: Stand-ins for a reviewer nobody recorded yet: they differ from every recorded profile and tool.
_ANOTHER_PROFILE = "<another profile>"
_ANOTHER_TOOL = "<another tool>"


@dataclass(frozen=True)
class ReviewStanding:
    """What the guard says about an approval by one actor, and by others.

    ``finding`` is the guard's refusal of the actor, or ``None``. ``another_profile`` and
    ``anyone`` say whether the guard would admit the same tool under another profile, and
    any other reviewer at all. ``restart`` is the state the lifecycle takes the work package to when its review must
    start again; it is looked up only when nobody can approve, and ``None`` when no move does.
    """

    finding: str | None = None
    another_profile: bool = True
    anyone: bool = True
    restart: str | None = None


def judge_review(work: MissionWork, events: Sequence[StatusEvent], state: str, actor: object) -> ReviewStanding:
    """Judge an approval by *actor* of the work package standing in *state*, whose moves are *events*.

    A review not started yet is judged as if *actor* had started it.
    """
    lifecycle = work.lifecycle
    step = work.activity(state)
    if lifecycle is None or step is None:
        return ReviewStanding()
    path = step.start_path(state)
    held = path[-1] if path else state
    if not _guarded_approvals(work, held):
        return ReviewStanding()
    acts = recorded_acts(lifecycle, events)
    claimant = ActorDimensions.of(actor)

    def finding(reviewer: ActorDimensions, *before: RecordedAct) -> str | None:
        hops = zip((state, *path), path, strict=False)
        started = tuple(RecordedAct(_event(work, source, target), reviewer) for source, target in hops)
        return _finding(work, held, (*acts, *before, *started), reviewer)

    refused = finding(claimant)
    if refused is None:
        return ReviewStanding()
    stranger = replace(claimant, profile=_ANOTHER_PROFILE, tool=_ANOTHER_TOOL)
    if finding(stranger) is None:
        return ReviewStanding(refused, another_profile=finding(replace(claimant, profile=_ANOTHER_PROFILE)) is None)
    back = work.verdict_moves(held)[1]
    exits = [target for _source, target in lifecycle.edges_from(held)]
    restart = next(
        (target for target in sorted(exits, key=lambda exit_: exit_ != back) if finding(stranger, RecordedAct(_event(work, held, target), stranger)) is None),
        None,
    )
    return ReviewStanding(refused, another_profile=False, anyone=False, restart=restart)


def _guarded_approvals(work: MissionWork, held: str) -> list[str]:
    """Where the approving moves out of *held* lead, when every one of them names the guard; else nothing to ask."""
    from runtime.next.lifecycle_definition import REVIEW_INDEPENDENT  # noqa: PLC0415 -- the runtime package loads this one

    lifecycle = work.lifecycle
    if lifecycle is None:
        return []
    approvals = [target for _source, target in lifecycle.edges_from(held) if work.approves(held, target)]
    return approvals if all(lifecycle.guarded_by(held, target, REVIEW_INDEPENDENT) for target in approvals) else []


def _event(work: MissionWork, source: str, target: str) -> str | None:
    """The event the lifecycle takes ``source -> target`` on, the default applied."""
    from specify_cli.status.guards.evaluation import DEFAULT_EVENT  # noqa: PLC0415 -- evaluation imports the runtime package

    edge = work.lifecycle.edges.get((source, target)) if work.lifecycle is not None else None
    return None if edge is None else (edge.event or DEFAULT_EVENT)


def _finding(work: MissionWork, held: str, history: tuple[RecordedAct, ...], reviewer: ActorDimensions) -> str | None:
    """Why the guard fails every approving move out of *held*, or ``None`` when it fails not all of them.

    Only a failure counts. A guard that cannot be evaluated (no implementer on record) says
    nothing about who reviews, and is left to the approving move.
    """
    from runtime.next.lifecycle_definition import REVIEW_INDEPENDENT  # noqa: PLC0415 -- the runtime package loads this one
    from specify_cli.status.guards import GuardResult, evaluate  # noqa: PLC0415 -- evaluation imports the runtime package

    lifecycle = work.lifecycle
    if lifecycle is None:
        return None
    found: str | None = None
    for target in _guarded_approvals(work, held):
        edge = lifecycle.edges[(held, target)]
        inputs = GuardInputs(edge=TransitionEdge(held, target, edge.event), history=history, actor_dimensions=reviewer)
        guards = [entry for entry in edge.guards if lifecycle.guards[entry.ref].builtin == REVIEW_INDEPENDENT]
        outcomes = [evaluate(entry, lifecycle.guards[entry.ref], inputs) for entry in guards]
        failed = next((outcome for outcome in outcomes if outcome.blocking and outcome.result is GuardResult.FAIL), None)
        if failed is None:
            return None
        found = found or failed.describe()
    return found


__all__ = ["REVIEW_CLAIM_NOT_SEPARATED", "ReviewStanding", "judge_review"]
