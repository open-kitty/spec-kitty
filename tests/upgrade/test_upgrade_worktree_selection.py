"""``spec-kitty upgrade`` writes into a non-Mission worktree only when asked to (#7173).

FR-007: a plain ``upgrade`` writes and commits into **no** non-Mission
worktree under ``.worktrees/``. FR-008: ``--include-worktree PATH`` (repeatable)
and ``--all-worktrees`` opt worktrees in; an unknown path, or ``--no-worktrees``
combined with an opt-in flag, is refused with exit 2 before any write. FR-009:
the normal preview and the normal output name every worktree and its
disposition. FR-010: ``--plan-json`` carries the selection and the dispositions.

Mission and detached worktrees stay skipped whatever the selection (#5457).

The CLI tests drive the real ``spec-kitty upgrade`` on the older-version lanes
fixture: one Mission lane worktree plus two non-Mission worktrees on ``wip/``
branches. The unit tests pin :func:`worktree_dispositions` and
:func:`validate_named`.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

from specify_cli.upgrade.runner import _worktree_outcome
from specify_cli.upgrade.worktree_selection import (
    DispositionAction,
    UnknownWorktreeError,
    WorktreeOutcome,
    WorktreeSelection,
    validate_named,
    worktree_dispositions,
)
from tests.integration.target_owned_fixtures import (
    LanesProject,
    build_older_version_lanes_project,
)

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

WIP_A = "wip/a"
WIP_B = "wip/b"
NOT_FOUND_CODE = "UPGRADE_WORKTREE_NOT_FOUND"


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=True).stdout


@dataclass
class _Fixture:
    project: LanesProject
    wip_a: Path
    wip_b: Path

    @property
    def lane(self) -> Path:
        return next(iter(self.project.lane_worktrees.values()))

    def rel(self, worktree: Path) -> str:
        return worktree.relative_to(self.project.repo).as_posix()

    def all_checkouts(self) -> list[Path]:
        return [self.project.repo, self.lane, self.wip_a, self.wip_b]


@pytest.fixture()
def fixture(tmp_path: Path) -> _Fixture:
    project = build_older_version_lanes_project(tmp_path, topology="lanes", lanes=1)
    wip_a = project.extra_worktree(branch=WIP_A)
    wip_b = project.extra_worktree(branch=WIP_B)
    return _Fixture(project=project, wip_a=wip_a, wip_b=wip_b)


# ---------------------------------------------------------------------------
# CLI behaviour
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Unit tests: the selection and disposition rules
# ---------------------------------------------------------------------------


def _git_worktree_project(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "t@example.com")
    _git(repo, "config", "user.name", "t")
    (repo / "README.md").write_text("# repo\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "init")
    _git(repo, "worktree", "add", "-q", "-b", "wip/x", str(repo / ".worktrees" / "wip-x"))
    _git(repo, "worktree", "add", "-q", "-b", "wip/y", str(repo / ".worktrees" / "wip-y"))
    _git(repo, "worktree", "add", "-q", "-b", "kitty/mission-foo-01ABCDEF-lane-a", str(repo / ".worktrees" / "foo-lane-a"))
    _git(repo, "worktree", "add", "-q", "--detach", str(repo / ".worktrees" / "detached"))
    (repo / ".worktrees" / "stray-file").write_text("not a directory\n", encoding="utf-8")
    return repo


def test_worktree_dispositions_follow_the_selection(tmp_path: Path) -> None:
    repo = _git_worktree_project(tmp_path)
    worktrees_dir = repo / ".worktrees"

    none = worktree_dispositions(worktrees_dir, WorktreeSelection.none())
    assert [d.path.name for d in none] == ["detached", "foo-lane-a", "wip-x", "wip-y"]
    assert {d.path.name: d.action for d in none} == {
        "detached": DispositionAction.SKIP_MISSION,
        "foo-lane-a": DispositionAction.SKIP_MISSION,
        "wip-x": DispositionAction.SKIP_NOT_SELECTED,
        "wip-y": DispositionAction.SKIP_NOT_SELECTED,
    }
    assert {d.path.name: d.branch for d in none} == {
        "detached": None,
        "foo-lane-a": "kitty/mission-foo-01ABCDEF-lane-a",
        "wip-x": "wip/x",
        "wip-y": "wip/y",
    }

    every = worktree_dispositions(worktrees_dir, WorktreeSelection.all())
    assert {d.path.name: d.action for d in every}["wip-x"] is DispositionAction.UPGRADE
    assert {d.path.name: d.action for d in every}["foo-lane-a"] is DispositionAction.SKIP_MISSION

    named = worktree_dispositions(worktrees_dir, WorktreeSelection.named_paths([worktrees_dir / "wip-y"]))
    assert {d.path.name: d.action for d in named} == {
        "detached": DispositionAction.SKIP_MISSION,
        "foo-lane-a": DispositionAction.SKIP_MISSION,
        "wip-x": DispositionAction.SKIP_NOT_SELECTED,
        "wip-y": DispositionAction.UPGRADE,
    }
    # Naming a Mission worktree never opts it in (#5457).
    mission_named = worktree_dispositions(worktrees_dir, WorktreeSelection.named_paths([worktrees_dir / "foo-lane-a"]))
    assert {d.path.name: d.action for d in mission_named}["foo-lane-a"] is DispositionAction.SKIP_MISSION

    assert worktree_dispositions(repo / "absent", WorktreeSelection.all()) == []


def test_selection_json(tmp_path: Path) -> None:
    assert WorktreeSelection.none().to_json() == {"mode": "none", "named": []}
    assert WorktreeSelection.all().to_json() == {"mode": "all", "named": []}
    named = WorktreeSelection.named_paths([tmp_path / "b", tmp_path / "a"])
    assert named.to_json() == {"mode": "named", "named": [str(tmp_path / "b"), str(tmp_path / "a")]}
    assert named.to_json(relative_to=tmp_path) == {"mode": "named", "named": ["b", "a"]}


@pytest.mark.parametrize(
    "bad",
    [".worktrees/missing", "README.md", ".worktrees/wip-x/sub", ".worktrees", ".worktrees/stray-file", "../elsewhere"],
    ids=["missing", "outside", "nested", "the-root", "not-a-directory", "escapes"],
)
def test_validate_named_refuses_what_is_not_a_direct_child(tmp_path: Path, bad: str) -> None:
    repo = _git_worktree_project(tmp_path)
    (repo / ".worktrees" / "wip-x" / "sub").mkdir()
    (tmp_path / "elsewhere").mkdir()
    with pytest.raises(UnknownWorktreeError) as excinfo:
        validate_named(repo, [Path(bad)])
    assert excinfo.value.path == Path(bad)
    assert excinfo.value.code == NOT_FOUND_CODE
    assert bad in str(excinfo.value)


# ---------------------------------------------------------------------------
# Review cycle 2: the post-run block reports what the run did; a plain
# directory and a symlink that escapes .worktrees/ follow validate_named
# ---------------------------------------------------------------------------


# In-process runs with a stub migration: the "failed" and "no worktree migrations" outcomes.


def test_dispositions_mark_plain_directories_and_escaping_symlinks(tmp_path: Path) -> None:
    repo = _git_worktree_project(tmp_path)
    worktrees_dir = repo / ".worktrees"
    (worktrees_dir / "plain").mkdir()
    (tmp_path / "elsewhere").mkdir()
    (worktrees_dir / "esc").symlink_to(tmp_path / "elsewhere", target_is_directory=True)
    (worktrees_dir / "alias").symlink_to(worktrees_dir / "wip-x", target_is_directory=True)

    by_name = {d.path.name: d for d in worktree_dispositions(worktrees_dir, WorktreeSelection.all())}
    assert by_name["plain"].git_worktree is False and by_name["plain"].branch is None
    assert by_name["plain"].action is DispositionAction.UPGRADE
    assert by_name["wip-x"].git_worktree is True
    for name in ("esc", "alias"):
        assert by_name[name].selectable is False
        assert by_name[name].action is DispositionAction.SKIP_NOT_SELECTED
    # The same rule as validate_named: the plain directory is a valid target, the escape is not.
    assert validate_named(repo, [Path(".worktrees/plain")]) == [(worktrees_dir / "plain").resolve()]
    with pytest.raises(UnknownWorktreeError):
        validate_named(repo, [Path(".worktrees/esc")])


def test_worktree_outcome_truth_table() -> None:
    assert _worktree_outcome(failed=True, wrote=True, committed=False) is WorktreeOutcome.FAILED
    assert _worktree_outcome(failed=False, wrote=True, committed=True) is WorktreeOutcome.UPGRADED_COMMITTED
    assert _worktree_outcome(failed=False, wrote=True, committed=False) is WorktreeOutcome.UPGRADED_NOT_COMMITTED
    assert _worktree_outcome(failed=False, wrote=False, committed=False) is WorktreeOutcome.NOTHING_TO_UPGRADE
