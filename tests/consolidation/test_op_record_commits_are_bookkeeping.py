"""An Op record committed on a lane after approval is not post-approval content (#6564).

Since #6564 an Op opened and closed in a lane worktree is committed on the lane
branch. The approval-stamp bound (``approved_bound.content_commits``) must read
that commit as bookkeeping through the gate's own ``_is_bookkeeping``, so it
never refuses ``LANE_MOVED_AFTER_APPROVAL``; a real file in the same position
still counts.
"""

from __future__ import annotations

import functools
import shutil
from pathlib import Path

import pytest

from specify_cli.consolidation.approved_bound import content_commits
from specify_cli.consolidation.reconciliation import _is_bookkeeping
from specify_cli.invocation.executor import ProfileInvocationExecutor
from tests.specify_cli.invocation._op_git import run_git, track_op_record_on_current_branch

pytestmark = [pytest.mark.non_sandbox, pytest.mark.fast]

PROFILES = Path(__file__).parents[1] / "specify_cli" / "invocation" / "fixtures" / "profiles"
SLUG = "demo-mission"
MISSION_ID = "01MB18Q3ZHQQX4DVRJWPCV0Q68"


@pytest.fixture
def lane(tmp_path: Path) -> tuple[Path, Path]:
    primary = tmp_path / "primary"
    profiles_dir = primary / ".kittify" / "profiles"
    profiles_dir.mkdir(parents=True)
    for yaml_file in PROFILES.glob("*.agent.yaml"):
        shutil.copy(yaml_file, profiles_dir / yaml_file.name)
    run_git(primary, "init", "-b", "main")
    run_git(primary, "config", "user.email", "t@example.com")
    run_git(primary, "config", "user.name", "T")
    run_git(primary, "add", ".kittify")
    run_git(primary, "commit", "-m", "init")
    track_op_record_on_current_branch(primary)
    lane_root = tmp_path / "lane"
    run_git(primary, "worktree", "add", "-b", f"kitty/mission-{SLUG}-lane-a", str(lane_root))
    return primary, lane_root.resolve()


def _bookkeeping() -> functools.partial[bool]:
    return functools.partial(_is_bookkeeping, mission_slug=SLUG, planning_prefix=f"kitty-specs/{SLUG}")


def test_op_record_commit_on_a_lane_is_not_content(lane: tuple[Path, Path]) -> None:
    primary, lane_root = lane
    stamp = run_git(lane_root, "rev-parse", "HEAD")
    executor = ProfileInvocationExecutor(primary, record_root=lane_root)
    invocation_id = executor.invoke("review the work package", profile_hint="implementer-fixture").invocation_id
    executor.complete_invocation(invocation_id=invocation_id, outcome="done", closed_by="agent")
    assert executor.last_op_commit is not None and executor.last_op_commit.committed

    commits = run_git(lane_root, "rev-list", f"{stamp}..HEAD").splitlines()

    assert len(commits) == 1
    assert content_commits(lane_root, commits, _bookkeeping()) == []


def test_a_real_file_after_approval_is_still_content(lane: tuple[Path, Path]) -> None:
    _, lane_root = lane
    stamp = run_git(lane_root, "rev-parse", "HEAD")
    (lane_root / "app.py").write_text("print('late')\n", encoding="utf-8")
    run_git(lane_root, "add", "app.py")
    run_git(lane_root, "commit", "-m", "late change")

    commits = run_git(lane_root, "rev-list", f"{stamp}..HEAD").splitlines()

    assert content_commits(lane_root, commits, _bookkeeping()) == [(commits[0], "app.py")]


@pytest.mark.parametrize(
    ("path", "bookkeeping"),
    [
        ("kitty-events/.gitignore", True),
        (f"kitty-events/{MISSION_ID}/mission.events.jsonl", True),
        (f"kitty-events/{MISSION_ID}/status.events.jsonl", True),
        (f"kitty-events/{MISSION_ID}/tool.py", False),
        (f"kitty-events/{MISSION_ID}/other.jsonl", False),
        (f"kitty-events/{MISSION_ID}/deep/mission.events.jsonl", False),
        (f"kitty-events/{MISSION_ID}/mission.events.jsonl\n", False),
        ("kitty-events/payload/mission.events.jsonl", False),
        ("kitty-events/notes.jsonl", False),
        (f"src/kitty-events/{MISSION_ID}/mission.events.jsonl", False),
    ],
)
def test_a_committed_ledger_is_bookkeeping_and_other_files_in_its_folder_are_content(path: str, bookkeeping: bool) -> None:
    """Users commit the Events storage with their ordinary commits; code hidden in its folder is still judged (T089)."""
    assert _bookkeeping()(path) is bookkeeping


def test_a_symbolic_link_under_a_ledger_name_is_content(lane: tuple[Path, Path]) -> None:
    """The service writes regular files only: a link under a ledger's name was put there by someone else."""
    _, lane_root = lane
    ledger = lane_root / "kitty-events" / MISSION_ID / "mission.events.jsonl"
    ledger.parent.mkdir(parents=True)
    ledger.write_text("{}\n", encoding="utf-8")
    run_git(lane_root, "add", "kitty-events")
    run_git(lane_root, "commit", "-m", "ledger")
    regular = run_git(lane_root, "rev-parse", "HEAD")
    ledger.unlink()
    ledger.symlink_to("../../app.py")
    run_git(lane_root, "commit", "-am", "link")
    link = run_git(lane_root, "rev-parse", "HEAD")

    assert content_commits(lane_root, [link, regular], _bookkeeping()) == [(link, ledger.relative_to(lane_root).as_posix())]
