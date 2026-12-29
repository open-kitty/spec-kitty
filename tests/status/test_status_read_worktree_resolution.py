"""``get_status_read_root()`` names the checkout a read-only status command works in (#984).

From inside a linked worktree it is that worktree, from the main checkout the main repository root. The status
itself is the Mission's ledger, so both checkouts read the same one.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from specify_cli.core.paths import get_status_read_root
from specify_cli.status import read_events
from tests._support.status_seed import seed_status_rows

pytestmark = pytest.mark.git_repo

_MISSION = Path("kitty-specs") / "test-mission"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _init_git_repo(path: Path) -> None:
    """Initialise a minimal git repository at *path* with an initial commit."""
    subprocess.run(["git", "init", str(path)], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(path), "config", "user.email", "test@test.com"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(path), "config", "user.name", "Test"], check=True, capture_output=True)
    # Need at least one commit so worktree add works
    readme = path / "README.md"
    readme.write_text("# Test\n")
    subprocess.run(["git", "-C", str(path), "add", "."], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(path), "commit", "-m", "init"], check=True, capture_output=True)


def _add_worktree(main_path: Path, worktree_path: Path, branch: str) -> None:
    """Add a git worktree at *worktree_path* on a new *branch*."""
    subprocess.run(
        ["git", "-C", str(main_path), "worktree", "add", "-b", branch, str(worktree_path)],
        check=True,
        capture_output=True,
    )


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def two_worktree_setup(tmp_path: Path) -> dict[str, Path]:
    """A main checkout and one linked worktree, both holding the committed ``meta.json`` of one Mission."""
    main = tmp_path / "main"
    main.mkdir()
    _init_git_repo(main)
    (main / ".kittify").mkdir()  # so locate_project_root() recognises this as a project root
    mission_dir = main / _MISSION
    mission_dir.mkdir(parents=True)
    (mission_dir / "meta.json").write_text('{"mission_id": "01KTW0TREE0000000000000000", "mission_slug": "test-mission"}\n', encoding="utf-8")
    subprocess.run(["git", "-C", str(main), "add", "-A"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(main), "commit", "-m", "add test mission"], check=True, capture_output=True)

    worktree = tmp_path / "worktree"
    _add_worktree(main, worktree, "kitty/test-lane-a")
    return {"main": main, "worktree": worktree}


# ---------------------------------------------------------------------------
# T028: get_status_read_root() unit tests
# ---------------------------------------------------------------------------


class TestGetStatusReadRoot:
    """Unit tests for the get_status_read_root() helper (FR-013, FR-014)."""

    def test_main_repo_returns_main_root(self, two_worktree_setup: dict[str, Path]) -> None:
        """From the main checkout, get_status_read_root() returns the main root."""
        main: Path = two_worktree_setup["main"]
        result = get_status_read_root(main)
        assert result == main.resolve()

    def test_worktree_returns_worktree_root(self, two_worktree_setup: dict[str, Path]) -> None:
        """From a linked worktree, get_status_read_root() returns the *worktree* root.

        This is the core of FR-013: the resolver must NOT follow the .git file
        back to the main repo when resolving a read-only path from a worktree.
        """
        worktree: Path = two_worktree_setup["worktree"]
        result = get_status_read_root(worktree)
        assert result == worktree.resolve()

    def test_worktree_root_differs_from_main_root(self, two_worktree_setup: dict[str, Path]) -> None:
        """Worktree root must differ from main root (not collapsed to main)."""
        main: Path = two_worktree_setup["main"]
        worktree: Path = two_worktree_setup["worktree"]
        main_result = get_status_read_root(main)
        wt_result = get_status_read_root(worktree)
        assert main_result != wt_result

    def test_subdirectory_of_worktree_returns_worktree_root(self, two_worktree_setup: dict[str, Path]) -> None:
        """Starting from a subdirectory inside the worktree also returns the worktree root."""
        worktree: Path = two_worktree_setup["worktree"]
        subdir = worktree / "src" / "some" / "package"
        subdir.mkdir(parents=True, exist_ok=True)
        result = get_status_read_root(subdir)
        assert result == worktree.resolve()

    def test_non_git_directory_falls_back_gracefully(self, tmp_path: Path) -> None:
        """Outside any git repo, get_status_read_root() falls back without crashing."""
        plain_dir = tmp_path / "plain"
        plain_dir.mkdir()
        # get_main_repo_root falls back to returning the resolved cwd,
        # so we just verify no exception is raised.
        try:
            result = get_status_read_root(plain_dir)
        except Exception as exc:  # noqa: BLE001
            pytest.fail(f"get_status_read_root() raised unexpectedly: {exc}")
        # Result is a Path — may be the fallback cwd
        assert isinstance(result, Path)


def test_both_checkouts_read_the_one_ledger(two_worktree_setup: dict[str, Path]) -> None:
    """A move recorded from the main checkout is read from the worktree, which was cut before it."""
    seed_status_rows(
        get_status_read_root(two_worktree_setup["main"]) / _MISSION,
        [{"wp_id": "WP01", "from_lane": "planned", "to_lane": "in_progress", "at": "2026-05-12T10:00:00+00:00", "actor": "claude", "execution_mode": "worktree"}],
    )

    from_worktree = read_events(get_status_read_root(two_worktree_setup["worktree"]) / _MISSION)

    assert from_worktree == read_events(two_worktree_setup["main"] / _MISSION)
    assert [str(event.to_lane) for event in from_worktree] == ["planned", "in_progress"]
