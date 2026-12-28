"""WPState ABC, the lane state classes, and the wp_state_for() factory.

Each lane has a frozen dataclass subclass that owns its progress bucket and display
category: how a Work Package standing in that lane is counted and shown.

The state objects no longer decide moves (FR-005, absence means none): Core holds no
work-package lifecycle of its own. A move is decided by the Mission's recorded
lifecycle (``status.transitions.validate_transition``), and Core's own checks on it,
the ones keyed to a guarantee, are :func:`integrity_refusal`. The guard predicates the
builtin guards call (``status.guards.builtins``) stay here.

See ADR: docs/adr/3.x/2026-04-06-1-wp-state-pattern-for-lane-behavior.md
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Protocol

from specify_cli.status.models import ActorField, InnerStateChanged, Lane, WPInnerStateDelta, is_migration_actor

# Shared error message constants (single source for parity with the historical
# ``transitions.py`` implementation these guards were migrated from).
_FORCE_REQUIRES_ACTOR_AND_REASON = "Force transitions require actor and reason"
_REVIEWER_APPROVAL_REQUIRED = "Transition to approved/done requires evidence (reviewer identity and approval reference)"
_DEPENDENCIES_UNSATISFIED = "Transition {source} -> {target} blocked: unsatisfied dependencies (force with reason to override)"
_REVIEW_REF_REQUIRED = "Transition requires review_ref (review feedback reference)"

#: Edges whose persisted events the status schema validator refuses without a
#: ``review_ref``. ONE owning definition, consumed by the write path
#: (:func:`integrity_refusal`, on an unforced move), by the auditor
#: (``status.validate.validate_event_schema``) and by the emitter
#: (``tasks_transition_core.build_transition_plan``'s sentinel fill) -- see
#: :func:`requires_review_ref`. Force may bridge a missing structural edge;
#: it may not produce an event the shared wire contract -- the one any sync
#: consumer of the log enforces -- calls malformed.
#:
#: The pinned ``spec_kitty_events`` contract gates all three ``-> in_progress``
#: rewinds on a non-empty ``review_ref`` **whether or not** the event is forced
#: (its "Review-Ref-Gated Rewind Family"): ``for_review``, ``in_review`` and
#: ``approved``. Every edge in this set also needs a writer that supplies a
#: pointer, or the gate refuses legitimate writes:
#:
#: - ``for_review -> in_progress`` (#6514): every door has a pointer to cite --
#:   the caller's ``--review-ref`` or the command's ``force-override`` sentinel.
#: - ``approved -> in_progress`` (#6955): the reopen cites an operator-supplied
#:   feedback file or the same ``force-override`` sentinel.
#: - ``in_review -> in_progress`` (#7080): its evidence is a STRUCTURED
#:   ``review_result``, whose ``reference`` ``prepare_transition`` records as the
#:   event's ``review_ref`` when the caller supplied none, so the gate does not
#:   refuse the ordinary review loop. Do not remove that derivation without
#:   removing the member.
#:
#: Before #6514/#6955/#7080 a pointerless row on these edges was accepted
#: locally (and audited clean) while the contract rejected it, so the row never
#: reached its sync consumer (the #3307 silent-sync-rejection class).
REVIEW_REF_REQUIRED_EDGES: frozenset[tuple[Lane, Lane]] = frozenset(
    {
        (Lane.FOR_REVIEW, Lane.IN_PROGRESS),
        (Lane.IN_REVIEW, Lane.IN_PROGRESS),
        (Lane.APPROVED, Lane.IN_PROGRESS),
    },
)


def requires_review_ref(from_lane: Lane | str, to_lane: Lane | str) -> bool:
    """True when an event on this edge must carry a ``review_ref``.

    A plain membership test over :data:`REVIEW_REF_REQUIRED_EDGES` (#6514, #6955, #7080),
    tolerant of
    raw lane strings (the auditor reads decoded event dicts). It answers only
    *which* edges carry the requirement; *whether a given request satisfies it*
    is :func:`has_review_ref`, which the writer (:func:`integrity_refusal`)
    and the auditor (``status.validate.validate_event_schema``) both read.

    An unknown lane string is not a member (``Lane(...)`` raises ``ValueError``),
    so a malformed lane never makes this predicate raise; the schema validator's
    canonical-lane finding already covers that case.
    """
    try:
        return (Lane(from_lane), Lane(to_lane)) in REVIEW_REF_REQUIRED_EDGES
    except ValueError:
        return False


def has_review_ref(review_ref: object) -> bool:
    """True when *review_ref* is a usable pointer: a non-blank string.

    The single definition of "the requirement is satisfied", so the writer and the
    auditor cannot disagree on whitespace or on a non-string that a corrupt log may
    carry. A value that is not a string is not a pointer.
    """
    return isinstance(review_ref, str) and bool(review_ref.strip())


def review_ref_required_message(source: Lane, target: Lane) -> str:
    """The refusal for a forced review rewind across an undeclared edge that cites no review feedback (#6514).

    Kept as a plain interpolated sentence rather than a ``str.format`` template keyed on
    lane operands: the worktree-name gate reads a ``.format(...)`` whose arguments are
    lane-shaped as a hand-rolled lane-name compose, and this is a human-facing refusal,
    not a name.
    """
    return (
        f"Transition {source.value} -> {target.value} requires review_ref: a forced rewind out of review "
        "must cite the review feedback it is rewinding (pass `--review-ref <ref>`)."
    )


class TransitionInputs(Protocol):
    """Structural protocol over the guard inputs a transition consults.

    Both :class:`specify_cli.status.transition_context.TransitionContext` and
    :class:`specify_cli.status.models.GuardContext` satisfy this protocol, so
    :func:`integrity_refusal` and the guard predicates read either context
    without coupling to a single concrete type.
    """

    actor: str | None
    workspace_context: str | None
    subtasks_complete: bool | None
    implementation_evidence_present: bool | None
    reason: str | None
    review_ref: str | None
    evidence: object
    force: bool
    review_result: object
    current_actor: str | None
    dependency_ready: bool | None


@dataclass(frozen=True)
class WPState(ABC):
    """Abstract base for lane-specific work package behaviour."""

    @property
    @abstractmethod
    def lane(self) -> Lane: ...

    @property
    def is_terminal(self) -> bool:
        """Return True for terminal lanes (done, canceled).

        Note that merge validation uses an explicit ``approved|done`` check, NOT this property.
        """
        return False

    @property
    def is_blocked(self) -> bool:
        return False

    @property
    def is_run_affecting(self) -> bool:
        """Return True if this WP affects execution progress.

        A WP is "run-affecting" if it is active (planned through approved).
        Does not include terminal lanes (done, canceled) or the blocked lane.

        Distinction from related properties:
        - ``is_run_affecting``: True for active lanes (planned through approved)
        - ``is_terminal``:      True for cleanup-only lanes (done, canceled)
        - ``is_blocked``:       True only for the blocked lane

        Returns:
            True  if lane in {planned, claimed, in_progress, for_review, in_review, approved}
            False if lane in {genesis, done, blocked, canceled}

        Usage::

            if state.is_run_affecting:
                # Route to implementation or review
        """
        return self.lane in {
            Lane.PLANNED,
            Lane.CLAIMED,
            Lane.IN_PROGRESS,
            Lane.FOR_REVIEW,
            Lane.IN_REVIEW,
            Lane.APPROVED,
        }

    @property
    def current_lane(self) -> Lane:
        """The lane this state represents. Alias of :attr:`lane`."""
        return self.lane

    @abstractmethod
    def progress_bucket(self) -> str:
        """One of: 'not_started', 'in_flight', 'review', 'terminal'."""
        ...

    @abstractmethod
    def display_category(self) -> str:
        """Kanban column label (e.g., 'Planned', 'In Progress', 'Done')."""
        ...


# ---------------------------------------------------------------------------
# Guard helpers (used by concrete classes)
# ---------------------------------------------------------------------------


def _has_actor(ctx: TransitionInputs) -> bool:
    return bool(ctx.actor and ctx.actor.strip())


# ---------------------------------------------------------------------------
# Concrete state classes
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class GenesisState(WPState):
    """Work package created but not yet seeded into the lane lifecycle.

    Pre-finalize, non-display state. ``finalize-tasks`` performs the explicit
    ``genesis -> planned`` seed. A genesis WP has no lane events and so never
    materializes into a snapshot or onto the board; this state exists to make
    the seed transition explicit rather than an implied ``planned -> planned``.
    """

    @property
    def lane(self) -> Lane:
        return Lane.GENESIS

    def progress_bucket(self) -> str:
        return "not_started"

    def display_category(self) -> str:
        # Non-display lane: group under Planned so no separate board column is
        # ever introduced for the transient genesis state.
        return "Planned"


@dataclass(frozen=True)
class UninitializedState(WPState):
    """Read sentinel for a WP with no lane events at all.

    Distinct from ``GenesisState``: genesis means a WP was created and
    seeded (has a ``WPCreated`` event) but not yet finalized into the lane
    lifecycle; uninitialized means the lane-reader found NO events for the
    WP whatsoever (empty event log, or WP absent from the reduced
    snapshot). It is never a valid ``from_lane`` or ``to_lane`` of a real
    transition; do not "simplify" it into an alias of ``GenesisState``
    (see ``docs/adr/3.x`` lane-uninitialized notes / #2675).
    """

    @property
    def lane(self) -> Lane:
        return Lane.UNINITIALIZED

    def progress_bucket(self) -> str:
        return "not_started"

    def display_category(self) -> str:
        # Non-display lane: never a board column. Grouped under Planned for
        # parity with GenesisState's placeholder, though this value is not
        # expected to be consulted in practice (uninitialized WPs never
        # materialize onto the board).
        return "Planned"


@dataclass(frozen=True)
class PlannedState(WPState):
    """Work package is planned but not yet started."""

    @property
    def lane(self) -> Lane:
        return Lane.PLANNED

    def progress_bucket(self) -> str:
        return "not_started"

    def display_category(self) -> str:
        return "Planned"


@dataclass(frozen=True)
class ClaimedState(WPState):
    """Work package has been claimed by an agent/actor."""

    @property
    def lane(self) -> Lane:
        return Lane.CLAIMED

    def progress_bucket(self) -> str:
        return "in_flight"

    def display_category(self) -> str:
        return "In Progress"


@dataclass(frozen=True)
class InProgressState(WPState):
    """Work package is actively being implemented."""

    @property
    def lane(self) -> Lane:
        return Lane.IN_PROGRESS

    def progress_bucket(self) -> str:
        return "in_flight"

    def display_category(self) -> str:
        return "In Progress"


@dataclass(frozen=True)
class ForReviewState(WPState):
    """Work package is queued for review (not yet claimed by a reviewer)."""

    @property
    def lane(self) -> Lane:
        return Lane.FOR_REVIEW

    def progress_bucket(self) -> str:
        return "review"

    def display_category(self) -> str:
        return "Review"


@dataclass(frozen=True)
class InReviewState(WPState):
    """Work package is actively being reviewed by a specific reviewer."""

    @property
    def lane(self) -> Lane:
        return Lane.IN_REVIEW

    def progress_bucket(self) -> str:
        return "review"

    def display_category(self) -> str:
        return "In Progress"


@dataclass(frozen=True)
class ApprovedState(WPState):
    """Work package review is approved, pending completion."""

    @property
    def lane(self) -> Lane:
        return Lane.APPROVED

    def progress_bucket(self) -> str:
        return "review"

    def display_category(self) -> str:
        return "Approved"


@dataclass(frozen=True)
class DoneState(WPState):
    """Work package is complete (terminal)."""

    @property
    def lane(self) -> Lane:
        return Lane.DONE

    @property
    def is_terminal(self) -> bool:
        return True

    def progress_bucket(self) -> str:
        return "terminal"

    def display_category(self) -> str:
        return "Done"


@dataclass(frozen=True)
class BlockedState(WPState):
    """Work package is blocked on an external dependency."""

    @property
    def lane(self) -> Lane:
        return Lane.BLOCKED

    @property
    def is_blocked(self) -> bool:
        return True

    def progress_bucket(self) -> str:
        return "in_flight"

    def display_category(self) -> str:
        return "Blocked"


@dataclass(frozen=True)
class CanceledState(WPState):
    """Work package has been canceled (terminal)."""

    @property
    def lane(self) -> Lane:
        return Lane.CANCELED

    @property
    def is_terminal(self) -> bool:
        return True

    def progress_bucket(self) -> str:
        return "terminal"

    def display_category(self) -> str:
        return "Canceled"


# ---------------------------------------------------------------------------
# Guard helpers (evidence / review-result) — own the parity messages
# ---------------------------------------------------------------------------


def _check_reviewer_approval(ctx: TransitionInputs) -> tuple[bool, str | None]:
    """Guard: approval/done transitions require reviewer approval evidence."""
    evidence = ctx.evidence
    if evidence is None:
        return False, _REVIEWER_APPROVAL_REQUIRED
    review = getattr(evidence, "review", None)
    reviewer = getattr(review, "reviewer", None) if review is not None else None
    verdict = getattr(review, "verdict", None) if review is not None else None
    reference = getattr(review, "reference", None) if review is not None else None
    if not reviewer or not str(reviewer).strip():
        return False, _REVIEWER_APPROVAL_REQUIRED
    if not reference or not str(reference).strip():
        return False, _REVIEWER_APPROVAL_REQUIRED
    if verdict != "approved":
        return False, _REVIEWER_APPROVAL_REQUIRED
    return True, None


def _check_in_review_approval(ctx: TransitionInputs) -> tuple[bool, str | None]:
    """Accept review-result approval when no separate done evidence is needed."""
    if ctx.evidence is not None:
        return _check_reviewer_approval(ctx)
    review_result = ctx.review_result
    if getattr(review_result, "reviewer", None) and getattr(review_result, "verdict", None) == "approved" and getattr(review_result, "reference", None):
        return True, None
    return False, _REVIEWER_APPROVAL_REQUIRED


def _check_review_result(ctx: TransitionInputs) -> tuple[bool, str | None]:
    """Guard: all outbound in_review transitions require a ReviewResult."""
    rr = ctx.review_result
    if rr is None:
        return (
            False,
            "Transition from in_review requires review_result (structured review outcome)",
        )
    reviewer = getattr(rr, "reviewer", None)
    verdict = getattr(rr, "verdict", None)
    reference = getattr(rr, "reference", None)
    if not reviewer or not str(reviewer).strip():
        return False, "Transition from in_review requires review_result with reviewer"
    if not verdict or not str(verdict).strip():
        return False, "Transition from in_review requires review_result with verdict"
    if not reference or not str(reference).strip():
        return False, "Transition from in_review requires review_result with reference"
    return True, None


def _check_review_result_consistency(
    ctx: TransitionInputs,
) -> tuple[bool, str | None]:
    """Reject contradictory structured, evidence, and legacy review fields."""
    rr = ctx.review_result
    if rr is None:
        return False, "Transition from in_review requires review_result"

    if ctx.review_ref is not None and ctx.review_ref != getattr(rr, "reference", None):
        return False, "review_ref must match review_result.reference"

    evidence = ctx.evidence
    if evidence is None:
        return True, None
    review = getattr(evidence, "review", None)
    expected = (
        getattr(rr, "reviewer", None),
        getattr(rr, "verdict", None),
        getattr(rr, "reference", None),
    )
    actual = (
        getattr(review, "reviewer", None),
        getattr(review, "verdict", None),
        getattr(review, "reference", None),
    )
    if actual != expected:
        return False, "Review evidence must match review_result"
    return True, None


# ---------------------------------------------------------------------------
# Core's integrity checks for a Mission with a recorded lifecycle (plan D2)
# ---------------------------------------------------------------------------


def _check_force(ctx: TransitionInputs) -> str | None:
    """A forced move names an actor and a reason, for audit; the refusal, or ``None``."""
    if not _has_actor(ctx) or not (ctx.reason and ctx.reason.strip()):
        return _FORCE_REQUIRES_ACTOR_AND_REASON
    return None


def integrity_refusal(source: Lane, target: Lane, ctx: TransitionInputs, *, edge_declared: bool) -> str | None:
    """Core's own checks on a Work Package move, whatever the Mission's lifecycle declares; the refusal, or ``None``.

    The recorded lifecycle decides which edges exist and which guards they run
    (``status.transitions.validate_transition``); ``edge_declared`` says whether it
    declares ``source -> target``. These checks are Core's, kept for every Mission with
    Work Packages (plan D2, analysis D1):

    1. **Genesis target**: ``genesis`` is a seed source, never a move's target, forced or not.
    2. **Force needs an actor and a reason** (:func:`_check_force`).
    3. **A move on a ``REVIEW_REF_REQUIRED_EDGES`` edge cites its review feedback**
       (:func:`has_review_ref`); a ``migration:`` actor is exempt. Unforced, always. Forced,
       only across an edge the lifecycle does not declare: on a declared edge force bridges
       its guards, the authored ``review-ref`` guard included, so Core re-imposes no
       review_ref there. Across an undeclared edge there is no authored guard to yield to,
       and force still bridges the missing edge on this Core, so the check stays (#6514).
    4. **Every unforced exit from ``in_review``** carries a ``review_result``
       (:func:`_check_review_result`) **consistent** with the evidence and the
       ``review_ref`` (:func:`_check_review_result_consistency`).

    Checks 1, 3 and 4 are keyed on state names (``genesis``, the rewind edges into
    ``in_progress``, ``in_review``). That is correct while only the nine names the
    status log records are recordable (spec C-005); S1b-β re-keys them as facts.
    """
    if target == Lane.GENESIS:
        return f"Illegal transition: {source.value} -> {target.value}"
    if ctx.force:
        error = _check_force(ctx)
        if error is None and not edge_declared and _cites_no_review(source, target, ctx):
            return review_ref_required_message(source, target)
        return error
    if _cites_no_review(source, target, ctx):
        return _REVIEW_REF_REQUIRED
    if source == Lane.IN_REVIEW:
        for check in (_check_review_result, _check_review_result_consistency):
            _ok, error = check(ctx)
            if error is not None:
                return error
    return None


def _cites_no_review(source: Lane, target: Lane, ctx: TransitionInputs) -> bool:
    """Whether a move on a ``REVIEW_REF_REQUIRED_EDGES`` edge lacks its review pointer (a ``migration:`` actor is exempt)."""
    return requires_review_ref(source, target) and not has_review_ref(ctx.review_ref) and not is_migration_actor(ctx.actor)


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

_STATE_MAP: dict[str, type[WPState]] = {
    "genesis": GenesisState,
    "uninitialized": UninitializedState,
    "planned": PlannedState,
    "claimed": ClaimedState,
    "in_progress": InProgressState,
    "for_review": ForReviewState,
    "in_review": InReviewState,
    "approved": ApprovedState,
    "done": DoneState,
    "blocked": BlockedState,
    "canceled": CanceledState,
}

# Alias resolution for the factory (only "doing" remains; "in_review" is first-class)
_FACTORY_ALIASES: dict[str, str] = {
    "doing": "in_progress",
}


def wp_state_for(lane: Lane | str) -> WPState:
    """Instantiate the correct concrete WPState for a given lane value."""
    lane_str = str(lane)
    lane_str = _FACTORY_ALIASES.get(lane_str, lane_str)
    cls = _STATE_MAP.get(lane_str)
    if cls is None:
        raise ValueError(f"Unknown lane: {lane_str!r}")
    return cls()


# ---------------------------------------------------------------------------
# Sanctioned non-transition annotation seam (C-004)
# ---------------------------------------------------------------------------


def annotate(
    wp_id: str,
    delta: WPInnerStateDelta,
    *,
    actor: ActorField,
    at: str,
    event_id: str,
) -> InnerStateChanged:
    """Construct a validated off-axis :class:`InnerStateChanged` annotation.

    This is the sanctioned NON-transition seam: it assembles the typed event
    WITHOUT consulting ``validate_transition``: the annotation path decides no move.

    Validation here is delta-shape validation, not move validation:

    - ``wp_id`` must match the canonical WP-id pattern (``store._WP_ID_PATTERN``).
    - the delta must not be empty (an empty delta folds to a no-op and is
      refused at this seam).

    Args:
        wp_id: Target work-package id (e.g. ``"WP01"``).
        delta: The typed partial runtime-state payload to record.
        actor: Identity of the actor causing the change.
        at: ISO-8601 occurrence timestamp.
        event_id: ULID event id (minted by the caller / emit seam).

    Returns:
        A fully-typed :class:`InnerStateChanged` ready to persist.

    Raises:
        ValueError: for a malformed ``wp_id`` or an empty delta.
    """
    # Lazy import keeps this module free of a store-layer import at module
    # load and reuses the single canonical WP-id pattern. ``store`` never
    # exposes ``validate_transition``, so the annotate path decides no move.
    from specify_cli.status.store import _WP_ID_PATTERN  # noqa: PLC0415

    if not _WP_ID_PATTERN.match(wp_id):
        raise ValueError(f"annotate() refuses wp_id not matching the WP-id pattern: {wp_id!r}")
    if delta.is_empty():
        raise ValueError("annotate() refuses an empty delta (it folds to a no-op)")
    return InnerStateChanged(
        event_id=event_id,
        wp_id=wp_id,
        at=at,
        actor=actor,
        delta=delta,
    )
