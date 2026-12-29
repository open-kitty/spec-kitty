"""Core consumers of the optional ``Event.lamport_clock`` are clock-agnostic.

Issue #6414 (parent epic #6411). ``spec-kitty-events`` 11.0.0 made
``Event.lamport_clock`` optional and turned ``status_event_sort_key`` into a
4-tuple. Core imports none of that ordering surface: status is served in ledger
order. This module pins that claim, so the
audit recorded in ``docs/development/reference/optional-lamport-clock-consumers.md``
cannot quietly become false.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = pytest.mark.fast

#: Identifiers the audit page must account for. Kept here (not in the page) so the
#: guard is a test, not a prose promise.
_AUDITED_IDENTIFIERS = (
    "lamport_clock",
    "status_event_sort_key",
    "canonical_order_key",
    "node_order_key",
    "total_order_key",
    "work_replay",
)

_REPO_ROOT = Path(__file__).resolve().parents[2]
_AUDIT_PAGE = _REPO_ROOT / "docs/development/reference/optional-lamport-clock-consumers.md"


def test_inventory_lists_every_core_consumer() -> None:
    """A new clock/ordering reference in ``src/`` fails until the audit page lists it."""
    src_root = _REPO_ROOT / "src"
    assert src_root.is_dir(), f"expected a source tree at {src_root}"

    hits: dict[str, set[str]] = {}
    for path in sorted(src_root.rglob("*.py")):
        text = path.read_text(encoding="utf-8", errors="ignore")
        found = {identifier for identifier in _AUDITED_IDENTIFIERS if identifier in text}
        if found:
            hits[path.relative_to(_REPO_ROOT).as_posix()] = found

    assert hits, "expected at least one core reference to the audited identifiers"

    page = _AUDIT_PAGE.read_text(encoding="utf-8")
    unlisted = sorted(path for path in hits if path not in page)
    assert not unlisted, (
        "these core files reference the optional Lamport clock or the events ordering "
        "surface but are not in the audit page: "
        f"{unlisted}. Add a row with a verdict and a proof to {_AUDIT_PAGE.as_posix()}."
    )
