"""The commit guard installs where git reads hooks, through the guarded resolver it shares with the lane-tip recorder (#5756).

The end-to-end reproduction (``tests/integration/test_p0_repro_5756_commit_guard_hooks_dir.py``)
drives ``implement`` in a ``--separate-git-dir`` repository, a submodule and a repository-local
``core.hooksPath`` outside the tree. These pin the cases the first fix (#7420, reverted) broke:
a global ``core.hooksPath`` and husky's tracked in-tree ``.husky`` are never written to and the
reason reaches the operator. They also pin which project the guard reads its policy from.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from specify_cli.policy.commit_guard_hook import _project_root
from specify_cli.policy.hook_installer import PROJECT_ROOT_ENV, CommitGuardNotInstalled, HookInstallRecord, install_commit_guard

pytestmark = [pytest.mark.unit, pytest.mark.git_repo]


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


def _repo(path: Path, *init_args: str) -> Path:
    path.mkdir(parents=True)
    _git(path, "init", "-q", "-b", "main", *init_args)
    for key, value in (("user.name", "t"), ("user.email", "t@example.com"), ("commit.gpgsign", "false")):
        _git(path, "config", key, value)
    _git(path, "commit", "-q", "--allow-empty", "-m", "init")
    return path


def test_separate_git_dir_installs_into_the_git_directory_git_reads(tmp_path: Path) -> None:
    repo = _repo(tmp_path / "repo", "--separate-git-dir", str(tmp_path / "repo.gitdir"))

    record = install_commit_guard(repo, repo)

    assert isinstance(record, HookInstallRecord)
    assert record.hook_path == tmp_path / "repo.gitdir" / "hooks" / "pre-commit"
    assert f"{PROJECT_ROOT_ENV}={repo.resolve()}" in record.hook_path.read_text(encoding="utf-8")


def test_a_global_hooks_path_is_never_written_and_the_reason_is_returned(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    global_hooks = tmp_path / "global-hooks"
    global_hooks.mkdir()
    (global_hooks / "pre-commit").write_text("#!/bin/sh\necho user hook\n", encoding="utf-8")
    global_config = tmp_path / "gitconfig"
    global_config.write_text(f"[core]\n\thooksPath = {global_hooks}\n", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(global_config))
    repo = _repo(tmp_path / "repo")

    result = install_commit_guard(repo, repo)

    assert isinstance(result, CommitGuardNotInstalled)
    assert "global scope" in result.reason
    assert (global_hooks / "pre-commit").read_text(encoding="utf-8") == "#!/bin/sh\necho user hook\n"
    assert not (repo / ".git" / "hooks" / "pre-commit").exists()


def test_husky_in_tree_hooks_path_is_never_written_and_the_reason_is_returned(tmp_path: Path) -> None:
    repo = _repo(tmp_path / "repo")
    husky = repo / ".husky"
    husky.mkdir()
    (husky / "pre-commit").write_text("npx lint-staged\n", encoding="utf-8")
    _git(repo, "add", ".husky")
    _git(repo, "commit", "-q", "-m", "husky")
    _git(repo, "config", "--local", "core.hooksPath", ".husky")

    result = install_commit_guard(repo, repo)

    assert isinstance(result, CommitGuardNotInstalled)
    assert "inside the working tree" in result.reason
    assert (husky / "pre-commit").read_text(encoding="utf-8") == "npx lint-staged\n"
    assert _git(repo, "status", "--porcelain") == ""


def test_implement_reports_a_guard_that_was_not_installed(capsys: pytest.CaptureFixture[str]) -> None:
    from specify_cli.cli.commands.implement_phases import _report_hook_backup

    _report_hook_backup(SimpleNamespace(commit_guard_not_installed="core.hooksPath (/x) is set at global scope", hook_backup_path=None))  # type: ignore[arg-type]  # the two fields the notice reads, not a whole LaneWorkspaceResult

    out = " ".join(capsys.readouterr().out.split())
    assert "The commit guard was not installed: core.hooksPath (/x) is set at global scope" in out


def test_the_guard_reads_the_recorded_project_from_a_separate_git_dir_lane(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # git names the git directory's parent as the main worktree here; only the recorded root is right.
    repo = _repo(tmp_path / "repo", "--separate-git-dir", str(tmp_path / "repo.gitdir"))
    lane = tmp_path / "lane"
    _git(repo, "worktree", "add", "-q", str(lane), "-b", "lane")
    monkeypatch.setenv(PROJECT_ROOT_ENV, str(repo))

    assert _project_root(lane) == repo


def test_a_recorded_project_of_another_repository_is_ignored(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # A repository-local core.hooksPath may be shared: the hook installed for one repository runs in another.
    installed_for = _repo(tmp_path / "installed-for")
    committing = _repo(tmp_path / "committing")
    monkeypatch.setenv(PROJECT_ROOT_ENV, str(installed_for))

    assert _project_root(committing) == committing.resolve()


def test_without_a_recorded_project_a_submodule_reads_its_own_working_tree(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Hooks installed before #5756 record nothing; the git directory's parent (<super>/.git/modules) is never used.
    source = _repo(tmp_path / "source")
    superproject = _repo(tmp_path / "super")
    _git(superproject, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(source), "proj")
    monkeypatch.delenv(PROJECT_ROOT_ENV, raising=False)

    assert _project_root(superproject / "proj") == (superproject / "proj").resolve()


# --- Review of #8436 (opposed lens, 22 Dec) ---------------------------------------------------


def test_a_foreign_hook_in_a_shared_hooks_path_is_never_replaced(tmp_path: Path) -> None:
    # Repositories a and b share one repository-local core.hooksPath outside both trees; b's own pre-commit lives there.
    shared = tmp_path / "shared-hooks"
    shared.mkdir()
    (shared / "pre-commit").write_text("#!/bin/sh\necho b's own hook\n", encoding="utf-8")
    repo_a = _repo(tmp_path / "a")
    _repo(tmp_path / "b")
    for repo in (tmp_path / "a", tmp_path / "b"):
        _git(repo, "config", "--local", "core.hooksPath", str(shared))

    result = install_commit_guard(repo_a, repo_a)

    assert isinstance(result, CommitGuardNotInstalled)
    assert "not spec-kitty-managed" in result.reason
    assert (shared / "pre-commit").read_text(encoding="utf-8") == "#!/bin/sh\necho b's own hook\n"
    assert sorted(p.name for p in shared.iterdir()) == ["pre-commit"], "nothing was backed up or added beside it"


def test_a_foreign_hook_in_the_repositorys_own_hooks_dir_is_still_backed_up(tmp_path: Path) -> None:
    # #4895 unchanged: the repository's own .git/hooks keeps backup-and-replace.
    repo = _repo(tmp_path / "repo")
    (repo / ".git" / "hooks" / "pre-commit").write_text("#!/bin/sh\necho mine\n", encoding="utf-8")

    record = install_commit_guard(repo, repo)

    assert isinstance(record, HookInstallRecord)
    assert record.backup_path is not None and record.backup_path.read_text(encoding="utf-8") == "#!/bin/sh\necho mine\n"


def test_a_rejected_recorded_project_is_reported(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    # The main checkout of a --separate-git-dir repository moved: the recorded root no longer is a checkout of it.
    repo = _repo(tmp_path / "repo", "--separate-git-dir", str(tmp_path / "repo.gitdir"))
    lane = tmp_path / "lane"
    _git(repo, "worktree", "add", "-q", str(lane), "-b", "lane")
    monkeypatch.setenv(PROJECT_ROOT_ENV, str(tmp_path / "moved-away"))

    _project_root(lane)

    err = " ".join(capsys.readouterr().err.split())
    assert str(tmp_path / "moved-away") in err
    assert "spec-kitty migrate repin-hooks" in err
