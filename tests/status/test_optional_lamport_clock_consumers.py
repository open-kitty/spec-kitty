"""Core consumers of the optional ``Event.lamport_clock`` are clock-agnostic.

Issue #6414 (parent epic #6411). ``spec-kitty-events`` 11.0.0 made
``Event.lamport_clock`` optional and turned ``status_event_sort_key`` into a
4-tuple. Core imports none of that ordering surface: status is served in ledger
order, and only the merge of an earlier release's committed log orders rows, by
wall clock. This module pins both claims, so the
audit recorded in ``docs/development/reference/optional-lamport-clock-consumers.md``
cannot quietly become false.

Each test name appears in that page's consumer table as its proof.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from specify_cli.status.event_log_merge import merge_event_payloads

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


def test_merge_event_payloads_ignores_clock() -> None:
    """The event-log merge orders by ``(at, event_id)`` and keeps every row key."""
    early = {"event_id": "01JAAAA0000000000000000030", "at": "2026-01-01T00:00:00+00:00", "lamport_clock": 9}
    late = {"event_id": "01JAAAA0000000000000000031", "at": "2026-01-01T00:01:00+00:00", "lamport_clock": 1}

    merged = merge_event_payloads([late], [early])

    assert [row["event_id"] for row in merged] == [early["event_id"], late["event_id"]]
    assert [row["lamport_clock"] for row in merged] == [9, 1]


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
