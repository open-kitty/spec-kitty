"""FR-016 keyed on the declared capability (FR-014): which Missions the interim gate binds.

The one interim binding (``in_progress -> for_review`` runs the pre-review
regression gate) applies to a code-producing Mission: one whose recorded
definition declares the steps that iterate work packages. Never the type id: a
new id declaring those steps is gated, and a ``software-dev`` id whose
definition drops them is not. On the base revision the predicate took only the
id (``charter.activation.api.code_producing_for(repo_root, mission_type)``), so
it answered ``True`` for any ``software-dev`` Mission and ``False`` for
``my-dev``, whatever either declared.

The gate stays fail-open for its own failure to run (a gate tool that is not
installed degrades to an unverified warning and the move proceeds). A Mission
with no recorded definition is not a gate failure: it is refused
``MISSION_DEFINITION_NOT_FOUND`` (Operator ruling, round 5), even under
``--force``, which skips review readiness. The failing/passing gate pair and the
research case are in ``test_interim_gate_binding_outcomes.py``.

Everything runs for real through ``move-task``'s orchestrator, as in
``test_pre_review_gate_integration.py`` whose fixture helpers this reuses.
"""

from __future__ import annotations

import json
import shlex
import shutil
import sys
from collections.abc import Callable
from pathlib import Path
from typing import NoReturn

import pytest
import typer

from runtime.next.mission_definition import MissionDefinitionNotFoundError
from specify_cli.agent_tasks_ports import TasksPorts
from specify_cli.cli.commands.agent.tasks_move_task import _do_move_task, _MoveTaskArgs
from specify_cli.review import gate_registry
from specify_cli.review.gate_bindings import GateCoverage, resolve_gate_bindings_for_transition
from tests._support.mission_definition import PINNED_DEFINITIONS, pinned_as, record_mission_type, strip_lifecycle
from tests.lane_test_utils import write_mission_meta
from tests.mocked_env import setup_mocked_env
from tests.review.test_pre_review_gate_integration import (
    _CONSUMER_TEST_BODY,
    _MISSION,
    _build_base_repo,
    _fake_ports,
    _fixture_workspace,
    _gate_metadata,
    _git_commit_all,
    _probe_failure_nodeid,
    _run_move,
    _seed_baseline,
    _seed_wp_event,
    _write_file,
)

pytestmark = [pytest.mark.git_repo, pytest.mark.integration]

_EDGE = "in_progress->for_review"
_WP_STEPS = {"implement", "review"}

Definition = Callable[[Path], Path | None]


def _new_id_with_wp_steps(tmp_path: Path) -> Path | None:
    return pinned_as(tmp_path / "definitions" / "my-dev", "software-dev", as_id="my-dev")


def _software_dev_without_wp_steps(tmp_path: Path) -> Path | None:
    # The id grants nothing: without the steps, and without the lifecycle the released definition declares for them.
    return strip_lifecycle(pinned_as(tmp_path / "definitions" / "software-dev", "software-dev", as_id="software-dev", drop=_WP_STEPS))


def _software_dev(tmp_path: Path) -> Path | None:
    return PINNED_DEFINITIONS / "software-dev"


def _unrecorded(tmp_path: Path) -> Path | None:
    return None


def _mission_with_failing_work(tmp_path: Path, definition: Definition) -> tuple[Path, Path, str]:
    """A repo whose lane work breaks a consuming test that passes on the base, block mode on.

    The Mission records the definition ``definition`` returns (none when it returns
    ``None``), with WP01 in progress. Returns ``(repo, feature_dir, failing_nodeid)``.
    """
    repo = _build_base_repo(
        tmp_path,
        extra_base_files={"src/specify_cli/git/foo.py": "VALUE = 1\n", "tests/git/test_consumer.py": _CONSUMER_TEST_BODY},
    )
    feature_dir = repo / "kitty-specs" / _MISSION
    (feature_dir / "tasks").mkdir(parents=True)
    source = definition(tmp_path)
    mission_type = source.name if source is not None else "software-dev"
    write_mission_meta(feature_dir, mission_type=mission_type)
    (feature_dir / "tasks" / "WP01-test.md").write_text(
        "---\nwork_package_id: WP01\ntitle: Test WP01\nexecution_mode: code_change\nagent: testbot\n"
        "owned_files:\n  - src/specify_cli/git/**\nauthoritative_surface: src/specify_cli/git/\n---\n\n# WP01\n\n## Activity Log\n",
        encoding="utf-8",
    )
    _seed_wp_event(feature_dir, "WP01", "in_progress")
    # The definition the case names, recorded after the seed (which records the pinned one when none is).
    shutil.rmtree(feature_dir / "mission-type", ignore_errors=True)
    if source is not None:
        record_mission_type(feature_dir, source=source)
    _seed_baseline(feature_dir, "WP01-test", failed=0)
    command = f"{shlex.quote(sys.executable)} -m pytest tests/git -q --junitxml={{output_file}}"
    (repo / ".kittify").mkdir(exist_ok=True)
    (repo / ".kittify" / "config.yaml").write_text(
        f"review:\n  test_command: {json.dumps(command)}\n  test_output_format: junit_xml\n  fail_on_pre_review_regression: true\n",
        encoding="utf-8",
    )
    _write_file(repo, "src/specify_cli/git/foo.py", "VALUE = 2\n")
    _git_commit_all(repo, "wip: bump VALUE without updating the consumer")
    return repo, feature_dir, _probe_failure_nodeid(repo)


def _assert_move_outcome(repo: Path, feature_dir: Path, failing_nodeid: str, capsys: pytest.CaptureFixture[str], *, gated: bool) -> None:
    """A gated Mission's move is refused naming the new failure.

    An ungated one here declares no work-package lifecycle (the steps go with it), so it has no
    Work Packages and the move is refused by name before any gate (FR-005).
    """
    ports, router = _fake_ports(feature_dir)
    if not gated:
        with pytest.raises(typer.Exit) as refused:
            _run_move(repo, ports=ports, workspace_resolution=_fixture_workspace(repo))
        assert refused.value.exit_code == 1
        assert router.status_calls == []
        assert "MISSION_HAS_NO_WORK_PACKAGES" in capsys.readouterr().out
        return
    with pytest.raises(typer.Exit) as refused:
        _run_move(repo, ports=ports, workspace_resolution=_fixture_workspace(repo))
    assert refused.value.exit_code == 1
    assert router.status_calls == []
    assert failing_nodeid in json.loads(capsys.readouterr().out)["error"]


@pytest.mark.parametrize(
    ("definition", "gated"),
    [
        (_software_dev, True),
        (_new_id_with_wp_steps, True),
        (_software_dev_without_wp_steps, False),
    ],
    ids=["software-dev", "new-id-declaring-wp-steps", "software-dev-id-without-wp-steps"],
)
def test_the_gate_follows_the_declared_steps_not_the_type_id(tmp_path: Path, capsys: pytest.CaptureFixture[str], definition: Definition, gated: bool) -> None:
    repo, feature_dir, failing_nodeid = _mission_with_failing_work(tmp_path, definition)

    binding = resolve_gate_bindings_for_transition(feature_dir, _EDGE)

    assert (binding.coverage is GateCoverage.ACTIVE) is gated, binding.reason
    _assert_move_outcome(repo, feature_dir, failing_nodeid, capsys, gated=gated)


def test_a_gate_that_cannot_run_lets_the_move_proceed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail-open for the gate's own failure to run: the move is recorded with an unverified warning.

    The gate engine itself is made to fail (its tool cannot be started), on a
    Mission whose lane work would otherwise be blocked by a new failure.
    """
    repo, feature_dir, _failing = _mission_with_failing_work(tmp_path, _software_dev)
    assert resolve_gate_bindings_for_transition(feature_dir, _EDGE).coverage is GateCoverage.ACTIVE

    def _cannot_start(*_args: object, **_kwargs: object) -> NoReturn:
        raise FileNotFoundError("the pre-review gate tool is not installed")

    monkeypatch.setattr(gate_registry, "evaluate_pre_review_gate", _cannot_start)
    ports, router = _fake_ports(feature_dir)
    _run_move(repo, ports=ports, workspace_resolution=_fixture_workspace(repo))

    assert len(router.status_calls) == 1
    metadata = _gate_metadata(router.status_calls[0])
    assert metadata["outcome"] == "no_coverage" and metadata["blocked"] is False, metadata
    assert "not installed" in str(metadata["reason"])


@pytest.mark.parametrize("json_output", [True, False], ids=["json", "human"])
def test_a_mission_with_no_recorded_definition_is_refused_not_ungated(tmp_path: Path, capsys: pytest.CaptureFixture[str], json_output: bool) -> None:
    """Round 5: deriving the capability of an unrecorded Mission refuses; the move is not recorded, even with --force."""
    repo, feature_dir, _failing = _mission_with_failing_work(tmp_path, _unrecorded)

    with pytest.raises(MissionDefinitionNotFoundError) as refused:
        resolve_gate_bindings_for_transition(feature_dir, _EDGE)
    assert refused.value.error_code == "MISSION_DEFINITION_NOT_FOUND"
    assert resolve_gate_bindings_for_transition(feature_dir, "for_review->in_review").coverage is GateCoverage.NO_BINDING

    ports, router = _fake_ports(feature_dir)
    with pytest.raises(typer.Exit) as exited:
        _run_move(repo, ports=ports, force=True, json_output=json_output, workspace_resolution=_fixture_workspace(repo))

    assert exited.value.exit_code == 1
    assert router.status_calls == []
    captured = capsys.readouterr()
    assert "MISSION_DEFINITION_NOT_FOUND" in captured.out + captured.err


def _move_with_readiness(repo: Path, ports: TasksPorts) -> None:
    """``move-task WP01 --to for_review`` with review readiness running for real (only the subtask roster is stubbed)."""
    with setup_mocked_env(
        repo,
        mission_slug=_MISSION,
        target_branch="main",
        workspace_resolution=_fixture_workspace(repo),
        extra_patches={"_check_unchecked_subtasks": []},
    ):
        _do_move_task(
            _MoveTaskArgs(
                task_id="WP01",
                to="for_review",
                mission=_MISSION,
                agent=None,
                assignee=None,
                shell_pid=None,
                note=None,
                review_feedback_file=None,
                approval_ref=None,
                reviewer=None,
                self_review_fallback=False,
                intended_reviewer=None,
                reviewer_failure_reason=None,
                done_override_reason=None,
                force=False,
                tracker_ref=None,
                skip_review_artifact_check=False,
                auto_commit=False,
                json_output=True,
            ),
            ports=ports,
        )


@pytest.mark.parametrize(
    ("damage", "code"),
    [("{broken", "MISSION_DEFINITION_MALFORMED"), (None, "MISSION_DEFINITION_UNSUPPORTED_FIELD")],
    ids=["malformed", "unsupported-field"],
)
def test_an_unreadable_recorded_definition_is_refused_even_with_force(tmp_path: Path, capsys: pytest.CaptureFixture[str], damage: str | None, code: str) -> None:
    """WP07 review cycle 1 (coordinator decision): a recorded definition that cannot be read
    is refused by the interim gate itself, with its own code, as a missing one is, so
    ``--force`` (which skips review readiness) cannot move past it. Readiness refuses the
    unforced move too. Fail-open stays only for the gate's own failure to run
    (``test_a_gate_that_cannot_run_lets_the_move_proceed``)."""
    repo, feature_dir, _failing = _mission_with_failing_work(tmp_path, _software_dev)
    definition = feature_dir / "mission-type" / "software-dev.mission-type.yaml"
    text = definition.read_text(encoding="utf-8")
    definition.write_text(damage if damage is not None else text + "zz_unrecognised: true\n", encoding="utf-8")

    ports, router = _fake_ports(feature_dir)
    with pytest.raises(typer.Exit) as exited:
        _move_with_readiness(repo, ports)
    assert exited.value.exit_code == 1
    assert router.status_calls == []
    assert definition.name in json.loads(capsys.readouterr().out)["error"]

    forced_ports, forced_router = _fake_ports(feature_dir)
    with pytest.raises(typer.Exit) as forced:
        _run_move(repo, ports=forced_ports, force=True, workspace_resolution=_fixture_workspace(repo))
    assert forced.value.exit_code == 1
    assert forced_router.status_calls == []
    assert code in json.loads(capsys.readouterr().out)["error"]
