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
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol

from specify_cli.status.models import ActorField, InnerStateChanged, Lane, WPInnerStateDelta

# Shared error message constants (single source for parity with the historical
# ``transitions.py`` implementation these guards were migrated from).
_FORCE_REQUIRES_ACTOR_AND_REASON = "Force transitions require actor and reason"
_REVIEWER_APPROVAL_REQUIRED = "Transition to approved/done requires evidence (reviewer identity and approval reference)"
_DEPENDENCIES_UNSATISFIED = "Transition {source} -> {target} blocked: unsatisfied dependencies (force with reason to override)"


def has_review_ref(review_ref: object) -> bool:
    """True when *review_ref* is a usable pointer: a non-blank string.

    The single definition of "the requirement is satisfied", so its
    readers cannot disagree on whitespace or on a non-string. A value that is not a string is not a pointer.
    """
    return isinstance(review_ref, str) and bool(review_ref.strip())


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
    def current_lane(self) -> Lane:
        """The lane this state represents. Alias of :attr:`lane`."""
        return self.lane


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


@dataclass(frozen=True)
class PlannedState(WPState):
    """Work package is planned but not yet started."""

    @property
    def lane(self) -> Lane:
        return Lane.PLANNED


@dataclass(frozen=True)
class ClaimedState(WPState):
    """Work package has been claimed by an agent/actor."""

    @property
    def lane(self) -> Lane:
        return Lane.CLAIMED


@dataclass(frozen=True)
class InProgressState(WPState):
    """Work package is actively being implemented."""

    @property
    def lane(self) -> Lane:
        return Lane.IN_PROGRESS


@dataclass(frozen=True)
class ForReviewState(WPState):
    """Work package is queued for review (not yet claimed by a reviewer)."""

    @property
    def lane(self) -> Lane:
        return Lane.FOR_REVIEW


@dataclass(frozen=True)
class InReviewState(WPState):
    """Work package is actively being reviewed by a specific reviewer."""

    @property
    def lane(self) -> Lane:
        return Lane.IN_REVIEW


@dataclass(frozen=True)
class ApprovedState(WPState):
    """Work package review is approved, pending completion."""

    @property
    def lane(self) -> Lane:
        return Lane.APPROVED


@dataclass(frozen=True)
class DoneState(WPState):
    """Work package is complete (terminal)."""

    @property
    def lane(self) -> Lane:
        return Lane.DONE

    @property
    def is_terminal(self) -> bool:
        return True


@dataclass(frozen=True)
class BlockedState(WPState):
    """Work package is blocked on an external dependency."""

    @property
    def lane(self) -> Lane:
        return Lane.BLOCKED


@dataclass(frozen=True)
class CanceledState(WPState):
    """Work package has been canceled (terminal)."""

    @property
    def lane(self) -> Lane:
        return Lane.CANCELED

    @property
    def is_terminal(self) -> bool:
        return True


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


def integrity_refusal(source: Lane, target: Lane, ctx: TransitionInputs, *, under_review: bool) -> str | None:
    """Core's own checks on a Work Package move, whatever the Mission's lifecycle declares; the refusal, or ``None``.

    The recorded lifecycle decides which edges exist and which guards they run
    (``status.transitions.validate_transition``). These checks are Core's, kept for every
    Mission with Work Packages (plan D2, analysis D1):

    1. **Genesis target**: ``genesis`` is a seed source, never a move's target, forced or not.
    2. **Force needs an actor and a reason** (:func:`_check_force`).
    3. **Every unforced move while a reviewer holds the Work Package** (``under_review``: it
       stands in a state only a reviewing step's start leads to, ``MissionWork.held_states``) carries a ``review_result``
       (:func:`_check_review_result`) **consistent** with the evidence and the
       ``review_ref`` (:func:`_check_review_result_consistency`).

    ``genesis`` is Core's own marker for "not seeded", never a state of a lifecycle. Whether a
    move must cite the review it acts on is the lifecycle's to say (its ``review-ref`` guard).
    """
    if target == Lane.GENESIS:
        return f"Illegal transition: {source.value} -> {target.value}"
    if ctx.force:
        return _check_force(ctx)
    if under_review:
        for check in (_check_review_result, _check_review_result_consistency):
            _ok, error = check(ctx)
            if error is not None:
                return error
    return None


@dataclass(frozen=True)
class AuthoredState(WPState):
    """A state the Mission's own definition names: under way, shown under its own name.

    Nothing else is read from the name. Which step works from it, whether it finishes a work package
    and whether it satisfies a dependency are the recorded lifecycle's to say (``MissionWork``).
    """

    state: Lane

    @property
    def lane(self) -> Lane:
        return self.state


def state_label(state: str) -> str:
    """The column heading of an authored state: its name, spelled as words."""
    return str(state).replace("_", " ").replace("-", " ").title()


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


def wp_state_for(lane: Lane | str) -> WPState:
    """The WPState of a lane value; a state only the Mission's definition names gets :class:`AuthoredState`."""
    lane_str = str(lane)
    cls = _STATE_MAP.get(lane_str)
    if cls is not None:
        return cls()
    try:
        return AuthoredState(Lane(lane_str))
    except ValueError:
        raise ValueError(f"Unknown lane: {lane_str!r}") from None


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
    policy_metadata: Mapping[str, Any] | None = None,
    authority: Mapping[str, str] | None = None,
) -> InnerStateChanged:
    """Construct a validated off-axis :class:`InnerStateChanged` annotation.

    This is the sanctioned NON-transition seam: it assembles the typed event
    WITHOUT consulting ``validate_transition``: the annotation path decides no move.

    Validation here is delta-shape validation, not move validation:

    - ``wp_id`` must match the canonical WP-id pattern (``models.WP_ID_PATTERN``).
    - the delta must not be empty (an empty delta folds to a no-op and is
      refused at this seam).

    Args:
        wp_id: Target work-package id (e.g. ``"WP01"``).
        delta: The typed partial runtime-state payload to record.
        actor: Identity of the actor causing the change.
        at: ISO-8601 occurrence timestamp.
        event_id: ULID event id (minted by the caller / emit seam).
        policy_metadata: What the annotation is a record of, when it records an operator's act.
        authority: The authority record that act was made under.

    Returns:
        A fully-typed :class:`InnerStateChanged` ready to persist.

    Raises:
        ValueError: for a malformed ``wp_id`` or an empty delta.
    """
    # Lazy import keeps this module free of a store-layer import at module
    # load and reuses the single canonical WP-id pattern. ``store`` never
    # exposes ``validate_transition``, so the annotate path decides no move.
    from specify_cli.status.models import WP_ID_PATTERN  # noqa: PLC0415

    if not WP_ID_PATTERN.match(wp_id):
        raise ValueError(f"annotate() refuses wp_id not matching the WP-id pattern: {wp_id!r}")
    if delta.is_empty():
        raise ValueError("annotate() refuses an empty delta (it folds to a no-op)")
    return InnerStateChanged(
        event_id=event_id,
        wp_id=wp_id,
        at=at,
        actor=actor,
        delta=delta,
        policy_metadata=policy_metadata,
        authority=authority,
    )
