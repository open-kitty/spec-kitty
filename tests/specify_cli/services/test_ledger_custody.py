"""The ledger worktree, and what Core commits and publishes from it (Slice C; Operator rulings of 29 and 30 December 2026).

Real git throughout; the Events services are not needed, because custody never looks inside a ledger.
"""

from __future__ import annotations

import json
import shlex
import shutil
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from specify_cli.services.errors import ServiceRefusal, ServiceRefusalCode
from specify_cli.services.launcher import service_layout
from specify_cli.services.ledger_custody import custody_state, note_recorded, settle_recorded
from specify_cli.services.ledger_worktree import LEDGER_BRANCH, ensure_ledger_worktree
from specify_cli.services.policies import ServiceLayout

pytestmark = [pytest.mark.git_repo]

_MISSION = "01MAPJKZ000000000000000000"


def _git(cwd: Path, *args: str, check: bool = True) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=check, capture_output=True, text=True).stdout.strip()


def _repository(path: Path) -> Path:
    path.mkdir()
    _git(path, "init", "-q", "-b", "main")
    _identify(path)
    (path / "code.py").write_text("x = 1\n")
    _git(path, "add", ".")
    _git(path, "commit", "-qm", "code")
    return path


def _identify(path: Path) -> None:
    _git(path, "config", "user.name", "Dev")
    _git(path, "config", "user.email", "dev@example.com")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return _repository(tmp_path / "repo")


@pytest.fixture
def shared(repo: Path, tmp_path: Path) -> Path:
    """A bare remote ``origin`` of *repo*, holding its code; its address is relative, which git reads from where it runs."""
    remote = tmp_path / "shared.git"
    _git(tmp_path, "init", "-q", "--bare", str(remote))
    _git(repo, "remote", "add", "origin", "../shared.git")
    _git(repo, "push", "-q", "origin", "main")
    return remote


def _publish_to(repo: Path, remote: object) -> None:
    (repo / ".kittify").mkdir(exist_ok=True)
    (repo / ".kittify" / "config.yaml").write_text(f"ledger:\n  publish_to: {remote}\n")


def _record(repo: Path, row: str, mission: str = _MISSION) -> ServiceLayout:
    """What the write service does for one row, and what Core notes about it."""
    layout = service_layout(repo)
    ensure_ledger_worktree(layout.root, layout.git_common_dir)
    ledger = layout.storage_dir / mission / "status.events.jsonl"
    ledger.parent.mkdir(parents=True, exist_ok=True)
    with ledger.open("a", encoding="utf-8") as handle:
        handle.write(f"{row}\n")
    note_recorded(repo, layout.storage_dir.resolve().as_posix())
    return layout


def _settle() -> list[str]:
    warnings: list[str] = []
    settle_recorded(warnings.append)
    return warnings


def _ledger(repo: Path, ref: str = LEDGER_BRANCH, mission: str = _MISSION) -> list[str]:
    return _git(repo, "show", f"{ref}:kitty-events/{mission}/status.events.jsonl").splitlines()


# -- the worktree --------------------------------------------------------------------------------------


def test_the_checkout_and_its_history_never_see_a_ledger(repo: Path) -> None:
    before = _git(repo, "rev-parse", "main")
    layout = _record(repo, "one")
    assert _settle() == []
    assert _ledger(repo) == ["one"]
    assert _git(repo, "status", "--porcelain", "--ignored") == ""
    assert _git(repo, "rev-parse", "main") == before

    # What took ledgers away while they were in the checkout (spec-kitty-events #465).
    _git(repo, "checkout", "-q", "-b", "other")
    _git(repo, "reset", "-q", "--hard")
    _git(repo, "clean", "-qffdx")
    assert (layout.storage_dir / _MISSION / "status.events.jsonl").read_text() == "one\n"


def test_every_checkout_names_the_same_worktree(repo: Path, tmp_path: Path) -> None:
    _git(repo, "worktree", "add", "-q", str(tmp_path / "lane"), "-b", "lane")
    assert service_layout(tmp_path / "lane") == service_layout(repo)


def test_a_repository_without_commits_or_an_identity_gets_one(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    _git(tmp_path, "init", "-q")
    layout = service_layout(tmp_path)
    ensure_ledger_worktree(layout.root, layout.git_common_dir)
    assert _git(layout.ledger_worktree, "branch", "--show-current") == LEDGER_BRANCH


def test_two_clones_start_from_the_same_commit(repo: Path, tmp_path: Path) -> None:
    """So their ledger branches can always be merged, whoever records first."""
    other = _repository(tmp_path / "other")
    for each in (repo, other):
        layout = service_layout(each)
        ensure_ledger_worktree(layout.root, layout.git_common_dir)
    assert _git(repo, "rev-parse", LEDGER_BRANCH) == _git(other, "rev-parse", LEDGER_BRANCH)


def test_a_fresh_clone_continues_the_published_history(repo: Path, shared: Path, tmp_path: Path) -> None:
    _publish_to(repo, "origin")
    _record(repo, "one")
    assert _settle() == []
    _git(tmp_path, "clone", "-q", str(shared), "fresh")
    layout = service_layout(tmp_path / "fresh")
    ensure_ledger_worktree(layout.root, layout.git_common_dir)
    assert (layout.storage_dir / _MISSION / "status.events.jsonl").read_text() == "one\n"


def test_a_deleted_worktree_comes_back_with_what_was_committed(repo: Path) -> None:
    layout = _record(repo, "one")
    _settle()
    shutil.rmtree(layout.ledger_worktree)
    ensure_ledger_worktree(layout.root, layout.git_common_dir)
    assert (layout.storage_dir / _MISSION / "status.events.jsonl").read_text() == "one\n"


def test_a_worktree_left_half_made_is_finished_before_a_service_starts(repo: Path) -> None:
    layout = _record(repo, "one")
    _settle()
    Path(_git(layout.ledger_worktree, "rev-parse", "--absolute-git-dir"), "index").unlink()  # git writes it last
    shutil.rmtree(layout.storage_dir)
    ensure_ledger_worktree(layout.root, layout.git_common_dir)
    assert (layout.storage_dir / _MISSION / "status.events.jsonl").read_text() == "one\n"


@pytest.mark.parametrize("how", ["moved", "copied"])
def test_a_moved_or_copied_repository_keeps_recording_its_own_history(repo: Path, tmp_path: Path, how: str) -> None:
    ledger = _record(repo, "one").storage_dir / _MISSION / "status.events.jsonl"
    _settle()
    ledger.write_text("one\ntwo\n")  # recorded, and not committed when the repository goes elsewhere
    elsewhere = tmp_path / "elsewhere"
    if how == "moved":
        repo.rename(elsewhere)
    else:
        shutil.copytree(repo, elsewhere, symlinks=True)
        original = _git(repo, "rev-parse", LEDGER_BRANCH)
    _record(elsewhere, "three")
    assert _settle() == []
    assert _ledger(elsewhere) == ["one", "two", "three"]
    if how == "copied":
        assert _git(repo, "rev-parse", LEDGER_BRANCH) == original
        assert custody_state(repo) is not None
        _record(repo, "four")
        assert _settle() == []
        assert _ledger(repo) == ["one", "two", "four"]


def test_a_moved_worktree_git_forgot_is_refused_without_touching_it(repo: Path, tmp_path: Path) -> None:
    _record(repo, "one")
    moved = tmp_path / "moved"
    repo.rename(moved)
    _git(moved, "worktree", "prune")
    layout = service_layout(moved)
    with pytest.raises(ServiceRefusal) as refused:
        ensure_ledger_worktree(layout.root, layout.git_common_dir)
    assert "do not delete that folder" in str(refused.value)
    assert (layout.storage_dir / _MISSION / "status.events.jsonl").read_text() == "one\n"
    settle_recorded(lambda _: None)


def test_a_clone_without_history_of_its_own_takes_up_what_was_published_later(repo: Path, shared: Path, tmp_path: Path) -> None:
    _git(tmp_path, "clone", "-q", str(shared), "early")
    layout = service_layout(tmp_path / "early")
    ensure_ledger_worktree(layout.root, layout.git_common_dir)
    layout.storage_dir.mkdir()
    (layout.storage_dir / ".gitignore").write_text("*.lock\n")  # the write service makes it as it starts

    _publish_to(repo, "origin")
    _record(repo, "one")
    assert _settle() == []
    _git(tmp_path / "early", "fetch", "-q")
    ensure_ledger_worktree(layout.root, layout.git_common_dir)
    assert (layout.storage_dir / _MISSION / "status.events.jsonl").read_text() == "one\n"


def test_a_sparse_checkout_hides_no_ledger(repo: Path) -> None:
    _git(repo, "config", "core.sparseCheckout", "true")
    (repo / ".git" / "info").mkdir(exist_ok=True)
    (repo / ".git" / "info" / "sparse-checkout").write_text("/code.py\n")
    _record(repo, "one")
    assert _settle() == []
    assert _ledger(repo) == ["one"]


def test_a_branch_checked_out_elsewhere_is_refused_by_name(repo: Path, tmp_path: Path) -> None:
    _git(repo, "worktree", "add", "-q", str(tmp_path / "mine"), "-b", LEDGER_BRANCH)
    layout = service_layout(repo)
    with pytest.raises(ServiceRefusal) as refused:
        ensure_ledger_worktree(layout.root, layout.git_common_dir)
    assert refused.value.code is ServiceRefusalCode.LEDGER_WORKTREE_UNAVAILABLE
    assert LEDGER_BRANCH in str(refused.value)


# -- committing ----------------------------------------------------------------------------------------


def test_one_command_makes_one_commit_and_one_that_recorded_nothing_makes_none(repo: Path) -> None:
    _record(repo, "one")
    _record(repo, "two")
    assert _settle() == []
    assert _git(repo, "rev-list", "--count", LEDGER_BRANCH) == "2"  # the root commit and this one
    note_recorded(repo, service_layout(repo).storage_dir.resolve().as_posix())
    assert _settle() == []
    assert _settle() == []
    assert _git(repo, "rev-list", "--count", LEDGER_BRANCH) == "2"


def test_a_service_that_keeps_its_ledgers_elsewhere_is_not_core_s_to_commit(repo: Path) -> None:
    layout = _record(repo, "one")
    assert _settle() == []
    (layout.storage_dir / _MISSION / "status.events.jsonl").write_text("one\ntwo\n")
    note_recorded(repo, "/srv/events/kitty-events")
    note_recorded(repo, "")  # an addressed service: Core does not know where it keeps them
    assert _settle() == []
    assert _ledger(repo) == ["one"]


def test_the_projects_commit_hooks_do_not_run_on_the_ledger_branch(repo: Path) -> None:
    hook = repo / ".git" / "hooks" / "pre-commit"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    _record(repo, "one")
    assert _settle() == []
    assert _ledger(repo) == ["one"]


@pytest.mark.parametrize("rule", ["*.jsonl", "kitty-events/"])
@pytest.mark.parametrize("place", ["global", "clone"])
def test_an_ignore_rule_of_the_users_leaves_no_ledger_out(repo: Path, tmp_path: Path, place: str, rule: str) -> None:
    ignore = tmp_path / "ignore" if place == "global" else repo / ".git" / "info" / "exclude"
    ignore.parent.mkdir(exist_ok=True)
    ignore.write_text(f"{rule}\n")
    _git(repo, "config", "core.excludesFile", str(tmp_path / "ignore"))
    layout = _record(repo, "one")
    (layout.storage_dir / ".gitignore").write_text("*.lock\n")  # the write service's own rule holds
    (layout.storage_dir / _MISSION / "status.lock").touch()
    state = custody_state(repo)
    assert state is not None
    assert state.uncommitted

    assert _settle() == []
    assert _ledger(repo) == ["one"]
    assert _git(repo, "ls-tree", "-r", "--name-only", LEDGER_BRANCH).splitlines() == [
        ".gitattributes",
        "kitty-events/.gitignore",
        f"kitty-events/{_MISSION}/status.events.jsonl",
    ]
    state = custody_state(repo)
    assert state is not None
    assert not state.uncommitted


def test_core_run_from_a_git_hook_commits_the_ledgers_not_the_hooks_index(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _record(repo, "one")
    monkeypatch.setenv("GIT_DIR", str(repo / ".git"))
    monkeypatch.setenv("GIT_INDEX_FILE", str(repo / ".git" / "index"))
    assert _settle() == []
    monkeypatch.undo()
    assert _git(repo, "ls-tree", "-r", "--name-only", LEDGER_BRANCH).splitlines() == [
        ".gitattributes",
        f"kitty-events/{_MISSION}/status.events.jsonl",
    ]
    assert _git(repo, "status", "--porcelain") == ""


def test_a_commit_that_cannot_be_made_is_reported_and_made_next_time(repo: Path) -> None:
    layout = _record(repo, "one")
    _git(layout.ledger_worktree, "checkout", "-q", "--detach")
    (warning,) = _settle()
    assert "not committed" in warning
    assert LEDGER_BRANCH in warning
    state = custody_state(repo)
    assert state is not None
    assert state.uncommitted

    _git(layout.ledger_worktree, "checkout", "-q", LEDGER_BRANCH)
    _record(repo, "two")
    assert _settle() == []
    assert _ledger(repo) == ["one", "two"]


def test_a_merge_somebody_is_resolving_is_not_committed_for_them(repo: Path) -> None:
    layout = _record(repo, "one")
    _settle()
    worktree = layout.ledger_worktree
    _git(worktree, "checkout", "-q", "-b", "theirs", "HEAD~1")
    (layout.storage_dir / _MISSION).mkdir(parents=True, exist_ok=True)
    (layout.storage_dir / _MISSION / "status.events.jsonl").write_text("other\n")
    _git(worktree, "add", ".")
    _git(worktree, "commit", "-qm", "theirs")
    _git(worktree, "checkout", "-q", LEDGER_BRANCH)
    _git(worktree, "merge", "-q", "theirs", check=False)
    note_recorded(repo, layout.storage_dir.resolve().as_posix())
    (warning,) = _settle()
    assert "merge is in progress" in warning
    assert _ledger(repo) == ["one"]


# -- publishing ----------------------------------------------------------------------------------------


def test_a_remote_alone_publishes_nothing(repo: Path, shared: Path) -> None:
    _record(repo, "one")
    assert _settle() == []
    assert _git(shared, "for-each-ref", "--format=%(refname)") == "refs/heads/main"
    state = custody_state(repo)
    assert state is not None
    assert (state.uncommitted, state.publish_to, state.unpublished) == (False, None, None)


def test_the_named_remote_gets_the_ledger_branch_and_nothing_else(repo: Path, shared: Path) -> None:
    _publish_to(repo, "origin")
    _git(repo, "branch", "private")
    _git(repo, "tag", "-am", "private", "private-tag")
    _git(repo, "config", "push.followTags", "true")
    _record(repo, "one")
    assert _settle() == []
    assert _git(shared, "for-each-ref", "--format=%(refname)").splitlines() == [f"refs/heads/{LEDGER_BRANCH}", "refs/heads/main"]
    assert _ledger(shared) == ["one"]


def test_a_repository_whose_main_entry_is_no_checkout_publishes_what_its_worktree_says(repo: Path, shared: Path, tmp_path: Path) -> None:
    """A bare repository with worktrees; a separate git directory and a submodule give git the same kind of main entry."""
    _git(tmp_path, "clone", "-q", "--bare", str(shared), "bare.git")
    _git(tmp_path / "bare.git", "worktree", "add", "-q", str(tmp_path / "work"), "main")
    work = tmp_path / "work"
    _identify(work)
    _publish_to(work, "origin")
    _record(work, "one")
    assert _settle() == []
    assert _ledger(shared) == ["one"]
    state = custody_state(work)
    assert state is not None
    assert (state.publish_to, state.unpublished) == ("origin", 0)


def test_a_single_branch_clone_knows_what_it_published_and_no_pre_push_hook_runs(shared: Path, tmp_path: Path) -> None:
    _git(tmp_path, "clone", "-q", "--single-branch", str(shared), "narrow")
    narrow = tmp_path / "narrow"
    _identify(narrow)
    hook = narrow / ".git" / "hooks" / "pre-push"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    _publish_to(narrow, "origin")
    _record(narrow, "one")
    assert _settle() == []
    assert _ledger(shared) == ["one"]
    state = custody_state(narrow)
    assert state is not None
    assert state.unpublished == 0


@pytest.mark.parametrize("remote", ["elsewhere", "https://example.com/x.git", "[origin]", "true"])
def test_only_a_remote_of_this_clone_can_be_named(repo: Path, shared: Path, remote: str) -> None:
    _publish_to(repo, remote)
    _record(repo, "one")
    (warning,) = _settle()
    assert "ledger.publish_to" in warning
    assert _ledger(repo) == ["one"]
    assert _git(shared, "for-each-ref", "--format=%(refname)") == "refs/heads/main"


def test_a_failed_publication_keeps_the_facts_shows_what_is_outstanding_and_catches_up(repo: Path, shared: Path) -> None:
    _publish_to(repo, "origin")
    away = shared.with_name("away.git")
    shared.rename(away)
    _record(repo, "one")
    (warning,) = _settle()
    assert "not published" in warning
    assert _ledger(repo) == ["one"]
    state = custody_state(repo)
    assert state is not None
    assert state.unpublished == 2

    away.rename(shared)
    _record(repo, "two")
    assert _settle() == []
    assert _ledger(shared) == ["one", "two"]
    state = custody_state(repo)
    assert state is not None
    assert state.unpublished == 0


def test_divergent_remote_history_is_reported_and_neither_side_is_overwritten(repo: Path, shared: Path, tmp_path: Path) -> None:
    _publish_to(repo, "origin")
    _git(tmp_path, "clone", "-q", str(shared), "teammate")
    teammate = tmp_path / "teammate"
    _identify(teammate)
    _publish_to(teammate, "origin")
    _record(teammate, "theirs", "01MAPJKZ0000000000000000TH")
    assert _settle() == []
    published = _git(shared, "rev-parse", LEDGER_BRANCH)

    _record(repo, "ours")
    (warning,) = _settle()
    assert "overwrites neither side" in warning
    assert _git(shared, "rev-parse", LEDGER_BRANCH) == published
    assert _ledger(repo) == ["ours"]

    # The commands the warning prints combine them, and the next recording publishes both.
    commands = [shlex.split(part) for part in warning.split("`") if part.startswith("git ")]
    assert [command[3] for command in commands] == ["fetch", "merge"]
    for command in commands:
        _git(tmp_path, *command[1:])
    _record(repo, "more")
    assert _settle() == []
    assert _ledger(shared) == ["ours", "more"]
    assert _ledger(shared, mission="01MAPJKZ0000000000000000TH") == ["theirs"]


def test_a_warning_repeats_no_credentials(repo: Path) -> None:
    _git(repo, "remote", "add", "origin", "http://user:hunter2@127.0.0.1:9/x.git")
    _publish_to(repo, "origin")
    _record(repo, "one")
    (warning,) = _settle()
    assert "not published" in warning
    assert "hunter2" not in warning


# -- the command line ----------------------------------------------------------------------------------


@pytest.mark.parametrize(("args", "exit_code"), [(["service", "status"], 0), (["service", "status", "--service", "nope"], 2)])
def test_every_command_settles_as_it_ends_whatever_its_outcome(repo: Path, monkeypatch: pytest.MonkeyPatch, args: list[str], exit_code: int) -> None:
    from specify_cli import app

    monkeypatch.chdir(repo)
    _record(repo, "one")
    result = CliRunner().invoke(app, args)
    assert result.exit_code == exit_code, result.output
    assert _ledger(repo) == ["one"]


def test_service_status_shows_what_is_outstanding(repo: Path, shared: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from specify_cli.cli.commands.service import app

    monkeypatch.chdir(repo)
    assert json.loads(CliRunner().invoke(app, ["status", "--json"]).stdout)["ledgers"] is None

    _publish_to(repo, "origin")
    _record(repo, "one")
    assert _settle() == []
    assert "published to origin" in CliRunner().invoke(app, ["status"]).stdout

    shared.rename(shared.with_name("away.git"))
    _record(repo, "two")
    _settle()
    _record(repo, "three")
    human = CliRunner().invoke(app, ["status"]).stdout
    assert "not committed" in human
    assert "1 commit(s) are not on origin" in human
    ledgers = json.loads(CliRunner().invoke(app, ["status", "--json"]).stdout)["ledgers"]
    assert (ledgers["branch"], ledgers["uncommitted"], ledgers["publish_to"], ledgers["unpublished"]) == (LEDGER_BRANCH, True, "origin", 1)
    _settle()
