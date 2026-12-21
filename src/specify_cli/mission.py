"""Per-Mission metadata readers: a Mission's type and deliverables path.

A Mission runs only from the Mission Type definition recorded in it at create
(``runtime.next.mission_definition``); this module no longer loads Mission Type
configurations (the ``Mission`` / ``MissionConfig`` loader was removed in the
closeout of core-consumes-only-01MA3P9W). What remains reads a Mission's own
``meta.json`` and validates the paths it records.
"""

from specify_cli.core.constants import (
    KITTY_SPECS_DIR,
    MISSION_TYPE_RESEARCH,
    MISSION_TYPE_SOFTWARE_DEV as MISSION_TYPE_SOFTWARE_DEV,
)
import re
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
        # deliverables path; a definition cannot yet declare where deliverables go.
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


# Control characters and bidirectional-formatting overrides that can spoof
# a rendered path (e.g. RTL override making 'evil' read as 'live') or smuggle
# a null byte past a downstream C-string-based file API.
_FORBIDDEN_DELIVERABLES_CHARS = frozenset(
    {
        chr(0x00),  # NULL -- classic C-string truncation vector
        chr(0x202A),  # LEFT-TO-RIGHT EMBEDDING
        chr(0x202B),  # RIGHT-TO-LEFT EMBEDDING
        chr(0x202C),  # POP DIRECTIONAL FORMATTING
        chr(0x202D),  # LEFT-TO-RIGHT OVERRIDE
        chr(0x202E),  # RIGHT-TO-LEFT OVERRIDE
        chr(0x2066),  # LEFT-TO-RIGHT ISOLATE
        chr(0x2067),  # RIGHT-TO-LEFT ISOLATE
        chr(0x2068),  # FIRST STRONG ISOLATE
        chr(0x2069),  # POP DIRECTIONAL ISOLATE
    }
)

# Windows-style absolute path: a drive letter followed by a separator, e.g.
# 'C:\' or 'C:/'. Path.is_absolute() on POSIX is False for these — they need
# an explicit rule.
_WINDOWS_DRIVE_ABSOLUTE_RE = re.compile(r"^[A-Za-z]:[\\/]")


def validate_deliverables_path(deliverables_path: str) -> tuple[bool, str]:
    """Validate that a deliverables_path is acceptable.

    Validation happens in two phases:

    1. Lexical checks against the RAW input (never a resolved path):
       - No control characters or bidirectional-override characters (null
         byte, RTL/LTR overrides/isolates) — these can smuggle bytes past
         downstream APIs or visually spoof the rendered path.
       - Must not be empty/whitespace-only (including strings that are only
         slashes, which normalize to nothing).
       - Must not reference a home directory (``~``).
       - Must not be a Windows-style absolute path (leading backslash or a
         drive letter such as ``C:\\``) or a POSIX absolute path (leading
         ``/``). ``Path.is_absolute()`` is False for the Windows form on
         POSIX, so both need explicit rules.
       - Must not contain ``..`` anywhere — a substring check, matching the
         canonical dotted-traversal guard in
         ``core/paths.py::assert_safe_path_segment``, so it also rejects
         dot-only segments like ``"..."`` without a separate rule.
       - Must not be a bare ``.``/``./`` (ambiguous project-root reference).
       - Must not be exactly ``research`` or ``research/`` at root
         (ambiguous — see ADR 7).

    2. Containment checks on a SEPARATE resolved copy (the raw string is
       never resolved for the checks above, since resolving makes every
       path absolute and would defeat the absolute-path rule):
       - The resolved path must stay within the project root (current
         working directory) — symlinks that escape the root are rejected
         via ``Path.relative_to`` (NOT ``str.startswith``, which is
         vulnerable to the sibling-prefix bypass — see the same pattern in
         ``charter_packs/sources/https_source.py``).
       - The resolved path, relative to the project root, must not land in
         ``kitty-specs/`` (reserved for planning artifacts) — compared
         case-insensitively so a case-variant or a symlink cannot bypass it.

    Args:
        deliverables_path: The path to validate

    Returns:
        Tuple of (is_valid, error_message)
        If valid, error_message is empty string.
    """
    raw = deliverables_path

    if any(char in raw for char in _FORBIDDEN_DELIVERABLES_CHARS):
        return (
            False,
            "deliverables_path must not contain control characters or bidirectional "
            "text overrides (e.g. null bytes, RTL/LTR overrides)",
        )

    stripped = raw.strip()
    if not stripped:
        return False, "deliverables_path must not be empty or whitespace-only"

    if stripped.startswith("~"):
        return False, "deliverables_path must not reference a home directory (~)"

    if stripped.startswith("\\") or _WINDOWS_DRIVE_ABSOLUTE_RE.match(stripped):
        return (
            False,
            "deliverables_path should be a relative path, not a Windows-style absolute path",
        )

    if stripped.startswith("/"):
        return False, "deliverables_path should be a relative path, not absolute"

    if ".." in stripped:
        return False, "deliverables_path must not contain directory traversal ('..')"

    normalized = stripped.rstrip("/")

    if normalized in ("", "."):
        return (
            False,
            "deliverables_path must not be a bare '.' (ambiguous project-root reference)",
        )

    if normalized == "research":
        return (
            False,
            "deliverables_path should not be just 'research/' at root (ambiguous). Use 'docs/research/<feature>/' or 'research-outputs/<feature>/' instead.",
        )

    # --- Phase 2: containment checks on a SEPARATE resolved copy ---
    project_root = Path.cwd().resolve()
    candidate = (project_root / normalized).resolve()
    try:
        relative = candidate.relative_to(project_root)
    except ValueError:
        return (
            False,
            "deliverables_path must resolve to a location inside the project root "
            "(symlink escape detected)",
        )

    relative_posix = relative.as_posix().lower()
    if relative_posix == KITTY_SPECS_DIR or relative_posix.startswith(f"{KITTY_SPECS_DIR}/"):
        return (
            False,
            f"deliverables_path must NOT resolve inside {KITTY_SPECS_DIR}/ (reserved for planning artifacts)",
        )

    return True, ""
