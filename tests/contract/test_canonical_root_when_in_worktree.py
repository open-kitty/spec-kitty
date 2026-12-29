"""Contract test for the canonical-root resolver (WP03/T016, FR-013).

Pins two contracts:

1. ``resolve_canonical_root`` returns the main repo root (not the
   worktree path) when called from inside a real ``git worktree``.
2. ``emit_status_transition`` from inside a worktree appends to the
   *canonical* repo's ``status.events.jsonl``, not to a stale copy
   under the worktree.

A real ``git worktree add`` is used so the ``commondir`` parsing path
is exercised end-to-end.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from specify_cli.status.emit import emit_status_transition
from specify_cli.workspace.root_resolver import (
    _reset_cache,
    resolve_canonical_root,
)
from tests._support.mission_definition import ensure_recorded_lifecycle
from tests._support.status_seed import seed_status_rows, status_rows


pytestmark = [pytest.mark.contract, pytest.mark.git_repo]


def _git(cwd: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


def _bootstrap_repo(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    _git(path, "init", "--initial-branch=main")
    _git(path, "config", "user.email", "test@example.com")
    _git(path, "config", "user.name", "Test")
    _git(path, "config", "commit.gpgsign", "false")
    (path / "README.md").write_text("hi\n", encoding="utf-8")
    _git(path, "add", "README.md")
    _git(path, "commit", "-m", "init")
    return path.resolve()


def _bootstrap_mission(repo: Path, slug: str) -> Path:
    feature_dir = repo / "kitty-specs" / slug
    feature_dir.mkdir(parents=True)
    (feature_dir / "meta.json").write_text(
        json.dumps({"mission_slug": slug, "mission_id": "01KNXQSBGG0000000000000001", "target_branch": "main"}),
        encoding="utf-8",
    )
    ensure_recorded_lifecycle(feature_dir)
    return feature_dir


@pytest.fixture(autouse=True)
def _clear_cache():
    _reset_cache()
    yield
    _reset_cache()


@pytest.mark.contract
@pytest.mark.git_repo
def test_canonical_root_resolves_from_inside_worktree(tmp_path: Path) -> None:
    repo = _bootstrap_repo(tmp_path / "main")
    worktree = tmp_path / "wt-feature"
    _git(repo, "worktree", "add", "-b", "feature-branch", str(worktree))

    nested = worktree / "src" / "deep"
    nested.mkdir(parents=True)

    assert resolve_canonical_root(worktree) == repo
    assert resolve_canonical_root(nested) == repo


@pytest.mark.contract
@pytest.mark.git_repo
def test_emit_from_a_worktree_moves_the_missions_one_ledger(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Status emitted from a worktree CWD is recorded in the Mission's ledger; no checkout gets a status file."""
    slug = "fixture-mission"
    repo = _bootstrap_repo(tmp_path / "main")
    canonical_feature_dir = _bootstrap_mission(repo, slug)

    # Seed WP01 out of the non-display 'genesis' state into 'planned' (as
    # finalize-tasks does) so the claimed transition is legal.
    seed_event = {
        "actor": "seed",
        "at": "2026-05-31T00:00:00+00:00",
        "event_id": "01HXYZ0123456789ABCDEFGS01",
        "evidence": None,
        "execution_mode": "worktree",
        "force": False,
        "from_lane": "genesis",
        "mission_slug": slug,
        "reason": "seed",
        "review_ref": None,
        "to_lane": "planned",
        "wp_id": "WP01",
    }
    seed_status_rows(canonical_feature_dir, [seed_event])

    worktree = tmp_path / "wt-feature"
    _git(repo, "worktree", "add", "-b", "feature", str(worktree))

    # Caller passes the worktree-rooted feature_dir, simulating a stale
    # path computed inside the worktree.
    worktree_feature_dir = worktree / "kitty-specs" / slug

    monkeypatch.chdir(worktree)
    emit_status_transition(
        feature_dir=worktree_feature_dir,
        mission_slug=slug,
        wp_id="WP01",
        to_lane="claimed",
        actor="contract-test",
    )

    moves = [row for row in status_rows(canonical_feature_dir) if "to_lane" in row]
    assert [(row["wp_id"], row["to_lane"]) for row in moves] == [("WP01", "planned"), ("WP01", "claimed")]
    for feature_dir in (canonical_feature_dir, worktree_feature_dir):
        assert not (feature_dir / "status.events.jsonl").exists()
