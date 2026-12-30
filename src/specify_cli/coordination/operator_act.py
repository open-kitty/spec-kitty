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

A later move of the work package ends the act (:func:`standing_acts`): it was about the work package as
it stood.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

from specify_cli.core import authority
from specify_cli.status import (
    LANE_HEAD_KEY,
    InnerStateChanged,
    StatusEvent,
    WPInnerStateDelta,
    is_migration_event,
    read_lane_head,
)

__all__ = ["OPERATOR", "authorise", "record_operator_act", "standing_acts"]

#: The kind of authority an operator's act is made under.
OPERATOR = "operator"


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


def standing_acts(events: Sequence[StatusEvent], annotations: Sequence[InnerStateChanged], key: str, value: object) -> dict[str, InnerStateChanged]:
    """Each work package's newest act marked ``policy_metadata[key] == value`` that no later move ended.

    A migration-written row is no move of the work package (FR-011). An annotation that records no
    authority is not an operator's act and is not returned.
    """
    moved: dict[str, str] = {}
    for event in events:
        if not is_migration_event(event):
            moved[event.wp_id] = max(event.event_id, moved.get(event.wp_id, ""))
    acts: dict[str, InnerStateChanged] = {}
    for annotation in annotations:
        marked = (annotation.policy_metadata or {}).get(key) == value and (annotation.authority or {}).get("kind") == OPERATOR
        if marked and annotation.event_id > moved.get(annotation.wp_id, ""):
            acts[annotation.wp_id] = annotation
    return acts
