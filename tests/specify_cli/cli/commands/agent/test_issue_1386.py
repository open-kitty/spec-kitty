"""Permanent guard for issue #1386 protected-branch status writes.

Landing note (2026-08, `tests/regression/` campsite clean): #1386 is fixed;
this is a permanent regression guard, not a red-first reproduction, so it
carries no `regression` marker and lives with its sibling tasks-CLI tests
here rather than in `tests/regression/`. The issue number is kept as
history.
"""

from __future__ import annotations

import json
import subprocess
from itertools import pairwise
from pathlib import Path

import pytest
from typer.testing import CliRunner

from specify_cli.cli.commands.agent.tasks import app as tasks_app
from tests._support.mission_definition import ensure_recorded_lifecycle
from tests._support.status_seed import seed_status_rows, start_ledger, status_rows

pytestmark = [pytest.mark.git_repo]

runner = CliRunner()


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    )


def _init_repo(repo: Path) -> None:
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "issue1386@example.invalid")
    _git(repo, "config", "user.name", "Issue 1386")
    (repo / ".kittify").mkdir()


def _seed_mission(repo: Path) -> Path:
    mission_slug = "issue1386-protected"
    feature_dir = repo / "kitty-specs" / mission_slug
    tasks_dir = feature_dir / "tasks"
    tasks_dir.mkdir(parents=True)
    (feature_dir / "meta.json").write_text(
        json.dumps(
            {
                "mission_slug": mission_slug,
                "mission": "software-dev",
                "target_branch": "main",
                "friendly_name": "Issue 1386 protected branch",
                "created_at": "2026-05-29T00:00:00+00:00",
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    start_ledger(feature_dir)
    ensure_recorded_lifecycle(feature_dir)
    (feature_dir / "tasks.md").write_text(
        "# Tasks\n\n## WP01\n- [ ] T001 First task\n",
        encoding="utf-8",
    )
    (feature_dir / "spec.md").write_text(
        "# Spec\n\n## Functional Requirements\n\n- **FR-001**: First requirement.\n",
        encoding="utf-8",
    )
    (tasks_dir / "WP01-test.md").write_text(
        "---\n"
        "work_package_id: WP01\n"
        "execution_mode: code_change\n"
        "agent: testbot\n"
        "subtasks: [T001]\n"
        "owned_files:\n"
        "  - src/**\n"
        "authoritative_surface: src/\n"
        "---\n"
        "# WP01\n\n"
        "- [x] T001 First task\n\n"
        "## Activity Log\n",
        encoding="utf-8",
    )
    return feature_dir


def _seed_claimed(feature_dir: Path) -> None:
    row = {"actor": "testbot", "at": "2026-05-29T00:00:00+00:00", "execution_mode": "worktree", "force": False, "wp_id": "WP01", "mission_slug": feature_dir.name}
    hops = pairwise(("genesis", "planned", "claimed"))
    seed_status_rows(feature_dir, [{**row, "event_id": f"01KSRF{index:020d}", "from_lane": held, "to_lane": to} for index, (held, to) in enumerate(hops)])


def _commit_seed(repo: Path) -> None:
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "seed issue 1386 fixture")


def _status(repo: Path) -> str:
    return subprocess.run(
        ["git", "status", "--short"],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    ).stdout


def test_move_task_on_protected_branch_records_the_move_and_commits_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A move is a ledger row, so a protected branch does not refuse it, and gets no commit (#1386)."""
    monkeypatch.delenv("SPEC_KITTY_TEST_MODE", raising=False)
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_repo(repo)
    feature_dir = _seed_mission(repo)
    _seed_claimed(feature_dir)
    _commit_seed(repo)
    monkeypatch.chdir(repo)
    head_before = _git(repo, "rev-parse", "HEAD").stdout

    result = runner.invoke(tasks_app, ["move-task", "WP01", "--to", "in_progress", "--mission", "issue1386-protected", "--auto-commit"])

    assert result.exit_code == 0, result.output
    assert [row["to_lane"] for row in status_rows(feature_dir) if "to_lane" in row] == ["planned", "claimed", "in_progress"]
    assert _git(repo, "rev-parse", "HEAD").stdout == head_before
    assert _status(repo) == ""


def test_mark_status_on_protected_branch_is_event_only_and_commit_free(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("SPEC_KITTY_TEST_MODE", raising=False)
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_repo(repo)
    _seed_mission(repo)
    _commit_seed(repo)
    monkeypatch.chdir(repo)
    head_before = _git(repo, "rev-parse", "HEAD").stdout.strip()
    tasks_before = (repo / "kitty-specs" / "issue1386-protected" / "tasks.md").read_bytes()

    result = runner.invoke(
        tasks_app,
        [
            "mark-status",
            "T001",
            "--status",
            "done",
            "--mission",
            "issue1386-protected",
            "--auto-commit",
        ],
    )

    assert result.exit_code == 0, result.output
    assert _git(repo, "rev-parse", "HEAD").stdout.strip() == head_before
    assert (repo / "kitty-specs" / "issue1386-protected" / "tasks.md").read_bytes() == tasks_before


def test_map_requirements_refuses_protected_branch_before_mutation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("SPEC_KITTY_TEST_MODE", raising=False)
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_repo(repo)
    _seed_mission(repo)
    _commit_seed(repo)
    monkeypatch.chdir(repo)

    result = runner.invoke(
        tasks_app,
        [
            "map-requirements",
            "--wp",
            "WP01",
            "--refs",
            "FR-001",
            "--mission",
            "issue1386-protected",
            "--auto-commit",
            "--json",
        ],
    )

    assert result.exit_code == 1
    payload = json.loads(result.output)
    assert "Refusing to run `spec-kitty agent tasks map-requirements`" in payload["error"]
    assert "protected branch 'main'" in payload["error"]
    assert _status(repo) == ""
