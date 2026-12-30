"""Integration tests for WP06 (#1348) -- the four migrated workflow call sites.

These tests verify the contract that closes #1348:

1. A forced commit failure restores the transaction's artifacts byte for
   byte (SC-05, NFR-001) and advances no branch.

2. The bookkeeping commit lands on the **coordination branch**, never
   on ``main``, even when the operator is on ``main`` at the time of
   invocation (FR-005, SC-08).

3. Two lanes running in parallel both keep their move, serialised by the
   feature-status lock (SC-02, SC-12).

The tests intentionally avoid spawning the ``spec-kitty`` binary in a
fresh subprocess for every case -- they exercise the same code paths
in-process so the assertions can be cheap and deterministic. The
forced-failure test (SC-05) uses a pre-commit hook installed at the
git level so the failure is **real**, not mocked.
"""

from __future__ import annotations

import json
import subprocess
import threading
from pathlib import Path
from typing import Any

import pytest
from tests._support.status_seed import seed_status_events, status_rows
from specify_cli.status import Lane, StatusEvent

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

from specify_cli.coordination.transaction import (
    BookkeepingCommitFailed,
    BookkeepingTransaction,
)
from specify_cli.status.emit import build_status_event


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _run(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Run a git command and return the completed process."""
    return subprocess.run(
        list(args),
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=False,
        encoding="utf-8",
    )


def _init_git_repo(repo_root: Path) -> None:
    """Initialise an isolated git repo with ``main`` as the default branch."""
    _run(repo_root, "git", "init", "--initial-branch=main")
    _run(repo_root, "git", "config", "user.email", "test@example.invalid")
    _run(repo_root, "git", "config", "user.name", "WP06 Test")
    _run(repo_root, "git", "config", "commit.gpgsign", "false")
    # Seed an initial commit so HEAD exists.
    (repo_root / "README.md").write_text("seed\n", encoding="utf-8")
    _run(repo_root, "git", "add", "README.md")
    _run(repo_root, "git", "commit", "-m", "seed")


def _make_mission(
    repo_root: Path,
    *,
    mission_slug: str = "wp06-flow-mission",
    mission_id: str = "01JZZZZZZZZZZZZZZZZZZZZZZZ",
) -> tuple[Path, str, str, str]:
    """Create the kitty-specs mission scaffold and a coord branch.

    Returns ``(feature_dir, mission_slug, mission_id, mid8)``.
    """
    mid8 = mission_id[:8]
    feature_dir = repo_root / "kitty-specs" / f"{mission_slug}-{mid8}"
    feature_dir.mkdir(parents=True, exist_ok=True)

    coord_branch = f"kitty/mission-{mission_slug}-{mid8}"
    (feature_dir / "meta.json").write_text(
        json.dumps(
            {
                "mission_id": mission_id,
                "mission_slug": mission_slug,
                "mid8": mid8,
                "coordination_branch": coord_branch,
                "mission_type": "software-dev",
                "target_branch": "main",
                "created_at": "2026-05-28T00:00:00+00:00",
                "friendly_name": "WP06 flow mission",
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    # Create the coord branch from main so the coordination worktree
    # can be checked out against it.
    _run(repo_root, "git", "branch", coord_branch)

    return feature_dir, mission_slug, mission_id, mid8


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def repo_root(tmp_path: Path) -> Path:
    """A fresh git repo with an empty mission scaffold."""
    _init_git_repo(tmp_path)
    return tmp_path


@pytest.fixture()
def mission(repo_root: Path) -> dict[str, Any]:
    """Create a mission with a coordination branch and return its handles."""
    feature_dir, mission_slug, mission_id, mid8 = _make_mission(repo_root)
    return {
        "feature_dir": feature_dir,
        "mission_slug": mission_slug,
        "mission_id": mission_id,
        "mid8": mid8,
        "coord_branch": f"kitty/mission-{mission_slug}-{mid8}",
    }


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def _planned(mission: dict[str, Any], *wp_ids: str) -> None:
    """Record each work package's first move in the Mission's ledger."""
    seed_status_events(
        mission["feature_dir"],
        [
            StatusEvent(
                event_id=f"seed-{wp_id}",
                mission_slug=mission["mission_slug"],
                wp_id=wp_id,
                from_lane=Lane.GENESIS,
                to_lane=Lane.PLANNED,
                at="2026-05-28T00:00:00+00:00",
                actor="fixture",
                force=False,
                execution_mode="worktree",
            )
            for wp_id in wp_ids
        ],
    )


def _acquire(repo_root: Path, mission: dict[str, Any], operation: str) -> BookkeepingTransaction:
    return BookkeepingTransaction.acquire(
        repo_root=repo_root,
        mission_id=mission["mission_id"],
        mission_slug=mission["mission_slug"],
        mid8=mission["mid8"],
        destination_ref=mission["coord_branch"],
        operation=operation,
        timeout=20.0,
    )


def _claimed(mission: dict[str, Any], wp_id: str) -> StatusEvent:
    return build_status_event(
        mission_slug=mission["mission_slug"],
        mission_id=mission["mission_id"],
        wp_id=wp_id,
        from_lane="planned",
        to_lane="claimed",
        actor="claude",
    )


def _claimed_wps(mission: dict[str, Any]) -> list[str]:
    return [str(row["wp_id"]) for row in status_rows(mission["feature_dir"]) if row.get("to_lane") == "claimed"]


def _head(repo_root: Path, ref: str) -> str:
    return _run(repo_root, "git", "rev-parse", ref).stdout.strip()


def test_bookkeeping_commit_lands_on_the_coordination_branch(repo_root: Path, mission: dict[str, Any]) -> None:
    """SC-08: with the operator on ``main``, the claim is recorded and its artifact lands on the coordination branch."""
    _planned(mission, "WP01")
    assert _run(repo_root, "git", "branch", "--show-current").stdout.strip() == "main"
    main_before = _head(repo_root, "main")

    with _acquire(repo_root, mission, "planned -> claimed for WP01") as txn:
        txn.append_event(_claimed(mission, "WP01"))
        txn.write_artifact(txn.feature_dir / "notes.md", b"claimed\n")
        receipt = txn.commit("chore: WP01 claimed for implementation [claude]")

    assert _claimed_wps(mission) == ["WP01"]
    assert receipt.commit_sha == _head(repo_root, mission["coord_branch"]) != main_before
    assert _head(repo_root, "main") == main_before


def test_a_rejected_commit_restores_the_artifact_and_keeps_the_recorded_move(repo_root: Path, mission: dict[str, Any]) -> None:
    """SC-05 / NFR-001: a real pre-commit hook rejects the commit.

    The artifact is byte-identical to its state before the transaction and no branch advances;
    the move the write service already recorded stays recorded.
    """
    _planned(mission, "WP01")
    with _acquire(repo_root, mission, "seed the coordination worktree") as txn:
        artifact = txn.feature_dir / "notes.md"
        txn.write_artifact(artifact, b"before\n")
    heads_before = _head(repo_root, mission["coord_branch"]), _head(repo_root, "main")

    hook = repo_root / ".git" / "hooks" / "pre-commit"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\necho 'WP06 forced rejection' >&2\nexit 1\n")
    hook.chmod(0o755)

    def _commit_rejected_transaction() -> None:
        with _acquire(repo_root, mission, "planned -> claimed for WP01") as txn:
            txn.append_event(_claimed(mission, "WP01"))
            txn.write_artifact(artifact, b"after\n")
            txn.commit("status: WP01 claimed for implementation")

    with pytest.raises(BookkeepingCommitFailed, match=r"safe_commit (recovery )?failed on"):
        _commit_rejected_transaction()

    assert artifact.read_bytes() == b"before\n"
    assert (_head(repo_root, mission["coord_branch"]), _head(repo_root, "main")) == heads_before
    assert _claimed_wps(mission) == ["WP01"]


def test_two_concurrent_transactions_serialise(repo_root: Path, mission: dict[str, Any]) -> None:
    """SC-02 / SC-12: two lanes that claim at the same time both keep their move and their artifact."""
    _planned(mission, "WP01", "WP02")
    with _acquire(repo_root, mission, "seed the coordination worktree") as txn:
        txn.write_artifact(txn.feature_dir / "notes.md", b"seed\n")
    errors: list[BaseException] = []

    def _emit(wp_id: str) -> None:
        try:
            with _acquire(repo_root, mission, f"planned -> claimed for {wp_id}") as txn:
                txn.append_event(_claimed(mission, wp_id))
                txn.write_artifact(txn.feature_dir / f"{wp_id}.md", wp_id.encode())
        except BaseException as exc:  # noqa: BLE001 — surface in main thread
            errors.append(exc)

    threads = [threading.Thread(target=_emit, args=(wp_id,)) for wp_id in ("WP01", "WP02")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    assert not errors, f"parallel transactions raised: {errors}"
    assert sorted(_claimed_wps(mission)) == ["WP01", "WP02"]
    committed = _run(repo_root, "git", "ls-tree", "-r", "--name-only", mission["coord_branch"]).stdout
    assert "/WP01.md" in committed
    assert "/WP02.md" in committed
