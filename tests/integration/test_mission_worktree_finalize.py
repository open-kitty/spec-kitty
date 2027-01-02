"""``finalize-tasks`` on a default Mission whose own worktree holds its branch (#7909, #7919).

The repository root checkout is on the user's branch with a local edit in it, and every test
ends by checking that neither moved.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from unittest.mock import patch

import pytest

from tests._support.mission_layout import worktree_of
from tests.specify_cli.cli.commands.agent.test_finalize_topology_settlement import (
    THREE_LANES,
    DefaultMission,
    _quiet_status_fanout,  # noqa: F401 -- autouse fixture re-exported into this module
    branch_tips,
    git,
    make_default_mission,
    run_finalize,
    status_rows,
)

pytestmark = [pytest.mark.integration, pytest.mark.git_repo, pytest.mark.non_sandbox]

LOCAL_EDIT = "# the user's own line\n"


@dataclass(frozen=True)
class Held:
    """A Mission in its worktree, and what the root checkout looked like before the command."""

    mission: DefaultMission
    mission_dir: Path
    root_state: tuple[str, str, str]

    def meta(self) -> dict[str, object]:
        data: dict[str, object] = json.loads((self.mission_dir / "meta.json").read_text(encoding="utf-8"))
        return data

    def assert_root_untouched(self) -> None:
        assert _root_state(self.mission.root) == self.root_state
        assert (self.mission.root / ".gitignore").read_text(encoding="utf-8").endswith(LOCAL_EDIT)


def _root_state(root: Path) -> tuple[str, str, str]:
    return git(root, "branch", "--show-current"), git(root, "rev-parse", "HEAD"), git(root, "status", "--porcelain")


def held_mission(tmp_path: Path, owned: tuple[str, ...]) -> Held:
    mission = make_default_mission(tmp_path, owned, standing_on="feat/user", own_worktree=True)
    tracked = mission.root / ".gitignore"
    tracked.write_text(tracked.read_text(encoding="utf-8") + LOCAL_EDIT, encoding="utf-8")
    return Held(mission, mission.root_mission_dir, _root_state(mission.root))


@pytest.mark.parametrize("leftover", [False, True], ids=["root_without_the_folder", "root_with_a_leftover_folder"])
@pytest.mark.usefixtures("real_events")
def test_a_small_mission_settles_in_its_worktree(tmp_path: Path, leftover: bool) -> None:
    held = held_mission(tmp_path, ("src/one.py",))
    # git tracks no empty folder, so a switch can leave the Mission's behind without any file in it.
    in_root = held.mission.root / "kitty-specs" / held.mission.slug
    shutil.rmtree(in_root, ignore_errors=True)
    if leftover:
        (in_root / "research").mkdir(parents=True)

    code, payload = run_finalize(held.mission)

    assert code == 0, payload
    assert held.meta()["topology_settled"] is True and held.meta()["topology"] == "single_branch"
    assert {row["wp_id"] for row in status_rows(held.mission_dir) if row.get("to_lane") == "planned"} == {"WP01"}
    assert git(worktree_of(held.mission.root, held.mission.slug), "status", "--porcelain") == ""
    held.assert_root_untouched()


@pytest.mark.usefixtures("real_events")
def test_a_large_mission_settles_with_its_worktree_as_the_coordination_worktree(tmp_path: Path) -> None:
    held = held_mission(tmp_path, THREE_LANES)

    code, payload = run_finalize(held.mission)

    assert code == 0, payload
    meta = held.meta()
    assert meta["topology"] == "lanes_with_coord" and meta["topology_settled"] is True
    assert meta["coordination_branch"] == held.mission.topic
    assert (held.mission_dir / "lanes.json").is_file()
    worktree = worktree_of(held.mission.root, held.mission.slug)
    assert git(worktree, "branch", "--show-current") == held.mission.topic
    assert git(worktree, "status", "--porcelain") == ""
    held.assert_root_untouched()


def _mission_files(mission_dir: Path) -> dict[str, bytes]:
    return {str(path.relative_to(mission_dir)): path.read_bytes() for path in mission_dir.rglob("*") if path.is_file() and path.suffix != ".lock"}


@pytest.mark.parametrize("method", ["commit_mission_dir", "restamp_meta", "write_lanes_json"])
def test_a_failed_settlement_leaves_the_mission_and_its_worktree_as_they_were(tmp_path: Path, method: str) -> None:
    from specify_cli.lanes.topology_settlement import _CoordPlan

    held = held_mission(tmp_path, THREE_LANES)
    (held.mission_dir / "notes.md").write_text("not committed yet\n", encoding="utf-8")
    files, tips = _mission_files(held.mission_dir), branch_tips(held.mission.root)
    real = getattr(_CoordPlan, method)

    def _apply_then_fail(self: _CoordPlan) -> None:
        real(self)
        raise RuntimeError("injected failure")

    with patch.object(_CoordPlan, method, _apply_then_fail):
        code, payload = run_finalize(held.mission)

    assert code == 1 and payload["error_code"] == "TOPOLOGY_SETTLEMENT_REFUSED"
    assert _mission_files(held.mission_dir) == files
    assert branch_tips(held.mission.root) == tips
    assert held.meta()["topology_settled"] is False
    held.assert_root_untouched()


def test_a_finalize_that_fails_after_the_settlement_keeps_the_worktree(tmp_path: Path) -> None:
    from mission_runtime import MissionArtifactKind
    from specify_cli.coordination import commit_router

    held = held_mission(tmp_path, THREE_LANES)
    files, tips = _mission_files(held.mission_dir), branch_tips(held.mission.root)
    real = commit_router.commit_for_mission

    def _fail_final(*args: object, **kwargs: object) -> object:
        if kwargs.get("kind") is MissionArtifactKind.TASKS_INDEX:
            raise RuntimeError("simulated final commit failure")
        return real(*args, **kwargs)

    with patch.object(commit_router, "commit_for_mission", _fail_final):
        code, _payload = run_finalize(held.mission)

    assert code == 1
    assert _mission_files(held.mission_dir) == files
    assert branch_tips(held.mission.root) == tips
    held.assert_root_untouched()


def test_other_uncommitted_work_in_the_worktree_refuses_the_settlement(tmp_path: Path) -> None:
    held = held_mission(tmp_path, THREE_LANES)
    worktree = worktree_of(held.mission.root, held.mission.slug)
    (worktree / "stray.py").write_text("x = 1\n", encoding="utf-8")

    code, payload = run_finalize(held.mission)

    assert code == 1
    assert "WRITE_CHECKOUT_DIRTY" in str(payload) and "stray.py" in str(payload)
    assert (worktree / "stray.py").is_file()
    held.assert_root_untouched()


def _lose_worktree(root: Path, worktree: Path, how: str) -> None:
    if how == "deleted_by_hand":  # git still lists it
        shutil.rmtree(worktree)
    elif how == "removed":
        git(root, "worktree", "remove", str(worktree))
    elif how == "replaced_by_a_folder":
        git(root, "worktree", "remove", str(worktree))
        worktree.mkdir(parents=True)
        (worktree / "notes.md").write_text("kept by the user\n", encoding="utf-8")
    else:
        git(worktree, "checkout", "-q", "--detach")


@pytest.mark.parametrize("how", ["deleted_by_hand", "removed", "detached", "replaced_by_a_folder"])
@pytest.mark.parametrize("on_user_branch", [False, True], ids=["only_on_the_mission_branch", "also_on_the_users_branch"])
@pytest.mark.parametrize("owned", [("src/one.py",), THREE_LANES], ids=["small", "large"])
@pytest.mark.usefixtures("real_events")
def test_finalize_without_the_worktree_names_the_command_that_restores_it(tmp_path: Path, how: str, on_user_branch: bool, owned: tuple[str, ...]) -> None:
    held = held_mission(tmp_path, owned)
    root, worktree = held.mission.root, worktree_of(held.mission.root, held.mission.slug)
    if on_user_branch:
        git(root, "checkout", "-q", "--", ".gitignore")
        git(root, "merge", "-q", held.mission.topic)
    before = _root_state(root)
    _lose_worktree(root, worktree, how)

    code, payload = run_finalize(held.mission)

    message = str(payload["error"])
    assert code == 1 and message.startswith("PLANNING_CHECKOUT_MISSING")
    assert _root_state(root) == before
    if how == "replaced_by_a_folder":
        assert f"move the folder .worktrees/{worktree.name} out of the way" in message
        worktree.rename(tmp_path / "moved-away")
    commands = [part for part in message.split("`")[1::2] if part.startswith("git ")]
    assert commands
    for command in commands:
        git(root, *command.split()[1:])
    code, payload = run_finalize(held.mission)
    assert code == 0, payload
    assert _root_state(root) == before


def test_a_failed_finalize_keeps_what_someone_else_wrote_in_the_worktree_meanwhile(tmp_path: Path) -> None:
    from mission_runtime import MissionArtifactKind
    from specify_cli.coordination import commit_router

    held = held_mission(tmp_path, THREE_LANES)
    real = commit_router.commit_for_mission

    def _other_writer_then_fail(*args: object, **kwargs: object) -> object:
        if kwargs.get("kind") is MissionArtifactKind.TASKS_INDEX:
            (held.mission_dir / "theirs.md").write_text("new\n", encoding="utf-8")
            (held.mission_dir / "spec.md").write_text("their edit\n", encoding="utf-8")
            raise RuntimeError("simulated final commit failure")
        return real(*args, **kwargs)

    files = _mission_files(held.mission_dir)
    with patch.object(commit_router, "commit_for_mission", _other_writer_then_fail):
        code, _payload = run_finalize(held.mission)

    assert code == 1
    assert _mission_files(held.mission_dir) == files | {"theirs.md": b"new\n", "spec.md": b"their edit\n"}


@pytest.mark.usefixtures("real_events")
def test_owned_files_are_looked_up_in_the_worktree_not_on_the_users_branch(tmp_path: Path) -> None:
    held = held_mission(tmp_path, ("src/one.py",))
    worktree = worktree_of(held.mission.root, held.mission.slug)
    (worktree / "src").mkdir()
    (worktree / "src" / "one.py").write_text("ONE = 1\n", encoding="utf-8")
    prompt = next((held.mission_dir / "tasks").glob("WP*.md"))
    prompt.write_text(prompt.read_text(encoding="utf-8").replace("create_intent:\n  - src/one.py\n", ""), encoding="utf-8")
    git(worktree, "add", "-A")
    git(worktree, "commit", "-qm", "one")

    code, payload = run_finalize(held.mission)

    assert code == 0, payload
