"""Integration tests for the public ``spec-kitty dispatch`` surface.

``dispatch`` opens and records a standalone Op (FR-015). It routes nothing,
resolves no profile and loads no governance: a stated ``--profile`` is
recorded as stated with ``profile_verified: false``.
"""

from __future__ import annotations

import json
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from click.testing import Result
from typer import Typer
from typer.testing import CliRunner

from specify_cli import app as cli_app
from specify_cli.invocation.modes import ModeOfWork, derive_mode
from specify_cli.invocation.writer import EVENTS_DIR, InvocationWriter

pytestmark = [pytest.mark.non_sandbox, pytest.mark.fast]


class ArgvCliRunner(CliRunner):
    def invoke(  # type: ignore[override]  # narrows the base signature to the Typer app the tests drive
        self,
        app: Typer,
        args: str | Sequence[str] | None = None,
        **kwargs: Any,
    ) -> Result:
        argv = ["spec-kitty", *(list(args) if args is not None and not isinstance(args, str) else [])]
        with patch.object(sys, "argv", argv):
            return super().invoke(app, args, **kwargs)


runner = ArgvCliRunner()


def _git_project(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    return tmp_path


def _run(project: Path, args: list[str]) -> Result:
    with patch("specify_cli.cli.commands.dispatch.find_repo_root", return_value=project):
        return runner.invoke(cli_app, args)


def _invoke_json(project: Path, args: list[str]) -> dict[str, Any]:
    result = _run(project, args)
    assert result.exit_code == 0, result.output
    return json.loads(result.output)


def _read_op_record(project: Path, invocation_id: str) -> list[dict[str, Any]]:
    path = InvocationWriter(project).invocation_path(invocation_id)
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_dispatch_with_profile_records_it_unverified(tmp_path: Path) -> None:
    project = _git_project(tmp_path)

    envelope = _invoke_json(
        project,
        ["dispatch", "implement the feature", "--profile", "implementer-fixture", "--json"],
    )

    record = _read_op_record(project, str(envelope["invocation_id"]))[0]
    assert envelope["status"] == "open"
    assert envelope["governance_context_available"] is False
    assert envelope["close_contract"]["evidence_flag"] == "--evidence"
    assert record["mode_of_work"] == "task_execution"
    assert record["profile_id"] == "implementer-fixture"
    assert record["profile_verified"] is False
    assert record["request_text"] == "implement the feature"


def test_dispatch_without_profile_records_no_profile(tmp_path: Path) -> None:
    """No routing: an Op opened without --profile names no profile."""
    project = _git_project(tmp_path)

    envelope = _invoke_json(project, ["dispatch", "implement the payment module", "--json"])

    events = _read_op_record(project, str(envelope["invocation_id"]))
    assert [event["event"] for event in events] == ["started"]
    assert events[0].get("profile_id") is None


def test_dispatch_rich_output_states_unverified_profile_and_close_contract(tmp_path: Path) -> None:
    project = _git_project(tmp_path)

    result = _run(project, ["dispatch", "implement the feature", "--profile", "implementer-fixture"])

    assert result.exit_code == 0, result.output
    assert "implementer-fixture" in result.output
    assert "not verified" in result.output
    assert "profile-invocation complete" in result.output


def test_only_dispatch_is_registered_as_standalone_opener() -> None:
    assert runner.invoke(cli_app, ["dispatch", "--help"]).exit_code == 0
    for removed_command in ("do", "ask", "advise"):
        assert runner.invoke(cli_app, [removed_command, "--help"]).exit_code != 0


def test_entry_command_mode_mapping_only_has_dispatch_for_standalone_openers() -> None:
    assert derive_mode("dispatch") is ModeOfWork.TASK_EXECUTION
    for removed_command in ("do", "ask", "advise"):
        with pytest.raises(KeyError):
            derive_mode(removed_command)


def test_dispatch_writes_single_jsonl_file(tmp_path: Path) -> None:
    project = _git_project(tmp_path)
    envelope = _invoke_json(
        project,
        ["dispatch", "implement the feature", "--profile", "implementer-fixture", "--json"],
    )
    jsonl = [p for p in (project / EVENTS_DIR).glob("*.jsonl") if p.name != "ops-index.jsonl"]
    assert len(jsonl) == 1
    assert jsonl[0].stem == str(envelope["invocation_id"])
