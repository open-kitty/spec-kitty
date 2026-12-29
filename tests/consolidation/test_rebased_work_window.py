"""A rebase keeps a work package's work window: it follows the opening commit's rebased copy (Operator ruling, 29 Dec 2026).

``wp_evidence.owned_change_verdict`` opens the window at the commit recorded at the claim. A rebase
rewrites that commit's SHA and keeps its change, so the window opens at the one commit on the branch
with the same patch-id; no copy, more than one, or a copy only the upstream carries refuses.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from specify_cli.consolidation import wp_evidence
from specify_cli.status import StatusEvent

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

_SLUG = "fx"
_BRANCH = "kitty/mission-fx"


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


def _commit(repo: Path, path: str, content: str, message: str) -> str:
    target = repo / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", message)
    return _git(repo, "rev-parse", "HEAD")


def _repo(tmp_path: Path, *, mission_branch: str | None = _BRANCH) -> Path:
    """A ``single_branch`` Mission checked out on its write branch: *mission_branch*, or its target ``main``."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    for key, value in (("user.name", "QA"), ("user.email", "qa@example.invalid"), ("commit.gpgsign", "false")):
        _git(repo, "config", key, value)
    meta: dict[str, object] = {"mission_slug": _SLUG, "topology": "single_branch", "target_branch": "main"}
    if mission_branch is not None:
        meta["mission_branch"] = mission_branch
    _commit(repo, f"kitty-specs/{_SLUG}/meta.json", json.dumps(meta), "seed")
    if mission_branch is not None:
        _git(repo, "checkout", "-q", "-b", mission_branch)
    return repo


def _verdict(repo: Path, open_sha: str) -> wp_evidence.OwnedChangeVerdict:
    claim = StatusEvent.from_dict(
        {
            "event_id": "01AAAAAAAAAAAAAAAAAAAAA001",
            "at": "2026-12-29T12:00:00+00:00",
            "wp_id": "WP01",
            "from_lane": "planned",
            "to_lane": "claimed",
            "actor": "alice",
            "evidence": None,
            "execution_mode": "worktree",
            "mission_slug": _SLUG,
            "force": False,
            "reason": None,
            "review_ref": None,
            "policy_metadata": {"wp_window": {"schema_version": 1, "open_sha": open_sha}},
        }
    )
    return wp_evidence.owned_change_verdict(repo, _SLUG, "WP01", ["src/m1/**"], lambda: [claim])


def test_the_window_follows_the_opening_commit_through_a_rebase(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    opened = _commit(repo, "notes.md", "planning\n", "planning")
    _commit(repo, "src/m1/a.py", "X = 1\n", "the work")
    _git(repo, "checkout", "-q", "main")
    _commit(repo, "src/m1/upstream.py", "Y = 1\n", "upstream change on an owned path")
    _git(repo, "checkout", "-q", _BRANCH)
    _git(repo, "rebase", "-q", "main")

    verdict = _verdict(repo, opened)

    assert verdict.present and verdict.window == (_git(repo, "rev-parse", "HEAD~1"), _git(repo, "rev-parse", "HEAD"))


def test_upstream_work_never_counts_after_a_rebase(tmp_path: Path) -> None:
    """The window still judges: with no work after the copy, the upstream's change to an owned path is not evidence."""
    repo = _repo(tmp_path)
    opened = _commit(repo, "notes.md", "planning\n", "planning")
    _git(repo, "checkout", "-q", "main")
    _commit(repo, "src/m1/upstream.py", "Y = 1\n", "upstream change on an owned path")
    _git(repo, "checkout", "-q", _BRANCH)
    _git(repo, "rebase", "-q", "main")

    assert _verdict(repo, opened).code == wp_evidence.IMPLEMENTATION_MISSING


def test_a_pull_with_rebase_on_the_target_branch_keeps_the_window(tmp_path: Path) -> None:
    """The write branch is the target itself: its remote-tracking branch is not another upstream, also after a push."""
    repo = _repo(tmp_path, mission_branch=None)
    origin = tmp_path / "origin.git"
    _git(repo, "init", "-q", "--bare", "-b", "main", str(origin))
    _git(repo, "remote", "add", "origin", str(origin))
    _git(repo, "push", "-q", "-u", "origin", "main")
    other = tmp_path / "other"
    _git(repo, "clone", "-q", str(origin), str(other))
    for key, value in (("user.name", "QA"), ("user.email", "qa@example.invalid"), ("commit.gpgsign", "false")):
        _git(other, "config", key, value)
    _commit(other, "teammate.txt", "x\n", "a teammate's change")
    _git(other, "push", "-q", "origin", "main")
    opened = _commit(repo, "notes.md", "claim\n", "claim")
    _commit(repo, "src/m1/a.py", "X = 1\n", "the work")
    _git(repo, "pull", "-q", "--rebase", "origin", "main")

    assert _verdict(repo, opened).present
    _git(repo, "push", "-q", "origin", "main")
    assert _verdict(repo, opened).present


@pytest.mark.parametrize(
    ("case", "why"),
    [
        ("rewritten", "no commit on the branch carries its change"),
        ("ambiguous", "more than one commit on the branch carries its change"),
        ("upstream_only", "only the branch it was rebased onto carries its change"),
        ("empty", "it carries no change to follow"),
        ("absent", "the commit is not in this clone"),
    ],
)
def test_an_opening_commit_without_exactly_one_copy_is_not_guessed(tmp_path: Path, case: str, why: str) -> None:
    repo = _repo(tmp_path)
    base = _git(repo, "rev-parse", "HEAD")
    if case == "empty":
        _git(repo, "commit", "-q", "--allow-empty", "-m", "claim")
        opened = _git(repo, "rev-parse", "HEAD")
    else:
        opened = _commit(repo, "notes.md", "claim\n", "claim")
    _git(repo, "reset", "-q", "--hard", base)
    if case == "ambiguous":
        _git(repo, "cherry-pick", opened)
        _git(repo, "commit", "-q", "--amend", "-m", "copy one")
        _git(repo, "revert", "--no-edit", "HEAD")
        _git(repo, "cherry-pick", opened)
    elif case == "upstream_only":
        _git(repo, "checkout", "-q", "main")
        _commit(repo, "teammate.txt", "x\n", "a teammate's change")
        _git(repo, "cherry-pick", opened)
        _git(repo, "checkout", "-q", _BRANCH)
        _git(repo, "rebase", "-q", "main")
    _commit(repo, "src/m1/a.py", "X = 1\n", "the work")
    if case == "absent":
        opened = "0123456789" * 4

    verdict = _verdict(repo, opened)

    assert verdict.code == wp_evidence.EVIDENCE_WINDOW_UNCOMPUTABLE and why in verdict.detail, verdict
