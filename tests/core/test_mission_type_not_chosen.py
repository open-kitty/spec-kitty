"""Core chooses no Mission Type (Operation Afterimage Q1).

``agent mission create`` without ``--mission-type`` used to create a
``software-dev`` Mission. It is now refused with ``MISSION_TYPE_NOT_CHOSEN``
before anything is written, even in a project that supplies ``software-dev``,
so the refusal cannot be mistaken for a missing definition.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from specify_cli import app as root_app
from tests.core._mission_create_golden import TOPIC_BRANCH, branch_tips, build_repo, git, observe_state

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

runner = CliRunner()


def _json_payload(output: str) -> dict[str, object]:
    payload: dict[str, object] = json.loads(output[output.index("{") : output.rindex("}") + 1])
    return payload


def test_create_without_a_mission_type_is_refused_and_writes_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = build_repo(tmp_path)
    assert (repo / ".kittify" / "mission-types" / "software-dev").is_dir(), "the project supplies software-dev"
    base_tips = branch_tips(repo)
    before = observe_state(repo, base_tips=base_tips)
    head_before = git(repo, "rev-parse", "HEAD")
    monkeypatch.chdir(repo)

    result = runner.invoke(root_app, ["agent", "mission", "create", "untyped", "--target-branch", TOPIC_BRANCH, "--json"])

    assert result.exit_code != 0, result.output
    payload = _json_payload(result.output)
    assert payload["error_code"] == "MISSION_TYPE_NOT_CHOSEN"
    assert "--mission-type" in str(payload["error"])
    assert observe_state(repo, base_tips=base_tips) == before
    assert git(repo, "rev-parse", "HEAD") == head_before
    assert git(repo, "status", "--porcelain") == ""


def test_the_created_mission_records_the_type_that_was_named(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = build_repo(tmp_path)
    monkeypatch.chdir(repo)

    result = runner.invoke(
        root_app,
        ["agent", "mission", "create", "typed", "--mission-type", "software-dev", "--target-branch", TOPIC_BRANCH, "--json"],
    )

    assert result.exit_code == 0, result.output
    assert _json_payload(result.output)["mission_type"] == "software-dev"
