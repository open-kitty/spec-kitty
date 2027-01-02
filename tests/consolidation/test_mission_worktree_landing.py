"""A one-branch Mission is accepted, landed, cleaned up and discarded from its own worktree (#7909).

Real commands on the real Events services, in the test's process so that the coverage gate counts
them; a landing that is killed part way is a child process. The repository root checkout stays on
``main`` throughout; only the landing itself adds commits there.
"""

from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from tests._support.default_mission_journey import Journey, git, start_default_mission

pytestmark = [pytest.mark.integration, pytest.mark.git_repo, pytest.mark.non_sandbox]

IMPLEMENTER = "claude::implementer-ivan"
REVIEWER = "codex::reviewer-renata"


def _worktree(journey: Journey) -> Path:
    return journey.mission_dir.parents[1]


def _branches(journey: Journey) -> list[str]:
    return git(journey.repo, "branch", "--format=%(refname:short)").splitlines()


def _root(journey: Journey) -> tuple[str, str]:
    return git(journey.repo, "branch", "--show-current"), git(journey.repo, "rev-parse", "HEAD")


def _approve(journey: Journey) -> None:
    worktree = _worktree(journey)
    journey.sk("agent", "action", "implement", "WP01", "--agent", IMPLEMENTER, "--mission", journey.slug, check=True)
    (worktree / "src" / "one.py").write_text("ONE = 1\n", encoding="utf-8")
    git(worktree, "add", "src/one.py")
    git(worktree, "commit", "-qm", "feat(WP01): one")
    journey.sk("agent", "tasks", "mark-status", "T1", "--wp", "WP01", "--status", "done", "--mission", journey.slug, check=True)
    for lane, agent in (("for_review", IMPLEMENTER), ("in_review", REVIEWER), ("approved", REVIEWER)):
        moved = journey.move("WP01", lane, agent=agent)
        assert moved.returncode == 0, moved.stdout + moved.stderr
    verdict = ("--criterion", "FR-001", "--result", "pass", "--verification-method", "test", "--evidence", "src/one.py", "--actor", "qa")
    journey.sk("agent", "mission", "acceptance-verdict", "--mission", journey.slug, *verdict, check=True)


def _accept(journey: Journey) -> None:
    journey.sk("accept", "--mission", journey.slug, "--mode", "local", "--actor", "op", "--waive-path-conventions", "--waive-reason", "single file", check=True)


@pytest.fixture
def mission(tmp_path: Path) -> Journey:
    return replace(start_default_mission(tmp_path, {"WP01": "src/one.py"}, base_files={"src/one.py": ""}), in_process=True)


@pytest.fixture
def approved(mission: Journey) -> Journey:
    _approve(mission)
    return mission


def test_accept_judges_the_missions_checkout_not_the_users(approved: Journey) -> None:
    before = _root(approved)
    worktree = _worktree(approved)
    (approved.repo / "src" / "shared.py").write_text("A = 2  # the user's own edit\n", encoding="utf-8")
    (worktree / "src" / "one.py").write_text("ONE = 2\n", encoding="utf-8")

    refused = approved.sk("accept", "--mission", approved.slug, "--mode", "local", "--actor", "op", "--waive-path-conventions", "--waive-reason", "single file")
    said = refused.stdout + refused.stderr
    assert refused.returncode != 0 and "src/one.py" in said and "src/shared.py" not in said

    git(worktree, "checkout", "--", "src/one.py")
    _accept(approved)

    assert json.loads((approved.mission_dir / "meta.json").read_text(encoding="utf-8"))["accepted_at"]
    assert git(worktree, "status", "--porcelain") == ""
    assert _root(approved) == before
    assert git(approved.repo, "status", "--porcelain", "-uno") == "M src/shared.py"


def test_a_folder_that_only_the_users_checkout_has_does_not_satisfy_accept(approved: Journey) -> None:
    """Accept names the folder in the Mission's checkout; the same one in the root checkout never lands."""
    accept = ("accept", "--mission", approved.slug, "--mode", "local", "--actor", "op")
    before = approved.sk(*accept)
    for name in ("tests", "docs", "contracts"):
        (approved.repo / name).mkdir(exist_ok=True)
        (approved.repo / name / "note.md").write_text("the user's own\n", encoding="utf-8")
    after = approved.sk(*accept)

    for refused in (before, after):
        said = " ".join((refused.stdout + refused.stderr).split())
        assert refused.returncode != 0 and "path: tests/ (not found)" in said, said
        assert f"These paths belong in the Mission's checkout, {_worktree(approved)}." in said


def test_landing_records_on_the_target_and_removes_worktree_and_branch(approved: Journey) -> None:
    _accept(approved)
    branch = git(_worktree(approved), "branch", "--show-current")

    landed = approved.sk("consolidate", "--mission", approved.slug, check=True)

    meta = json.loads((approved.repo / "kitty-specs" / approved.slug / "meta.json").read_text(encoding="utf-8"))
    assert meta["merged_at"] and "mission_branch" not in meta
    assert (approved.repo / "src" / "one.py").read_text(encoding="utf-8") == "ONE = 1\n"
    assert not _worktree(approved).exists() and branch not in _branches(approved)
    assert _root(approved)[0] == "main" and git(approved.repo, "status", "--porcelain") == ""
    assert approved.lanes()["WP01"] == "done"
    assert "git checkout" not in landed.stdout and "git switch" not in landed.stdout


@pytest.mark.parametrize("left", ["tracked", "untracked"])
def test_uncommitted_work_in_the_worktree_stops_the_landing(approved: Journey, left: str) -> None:
    _accept(approved)
    worktree = _worktree(approved)
    name = "one.py" if left == "tracked" else "new.py"
    (worktree / "src" / name).write_text("ONE = 3\n", encoding="utf-8")
    before = _root(approved), git(worktree, "rev-parse", "HEAD")

    refused = approved.sk("consolidate", "--mission", approved.slug)
    said = refused.stdout + refused.stderr

    assert refused.returncode == 1 and f"src/{name}" in said and str(worktree) in said
    assert (_root(approved), git(worktree, "rev-parse", "HEAD")) == before
    assert (worktree / "src" / name).read_text(encoding="utf-8") == "ONE = 3\n"


@pytest.mark.parametrize("keep", ["--keep-worktree", "--keep-branch"])
def test_keeping_either_keeps_both(approved: Journey, keep: str) -> None:
    _accept(approved)
    branch = git(_worktree(approved), "branch", "--show-current")

    landed = approved.sk("consolidate", "--mission", approved.slug, keep, check=True)

    assert _worktree(approved).is_dir() and branch in _branches(approved)
    assert f"Kept the Mission's worktree {_worktree(approved)}" in landed.stdout
    assert approved.lanes()["WP01"] == "done"
    assert git(approved.repo, "status", "--porcelain") == ""


def test_a_reopened_mission_is_worked_on_its_target_also_when_its_worktree_was_kept(approved: Journey) -> None:
    _accept(approved)
    git(approved.repo, "branch", "before-the-landing")
    approved.sk("consolidate", "--mission", approved.slug, "--keep-worktree", check=True)
    approved.sk("mission", "reopen", approved.slug, "--reason", "one more fix", check=True)
    git(approved.repo, "commit", "-qam", "reopened")
    worktree = _worktree(approved)
    spec = f"kitty-specs/{approved.slug}/spec.md"
    (worktree / spec).write_text("# Spec\n\nedited in the kept worktree\n", encoding="utf-8")
    git(approved.repo, "switch", "-q", "before-the-landing")
    tips = git(approved.repo, "for-each-ref", "--format=%(refname) %(objectname)", "refs/heads/main", "refs/heads/kitty/mission-*")

    for command in (("spec-commit", spec, "-m", "edit"), ("agent", "mission", "check-prerequisites", "--json")):
        refused = approved.sk(*command, "--mission", approved.slug)
        said = refused.stdout + refused.stderr
        assert refused.returncode != 0 and "git switch main" in said and "git worktree add" not in said, said

    assert git(approved.repo, "for-each-ref", "--format=%(refname) %(objectname)", "refs/heads/main", "refs/heads/kitty/mission-*") == tips


def test_a_dry_run_changes_nothing_and_abort_keeps_the_mission(approved: Journey) -> None:
    _accept(approved)
    worktree = _worktree(approved)
    before = _root(approved), git(worktree, "rev-parse", "HEAD")

    approved.sk("consolidate", "--mission", approved.slug, "--dry-run", check=True)
    approved.sk("consolidate", "--mission", approved.slug, "--abort")

    assert (_root(approved), git(worktree, "rev-parse", "HEAD")) == before
    approved.sk("consolidate", "--mission", approved.slug, check=True)
    assert not worktree.exists()


def test_a_failed_landing_keeps_the_missions_worktree_and_resumes(approved: Journey) -> None:
    _accept(approved)
    worktree = _worktree(approved)
    hook = approved.repo / ".git" / "hooks" / "reference-transaction"
    hook.write_text('#!/bin/sh\n[ "$1" = prepared ] || exit 0\nwhile read old new ref; do [ "$ref" = refs/heads/main ] && exit 1; done\nexit 0\n', encoding="utf-8")
    hook.chmod(0o755)
    before = _root(approved)

    failed = approved.sk("consolidate", "--mission", approved.slug)

    assert failed.returncode != 0 and _root(approved) == before
    assert worktree.is_dir() and git(worktree, "status", "--porcelain") == ""
    hook.unlink()
    approved.sk("consolidate", "--mission", approved.slug, "--resume", check=True)
    assert not worktree.exists() and approved.lanes()["WP01"] == "done"


def test_discard_names_uncommitted_files_then_removes_worktree_and_branch(mission: Journey) -> None:
    worktree = _worktree(mission)
    branch = git(worktree, "branch", "--show-current")
    before = _root(mission)
    (worktree / "src" / "draft.py").write_text("X = 1\n", encoding="utf-8")

    refused = mission.sk("mission", "close", "--mission", mission.slug, "--discard", "--force")
    assert refused.returncode == 1 and "src/draft.py" in refused.stdout + refused.stderr
    assert (worktree / "src" / "draft.py").is_file() and branch in _branches(mission)

    (worktree / "src" / "draft.py").unlink()
    mission.sk("mission", "close", "--mission", mission.slug, "--discard", "--force", check=True)

    assert not worktree.exists() and branch not in _branches(mission)
    assert _root(mission) == before and git(mission.repo, "status", "--porcelain") == ""


def test_the_landing_refusals_name_the_target_branch_and_the_missing_worktree(approved: Journey) -> None:
    _accept(approved)
    worktree = _worktree(approved)
    git(approved.repo, "switch", "-qc", "side")

    elsewhere = approved.sk("consolidate", "--mission", approved.slug)
    said = elsewhere.stdout + elsewhere.stderr
    assert elsewhere.returncode == 1 and "main" in said and "git checkout kitty/" not in said and "git switch kitty/" not in said

    git(approved.repo, "switch", "-q", "main")
    git(approved.repo, "worktree", "remove", "--force", str(worktree))
    for command in (("accept",), ("consolidate",), ("mission", "close", "--discard", "--force")):
        refused = approved.sk(*command, "--mission", approved.slug)
        said = refused.stdout + refused.stderr
        assert refused.returncode != 0 and f"git worktree add .worktrees/{worktree.name} " in said and "Traceback" not in said, said


def _stop_before_cleanup(journey: Journey) -> None:
    """Run ``consolidate`` and end the process the way a kill does, once the landing is verified and recorded."""
    script = (
        "import os, sys; from specify_cli.consolidation import phase_teardown as t; "
        "t._release_own_worktree = lambda run: os._exit(9); from specify_cli import main; sys.argv[0] = 'spec-kitty'; main()"
    )
    command = [sys.executable, "-c", script, "consolidate", "--mission", journey.slug]
    killed = subprocess.run(command, cwd=journey.repo, env=journey.env, capture_output=True, text=True, timeout=400)
    assert killed.returncode == 9, killed.stdout + killed.stderr


def test_a_commit_made_after_the_landing_is_named_and_kept(approved: Journey) -> None:
    _accept(approved)
    _stop_before_cleanup(approved)
    worktree = _worktree(approved)
    branch = git(worktree, "branch", "--show-current")
    (worktree / "src" / "one.py").write_text("LATE = 1\n", encoding="utf-8")
    git(worktree, "commit", "-qam", "late")
    late = git(worktree, "rev-parse", "HEAD")

    resumed = approved.sk("consolidate", "--mission", approved.slug, "--resume")

    said = resumed.stdout + resumed.stderr
    assert resumed.returncode == 75 and "COORD_MOVED_AFTER_LANDING" in said and late[:12] in said
    assert worktree.is_dir() and git(approved.repo, "rev-parse", branch) == late


def test_a_file_that_appears_after_the_landing_is_named_and_kept_until_moved(approved: Journey) -> None:
    _accept(approved)
    _stop_before_cleanup(approved)
    worktree = _worktree(approved)
    (worktree / "late.txt").write_text("mine\n", encoding="utf-8")

    refused = approved.sk("consolidate", "--mission", approved.slug, "--resume")
    assert refused.returncode == 1 and "late.txt" in refused.stdout + refused.stderr

    (worktree / "late.txt").rename(approved.repo.parent / "late.txt")
    approved.sk("consolidate", "--mission", approved.slug, "--resume", check=True)
    assert not worktree.exists()


def test_a_locked_worktree_is_kept_and_the_landing_finishes_after_the_unlock(approved: Journey) -> None:
    _accept(approved)
    worktree = _worktree(approved)
    git(approved.repo, "worktree", "lock", str(worktree))

    kept = approved.sk("consolidate", "--mission", approved.slug)
    said = kept.stdout + kept.stderr
    assert kept.returncode == 1 and "Traceback" not in said and f"git worktree unlock {worktree}" in said

    git(approved.repo, "worktree", "unlock", str(worktree))
    approved.sk("consolidate", "--mission", approved.slug, "--resume", check=True)
    assert not worktree.exists()


def test_ignored_files_are_named_before_the_worktree_goes(approved: Journey) -> None:
    _accept(approved)
    worktree = _worktree(approved)
    with (approved.repo / ".git" / "info" / "exclude").open("a", encoding="utf-8") as exclude:
        exclude.write("\n*.secret\n")
    (worktree / "my.secret").write_text("only copy\n", encoding="utf-8")

    asked = subprocess.run(
        [sys.executable, "-m", "specify_cli", "mission", "close", "--mission", approved.slug, "--discard"],
        cwd=approved.repo, env=approved.env, input="no\n", capture_output=True, text=True, timeout=400,
    )  # fmt: skip
    assert "my.secret" in asked.stdout and (worktree / "my.secret").is_file()

    kept = approved.sk("consolidate", "--mission", approved.slug, "--keep-worktree", check=True)
    assert "my.secret" not in kept.stdout and (worktree / "my.secret").is_file()


def test_a_landing_names_the_ignored_files_it_deletes_before_anything_moves(approved: Journey) -> None:
    _accept(approved)
    worktree = _worktree(approved)
    with (approved.repo / ".git" / "info" / "exclude").open("a", encoding="utf-8") as exclude:
        exclude.write("\n*.secret\n")
    (worktree / "my.secret").write_text("only copy\n", encoding="utf-8")

    landed = approved.sk("consolidate", "--mission", approved.slug, check=True)

    assert landed.stdout.index("my.secret") < landed.stdout.index("Merging mission branch into main")
