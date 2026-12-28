"""Core chooses no Mission Type (Operation Afterimage Q1).

``agent mission create`` without ``--mission-type`` used to create a
``software-dev`` Mission. It is now refused with ``MISSION_TYPE_NOT_CHOSEN``
before anything is written, even in a project that supplies ``software-dev``,
so the refusal cannot be mistaken for a missing definition.

A Mission created from a named type records exactly the definition the project
supplies for it: every file the definition names, byte for byte, and nothing
else, under the supplied definition's fingerprint.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from mission_runtime import MissionTopology
from runtime.next.mission_definition import FROZEN_DEFINITION_DIRNAME, PROVENANCE_FILE, recorded_digest, supplied_definition
from specify_cli import app as root_app
from specify_cli.core.mission_creation import create_mission_core
from tests.core._mission_create_repo import TOPIC_BRANCH, branch_tips, build_repo, git, observe_state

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


def test_create_records_exactly_the_supplied_definition_under_its_fingerprint(tmp_path: Path) -> None:
    """The record is the supplied definition, whatever files it carries (no list of names is pinned).

    The expected file list comes from the loader (``supplied_definition(...).files``), not
    from this test, so a definition that gains or loses a file needs no edit here. A file
    the loader itself failed to select would therefore go unnoticed by this test.
    """
    repo = build_repo(tmp_path)
    supplied = supplied_definition(repo, "software-dev")
    assert supplied is not None and supplied.root is not None
    assert len(supplied.files) > 1, "non-vacuous: the definition names more than its definition file"

    created = create_mission_core(repo, "recorded", topology=MissionTopology.LANES, allow_worktree_context=True, mission="software-dev")

    record = created.feature_dir / FROZEN_DEFINITION_DIRNAME
    recorded_files = sorted(path.relative_to(record).as_posix() for path in record.rglob("*") if path.is_file())
    assert recorded_files == sorted([*supplied.files, PROVENANCE_FILE])
    for relative in supplied.files:
        assert (record / relative).read_bytes() == (supplied.root / relative).read_bytes(), relative
    provenance = yaml.safe_load((record / PROVENANCE_FILE).read_text(encoding="utf-8"))
    assert provenance["id"] == "software-dev"
    assert provenance["sha256"] == recorded_digest(supplied.digest, supplied.execution_grant)
