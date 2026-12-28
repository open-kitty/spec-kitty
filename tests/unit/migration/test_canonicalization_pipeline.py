"""Characterization tests for ``_canonicalize_status_row`` (mission_state.py).

These are pre-refactor characterization tests that MUST remain green through
the WP03 refactors (NFR-003).

Tactic references:
- ``tdd-red-green-refactor``: characterization-first, NFR-003 binding.
- ``function-over-form-testing``: assert observable outcomes (row, actions,
  error), not implementation structure.

Rule coverage:
  Rule 1  — reject non-status event (event_type / event_name present)
  Rule 2  — apply STATUS_ROW_ALIASES (feature_slug -> mission_slug, work_package_id -> wp_id)
  Rule 3  — strip FORBIDDEN_LEGACY_KEYS (feature_number, etc.)
  Rule 4  — stamp mission_slug, mission_id
  Rule 5  — mint event_id deterministically when missing/invalid
  Rule 6  — default 'at' to epoch when missing
  Rule 7  — default 'from_lane' to 'planned' when missing
  Rule 8  — require 'to_lane' (short-circuit on missing)
  Rule 9  — require 'wp_id' (short-circuit on missing)
  Rule 10 — normalize and validate lane values (alias 'doing' -> 'in_progress';
             reject unknown lanes)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

pytestmark = pytest.mark.fast

from specify_cli.migration.mission_state import _canonicalize_status_row

_FIXTURE_DIR = Path(__file__).parent / "fixtures"


def _load_fixture(name: str) -> dict[str, Any]:
    return json.loads((_FIXTURE_DIR / name).read_text(encoding="utf-8"))


def _run_fixture(fixture: dict[str, Any]) -> dict[str, Any]:
    """Call _canonicalize_status_row with fixture inputs; return comparable output."""
    inp = fixture["input"]
    generated_ids: list[str] | None = list(inp["generated_ids"]) if inp["generated_ids"] is not None else None
    result = _canonicalize_status_row(
        inp["data"],
        mission_slug=inp["mission_slug"],
        mission_id=inp["mission_id"],
        line_number=inp["line_number"],
        generated_ids=generated_ids,
    )
    return {
        "row": result.row,
        "actions": list(result.actions),
        "error": result.error,
        "generated_ids_after": generated_ids,
    }


# ---------------------------------------------------------------------------
# Rule 1 — reject non-status events
# ---------------------------------------------------------------------------


def test_canonicalize_status_row_preserves_generic_event_type_rows() -> None:
    """#4993 (FR-001 inversion): a row with a generic, unregistered 'event_type'
    is now PRESERVED verbatim, not quarantined.

    Before the inversion this pinned the opposite ("quarantined immediately");
    ``_is_preserved_non_lane_row`` now delegates to the durable reader
    (``is_non_lane_event``) with an EMPTY denylist, so ANY event_type-bearing
    row — registered or not — is preserved by construction. Canonical
    lifecycle events (whose only home is this file) were already preserved
    before this change — see test_lifecycle_events_preserved.py (#2376,
    #4897).
    """
    fixture = _load_fixture("01_non_status_event_type.json")
    actual = _run_fixture(fixture)
    expected = fixture["expected"]
    assert actual["row"] == expected["row"]
    assert actual["actions"] == expected["actions"]
    assert actual["error"] == expected["error"]


def test_canonicalize_status_row_rejects_event_name_rows() -> None:
    """A row with 'event_name' key is quarantined immediately; no further processing."""
    fixture = _load_fixture("02_non_status_event_name.json")
    actual = _run_fixture(fixture)
    expected = fixture["expected"]
    assert actual["row"] is None
    assert actual["actions"] == expected["actions"]
    assert actual["error"] == expected["error"]


# ---------------------------------------------------------------------------
# Rule 2 — apply STATUS_ROW_ALIASES
# ---------------------------------------------------------------------------


def test_canonicalize_status_row_renames_legacy_alias_keys() -> None:
    """feature_slug renamed to mission_slug; work_package_id renamed to wp_id."""
    fixture = _load_fixture("03_legacy_alias_rename.json")
    actual = _run_fixture(fixture)
    expected = fixture["expected"]
    assert actual["row"] == expected["row"]
    assert actual["actions"] == expected["actions"]
    assert actual["error"] == expected["error"]


# ---------------------------------------------------------------------------
# Rule 3 — strip FORBIDDEN_LEGACY_KEYS
# ---------------------------------------------------------------------------


def test_canonicalize_status_row_strips_forbidden_legacy_key() -> None:
    """feature_number key is stripped; 'removed_key:feature_number' in actions."""
    fixture = _load_fixture("04_legacy_key_strip.json")
    actual = _run_fixture(fixture)
    expected = fixture["expected"]
    assert actual["row"] == expected["row"]
    assert actual["actions"] == expected["actions"]
    assert actual["error"] == expected["error"]


# ---------------------------------------------------------------------------
# Rule 5 — mint event_id when missing
# ---------------------------------------------------------------------------


def test_canonicalize_status_row_mints_event_id_deterministically() -> None:
    """A row with no event_id gets a deterministic ULID minted; id added to generated_ids."""
    fixture = _load_fixture("05_mint_event_id.json")
    actual = _run_fixture(fixture)
    expected = fixture["expected"]
    # The minted ID must be deterministic (same seed → same ID)
    assert actual["row"] is not None
    assert actual["row"]["event_id"] == expected["row"]["event_id"]  # type: ignore[index]
    assert actual["actions"] == expected["actions"]
    assert actual["error"] == expected["error"]
    assert actual["generated_ids_after"] == expected["generated_ids_after"]


# ---------------------------------------------------------------------------
# Rule 6 — default 'at'
# ---------------------------------------------------------------------------


def test_canonicalize_status_row_defaults_missing_at_to_epoch() -> None:
    """A row with no 'at' field gets the epoch default; 'at_defaulted' in actions."""
    fixture = _load_fixture("06_default_at.json")
    actual = _run_fixture(fixture)
    expected = fixture["expected"]
    assert actual["row"] is not None
    assert actual["row"]["at"] == "1970-01-01T00:00:00+00:00"  # type: ignore[index]
    assert actual["actions"] == expected["actions"]
    assert actual["error"] == expected["error"]


# ---------------------------------------------------------------------------
# Rule 7 — default 'from_lane'
# ---------------------------------------------------------------------------


def test_canonicalize_status_row_defaults_missing_from_lane_to_planned() -> None:
    """A row with no 'from_lane' gets 'planned'; 'from_lane_defaulted' in actions."""
    fixture = _load_fixture("07_default_from_lane.json")
    actual = _run_fixture(fixture)
    expected = fixture["expected"]
    assert actual["row"] is not None
    assert actual["row"]["from_lane"] == "planned"  # type: ignore[index]
    assert actual["actions"] == expected["actions"]
    assert actual["error"] == expected["error"]


# ---------------------------------------------------------------------------
# Rule 8 — require 'to_lane'
# ---------------------------------------------------------------------------


def test_canonicalize_status_row_errors_on_missing_to_lane() -> None:
    """A row with no 'to_lane' is rejected with 'missing required to_lane' error."""
    fixture = _load_fixture("08_require_to_lane_error.json")
    actual = _run_fixture(fixture)
    expected = fixture["expected"]
    assert actual["row"] is None
    assert actual["error"] == "missing required to_lane"
    assert actual["error"] == expected["error"]


# ---------------------------------------------------------------------------
# Rule 9 — require 'wp_id'
# ---------------------------------------------------------------------------


def test_canonicalize_status_row_errors_on_missing_wp_id() -> None:
    """A row with no 'wp_id' is rejected with 'missing required wp_id' error."""
    fixture = _load_fixture("09_require_wp_id_error.json")
    actual = _run_fixture(fixture)
    expected = fixture["expected"]
    assert actual["row"] is None
    assert actual["error"] == "missing required wp_id"
    assert actual["error"] == expected["error"]


# ---------------------------------------------------------------------------
# Rule 10 — normalize and validate lane values
# ---------------------------------------------------------------------------


def test_canonicalize_status_row_normalizes_lane_alias_doing_to_in_progress() -> None:
    """from_lane alias 'doing' is normalized to 'in_progress' in the output row."""
    fixture = _load_fixture("10_lane_alias_normalize.json")
    actual = _run_fixture(fixture)
    expected = fixture["expected"]
    assert actual["row"] is not None
    assert actual["row"]["from_lane"] == "in_progress"  # type: ignore[index]
    assert actual["actions"] == expected["actions"]
    assert actual["error"] == expected["error"]


def test_canonicalize_status_row_errors_on_unknown_to_lane() -> None:
    """A row with an unrecognized to_lane value is rejected with an error."""
    fixture = _load_fixture("11_unknown_lane_error.json")
    actual = _run_fixture(fixture)
    expected = fixture["expected"]
    assert actual["row"] is None
    assert actual["error"] == expected["error"]
    assert "flying" in (actual["error"] or "")


# ---------------------------------------------------------------------------
# Boundary case — fully canonical row passes through with no mutations
# ---------------------------------------------------------------------------


def test_canonicalize_status_row_passes_canonical_row_unchanged() -> None:
    """A fully-canonical row needs no transformations; actions list is empty."""
    fixture = _load_fixture("12_canonical_row.json")
    actual = _run_fixture(fixture)
    expected = fixture["expected"]
    assert actual["row"] == expected["row"]
    assert actual["actions"] == []
    assert actual["error"] is None
