"""``kernel.repo_root``: every path in a repository resolves to its main working tree.

The CLI's project-root resolution (and the migrations that declare
``requires_git_repository``) rest on this contract: a nested directory, a file
and a linked worktree all resolve to the main working tree, a path outside any
repository raises :class:`NotInsideRepositoryError`, and a git that cannot run
surfaces as :class:`GitCommonDirUnavailableError`, never as a fallback root.
"""

from __future__ import annotations

import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest

import kernel.repo_root as repo_root_module
from kernel.git_topology import GitTopologyUnavailableError
from kernel.repo_root import GitCommonDirUnavailableError, NotInsideRepositoryError, resolve_canonical_repo_root
from tests._support.git_ceiling import GIT_CEILING_ENV

pytestmark = [pytest.mark.unit, pytest.mark.fast, pytest.mark.git_repo]


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


@pytest.fixture(autouse=True)
def _fresh_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv(GIT_CEILING_ENV, str(tmp_path))
    # cache_clear is attached by attribute assignment in kernel.repo_root, a shape mypy cannot model.
    resolve_canonical_repo_root.cache_clear()  # type: ignore[attr-defined]
    yield
    resolve_canonical_repo_root.cache_clear()  # type: ignore[attr-defined]


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    (root / "src" / "pkg").mkdir(parents=True)
    _git(root, "init", "-q", "-b", "main")
    _git(root, "-c", "user.email=t@example.com", "-c", "user.name=T", "commit", "-q", "--allow-empty", "-m", "base")
    return root


def test_nested_directory_and_file_resolve_to_the_main_working_tree(repo: Path) -> None:
    (repo / "src" / "pkg" / "mod.py").write_text("X = 1\n", encoding="utf-8")
    assert resolve_canonical_repo_root(repo / "src" / "pkg") == repo.resolve()
    assert resolve_canonical_repo_root(repo / "src" / "pkg" / "mod.py") == repo.resolve()


def test_linked_worktree_resolves_to_the_main_working_tree(repo: Path, tmp_path: Path) -> None:
    linked = tmp_path / "linked"
    _git(repo, "worktree", "add", "-q", "-b", "side", str(linked))
    assert resolve_canonical_repo_root(linked) == repo.resolve()


def test_path_outside_any_repository_is_refused(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    with pytest.raises(NotInsideRepositoryError) as excinfo:
        resolve_canonical_repo_root(outside)
    assert "not inside a git repository" in str(excinfo.value)


def test_a_git_that_cannot_run_is_reported_not_guessed(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def _unavailable(path: Path) -> Path:
        raise GitTopologyUnavailableError(path, "git: not found")

    monkeypatch.setattr(repo_root_module, "git_main_worktree", _unavailable)
    with pytest.raises(GitCommonDirUnavailableError) as excinfo:
        resolve_canonical_repo_root(repo)
    assert "git: not found" in str(excinfo.value)
