"""Writer serialization pins (fsm-write-path-integrity WP01, US1 / SC-001 / SC-008).

A move is decided from the state the writer read under the Mission status lock, so every writer family of
work-package status is pinned to record only while it holds that lock.

(The retrospective lifecycle appender, the original reproduction vehicle for the
race, records its own Mission rows, authored-states WP15.)
"""

from __future__ import annotations

import contextlib
import json
import subprocess
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

# Part 2 -- SC-008 lock-held assertions, one per writer family (see below).
from runtime.next.event_bridge import WorkPackageTransition
from specify_cli.coordination.transaction import (
    BookkeepingTransaction,
)
from specify_cli.events.service_bridge import ServiceEventBridge
from specify_cli.status import (
    TransitionRequest,
    WPInnerStateDelta,
    emit_inner_state_changed,
    emit_status_transition,
)
from specify_cli.status.emit import build_status_event, emit_status_transition_batch
from specify_cli.status.locking import _get_thread_locks
from specify_cli.status.models import StatusEvent
from tests._support.mission_definition import ensure_recorded_lifecycle
from tests.status.conftest import seed_wp_to_planned

pytestmark = [pytest.mark.unit, pytest.mark.git_repo]

MID8 = "01J6XW9K"
MISSION_ID = "01J6XW9K00000000000000000P"
# The slug embeds the mid8 so the transaction dir name equals the slug
# (``_mission_specs_dir_name`` is idempotent on an embedded suffix). This
# isolates the rollback race from the lock-key convention (FR-004, T006),
# which has its own pin in ``tests/status/test_locking_key.py``.
MISSION_SLUG = f"writer-serialization-{MID8}"
FEATURE_DIRNAME = MISSION_SLUG
COORD_BRANCH = f"kitty/mission-{MISSION_SLUG}"


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """Tmp repo with a modern coordination-topology mission seeded."""
    r = tmp_path / "repo"
    r.mkdir()
    _git(r, "init", "-q", "-b", "main")
    _git(r, "config", "user.email", "t@example.com")
    _git(r, "config", "user.name", "Test")
    _git(r, "config", "commit.gpgsign", "false")
    feature_dir = r / "kitty-specs" / FEATURE_DIRNAME
    feature_dir.mkdir(parents=True)
    (feature_dir / "meta.json").write_text(
        json.dumps(
            {
                "mission_id": MISSION_ID,
                "mission_slug": MISSION_SLUG,
                "target_branch": "main",
                "coordination_branch": COORD_BRANCH,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    ensure_recorded_lifecycle(feature_dir)
    _git(r, "add", "kitty-specs")
    _git(r, "commit", "-q", "-m", "seed mission")
    _git(r, "branch", COORD_BRANCH)
    return r


def _make_event(wp_id: str, to_lane: str = "claimed") -> StatusEvent:
    return build_status_event(
        mission_slug=MISSION_SLUG,
        mission_id=MISSION_ID,
        wp_id=wp_id,
        from_lane="planned",
        to_lane=to_lane,
        actor="implementer-ivan",
    )


def _acquire(repo: Path) -> Any:
    return BookkeepingTransaction.acquire(
        repo_root=repo,
        mission_id=MISSION_ID,
        mission_slug=MISSION_SLUG,
        mid8=MID8,
        destination_ref=COORD_BRANCH,
        operation="writer-serialization",
    )


# ---------------------------------------------------------------------------
# Part 2 -- SC-008: a lock-held assertion for every writer family
# ---------------------------------------------------------------------------
#
# Census (data-model.md section 2, FR-001): (1) emit single + inner-state,
# (2) lifecycle appender, (3) BookkeepingTransaction, (4) retrospective
# run-terminus, (5) retrospective lifecycle (left: Events ledger rows; families 6 and 7, the
# verdict-provenance and runtime-state backfills, are retired) -- plus the batch door (FR-018, WP02) -- and the
# WP07 addendum found by WP03's writes gate: (8) decision-point rows (retired in
# WP15: they go to the Events services). Family (9), the legacy whole-log rebuild
# (``migration/rebuild_state.py``), was retired with its module.
#
# Every write goes through the write-service client; the recorder snapshots this thread's held
# locks at that moment and requires ``<feature_dir.name>.status.lock`` among them.


_SEEDING = threading.local()


@contextlib.contextmanager
def _unrecorded() -> Iterator[None]:
    """Hide fixture-seeding writes from every ``_HeldLocksAtWrite`` recorder."""
    _SEEDING.active = True
    try:
        yield
    finally:
        _SEEDING.active = False


class _HeldLocksAtWrite:
    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.snapshots: list[tuple[Path, set[str]]] = []
        original = ServiceEventBridge.record_work_package_transition

        def _record(bridge: ServiceEventBridge, transition: WorkPackageTransition) -> Any:
            if not getattr(_SEEDING, "active", False):
                self.snapshots.append((transition.write_location, set(_get_thread_locks())))
            return original(bridge, transition)

        monkeypatch.setattr(ServiceEventBridge, "record_work_package_transition", _record)

    def assert_locked_for(self, feature_dir: Path) -> None:
        writes = [held for directory, held in self.snapshots if directory == feature_dir]
        assert writes, f"no status write observed for {feature_dir}"
        expected_name = f"{feature_dir.name}.status.lock"
        for held in writes:
            assert any(Path(lock).name == expected_name for lock in held), f"{feature_dir} was written without holding {expected_name}; held={sorted(held)}"


def _git_sandbox(tmp_path: Path) -> Path:
    """Make ``tmp_path`` a checkout: production mission trees always have a git
    root, and family 2's ``_lifecycle_write_lock`` deliberately degrades to
    ``nullcontext()`` when no root resolves (documented per-site choice)."""
    if not (tmp_path / ".git").exists():
        _git(tmp_path, "init", "-q", "-b", "main")
    return tmp_path


def _flat_mission(tmp_path: Path, name: str = "family-pin-01AAAAAA") -> Path:
    fd = _git_sandbox(tmp_path) / "kitty-specs" / name
    fd.mkdir(parents=True)
    # Fixture seeding is setup, not the writer under test: keep it invisible to
    # the recorder so ``assert_locked_for`` still proves the family itself wrote.
    with _unrecorded():
        seed_wp_to_planned(fd, "WP01", slug=name)
    return fd


def _family_1_emit_single(tmp_path: Path) -> Path:
    fd = _flat_mission(tmp_path)
    emit_status_transition(TransitionRequest(feature_dir=fd, mission_slug=fd.name, wp_id="WP01", to_lane="claimed", actor="pin"))
    return fd


def _family_1_inner_state(tmp_path: Path) -> Path:
    fd = _flat_mission(tmp_path)
    emit_inner_state_changed(fd, "WP01", WPInnerStateDelta(shell_pid=4242), actor="pin", mission_slug=fd.name)
    return fd


@pytest.mark.parametrize(
    "family",
    [
        pytest.param(_family_1_emit_single, id="1-emit-single"),
        pytest.param(_family_1_inner_state, id="1-inner-state"),
    ],
)
def test_family_writes_only_while_holding_its_mission_lock(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    family: Any,
) -> None:
    recorder = _HeldLocksAtWrite(monkeypatch)
    feature_dir = family(tmp_path)
    recorder.assert_locked_for(feature_dir)


def test_family_3_transaction_writes_only_while_holding_its_mission_lock(
    repo: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seed_wp_to_planned(repo / "kitty-specs" / FEATURE_DIRNAME, "WP01", slug=MISSION_SLUG)
    recorder = _HeldLocksAtWrite(monkeypatch)
    with _acquire(repo) as txn:
        txn.append_event(_make_event("WP01"))
        txn.commit("status: family 3 pin")
    recorder.assert_locked_for(txn.feature_dir)


def test_batch_door_writes_only_while_holding_its_mission_lock(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recorder = _HeldLocksAtWrite(monkeypatch)
    fd = _flat_mission(tmp_path)
    emit_status_transition_batch([TransitionRequest(feature_dir=fd, mission_slug=fd.name, wp_id="WP01", to_lane="claimed", actor="pin")])
    recorder.assert_locked_for(fd)


def test_recorder_rejects_a_family_that_only_seeds(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Planted negative: a no-op family (fixture seed only) must not pass vacuously."""
    recorder = _HeldLocksAtWrite(monkeypatch)
    fd = _flat_mission(tmp_path)
    with pytest.raises(AssertionError, match="no status write observed"):
        recorder.assert_locked_for(fd)
