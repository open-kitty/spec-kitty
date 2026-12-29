"""#7553 (FR-007..FR-010, query side): a read-only ``next`` names the next command.

Every read-only envelope carries ``next_command`` except a landed Mission. The
pending-decision cases (cells 2, 7 and 10) were retired with the runtime decision-input
mechanism (ruling (c), 20 December 2026).
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from runtime.next.decision import DecisionKind
from specify_cli import app as cli_app
from specify_cli.status.models import Lane
from tests.next.test_finalized_task_routing import _scaffold
from tests.next.test_next_command_integration import _scaffold_project
from tests.runtime._next_mission_scaffold import advance_to_step

pytestmark = pytest.mark.git_repo

runner = CliRunner()

_CLI_SLUG = "042-test-feature"
_BOARD_SLUG = "001-finalized-routing"


def _advance(agent: str, slug: str) -> str:
    return f"spec-kitty next --agent {agent} --mission {slug} --result success"


def _accept(slug: str) -> str:
    return f"spec-kitty accept --mission {slug}"


def _consolidate(slug: str) -> str:
    return f"spec-kitty consolidate --mission {slug}"


def _query_cli(repo_root: Path, monkeypatch: pytest.MonkeyPatch, *, agent: str = "claude") -> dict[str, Any]:
    monkeypatch.chdir(repo_root)
    result = runner.invoke(cli_app, ["next", "--agent", agent, "--mission", _CLI_SLUG, "--json"])
    assert result.exit_code == 0, result.output
    payload: dict[str, Any] = json.loads(result.stdout)
    return payload


def _query_board(repo: Path, agent: str | None = "codex") -> dict[str, Any]:
    from runtime.next.runtime_bridge import query_current_state

    decision = query_current_state(agent, _BOARD_SLUG, repo)
    assert decision.kind == DecisionKind.query
    payload = decision.to_dict()
    return payload


def _set_meta(feature_dir: Path, repo: Path, **fields: object) -> None:
    meta_path = feature_dir / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta.update(fields)
    meta_path.write_text(json.dumps(meta), encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "meta"], cwd=repo, check=True, capture_output=True)


def _board(tmp_path: Path, wps: dict[str, Lane], *, at: str = "implement") -> tuple[Path, Path]:
    """A finalized board whose run stands at step ``at``."""
    repo = tmp_path / "repo"
    repo.mkdir()
    feature_dir, slug = _scaffold(repo, wps)
    assert slug == _BOARD_SLUG
    advance_to_step(repo, slug, "software-dev", at)
    return repo, feature_dir


# ---------------------------------------------------------------------------
# Cells 1, 2, 7: through the CLI
# ---------------------------------------------------------------------------


def test_fresh_software_dev_mission_names_the_advance_command(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Cell 1: an untouched software-dev Mission previews its first step and names the advance."""
    repo_root = _scaffold_project(tmp_path)

    payload = _query_cli(repo_root, monkeypatch)

    assert payload["kind"] == DecisionKind.query
    assert payload["mission_state"] == "not_started"
    assert payload["preview_step"] is not None
    assert payload["next_command"] == _advance("claude", _CLI_SLUG)


# ---------------------------------------------------------------------------
# Cells 3-6, 8, 9: finalized boards through the bridge
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "wps",
    [
        pytest.param({"WP01": Lane.APPROVED, "WP02": Lane.APPROVED}, id="approved"),
        pytest.param({"WP01": Lane.CANCELED}, id="all-canceled"),
    ],
)
def test_finished_board_names_the_advance_until_the_run_ends(wps: dict[str, Lane], tmp_path: Path) -> None:
    """Cells 3, 5: a finished board moves no position, so the run's remaining steps come first."""
    repo, _ = _board(tmp_path, wps)

    payload = _query_board(repo)

    assert payload["mission_state"] == "implement"
    assert payload["next_command"] == _advance("codex", _BOARD_SLUG)


@pytest.mark.parametrize(
    ("accepted_at", "command"),
    [
        pytest.param(None, _accept(_BOARD_SLUG), id="not-accepted"),
        pytest.param("2025-12-01T00:00:00+00:00", _accept(_BOARD_SLUG), id="accepted-before-the-latest-transition"),
        pytest.param("2026-06-01T00:00:00+00:00", _consolidate(_BOARD_SLUG), id="accepted-since"),
    ],
)
def test_completed_run_names_accept_or_consolidate(accepted_at: str | None, command: str, tmp_path: Path) -> None:
    """Cells 3, 4: once the run reached its end, acceptance freshness picks the command."""
    from runtime.next.runtime_bridge import decide_next_via_runtime

    repo, feature_dir = _board(tmp_path, {"WP01": Lane.APPROVED}, at="accept")
    assert decide_next_via_runtime("codex", _BOARD_SLUG, "success", repo).kind == DecisionKind.terminal
    if accepted_at is not None:
        _set_meta(feature_dir, repo, accepted_at=accepted_at)

    payload = _query_board(repo)

    assert payload["mission_state"] == "done"
    assert payload["next_command"] == command


def test_landed_mission_has_no_next_command(tmp_path: Path) -> None:
    """Cell 6: a landed Mission (``merged_at``) short-circuits with no next_command."""
    repo, feature_dir = _board(tmp_path, {"WP01": Lane.DONE})
    _set_meta(
        feature_dir,
        repo,
        mission_slug=_BOARD_SLUG,
        mission_number=7,
        merged_at="2026-01-02T00:00:00+00:00",
        accepted_at="2026-01-01T12:00:00+00:00",
    )

    payload = _query_board(repo)

    assert payload["mission_state"] == "done"
    assert "next_command" not in payload


def test_task_error_names_the_advance_command(tmp_path: Path) -> None:
    """Cell 8: an unreadable WP task file blocks the preview; the advance re-surfaces the error."""
    repo, feature_dir = _board(tmp_path, {"WP01": Lane.PLANNED})
    (feature_dir / "tasks" / "WP01.md").unlink()
    subprocess.run(["git", "commit", "-am", "drop WP01 task"], cwd=repo, check=True, capture_output=True)

    payload = _query_board(repo)

    assert payload["mission_state"] == "blocked"
    assert payload["next_command"] == _advance("codex", _BOARD_SLUG)


def test_in_flight_board_names_the_advance_command(tmp_path: Path) -> None:
    """A run at ``implement`` with claimable work names the advance command."""
    repo, _ = _board(tmp_path, {"WP01": Lane.PLANNED})

    payload = _query_board(repo)

    assert payload["preview_step"] == "implement"
    assert payload["next_command"] == _advance("codex", _BOARD_SLUG)


def test_blocked_board_names_the_advance_command(tmp_path: Path) -> None:
    """A run whose board has no actionable work package names the advance command."""
    repo, _ = _board(tmp_path, {"WP01": Lane.BLOCKED})

    payload = _query_board(repo)

    assert payload["mission_state"] == "implement"
    assert payload["reason"] == "no actionable wp"
    assert payload["next_command"] == _advance("codex", _BOARD_SLUG)


def test_agent_none_uses_the_placeholder(tmp_path: Path) -> None:
    """Cell 9: with no agent the command carries the literal ``<agent>`` placeholder."""
    repo, _ = _board(tmp_path, {"WP01": Lane.PLANNED})

    payload = _query_board(repo, agent=None)

    assert payload["next_command"] == _advance("<agent>", _BOARD_SLUG)
