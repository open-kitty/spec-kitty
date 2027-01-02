"""Work packages of a one-branch default Mission run in the Mission's own worktree (#7909, #7974).

Real commands in subprocesses on the real Events services. The repository root checkout stays on
``main`` with a local edit in it throughout.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from ruamel.yaml import YAML

from tests._support.default_mission_journey import Journey, git, start_default_mission

pytestmark = [pytest.mark.integration, pytest.mark.git_repo, pytest.mark.non_sandbox]

IMPLEMENTER = "claude::implementer-ivan"
REVIEWER = "codex::reviewer-renata"


def _use_test_command(repo: Path) -> None:
    """Configure the pre-review regression gate to run one test file, and to block on a new failure."""
    config = repo / ".kittify" / "config.yaml"
    data = YAML(typ="safe").load(config.read_text(encoding="utf-8"))
    data["review"] = {
        "test_command": f"{sys.executable} -m pytest -p no:cacheprovider test_it.py --junitxml={{output_file}}",
        "fail_on_pre_review_regression": True,
    }
    with config.open("w", encoding="utf-8") as handle:
        YAML().dump(data, handle)


@pytest.fixture
def small(tmp_path: Path) -> Journey:
    journey = start_default_mission(tmp_path, {"WP01": "src/one.py", "WP02": "src/two.py"}, base_files={"src/one.py": "", "src/two.py": ""})
    with (journey.repo / "src" / "shared.py").open("a", encoding="utf-8") as shared:
        shared.write("B = 2  # the user's own edit\n")
    return journey


def _root_state(journey: Journey) -> tuple[str, str, str]:
    return git(journey.repo, "branch", "--show-current"), git(journey.repo, "rev-parse", "HEAD"), git(journey.repo, "status", "--porcelain", "-uno")


def _prompt(stdout: str) -> str:
    path = next(line.split("cat ", 1)[1].strip() for line in stdout.splitlines() if line.strip().startswith("cat /"))
    return Path(path).read_text(encoding="utf-8")


def _action(journey: Journey, verb: str, wp: str, agent: str) -> str:
    return journey.sk("agent", "action", verb, wp, "--agent", agent, "--mission", journey.slug, check=True).stdout


def _hand_in(journey: Journey, wp: str) -> None:
    journey.sk("agent", "tasks", "mark-status", f"T{int(wp[2:])}", "--wp", wp, "--status", "done", "--mission", journey.slug, check=True)
    moved = journey.move(wp, "for_review", agent=IMPLEMENTER)
    assert moved.returncode == 0, moved.stdout + moved.stderr


def test_a_work_package_is_implemented_and_reviewed_in_the_missions_worktree(small: Journey) -> None:
    before = _root_state(small)
    worktree = small.mission_dir.parents[1]
    branch = git(worktree, "branch", "--show-current")

    printed = _action(small, "implement", "WP01", IMPLEMENTER)

    for text in (printed, _prompt(printed)):
        assert f"cd {worktree}" in text
        assert "repository root planning workspace" not in text and "in the repository root" not in text
    assert "Branch: main (target for this mission)" in printed and f"the Mission branch {branch}" in printed
    assert "Planning work package" not in printed
    assert f"{worktree}/kitty-specs/{small.slug}/" in _prompt(printed)

    other = small.sk("agent", "action", "implement", "WP02", "--agent", IMPLEMENTER, "--mission", small.slug)
    assert other.returncode == 1 and "WRITE_CHECKOUT_OCCUPIED" in other.stdout + other.stderr
    assert str(worktree) in other.stdout + other.stderr

    (worktree / "src" / "one.py").write_text("ONE = 1\n", encoding="utf-8")
    git(worktree, "add", "src/one.py")
    git(worktree, "commit", "-qm", "feat(WP01): one")
    _hand_in(small, "WP01")
    reviewed = _action(small, "review", "WP01", REVIEWER)
    assert f"cd {worktree}" in reviewed and "git log" in reviewed and "src/one.py" in reviewed
    approved = small.move("WP01", "approved", agent=REVIEWER)
    assert approved.returncode == 0, approved.stdout + approved.stderr

    assert small.lanes()["WP01"] == "approved"
    assert _root_state(small) == before


def test_uncommitted_mission_files_in_the_worktree_stop_the_hand_in(small: Journey) -> None:
    worktree = small.mission_dir.parents[1]
    _action(small, "implement", "WP01", IMPLEMENTER)
    (worktree / "src" / "one.py").write_text("ONE = 1\n", encoding="utf-8")
    git(worktree, "add", "src/one.py")
    git(worktree, "commit", "-qm", "feat(WP01): one")
    (small.mission_dir / "spec.md").write_text("# Spec\n\nchanged\n", encoding="utf-8")

    small.sk("agent", "tasks", "mark-status", "T1", "--wp", "WP01", "--status", "done", "--mission", small.slug, check=True)
    moved = small.move("WP01", "for_review", agent=IMPLEMENTER)

    said = moved.stdout + moved.stderr
    assert moved.returncode == 1 and "spec.md" in said
    assert f"cd {worktree}" in said


def test_without_its_worktree_every_command_names_the_restoring_one(small: Journey) -> None:
    worktree = small.mission_dir.parents[1]
    before = _root_state(small)
    shutil.rmtree(worktree)

    for command in (
        ("agent", "action", "implement", "WP01", "--agent", IMPLEMENTER),
        ("implement", "WP01"),
        ("next", "--agent", "claude"),
        ("agent", "tasks", "move-task", "WP01", "--to", "claimed", "--agent", IMPLEMENTER),
        ("agent", "tasks", "mark-status", "T1", "--wp", "WP01", "--status", "done"),
    ):
        refused = small.sk(*command, "--mission", small.slug)
        said = refused.stdout + refused.stderr
        assert refused.returncode != 0 and "PLANNING_CHECKOUT_MISSING" in said, said
        assert f"git worktree add .worktrees/{worktree.name} " in said
    for command in (
        ("mission", "current", "--mission", small.slug),
        ("mission", "reopen", small.slug, "--reason", "r"),
        ("mission", "follow-up", small.slug, "--pr", "3"),
        ("doctor", "identity", "--mission", small.slug),
        ("doctor", "topology", "--mission", small.slug),
        ("retrospect", "create", "--mission", small.slug),
    ):
        refused = small.sk(*command)
        said = refused.stdout + refused.stderr
        assert refused.returncode != 0 and "Traceback" not in said, said
        assert f"git worktree add .worktrees/{worktree.name} " in said, said
    assert _root_state(small) == before


def test_the_older_implement_command_prepares_the_same_checkout(small: Journey) -> None:
    worktree = small.mission_dir.parents[1]

    printed = small.sk("implement", "WP01", "--mission", small.slug, check=True).stdout

    assert f"cd {worktree}" in printed and "repository root" not in printed.lower()
    again = small.sk("implement", "WP01", "--mission", small.slug, "--json", check=True)
    assert str(worktree) in again.stdout


def test_a_copy_of_the_mission_on_the_users_branch_does_not_hide_its_writer(small: Journey) -> None:
    git(small.repo, "checkout", "-q", "--", "src/shared.py")
    git(small.repo, "merge", "-q", "--no-edit", git(small.mission_dir, "branch", "--show-current"))
    _action(small, "implement", "WP01", IMPLEMENTER)

    other = small.sk("agent", "action", "implement", "WP02", "--agent", "codex::other", "--mission", small.slug)

    assert other.returncode == 1 and "WRITE_CHECKOUT_OCCUPIED" in other.stdout + other.stderr


def test_a_moved_worktree_is_named_with_the_command_that_moves_it_back(small: Journey, tmp_path: Path) -> None:
    worktree = small.mission_dir.parents[1]
    git(small.repo, "worktree", "move", str(worktree), str(tmp_path / "elsewhere"))

    refused = small.sk("agent", "action", "implement", "WP01", "--agent", IMPLEMENTER, "--mission", small.slug)
    said = refused.stdout + refused.stderr

    assert refused.returncode != 0 and str(tmp_path / "elsewhere") in said
    subprocess.run(said.split("run `")[1].split("`")[0], shell=True, cwd=small.repo, check=True)
    _action(small, "implement", "WP01", IMPLEMENTER)


def test_a_regression_in_the_worktree_blocks_the_hand_in(small: Journey) -> None:
    worktree = small.mission_dir.parents[1]
    _use_test_command(small.repo)
    (worktree / "test_it.py").write_text("def test_it():\n    assert True\n", encoding="utf-8")
    git(worktree, "add", "test_it.py")
    git(worktree, "commit", "-qm", "a passing test")
    _action(small, "implement", "WP01", IMPLEMENTER)
    (worktree / "test_it.py").write_text("def test_it():\n    assert False\n", encoding="utf-8")
    (worktree / "src" / "one.py").write_text("ONE = 1\n", encoding="utf-8")
    git(worktree, "add", "-A")
    git(worktree, "commit", "-qm", "feat(WP01): breaks the test")
    small.sk("agent", "tasks", "mark-status", "T1", "--wp", "WP01", "--status", "done", "--mission", small.slug, check=True)

    moved = small.move("WP01", "for_review", agent=IMPLEMENTER)

    assert moved.returncode == 1, moved.stdout + moved.stderr
    assert "test_it" in moved.stdout + moved.stderr
