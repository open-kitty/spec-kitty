"""Core's current-status accessors: the read service's projection, and lookups in it.

Nothing is folded here; the services own the ledger and its order.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from .models import (
    ReviewResult,
    StatusSnapshot,
)
from .store import StoreError

#: The snapshot an earlier release stored beside a Mission; nothing writes one.
SNAPSHOT_FILENAME = "status.json"


def wp_snapshot_state(feature_dir: Path, wp_id: str) -> Mapping[str, Any] | None:
    """Return the current per-WP runtime state for *wp_id*, or ``None``."""
    snapshot = materialize_snapshot(feature_dir)
    return cast("Mapping[str, Any] | None", snapshot.work_packages.get(wp_id))


#: The record a served ``review_result`` came from, and the mark of one the work package later left review without renewing.
REVIEW_RESULT_EVENT = "review_result_event_id"
REVIEW_RESULT_SUPERSEDED = "review_result_superseded"


@dataclass(frozen=True)
class ReviewResultLookup:
    """Outcome of resolving the event-sourced ``review_result`` verdict."""

    slot_present: bool
    result: ReviewResult | None
    #: ``True`` for a raw ``None`` slot, and for a verdict recorded before the work
    #: package last left ``in_review`` without one (a forced exit, #5446): "no verdict
    #: on record", not a damaged record. Malformed values stay ``False`` so they keep failing closed.
    cleared_without_verdict: bool = False


def review_result_from_state(state: Mapping[str, Any]) -> ReviewResultLookup:
    """Resolve the event-sourced review verdict from a WP's state."""
    if "review_result" not in state:
        return ReviewResultLookup(slot_present=False, result=None)
    raw = state["review_result"]
    if raw is None or state.get(REVIEW_RESULT_SUPERSEDED):
        return ReviewResultLookup(slot_present=True, result=None, cleared_without_verdict=True)
    if not isinstance(raw, Mapping):
        return ReviewResultLookup(slot_present=True, result=None)
    try:
        return ReviewResultLookup(
            slot_present=True,
            result=ReviewResult.from_dict(dict(raw)),
        )
    except (KeyError, TypeError, ValueError):
        return ReviewResultLookup(slot_present=True, result=None)


def event_sourced_review_result(feature_dir: Path, wp_id: str) -> ReviewResultLookup:
    """Resolve a WP's event-sourced review verdict, failing closed."""
    try:
        state = wp_snapshot_state(feature_dir, wp_id)
    except StoreError:
        return ReviewResultLookup(slot_present=False, result=None)
    if state is None:
        return ReviewResultLookup(slot_present=False, result=None)
    return review_result_from_state(state)


def materialize_snapshot(feature_dir: Path) -> StatusSnapshot:
    """The Mission's current status, as the read service projects it."""
    from .served_status import served_snapshot  # noqa: PLC0415 -- served_status loads the clients

    snapshot: StatusSnapshot = served_snapshot(feature_dir)
    return snapshot
