"""Mission write primitive (concurrent-mission-writers WP01, #5819)."""

from __future__ import annotations

import subprocess
import threading
from pathlib import Path

import pytest

import specify_cli.coordination.status_transition as st
import specify_cli.status.mission_write as mw
from specify_cli.status import locked_rewrite_text, mission_write_lock
from specify_cli.status.locking import (
    FeatureStatusLockTimeoutError,
    _get_thread_locks,
    feature_status_lock_path,
    holds_status_lock,
)

pytestmark = [pytest.mark.unit, pytest.mark.git_repo]

MISSION_DIRNAME = "demo-mission-01ABCDEF"


def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True).stdout


def _commit_all(root: Path, message: str) -> None:
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", message)


def _init_repo(root: Path) -> Path:
    feature_dir = root / "kitty-specs" / MISSION_DIRNAME
    feature_dir.mkdir(parents=True)
    _git(root, "init", "-q", "-b", "main")
    _git(root, "config", "user.email", "t@example.com")
    _git(root, "config", "user.name", "t")
    return feature_dir


@pytest.fixture
def root(tmp_path: Path) -> Path:
    return tmp_path / "repo"


@pytest.fixture
def mission(root: Path) -> Path:
    feature_dir = _init_repo(root)
    (feature_dir / "spec.md").write_text("# demo\n", encoding="utf-8")
    _commit_all(root, "seed")
    return feature_dir


def test_holds_status_lock_follows_the_calling_threads_hold(mission: Path, root: Path) -> None:
    lock_path = feature_status_lock_path(root, MISSION_DIRNAME)
    other_path = feature_status_lock_path(root, "other-mission-01ZZZZZZ")

    assert not holds_status_lock(lock_path)
    with mission_write_lock(mission, repo_root=root):
        assert holds_status_lock(lock_path)
        assert not holds_status_lock(other_path)
        seen_elsewhere: list[bool] = []
        thread = threading.Thread(target=lambda: seen_elsewhere.append(holds_status_lock(lock_path)))
        thread.start()
        thread.join()
        assert seen_elsewhere == [False], "another thread does not hold it"
    assert not holds_status_lock(lock_path)


# --- lock ---------------------------------------------------------------------


def test_mission_write_lock_is_the_status_lock_file_and_reentrant(mission: Path, root: Path) -> None:
    key = str(feature_status_lock_path(root, MISSION_DIRNAME))
    with mission_write_lock(mission, repo_root=root) as outer, mission_write_lock(mission, repo_root=root) as inner:
        assert outer == inner == Path(key)
        assert key in _get_thread_locks()
        with st.coord_status_lock(root, mission) as coord:
            assert coord == Path(key)
    assert key not in _get_thread_locks()


# --- locked_rewrite_text ----------------------------------------------------------------------


def test_locked_rewrite_text_reads_and_writes_under_the_lock(mission: Path, root: Path) -> None:
    target = mission / "tasks.md"
    key = str(feature_status_lock_path(root, MISSION_DIRNAME))
    seen: list[tuple[bool, str | None]] = []

    def _transform(current: str | None) -> str:
        seen.append((key in _get_thread_locks(), current))
        return (current or "") + "line\n"

    assert locked_rewrite_text(target, _transform, feature_dir=mission, repo_root=root) == "line\n"
    assert locked_rewrite_text(target, _transform, feature_dir=mission, repo_root=root) == "line\nline\n"
    assert seen == [(True, None), (True, "line\n")]
    assert target.read_text(encoding="utf-8") == "line\nline\n"


def test_locked_rewrite_text_skips_the_write_when_unchanged(mission: Path, root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = mission / "tasks.md"
    target.write_text("same\n", encoding="utf-8")
    monkeypatch.setattr(mw, "atomic_write", lambda *a, **k: pytest.fail("rewrote an unchanged file"))
    assert locked_rewrite_text(target, lambda current: current or "", feature_dir=mission, repo_root=root) == "same\n"


def test_two_threads_rewriting_one_file_lose_no_update(mission: Path, root: Path) -> None:
    target = mission / "tasks.md"
    inside = threading.Event()
    release = threading.Event()
    results: list[str] = []

    def _first(current: str | None) -> str:
        inside.set()
        assert release.wait(10), "second writer never queued"
        return (current or "") + "A\n"

    def _run_first() -> None:
        results.append(locked_rewrite_text(target, _first, feature_dir=mission, repo_root=root))

    def _run_second() -> None:
        results.append(locked_rewrite_text(target, lambda current: (current or "") + "B\n", feature_dir=mission, repo_root=root))

    t1 = threading.Thread(target=_run_first)
    t1.start()
    assert inside.wait(10)
    t2 = threading.Thread(target=_run_second)
    t2.start()
    release.set()
    t1.join(10)
    t2.join(10)
    assert target.read_text(encoding="utf-8") == "A\nB\n"


def test_a_contended_lock_times_out_naming_the_lock(mission: Path, root: Path) -> None:
    held = threading.Event()
    done = threading.Event()

    def _holder() -> None:
        with mission_write_lock(mission, repo_root=root):
            held.set()
            done.wait(10)

    thread = threading.Thread(target=_holder)
    thread.start()
    try:
        assert held.wait(10)
        with pytest.raises(FeatureStatusLockTimeoutError) as raised, mission_write_lock(mission, repo_root=root, timeout=0.2):
            pass
        assert raised.value.error_code == "STATUS_LOCK_HELD"
    finally:
        done.set()
        thread.join(10)
