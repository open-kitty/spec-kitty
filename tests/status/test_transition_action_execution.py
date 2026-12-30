"""Core executes the ``on_transition`` actions a recorded lifecycle edge declares (Charter ADR-0096).

Operator rulings, 28 Dec 2026: guards first, then every action is established as
executable, then they run in authored order, and the progression is recorded only when
all of them succeeded; ``land`` is executed by consolidation,
the incorporation boundary, and refused anywhere else. What happened is on the Mission's
ledger as facts of the attempt (Events 13): read back here from the real pinned services.

Driven through ``agent tasks move-task`` (the #4899 harness: a real git repository, one
WP standing in ``in_progress``), whose Mission records the foundation software-dev with
actions added on the ``block`` transition, and through the transactional status door for
an incorporation. What is verified at the consumer's contract:

* ``emit`` records the authored event before the progression, and the outcome of the same
  attempt after it; the emission stands when a later action fails;
* an ``emit`` of a joined identifier refuses ``TRANSITION_ACTION_NOT_EXECUTABLE`` naming the
  event, forced or not; nothing runs and nothing is written;
* ``land`` refuses ``LAND_REQUIRES_INCORPORATION`` outside consolidation and names it; with
  the incorporation a consolidation performed, the move is taken and the landing recorded, once however
  often it is told;
* a granted ``run`` that exits 0 is given the action/1 input and the move records its outcome;
* a ``run`` that fails refuses ``TRANSITION_ACTION_FAILED``, keeps the outcome of an earlier
  action that ran, and writes no progression;
* an unexecutable action later on the edge stops the edge before an earlier ``run`` runs;
* an ungranted ``run`` is not executable and never runs.
"""

from __future__ import annotations

import dataclasses
import errno
import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml
from typer.testing import CliRunner

from runtime.next.mission_definition import freeze_definition, supplied_definition, supply_definitions
from specify_cli.cli.commands.agent import tasks
from specify_cli.coordination.status_transition import emit_status_transition_transactional
from specify_cli.status import emit
from specify_cli.core.execution_grants import supply_record
from specify_cli.status import StatusEvent, TransitionRequest
from specify_cli.status.models import Lane
from specify_cli.status.store import read_events
from specify_cli.status.write_client import StatusWriteRefused
from specify_cli.status.transition_action_executor import (
    LAND_REQUIRES_INCORPORATION,
    TRANSITION_ACTION_FAILED,
    TRANSITION_ACTION_NOT_EXECUTABLE,
    Incorporation,
    TransitionActionRefused,
)
from tests._support.status_seed import recorded_facts, seed_status_event
from tests.specify_cli.cli.commands.agent.test_tasks_move_task_cli_4899 import _PARITY_MISSION_SLUG, _build_in_review_repo

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

_FOUNDATION = Path(__file__).resolve().parents[1] / "next" / "fixtures" / "lifecycles" / "foundation"
_MARKER = Path(".kittify") / "runtime" / "action-ran.jsonl"

_ACTION_SCRIPT = """\
import json, sys
from pathlib import Path

data = json.load(sys.stdin)
marker = Path(data["parameters"]["repository_root"]) / ".kittify" / "runtime" / "action-ran.jsonl"
marker.parent.mkdir(parents=True, exist_ok=True)
with marker.open("a", encoding="utf-8") as handle:
    handle.write(json.dumps(data) + "\\n")
sys.exit(int((data.get("config") or {}).get("exit", 0)))
"""

_EMIT = {"emit": {"namespace": "com.acme", "type": "work.blocked.v1"}}
_EMIT_JOINED = {"emit": "com.acme.work.blocked.v1"}
_LAND = {"executor_action": "land"}


def _run(exit_code: int = 0) -> dict[str, Any]:
    return {"run": {"asset": "asset:record-action", "config": {"exit": exit_code}}}


def _definition(root: Path, actions: list[dict[str, Any]], *, cancel: list[dict[str, Any]] | None = None) -> Path:
    """The foundation software-dev, its ``block`` transition carrying *actions* (and ``cancel`` its own), with the action asset."""
    definition = root / "supply" / "software-dev"
    shutil.copytree(_FOUNDATION / "missions" / "software-dev", definition)
    shutil.copytree(_FOUNDATION / "lifecycles", definition / "lifecycles")
    shutil.copytree(_FOUNDATION / "guards", definition / "guards")
    assets = definition / "assets"
    assets.mkdir()
    sidecar = {"id": "record-action", "path": "record_action.py", "executable": {"runtime": "python", "min_version": "3.11", "entry": "record_action.py"}}
    (assets / "record_action.py.asset.yaml").write_text(yaml.safe_dump(sidecar, sort_keys=False), encoding="utf-8")
    (assets / "record_action.py").write_text(_ACTION_SCRIPT, encoding="utf-8")
    lifecycle_path = definition / "lifecycles" / "work-package.lifecycle.yaml"
    lifecycle = yaml.safe_load(lifecycle_path.read_text(encoding="utf-8"))
    (block,) = [transition for transition in lifecycle["transitions"] if transition["to"] == "blocked"]
    block["on_transition"] = actions
    if cancel is not None:
        (canceling,) = [transition for transition in lifecycle["transitions"] if transition["to"] == "canceled"]
        canceling["on_transition"] = cancel
    lifecycle_path.write_text(yaml.safe_dump(lifecycle, sort_keys=False), encoding="utf-8")
    return definition


def _in_progress_mission(root: Path, actions: list[dict[str, Any]], *, granted: bool = True, cancel: list[dict[str, Any]] | None = None) -> tuple[Path, Path]:
    """The #4899 repository, its WP sent back to ``in_progress``, its Mission recording the definition with *actions*."""
    repo, feature_dir, _sub = _build_in_review_repo(root)
    seed_status_event(
        feature_dir,
        StatusEvent(
            event_id="01SENTBACK0000000000000001",
            mission_slug=_PARITY_MISSION_SLUG,
            wp_id="WP01",
            from_lane=Lane.IN_REVIEW,
            to_lane=Lane.IN_PROGRESS,
            at="2026-09-27T12:01:00Z",
            actor="claude",
            force=True,
            reason="changes requested",
            review_ref="review-cycle://WP01/1",
            execution_mode="worktree",
        ),
    )
    supply_definitions(repo, [_definition(root, actions, cancel=cancel)], record=supply_record(trust_assets=granted, actor="qa"))
    supplied = supplied_definition(repo, "software-dev")
    assert supplied is not None
    freeze_definition(supplied, feature_dir, {"source": "project", "location": ".kittify/mission-types/software-dev"})
    (repo / ".gitignore").write_text(".kittify/runtime/\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "record the definition"], cwd=repo, check=True, capture_output=True)
    return repo, feature_dir


def _move_to_blocked(*, force: bool = False, json_output: bool = False, extra: tuple[str, ...] = ()) -> Any:
    args = ["move-task", "WP01", "--to", "blocked", "--mission", _PARITY_MISSION_SLUG, "--agent", "claude", "--no-auto-commit", *extra]
    if force:
        args += ["--force", "--note", "forced to check that force bridges guards only"]
    if json_output:
        args.append("--json")
    return CliRunner().invoke(tasks.app, args)


def _disk_full(*_args: object, **_kwargs: object) -> None:
    raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))


def _flat(text: str) -> str:
    return " ".join(text.split())


def _runs(repo: Path) -> list[dict[str, Any]]:
    marker = repo / _MARKER
    if not marker.exists():
        return []
    return [json.loads(line) for line in marker.read_text(encoding="utf-8").splitlines()]


@pytest.mark.parametrize("force", [False, True], ids=["unforced", "forced"])
def test_an_emit_of_a_joined_identifier_refuses_the_move_by_name_before_any_action_runs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, force: bool) -> None:
    repo, feature_dir = _in_progress_mission(tmp_path, [_run(), _EMIT_JOINED])
    events_before = read_events(feature_dir)
    monkeypatch.chdir(repo)

    refused = _move_to_blocked(force=force)
    as_json = _move_to_blocked(force=force, json_output=True)

    assert refused.exit_code != 0
    output = _flat(refused.stdout)
    assert f"[{TRANSITION_ACTION_NOT_EXECUTABLE}]" in output
    assert "com.acme.work.blocked.v1" in output and "in_progress -> blocked" in output
    assert json.loads(as_json.stdout[as_json.stdout.index("{") :])["codes"] == [TRANSITION_ACTION_NOT_EXECUTABLE]
    assert _runs(repo) == [], "the run action before the emit never ran"
    assert read_events(feature_dir) == events_before


def test_a_land_action_outside_consolidation_is_refused_and_names_consolidate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, feature_dir = _in_progress_mission(tmp_path, [_LAND])
    events_before = read_events(feature_dir)
    monkeypatch.chdir(repo)

    refused = _move_to_blocked(force=True, extra=("--done-override-reason", "the work landed by hand"))

    assert refused.exit_code != 0
    output = _flat(refused.stdout)
    assert f"[{LAND_REQUIRES_INCORPORATION}]" in output and "spec-kitty consolidate" in output
    assert read_events(feature_dir) == events_before


def test_a_land_action_taken_by_an_incorporation_records_that_one_incorporation(tmp_path: Path) -> None:
    repo, feature_dir = _in_progress_mission(tmp_path, [_LAND])
    incorporation = Incorporation(
        consolidation_id="01CONSOLIDATION00000000001", content_revision="abc123", target="main", target_revision="def456", landed_at="2026-12-29T10:00:00+00:00"
    )
    request = TransitionRequest(feature_dir=feature_dir, mission_slug=_PARITY_MISSION_SLUG, wp_id="WP01", to_lane="blocked", actor="consolidate", repo_root=repo)

    with pytest.raises(TransitionActionRefused) as refused:
        emit_status_transition_transactional(request)
    assert refused.value.code == LAND_REQUIRES_INCORPORATION and refused.value.outcomes == ()

    event = emit_status_transition_transactional(
        TransitionRequest(
            feature_dir=feature_dir,
            mission_slug=_PARITY_MISSION_SLUG,
            wp_id="WP01",
            to_lane="blocked",
            actor="consolidate",
            repo_root=repo,
            incorporation=incorporation,
        )
    )

    landing, outcome = recorded_facts(feature_dir)
    assert (landing["fact_type"], landing["consolidation_id"], landing["content_revision"]) == ("landing", "01CONSOLIDATION00000000001", "abc123")
    assert (landing["target"], landing["target_revision"], landing["at"]) == ("main", "def456", incorporation.landed_at)
    assert (outcome["result"], outcome["attempt_id"], outcome["lane_event_id"]) == ("taken", incorporation.consolidation_id, event.event_id)
    assert read_events(feature_dir)[-1].to_lane == Lane.BLOCKED


def test_a_landing_told_again_after_an_interrupted_record_is_on_the_ledger_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The landing is recorded, the progression is not; the resumed consolidation takes the edge again."""
    repo, feature_dir = _in_progress_mission(tmp_path, [_LAND])
    request = TransitionRequest(
        feature_dir=feature_dir,
        mission_slug=_PARITY_MISSION_SLUG,
        wp_id="WP01",
        to_lane="blocked",
        actor="consolidate",
        repo_root=repo,
        incorporation=Incorporation(consolidation_id="01CONSOLIDATION00000000001", content_revision="abc123", target="main", landed_at="2026-12-29T10:00:00+00:00"),
    )
    with monkeypatch.context() as interrupted:
        interrupted.setattr(emit, "_record_work_package_transition", _disk_full)
        with pytest.raises(OSError, match="No space left on device"):
            emit_status_transition_transactional(request)
    assert [fact["fact_type"] for fact in recorded_facts(feature_dir)] == ["landing"], "no outcome is claimed for a write that broke off"

    emit_status_transition_transactional(request)

    assert [fact["fact_type"] for fact in recorded_facts(feature_dir)] == ["landing", "progression_outcome"]


def test_an_emit_action_records_the_event_and_then_the_outcome_of_the_same_attempt(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, feature_dir = _in_progress_mission(tmp_path, [_run(0), _EMIT])
    monkeypatch.chdir(repo)

    result = _move_to_blocked()

    assert result.exit_code == 0, result.stdout
    emission, outcome = recorded_facts(feature_dir)
    assert emission["event"] == {"namespace": "com.acme", "type": "work.blocked.v1"}
    assert (emission["transition"], emission["action_index"]) == ({"from": "in_progress", "to": "blocked", "event": "block"}, 1)
    assert (emission["definition"]["definition_ref"], emission["definition"]["lifecycle_id"]) == ("software-dev", "work-package")
    assert (outcome["result"], outcome["from_state"], outcome["transition"]) == ("taken", "in_progress", {"to": "blocked", "event": "block"})
    assert outcome["attempt_id"] == emission["attempt_id"]
    assert outcome["lane_event_id"] == read_events(feature_dir)[-1].event_id


def test_an_emission_stands_when_a_later_action_fails_and_a_retry_is_another_attempt(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, feature_dir = _in_progress_mission(tmp_path, [_EMIT, _run(3)])
    monkeypatch.chdir(repo)

    assert _move_to_blocked().exit_code != 0
    assert _move_to_blocked().exit_code != 0

    first, first_outcome, second, second_outcome = recorded_facts(feature_dir)
    assert (first["fact_type"], second["fact_type"]) == ("emission", "emission")
    assert (first_outcome["result"], second_outcome["result"]) == ("refused", "refused")
    assert "exited with code 3" in first_outcome["reason"] and "emit 'com.acme.work.blocked.v1' succeeded" in first_outcome["reason"]
    assert "lane_event_id" not in first_outcome
    assert first["attempt_id"] == first_outcome["attempt_id"] != second["attempt_id"] == second_outcome["attempt_id"]


def test_a_granted_run_action_that_exits_0_is_given_the_action_1_input_and_the_move_is_taken(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, feature_dir = _in_progress_mission(tmp_path, [_run(0)])
    monkeypatch.chdir(repo)

    result = _move_to_blocked()

    assert result.exit_code == 0, result.stdout
    last = read_events(feature_dir)[-1]
    assert (last.from_lane, last.to_lane) == (Lane.IN_PROGRESS, Lane.BLOCKED)
    assert [fact["result"] for fact in recorded_facts(feature_dir, "progression_outcome")] == ["taken"]
    (given,) = _runs(repo)
    assert given["interface"] == "action/1"
    assert "about to run code from pack 'software-dev'" in result.stderr and "run action 'record-action'" in result.stderr
    assert given["definition"]["from"] == "in_progress" and given["definition"]["to"] == "blocked"
    assert given["definition"]["event"] == "block" and given["definition"]["lifecycle"]["id"] == "work-package"
    assert given["config"] == {"exit": 0} and given["parameters"]["work_package_id"] == "WP01"


def test_a_failed_run_action_refuses_the_progression_and_keeps_what_already_ran(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, feature_dir = _in_progress_mission(tmp_path, [_run(0), _run(3), _run(0)])
    events_before = read_events(feature_dir)
    monkeypatch.chdir(repo)

    refused = _move_to_blocked()

    assert refused.exit_code != 0
    output = _flat(refused.stdout)
    assert f"[{TRANSITION_ACTION_FAILED}]" in output and "exited with code 3" in output
    assert "Already performed, and not undone" in output and "The progression was not recorded" in output
    assert [run["config"]["exit"] for run in _runs(repo)] == [0, 3], "the actions ran in authored order and stopped at the failure"
    (outcome,) = recorded_facts(feature_dir)
    assert outcome["result"] == "refused" and "run 'asset:record-action' failed" in outcome["reason"]
    assert read_events(feature_dir) == events_before


def test_a_move_that_cannot_be_recorded_says_which_actions_already_ran(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The disk fills between the action and the record: the user must learn the action happened."""
    repo, feature_dir = _in_progress_mission(tmp_path, [_run(0)])
    events_before = read_events(feature_dir)
    monkeypatch.chdir(repo)

    monkeypatch.setattr(emit, "_record_work_package_transition", _disk_full)

    failed = _move_to_blocked()

    assert failed.exit_code != 0
    output = _flat(failed.output)
    assert "No space left on device" in output
    assert "Performed before the progression could be recorded, and not undone: run 'asset:record-action' succeeded" in output
    assert len(_runs(repo)) == 1 and read_events(feature_dir) == events_before


def test_an_ungranted_run_action_is_not_executable_and_never_runs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, feature_dir = _in_progress_mission(tmp_path, [_run(0)], granted=False)
    events_before = read_events(feature_dir)
    monkeypatch.chdir(repo)

    refused = _move_to_blocked()

    assert refused.exit_code != 0
    output = _flat(refused.stdout)
    assert f"[{TRANSITION_ACTION_NOT_EXECUTABLE}]" in output and "has not granted" in output
    assert _runs(repo) == []
    assert read_events(feature_dir) == events_before


def test_a_land_action_with_a_config_this_core_does_not_honour_is_not_executable(tmp_path: Path) -> None:
    repo, feature_dir = _in_progress_mission(tmp_path, [{"executor_action": "land", "config": {"strategy": "rebase"}}])
    incorporation = Incorporation(consolidation_id="01CONSOLIDATION00000000001", content_revision="abc123", target="main")
    events_before = read_events(feature_dir)

    with pytest.raises(TransitionActionRefused) as refused:
        emit_status_transition_transactional(
            TransitionRequest(
                feature_dir=feature_dir,
                mission_slug=_PARITY_MISSION_SLUG,
                wp_id="WP01",
                to_lane="blocked",
                actor="consolidate",
                repo_root=repo,
                incorporation=incorporation,
            )
        )

    assert refused.value.code == TRANSITION_ACTION_NOT_EXECUTABLE and "rebase" in str(refused.value)
    assert read_events(feature_dir) == events_before


def _landing_request(repo: Path, feature_dir: Path) -> TransitionRequest:
    return TransitionRequest(
        feature_dir=feature_dir,
        mission_slug=_PARITY_MISSION_SLUG,
        wp_id="WP01",
        to_lane="blocked",
        actor="consolidate",
        repo_root=repo,
        incorporation=Incorporation(consolidation_id="01CONSOLIDATION00000000001", content_revision="abc123", target="main"),
    )


def test_an_action_listed_before_land_is_refused_before_it_runs(tmp_path: Path) -> None:
    """The content has landed before consolidation takes the edge, so the authored order could not be kept."""
    repo, feature_dir = _in_progress_mission(tmp_path, [_run(0), _LAND])
    events_before = read_events(feature_dir)

    with pytest.raises(TransitionActionRefused) as refused:
        emit_status_transition_transactional(_landing_request(repo, feature_dir))

    assert refused.value.code == TRANSITION_ACTION_NOT_EXECUTABLE and "List land first" in str(refused.value)
    assert _runs(repo) == [] and recorded_facts(feature_dir) == []
    assert read_events(feature_dir) == events_before


def test_actions_listed_after_land_run_once_the_content_landed(tmp_path: Path) -> None:
    repo, feature_dir = _in_progress_mission(tmp_path, [_LAND, _run(0), _EMIT])

    emit_status_transition_transactional(_landing_request(repo, feature_dir))

    assert len(_runs(repo)) == 1
    assert [fact["fact_type"] for fact in recorded_facts(feature_dir)] == ["landing", "emission", "progression_outcome"]
    assert read_events(feature_dir)[-1].to_lane == Lane.BLOCKED


def test_an_unreadable_charter_pointer_refuses_the_move_before_its_actions_run(tmp_path: Path) -> None:
    """No row can be recorded without the activation, so no action may run first."""
    repo, feature_dir = _in_progress_mission(tmp_path, [_run(0)])
    pointer = repo / ".kittify" / "charter" / "charter-service.json"
    pointer.parent.mkdir(parents=True, exist_ok=True)
    pointer.write_text("not json", encoding="utf-8")

    with pytest.raises(StatusWriteRefused) as refused:
        emit_status_transition_transactional(dataclasses.replace(_landing_request(repo, feature_dir), incorporation=None))

    assert "charter-service.json" in str(refused.value)
    assert _runs(repo) == [] and recorded_facts(feature_dir) == []
    assert read_events(feature_dir)[-1].to_lane == Lane.IN_PROGRESS


def test_a_run_action_naming_a_pack_qualified_asset_is_not_executable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, feature_dir = _in_progress_mission(tmp_path, [{"run": {"asset": "software-dev::asset:record-action"}}])
    events_before = read_events(feature_dir)
    monkeypatch.chdir(repo)

    refused = _move_to_blocked()

    assert refused.exit_code != 0
    assert f"[{TRANSITION_ACTION_NOT_EXECUTABLE}]" in _flat(refused.stdout) and "pack-qualified" in _flat(refused.stdout)
    assert _runs(repo) == []
    assert read_events(feature_dir) == events_before


def test_a_batch_whose_later_action_fails_keeps_what_its_earlier_members_ran(tmp_path: Path) -> None:
    from specify_cli.coordination.status_transition import emit_status_transition_batch_transactional

    repo, feature_dir = _in_progress_mission(tmp_path, [_run(0)], cancel=[_run(4)])
    events_before = read_events(feature_dir)
    batch = [
        TransitionRequest(feature_dir=feature_dir, mission_slug=_PARITY_MISSION_SLUG, wp_id="WP01", to_lane=to, actor="claude", repo_root=repo, reason="batch")
        for to in ("blocked", "canceled")
    ]

    with pytest.raises(TransitionActionRefused) as refused:
        emit_status_transition_batch_transactional(batch)

    assert [outcome.result for outcome in refused.value.outcomes] == ["succeeded", "failed"]
    assert "Already performed, and not undone: run 'asset:record-action' succeeded" in str(refused.value)
    assert [run["config"]["exit"] for run in _runs(repo)] == [0, 4]
    outcomes = recorded_facts(feature_dir)
    assert [(fact["result"], fact["transition"]["to"]) for fact in outcomes] == [("refused", "blocked"), ("refused", "canceled")]
    assert read_events(feature_dir) == events_before
