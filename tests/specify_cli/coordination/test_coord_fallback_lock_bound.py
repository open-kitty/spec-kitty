"""The coordination write's take of the Mission status lock is bounded (NFR-001 amendment, PR #3922 landing fold).

A move is decided from the state read under the lock, so the write waits for the holder; a holder that never
lets go must end in a structured ``FeatureStatusLockTimeoutError`` naming the lock file and the holder, not in a hang.
"""

from __future__ import annotations

import json
import subprocess
import threading
from pathlib import Path

import pytest

from specify_cli.coordination import status_transition as st
from specify_cli.status.locking import (
    FeatureStatusLockTimeoutError,
    feature_status_lock,
    feature_status_lock_path,
)
from specify_cli.status.models import Lane, TransitionRequest
from specify_cli.status.store import read_events
from tests._support.mission_definition import ensure_recorded_lifecycle
from tests.status.conftest import seed_wp_to_planned

pytestmark = [pytest.mark.unit, pytest.mark.git_repo]

MISSION_SLUG = "coord-fallback-lock-bound"
MID8 = "01M1LKBD"
MISSION_ID = "01M1LKBD000000000000000000"
MISSION_DIRNAME = f"{MISSION_SLUG}-{MID8}"
COORD_BRANCH = f"kitty/mission-{MISSION_DIRNAME}"


def _git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=repo, check=check, capture_output=True, text=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "repo"
    r.mkdir()
    _git(r, "init", "-q", "-b", "main")
    _git(r, "config", "user.email", "t@example.invalid")
    _git(r, "config", "user.name", "Test")
    _git(r, "config", "commit.gpgsign", "false")
    feature_dir = r / "kitty-specs" / MISSION_DIRNAME
    feature_dir.mkdir(parents=True)
    meta = {
        "mission_slug": MISSION_SLUG,
        "mission_id": MISSION_ID,
        "mid8": MID8,
        "coordination_branch": COORD_BRANCH,
    }
    (feature_dir / "meta.json").write_text(json.dumps(meta) + "\n", encoding="utf-8")
    ensure_recorded_lifecycle(feature_dir)
    _git(r, "add", "kitty-specs")
    _git(r, "commit", "-q", "-m", "seed mission")
    _git(r, "branch", COORD_BRANCH)
    return r


def _request(repo: Path) -> TransitionRequest:
    return TransitionRequest(
        feature_dir=repo / "kitty-specs" / MISSION_DIRNAME,
        mission_slug=MISSION_SLUG,
        wp_id="WP01",
        to_lane="claimed",
        actor="coord-fallback-lock-bound-test",
        repo_root=repo,
    )


def _seed_planned_on_coord(repo: Path) -> None:
    """WP01 is planned in the Mission's ledger."""
    seed_wp_to_planned(repo / "kitty-specs" / MISSION_DIRNAME, "WP01", slug=MISSION_SLUG)


def _force_fallback_path(monkeypatch: pytest.MonkeyPatch) -> None:
    """Take the ``_transaction_topology_available`` False arm (FR-004 row 7)."""
    monkeypatch.setattr(st, "_transaction_topology_available", lambda *_args, **_kwargs: False)


def test_coord_fallback_lock_take_is_bounded(
    repo: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A contended lock times out with a structured error instead of hanging."""
    _seed_planned_on_coord(repo)
    _force_fallback_path(monkeypatch)
    # Fast bound so the test does not actually wait the real production
    # duration: the call site imports the constant by name into its own
    # module namespace, so it must be patched there, not on `status.locking`.
    monkeypatch.setattr(st, "BOUNDED_STATUS_LOCK_TIMEOUT_SECONDS", 0.2)

    lock_path = feature_status_lock_path(repo, MISSION_DIRNAME)
    ready = threading.Event()
    release = threading.Event()

    def _hold() -> None:
        with feature_status_lock(repo, MISSION_DIRNAME, timeout=5):
            ready.set()
            release.wait(timeout=10)

    holder = threading.Thread(target=_hold, name="coord-fallback-lock-holder")
    holder.start()
    try:
        assert ready.wait(timeout=5), "holder thread never acquired the lock"
        with pytest.raises(FeatureStatusLockTimeoutError) as excinfo:
            st.emit_status_transition_transactional(_request(repo))
    finally:
        release.set()
        holder.join(timeout=10)

    assert not holder.is_alive()
    message = str(excinfo.value)
    assert str(lock_path) in message
    assert "coord-fallback-lock-holder" in message or "held by pid" in message
    # Nothing was recorded while the holder owned the lock.
    assert [event.to_lane for event in read_events(repo / "kitty-specs" / MISSION_DIRNAME)] == [Lane.PLANNED]


def test_coord_fallback_lock_take_still_succeeds_uncontended(
    repo: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sanity: a finite bound does not turn an uncontended take into a failure."""
    _seed_planned_on_coord(repo)
    _force_fallback_path(monkeypatch)
    monkeypatch.setattr(st, "BOUNDED_STATUS_LOCK_TIMEOUT_SECONDS", 0.2)

    event = st.emit_status_transition_transactional(_request(repo))
    assert event.to_lane == Lane.CLAIMED
