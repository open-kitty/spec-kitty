"""Test-only seeding of a Mission's work-package status: the one seed seam.

Tests that need work-package status to exist before the behaviour under test runs
seed it here, never by writing ``status.events.jsonl`` themselves. Today the seam
appends rows to the Mission's local status log through ``status.store``'s atomic
primitive (production writes the log only through the status FSM,
``emit_status_transition`` / ``BookkeepingTransaction``, which persists through the
same primitive). When Core takes work-package status from the Events services, only
this module's bodies change; a test that seeds through it does not.

Entry points, by what the test holds:

* :func:`seed_status_events` / :func:`seed_status_event` take ``StatusEvent`` objects.
* :func:`seed_status_rows` takes raw rows, in the shape :func:`transition_row` builds
  (or a test's own dict where a member the factory does not name matters to it).
* :func:`replace_status_rows` makes the seeded state exactly the given rows, for a
  fixture that amends rows it seeded earlier (restamps an approval, drops a member).
  The Events ledger is append-only, so these callers are the ones the ledger
  substitution must rework: each must seed its final rows up front instead.

The atomic path replaces the file (new inode, mode 0600), adds a trailing
newline to an existing log that lacks one, writes LF-framed lines, and refuses a
symlinked log with ``StoreError``. It appends to a log that already exists.
Do not seed into a log whose raw bytes the test asserts on: a test about the log's
bytes, framing or corruption handling tests the incumbent store, not seeded state,
and writes the file itself.
"""

from __future__ import annotations

import itertools
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from specify_cli.status import store
from specify_cli.status.models import StatusEvent

__all__ = ["replace_status_rows", "seed_status_event", "seed_status_events", "seed_status_rows", "transition_row"]

#: Rows that name no time get one on this day, a second apart, so consecutive rows sort in the order built.
_BASE_DAY = "2026-01-01"
_SEQUENCE = itertools.count()


def seed_status_events(feature_dir: Path, events: Iterable[StatusEvent]) -> None:
    """Append *events* to ``feature_dir``'s status log as one atomic write."""
    store.append_events_atomic(feature_dir, list(events))


def seed_status_event(feature_dir: Path, event: StatusEvent) -> None:
    """Append one *event* to ``feature_dir``'s status log atomically."""
    seed_status_events(feature_dir, [event])


def seed_status_rows(feature_dir: Path, rows: Iterable[Mapping[str, Any]]) -> None:
    """Append raw status *rows* to ``feature_dir``'s status log as one atomic write.

    Each row is serialized by ``store.serialize_event_line`` (sorted keys). The
    Mission directory is created when missing. An empty *rows* writes nothing and
    creates no log.
    """
    store.append_raw_rows_atomic(feature_dir / store.EVENTS_FILENAME, [dict(row) for row in rows])


def replace_status_rows(feature_dir: Path, rows: Iterable[Mapping[str, Any]]) -> None:
    """Make ``feature_dir``'s seeded status exactly *rows*, discarding any rows seeded before.

    For fixtures that rewrite rows they seeded earlier; a fixture that only adds rows
    uses :func:`seed_status_rows`. An empty *rows* leaves no log.
    """
    (feature_dir / store.EVENTS_FILENAME).unlink(missing_ok=True)
    seed_status_rows(feature_dir, rows)


def _next_at() -> str:
    minutes, seconds = divmod(next(_SEQUENCE) % 86_400, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{_BASE_DAY}T{hours:02d}:{minutes:02d}:{seconds:02d}+00:00"


def _event_id(sequence: int) -> str:
    """A 26-character ULID-shaped id, unique within the process."""
    return f"01TEST{sequence:020d}"


def transition_row(
    wp_id: str,
    from_lane: str | None,
    to_lane: str,
    *,
    at: str | None = None,
    actor: str = "test",
    force: bool = False,
    reason: str | None = None,
    definition: Mapping[str, str] | None = None,
    **extra: Any,
) -> dict[str, Any]:
    """One work-package transition row in the shape Core's status log holds today.

    The same shape and signature as the status-row factory of the S1b-alpha guard
    work (``tests/_support/status_rows.py::transition_row``); once that lands, this
    becomes a re-export of it. A row that names no ``at`` gets a fixed, increasing
    time, so rows sort in the order built. ``definition`` (the recorded lifecycle
    reference) is accepted for that factory's signature and not written: Core's rows
    carry none until it adopts Events 13. ``extra`` adds or overrides any other
    member (``mission_slug``, ``evidence``, ``policy_metadata``, ...).
    """
    del definition
    row: dict[str, Any] = {
        "event_id": _event_id(next(_SEQUENCE)),
        "wp_id": wp_id,
        "from_lane": from_lane,
        "to_lane": to_lane,
        "at": at or _next_at(),
        "actor": actor,
        "force": force,
        "execution_mode": "worktree",
        "reason": reason,
        "review_ref": None,
        "evidence": None,
        "policy_metadata": None,
    }
    row.update(extra)
    return row
