"""Whether a review can end in an approval, asked of the recorded lifecycle's own guard before it starts (#8770).

The ``review-independent`` guard on an approving move judges every reviewer since the work was
last sent back, a review claim included. So a claim it can never let through blocks every later
approval, and no takeover clears it. Nothing here compares identities, and nothing is refused
where an approving move does not name the guard.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from typing import TYPE_CHECKING

from specify_cli.status.guards.context import ActorDimensions, GuardInputs, RecordedAct, TransitionEdge
from specify_cli.status.models import StatusEvent, actor_compact_identity, actor_identities_independent
from specify_cli.status.transitions import recorded_acts

if TYPE_CHECKING:
    from runtime.next.lifecycle_definition import MissionWork

#: A review whose claimant the approving move's ``review-independent`` guard could never let through.
REVIEW_CLAIM_NOT_SEPARATED = "REVIEW_CLAIM_NOT_SEPARATED"


def review_claim_refusal(work: MissionWork, events: Sequence[StatusEvent], state: str, actor: object, *, wp_id: str, mission_slug: str) -> str | None:
    """Why *actor* may not start or join the review of the work package in *state*, with the way forward; else ``None``.

    A review not started is judged by *actor*. A review under way is judged by who holds it, and then
    by *actor* when that is provably someone else, who would record a verdict of its own (#8791).
    """
    held = next((event for event in reversed(events) if str(event.to_lane) == state), None) if state in work.held_states() else None
    reviewer = ActorDimensions.of(held.actor if held is not None else actor)
    finding = _approval_finding(work, events, state, reviewer)
    if finding is None:
        return None if held is None else _joining_refusal(work, events, state, held, actor, wp_id)
    asking = actor_compact_identity(actor) or "<tool>::<profile>"
    review = f"spec-kitty agent action review {wp_id} --mission {mission_slug} --agent <tool>::<profile>"
    if held is not None:
        problem = f"nobody can approve {wp_id} in this review, held by {actor_compact_identity(held.actor) or 'an unnamed reviewer'}"
    else:
        problem = _cannot_review(asking, wp_id)
    lead = f"{REVIEW_CLAIM_NOT_SEPARATED}: {problem}: {finding}. Nothing was recorded.\n"
    if held is None and _approval_finding(work, events, state, replace(reviewer, profile="<another profile>")) is None:
        return f"{lead}A profile or tool that implemented none of it must claim this review; a second implementer cannot either: {review}"
    return lead + _send_back_hint(work, state, asking, wp_id, mission_slug)


def _joining_refusal(work: MissionWork, events: Sequence[StatusEvent], state: str, held: StatusEvent, actor: object, wp_id: str) -> str | None:
    """Why *actor*, provably someone else than who holds the review, could not approve it either; else ``None``."""
    holder, asking = actor_compact_identity(held.actor), actor_compact_identity(actor)
    if asking is None or not actor_identities_independent(holder, asking):
        return None
    finding = _approval_finding(work, events, state, ActorDimensions.of(actor))
    if finding is None:
        return None
    return f"{REVIEW_CLAIM_NOT_SEPARATED}: {_cannot_review(asking, wp_id)}: {finding}. Nothing was recorded.\n{holder} holds this review and can decide it."


def _cannot_review(asking: str, wp_id: str) -> str:
    return f"{asking} cannot review {wp_id}, because it could not approve it"


def _send_back_hint(work: MissionWork, state: str, asking: str, wp_id: str, mission_slug: str) -> str:
    """How the work gets a review that can pass: claimed again under a named profile, then reviewed by another."""
    hint = (
        "Send the work back, so that its implementation is claimed again under a named profile. "
        "Then a profile or tool that implemented none of it can claim the review."
    )
    step, back = work.activity(state), work.verdict_moves(state)[1]
    if step is None or back is None:
        return hint
    move = f"spec-kitty agent tasks move-task {wp_id} --mission {mission_slug} --agent {asking} --to"
    # --force: the work may be assigned to another tool, whose move `move-task` otherwise refuses as an agent mismatch.
    commands = [
        *(f"{move} {hop}" for hop in step.start_path(state)),
        f'{move} {back} --review-feedback-file <reason-file> --force --note "Start the review again"',
        f"spec-kitty agent action implement {wp_id} --mission {mission_slug} --agent <tool>::<implementer-profile>",
    ]
    return "\n".join(
        [hint, *(f"  {command}" for command in commands), "Say why in <reason-file>. The work is kept; mark its subtasks done again before you hand it in."]
    )


def _approval_finding(work: MissionWork, events: Sequence[StatusEvent], state: str, reviewer: ActorDimensions) -> str | None:
    """Why the guard fails every approving move by *reviewer*, a review not started yet judged as started by it; else ``None``.

    Only a failure counts: a guard that cannot be evaluated says nothing about who reviews.
    """
    from runtime.next.lifecycle_definition import REVIEW_INDEPENDENT  # noqa: PLC0415 -- the runtime package loads this one
    from specify_cli.status.guards import GuardResult, evaluate  # noqa: PLC0415 -- evaluation imports the runtime package
    from specify_cli.status.guards.evaluation import DEFAULT_EVENT  # noqa: PLC0415

    lifecycle, step = work.lifecycle, work.activity(state)
    if lifecycle is None or step is None:
        return None
    path = (state, *step.start_path(state))
    started = (RecordedAct(lifecycle.edges[hop].event or DEFAULT_EVENT, reviewer) for hop in zip(path, path[1:], strict=False))
    history = (*recorded_acts(lifecycle, events), *started)
    found: str | None = None
    for source, target in lifecycle.edges_from(path[-1]):
        if not work.approves(source, target):
            continue
        edge = lifecycle.edges[(source, target)]
        inputs = GuardInputs(edge=TransitionEdge(source, target, edge.event), history=history, actor_dimensions=reviewer)
        guards = [entry for entry in edge.guards if lifecycle.guards[entry.ref].builtin == REVIEW_INDEPENDENT]
        outcomes = (evaluate(entry, lifecycle.guards[entry.ref], inputs) for entry in guards)
        failed = next((outcome for outcome in outcomes if outcome.blocking and outcome.result is GuardResult.FAIL), None)
        if failed is None:
            return None
        found = found or failed.describe()
    return found


__all__ = ["REVIEW_CLAIM_NOT_SEPARATED", "review_claim_refusal"]
