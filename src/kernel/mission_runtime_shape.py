"""The WP-iteration rule for a Mission's step ids (single source).

The ``mission-runtime.yaml`` step-id reader that shared this module served only
the deleted charter layer (Mission core-consumes-only-01MA3P9W, FR-001); the
runtime loads its steps from the recorded definition.
"""

from __future__ import annotations

from collections.abc import Iterable

__all__ = ["step_ids_declare_wp_iteration"]

_IMPLEMENT_STEP_ID = "implement"


def step_ids_declare_wp_iteration(step_ids: Iterable[str]) -> bool:
    """True when the sequence declares the canonical ``implement`` step (WP-driven)."""
    return _IMPLEMENT_STEP_ID in set(step_ids)
