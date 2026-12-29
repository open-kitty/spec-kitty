"""The engine is the single authority for "apply the result and plan the next
step" (owned-checkout-lifecycle-authority WP11, review cycle 1 findings 3/4).

``plan_advance`` computes what ``next_step`` will issue WITHOUT writing anything, so the bridge can
resolve a planned WP-iteration step's workspace BEFORE the advance is
persisted. ``next_step`` is plan + commit over the same plan, so the two can
never diverge. These tests use the REAL engine and planner (no stubs).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import ValidationError

from runtime.next._internal_runtime.schema import load_mission_template_file
from runtime.next._internal_runtime import (
    MissionPolicySnapshot,
    NullEmitter,
    next_step,
    start_mission_run,
)
from runtime.next._internal_runtime.engine import _read_snapshot, apply_result, commit_advance, existing_template_path, plan_advance
from runtime.next._internal_runtime.planner import plan_next
from runtime.next._internal_runtime.schema import MissionRunSnapshot, MissionRuntimeError

pytestmark = [pytest.mark.unit, pytest.mark.fast]


def _start_run(tmp_path: Path) -> Any:
    steps: list[dict[str, Any]] = [
        {"id": "lead_in", "title": "Lead-in", "description": "before the second step", "prompt": "Do the lead-in."},
        {"id": "second", "title": "Second", "description": "x", "prompt": "Go on.", "depends_on": ["lead_in"]},
    ]
    raw: dict[str, Any] = {"mission": {"key": "plan-advance", "name": "Plan advance", "version": "1.0.0"}, "steps": steps}
    mission_dir = tmp_path / "missions" / "plan-advance"
    mission_dir.mkdir(parents=True)
    yaml_path = mission_dir / "mission.yaml"
    yaml_path.write_text(yaml.safe_dump(raw, sort_keys=True), encoding="utf-8")
    run_ref = start_mission_run(
        template=load_mission_template_file(yaml_path),
        template_path=str(yaml_path),
        inputs={"mission_owner_id": "owner-1"},
        policy_snapshot=MissionPolicySnapshot(),
        run_store=tmp_path / "runs",
        emitter=NullEmitter(),
    )
    first = next_step(run_ref, agent_id="agent-1", emitter=NullEmitter())
    assert first.step_id == "lead_in"
    return run_ref


def _run_files(run_ref: Any) -> dict[str, bytes]:
    run_dir = Path(run_ref.run_dir)
    return {path.name: path.read_bytes() for path in sorted(run_dir.iterdir()) if path.is_file()}


def test_plan_advance_writes_nothing(tmp_path: Path) -> None:
    run_ref = _start_run(tmp_path)
    before = _run_files(run_ref)

    plan = plan_advance(run_ref, "agent-1", "success")

    assert plan.decision.kind == "step"
    assert _run_files(run_ref) == before, "planning must not write or emit anything"


def test_plan_advance_is_exactly_what_next_step_then_issues(tmp_path: Path) -> None:
    run_ref = _start_run(tmp_path)

    plan = plan_advance(run_ref, "agent-1", "success")
    issued = next_step(run_ref, agent_id="agent-1", emitter=NullEmitter())

    assert (plan.decision.kind, plan.decision.step_id) == (issued.kind, issued.step_id) == ("step", "second")
    assert plan.completed_step_id == "lead_in"


@pytest.mark.parametrize("result", ["failed", "blocked"])
def test_apply_result_keeps_a_step_reported_failed_or_blocked_issued(tmp_path: Path, result: Any) -> None:
    run_ref = _start_run(tmp_path)
    snapshot = _read_snapshot(Path(run_ref.run_dir))

    applied, completed_step_id = apply_result(snapshot, result)

    assert completed_step_id == "lead_in"
    assert applied.issued_step_id == "lead_in", "the step is still the run's own: its next success completes it"
    assert "lead_in" not in applied.completed_steps
    assert applied.blocked_reason is not None and "lead_in" in applied.blocked_reason
    assert plan_advance(run_ref, "agent-1", result).decision.kind == "blocked"


def test_apply_result_success_completes_the_issued_step_and_is_pure(tmp_path: Path) -> None:
    run_ref = _start_run(tmp_path)
    snapshot = _read_snapshot(Path(run_ref.run_dir))

    applied, completed_step_id = apply_result(snapshot, "success")

    assert completed_step_id == "lead_in"
    assert applied.issued_step_id is None
    assert applied.completed_steps == ["lead_in"]
    assert snapshot.issued_step_id == "lead_in", "the input snapshot is frozen and untouched"
    assert apply_result(applied, "success") == (applied, None), "nothing issued -> nothing to complete"


def test_commit_advance_issues_the_plan_it_is_given_without_replanning(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A caller that pre-planned commits THAT plan: the engine does not plan again."""
    from runtime.next._internal_runtime import engine

    run_ref = _start_run(tmp_path)
    plan = plan_advance(run_ref, "agent-1", "success")

    def _no_replan(*_a: Any, **_k: Any) -> Any:
        raise AssertionError("commit_advance must not plan again")

    monkeypatch.setattr(engine, "plan_advance", _no_replan)

    issued = commit_advance(run_ref, plan, "agent-1", NullEmitter())

    assert issued is plan.decision
    assert (issued.kind, issued.step_id) == ("step", "second")
    assert _read_snapshot(Path(run_ref.run_dir)).issued_step_id == "second"


def test_commit_advance_leaves_the_same_run_state_and_events_as_next_step(tmp_path: Path) -> None:
    """``next_step`` stays plan + commit: pre-planning changes nothing durable."""
    import json

    committed = _start_run(tmp_path / "a")
    stepped = _start_run(tmp_path / "b")

    commit_advance(committed, plan_advance(committed, "agent-1", "success"), "agent-1", NullEmitter())
    next_step(stepped, agent_id="agent-1", emitter=NullEmitter())

    def _event_types(run_ref: Any) -> list[str]:
        lines = (Path(run_ref.run_dir) / "run.events.jsonl").read_text(encoding="utf-8").splitlines()
        return [json.loads(line)["event_type"] for line in lines]

    def _state(run_ref: Any) -> tuple[Any, ...]:
        snap = _read_snapshot(Path(run_ref.run_dir))
        return (snap.issued_step_id, sorted(snap.completed_steps), snap.blocked_reason)

    assert _event_types(committed) == _event_types(stepped)
    assert _state(committed) == _state(stepped)


@pytest.mark.parametrize("on_disk", ["blank", "missing", "present"])
def test_existing_template_path_is_the_live_template_only_while_it_exists(tmp_path: Path, on_disk: str) -> None:
    """The plan hands the planner a live template path for drift detection only when the file still exists."""
    template_file = tmp_path / "template.yaml"
    template_path = {"blank": "", "missing": str(tmp_path / "does-not-exist.yaml"), "present": str(template_file)}[on_disk]
    template_file.write_text("x", encoding="utf-8")
    snapshot = MissionRunSnapshot(run_id="r", mission_key="m", template_path=template_path, template_hash="h")

    assert existing_template_path(snapshot) == (template_file if on_disk == "present" else None)


def _start_branching_run(tmp_path: Path) -> Any:
    """``decide`` is left on ``yes`` (to the end) or ``again`` (back to ``lead_in``)."""
    steps: list[dict[str, Any]] = [
        {"id": "lead_in", "title": "Lead-in", "prompt": "Do the lead-in."},
        {
            "id": "decide",
            "title": "Decide",
            "prompt": "Decide.",
            "depends_on": ["lead_in"],
            "transitions": [{"to": "end", "event": "yes"}, {"to": "lead_in", "event": "again"}],
        },
    ]
    raw: dict[str, Any] = {"mission": {"key": "branching", "name": "Branching", "version": "1.0.0"}, "steps": steps}
    yaml_path = tmp_path / "branching.yaml"
    yaml_path.write_text(yaml.safe_dump(raw, sort_keys=True), encoding="utf-8")
    run_ref = start_mission_run(
        template=load_mission_template_file(yaml_path),
        template_path=str(yaml_path),
        inputs={},
        policy_snapshot=MissionPolicySnapshot(),
        run_store=tmp_path / "runs",
        emitter=NullEmitter(),
    )
    assert next_step(run_ref, agent_id="agent-1", emitter=NullEmitter()).step_id == "lead_in"
    assert next_step(run_ref, agent_id="agent-1", emitter=NullEmitter()).step_id == "decide"
    return run_ref


@pytest.mark.parametrize(
    ("result", "event", "code"),
    [("success", None, "NEXT_EVENT_REQUIRED"), ("success", "no", "NEXT_EVENT_NOT_DECLARED"), ("failed", "yes", "NEXT_EVENT_NOT_DECLARED")],
)
def test_an_event_that_takes_no_declared_transition_writes_nothing(tmp_path: Path, result: str, event: str | None, code: str) -> None:
    run_ref = _start_branching_run(tmp_path)
    before = _run_files(run_ref)

    with pytest.raises(MissionRuntimeError) as refused:
        next_step(run_ref, agent_id="agent-1", result=result, emitter=NullEmitter(), event=event)  # type: ignore[arg-type]

    assert refused.value.error_code == code
    assert _run_files(run_ref) == before


@pytest.mark.parametrize(
    ("transitions", "problem"),
    [([{"to": "end", "event": "yes", "guard": [{"ref": "review-approved"}]}], "extra_forbidden"), ([], "too_short")],
)
def test_a_frozen_template_whose_transitions_the_engine_cannot_take_is_refused(tmp_path: Path, transitions: list[Any], problem: str) -> None:
    """A hand-edited frozen template is refused, never run as if the transition were unguarded or implicit."""
    raw = {"mission": {"key": "edited", "name": "Edited", "version": "1.0.0"}, "steps": [{"id": "decide", "title": "Decide", "transitions": transitions}]}
    yaml_path = tmp_path / "edited.yaml"
    yaml_path.write_text(yaml.safe_dump(raw, sort_keys=True), encoding="utf-8")

    with pytest.raises(ValidationError, match=problem):
        load_mission_template_file(yaml_path)


def test_a_declared_event_takes_its_transition_back_edges_included(tmp_path: Path) -> None:
    run_ref = _start_branching_run(tmp_path)

    assert next_step(run_ref, agent_id="agent-1", emitter=NullEmitter(), event="again").step_id == "lead_in"
    assert next_step(run_ref, agent_id="agent-1", emitter=NullEmitter()).step_id == "decide"
    assert next_step(run_ref, agent_id="agent-1", emitter=NullEmitter(), event="yes").kind == "terminal"
    assert _read_snapshot(Path(run_ref.run_dir)).position == "end"
    assert next_step(run_ref, agent_id="agent-1", emitter=NullEmitter()).kind == "terminal"


def test_a_position_that_is_no_step_of_the_frozen_template_is_a_coded_block(tmp_path: Path) -> None:
    run_ref = _start_branching_run(tmp_path)
    snapshot = _read_snapshot(Path(run_ref.run_dir)).model_copy(update={"position": "gone"})
    template = load_mission_template_file(Path(run_ref.run_dir) / "mission_template_frozen.yaml")

    decision = plan_next(snapshot, template, MissionPolicySnapshot())

    assert (decision.kind, decision.error_code) == ("blocked", "NEXT_POSITION_NOT_A_STEP")
