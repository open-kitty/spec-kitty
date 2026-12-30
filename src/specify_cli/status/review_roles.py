"""Pure latest-implementer projection for the move-task ownership guard.

Mission ``rework-is-not-an-override`` (#5196). The ownership guard compares the
slot occupant's *tool* with the requester's. After a review rejection the slot
holds the reviewer, so the implementer's ordinary rework resume (and the
reviewer's next claim) looked like an ownership conflict. The guard resolves
"who is the WP's latest implementer" from this projection instead of the slot.

This module is the single implementer-of-record authority: the ownership guard
and the consolidation hollow-review check both read it
(:func:`latest_implementer_event` is the one scan; :func:`latest_implementer_actor`
projects its actor). The reducer's ``implementer_of_record`` snapshot slot is
claim provenance (the ``planned -> claimed`` claimant), not an implementer
authority; do not read it to decide who implemented a WP. (#5340)

A migration seed (#6257) is never an implementing claim: its actor is a migration
identity, never a person, so a work package whose only implementing events are
seeds has no implementer authority and the guards fail closed.

Which moves are claims, submissions and verdicts is the Mission's recorded steps' to say
(``MissionWork``), never a state's name; the states named below are the foundation lifecycle's.

This is a pure leaf: it performs no I/O and reads only the events it is given
(precedent: :mod:`specify_cli.status.review_claim_predicate`). Contract:
``kitty-specs/rework-is-not-an-override-01M3MQV6/contracts/ownership-role-allowance.md``.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from specify_cli.status.actor import ActorRole
from specify_cli.status.models import (
    REVIEW_SEPARATIONS,
    ReviewSeparation,
    StatusEvent,
    actor_full_identity,
    actor_identities_independent,
    actor_identity_str,
    refine_actor_identity,
    review_separation,
)
from specify_cli.status.work_package_lifecycle import ActorClass, _actor_key, classify_actor, is_participant

if TYPE_CHECKING:
    from runtime.next.lifecycle_definition import MissionWork

__all__ = [
    "generic_implementation_claimants",
    "implementer_identities",
    "IMPLEMENTER_RESUBMISSION_ROLE",
    "implementer_claim_target",
    "implementer_release_target",
    "independent_of_implementers",
    "weakest_review_separation",
    "is_latest_implementer",
    "latest_implementer_actor",
    "latest_implementer_event",
    "latest_implementer_identity",
    "latest_review_claimant",
    "profileless_claim_warning",
    "profileless_identity_warning",
    "resubmitter_may_be_implementer",
    "settled_unstarted",
]

#: The actor role an ``in_review -> for_review`` re-submission records when the implementer
#: asserts it explicitly (``move-task --as-implementer``, #7712).
IMPLEMENTER_RESUBMISSION_ROLE: str = str(ActorRole.IMPLEMENTER)


def _is_reviewer_rework_verdict(event: StatusEvent, work: MissionWork) -> bool:
    """A reviewer rework verdict: leaves a review lane with a ``review_ref`` set.

    The retrospective signal reads another variant of "what counts as a reviewer verdict":
    ``review.rejection_signal.is_documented_review_rejection`` (#2267).

    A forced rewind that cites no review has no ``review_ref`` and is NOT a reviewer
    verdict: its actor *is* the implementer of record for the rework that follows. The
    ``force-override`` marker, which Core recorded there before #8739, means the same
    (#6955). Reading either as a reviewer verdict hides a forced
    ``approved -> in_progress`` reopen from this projection, and a later approval by the
    same actor looks like an independent review. The review-claim markers in the same sentinel set stay
    counted -- they are reviewer acts (``test_review_roles`` pins the legacy
    review-claim case).
    """
    from specify_cli.review.cycle import is_operator_rewind_sentinel

    if is_operator_rewind_sentinel(event.review_ref):
        return False
    return str(event.from_lane) in work.submitted_states() and bool(event.review_ref)


#: A claim by one of these may name an implementer. ``UNKNOWN`` stays in: a claim with no
#: identity is still a claim event, it just yields no identity to record.
_CLAIMING_CLASSES = frozenset({ActorClass.PARTICIPANT, ActorClass.UNKNOWN})
#: An unforced ``planned -> claimed`` by one of these opens a cycle whose implementer is not yet known.
_PLACEHOLDER_CLASSES = frozenset({ActorClass.PLACEHOLDER, ActorClass.UNKNOWN})


def _qualifies(event: StatusEvent, work: MissionWork) -> bool:
    """Whether ``event`` is an implementing claim by a real, non-generic actor.

    A placeholder, a migration seed (#6257) or a system write (#8006) never qualifies
    (:func:`~specify_cli.status.work_package_lifecycle.classify_actor`): none of them is
    governed work by an agent.
    """
    if str(event.to_lane) not in work.working_states():
        return False
    if _is_reviewer_rework_verdict(event, work):
        return False
    return classify_actor(event.actor) in _CLAIMING_CLASSES


def latest_implementer_event(events: Sequence[StatusEvent], wp_id: str, work: MissionWork) -> StatusEvent | None:
    """Return ``wp_id``'s latest qualifying implementing claim event, or ``None``.

    Scans newest-first (append order) for the first event into
    ``claimed``/``in_progress`` that is neither a reviewer rework verdict, nor
    made by a generic placeholder actor, nor a migration seed (#6257). Callers needing the full recorded
    identity (not the tool-scoped key) read it from the returned event.
    """
    for event in reversed(events):
        if event.wp_id == wp_id and _qualifies(event, work):
            return event
    return None


def settled_unstarted(events: Sequence[StatusEvent], wp_id: str, work: MissionWork) -> bool:
    """Whether ``wp_id`` was settled by a declared move before anyone took its work up, so that it has no implementer to name."""
    moves = [event for event in events if event.wp_id == wp_id]
    entered = {str(event.to_lane) for event in moves}
    settled = any(not event.force and str(event.from_lane) == work.initial and work.settles_unstarted(str(event.to_lane)) for event in moves)
    return settled and not entered & work.working_states()


def _submission_actor_ok(event: StatusEvent) -> bool:
    """A real, non-generic, non-seed, non-system actor: the only kind whose identity may refine the record."""
    return bool(is_participant(event.actor))


def _recorded_role(actor: object) -> str | None:
    """The role a structured actor recorded, or ``None``.

    Only a structured (dict) actor counts: ``move-task`` writes one, and a compact string's
    role segment is discarded by every writer (ruling 1), so an older log's fourth segment
    never asserts an implementer act retroactively (#7712).
    """
    if not isinstance(actor, dict):
        return None
    role = actor.get("role")
    return str(role).strip() or None if role else None


def resubmitter_may_be_implementer(review_claimant: str | None, resubmitter: str | None) -> bool:
    """Whether an ``--as-implementer`` re-submission may be the implementer's act, given the review claim (#7712).

    ``False`` when the review claim recorded a model or profile and *resubmitter* is not
    provably another identity (ruling 7): the reviewer handing its own review back must not
    complete the implementer's identity with its own. A bare or unknown review claimant
    proves nothing either way, so the explicit assertion stands.
    """
    if not _records_more_than_tool(review_claimant):
        return True
    independent: bool = actor_identities_independent(review_claimant, resubmitter)
    return independent


def _is_hand_in(event: StatusEvent, work: MissionWork) -> bool:
    """A move out of the claimed work into a state the claiming step hands it over in (the foundation's ``in_progress -> for_review``)."""
    return str(event.from_lane) in work.working_states() and str(event.to_lane) in work.hand_in_states()


def _is_implementer_submission(event: StatusEvent, work: MissionWork) -> bool:
    """A hand-over into ``for_review`` whose identity refines the implementer of record (#7159, #7712).

    Two hops qualify, each by a real, non-generic actor:

    * an unforced ``in_progress -> for_review`` submission (#7159); a forced one never does;
    * an ``in_review -> for_review`` re-submission whose actor is recorded with role
      ``implementer`` (#7712): the explicit act ``move-task --to for_review --as-implementer``.
      The hop's role is otherwise ``reviewer`` (``role_for_hop``): a reviewer handing a review
      back must never fill a bare claim with its own profile, which would make the real
      implementer look independent of it.
    """
    if _is_hand_in(event, work):
        return not event.force and _submission_actor_ok(event)
    if work.resubmits(str(event.from_lane), str(event.to_lane)):
        return _recorded_role(event.actor) == IMPLEMENTER_RESUBMISSION_ROLE and _submission_actor_ok(event)
    return False


def _first_submitter(event: StatusEvent, review_claimant: str | None, work: MissionWork) -> str | None:
    """The identity an unforced ``in_progress -> for_review`` by a real actor hands work in with, or ``None``.

    With no implementer of record that actor is the implementer (#7902). ``None`` for every
    other event, for the ``in_review -> for_review`` re-submission (with no record nothing
    shows its actor is not the reviewer), and when the submitter may be the review claimant:
    a reviewer handing its own review back in never becomes the implementer.
    """
    if not _is_hand_in(event, work) or event.force or not _submission_actor_ok(event):
        return None
    submitter: str | None = actor_full_identity(event.actor)
    if review_claimant is not None and not actor_identities_independent(review_claimant, submitter):
        return None
    return submitter


def _is_new_claim_cycle(event: StatusEvent, work: MissionWork) -> bool:
    """An unforced ``planned -> claimed``: the one explicit, recorded act that names a new implementer of record."""
    return not event.force and str(event.from_lane) == work.initial and str(event.to_lane) in work.claimed_states()


def _is_placeholder_new_cycle(event: StatusEvent, work: MissionWork) -> bool:
    """An unforced ``planned -> claimed`` by a placeholder actor: a new cycle whose implementer is not yet known."""
    return _is_new_claim_cycle(event, work) and classify_actor(event.actor) in _PLACEHOLDER_CLASSES


def _adds_nothing(record: str, identity: str) -> bool:
    """Whether *identity* is the record or a less specific spelling of it (not independent, refines nothing)."""
    return not actor_identities_independent(record, identity) and refine_actor_identity(record, identity) == record


def _is_review_claim(event: StatusEvent, work: MissionWork) -> bool:
    """A move into ``in_review``: its actor is the review claimant."""
    return str(event.to_lane) in work.held_states() and _submission_actor_ok(event)


def _records_more_than_tool(identity: str | None) -> bool:
    """Whether *identity* recorded a model or profile beside its tool."""
    if not identity:
        return False
    _tool, _, rest = identity.partition(":")
    return bool(rest.strip(":"))


def _review_claimant_may_be_record(record: str, review_claimant: str | None) -> bool:
    """Whether the cycle's review claimant, under a recorded model or profile, may be the implementer of record (#7712).

    A profiled review claimant not provably independent of the record (``claude::rev`` beside a
    bare ``claude`` claim) may hold the record itself: an ``--as-implementer`` re-submission that
    completed the record would then only make that claimant look independent of its own work,
    since the identity a re-submission declares is self-asserted. A bare review claimant
    proves nothing either way, so the explicit assertion stands for it.
    """
    return _records_more_than_tool(review_claimant) and not actor_identities_independent(record, review_claimant)


def _submission_may_refine(event: StatusEvent, submitter: str | None, others: Sequence[str], review_claimant: str | None, record: str, work: MissionWork) -> bool:
    """Whether a submission's identity may complete the implementer of record (#7712).

    Never when the submitter is not provably independent of an identity kept beside the record
    (whoever forced a rewind or took over must not fill the original claim with its own
    identity), nor, for an ``--as-implementer`` re-submission, when it may be the review claimant
    or the review claimant may be the implementer of record.
    """
    if any(not actor_identities_independent(other, submitter) for other in others):
        return False
    if work.resubmits(str(event.from_lane), str(event.to_lane)):
        if _review_claimant_may_be_record(record, review_claimant):
            return False
        return resubmitter_may_be_implementer(review_claimant, submitter)
    return True


def latest_review_claimant(events: Sequence[StatusEvent], wp_id: str, work: MissionWork) -> str | None:
    """Full identity of ``wp_id``'s latest review claim (a move into ``in_review``), or ``None``."""
    for event in reversed(events):
        if event.wp_id == wp_id and _is_review_claim(event, work):
            claimant: str | None = actor_full_identity(event.actor)
            return claimant
    return None


def implementer_identities(events: Sequence[StatusEvent], wp_id: str, work: MissionWork) -> tuple[str, ...]:
    """Every identity that implemented ``wp_id`` in its current claim cycle, implementer of record first (#7712).

    One forward pass over the work package's qualifying claims into ``claimed``/``in_progress``
    (:func:`_qualifies`) and its submissions into ``for_review`` (:func:`_is_implementer_submission`):

    * an unforced ``planned -> claimed`` claim starts a new cycle: its identity is the
      implementer of record and nobody else has implemented yet;
    * with no record yet, a claim is the record;
    * an unforced claim that agrees with the record (not provably independent of it, ruling 7),
      such as the claim's own ``claimed -> in_progress`` hop or a resume, refines it (fill only);
    * every other claim, forced or by another identity (a forced rewind, a takeover, an
      unblock), never changes the record: its identity is kept beside it as a further
      implementer, since whoever moved the work package into an implementing lane may have
      reworked it (#6955);
    * an unforced ``planned -> claimed`` by a placeholder actor starts a new cycle whose first
      unforced real claim names the implementer of record; until then the previous record stands;
    * a claim whose identity adds nothing to the record (the record itself, or a less specific
      spelling of it, such as the implementer's own forced pull-back) changes nothing;
    * with no record at all (every claim was a placeholder or a system write), an unforced
      ``in_progress -> for_review`` submission by a real actor is the record (#7902, #8006),
      unless the submitter may be the review claimant (a reviewer never becomes the implementer);
    * a submission refines the record (#7159), unless its submitter may be an identity kept
      beside the record or, for an ``--as-implementer`` re-submission, the review claimant, or
      the review claimant may itself be the implementer of record (not provably independent of it).

    An approval must be independent of every identity returned
    (:func:`independent_of_implementers`). Empty when no qualifying claim and no such submission exists.
    """
    record: str | None = None
    others: list[str] = []
    review_claimant: str | None = None
    cycle_pending = False
    for event in events:
        if event.wp_id != wp_id:
            continue
        if _is_placeholder_new_cycle(event, work):
            # The previous record stands until a real actor claims (#7712): emptying the set
            # would leave move-task with no implementer and accept with nobody to be independent of.
            cycle_pending = True
        elif _qualifies(event, work):
            identity = actor_full_identity(event.actor)
            if identity is None:
                continue
            if record is None or _is_new_claim_cycle(event, work) or (cycle_pending and not event.force):
                record, others, cycle_pending = identity, [], False
            elif _adds_nothing(record, identity):
                continue  # the recorded implementer moving its own work back: nothing new
            elif not event.force and not actor_identities_independent(record, identity):
                record = refine_actor_identity(record, identity)
            elif identity not in others:
                others.append(identity)
        elif _is_review_claim(event, work):
            review_claimant = actor_full_identity(event.actor)
        elif record is not None and _is_implementer_submission(event, work):
            submitter = actor_full_identity(event.actor)
            if _submission_may_refine(event, submitter, others, review_claimant, record, work):
                record = refine_actor_identity(record, submitter)
        elif record is None:
            # No claim named an implementer (a placeholder ``user`` claim, #7902, or a
            # system claim such as crash recovery, #8006): whoever submits the work is it.
            record = _first_submitter(event, review_claimant, work)
            cycle_pending = cycle_pending and record is None
    if record is None:
        return ()
    return (record, *(other for other in others if other != record))


def latest_implementer_identity(events: Sequence[StatusEvent], wp_id: str, work: MissionWork) -> str | None:
    """Full ``tool:model:profile`` identity of ``wp_id``'s implementer of record, or ``None``.

    The identity of the claim that opened the work package's claim cycle, refined by every
    later submission into ``for_review`` (operator ruling on #7159; an explicit
    ``--as-implementer`` re-submission out of ``in_review`` since #7712) and by the claim's own
    unforced hops: a hop by the claim's tool fills the model or profile the claim did not
    record, and is ignored when it contradicts one. A forced claim or another identity's claim
    never replaces the implementer of record (#7712). A bare ``claude`` claim followed
    by a ``claude:<model>:implementer-ivan`` submission is therefore that full identity, while
    a ``claude::python-pedro`` claim keeps its profile whoever submits. The first element of
    :func:`implementer_identities`.
    """
    identities = implementer_identities(events, wp_id, work)
    return identities[0] if identities else None


def generic_implementation_claimants(events: Sequence[StatusEvent], work: MissionWork) -> dict[str, str]:
    """Each work package's latest implementing claim actor that is a placeholder (``GENERIC_IMPLEMENTATION_ACTORS``).

    Such a claim records no implementer of record (:func:`_qualifies` skips it); the strict
    accept gate names it so the refusal can say why the implementer is missing (#5781).
    """
    claimants: dict[str, str] = {}
    for event in events:
        if str(event.to_lane) not in work.working_states():
            continue
        key = _actor_key(event.actor)
        if key is not None and classify_actor(event.actor) is ActorClass.PLACEHOLDER:
            claimants[event.wp_id] = key
    return claimants


def _claims_from(state: str, work: MissionWork) -> str | None:
    """The first claimed-work state an edge leads to from *state*, where that move is a claim and not a verdict."""
    if work.lifecycle is None or state in work.submitted_states():
        return None  # an exit from a submitted state is a rework verdict
    working = work.working_states()
    return next((target for _source, target in work.lifecycle.edges_from(state) if target in working), None)


def implementer_claim_target(state: str, work: MissionWork) -> str | None:
    """The state a Work Package in *state* can move into as an implementing claim, or ``None`` (#5781).

    Derived from the Mission's recorded steps: an edge into claimed work, from a state its
    claiming step has not handed over (an exit from one of those is a rework verdict, never a
    claim, :func:`_is_reviewer_rework_verdict`). ``None`` when no such move exists and when the
    Mission has no lifecycle (FR-005). The accept gate names a repair only when this returns a state.
    """
    return _claims_from(state, work)


def implementer_release_target(state: str, work: MissionWork) -> str | None:
    """The state a Work Package in *state* can be released into so a named agent can then claim it, or ``None`` (#5781).

    Only for claimed work with no implementing claim of its own (:func:`implementer_claim_target`
    is ``None``) that the Mission's lifecycle lets an implementer hand back to the initial state
    without a review verdict (``in_progress`` in the foundation lifecycle, whose ``-> planned``
    edge needs a reason, which ``move-task`` takes as a feedback file).
    """
    if work.lifecycle is None or work.initial is None or state not in work.working_states() or _claims_from(state, work) is not None:
        return None
    return work.initial if (state, work.initial) in work.lifecycle.edges else None


def independent_of_implementers(implementers: Sequence[str], approver: str | None) -> bool:
    """True only when *approver* is a distinct identity from every implementer (#6715 R1, #7712).

    A profile-only basis rests on a self-declared profile, not independently verified (Afterimage Q3, see
    :func:`weakest_review_separation`).

    *implementers* is :func:`implementer_identities`. No known implementer is independent of
    nothing, as :func:`~specify_cli.status.actor_identities_independent` treats an unknown identity.
    """
    return bool(implementers) and all(actor_identities_independent(implementer, approver) for implementer in implementers)


def weakest_review_separation(implementers: Sequence[str], approver: str | None) -> ReviewSeparation | None:
    """The weakest basis on which *approver* is distinct from every implementer, or ``None`` (Afterimage Q3).

    ``None`` exactly when :func:`independent_of_implementers` is False. Otherwise the weakest of
    :func:`~specify_cli.status.review_separation` over *implementers*: an approval that differs
    from one implementer only by its self-declared profile rests on ``"profile"``.
    """
    if not implementers:
        return None
    bases = [review_separation(implementer, approver) for implementer in implementers]
    if any(basis is None for basis in bases):
        return None
    return max((basis for basis in bases if basis is not None), key=REVIEW_SEPARATIONS.index)


def profileless_claim_warning(event: StatusEvent | None, work: MissionWork) -> str | None:
    """The claim-time warning for a claim that recorded neither a profile nor a model (#7712).

    ``None`` unless *event* is a qualifying claim (:func:`_qualifies`); otherwise
    :func:`profileless_identity_warning` of its actor.
    """
    if event is None or not _qualifies(event, work):
        return None
    return profileless_identity_warning(event.wp_id, event.actor, work)


def profileless_identity_warning(wp_id: str, actor: object, work: MissionWork) -> str | None:
    """The warning for an implementer identity that is the tool alone, or ``None`` (#7712).

    Such an implementer is provably independent of no other identity of its tool (ruling R1): a
    profile or model recorded on one side only never separates two identities. The line says so
    without naming what checks it (the recorded lifecycle's guards decide), and gives the remedy.
    A placeholder or a migration seed names no implementer and gets none.
    """
    if not is_participant(actor):
        return None
    identity = actor_full_identity(actor)
    if identity is None or identity.count(":") != 2:
        return None
    tool, model, profile = identity.split(":")
    if not tool or model or profile:
        return None
    return (
        f"Warning: {wp_id} was claimed as '{tool}' with no profile or model recorded, so no approval by another '{tool}' "
        f"identity can be shown to be independent of this implementer: a profile or model recorded on one side only never "
        f"separates them, and a later submission does not replace this claim. To record your identity, send the work package back with "
        f"`spec-kitty agent tasks move-task {wp_id} --to {work.initial} --review-feedback-file <file>`, claim it again with "
        f"--agent {tool}:<model>:<profile> (or --profile <profile>), then submit it."
    )


def latest_implementer_actor(events: Sequence[StatusEvent], wp_id: str, work: MissionWork) -> str | None:
    """Return the actor of ``wp_id``'s latest implementing claim, or ``None``.

    A string actor is returned as recorded; a dict-shaped resolved-binding actor
    is returned as its identity string (bare tool), which ``_actor_key`` accepts.
    """
    event = latest_implementer_event(events, wp_id, work)
    if event is None:
        return None
    return actor_identity_str(event.actor) or None


def is_latest_implementer(latest: str | None, actor: object) -> bool:
    """Whether ``actor`` is the WP's implementer authority ``latest``.

    ``latest`` is the result of :func:`latest_implementer_actor`. ``None``, empty,
    or a generic placeholder ``latest`` names no implementer and admits nothing;
    otherwise the two are compared through the tool-scoped ``_actor_key``
    projection (compact and dict-shaped actors of one tool compare equal). A
    requester that projects to no key is never the implementer. (#5377)
    """
    if not latest:
        return False
    latest_key = _actor_key(latest)
    if not is_participant(latest):
        return False
    requester_key = _actor_key(actor)
    return requester_key is not None and requester_key == latest_key
