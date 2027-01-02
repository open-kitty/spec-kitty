"""A default Mission with several lanes, from its first work package to the landing, while the user works elsewhere (#7909, #7919).

Real commands in subprocesses on the real Events services. The repository root checkout is on a
branch of the user's own with uncommitted work in it, and only the landing asks for anything else.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests._support.default_mission_journey import Journey, git, start_default_mission

pytestmark = [pytest.mark.integration, pytest.mark.git_repo, pytest.mark.non_sandbox]

IMPLEMENTER = "claude::implementer-ivan"
REVIEWER = "codex::reviewer-renata"
OWNED = {"WP01": "src/one.py", "WP02": "src/two.py", "WP03": "src/three.py"}


@pytest.fixture
def large(tmp_path: Path) -> Journey:
    journey = start_default_mission(tmp_path, OWNED, base_files=dict.fromkeys(OWNED.values(), ""))
    assert json.loads((journey.mission_dir / "meta.json").read_text(encoding="utf-8"))["topology"] == "lanes_with_coord"
    return journey


def _worktree(journey: Journey) -> Path:
    return journey.mission_dir.parents[1]


def _ignored_secret(journey: Journey) -> Path:
    with (journey.repo / ".git" / "info" / "exclude").open("a", encoding="utf-8") as exclude:
        exclude.write("\n*.secret\n")
    secret = _worktree(journey) / "my.secret"
    secret.write_text("only copy\n", encoding="utf-8")
    return secret


def _users_work(root: Path) -> tuple[str, ...]:
    state = (("branch", "--show-current"), ("rev-parse", "HEAD"), ("diff", "--cached"), ("diff",), ("status", "--porcelain", "-uall"), ("rev-parse", "main"))
    return tuple(git(root, *command) for command in state)


def test_from_work_packages_to_the_landing_beside_the_users_own_work(large: Journey) -> None:
    root, worktree = large.repo, _worktree(large)
    git(root, "switch", "-qc", "feat/user")
    (root / "src" / "shared.py").write_text("A = 2\n", encoding="utf-8")
    git(root, "add", "src/shared.py")
    (root / "src" / "shared.py").write_text("A = 3\n", encoding="utf-8")
    (root / "notes.txt").write_text("mine\n", encoding="utf-8")
    before = _users_work(root)

    def step(*args: str) -> None:
        large.sk(*args, "--mission", large.slug, check=True)
        assert _users_work(root) == before, args

    for wp, path in OWNED.items():
        step("agent", "action", "implement", wp, "--agent", IMPLEMENTER)
        lane = large.lane_checkout(wp)
        (lane / path).write_text("X = 1\n", encoding="utf-8")
        git(lane, "commit", "-qam", f"feat({wp}): work")
        step("agent", "tasks", "mark-status", f"T{int(wp[2:])}", "--wp", wp, "--status", "done")
        for state, agent in (("for_review", IMPLEMENTER), ("in_review", REVIEWER), ("approved", REVIEWER)):
            step("agent", "tasks", "move-task", wp, "--to", state, "--agent", agent, "--note", state)
    verdict = ("--criterion", "FR-001", "--result", "pass", "--verification-method", "test", "--evidence", "src/one.py", "--actor", "qa")
    step("agent", "mission", "acceptance-verdict", *verdict)

    accept = ("accept", "--mode", "local", "--actor", "op", "--waive-path-conventions", "--waive-reason", "single files")
    (worktree / "src" / "shared.py").write_text("A = 9\n", encoding="utf-8")
    (worktree / "src" / "left.py").write_text("L = 1\n", encoding="utf-8")
    refused = large.sk(*accept, "--mission", large.slug)
    said = refused.stdout + refused.stderr
    assert refused.returncode != 0 and "src/shared.py" in said and "src/left.py" in said and "notes.txt" not in said, said
    git(worktree, "checkout", "--", "src/shared.py")
    (worktree / "src" / "left.py").unlink()
    step(*accept)

    _ignored_secret(large)
    git(root, "stash", "-qu")
    git(root, "switch", "-q", "main")
    landed = large.sk("consolidate", "--mission", large.slug, check=True)

    assert "my.secret" in landed.stdout
    assert all((root / path).read_text(encoding="utf-8") == "X = 1\n" for path in OWNED.values())
    assert not worktree.exists() and git(root, "branch", "--list", "kitty/mission-*") == ""
    assert set(large.lanes().values()) == {"done"}
    git(root, "switch", "-q", "feat/user")
    git(root, "stash", "pop", "-q", "--index")
    assert _users_work(root)[:5] == before[:5]


def test_discard_names_what_only_the_worktree_holds(large: Journey) -> None:
    worktree = _worktree(large)
    _ignored_secret(large)
    draft = worktree / "src" / "draft.py"
    draft.write_text("X = 1\n", encoding="utf-8")
    before = _users_work(large.repo)

    refused = large.sk("mission", "close", "--mission", large.slug, "--discard", "--force")
    said = refused.stdout + refused.stderr
    assert refused.returncode == 1 and "src/draft.py" in said and "my.secret" in said, said
    assert "Traceback" not in said and "consolidate --resume" not in said
    assert draft.is_file()

    draft.unlink()
    done = large.sk("mission", "close", "--mission", large.slug, "--discard", "--force", check=True)
    assert "Traceback" not in done.stdout + done.stderr
    assert not worktree.exists() and git(large.repo, "branch", "--list", "kitty/mission-*") == ""
    assert _users_work(large.repo) == before
