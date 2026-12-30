"""Disposable aborted creation removes only its new, untracked scaffold.

Main deliberately permits bootstrap commits to be skipped; those successful
creations are not rolled back. These tests cover exceptions that escape create.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from mission_runtime import MissionTopology
from specify_cli.core.mission_creation import (
    _create_mission_core_failure_atomic,
    _path_is_tracked_by_git,
    _remove_failed_create_scaffold,
    create_mission_core,
)
from specify_cli.core.mission_creation_rollback import _branch_is_gone
from specify_cli.git.commit_helpers import ProtectedBranchRefused

from tests._factories import provision_test_charter

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

_ORIGINAL_BRANCH = "operator-work"
# Two identities with distinct mid8s (``01KAAAAA`` / ``01KBBBBB``).
_FAILED_MISSION_ID = "01KAAAAAAAAAAAAAAAAAAAAAAA"
_RETRY_MISSION_ID = "01KBBBBBBBBBBBBBBBBBBBBBBB"


def _init_git_repo(repo: Path) -> None:
    (repo / ".kittify").mkdir(exist_ok=True)
    provision_test_charter(repo)
    (repo / "kitty-specs").mkdir(exist_ok=True)
    subprocess.run(["git", "init"], cwd=repo, capture_output=True, check=True)
    subprocess.run(["git", "config", "user.email", "test@test.com"], cwd=repo, capture_output=True, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, capture_output=True, check=True)
    subprocess.run(["git", "commit", "-m", "init", "--allow-empty"], cwd=repo, capture_output=True, check=True)
    subprocess.run(["git", "branch", "-M", _ORIGINAL_BRANCH], cwd=repo, capture_output=True, check=True)


def _mission_summary(slug: str) -> dict[str, str]:
    title = slug.replace("-", " ").strip() or "test mission"
    return {
        "friendly_name": title.title(),
        "purpose_tldr": f"Deliver {title} cleanly for the team.",
        "purpose_context": (f"This mission delivers {title} so product and engineering can move forward with a clear outcome and shared understanding."),
    }


def _scaffolds(repo: Path) -> list[str]:
    specs = repo / "kitty-specs"
    return sorted(entry.name for entry in specs.iterdir() if entry.is_dir()) if specs.exists() else []


def _fail_at_meta_write(monkeypatch: pytest.MonkeyPatch, repo: Path) -> None:
    """Fail after the scaffold exists, with the exception the real defect raises.

    Deliberately the real ``ProtectedBranchRefused`` rather than a stand-in:
    the cleanup is scoped to that failure class, so a generic error here would
    let the test pass while the production path did nothing.
    """

    def _explode(*_args: object, **_kwargs: object) -> None:
        raise ProtectedBranchRefused(
            destination_ref="main",
            worktree_root=repo,
            commit_message="scaffold",
        )

    monkeypatch.setattr("specify_cli.mission_metadata.write_meta", _explode)


@pytest.mark.parametrize("slug", ["orphan-check", "068-orphan-check"])
def test_failed_create_leaves_no_orphan_scaffold(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, slug: str) -> None:
    """The #4035 defect: the scaffold outlived the failed create."""
    _init_git_repo(tmp_path)
    assert _scaffolds(tmp_path) == []

    _fail_at_meta_write(monkeypatch, tmp_path)

    with pytest.raises(Exception, match="refusing to commit to protected branch"):
        create_mission_core(
            tmp_path,
            slug,
            allow_worktree_context=True,
            **{"mission": "software-dev", **_mission_summary(slug)},
        )

    assert _scaffolds(tmp_path) == [], "a failed create must leave no mission directory behind"


def test_retry_after_failure_yields_exactly_one_mission(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The user-visible consequence: one intended mission, one directory.

    This is the assertion that actually encodes the bug report. Without the
    scaffold rollback the retry produces two directories with different ULIDs,
    and the reporter has to work out by hand which one is real.
    """
    _init_git_repo(tmp_path)

    # mid8 is the first 8 Crockford chars of a ULID = the top 40 bits of a 48-bit
    # millisecond timestamp, so two creates inside the same bucket mint the SAME
    # directory name and the retry silently reuses the orphan. That made this
    # test pass on pristine 3.2.6 (squad R3, #4051). The two creates take
    # identities with distinct mid8s through the private input of the create
    # body (no sleep), so an undeleted orphan shows as a second dir.
    _fail_at_meta_write(monkeypatch, tmp_path)
    with pytest.raises(Exception, match="refusing to commit to protected branch"):
        _create_mission_core_failure_atomic(
            tmp_path,
            "retry-check",
            allow_worktree_context=True,
            _mission_id=_FAILED_MISSION_ID,
            **{"mission": "software-dev", **_mission_summary("retry-check")},
        )

    monkeypatch.undo()  # the operator fixes the cause and retries
    _create_mission_core_failure_atomic(
        tmp_path,
        "retry-check",
        allow_worktree_context=True,
        _mission_id=_RETRY_MISSION_ID,
        **{"mission": "software-dev", **_mission_summary("retry-check")},
    )

    assert len(_scaffolds(tmp_path)) == 1, f"expected exactly one mission after retry, got {_scaffolds(tmp_path)}"


def test_rollback_preserves_a_pre_existing_mission(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Only what THIS call created is removed.

    The rollback diffs the scaffold set, so a mission that already existed must
    survive a later unrelated failure. Deleting a directory is irreversible;
    this pins the blast radius.
    """
    _init_git_repo(tmp_path)
    create_mission_core(
        tmp_path,
        "keep-me",
        allow_worktree_context=True,
        **{"mission": "software-dev", **_mission_summary("keep-me")},
    )
    survivors = _scaffolds(tmp_path)
    assert len(survivors) == 1

    _fail_at_meta_write(monkeypatch, tmp_path)
    with pytest.raises(Exception, match="refusing to commit to protected branch"):
        create_mission_core(
            tmp_path,
            "doomed",
            allow_worktree_context=True,
            **{"mission": "software-dev", **_mission_summary("doomed")},
        )

    assert _scaffolds(tmp_path) == survivors, "rollback removed a mission it did not create"


def test_rollback_never_deletes_tracked_content(tmp_path: Path) -> None:
    """A directory git still tracks after the rollback is never removed, however disposable the refusal."""
    _init_git_repo(tmp_path)
    scaffold = tmp_path / "kitty-specs" / "tracked-check-01KABCDE"
    scaffold.mkdir(parents=True)
    (scaffold / "spec.md").write_text("indexed\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, capture_output=True, check=True)

    _remove_failed_create_scaffold(scaffold, disposable=True)

    assert (scaffold / "spec.md").exists(), "rollback deleted a directory whose contents git tracks"


def test_a_failed_branch_probe_is_not_a_deleted_branch(tmp_path: Path) -> None:
    """git failing to answer (exit 128) is not "the branch is gone", the answer that permits deletion."""
    repo, not_a_repo = tmp_path / "repo", tmp_path / "plain"
    repo.mkdir()
    not_a_repo.mkdir()
    _init_git_repo(repo)

    assert _branch_is_gone(repo, "kitty/mission-probe-check") is True
    assert _branch_is_gone(repo, _ORIGINAL_BRANCH) is False
    assert _branch_is_gone(not_a_repo, "kitty/mission-probe-check") is False


def test_failed_create_never_claims_a_pre_existing_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A folder already at this create's path is not this create's to delete."""
    _init_git_repo(tmp_path)
    notes = tmp_path / "kitty-specs" / f"taken-{_FAILED_MISSION_ID[:8]}" / "notes.md"
    notes.parent.mkdir()
    notes.write_text("mine\n", encoding="utf-8")
    _fail_at_meta_write(monkeypatch, tmp_path)

    with pytest.raises(Exception, match="refusing to commit to protected branch"):
        _create_mission_core_failure_atomic(
            tmp_path,
            "taken",
            allow_worktree_context=True,
            allow_duplicate=True,
            _mission_id=_FAILED_MISSION_ID,
            **{"mission": "software-dev", **_mission_summary("taken")},
        )

    assert notes.read_text(encoding="utf-8") == "mine\n"


def test_tracking_probe_launch_failure_preserves_scaffold(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An unavailable Git executable cannot establish permission to delete.

    Reproduced for real -- ``PATH`` holds no ``git``, so launching the tracking
    probe raises ``FileNotFoundError`` (an ``OSError``).
    """
    subprocess.run(["git", "init", "-b", "main"], cwd=tmp_path, capture_output=True, check=True)
    scaffold = tmp_path / "kitty-specs" / "orphan-check-01KABCDE"
    scaffold.mkdir(parents=True)
    no_git = tmp_path / "no-git-on-path"
    no_git.mkdir()

    # Control: with git on PATH the probe establishes the scaffold is untracked.
    assert _path_is_tracked_by_git(tmp_path, scaffold) is False

    monkeypatch.setenv("PATH", str(no_git))
    assert _path_is_tracked_by_git(tmp_path, scaffold) is True
    _remove_failed_create_scaffold(scaffold, disposable=True)
    assert scaffold.exists()


@pytest.mark.parametrize(("topology", "kept"), [(MissionTopology.SINGLE_BRANCH, 1), (MissionTopology.COORD, 0)], ids=["consistent", "deleted-coord-branch"])
def test_persistence_failure_keeps_only_a_consistent_scaffold(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, topology: MissionTopology, kept: int) -> None:
    """The ``MissionCreated`` write fails, which is not a commit refusal.

    A scaffold whose branches all survive the rollback stays for
    ``agent mission check-prerequisites``; one naming the coordination branch the
    rollback deleted goes.
    """
    _init_git_repo(tmp_path)

    def _persist_explodes(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("injected MissionCreated persistence failure")

    monkeypatch.setattr("specify_cli.status.emit_mission_created", _persist_explodes)
    with pytest.raises(Exception, match="MissionCreated could not be recorded"):
        create_mission_core(
            tmp_path,
            "keep-for-probe",
            topology=topology,
            # No Mission branch is minted for it, so its scaffold names only the surviving target.
            commit_to_target=topology is MissionTopology.SINGLE_BRANCH,
            allow_worktree_context=True,
            **{"mission": "software-dev", **_mission_summary("keep-for-probe")},
        )

    assert len(_scaffolds(tmp_path)) == kept, _scaffolds(tmp_path)


def test_failure_before_meta_removes_only_this_creates_scaffold(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A scaffold without ``meta.json`` blocked every retry with ``MISSION_ALREADY_EXISTS``.

    Another create's same-slug directory that appears meanwhile is not this create's to delete.
    """
    _init_git_repo(tmp_path)
    other = tmp_path / "kitty-specs" / "unclassified-01CONCUR"

    def _disk_full(*_args: object, **_kwargs: object) -> None:
        other.mkdir()
        (other / "spec.md").write_text("another create\n", encoding="utf-8")
        raise OSError("injected: no space left on device")

    monkeypatch.setattr("specify_cli.mission_metadata.write_meta", _disk_full)
    with pytest.raises(OSError, match="no space left"):
        create_mission_core(tmp_path, "unclassified", allow_worktree_context=True, **{"mission": "software-dev", **_mission_summary("unclassified")})

    assert _scaffolds(tmp_path) == [other.name]
