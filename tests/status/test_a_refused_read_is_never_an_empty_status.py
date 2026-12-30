"""A status the services refuse to serve stops the command; it is never read as "nothing recorded".

Each reader here once fell back to an empty answer. Read as empty, a canceled work package's content
could land, a rejected one could be handed back without its feedback, and an approval could pass
without the authority its edge asks for.
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from specify_cli.status import CoreReadCode, StatusReadRefused
from specify_cli.status.ledger_services import bound_seams
from tests._support.default_ledger import use_empty_services
from tests.lane_test_utils import write_mission_meta
from tests.utils import write_wp
from tests._support.mission_definition import foundation_lifecycle
from mission_runtime import ActionContextError

pytestmark = [pytest.mark.fast, pytest.mark.git_repo]

SLUG = "refused-read-demo"


@pytest.fixture
def mission_dir(tmp_path: Path) -> Path:
    directory = tmp_path / "kitty-specs" / SLUG
    (directory / "tasks").mkdir(parents=True)
    (tmp_path / ".kittify").mkdir()
    write_mission_meta(directory)
    write_wp(tmp_path, SLUG, "for_review", "WP01")
    return directory


@pytest.fixture
def refusing(mission_dir: Path) -> Iterator[None]:
    def _refuse(_repo_root: Path) -> Any:
        raise StatusReadRefused(CoreReadCode.SERVICE_UNREACHABLE, "the read service did not answer")

    with bound_seams(_refuse, _refuse):
        yield


def _canceled(root: Path, _mission_dir: Path) -> object:
    from specify_cli.consolidation.done_bookkeeping import acceptably_canceled_wp_ids

    return acceptably_canceled_wp_ids(root, SLUG)


def _feedback_history(_root: Path, mission_dir: Path) -> object:
    from specify_cli.cli.commands.agent.workflow_cores import read_wp_events

    return read_wp_events(mission_dir, "WP01")


def _next_review(_root: Path, mission_dir: Path) -> object:
    from mission_runtime.resolution import _resolve_wp_id

    return _resolve_wp_id("review", mission_dir, None, foundation_lifecycle().work)


def _next_review_claim(root: Path, _mission_dir: Path) -> object:
    from specify_cli.cli.commands.agent.workflow import _find_first_for_review_wp

    return _find_first_for_review_wp(root, SLUG)


@pytest.mark.usefixtures("refusing")
@pytest.mark.parametrize("read", [_canceled, _feedback_history, _next_review, _next_review_claim])
def test_the_refusal_reaches_the_caller(tmp_path: Path, mission_dir: Path, read: Callable[[Path, Path], object]) -> None:
    # ``next``'s picker names the refusal in its own error type; the caller still gets no empty board.
    with pytest.raises((StatusReadRefused, ActionContextError), match="did not answer"):
        read(tmp_path, mission_dir)


@pytest.mark.parametrize("command", ["list-tasks", "validate-workflow"])
def test_a_task_command_never_reports_an_unread_status_as_planned(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mission_dir: Path, command: str) -> None:
    from typer.testing import CliRunner

    from specify_cli.cli.commands.agent.tasks import app

    subprocess.run(["git", "init", "-qb", "main", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "-c", "user.name=Test", "-c", "user.email=t@example.com", "commit", "-qm", "seed", "--allow-empty"], check=True)
    use_empty_services()
    monkeypatch.chdir(tmp_path)
    arguments = [command, *(["WP01"] if command == "validate-workflow" else []), "--mission", SLUG, "--json"]

    result = CliRunner().invoke(app, arguments)

    assert result.exit_code == 1, result.output
    assert "MISSION_LEDGER_NOT_FOUND" in f"{result.output} {result.exception}"
    assert '"planned"' not in result.output
