"""A command that would write a ledger row late refuses an unreadable Charter pointer first (Operator ruling 2026-12-29).

The write seam refuses the row itself (``tests/status/test_project_activation.py``). These commands change
other things before their row, or only warn when it is refused, so each asks before it changes anything.
"""

from __future__ import annotations

import contextlib
import subprocess
from pathlib import Path

import pytest
import typer
from typer.testing import CliRunner

from runtime.next.decision import DecisionKind
from runtime.next.runtime_bridge import decide_next_via_runtime
from specify_cli import app as cli_app
from specify_cli.consolidation.entry_preflight import _refuse_unreadable_charter_pointer
from tests._support.default_mission_journey import Journey, git, start_default_mission
from tests.runtime._next_mission_scaffold import advance_to_step, scaffold_custom_analyze_mission

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

_CODE = "CHARTER_POINTER_UNREADABLE"
_SLUG = "043-custom"
_FAMILY = "two-step"


def _break_pointer(repo: Path) -> None:
    pointer = repo / ".kittify" / "charter" / "charter-service.json"
    pointer.parent.mkdir(parents=True, exist_ok=True)
    pointer.write_text("{not json", encoding="utf-8")


def _files(repo: Path) -> dict[str, bytes]:
    return {str(path.relative_to(repo)): path.read_bytes() for path in repo.rglob("*") if path.is_file() and ".git" not in path.relative_to(repo).parts}


def _head(repo: Path) -> str:
    return subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout


@pytest.fixture
def at_last_step(tmp_path: Path) -> Path:
    """A Mission without work packages whose run has issued its last step."""
    repo = tmp_path / "repo"
    repo.mkdir()
    scaffold_custom_analyze_mission(repo, _SLUG, family=_FAMILY, steps=("draft", "polish"), work_packages=False)
    advance_to_step(repo, _SLUG, _FAMILY, "polish")
    return repo


def test_next_does_not_complete_the_run(at_last_step: Path) -> None:
    _break_pointer(at_last_step)
    before = _files(at_last_step)

    refused = decide_next_via_runtime("codex", _SLUG, "success", at_last_step)

    assert (refused.kind, refused.error_code) == (DecisionKind.blocked, _CODE)
    assert _files(at_last_step) == before

    (at_last_step / ".kittify" / "charter" / "charter-service.json").unlink()
    assert decide_next_via_runtime("codex", _SLUG, "success", at_last_step).kind == DecisionKind.terminal


@pytest.mark.parametrize("flags", [(), ("--discard", "--force")], ids=["close", "discard"])
def test_mission_close_changes_nothing(at_last_step: Path, flags: tuple[str, ...]) -> None:
    _break_pointer(at_last_step)
    before, head = _files(at_last_step), _head(at_last_step)

    with contextlib.chdir(at_last_step):
        result = CliRunner().invoke(cli_app, ["mission", "close", "--mission", _SLUG, *flags])

    assert result.exit_code == 1, result.output
    assert _CODE in result.output
    assert (_files(at_last_step), _head(at_last_step)) == (before, head)


def test_consolidate_refuses_in_its_entry_preflight(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _refuse_unreadable_charter_pointer(tmp_path)  # a project without Charter goes on
    _break_pointer(tmp_path)

    with pytest.raises(typer.Exit) as refused:
        _refuse_unreadable_charter_pointer(tmp_path)

    assert refused.value.exit_code == 1
    assert _CODE in capsys.readouterr().out


def _refs_and_checkouts(journey: Journey) -> tuple[str, str]:
    """Every branch tip and the checkouts git knows, with what is uncommitted in the repository root checkout."""
    return git(journey.repo, "for-each-ref", "refs/heads"), git(journey.repo, "worktree", "list") + git(journey.repo, "status", "--porcelain")


def test_implement_and_move_task_change_nothing(tmp_path: Path) -> None:
    """Each records its move after a commit or a new checkout, so neither may start work it could not record."""
    journey = start_default_mission(tmp_path, {"WP01": "src/one/**"})
    pointer = journey.repo / ".kittify" / "charter" / "charter-service.json"

    _break_pointer(journey.repo)
    before = _refs_and_checkouts(journey)
    refused = journey.sk("implement", "WP01", "--mission", journey.slug)
    assert refused.returncode == 1 and _CODE in refused.stdout, refused.stdout + refused.stderr
    assert _refs_and_checkouts(journey) == before
    pointer.unlink()
    assert journey.lanes() == {"WP01": "planned"}

    journey.sk("agent", "action", "implement", "WP01", "--agent", "claude", "--mission", journey.slug, check=True)
    feedback = tmp_path / "feedback.md"
    feedback.write_text("Rework the module.\n", encoding="utf-8")
    _break_pointer(journey.repo)
    before = _refs_and_checkouts(journey)
    refused = journey.sk("agent", "tasks", "move-task", "WP01", "--to", "planned", "--review-feedback-file", str(feedback), "--mission", journey.slug)
    assert refused.returncode == 1 and _CODE in refused.stdout + refused.stderr, refused.stdout + refused.stderr
    assert _refs_and_checkouts(journey) == before
    pointer.unlink()
    assert journey.lanes() == {"WP01": "in_progress"}
