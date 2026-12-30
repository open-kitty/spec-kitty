"""Reading an operator's recorded override of a review: its reason category, and the override on a served row.

``move-task --skip-review-artifact-check`` records one as a ``ReviewOverride`` on the ``review`` slot
(:func:`specify_cli.cli.commands.agent.tasks_materialization._persist_review_artifact_override`,
ADR 2026-07-19-1). Its reason may name a category as ``"[category] explanation"``.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from enum import StrEnum
from typing import Any


# ---------------------------------------------------------------------------
# Category enum
# ---------------------------------------------------------------------------


class ArbiterCategory(StrEnum):
    """Structured categories for arbiter override rationales."""

    PRE_EXISTING_FAILURE = "pre_existing_failure"
    WRONG_CONTEXT = "wrong_context"
    CROSS_SCOPE = "cross_scope"
    INFRA_ENVIRONMENTAL = "infra_environmental"
    CUSTOM = "custom"


# Default explanation templates keyed by category
_CATEGORY_DEFAULTS: dict[ArbiterCategory, str] = {
    ArbiterCategory.PRE_EXISTING_FAILURE: "Failure is pre-existing on the base branch and unrelated to this WP.",
    ArbiterCategory.WRONG_CONTEXT: "Reviewer is discussing the wrong feature or WP.",
    ArbiterCategory.CROSS_SCOPE: "Finding is outside this WP's defined scope.",
    ArbiterCategory.INFRA_ENVIRONMENTAL: "Failure is environmental or infrastructure-related, not a code defect.",
    ArbiterCategory.CUSTOM: "",  # CUSTOM requires mandatory non-empty explanation
}


# ---------------------------------------------------------------------------
# Note parsing
# ---------------------------------------------------------------------------

_NOTE_CATEGORY_RE = re.compile(r"^\s*\[([a-z_]+)\]\s*(.*)", re.DOTALL)


def parse_category_from_note(note: str | None) -> tuple[ArbiterCategory, str]:
    """Parse structured note format ``"[category] explanation"``.

    Returns a ``(category, explanation)`` tuple.  If the note does not contain
    a recognised category prefix the category defaults to ``CUSTOM`` and the
    full note text becomes the explanation.

    Examples::

        "[pre_existing_failure] Test was already failing" → (PRE_EXISTING_FAILURE, "Test was ...")
        "Some freeform note" → (CUSTOM, "Some freeform note")
    """
    if not note:
        return ArbiterCategory.CUSTOM, "Override without explanation"

    m = _NOTE_CATEGORY_RE.match(note)
    if m:
        raw_cat = m.group(1).strip()
        explanation = m.group(2).strip()
        try:
            category = ArbiterCategory(raw_cat)
        except ValueError:
            category = ArbiterCategory.CUSTOM
            explanation = note.strip()
        # If explanation is empty after bracket parsing, fall back to default
        if not explanation:
            explanation = _CATEGORY_DEFAULTS.get(category) or f"Override: {category}"
        return category, explanation

    return ArbiterCategory.CUSTOM, note.strip()


# ---------------------------------------------------------------------------
# Arbiter override history query (for kanban display)
# ---------------------------------------------------------------------------


def arbiter_overrides_from_state(state: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    """The current durable override from one reduced WP state (``None``: no entry).

    For a reader that already reduced the log through the status read door, so a
    ref-sourced surface needs no directory (#7335). At most one entry; an incomplete override is never surfaced.
    """
    from specify_cli.status import ReviewOverride

    review_raw = state.get("review") if state is not None else None
    if not isinstance(review_raw, Mapping):
        return []
    try:
        override = ReviewOverride.from_dict(review_raw)
    except (KeyError, TypeError, ValueError):
        return []
    if not override.complete:
        return []
    category, explanation = parse_category_from_note(override.reason)
    return [
        {
            "arbiter": override.actor,
            "category": str(category),
            "explanation": explanation,
            "decided_at": override.at,
        }
    ]
