"""Pure-function coverage of the no-commit vocabulary of ``spec-kitty upgrade`` (#5443).

An ignored-at-baseline path is never a commit candidate (FR-020), and the commit step
reports metadata that was already dirty. No git, no subprocess: collaborators are monkeypatched.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from specify_cli.git import baseline_commit as autocommit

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
