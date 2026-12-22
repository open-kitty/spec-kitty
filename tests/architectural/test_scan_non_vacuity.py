"""The shared non-vacuity check (``_scan_non_vacuity``) goes red on a walk that misses files.

The gates that use it prove their own walk against the live tree; these cases
prove the check itself can fail, on a planted repository.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from tests.architectural._scan_non_vacuity import assert_scan_covers_tracked, tracked_files, tracked_python_files

pytestmark = [pytest.mark.architectural, pytest.mark.fast]


@pytest.fixture
def planted_repo(tmp_path: Path) -> Path:
    """A git repository with three tracked ``src`` modules, one tracked non-Python file and one untracked module."""
    repo = tmp_path / "repo"
    for rel in ("src/a.py", "src/pkg/b.py", "src/pkg/owner.py", "src/pkg/data.yaml"):
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x = 1\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "add", "src"], check=True)
    (repo / "src" / "untracked.py").write_text("y = 2\n", encoding="utf-8")
    return repo.resolve()


def test_tracked_files_are_the_tracked_python_files(planted_repo: Path) -> None:
    src = planted_repo / "src"
    assert tracked_python_files(src, repo_root=planted_repo) == {src / "a.py", src / "pkg" / "b.py", src / "pkg" / "owner.py"}


def test_tracked_files_selects_by_suffix_and_skips_a_deleted_file(planted_repo: Path) -> None:
    src = planted_repo / "src"
    assert tracked_files(src, suffix=".yaml", repo_root=planted_repo) == {src / "pkg" / "data.yaml"}
    (src / "pkg" / "data.yaml").unlink()
    assert tracked_files(src, suffix=".yaml", repo_root=planted_repo) == frozenset()


def test_a_full_walk_passes_and_an_untracked_extra_is_tolerated(planted_repo: Path) -> None:
    src = planted_repo / "src"
    assert_scan_covers_tracked(sorted(src.rglob("*.py")), src, repo_root=planted_repo)


def test_a_walk_that_misses_a_tracked_file_fails(planted_repo: Path) -> None:
    src = planted_repo / "src"
    lost_subtree = [path for path in src.rglob("*.py") if "pkg" not in path.parts]
    with pytest.raises(AssertionError, match=r"skipped 2 tracked file\(s\).*src/pkg/b\.py"):
        assert_scan_covers_tracked(lost_subtree, src, repo_root=planted_repo)


def test_an_empty_walk_fails(planted_repo: Path) -> None:
    src = planted_repo / "src"
    with pytest.raises(AssertionError, match="skipped 3 tracked file"):
        assert_scan_covers_tracked([], src, repo_root=planted_repo)


def test_a_declared_exclusion_is_neither_required_nor_allowed(planted_repo: Path) -> None:
    src = planted_repo / "src"
    owner = src / "pkg" / "owner.py"
    walk = [path for path in src.rglob("*.py") if path != owner]
    assert_scan_covers_tracked(walk, src, excluded=lambda path: path == owner, repo_root=planted_repo)
    with pytest.raises(AssertionError, match="declares excluded"):
        assert_scan_covers_tracked([*walk, owner], src, excluded=lambda path: path == owner, repo_root=planted_repo)


def test_a_root_git_does_not_track_fails(planted_repo: Path) -> None:
    empty = planted_repo / "nothing"
    empty.mkdir()
    with pytest.raises(AssertionError, match="git tracks no"):
        assert_scan_covers_tracked([], empty, repo_root=planted_repo)
