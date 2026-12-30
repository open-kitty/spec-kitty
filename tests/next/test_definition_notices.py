"""What a definition declares and Core records but does not act on is reported, not silent (FR-008, US4).

Verified at the public entry points:

* ``notices_for`` over a supplied definition names each such semantic (Work Package edge
  events, a terminal ``outcome``, a guard's ``limits.network``, an asset guard's file
  access), sorted by code then subject, and names nothing a definition does not declare;
* ``mission-type add`` prints those notices after the "Supplied Mission Type" line, and its
  ``--json`` row carries them as ``notices: [{code, subject, message}]``;
* ``move-task`` names the guards it did not evaluate on a rollback it forced itself (human
  line and ``guards_not_evaluated``), the asset guard on that edge never ran, and an
  operator's own ``--force`` gets no such line.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml
from typer.testing import CliRunner

from runtime.next.definition_notices import notices_for
from runtime.next.mission_definition import freeze_definition, supplied_definition, supply_definitions
from specify_cli import _get_app
from specify_cli.cli.commands.agent import tasks
from specify_cli.core.execution_grants import supply_record
from specify_cli.status import Lane
from specify_cli.status.store import read_events
from tests.next.test_asset_carriage import FOUNDATION, build_pack
from tests.specify_cli.cli.commands.agent.test_tasks_move_task_cli_4899 import _FEEDBACK_BODY, _PARITY_MISSION_SLUG, _build_in_review_repo
from tests.status.guards.test_asset_guard_moves import _GUARD_ID, _MARKER, _write_asset_guard

_OUTCOME = "delivered"
# The notice codes are the contract (contracts/cli.md), so they are spelled out here.
EDGE_EVENT_NOT_SELECTING = "EDGE_EVENT_NOT_SELECTING"
TERMINAL_OUTCOME_RECORDED = "TERMINAL_OUTCOME_RECORDED"
STATE_INCORPORATION_RECORDED = "STATE_INCORPORATION_RECORDED"
GUARD_NETWORK_LIMIT_NOT_ENFORCED = "GUARD_NETWORK_LIMIT_NOT_ENFORCED"
GUARD_REPOSITORY_ACCESS_NOT_RESTRICTED = "GUARD_REPOSITORY_ACCESS_NOT_RESTRICTED"


def _pack_with_every_semantic(root: Path) -> Path:
    """The foundation pack with an asset guard declaring ``limits.network: false`` a terminal ``outcome`` on ``done`` and an exclusion on ``canceled``."""
    pack = build_pack(root)
    lifecycle = pack / "lifecycles" / "work-package.lifecycle.yaml"
    data = yaml.safe_load(lifecycle.read_text(encoding="utf-8"))
    next(state for state in data["states"] if state["id"] == "done")["outcome"] = _OUTCOME
    next(state for state in data["states"] if state["id"] == "canceled")["incorporation"] = "excluded"
    lifecycle.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return pack


def _supplied(project: Path, pack: Path) -> Any:
    supply_definitions(project, [pack], mission_type="software-dev", record=supply_record(trust_assets=False, actor="qa"))
    definition = supplied_definition(project, "software-dev")
    assert definition is not None
    return definition


@pytest.mark.unit
def test_each_recorded_semantic_has_a_notice_that_says_what_core_does_with_it(tmp_path: Path) -> None:
    definition = _supplied(tmp_path / "project", _pack_with_every_semantic(tmp_path))

    notices = notices_for(definition)
    by_key = {(notice["code"], notice["subject"]): notice["message"] for notice in notices}

    assert "recorded, not used to choose the edge" in by_key[(EDGE_EVENT_NOT_SELECTING, "claim")]
    assert "planned -> claimed" in by_key[(EDGE_EVENT_NOT_SELECTING, "claim")]
    assert "recorded until S4" in by_key[(TERMINAL_OUTCOME_RECORDED, "done")] and _OUTCOME in by_key[(TERMINAL_OUTCOME_RECORDED, "done")]
    assert "consolidation does not read the declaration yet" in by_key[(STATE_INCORPORATION_RECORDED, "canceled")]
    assert "recorded, not enforced" in by_key[(GUARD_NETWORK_LIMIT_NOT_ENFORCED, "evidence-cited")]
    assert "the user's file access" in by_key[(GUARD_REPOSITORY_ACCESS_NOT_RESTRICTED, "evidence-cited")]
    # A built-in guard is Core's own code: no file-access or network notice names it.
    assert {subject for code, subject in by_key if code in (GUARD_NETWORK_LIMIT_NOT_ENFORCED, GUARD_REPOSITORY_ACCESS_NOT_RESTRICTED)} == {"evidence-cited"}
    # Deterministic: code, then subject.
    assert list(notices) == sorted(notices, key=lambda notice: (notice["code"], notice["subject"]))
    assert all(set(notice) == {"code", "subject", "message"} for notice in notices)
    assert notices_for(definition) == notices


@pytest.mark.unit
def test_a_definition_that_declares_none_of_them_gets_none_of_their_notices(tmp_path: Path) -> None:
    definition = _supplied(tmp_path / "project", FOUNDATION)

    codes = {notice["code"] for notice in notices_for(definition)}

    # The foundation declares edge events, and nothing else Core leaves unacted on.
    assert codes == {EDGE_EVENT_NOT_SELECTING}


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "project"
    (root / ".kittify").mkdir(parents=True)
    monkeypatch.setenv("SPECIFY_REPO_ROOT", str(root))
    monkeypatch.chdir(root)
    return root


def _add(pack: Path, *extra: str) -> Any:
    return CliRunner().invoke(_get_app(), ["mission-type", "add", str(pack), "--mission-type", "software-dev", *extra], catch_exceptions=False)


@pytest.mark.fast
def test_mission_type_add_prints_the_notices_after_the_supplied_line(project: Path, tmp_path: Path) -> None:
    result = _add(_pack_with_every_semantic(tmp_path))

    assert result.exit_code == 0, result.output
    text = " ".join(result.output.split())
    supplied_at = text.index("Supplied Mission Type software-dev")
    for code in (EDGE_EVENT_NOT_SELECTING, TERMINAL_OUTCOME_RECORDED, GUARD_NETWORK_LIMIT_NOT_ENFORCED, GUARD_REPOSITORY_ACCESS_NOT_RESTRICTED):
        assert text.index(f"Notice {code}") > supplied_at, code
    assert "recorded, not enforced" in text and "recorded until S4" in text


@pytest.mark.fast
def test_mission_type_add_json_row_carries_the_notices(project: Path, tmp_path: Path) -> None:
    result = _add(_pack_with_every_semantic(tmp_path), "--json")

    assert result.exit_code == 0, result.output
    row = json.loads(result.output[result.output.index("{") :])["supplied"][0]
    expected = list(notices_for(_supplied(tmp_path / "elsewhere", _pack_with_every_semantic(tmp_path / "again"))))
    assert row["notices"] == expected
    assert {(notice["code"], notice["subject"]) for notice in row["notices"]} >= {
        (TERMINAL_OUTCOME_RECORDED, "done"),
        (GUARD_NETWORK_LIMIT_NOT_ENFORCED, "evidence-cited"),
        (GUARD_REPOSITORY_ACCESS_NOT_RESTRICTED, "evidence-cited"),
    }


# -- move-task: a rollback Core forces itself names the guards it skipped --------------


def _rollback_guarded_mission(root: Path) -> tuple[Path, Path]:
    """The #4899 in-review repository; its Mission records the foundation with an asset guard added to ``in_review -> in_progress``."""
    repo, feature_dir, _sub = _build_in_review_repo(root)
    definition = root / "supply" / "software-dev"
    shutil.copytree(FOUNDATION / "missions" / "software-dev", definition)
    shutil.copytree(FOUNDATION / "lifecycles", definition / "lifecycles")
    shutil.copytree(FOUNDATION / "guards", definition / "guards")
    _write_asset_guard(definition)
    path = definition / "software-dev.mission-type.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["work_package_lifecycle"]["add_guards"] = [{"transition": {"from": "in_review", "to": "in_progress"}, "guard": [{"ref": _GUARD_ID}]}]
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    supply_definitions(repo, [definition], record=supply_record(trust_assets=True, actor="qa"))
    supplied = supplied_definition(repo, "software-dev")
    assert supplied is not None
    freeze_definition(supplied, feature_dir, {"source": "project", "location": ".kittify/mission-types/software-dev"})
    (repo / ".gitignore").write_text(".kittify/runtime/\n", encoding="utf-8")
    (repo / "feedback.md").write_text(_FEEDBACK_BODY, encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "record the guarded definition"], cwd=repo, check=True, capture_output=True)
    return repo, feature_dir


def _send_back(repo: Path, *extra: str) -> Any:
    args = ["move-task", "WP01", "--to", "in_progress", "--mission", _PARITY_MISSION_SLUG, "--agent", "reviewer-rita", "--no-auto-commit"]
    return CliRunner().invoke(tasks.app, [*args, "--review-feedback-file", str(repo / "feedback.md"), *extra])


@pytest.mark.integration
@pytest.mark.git_repo
def test_a_rollback_move_task_forces_itself_names_the_guards_it_did_not_evaluate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, feature_dir = _rollback_guarded_mission(tmp_path)
    monkeypatch.chdir(repo)

    human = _send_back(repo)

    assert human.exit_code == 0, human.output
    assert read_events(feature_dir)[-1].to_lane == Lane.IN_PROGRESS
    assert read_events(feature_dir)[-1].force is True  # Core forced it: the operator passed no --force
    assert f"Guards not evaluated on this rollback: review-ref, {_GUARD_ID}" in " ".join(human.output.split())
    assert not (repo / _MARKER).exists()  # the asset guard on the edge never ran


@pytest.mark.integration
@pytest.mark.git_repo
def test_the_json_envelope_lists_the_guards_a_forced_rollback_skipped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, _feature_dir = _rollback_guarded_mission(tmp_path)
    monkeypatch.chdir(repo)

    result = _send_back(repo, "--json")

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output[result.output.index("{") :])
    assert payload["guards_not_evaluated"] == ["review-ref", _GUARD_ID]


@pytest.mark.integration
@pytest.mark.git_repo
def test_an_operator_force_is_not_reported_as_a_rollback_core_forced(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, _feature_dir = _rollback_guarded_mission(tmp_path)
    monkeypatch.chdir(repo)

    result = _send_back(repo, "--force", "--note", "operator rewind", "--json")

    assert result.exit_code == 0, result.output
    assert "guards_not_evaluated" not in json.loads(result.output[result.output.index("{") :])
