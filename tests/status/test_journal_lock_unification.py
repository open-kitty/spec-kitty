"""F2-T1: lock/WAL unification between the locked ``StatusEvent`` writer
(``status/emit.py``) and the previously-unlocked lifecycle appenders
(``status/lifecycle_events.py``).

Regression coverage for the lost-write race documented in
``m1-contract-drafts/F2.md`` section 2.2: ``store._append_serialized_atomic``
(locked, temp-write+rename) and ``lifecycle_events._atomic_append``
(unlocked, plain ``O_APPEND``) both wrote the same
``status.events.jsonl`` file without
coordinating, so a concurrent locked writer could silently clobber an
unlocked writer's just-appended line.

Test IDs below map to F2.md section 4's negative/fault/race/compatibility
matrix. The Mission-scoped lifecycle appender those cases raced (K2, C1, CO1, CO2, CO4, FT1,
WAL1) is gone: Mission lifecycle rows are written through the Events services (WP15), and CO3
(the project-level lock against the mission lock) left with the project-level log and its one
row, ProjectInitialized (Decision Moment 01MASGC2E0CR4T75DPBNMESCCK); so only the shared
primitive case remains (K1). (CL2 pinned the local projection
against the persisted host LamportClock; that clock died with the sync
transport in issue #5, so the independence property it guarded holds vacuously.)
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]


def _git_init(path: Path) -> None:
    """Minimal git init for test fixtures that need a real git root."""
    subprocess.run(
        ["git", "init", "-q", "-b", "main", str(path)],
        check=True,
        capture_output=True,
    )


import specify_cli.status.store as status_store
from specify_cli.status.store import (
    append_raw_rows_atomic,
)


_MISSION_SLUG = "journal-lock-unification"


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    _git_init(tmp_path)
    (tmp_path / ".kittify").mkdir()
    return tmp_path


@pytest.fixture()
def feature_dir(repo: Path) -> Path:
    fd = repo / "kitty-specs" / _MISSION_SLUG
    fd.mkdir(parents=True)
    return fd


# ---------------------------------------------------------------------------
# append_raw_rows_atomic (public, path-parameterized) -- promotion checks
# ---------------------------------------------------------------------------


def test_append_raw_rows_atomic_is_public_and_path_parameterized(
    tmp_path: Path,
) -> None:
    """The public wrapper writes to an explicit path, not a feature_dir-
    derived one (F2.md section 3.1 item 3): the caller names the file."""
    target = tmp_path / "elsewhere" / "rows.jsonl"
    append_raw_rows_atomic(target, [{"event_type": "X", "a": 1}])
    lines = target.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0])["event_type"] == "X"


def test_append_raw_rows_atomic_matches_existing_status_events_behavior(
    tmp_path: Path,
) -> None:
    """Same primitive, same on-disk shape as the pre-existing private
    _append_serialized_atomic used for StatusEvent rows (behavior-
    preserving promotion, F2.md section 3.3)."""
    feature_dir = tmp_path
    path = feature_dir / status_store.EVENTS_FILENAME
    append_raw_rows_atomic(path, [{"b": 2, "a": 1}])
    # sanitize_event_for_log + sort_keys=True -> deterministic key order
    raw = path.read_text(encoding="utf-8").strip()
    assert json.loads(raw) == {"a": 1, "b": 2}
    assert list(raw) == list(json.dumps({"a": 1, "b": 2}, sort_keys=True))


# ---------------------------------------------------------------------------
# K1/K2 -- kill/crash mid-write leaves the original untouched
# ---------------------------------------------------------------------------


def test_k1_fsync_failure_leaves_original_untouched(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "status.events.jsonl"
    append_raw_rows_atomic(path, [{"event_type": "First", "n": 1}])
    original = path.read_text(encoding="utf-8")

    def _raise_fsync(_fd: int) -> None:
        raise OSError("simulated kill before fsync")

    monkeypatch.setattr(status_store.os, "fsync", _raise_fsync)

    with pytest.raises(OSError, match="simulated kill before fsync"):
        append_raw_rows_atomic(path, [{"event_type": "Second", "n": 2}])

    assert path.read_text(encoding="utf-8") == original
    assert list(tmp_path.glob(".status.events.jsonl.*.tmp")) == []


# ---------------------------------------------------------------------------
# C1 -- crash before replace leaves original untouched, soft-fail contract
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# CO1 -- THE regression test for the lost-write race
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# FT1/FT2 -- flat-truth precedence unaffected by rehoming
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# WAL1 -- fsync/replace ordering for the rehomed writer
# ---------------------------------------------------------------------------
