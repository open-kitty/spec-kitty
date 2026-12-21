"""``next --result`` on a Mission whose recorded definition cannot be read (NFR-003, WP07 review cycle 1).

WP07 made the closed-world reader refuse a field Core does not execute, and keyed the
finalized-board behaviour on what the definition declares. Both board phases read the
definition, so an unreadable one must reach the operator as a rendered ``blocked``
decision naming the definition's own code, in JSON and human output, never as a
traceback out of ``decide_next``. Two moments are covered: before any run exists (the
never-rewind gate, then the run start) and after a run exists (the board front phase).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from specify_cli import app as cli_app
from tests.runtime._next_mission_scaffold import commit_all, scaffold_software_dev

pytestmark = [pytest.mark.git_repo]

_SLUG = "042-parity-oracle"
_RECORDED = Path("kitty-specs") / _SLUG / "mission-type" / "software-dev.mission-type.yaml"
_CODE = "MISSION_DEFINITION_UNSUPPORTED_FIELD"


def _next(repo: Path, monkeypatch: pytest.MonkeyPatch, *, json_output: bool) -> tuple[int, str, BaseException | None]:
    monkeypatch.chdir(repo)
    args = ["next", "--agent", "claude", "--mission", _SLUG, "--result", "success"]
    outcome = CliRunner().invoke(cli_app, [*args, "--json"] if json_output else args)
    exception = outcome.exception if not isinstance(outcome.exception, SystemExit) else None
    return outcome.exit_code, outcome.output, exception


def _add_unsupported_field(repo: Path) -> None:
    path = repo / _RECORDED
    path.write_text(path.read_text(encoding="utf-8") + "zz_unrecognised: true\n", encoding="utf-8")
    commit_all(repo, "a recorded definition carrying a field Core does not execute")


@pytest.mark.parametrize("json_output", [True, False], ids=["json", "human"])
def test_before_any_run_the_definition_code_is_rendered_not_raised(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, json_output: bool) -> None:
    repo = scaffold_software_dev(tmp_path / "repo", _SLUG)
    _add_unsupported_field(repo)

    code, output, exception = _next(repo, monkeypatch, json_output=json_output)

    assert exception is None, output
    assert code == 1, output
    assert _CODE in output, output
    if json_output:
        payload = json.loads(output)
        assert payload["kind"] == "blocked" and payload["error_code"] == _CODE, payload


@pytest.mark.parametrize("json_output", [True, False], ids=["json", "human"])
def test_with_a_run_the_definition_code_is_rendered_not_raised(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, json_output: bool) -> None:
    repo = scaffold_software_dev(tmp_path / "repo", _SLUG)
    started, output, exception = _next(repo, monkeypatch, json_output=True)
    assert exception is None and started == 0, output  # control: the unedited definition runs
    commit_all(repo, "the run")
    _add_unsupported_field(repo)

    code, output, exception = _next(repo, monkeypatch, json_output=json_output)

    assert exception is None, output
    assert code == 1, output
    assert _CODE in output, output
    if json_output:
        payload = json.loads(output)
        assert payload["kind"] == "blocked" and payload["error_code"] == _CODE, payload


def test_control_the_pinned_definition_is_not_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = scaffold_software_dev(tmp_path / "repo", _SLUG)

    code, output, exception = _next(repo, monkeypatch, json_output=True)

    assert exception is None and code == 0, output
    assert _CODE not in output


def test_query_mode_reports_the_definition_code(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """``next`` with no ``--result`` (query mode) names the definition's own code, not a generic one (S3)."""
    repo = scaffold_software_dev(tmp_path / "repo", _SLUG)
    _add_unsupported_field(repo)
    monkeypatch.chdir(repo)

    outcome = CliRunner().invoke(cli_app, ["next", "--agent", "claude", "--mission", _SLUG, "--json"])

    assert outcome.exit_code == 1, outcome.output
    payload = json.loads(outcome.output)
    assert payload["error_code"] == _CODE, payload
