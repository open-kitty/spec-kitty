"""An operator's decision about a work package, recorded as an authorised annotation.

An operator who decides something about a work package moves nothing: the work package keeps the state
its lifecycle gave it. The act is an ``InnerStateChanged`` annotation in the Mission's ledger:

* ``delta.note``: the operator's reason;
* ``policy_metadata``: the act's own marker, and ``lane_head``, the head of the work package's branch
  when the act was recorded (left out when it has none);
* ``authority``: ``{kind: operator, basis}`` (:mod:`specify_cli.core.authority`). Until a project's
  Charter activation names an authority source Core can ask, ``basis`` is ``asserted``: anyone who can
  run the command and gives a reason can record the act. A source that answers that the actor does not
  hold the authority refuses it (``AUTHORITY_NOT_HELD``) and nothing is written.

The acts are read back with :mod:`specify_cli.status.operator_acts`. A later move of the work package ends
an attestation: it was about the work package as it stood. Nothing but the operator's opposite act ends a
**discontinuation** (:func:`record_discontinuation`): the work package keeps its last authored state, its work
is not handed out and is refused at ``consolidate`` while it is live on a branch, and its moves are refused.

The **whole Mission** is cancelled (:func:`cancel_mission`) with a ``MissionCancelled`` row, which has no member
for the authority the act was made under. No work package moves; every status move, start, acceptance and
consolidation of the Mission is refused until an operator re-opens it.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path

from specify_cli.core import authority
from specify_cli.core.errors import StructuredError
from specify_cli.status import (
    DISCONTINUED_KEY,
    LANE_HEAD_KEY,
    OPERATOR,
    InnerStateChanged,
    Standing,
    WPInnerStateDelta,
    actor_identity_str,
    cancelled_mission_refusal,
    emit_mission_cancelled,
    feature_status_lock,
    is_discontinued,
    is_mission_merged,
    materialize_snapshot,
    mission_lock_key,
    read_lane_head,
    recorded_standing,
    unfinished_wp_ids,
)

__all__ = ["DiscontinuationRefused", "MissionCancellationRefused", "authorise", "cancel_mission", "record_discontinuation", "record_operator_act"]


class DiscontinuationRefused(StructuredError):
    """A discontinuation, or its reversal, that says nothing about the work package as it stands. Nothing is recorded."""

    error_code = "DISCONTINUATION_REFUSED"


class MissionCancellationRefused(StructuredError):
    """A cancellation that says nothing about the Mission as it stands. Nothing is recorded."""

    error_code = "MISSION_CANCELLATION_REFUSED"


def authorise(acts: Iterable[str], actor: authority.Actor, repo_root: Path) -> tuple[authority.AuthorityDecision, ...]:
    """The decision each of *acts* (named in words) is made under, all decided before any is recorded.

    Raises :class:`~specify_cli.core.authority.AuthorityNotHeld` when the project's authority source refuses one.
    """
    decisions: tuple[authority.AuthorityDecision, ...] = authority.decide_all(
        [authority.AuthorityRequirement(OPERATOR, "act", act) for act in acts], actor, repo_root
    )
    return decisions


def record_operator_act(
    *,
    repo_root: Path,
    feature_dir: Path,
    mission_slug: str,
    wp_id: str,
    reason: str,
    marker: Mapping[str, object],
    decision: authority.AuthorityDecision,
) -> InnerStateChanged:
    """Record one act about *wp_id* under *decision* (see the module docstring); returns the recorded annotation."""
    from specify_cli.coordination.status_transition import emit_inner_state_changed_transactional

    head = read_lane_head(repo_root=repo_root, mission_slug=mission_slug, wp_id=wp_id).sha
    act: InnerStateChanged = emit_inner_state_changed_transactional(
        feature_dir,
        wp_id,
        WPInnerStateDelta(note=reason.strip()),
        actor=decision.actor if isinstance(decision.actor, str) else dict(decision.actor),
        mission_slug=mission_slug,
        repo_root=repo_root,
        policy_metadata={**marker, **({LANE_HEAD_KEY: head} if head else {})},
        authority_record=decision.record,
    )
    authority.settle_step([decision])
    return act


def record_discontinuation(
    *, repo_root: Path, feature_dir: Path, mission_slug: str, wp_id: str, reason: str, actor: authority.Actor, resume: bool = False
) -> authority.AuthorityDecision:
    """Record that an operator discontinued *wp_id*, or with *resume* that its work goes on; returns the authority it was made under.

    Raises :class:`DiscontinuationRefused` for a missing reason, an unknown work package, one whose work
    already landed, and one that already stands as asked.
    """
    refusal = _discontinuation_refusal(materialize_snapshot(feature_dir).work_packages.get(wp_id), wp_id, reason, resume=resume)
    if refusal is not None:
        raise DiscontinuationRefused(refusal)
    (decision,) = authorise([f"{'resuming' if resume else 'discontinuing'} {wp_id}"], actor, repo_root)
    record_operator_act(
        repo_root=repo_root,
        feature_dir=feature_dir,
        mission_slug=mission_slug,
        wp_id=wp_id,
        reason=reason,
        marker={DISCONTINUED_KEY: not resume},
        decision=decision,
    )
    return decision


def _discontinuation_refusal(row: Mapping[str, object] | None, wp_id: str, reason: str, *, resume: bool) -> str | None:
    if not reason.strip():
        return "Give the reason with --reason."
    if row is None:
        return f"{wp_id} is not a work package of this Mission's ledger."
    if resume:
        return None if is_discontinued(row) else f"{wp_id} is not discontinued."
    if is_discontinued(row):
        return f"{wp_id} is already discontinued."
    if recorded_standing(row) is Standing.LANDED:
        return f"{wp_id}'s work has landed. Discontinuing it would not take the work back: revert the change instead."
    return None


def cancel_mission(*, repo_root: Path, feature_dir: Path, reason: str, actor: authority.Actor) -> tuple[str, authority.AuthorityDecision]:
    """Record that an operator cancelled the Mission; the row's ``event_id`` and the authority it was made under.

    Cancelling an undertaking always takes the operator's authority, whatever its recorded definition says
    (Charter ADR-0097, decision 6). The Mission's status lock is held, so no move is recorded between the
    check and the row. Raises :class:`MissionCancellationRefused` for a missing reason, a Mission that
    landed, and one already cancelled.
    """
    if not reason.strip():
        raise MissionCancellationRefused("Give the reason with --reason.")
    with feature_status_lock(repo_root, mission_lock_key(feature_dir, repo_root=repo_root)):
        if is_mission_merged(feature_dir):
            raise MissionCancellationRefused(f"{feature_dir.name} has landed. Cancelling it would not take the work back: revert the change instead.")
        if cancelled_mission_refusal(feature_dir) is not None:
            raise MissionCancellationRefused(f"{feature_dir.name} is already cancelled.")
        (decision,) = authorise([f"cancelling Mission {feature_dir.name}"], actor, repo_root)
        event_id: str = emit_mission_cancelled(
            feature_dir,
            repo_root,
            reason=reason.strip(),
            cancelled_by=actor_identity_str(decision.actor if isinstance(decision.actor, str) else dict(decision.actor)),
            unfinished_wp_ids=unfinished_wp_ids(materialize_snapshot(feature_dir).work_packages),
        )
    authority.settle_step([decision])
    return event_id, decision
