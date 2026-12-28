"""Test-only seeding of a Mission's work-package status: the one seed seam.

Tests that need work-package status to exist before the behaviour under test runs
seed it here, never by writing ``status.events.jsonl`` themselves. Today the seam
appends rows to the Mission's local status log through ``status.store``'s atomic
primitive (production writes the log only through the status FSM,
``emit_status_transition`` / ``BookkeepingTransaction``, which persists through the
same primitive). The seam centralises the local write, so that when Core takes
work-package status from the Events services the seeding calls themselves need not
change. Many callers still change then: a test that hand-builds rows in today's log
shape, adds or commits the log by path (``git add .../status.events.jsonl``), reads it
by path, or rewrites it (:func:`replace_status_rows`) depends on the local file and is
reworked with it.

Entry points, by what the test holds:

* :func:`seed_status_events` / :func:`seed_status_event` take ``StatusEvent`` objects.
* :func:`seed_status_rows` takes raw rows in the shape the status log holds today.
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

from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from specify_cli.status import store
from specify_cli.status.models import StatusEvent

__all__ = ["replace_status_rows", "seed_status_event", "seed_status_events", "seed_status_rows"]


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

    An incumbent-ledger helper only, for fixtures that rewrite rows they seeded earlier;
    the append-only Events ledger has no rewrite, so the ledger substitution removes it
    and its callers seed their final rows up front. A fixture that only adds rows uses
    :func:`seed_status_rows`.

    Not atomic: the existing log is unlinked, then the rows are appended. A symlinked
    log is therefore removed, not refused. Empty *rows* raise ``ValueError``: a caller
    that wants no log deletes the file itself.
    """
    materialized = [dict(row) for row in rows]
    if not materialized:
        raise ValueError("replace_status_rows needs at least one row; delete the log to leave none")
    (feature_dir / store.EVENTS_FILENAME).unlink(missing_ok=True)
    seed_status_rows(feature_dir, materialized)
