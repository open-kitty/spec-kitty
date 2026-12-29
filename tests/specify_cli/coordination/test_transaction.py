"""Unit tests for ``specify_cli.coordination.transaction`` (WP05 T022–T025).

Covers:

* Happy path: ``acquire → append_event → write_artifact → commit → release``.
* Pre-flight refusal short-circuits BEFORE any disk write.
* Commit failure triggers byte-identical rollback (verified via SHA-256).
* Double event_id raises ``BookkeepingDoubleEventId``.
* Deferred outbound runs on success, in registration order.
* Deferred outbound skipped on rollback.
* Deferred outbound individual failure logged, others still run.
* Nested-lock attempt times out.
"""

from __future__ import annotations

import logging
import os
import subprocess
import threading
from pathlib import Path
from typing import Any

import pytest

import specify_cli.coordination.transaction as transaction_module
from kernel.git import GitCommandError
from specify_cli.coordination.transaction import (
    BookkeepingCommitFailed,
    BookkeepingDoubleEventId,
    BookkeepingError,
    BookkeepingLockTimeout,
    BookkeepingPolicyRefused,
    BookkeepingTransaction,
)
from specify_cli.coordination.workspace import CoordinationWorkspace
from specify_cli.core.commit_guard import GuardCapability
from specify_cli.git.commit_helpers import SafeCommitRecoveryFailed
from specify_cli.status.emit import build_status_event
from specify_cli.status.store import read_events
from specify_cli.status.models import StatusEvent
from tests._support.status_seed import seed_status_events

pytestmark = [pytest.mark.unit, pytest.mark.git_repo]


MISSION_SLUG = "demo-feature"
MID8 = "01J6XW9K"
# commit() wraps every safe_commit failure in this wording; matching it pins the
# raise to commit(), not to append_event() or write_artifact() in the same block.
_COMMIT_FAILED = r"safe_commit (recovery )?failed on"
MISSION_ID = "01J6XW9K00000000000000000P"  # 26-char placeholder ULID
COORD_BRANCH = f"kitty/mission-{MISSION_SLUG}-{MID8}"
FEATURE_DIRNAME = f"{MISSION_SLUG}-{MID8}"


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """Tmp repo with the coordination branch pre-created (post-WP03 state)."""
    r = tmp_path / "repo"
    r.mkdir()
    _git(r, "init", "-q", "-b", "main")
    _git(r, "config", "user.email", "t@example.com")
    _git(r, "config", "user.name", "Test")
    _git(r, "config", "commit.gpgsign", "false")
    (r / "seed.txt").write_text("seed\n")
    _git(r, "add", "seed.txt")
    _git(r, "commit", "-q", "-m", "initial")
    _git(r, "branch", COORD_BRANCH)
    return r


def _make_event(wp_id: str = "WP01", to_lane: str = "claimed") -> StatusEvent:
    return build_status_event(
        mission_slug=MISSION_SLUG,
        mission_id=MISSION_ID,
        wp_id=wp_id,
        from_lane="planned",
        to_lane=to_lane,
        actor="implementer-ivan",
    )


def _seed_planned(repo: Path) -> None:
    """Record WP01, WP02 and WP03 as ``planned``, so a claim continues their recorded state."""
    seed_status_events(
        repo / "kitty-specs" / FEATURE_DIRNAME,
        [
            build_status_event(mission_slug=MISSION_SLUG, mission_id=MISSION_ID, wp_id=wp_id, from_lane="genesis", to_lane="planned", actor="finalize-tasks")
            for wp_id in ("WP01", "WP02", "WP03")
        ],
    )


def _recorded(repo: Path) -> list[tuple[str, str]]:
    """The recorded moves after the seed, as ``(work package, lane)``."""
    return [(event.wp_id, str(event.to_lane)) for event in read_events(repo / "kitty-specs" / FEATURE_DIRNAME)][3:]


def _write_modern_meta(repo: Path, coordination_branch: str = COORD_BRANCH) -> None:
    feature_dir = repo / "kitty-specs" / FEATURE_DIRNAME
    feature_dir.mkdir(parents=True)
    (feature_dir / "meta.json").write_text(
        (
            "{\n"
            f'  "mission_id": "{MISSION_ID}",\n'
            f'  "mission_slug": "{FEATURE_DIRNAME}",\n'
            f'  "target_branch": "main",\n'
            f'  "coordination_branch": "{coordination_branch}"\n'
            "}\n"
        ),
        encoding="utf-8",
    )


def _write_legacy_meta(repo: Path) -> None:
    feature_dir = repo / "kitty-specs" / FEATURE_DIRNAME
    feature_dir.mkdir(parents=True)
    (feature_dir / "meta.json").write_text(
        (f'{{\n  "mission_id": "{MISSION_ID}",\n  "mission_slug": "{FEATURE_DIRNAME}",\n  "target_branch": "main"\n}}\n'),
        encoding="utf-8",
    )


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------


def test_acquire_creates_coord_worktree_and_holds_lock(repo: Path) -> None:
    """A fresh acquire creates the coord worktree and returns a usable txn."""
    with BookkeepingTransaction.acquire(
        repo_root=repo,
        mission_id=MISSION_ID,
        mission_slug=MISSION_SLUG,
        mid8=MID8,
        destination_ref=COORD_BRANCH,
        operation="test_happy",
    ) as txn:
        assert txn.worktree_root.exists()
        assert txn.feature_dir.parent.name == "kitty-specs"
        assert txn.destination_ref == COORD_BRANCH


def test_concurrent_first_acquire_serializes_coord_worktree_creation(repo: Path) -> None:
    """Concurrent first use must not race ``git worktree add``."""
    _write_modern_meta(repo)
    worktree_path = CoordinationWorkspace.worktree_path(repo, MISSION_SLUG, MID8)
    assert not worktree_path.exists()

    barrier = threading.Barrier(8)
    results: list[str] = []
    lock = threading.Lock()

    def worker() -> None:
        barrier.wait()
        try:
            with BookkeepingTransaction.acquire(
                repo_root=repo,
                mission_id=MISSION_ID,
                mission_slug=MISSION_SLUG,
                mid8=MID8,
                destination_ref=COORD_BRANCH,
                operation="concurrent_first_acquire",
                timeout=10.0,
            ) as txn:
                if txn.worktree_root != worktree_path:
                    raise AssertionError(f"expected worktree_root={worktree_path}, got {txn.worktree_root}")
        except Exception as exc:  # noqa: BLE001 - test records all failures
            outcome = f"{type(exc).__name__}: {exc}"
        else:
            outcome = "ok"
        with lock:
            results.append(outcome)

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert results == ["ok"] * 8


def test_append_event_then_commit_returns_receipt(repo: Path) -> None:
    _write_modern_meta(repo)
    _seed_planned(repo)
    with BookkeepingTransaction.acquire(
        repo_root=repo,
        mission_id=MISSION_ID,
        mission_slug=MISSION_SLUG,
        mid8=MID8,
        destination_ref=COORD_BRANCH,
        operation="test_emit",
    ) as txn:
        recorded = txn.append_event(_make_event())
        txn.write_artifact(txn.feature_dir / "trace.md", b"claimed\n")
        receipt = txn.commit("status: WP01 → claimed")
        assert receipt.commit_sha == _git(txn.worktree_root, "rev-parse", "HEAD").stdout.strip()
        assert receipt.event_ids == (recorded.event_id,)
        assert receipt.destination_ref == COORD_BRANCH
        assert _git(txn.worktree_root, "show", "--name-only", "--format=", "HEAD").stdout.split() == [f"kitty-specs/{FEATURE_DIRNAME}/trace.md"]

    assert read_events(repo / "kitty-specs" / FEATURE_DIRNAME)[-1].event_id == recorded.event_id


def test_a_recorded_move_with_no_file_commits_nothing(repo: Path) -> None:
    """The status is the service's record: the receipt is a no-op pinned at HEAD and no branch moves (C-008)."""
    _write_modern_meta(repo)
    _seed_planned(repo)
    with BookkeepingTransaction.acquire(
        repo_root=repo,
        mission_id=MISSION_ID,
        mission_slug=MISSION_SLUG,
        mid8=MID8,
        destination_ref=COORD_BRANCH,
        operation="record_only",
    ) as txn:
        head = _git(txn.worktree_root, "rev-parse", "HEAD").stdout.strip()
        txn.append_event(_make_event())
        receipt = txn.commit("status: WP01 → claimed")
        assert receipt.is_noop is True
        assert receipt.commit_sha == head == _git(txn.worktree_root, "rev-parse", "HEAD").stdout.strip()
        assert _git(txn.worktree_root, "status", "--porcelain").stdout == ""

    assert _recorded(repo) == [("WP01", "claimed")]


def test_legacy_transaction_appends_to_primary_checkout(
    repo: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Legacy no-coordination-branch missions write through primary contract."""
    _write_legacy_meta(repo)
    _seed_planned(repo)
    monkeypatch.chdir(repo)
    monkeypatch.setenv("SPEC_KITTY_TEST_MODE", "1")

    with BookkeepingTransaction.acquire(
        repo_root=repo,
        mission_id=MISSION_ID,
        mission_slug=MISSION_SLUG,
        mid8=MID8,
        destination_ref=COORD_BRANCH,
        operation="legacy_emit",
        capability=GuardCapability.TEST_MODE,
    ) as txn:
        assert txn.worktree_root == repo
        assert txn.destination_ref == "main"
        txn.append_event(_make_event())
        txn.write_artifact(txn.feature_dir / "trace.md", b"claimed\n")
        txn.commit("status: legacy emit")

    assert _recorded(repo) == [("WP01", "claimed")]
    assert _git(repo, "show", f"main:kitty-specs/{FEATURE_DIRNAME}/trace.md").stdout == "claimed\n"
    assert not (repo / ".worktrees" / f"{FEATURE_DIRNAME}-coord" / "kitty-specs" / FEATURE_DIRNAME).exists()


# ---------------------------------------------------------------------------
# Pre-flight refusal
# ---------------------------------------------------------------------------


def test_policy_refusal_short_circuits_before_any_write(repo: Path) -> None:
    """Refusing on ``main`` happens BEFORE the lock is acquired or any file written."""
    with pytest.raises(BookkeepingPolicyRefused) as excinfo:
        BookkeepingTransaction.acquire(
            repo_root=repo,
            mission_id=MISSION_ID,
            mission_slug=MISSION_SLUG,
            mid8=MID8,
            destination_ref="main",
            operation="forbidden_emit",
        )

    assert excinfo.value.verdict.error_code == "PROTECTED_BRANCH_REFUSED"
    assert not (repo / ".worktrees").exists(), "no coordination worktree was opened"


def test_protected_target_ref_recovers_only_with_explicit_coord_meta(repo: Path) -> None:
    """Modern meta can prove ``main`` is the target, not the bookkeeping destination."""
    _write_modern_meta(repo)

    with BookkeepingTransaction.acquire(
        repo_root=repo,
        mission_id=MISSION_ID,
        mission_slug=MISSION_SLUG,
        mid8=MID8,
        destination_ref="main",
        operation="recover_target_ref",
    ) as txn:
        assert txn.destination_ref == COORD_BRANCH
        assert txn.worktree_root == CoordinationWorkspace.worktree_path(repo, MISSION_SLUG, MID8)


def test_protected_target_ref_with_mismatched_coord_meta_refused(repo: Path) -> None:
    """A protected caller ref must not be laundered through spoofed coordination metadata."""
    _write_modern_meta(repo, coordination_branch="kitty/mission-other-01J6XW9K")

    with pytest.raises(BookkeepingPolicyRefused) as excinfo:
        BookkeepingTransaction.acquire(
            repo_root=repo,
            mission_id=MISSION_ID,
            mission_slug=MISSION_SLUG,
            mid8=MID8,
            destination_ref="main",
            operation="recover_target_ref",
        )

    assert excinfo.value.verdict.error_code == "PROTECTED_BRANCH_REFUSED"


def test_destination_ref_refs_heads_prefix_refused(repo: Path) -> None:
    """A long-form ref is refused as INVALID_SHAPE (C-016)."""
    with pytest.raises(BookkeepingPolicyRefused) as excinfo:
        BookkeepingTransaction.acquire(
            repo_root=repo,
            mission_id=MISSION_ID,
            mission_slug=MISSION_SLUG,
            mid8=MID8,
            destination_ref=f"refs/heads/{COORD_BRANCH}",
            operation="long_form",
        )
    assert excinfo.value.verdict.error_code == "DESTINATION_REF_INVALID_SHAPE"


def test_mission_slug_path_traversal_is_rejected(repo: Path) -> None:
    """User-controlled mission selectors must not escape kitty-specs/."""
    with pytest.raises(BookkeepingError, match="safe path segment"):
        BookkeepingTransaction.acquire(
            repo_root=repo,
            mission_id=MISSION_ID,
            mission_slug="../escape",
            mid8=MID8,
            destination_ref=COORD_BRANCH,
            operation="unsafe_slug",
        )


@pytest.mark.parametrize(
    ("field_name", "mission_slug", "mid8"),
    [
        ("mission_slug", " demo-feature", MID8),
        ("mission_slug", "demo-feature ", MID8),
        ("mid8", MISSION_SLUG, " 01J6XW9K"),
        ("mid8", MISSION_SLUG, "01J6XW9K "),
    ],
)
def test_whitespace_bearing_selectors_are_rejected(
    repo: Path,
    field_name: str,
    mission_slug: str,
    mid8: str,
) -> None:
    with pytest.raises(
        BookkeepingError,
        match=rf"{field_name} is not a safe path segment",
    ):
        BookkeepingTransaction.acquire(
            repo_root=repo,
            mission_id=MISSION_ID,
            mission_slug=mission_slug,
            mid8=mid8,
            destination_ref=COORD_BRANCH,
            operation="unsafe_whitespace",
        )


def test_legacy_warning_marker_confines_mission_id(repo: Path) -> None:
    with pytest.raises(BookkeepingError, match="mission_id is not a safe path segment"):
        transaction_module._legacy_warning_marker_path(repo, "../escape")


# ---------------------------------------------------------------------------
# Rollback (byte-identical via SHA-256)
# ---------------------------------------------------------------------------


def _install_rejecting_pre_commit_hook(worktree_root: Path) -> None:
    hooks_dir_raw = subprocess.check_output(
        ["git", "-C", str(worktree_root), "rev-parse", "--git-path", "hooks"],
        text=True,
    ).strip()
    hooks_dir = Path(hooks_dir_raw)
    if not hooks_dir.is_absolute():
        hooks_dir = worktree_root / hooks_dir
    hooks_dir.mkdir(parents=True, exist_ok=True)
    hook = hooks_dir / "pre-commit"
    hook.write_text("#!/bin/sh\necho 'rejected'\nexit 1\n")
    hook.chmod(0o755)


def test_commit_failure_restores_the_files_and_keeps_the_recorded_move(repo: Path) -> None:
    """When safe_commit fails, each file is as it was before; the move the service recorded stands, and the error says so."""
    _write_modern_meta(repo)
    _seed_planned(repo)
    worktree_root = CoordinationWorkspace.resolve(repo, MISSION_SLUG, MID8)
    feature_dir = worktree_root / "kitty-specs" / FEATURE_DIRNAME
    feature_dir.mkdir(parents=True, exist_ok=True)
    changed, empty, created = (feature_dir / name for name in ("changed.md", "empty.json", "created.md"))
    changed.write_bytes(b"before\r\nline two\n")
    empty.write_bytes(b"")
    _install_rejecting_pre_commit_hook(worktree_root)

    def _commit_rejected_transaction() -> None:
        with BookkeepingTransaction.acquire(
            repo_root=repo,
            mission_id=MISSION_ID,
            mission_slug=MISSION_SLUG,
            mid8=MID8,
            destination_ref=COORD_BRANCH,
            operation="rollback_test",
        ) as txn:
            txn.append_event(_make_event("WP02", "claimed"))
            for path in (changed, empty, created):
                txn.write_artifact(path, b"after\n")
            txn.commit("status: should reject")

    with pytest.raises(BookkeepingCommitFailed, match=_COMMIT_FAILED) as refused:
        _commit_rejected_transaction()

    assert changed.read_bytes() == b"before\r\nline two\n"
    assert empty.read_bytes() == b"", "an originally empty file stays empty, it is not unlinked"
    assert not created.exists()
    assert "stays recorded" in str(refused.value)
    assert _recorded(repo) == [("WP02", "claimed")]


def test_write_artifact_refuses_paths_outside_worktree(repo: Path, tmp_path: Path) -> None:
    """Artifact writes must stay confined to the transaction worktree."""
    outside = tmp_path / "outside.txt"

    with (
        BookkeepingTransaction.acquire(
            repo_root=repo,
            mission_id=MISSION_ID,
            mission_slug=MISSION_SLUG,
            mid8=MID8,
            destination_ref=COORD_BRANCH,
            operation="artifact_path_confined",
        ) as txn,
        pytest.raises(ValueError, match="outside worktree"),
    ):
        txn.write_artifact(outside, b"blocked")

    assert not outside.exists()


def test_stage_path_refuses_paths_outside_worktree(repo: Path, tmp_path: Path) -> None:
    """Staged paths must stay confined to the transaction worktree."""
    outside = tmp_path / "outside.txt"
    outside.write_text("seed", encoding="utf-8")

    with (
        BookkeepingTransaction.acquire(
            repo_root=repo,
            mission_id=MISSION_ID,
            mission_slug=MISSION_SLUG,
            mid8=MID8,
            destination_ref=COORD_BRANCH,
            operation="stage_path_confined",
        ) as txn,
        pytest.raises(ValueError, match="outside worktree"),
    ):
        txn.stage_path(outside)


def test_post_commit_recovery_failure_does_not_roll_back_committed_artifacts(
    repo: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """If safe_commit created a commit, recovery failure is not a no-commit rollback."""
    _write_modern_meta(repo)
    worktree_root = CoordinationWorkspace.resolve(repo, MISSION_SLUG, MID8)
    artifact = worktree_root / "kitty-specs" / FEATURE_DIRNAME / "trace.md"

    def fail_after_commit(**_kwargs: object) -> None:
        raise SafeCommitRecoveryFailed(
            "commit created but staging recovery failed",
            destination_ref=COORD_BRANCH,
            worktree_root=worktree_root,
            orphan_stash_ref="stash@{0}",
            commit_sha="abc123",
        )

    monkeypatch.setattr(transaction_module, "safe_commit", fail_after_commit)

    def _commit_rejected_transaction() -> None:
        with BookkeepingTransaction.acquire(
            repo_root=repo,
            mission_id=MISSION_ID,
            mission_slug=MISSION_SLUG,
            mid8=MID8,
            destination_ref=COORD_BRANCH,
            operation="post_commit_recovery",
        ) as txn:
            txn.write_artifact(artifact, b"committed\n")
            txn.commit("status: committed then recovery failed")

    with pytest.raises(BookkeepingCommitFailed, match=_COMMIT_FAILED):
        _commit_rejected_transaction()

    assert artifact.read_bytes() == b"committed\n"


def test_rollback_skips_deferred_outbound(repo: Path) -> None:
    """On rollback, deferred callables MUST NOT run."""
    _write_modern_meta(repo)
    _install_rejecting_pre_commit_hook(CoordinationWorkspace.resolve(repo, MISSION_SLUG, MID8))

    ran: list[str] = []

    def _commit_rejected_transaction() -> None:
        with BookkeepingTransaction.acquire(
            repo_root=repo,
            mission_id=MISSION_ID,
            mission_slug=MISSION_SLUG,
            mid8=MID8,
            destination_ref=COORD_BRANCH,
            operation="rollback_outbound",
        ) as txn:
            txn.write_artifact(txn.feature_dir / "trace.md", b"claimed\n")
            txn.defer_outbound(lambda: ran.append("a"))
            txn.commit("status: reject")

    with pytest.raises(BookkeepingCommitFailed, match=_COMMIT_FAILED):
        _commit_rejected_transaction()

    assert ran == []


def test_rollback_artifact_restore_refuses_parent_symlink_escape(
    repo: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Rollback restore must not write snapshots through a swapped parent."""
    _write_modern_meta(repo)
    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()
    worktree = CoordinationWorkspace.resolve(repo, MISSION_SLUG, MID8)

    def fail_commit(**_kwargs: object) -> None:
        raise RuntimeError("forced commit failure")

    monkeypatch.setattr(transaction_module, "safe_commit", fail_commit)

    def _commit_rejected_transaction() -> None:
        with BookkeepingTransaction.acquire(
            repo_root=repo,
            mission_id=MISSION_ID,
            mission_slug=MISSION_SLUG,
            mid8=MID8,
            destination_ref=COORD_BRANCH,
            operation="rollback_artifact_symlink_escape",
        ) as txn:
            link_path = worktree / "kitty-specs" / FEATURE_DIRNAME / "rollback-link"
            artifact = link_path / "artifact.txt"
            link_path.mkdir(parents=True, exist_ok=True)
            artifact.write_bytes(b"old-inside")

            txn.write_artifact(artifact, b"new-inside")

            backup_path = link_path.with_name("rollback-link-backup")
            link_path.rename(backup_path)
            link_path.symlink_to(outside_dir, target_is_directory=True)
            txn.commit("status: should reject")

    with caplog.at_level(logging.ERROR), pytest.raises(BookkeepingCommitFailed, match=_COMMIT_FAILED):
        _commit_rejected_transaction()

    assert not (outside_dir / "artifact.txt").exists()
    assert any("rollback: restore of" in record.getMessage() and "resolves outside worktree" in record.getMessage() for record in caplog.records)


# ---------------------------------------------------------------------------
# Rollback byte identity through the Windows path-based fallback (#4181)
# ---------------------------------------------------------------------------

# The fixture simulates the Windows CRT text-mode conversion (injected
# O_BINARY + newline translation for descriptors opened without it); on
# native Windows the real CRT does the translating, so these POSIX-simulated
# regressions mirror what the unmocked windows_ci fallback tests verify there.
_rollback_fallback_only = pytest.mark.skipif(
    os.name == "nt",
    reason="CRT text-mode translation is simulated; native Windows runs the real fallback",
)


@_rollback_fallback_only
def test_rollback_restores_artifact_bytes_exactly_through_windows_fallback(
    repo: Path,
    monkeypatch: pytest.MonkeyPatch,
    windows_crt_textmode: None,
) -> None:
    """#4181: a failed commit restores the original bytes verbatim.

    The rollback compensator restores through the same confined write the
    transaction used, so a fallback that opens its tempfile in CRT text mode
    (3.2.7) does not just corrupt the write — it corrupts the *restore*,
    the one place bytes are promised to come back exactly.
    """
    _write_modern_meta(repo)
    worktree = CoordinationWorkspace.resolve(repo, MISSION_SLUG, MID8)
    artifact = worktree / "kitty-specs" / FEATURE_DIRNAME / "requirements.md"
    original = b"# requirements\nline two\r\nmixed endings\n"

    def fail_commit(**_kwargs: object) -> None:
        raise RuntimeError("forced commit failure")

    monkeypatch.setattr(transaction_module, "safe_commit", fail_commit)

    def _commit_rejected_transaction() -> None:
        with BookkeepingTransaction.acquire(
            repo_root=repo,
            mission_id=MISSION_ID,
            mission_slug=MISSION_SLUG,
            mid8=MID8,
            destination_ref=COORD_BRANCH,
            operation="rollback_fallback_bytes",
        ) as txn:
            artifact.parent.mkdir(parents=True, exist_ok=True)
            artifact.write_bytes(original)
            txn.write_artifact(artifact, b"replaced\r\ncontent\n")
            txn.commit("status: should reject")

    with pytest.raises(BookkeepingCommitFailed, match=_COMMIT_FAILED):
        _commit_rejected_transaction()

    assert artifact.read_bytes() == original


@_rollback_fallback_only
def test_rollback_removes_newly_created_artifact_through_windows_fallback(
    repo: Path,
    monkeypatch: pytest.MonkeyPatch,
    windows_crt_textmode: None,
) -> None:
    """#4181: rollback of an artifact created inside the transaction unlinks it."""
    _write_modern_meta(repo)
    worktree = CoordinationWorkspace.resolve(repo, MISSION_SLUG, MID8)
    artifact = worktree / "kitty-specs" / FEATURE_DIRNAME / "created.json"

    def fail_commit(**_kwargs: object) -> None:
        raise RuntimeError("forced commit failure")

    monkeypatch.setattr(transaction_module, "safe_commit", fail_commit)

    def _commit_rejected_transaction() -> None:
        with BookkeepingTransaction.acquire(
            repo_root=repo,
            mission_id=MISSION_ID,
            mission_slug=MISSION_SLUG,
            mid8=MID8,
            destination_ref=COORD_BRANCH,
            operation="rollback_fallback_unlink",
        ) as txn:
            txn.write_artifact(artifact, b"created\n")
            txn.commit("status: should reject")

    with pytest.raises(BookkeepingCommitFailed, match=_COMMIT_FAILED):
        _commit_rejected_transaction()

    assert not artifact.exists()


# ---------------------------------------------------------------------------
# Double event_id
# ---------------------------------------------------------------------------


def test_double_event_id_raises(repo: Path) -> None:
    _write_modern_meta(repo)
    _seed_planned(repo)
    with BookkeepingTransaction.acquire(
        repo_root=repo,
        mission_id=MISSION_ID,
        mission_slug=MISSION_SLUG,
        mid8=MID8,
        destination_ref=COORD_BRANCH,
        operation="double",
    ) as txn:
        ev = _make_event()
        txn.append_event(ev)
        with pytest.raises(BookkeepingDoubleEventId):
            txn.append_event(ev)

    assert _recorded(repo) == [("WP01", "claimed")]


# ---------------------------------------------------------------------------
# Deferred outbound
# ---------------------------------------------------------------------------


def test_deferred_outbound_runs_in_order_on_success(repo: Path) -> None:
    _write_modern_meta(repo)
    _seed_planned(repo)
    ran: list[str] = []
    with BookkeepingTransaction.acquire(
        repo_root=repo,
        mission_id=MISSION_ID,
        mission_slug=MISSION_SLUG,
        mid8=MID8,
        destination_ref=COORD_BRANCH,
        operation="outbound_order",
    ) as txn:
        txn.append_event(_make_event())
        txn.defer_outbound(lambda: ran.append("a"))
        txn.defer_outbound(lambda: ran.append("b"))
        txn.defer_outbound(lambda: ran.append("c"))
        txn.commit("status: WP01")
    assert ran == ["a", "b", "c"]


def test_deferred_outbound_individual_failure_logged(
    repo: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """One callable failing does NOT abort the rest."""
    _write_modern_meta(repo)
    _seed_planned(repo)
    ran: list[str] = []

    def boom() -> None:
        raise RuntimeError("kaboom")

    with (
        caplog.at_level(logging.WARNING),
        BookkeepingTransaction.acquire(
            repo_root=repo,
            mission_id=MISSION_ID,
            mission_slug=MISSION_SLUG,
            mid8=MID8,
            destination_ref=COORD_BRANCH,
            operation="outbound_logged",
        ) as txn,
    ):
        txn.append_event(_make_event())
        txn.defer_outbound(lambda: ran.append("a"))
        txn.defer_outbound(boom)
        txn.defer_outbound(lambda: ran.append("c"))
        txn.commit("status: WP01")
    assert ran == ["a", "c"]
    assert any("kaboom" in rec.getMessage() for rec in caplog.records)


def test_write_artifact_refuses_paths_outside_coordination_worktree(repo: Path) -> None:
    """Artifact writes must stay inside the coordination worktree."""
    _write_modern_meta(repo)
    with BookkeepingTransaction.acquire(
        repo_root=repo,
        mission_id=MISSION_ID,
        mission_slug=MISSION_SLUG,
        mid8=MID8,
        destination_ref=COORD_BRANCH,
        operation="artifact_scope",
    ) as txn:
        outside_path = repo / "outside.txt"
        with pytest.raises(ValueError, match="outside coordination worktree"):
            txn.write_artifact(outside_path, b"bad")


def test_write_artifact_refuses_symlink_escape(repo: Path, tmp_path: Path) -> None:
    """Artifact writes must reject symlinks that resolve outside the worktree."""
    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()

    with BookkeepingTransaction.acquire(
        repo_root=repo,
        mission_id=MISSION_ID,
        mission_slug=MISSION_SLUG,
        mid8=MID8,
        destination_ref=COORD_BRANCH,
        operation="artifact_symlink_escape",
    ) as txn:
        link_path = txn.worktree_root / "kitty-specs" / FEATURE_DIRNAME / "escape-link"
        link_path.parent.mkdir(parents=True, exist_ok=True)
        link_path.symlink_to(outside_dir, target_is_directory=True)

        with pytest.raises(ValueError, match="outside worktree"):
            txn.write_artifact(link_path / "artifact.txt", b"bad")


def test_write_artifact_rechecks_after_parent_creation(
    repo: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Parent creation must not open a post-validation symlink escape."""
    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()
    original_mkdir = Path.mkdir
    swapped = False

    with BookkeepingTransaction.acquire(
        repo_root=repo,
        mission_id=MISSION_ID,
        mission_slug=MISSION_SLUG,
        mid8=MID8,
        destination_ref=COORD_BRANCH,
        operation="artifact_late_symlink_escape",
    ) as txn:
        link_path = txn.worktree_root / "kitty-specs" / FEATURE_DIRNAME / "late-link"

        def swap_to_symlink_after_mkdir(
            self: Path,
            mode: int = 0o777,
            parents: bool = False,
            exist_ok: bool = False,
        ) -> None:
            nonlocal swapped
            original_mkdir(self, mode=mode, parents=parents, exist_ok=exist_ok)
            if self == link_path and not swapped:
                swapped = True
                self.rmdir()
                self.symlink_to(outside_dir, target_is_directory=True)

        monkeypatch.setattr(Path, "mkdir", swap_to_symlink_after_mkdir)

        with pytest.raises(ValueError, match="outside worktree"):
            txn.write_artifact(link_path / "artifact.txt", b"bad")
        assert not (outside_dir / "artifact.txt").exists()


def test_write_artifact_refuses_parent_swap_after_final_validation(
    repo: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Final write must bind to a verified parent instead of a swapped symlink."""
    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()
    original_resolve = transaction_module._resolve_confined_artifact_path
    resolve_count = 0

    with BookkeepingTransaction.acquire(
        repo_root=repo,
        mission_id=MISSION_ID,
        mission_slug=MISSION_SLUG,
        mid8=MID8,
        destination_ref=COORD_BRANCH,
        operation="artifact_post_validation_symlink_escape",
    ) as txn:
        link_path = txn.worktree_root / "kitty-specs" / FEATURE_DIRNAME / "late-link"

        def swap_after_final_validation(worktree_root: Path, path: Path) -> Path:
            nonlocal resolve_count
            resolved = original_resolve(worktree_root, path)
            resolve_count += 1
            if resolve_count == 3:
                link_path.rmdir()
                link_path.symlink_to(outside_dir, target_is_directory=True)
            return resolved

        monkeypatch.setattr(
            transaction_module,
            "_resolve_confined_artifact_path",
            swap_after_final_validation,
        )

        with pytest.raises(ValueError, match="unsafe path changed during write"):
            txn.write_artifact(link_path / "artifact.txt", b"bad")
        assert not (outside_dir / "artifact.txt").exists()


def test_write_artifact_preserves_existing_file_mode(repo: Path) -> None:
    """Atomic temp replace must not strip executable/user mode bits."""
    _write_modern_meta(repo)
    with BookkeepingTransaction.acquire(
        repo_root=repo,
        mission_id=MISSION_ID,
        mission_slug=MISSION_SLUG,
        mid8=MID8,
        destination_ref=COORD_BRANCH,
        operation="artifact_mode_preservation",
    ) as txn:
        artifact = txn.worktree_root / "kitty-specs" / FEATURE_DIRNAME / "script.sh"
        artifact.parent.mkdir(parents=True, exist_ok=True)
        artifact.write_bytes(b"old\n")
        artifact.chmod(0o744)

        txn.write_artifact(artifact, b"new\n")

        assert artifact.read_bytes() == b"new\n"
        assert artifact.stat().st_mode & 0o777 == 0o744


# ---------------------------------------------------------------------------
# Nested-lock
# ---------------------------------------------------------------------------


def test_worktree_has_pending_changes_fails_open_when_git_unreadable(
    repo: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """F-1: an unreadable ``git status`` must fail OPEN (return ``True``).

    ``_worktree_has_pending_changes`` backs :meth:`commit_idempotent`'s no-op
    detection: reporting "no pending changes" incorrectly would route the
    commit through the no-op arm and silently skip a real transition. When
    git itself cannot be consulted (non-zero returncode -- e.g. a corrupted
    worktree), the safety net must fail OPEN so the caller falls through to
    the ordinary strict-commit path, which then surfaces the real failure.
    """
    _write_modern_meta(repo)
    with BookkeepingTransaction.acquire(
        repo_root=repo,
        mission_id=MISSION_ID,
        mission_slug=MISSION_SLUG,
        mid8=MID8,
        destination_ref=COORD_BRANCH,
        operation="pending_changes_fail_open",
    ) as txn:
        txn.write_artifact(txn.feature_dir / "trace.md", b"claimed\n")

        def _unreadable_status(*_args: Any, **_kwargs: Any) -> tuple[()]:
            raise GitCommandError(
                argv=("status",),
                cwd=repo,
                returncode=128,
                stderr="fatal: not a git repository",
            )

        with monkeypatch.context() as m:
            m.setattr("specify_cli.coordination.transaction.status_entries", _unreadable_status)
            assert txn._worktree_has_pending_changes() is True

        txn.commit("status: cleanup after fail-open probe")


def test_noop_commit_receipt_raises_when_head_unreadable(
    repo: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """F-2: ``_noop_commit_receipt`` must raise when HEAD cannot be resolved.

    The no-op arm is only reached when :meth:`_worktree_has_pending_changes`
    believes the transition is already durable at HEAD. If ``git rev-parse
    HEAD`` itself fails or returns an empty SHA, that belief cannot be
    confirmed, so the safety net must raise :class:`BookkeepingCommitFailed`
    rather than hand the caller a receipt pinned at an unresolved commit.
    """
    with BookkeepingTransaction.acquire(
        repo_root=repo,
        mission_id=MISSION_ID,
        mission_slug=MISSION_SLUG,
        mid8=MID8,
        destination_ref=COORD_BRANCH,
        operation="noop_receipt_head_unreadable",
    ) as txn:

        def _unreadable_head(*_args: Any, **_kwargs: Any) -> subprocess.CompletedProcess[str]:
            return subprocess.CompletedProcess(
                args=[],
                returncode=1,
                stdout="",
                stderr="fatal: bad HEAD",
            )

        with monkeypatch.context() as m:
            m.setattr(transaction_module.subprocess, "run", _unreadable_head)
            with pytest.raises(BookkeepingCommitFailed, match="could not resolve HEAD"):
                txn._noop_commit_receipt()


def test_commit_idempotent_raises_if_committed_without_receipt(repo: Path) -> None:
    """E-3: ``commit_idempotent`` must not fall through to an implicit ``None``.

    Models the invariant violation the removed ``assert`` used to guard: an
    ``assert`` shaping a runtime return is stripped under ``python -O``, which
    would let ``commit_idempotent`` violate its ``-> CommitReceipt`` contract
    by returning ``None``. The replacement raises
    :class:`BookkeepingCommitFailed` instead, matching
    :meth:`_noop_commit_receipt`'s explicit-raise style.
    """
    with BookkeepingTransaction.acquire(
        repo_root=repo,
        mission_id=MISSION_ID,
        mission_slug=MISSION_SLUG,
        mid8=MID8,
        destination_ref=COORD_BRANCH,
        operation="commit_idempotent_invariant",
    ) as txn:
        txn._committed = True
        with pytest.raises(BookkeepingCommitFailed, match="no commit receipt"):
            txn.commit_idempotent("status: should not happen")


@pytest.mark.parametrize("with_history", [False, True], ids=["no_status_yet", "earlier_moves_recorded"])
def test_commit_idempotent_still_raises_when_nothing_was_staged_or_recorded(repo: Path, with_history: bool) -> None:
    """A transaction that wrote nothing is a genuine empty changeset, never a silent no-op receipt.

    The Mission's earlier history (another transaction's moves) does not make it one either.
    """
    if with_history:
        _write_modern_meta(repo)
        _seed_planned(repo)
    with BookkeepingTransaction.acquire(
        repo_root=repo,
        mission_id=MISSION_ID,
        mission_slug=MISSION_SLUG,
        mid8=MID8,
        destination_ref=COORD_BRANCH,
        operation="stage_nothing_new",
    ) as txn:
        assert not txn._staged_paths
        with pytest.raises(BookkeepingCommitFailed, match="no events or artifacts"):
            txn.commit_idempotent("status: should not happen")


def test_nested_lock_attempt_times_out_from_other_thread(repo: Path) -> None:
    """A second acquire() from a different thread must hit the lock timeout."""
    # First, acquire the lock in the main thread and HOLD it.
    txn = BookkeepingTransaction.acquire(
        repo_root=repo,
        mission_id=MISSION_ID,
        mission_slug=MISSION_SLUG,
        mid8=MID8,
        destination_ref=COORD_BRANCH,
        operation="nested_outer",
    )
    txn.__enter__()
    try:
        # Try to acquire from a worker thread with a short timeout.
        error_container: dict[str, Any] = {}

        def attempt() -> None:
            try:
                BookkeepingTransaction.acquire(
                    repo_root=repo,
                    mission_id=MISSION_ID,
                    mission_slug=MISSION_SLUG,
                    mid8=MID8,
                    destination_ref=COORD_BRANCH,
                    operation="nested_inner",
                    timeout=0.5,
                )
            except BookkeepingLockTimeout as exc:
                error_container["exc"] = exc
            except Exception as exc:  # noqa: BLE001
                error_container["other"] = exc

        worker = threading.Thread(target=attempt)
        worker.start()
        worker.join(timeout=5.0)
        assert not worker.is_alive(), "worker hung — lock not contended?"
        assert "exc" in error_container, f"expected BookkeepingLockTimeout, got: {error_container}"
    finally:
        txn.__exit__(None, None, None)


# ---------------------------------------------------------------------------
# C-004: legacy-HEAD-override block byte-freeze regression (WP14)
# ---------------------------------------------------------------------------

# The exact source text of the GENUINELY-LEGACY HEAD-override sub-block inside
# ``_acquire_locked`` (WP08 T035-T036 / C-004). This sub-block resolves
# ``effective_destination_ref`` from the worktree's actual checked-out HEAD
# for GENUINELY-legacy (pre-coordination-branch, no stored topology) missions.
#
# #2453 re-pin (operator-reviewed decision, implement-loop-commit-hardening
# WP06): the original single-armed ``if legacy_mode:`` block was the #2647
# write-side taint -- it routed EVERY coordination-less mission (including
# modern ``single_branch``/``lanes`` missions whose shape was CHOSEN at
# creation) through the ``Path.cwd()``-derived
# ``_resolve_legacy_lane_destination``. The fix splits the legacy branch on
# ``_warrants_legacy_warning``'s stored-topology classification: modern
# coordination-less missions now route to ``repo_root`` on the caller-
# supplied, CWD-invariant ``destination_ref`` (never re-pinned here -- it
# carries no HEAD override), while GENUINELY-legacy missions keep the frozen
# cwd-derivation below verbatim (a pre-SSOT mission has no other reliable
# write target). This constant was re-pinned to the genuinely-legacy sub-block
# as part of that explicit, reviewed decision -- NOT an incidental refactor.
#
# Pinned by *content*, not line numbers: the sub-block's line span naturally
# drifts as unrelated code above it changes. A line-number pin would
# false-positive on that drift; a content pin only fires on an actual edit to
# the frozen sub-block itself.
_LEGACY_HEAD_OVERRIDE_BLOCK = (
    "            if genuinely_legacy:\n"
    "                # Genuinely-legacy: unchanged pre-#2453 behaviour — resolve\n"
    "                # the operator's current lane worktree + its checked-out\n"
    "                # branch (there is no other reliable write target for a\n"
    "                # mission that predates the coordination-branch topology).\n"
    "                try:\n"
    "                    worktree_root, lane_branch = _resolve_legacy_lane_destination(\n"
    "                        repo_root,\n"
    "                    )\n"
    "                except BookkeepingLegacyResolutionFailed:\n"
    "                    raise\n"
    "                # Override caller-supplied destination_ref with the actual\n"
    "                # lane branch so policy + HEAD assertion both see truth.\n"
    "                effective_normalized_ref = _normalize_ref(lane_branch)\n"
    "                effective_destination_ref = effective_normalized_ref\n"
)


def test_legacy_head_override_block_is_byte_unchanged() -> None:
    """C-004: the genuinely-legacy HEAD-override sub-block must never be edited.

    Re-pinned (#2453, WP06 operator-reviewed decision) to the genuinely-legacy
    arm after the write-side routing split closed #2647 for modern
    coordination-less missions. Guards against silent drift in a future edit to
    the still-frozen cwd-derivation used for pre-SSOT missions. The behavioral
    counterpart (genuine-legacy stays cwd-derived; modern coordination-less
    routes to ``repo_root``) is pinned in
    ``test_transaction_legacy_topology_routing.py``.
    """
    source_path = Path(transaction_module.__file__)
    source_text = source_path.read_text(encoding="utf-8")
    assert _LEGACY_HEAD_OVERRIDE_BLOCK in source_text, (
        "The C-004 genuinely-legacy HEAD-override sub-block in "
        "coordination/transaction.py has changed. This sub-block is frozen by "
        "charter directive; any change must go through an explicit, reviewed "
        "decision, not an incidental refactor."
    )


# ---------------------------------------------------------------------------
# The coordination arm writes where the placement seam says
# ---------------------------------------------------------------------------


def _patch_placement_seam(monkeypatch: pytest.MonkeyPatch, location: Any) -> None:
    class _FakeSeam:
        def write_dir(self, kind: Any) -> Any:  # noqa: ARG002 - kind unused by the fake
            return location

    monkeypatch.setattr(transaction_module, "placement_seam", lambda *args, **kwargs: _FakeSeam())


def test_coord_write_target_carries_the_write_location_path_verbatim(repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """WP20 (FR-014, cap 0): the coordination arm's ``feature_dir`` IS the
    ``WriteLocation.path`` ``write_dir`` returned -- never a re-composed
    ``checkout_root / KITTY_SPECS_DIR / name``. A path that deliberately
    differs from the canonical composition proves it is carried, not rebuilt."""
    from mission_runtime import Establishment, TopologySurface, WriteLocation

    coord_worktree = tmp_path / "fake-coord-worktree"
    coord_worktree.mkdir(parents=True)
    carried = coord_worktree / "elsewhere" / "carried-mission-dir"
    location = WriteLocation(
        path=carried,
        surface_root=coord_worktree,
        surface=TopologySurface.COORD,
        coord_state_before=None,
        establishment=Establishment.NONE,
    )
    _patch_placement_seam(monkeypatch, location)

    target = transaction_module._resolve_coord_worktree_root_for_transaction(repo_root=repo, mission_slug=MISSION_SLUG, mid8=MID8, owned=None)

    assert target.feature_dir == carried
    assert target.worktree_root == coord_worktree


def test_non_coordination_checkout_mission_dir_is_composed_by_the_legacy_helper(tmp_path: Path) -> None:
    """The legacy lane worktree / primary checkout locate their Mission dir
    through ``_checkout_mission_dir`` (``<checkout>/kitty-specs/<slug>-<mid8>``)."""
    from specify_cli.coordination.legacy_resolution import _checkout_mission_dir, _mission_specs_dir_name

    assert _checkout_mission_dir(tmp_path, MISSION_SLUG, MID8) == (tmp_path / "kitty-specs" / _mission_specs_dir_name(MISSION_SLUG, MID8))


def _committed_file_then_restage(repo: Path, operation: str) -> tuple[BookkeepingTransaction, Path, bytes]:
    """A txn staging a file a prior transaction already committed (the claim follow-up shape)."""
    _write_modern_meta(repo)
    with BookkeepingTransaction.acquire(
        repo_root=repo,
        mission_id=MISSION_ID,
        mission_slug=MISSION_SLUG,
        mid8=MID8,
        destination_ref=COORD_BRANCH,
        operation="commits_the_file",
    ) as txn1:
        artifact = txn1.feature_dir / "trace.md"
        txn1.write_artifact(artifact, b"claimed\n")
        txn1.commit("status: the first commit of the file")
    txn2 = BookkeepingTransaction.acquire(
        repo_root=repo,
        mission_id=MISSION_ID,
        mission_slug=MISSION_SLUG,
        mid8=MID8,
        destination_ref=COORD_BRANCH,
        operation=operation,
    )
    txn2.stage_path(artifact)
    return txn2, artifact, artifact.read_bytes()


def _unreadable_status_entries(*_args: Any, **_kwargs: Any) -> tuple[()]:
    raise GitCommandError(argv=("status",), cwd=Path("."), returncode=128, stderr="fatal: not a git repository")


def test_commit_idempotent_unchanged_tree_is_a_noop_when_the_pending_check_cannot_read(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """#7648: the fail-open pending check must not turn an unchanged staged tree into a rollback.

    The file is already committed at HEAD. When ``_worktree_has_pending_changes`` cannot read
    the checkout it answers "pending", the strict commit runs, and ``safe_commit``'s index
    authority raises ``SafeCommitStagedTreeUnchanged``. ``commit_idempotent`` returns the no-op
    receipt pinned at HEAD: no rollback, no ``BookkeepingCommitFailed`` (the #7589 twin).
    """
    txn, artifact, before = _committed_file_then_restage(repo, "follow_up_unreadable_pending_check")
    monkeypatch.setattr("specify_cli.coordination.transaction.status_entries", _unreadable_status_entries)
    with txn:
        receipt = txn.commit_idempotent("status: follow-up of an already-committed claim")
    head = _git(txn.worktree_root, "rev-parse", "HEAD").stdout.strip()
    assert receipt.is_noop is True
    assert receipt.commit_sha == head
    assert artifact.read_bytes() == before


def test_strict_commit_still_raises_on_an_unchanged_staged_tree(repo: Path) -> None:
    """#7648 control: the strict ``commit()`` keeps raising on an unchanged tree, as documented."""
    txn, _artifact, _before = _committed_file_then_restage(repo, "strict_unchanged")
    with pytest.raises(BookkeepingCommitFailed, match="nothing to commit"), txn:
        txn.commit("status: should not happen")
