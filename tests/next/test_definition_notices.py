"""What a definition declares and Core records but does not act on is reported, not silent (FR-008, US4).

Verified at the public entry points:

* ``notices_for`` over a supplied definition names each such semantic (Work Package edge
  events, a terminal ``outcome``, a guard's ``limits.network``, an asset guard's file
  access), sorted by code then subject, and names nothing a definition does not declare;
* ``mission-type add`` prints those notices after the "Supplied Mission Type" line, and its
  ``--json`` row carries them as ``notices: [{code, subject, message}]``;
* ``move-task`` runs the guards of a rollback the operator did not force, and refuses it when
  one fails (#8742); only the operator's own ``--force`` moves past them.
"""

from __future__ import annotations

import json
import shlex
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
GUARD_NETWORK_LIMIT_NOT_ENFORCED = "GUARD_NETWORK_LIMIT_NOT_ENFORCED"
GUARD_REPOSITORY_ACCESS_NOT_RESTRICTED = "GUARD_REPOSITORY_ACCESS_NOT_RESTRICTED"


def _pack_with_every_semantic(root: Path) -> Path:
    """The foundation pack with an asset guard declaring ``limits.network: false`` and a terminal ``outcome`` on ``done``."""
    pack = build_pack(root)
    lifecycle = pack / "lifecycles" / "work-package.lifecycle.yaml"
    data = yaml.safe_load(lifecycle.read_text(encoding="utf-8"))
    next(state for state in data["states"] if state["id"] == "done")["outcome"] = _OUTCOME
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


# -- move-task: a rollback's guards are run unless the operator forces it --------------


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
def test_an_unforced_rollback_runs_the_edges_asset_guard_and_is_refused_when_it_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, feature_dir = _rollback_guarded_mission(tmp_path)
    monkeypatch.chdir(repo)
    before = read_events(feature_dir)

    refused = _send_back(repo, "--json")

    assert refused.exit_code == 1, refused.output
    payload = json.loads(refused.output[refused.output.index("{") :])
    assert payload["codes"] == ["GUARD_FAILED"] and f"guard '{_GUARD_ID}' fail" in payload["error"]
    assert (repo / _MARKER).exists()
    assert read_events(feature_dir) == before

    # The review is cited already, so only the forced move is offered, and it works as printed.
    offered = [line for line in payload["error"].splitlines() if "move-task" in line]
    assert len(offered) == 1, payload["error"]
    printed = shlex.split(offered[0].partition("spec-kitty agent tasks ")[2].replace("<file>", str(repo / "feedback.md")))
    forced = CliRunner().invoke(tasks.app, [*printed, "--no-auto-commit"])
    assert forced.exit_code == 0, forced.output
    last = read_events(feature_dir)[-1]
    assert (last.to_lane, last.force) == (Lane.IN_PROGRESS, True)


@pytest.mark.integration
@pytest.mark.git_repo
def test_an_unforced_rollback_whose_guards_pass_is_recorded_unforced(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, feature_dir = _rollback_guarded_mission(tmp_path)
    (feature_dir / "evidence.md").write_text("evidence\n", encoding="utf-8")
    monkeypatch.chdir(repo)

    result = _send_back(repo)

    assert result.exit_code == 0, result.output
    last = read_events(feature_dir)[-1]
    assert (last.to_lane, last.force) == (Lane.IN_PROGRESS, False)
    assert (repo / _MARKER).exists()


@pytest.mark.integration
@pytest.mark.git_repo
def test_an_operator_force_moves_past_the_guards(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, feature_dir = _rollback_guarded_mission(tmp_path)
    monkeypatch.chdir(repo)

    result = _send_back(repo, "--force", "--note", "operator rewind", "--json")

    assert result.exit_code == 0, result.output
    assert read_events(feature_dir)[-1].force is True
    assert not (repo / _MARKER).exists()
