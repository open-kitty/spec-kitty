"""Per-Mission metadata readers: a Mission's type and deliverables path.

A Mission runs only from the Mission Type definition recorded in it at create
(``runtime.next.mission_definition``); this module no longer loads Mission Type
configurations (the ``Mission`` / ``MissionConfig`` loader was removed in the
closeout of core-consumes-only-01MA3P9W). What remains reads a Mission's own
``meta.json``.
"""

from specify_cli.core.constants import (
    MISSION_TYPE_RESEARCH,
    MISSION_TYPE_SOFTWARE_DEV as MISSION_TYPE_SOFTWARE_DEV,
)
from pathlib import Path
from typing import Any


# WP02 / FR-012 (C-001): the single boundary-safe mission-type canonicalizer lives
# in ``kernel`` so every layer may consume it.
from kernel.mission_type_key import read_mission_type
from specify_cli.mission_metadata import load_meta_or_empty


class MissionError(Exception):
    """Base exception for mission-related errors."""

    pass


class MissionNotFoundError(MissionError):
    """Raised when a mission cannot be found."""

    pass


VALID_PATH_KEYS: frozenset[str] = frozenset({"workspace", "tests", "deliverables", "documentation", "data"})
"""Canonical path-convention keys (C-005), read by the project-level ``path_conventions`` override reader."""


# =============================================================================
# Per-Feature Mission Functions (v0.8.0+)
# =============================================================================


def _canonical_meta_mission_type(meta: dict[str, Any]) -> str | None:
    """Return the canonical mission-type key recorded in ``meta``, or ``None``.

    Thin delegate to the one shared runtime reader
    :func:`kernel.mission_type_key.read_mission_type` (rc3 M5, FR-001). Reads
    **only** the canonical ``mission_type`` field — the legacy ``mission`` field
    is no longer consulted (FR-002, legacy-resolution retirement). A typeless /
    absent / blank / non-string value yields ``None``, never a substituted
    ``software-dev`` default (FR-003).
    """
    return read_mission_type(meta)


def get_mission_type(feature_dir: Path) -> str:
    """Extract the canonical mission-type key from a feature's meta.json.

    Reads the recorded ``mission_type`` (or legacy ``mission``) field via the
    single boundary-safe canonicalizer. A typeless / absent / unreadable
    meta.json degrades to the empty string — the **neutral** governance result
    (FR-003a) — and is NEVER silently defaulted to ``software-dev`` (FR-001 /
    FR-012). Callers that need a concrete template for a typeless mission handle
    the neutral value at their own boundary (e.g. template-file selection in
    :func:`get_mission_for_feature`, preserved per C-006).

    Args:
        feature_dir: Path to the feature directory (kitty-specs/<feature>/)

    Returns:
        The canonical mission-type key (e.g. ``'software-dev'``, ``'research'``),
        or ``''`` when the mission is typeless.
    """
    meta = load_meta_or_empty(feature_dir)
    return _canonical_meta_mission_type(meta) or ""


def get_deliverables_path(feature_dir: Path, mission_slug: str | None = None) -> str | None:
    """Extract deliverables_path from feature's meta.json.

    For research missions, deliverables go in a separate location from
    kitty-specs/ planning artifacts. This function reads that location
    from meta.json.

    Args:
        feature_dir: Path to the feature directory (kitty-specs/<feature>/)
        mission_slug: Feature slug for default path generation (optional)

    Returns:
        Deliverables path string if configured, or a default path for research
        missions, or None for non-research missions.

    Example:
        >>> get_deliverables_path(Path("kitty-specs/001-market-research"))
        'docs/research/001-market-research/'
    """
    # Try to read from meta.json
    meta = load_meta_or_empty(feature_dir)
    if meta:
        deliverables_path = meta.get("deliverables_path")
        if deliverables_path:
            return deliverables_path

        # Transitional limitation (4.0.0): only the id ``research`` gets a default
        # deliverables path; a definition can name a directory inside the Mission, but no path in the repository.
        # Route through the single canonicalizer (WP02 / FR-012); a typeless
        # mission yields ``None`` here — never a ``software-dev`` default — which
        # is behaviour-preserving since only ``research`` produces a path.
        mission = _canonical_meta_mission_type(meta)
        if mission == MISSION_TYPE_RESEARCH:
            # Generate default path using slug from meta or directory name
            slug = meta.get("slug") or mission_slug or feature_dir.name
            return f"docs/research/{slug}/"

    # If no meta.json but mission_slug provided, check mission from directory structure
    # and provide default for research missions
    if mission_slug:
        return f"docs/research/{mission_slug}/"

    return None
