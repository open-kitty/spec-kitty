"""``consolidate --dry-run`` reads the Mission's status from its ledger, never from a coordination checkout.

A coordination Mission whose worktree is gone from disk (a fresh clone) is forecast like any
other, because the real run lands it. A Mission without a ledger is refused by name, also under
``--json``, never with a raw traceback (#5110).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from specify_cli import app as cli_app
from specify_cli.coordination.workspace import CoordinationWorkspace
from tests._support.default_ledger import use_empty_services
from tests.consolidation.test_issue_4764_terminus_safety import (
    MID8,
    MISSION_SLUG,
    _approved_event,
    _bootstrap_coord_mission,
    _git,
    _init_git_repo,
)

pytestmark = [pytest.mark.integration, pytest.mark.git_repo, pytest.mark.non_sandbox]

_NO_LEDGER = "MISSION_LEDGER_NOT_FOUND"


@pytest.fixture
def unmaterialized_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    repo = tmp_path / "repo"
    _init_git_repo(repo)
    _bootstrap_coord_mission(repo, wp_event=_approved_event())
    coord_path = CoordinationWorkspace.worktree_path(repo, MISSION_SLUG, MID8)
    _git(repo, "worktree", "remove", "--force", str(coord_path))
    assert not coord_path.exists(), "precondition: the coordination worktree is unmaterialized"
    monkeypatch.chdir(repo)
    return repo


def _dry_run(*extra: str) -> tuple[int, str, BaseException | None]:
    result = CliRunner().invoke(cli_app, ["consolidate", "--mission", MISSION_SLUG, "--dry-run", *extra])
    return result.exit_code, result.output, result.exception


def test_a_missing_coordination_worktree_does_not_stop_the_forecast(unmaterialized_repo: Path) -> None:
    code, output, exc = _dry_run("--json")

    assert code == 0, f"{exc!r}\n{output}"
    assert json.loads(output.strip().splitlines()[-1])["mission_slug"] == MISSION_SLUG


def test_a_mission_without_a_ledger_is_refused_by_name(unmaterialized_repo: Path) -> None:
    use_empty_services()

    code, output, exc = _dry_run()
    assert code == 1 and isinstance(exc, SystemExit), f"{exc!r}\n{output}"
    assert "has no ledger" in output and "Dry run aborted" in output

    code, output, exc = _dry_run("--json")
    assert code == 1 and isinstance(exc, SystemExit), f"{exc!r}\n{output}"
    assert json.loads(output.strip().splitlines()[-1])["error_code"] == _NO_LEDGER
