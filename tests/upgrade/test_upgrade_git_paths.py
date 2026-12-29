"""Real-git coverage: upgrade and migration sites read git paths losslessly.

Mission git-paths-are-data (#5392/#5400). Every test builds a temporary
repository and never mocks git. A space or a non-ASCII name is what ``git``
prints quoted in its display formats.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from specify_cli.migration.mission_state import MissionStateRepairError, _assert_git_safe
from specify_cli.git import baseline_commit as autocommit

pytestmark = [pytest.mark.git_repo]


def _git(repo: Path, *args: str) -> str:
    done = subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True, encoding="utf-8")
    return done.stdout


def _init(repo: Path) -> Path:
    repo.mkdir(parents=True, exist_ok=True)
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "t@example.com")
    _git(repo, "config", "user.name", "T")
    _git(repo, "config", "commit.gpgsign", "false")
    return repo


def _write(repo: Path, rel: str, text: str = "x\n") -> Path:
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _commit(repo: Path, message: str = "c") -> None:
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", message)


# ---------------------------------------------------------------------------
# git/baseline_commit.git_status_paths
# ---------------------------------------------------------------------------


def test_git_status_paths_reads_non_ascii_and_spaced_names_exactly(tmp_path: Path) -> None:
    repo = _init(tmp_path / "repo")
    _write(repo, "README.md")
    _commit(repo)
    _write(repo, "docs/café notes.md")
    _write(repo, "ünï/ file.txt")

    paths = autocommit.git_status_paths(repo)

    assert paths == {"docs/café notes.md", "ünï/ file.txt"}


def test_git_status_paths_keeps_rename_destination_and_origin(tmp_path: Path) -> None:
    """CHANGELOG #2491/#2492: the set holds the destination; the origin rides alongside."""
    repo = _init(tmp_path / "repo")
    _write(repo, "old é.py", "print('hi')\n" * 10)
    _commit(repo)
    _git(repo, "mv", "old é.py", "new é.py")
    _write(repo, "other file.md")

    paths = autocommit.git_status_paths(repo)

    assert paths == {"new é.py", "other file.md"}
    assert isinstance(paths, autocommit._GitStatusPaths)
    assert paths.origins == {"new é.py": ("old é.py", True)}


def test_git_status_paths_is_none_outside_a_repository(tmp_path: Path) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()

    assert autocommit.git_status_paths(plain) is None


def test_prepare_upgrade_commit_files_names_quoted_paths(tmp_path: Path) -> None:
    repo = _init(tmp_path / "repo")
    _write(repo, "README.md")
    _commit(repo)
    baseline = autocommit.capture_upgrade_baseline(repo)
    assert baseline is not None
    _write(repo, ".kittify/café state.json")

    assert autocommit.prepare_upgrade_commit_files(repo, baseline) == [Path(".kittify/café state.json")]


# ---------------------------------------------------------------------------
# migration/mission_state._assert_git_safe: a guard
# ---------------------------------------------------------------------------


def test_assert_git_safe_refuses_a_dirty_quoted_relevant_path(tmp_path: Path) -> None:
    repo = _init(tmp_path / "repo")
    _write(repo, "kitty-specs/café mission/meta.json", "{}\n")
    _commit(repo)
    (repo / "kitty-specs/café mission/meta.json").write_text("{ }\n", encoding="utf-8")

    with pytest.raises(MissionStateRepairError, match="café mission/meta.json"):
        _assert_git_safe(repo, ["kitty-specs/café mission"], allow_dirty=False)
    _assert_git_safe(repo, ["kitty-specs/café mission"], allow_dirty=True)


def test_assert_git_safe_passes_when_relevant_paths_are_clean(tmp_path: Path) -> None:
    repo = _init(tmp_path / "repo")
    _write(repo, "kitty-specs/café mission/meta.json", "{}\n")
    _commit(repo)
    _write(repo, "unrelated/dirty file.txt")

    _assert_git_safe(repo, ["kitty-specs/café mission"], allow_dirty=False)


def test_assert_git_safe_fails_closed_when_git_cannot_answer(tmp_path: Path) -> None:
    """FR-013: an unreadable index refuses (MissionStateRepairError), never reads "clean"."""
    repo = _init(tmp_path / "repo")
    _write(repo, "kitty-specs/m/meta.json", "{}\n")
    _commit(repo)
    (repo / ".git" / "index").write_bytes(b"not an index")

    with pytest.raises(MissionStateRepairError, match="could not read git status"):
        _assert_git_safe(repo, ["kitty-specs/m"], allow_dirty=False)


def test_assert_git_safe_skips_a_stale_worktree_registration(tmp_path: Path) -> None:
    """A registered worktree whose directory was deleted (not pruned) has nothing to be dirty."""
    repo = _init(tmp_path / "repo")
    _write(repo, "kitty-specs/m/meta.json", "{}\n")
    _commit(repo)
    stale = tmp_path / "stale-wt"
    _git(repo, "worktree", "add", "-q", "-b", "stale", str(stale))
    shutil.rmtree(stale)

    _assert_git_safe(repo, ["kitty-specs/m"], allow_dirty=False)
