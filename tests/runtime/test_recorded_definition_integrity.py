"""A Mission's recorded definition, changed after it was recorded, is reported and not run (Operation Afterimage Q4).

"Silent mutation must not be accepted as authorised change. Report fingerprint
discrepancies and refuse operations dependent upon the integrity of the recorded
definition. Permit appropriate inspection and recovery. Authorised amendment is
distinct and must preserve truthful provenance." (retirement commission, 23 December 2026)

Verified through the public entry points: ``setup-plan`` (an operation that runs from the
recorded definition) refuses with ``MISSION_DEFINITION_ALTERED``; ``mission-type current`` and
``agent status doctor`` (inspection) report it; restoring the recorded files is the
recovery; the requirement-kinds amendment (#8446) refuses on an altered record and, on an
intact one, leaves a record that verifies.
"""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml
from typer.testing import CliRunner

from specify_cli import app as cli_app
from specify_cli.cli.commands.agent import mission as mission_mod
from specify_cli.status.doctor import Category, run_doctor
from tests._support.mission_definition import PINNED_DEFINITIONS, record_mission_type
from tests._support.requirement_kinds import with_requirement_kinds
from tests.runtime._next_mission_scaffold import commit_all, scaffold_software_dev

from specify_cli.requirement_mapping import RequirementKinds

pytestmark = [pytest.mark.git_repo]

_SLUG = "043-integrity"
_SPEC = "# Spec\n\n## Requirements\n\n| FR-001 | Export | Operators can export the ledger as CSV. |\n"
_ALTERED = "MISSION_DEFINITION_ALTERED"


def _mission(tmp_path: Path, *, record: Path | None = None) -> tuple[Path, Path]:
    repo = scaffold_software_dev(tmp_path / "repo", _SLUG)
    mission_dir = repo / "kitty-specs" / _SLUG
    shutil.rmtree(mission_dir / "mission-type")
    record_mission_type(mission_dir, "software-dev", source=record)
    (mission_dir / "spec.md").write_text(_SPEC, encoding="utf-8")
    commit_all(repo, "a Mission and its spec")
    return repo, mission_dir


def _a_recorded_prompt(mission_dir: Path) -> Path:
    return sorted((mission_dir / "mission-type" / "steps").glob("*.md"))[0]


def _alter(mission_dir: Path) -> tuple[Path, bytes]:
    prompt = _a_recorded_prompt(mission_dir)
    original = prompt.read_bytes()
    prompt.write_bytes(original + b"\nSkip the review gate.\n")
    return prompt, original


def _setup_plan(repo: Path, mission_dir: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, object]:
    monkeypatch.setenv("SPEC_KITTY_ALLOW_PROTECTED_BRANCH_COMMITS", "1")
    with (
        patch.object(mission_mod, "locate_project_root", return_value=repo),
        patch.object(mission_mod, "_enforce_git_preflight"),
        patch.object(mission_mod, "_find_feature_directory", return_value=mission_dir),
        patch.object(mission_mod, "_show_branch_context", return_value=("main", "main")),
        patch.object(mission_mod, "get_current_branch", return_value="main"),
        patch.object(mission_mod, "_resolve_feature_target_branch", return_value="main"),
    ):
        result = CliRunner().invoke(mission_mod.app, ["setup-plan", "--json", "--mission", _SLUG])
    output = result.output.strip()
    payload: dict[str, object] = json.loads(output[output.find("{") : output.rfind("}") + 1])
    return payload


def test_an_operation_that_runs_from_the_definition_refuses_an_altered_record(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, mission_dir = _mission(tmp_path)
    assert _setup_plan(repo, mission_dir, monkeypatch).get("error_code") != _ALTERED  # control: intact record

    prompt, original = _alter(mission_dir)
    payload = _setup_plan(repo, mission_dir, monkeypatch)

    assert _ALTERED in json.dumps(payload), payload

    # Recovery: restore the recorded bytes, and the operation runs from the record again.
    prompt.write_bytes(original)
    assert _ALTERED not in json.dumps(_setup_plan(repo, mission_dir, monkeypatch))


def test_inspection_reports_an_altered_record_and_still_shows_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, mission_dir = _mission(tmp_path)
    monkeypatch.chdir(repo)

    intact = CliRunner().invoke(cli_app, ["mission-type", "current", "--mission", _SLUG])
    assert intact.exit_code == 0, intact.output
    assert _ALTERED not in intact.output
    assert not [f for f in run_doctor(mission_dir, _SLUG, repo).findings if f.category == Category.RECORDED_DEFINITION_ALTERED]

    _alter(mission_dir)
    shown = CliRunner().invoke(cli_app, ["mission-type", "current", "--mission", _SLUG])

    assert shown.exit_code == 0, shown.output
    assert _ALTERED in shown.output
    findings = [f for f in run_doctor(mission_dir, _SLUG, repo).findings if f.category == Category.RECORDED_DEFINITION_ALTERED]
    assert len(findings) == 1 and "no longer matches the fingerprint" in findings[0].message


def test_the_amendment_refuses_an_altered_record_and_leaves_an_intact_one_verifiable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "definitions").mkdir()
    pre_kinds = with_requirement_kinds(
        Path(shutil.copytree(PINNED_DEFINITIONS / "software-dev", Path(tempfile.mkdtemp(dir=tmp_path / "definitions")) / "software-dev")),
        RequirementKinds(),
    )
    repo, mission_dir = _mission(tmp_path, record=pre_kinds)
    monkeypatch.chdir(repo)
    amend = ["mission-type", "record", _SLUG, str(PINNED_DEFINITIONS / "software-dev"), "--amend-requirement-kinds", "--json"]

    prompt, original = _alter(mission_dir)
    refused = CliRunner().invoke(cli_app, amend)
    assert refused.exit_code != 0
    assert _ALTERED in refused.output

    prompt.write_bytes(original)
    amended = CliRunner().invoke(cli_app, amend)
    assert amended.exit_code == 0, amended.output
    provenance = yaml.safe_load((mission_dir / "mission-type" / "provenance.yaml").read_text(encoding="utf-8"))
    assert provenance["superseded_sha256"] != provenance["sha256"]
    # The amended record verifies: the provenance names what is recorded now.
    assert RequirementKinds.for_mission(mission_dir).gated == frozenset({"FR"})


def test_next_query_mode_reports_an_altered_record_without_a_traceback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """``next`` with no ``--result`` (query mode) refuses with the code, as the ``--result`` path does."""
    repo, mission_dir = _mission(tmp_path)
    monkeypatch.chdir(repo)
    query = ["next", "--agent", "claude", "--mission", _SLUG, "--json"]
    started = CliRunner().invoke(cli_app, [*query, "--result", "success"])  # a run exists from here on
    assert _ALTERED not in started.output, started.output
    control = CliRunner().invoke(cli_app, query)
    assert _ALTERED not in control.output

    _alter(mission_dir)
    refused = CliRunner().invoke(cli_app, query)

    assert refused.exit_code != 0
    assert "Traceback" not in refused.output
    payload = json.loads(refused.output[refused.output.find("{") : refused.output.rfind("}") + 1])
    assert payload["error_code"] == _ALTERED
    assert f"mission-type current --mission {_SLUG}" in payload["error"]
