"""``agent tasks status --json`` reports each work package's dependency readiness.

The ready set that ``orchestrator-api list-ready`` returned is read from the CLI's
own JSON: a planned work package is ready when ``dependencies_satisfied`` holds,
and ``blocked_by`` names what holds it back. The verdict follows FR-009: an
``approved``/``done`` dependency, or one canceled with operator provenance,
satisfies it; an unfinished one does not.

Driven through the real ``status`` command (Typer ``CliRunner``) over a seeded
event log; the operator cancellation goes through the real ``move-task`` so its
provenance is the one the command persists.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from specify_cli.cli.commands.agent.tasks import app
from specify_cli.status.models import Lane, StatusEvent
from tests._support.status_seed import seed_status_event
from tests.mocked_env import setup_mocked_env

pytestmark = [pytest.mark.integration, pytest.mark.fast]

runner = CliRunner()
MISSION = "dependency-readiness-demo"


def _write_wp(feature_dir: Path, wp_id: str, dependencies: list[str]) -> None:
    deps = "".join(f"\n  - {dep}" for dep in dependencies) if dependencies else " []"
    (feature_dir / "tasks" / f"{wp_id}-test.md").write_text(
        f"---\nwork_package_id: {wp_id}\ntitle: Test {wp_id}\n"
        f"dependencies:{deps}\n"
        f"execution_mode: code_change\nagent: testbot\nsubtasks: []\n"
        f"owned_files:\n  - src/{wp_id.lower()}/**\n"
        f"authoritative_surface: src/{wp_id.lower()}/\n---\n\n# {wp_id}\n\n## Activity Log\n",
        encoding="utf-8",
    )


def _seed(feature_dir: Path, wp_id: str, lane: str) -> None:
    seed_status_event(
        feature_dir,
        StatusEvent(
            event_id=f"seed-{wp_id}-{lane}",
            mission_slug=MISSION,
            wp_id=wp_id,
            from_lane=Lane.PLANNED,
            to_lane=Lane(lane),
            at="2026-01-01T00:00:00+00:00",
            actor="test",
            force=True,
            execution_mode="worktree",
            reason=f"seed to {lane}",
        ),
    )


def _mission(tmp_path: Path, dependency_lane: str) -> Path:
    """WP01 at *dependency_lane*; WP02 planned and depending on WP01."""
    feature_dir = tmp_path / "kitty-specs" / MISSION
    (feature_dir / "tasks").mkdir(parents=True)
    (tmp_path / ".kittify").mkdir(exist_ok=True)
    _write_wp(feature_dir, "WP01", [])
    _write_wp(feature_dir, "WP02", ["WP01"])
    _seed(feature_dir, "WP01", dependency_lane)
    _seed(feature_dir, "WP02", "planned")
    return feature_dir


def _invoke(tmp_path: Path, args: list[str]) -> Any:
    with setup_mocked_env(tmp_path, mission_slug=MISSION, workspace_resolution=FileNotFoundError):
        return runner.invoke(app, args, catch_exceptions=False)


def _readiness(tmp_path: Path) -> dict[str, Any]:
    result = _invoke(tmp_path, ["status", "--mission", MISSION, "--json"])
    assert result.exit_code == 0, result.output
    readiness: dict[str, Any] = json.loads(result.stdout)["dependency_readiness"]
    return readiness


def test_a_dependency_on_an_unfinished_work_package_is_not_ready(tmp_path: Path) -> None:
    _mission(tmp_path, "in_progress")

    wp02 = _readiness(tmp_path)["WP02"]

    assert wp02 == {"dependencies": ["WP01"], "dependencies_satisfied": False, "blocked_by": ["WP01"]}


def test_an_operator_canceled_dependency_is_ready(tmp_path: Path) -> None:
    _mission(tmp_path, "in_progress")
    cancel = _invoke(
        tmp_path,
        ["move-task", "WP01", "--to", "canceled", "--note", "replan: WP01 dropped by the operator", "--mission", MISSION, "--no-auto-commit"],
    )
    assert cancel.exit_code == 0, cancel.output

    wp02 = _readiness(tmp_path)["WP02"]

    assert wp02 == {"dependencies": ["WP01"], "dependencies_satisfied": True, "blocked_by": []}


def test_an_approved_dependency_is_ready(tmp_path: Path) -> None:
    _mission(tmp_path, "approved")

    readiness = _readiness(tmp_path)

    assert readiness["WP02"]["dependencies_satisfied"] is True
    assert readiness["WP01"] == {"dependencies": [], "dependencies_satisfied": True, "blocked_by": []}


def test_a_bare_force_canceled_dependency_is_not_ready(tmp_path: Path) -> None:
    """A cancel with no operator rationale (synthetic provenance) still blocks."""
    _mission(tmp_path, "in_progress")
    cancel = _invoke(tmp_path, ["move-task", "WP01", "--to", "canceled", "--force", "--mission", MISSION, "--no-auto-commit"])
    assert cancel.exit_code == 0, cancel.output

    wp02 = _readiness(tmp_path)["WP02"]

    assert wp02 == {"dependencies": ["WP01"], "dependencies_satisfied": False, "blocked_by": ["WP01"]}
