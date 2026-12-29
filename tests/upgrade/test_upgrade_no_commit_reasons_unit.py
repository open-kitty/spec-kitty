"""Pure-function coverage of the no-commit vocabulary of ``spec-kitty upgrade`` (#5443).

Every case where the upgrade does not commit prints exactly one explicit reason
(FR-023); held files are named (FR-021); an ignored-at-baseline path is never a
commit candidate (FR-020). No git, no subprocess: collaborators are monkeypatched.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from specify_cli.git import baseline_commit as autocommit
from specify_cli.upgrade import migration_commit as upgrade_autocommit
from specify_cli.upgrade import runner as upgrade_runner

pytestmark = [pytest.mark.unit, pytest.mark.fast]

_METADATA = ".kittify/metadata.yaml"


# ---------------------------------------------------------------------------
# _under_ignored
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("path", "ignored", "expected"),
    [
        (".kittify/workspaces/token.json", frozenset({".kittify/workspaces/"}), True),
        (".kittify/workspaces2/token.json", frozenset({".kittify/workspaces/"}), False),
        ("secrets.env", frozenset({"secrets.env"}), True),
        ("secrets.env.bak", frozenset({"secrets.env"}), False),
        (".kittify/workspaces", frozenset({".kittify/workspaces/"}), True),
        ("src/app.py", frozenset(), False),
    ],
)
def test_under_ignored(path: str, ignored: frozenset[str], expected: bool) -> None:
    assert autocommit._under_ignored(path, ignored) is expected


# ---------------------------------------------------------------------------
# commit_touched_checkout warnings
# ---------------------------------------------------------------------------


def _baseline(*paths: str) -> autocommit._GitStatusPaths:
    baseline = autocommit._GitStatusPaths()
    baseline.update(paths)
    return baseline


@pytest.fixture
def committing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(autocommit, "prepare_upgrade_commit_files", lambda _checkout, baseline_paths: [Path("src/new.py")])
    monkeypatch.setattr(autocommit, "safe_commit", lambda **_kw: None)
    monkeypatch.setattr(subprocess, "check_output", lambda *_a, **_kw: "work\n")


def test_successful_commit_reports_metadata_dirty_at_baseline(tmp_path: Path, committing: None) -> None:
    result = autocommit.commit_touched_checkout(tmp_path, _baseline(_METADATA), "2.1.0", "4.0.0")
    assert result == (True, ["src/new.py"], autocommit.METADATA_DIRTY_AT_BASELINE_WARNING)


def test_successful_commit_without_dirty_metadata_has_no_warning(tmp_path: Path, committing: None) -> None:
    result = autocommit.commit_touched_checkout(tmp_path, _baseline(), "2.1.0", "4.0.0")
    assert result == (True, ["src/new.py"], None)


def test_unavailable_baseline_returns_no_reason_here(tmp_path: Path) -> None:
    """The baseline-unavailable reason is produced by the CLI, never returned by the commit step."""
    assert autocommit.commit_touched_checkout(tmp_path, None, "2.1.0", "4.0.0") == (False, [], None)


# ---------------------------------------------------------------------------
# _no_commit_reason
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# _held_files_warning
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# _report_commit_outcome (one reason, never doubled)
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# upgraded worktrees (MigrationRunner._upgrade_worktrees helper)
# ---------------------------------------------------------------------------


def _worktree(tmp_path: Path) -> Path:
    path = tmp_path / "wt-a"
    path.mkdir()
    return path


def test_worktree_failed_run_with_changes_says_so_and_does_not_commit(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(autocommit, "prepare_upgrade_commit_files", lambda _c, _b: [Path("x")])
    monkeypatch.setattr(autocommit, "commit_touched_checkout", lambda *_a, **_k: pytest.fail("a failed worktree must not commit"))
    warnings, _ = upgrade_runner._commit_worktree_churn(
        _worktree(tmp_path), baseline=set(), from_version="2", to_version="4", failed=True, held_paths=["h.md"], wrote=True
    )
    assert warnings == [f"Worktree wt-a: {upgrade_autocommit.FAILED_RUN_LEFT_UNCOMMITTED_WARNING}"]


def test_worktree_failed_run_without_changes_is_silent(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(autocommit, "prepare_upgrade_commit_files", lambda _c, _b: [])
    warnings, _ = upgrade_runner._commit_worktree_churn(
        _worktree(tmp_path), baseline=set(), from_version="2", to_version="4", failed=True, held_paths=[], wrote=True
    )
    assert warnings == []


def test_worktree_without_baseline_reports_it(tmp_path: Path) -> None:
    warnings, _ = upgrade_runner._commit_worktree_churn(
        _worktree(tmp_path), baseline=None, from_version="2", to_version="4", failed=False, held_paths=[], wrote=True
    )
    assert warnings == [f"Worktree wt-a: {autocommit.BASELINE_UNAVAILABLE_WARNING}"]


def test_worktree_commit_names_held_files_as_not_committed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(autocommit, "commit_touched_checkout", lambda *_a, **_k: (True, ["x"], None))
    warnings, _ = upgrade_runner._commit_worktree_churn(
        _worktree(tmp_path), baseline=set(), from_version="2", to_version="4", failed=False, held_paths=["a.md", "b.md"], wrote=True
    )
    assert warnings == ["Worktree wt-a: Held for manual review (not committed): a.md, b.md"]


def test_worktree_without_commit_names_held_files_as_skipped_and_keeps_the_commit_warning(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(autocommit, "commit_touched_checkout", lambda *_a, **_k: (False, ["x"], autocommit.UPGRADE_COMMIT_SKIP_WARNING))
    warnings, _ = upgrade_runner._commit_worktree_churn(
        _worktree(tmp_path), baseline=set(), from_version="2", to_version="4", failed=False, held_paths=["a.md"], wrote=True
    )
    assert warnings[0] == f"Worktree wt-a: {autocommit.UPGRADE_COMMIT_SKIP_WARNING}"
    assert warnings[1].startswith("Worktree wt-a: Skipped auto-commit of 1 file(s)")


@pytest.mark.parametrize(
    ("landed", "failed", "wrote", "held", "expected", "warnings"),
    [
        (True, False, True, [], True, []),
        (False, False, False, [], False, []),
        (True, True, True, [], False, []),
        # Every path the run wrote was already dirty before it: no commit, and one named reason.
        (False, False, True, [], False, [f"Worktree wt-a: {upgrade_runner.PRE_DIRTY_NOT_COMMITTED_WARNING}"]),
        # Held files already explain the missing commit: only the held-files line, no pre-dirty reason.
        (False, False, True, ["a.md"], False, ["Worktree wt-a: Skipped auto-commit of 1 file(s) held for manual review: a.md"]),
    ],
    ids=["committed", "nothing-written", "failed", "pre-dirty", "held-files"],
)
def test_worktree_churn_reports_whether_a_commit_landed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, landed: bool, failed: bool, wrote: bool, held: list[str], expected: bool, warnings: list[str]
) -> None:
    monkeypatch.setattr(autocommit, "prepare_upgrade_commit_files", lambda _c, _b: [])
    monkeypatch.setattr(autocommit, "commit_touched_checkout", lambda *_a, **_k: (landed, [], None))
    got_warnings, committed = upgrade_runner._commit_worktree_churn(
        _worktree(tmp_path), baseline=set(), from_version="2", to_version="4", failed=failed, held_paths=held, wrote=wrote
    )
    assert committed is expected
    assert got_warnings == warnings
