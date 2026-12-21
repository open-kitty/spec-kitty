"""Acceptance refuses a Mission that recorded no definition, and reads only what one declares.

Operator answer, 21 December 2026 (pre-PR review): ``accept`` refuses a Mission
with no recorded definition with ``MISSION_DEFINITION_NOT_FOUND``; the fallback
file lists are removed, because Core must not manufacture acceptance criteria
without an authoritative recorded definition. ``orchestrator-api accept-mission``
shares the summary path and carries the code in ``definition_error_code``.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
import typer
from typer.testing import CliRunner

from specify_cli.acceptance import AcceptanceDefinitionError, collect_feature_summary
from specify_cli.cli.commands.accept import accept
from tests._support.mission_definition import record_mission_type

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

_SLUG = "unrecorded-01M8ZZZZ"
_NOT_FOUND = "MISSION_DEFINITION_NOT_FOUND"


def _git(repo_root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo_root, check=True, capture_output=True)


def _repo(tmp_path: Path, *, recorded: bool, wp_file: bool = True) -> Path:
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    _git(repo_root, "init", "-q", ".")
    _git(repo_root, "config", "user.email", "test@test.com")
    _git(repo_root, "config", "user.name", "Test")
    _git(repo_root, "branch", "-M", "main")
    (repo_root / ".kittify").mkdir()
    feature_dir = repo_root / "kitty-specs" / _SLUG
    feature_dir.mkdir(parents=True)
    meta = {
        "mission_number": "098",
        "slug": _SLUG,
        "mission_slug": _SLUG,
        "mission_id": "01M8ZZZZZZZZZZZZZZZZZZZZZZ",
        "mid8": "01M8ZZZZ",
        "friendly_name": "Unrecorded",
        "mission_type": "software-dev",
        "target_branch": "main",
        "created_at": "2026-12-21T00:00:00Z",
    }
    (feature_dir / "meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    for name in ("spec.md", "plan.md", "tasks.md"):
        (feature_dir / name).write_text(f"# {name}\nDone.\n", encoding="utf-8")
    (feature_dir / "tasks").mkdir()
    (feature_dir / "tasks" / ".gitkeep").write_text("", encoding="utf-8")
    if wp_file:
        (feature_dir / "tasks" / "WP01-work.md").write_text(
            "---\nwork_package_id: WP01\ntitle: Work\ndependencies: []\nsubtasks: []\n---\n\n# WP01\n", encoding="utf-8"
        )
    if recorded:
        record_mission_type(feature_dir)
    _git(repo_root, "add", "-A")
    _git(repo_root, "commit", "-qm", "init")
    return repo_root


def _accept_app() -> typer.Typer:
    app = typer.Typer()
    app.command(name="accept")(accept)
    return app


def test_summary_refuses_a_mission_with_no_recorded_definition(tmp_path: Path) -> None:
    repo_root = _repo(tmp_path, recorded=False)

    with pytest.raises(AcceptanceDefinitionError) as refusal:
        collect_feature_summary(repo_root, _SLUG, strict_metadata=True, mutate_matrix=False)

    assert refusal.value.error_code == _NOT_FOUND
    assert str(refusal.value).startswith(f"{_NOT_FOUND}:")


def test_accept_reports_the_code_in_human_and_json_output(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo_root = _repo(tmp_path, recorded=False)
    monkeypatch.chdir(repo_root)
    runner = CliRunner(env={"COLUMNS": "200", "TERM": "dumb"})

    human = runner.invoke(_accept_app(), ["--mission", _SLUG, "--mode", "local"], terminal_width=200)
    assert human.exit_code == 1, human.output
    assert _NOT_FOUND in human.output

    machine = runner.invoke(_accept_app(), ["--mission", _SLUG, "--mode", "local", "--json"], terminal_width=200)
    assert machine.exit_code == 1, machine.output
    payload = json.loads(machine.output)
    assert payload["error_code"] == _NOT_FOUND
    assert payload["error_codes"] == [_NOT_FOUND]


def test_orchestrator_accept_mission_carries_the_definition_code(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from specify_cli.orchestrator_api.commands import app

    repo_root = _repo(tmp_path, recorded=False, wp_file=False)
    monkeypatch.chdir(repo_root)

    result = CliRunner().invoke(app, ["accept-mission", "--mission", _SLUG, "--actor", "tester", "--origin-check", "off"])

    # The origin-check warning precedes the envelope on the merged stream.
    envelope = json.loads(result.output[result.output.index("{") :])
    assert envelope["success"] is False
    assert envelope["error_code"] == "MISSION_NOT_READY"
    assert envelope["data"]["definition_error_code"] == _NOT_FOUND


@pytest.mark.parametrize("wp_file", [True, False], ids=["work-package-present", "work-package-missing"])
def test_required_artifacts_are_the_declared_blocking_outputs(tmp_path: Path, wp_file: bool) -> None:
    """Positive control and negative case: the recorded software-dev definition declares ``tasks/WP*.md`` blocking."""
    repo_root = _repo(tmp_path, recorded=True, wp_file=wp_file)

    summary = collect_feature_summary(repo_root, _SLUG, strict_metadata=True, mutate_matrix=False)

    assert ("tasks/WP*.md" in summary.missing_artifacts) is not wp_file
    assert not {"spec.md", "plan.md", "tasks.md"} & set(summary.missing_artifacts)
