"""Documented review rejection: the one predicate every signal consumer reads (#2267).

A reviewer sends a work package back with ``move-task WP## --to planned
--force --review-feedback-file <path>``. The resulting status event moves the
WP backward and carries a ``review_ref`` pointing at the ``review-cycle-N.md``
artifact. Before this module the retrospective generator owned a private
predicate that only recognised rewinds out of ``in_review``/``approved``, and
consolidate's hollow-review check read the raw ``force_count``; one documented
rejection was reported as a guard bypass, a lane bounce and undocumented
rework.

A *documented review rejection* is a backward rework move (into ``planned``,
``claimed`` or ``in_progress`` from a later lane) that carries documented
review feedback. Feedback is documented when the event names a resolvable
review pointer -- a ``review_ref`` or a changes-requested review evidence whose
reference is not an operational sentinel (``force-override``,
``action-review-claim``, ``workflow-review-claim``) or a synthetic marker
(``review:<WP>``), which are minted precisely when no feedback artifact
exists -- or legacy free-text string evidence.

A *review claim* is the reviewer taking a WP for review; the claim markers
``action-review-claim`` / legacy ``workflow-review-claim`` ride a forced
``for_review -> in_progress`` move. It is the standard review path, so it is
neither a guard bypass nor a lane bounce.

Readers: ``retrospective.generator`` (rejection, lane-friction, force-override
and implementation-cycle detectors).

Sibling predicate with a deliberately different purpose, on typed ``StatusEvent``
objects: ``status.review_roles._is_reviewer_rework_verdict`` (latest-implementer
projection). Weigh a change to "what counts as a reviewer verdict" against it.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from specify_cli.review.cycle import is_non_resolvable_review_ref
from specify_cli.status import is_changes_requested

if TYPE_CHECKING:
    from runtime.next.lifecycle_definition import MissionWork

__all__ = [
    "is_backward_rework_move",
    "is_documented_review_rejection",
    "is_review_claim",
]

_REVIEW_CLAIM_MARKERS = frozenset({"action-review-claim", "workflow-review-claim"})


def _is_documented_pointer(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip()) and not is_non_resolvable_review_ref(value.strip())


def _has_documented_review_feedback(event: Mapping[str, Any]) -> bool:
    """True when a lane event carries a resolvable review-feedback pointer."""
    if _is_documented_pointer(event.get("review_ref")):
        return True
    evidence = event.get("evidence")
    if isinstance(evidence, Mapping):
        review = evidence.get("review")
        if isinstance(review, Mapping):
            return _is_documented_pointer(review.get("reference")) and is_changes_requested(review.get("verdict"))
        return False
    return isinstance(evidence, str) and bool(evidence.strip())


def is_backward_rework_move(event: Mapping[str, Any], work: MissionWork) -> bool:
    """True when the event takes a WP's work back, by the Mission's own steps (``MissionWork.takes_back``).

    ``move-task --to <state> --force`` can rewind from any state, a landed one included (#3687),
    so every rewind counts.
    """
    return bool(work.takes_back(str(event.get("from_lane", "")), str(event.get("to_lane", ""))))


def is_documented_review_rejection(event: Mapping[str, Any], work: MissionWork) -> bool:
    """True when the event is a backward rework move carrying documented feedback."""
    return is_backward_rework_move(event, work) and _has_documented_review_feedback(event)


def is_review_claim(event: Mapping[str, Any]) -> bool:
    """True when the event is a reviewer's claim, marked by a review-claim ``review_ref``."""
    review_ref = event.get("review_ref")
    return isinstance(review_ref, str) and review_ref.strip() in _REVIEW_CLAIM_MARKERS
