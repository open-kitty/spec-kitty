"""A Work Package's moves are the recorded lifecycle's edges whose guards pass (FR-003, SC-001).

Driven through the real ``agent tasks move-task`` CLI against a real git repository
(the #4899 harness: one WP driven event by event into ``in_review``), with the
Mission's definition recorded the way ``agent mission create`` records it:

* the Open Packs foundation software-dev (#502), whose lifecycle declares the
  review loop's edges, accepts the review loop's moves (the positive control);
* the same definition with the edge ``in_review -> planned`` and the review step's
  move along it removed refuses that move by name and writes nothing (SC-001's
  control: the lifecycle is actually read);
* an edge the lifecycle declares but Events 12 cannot record unforced (``blocked ->
  planned``) is accepted at supply and refused at the move, by name, with nothing written
  (spec C-005 at the move, Operator ruling 25 Dec 2026);
* a guard the record adds to an edge refuses a move that edge otherwise allows
  (``in_progress -> blocked``, which the foundation leaves unguarded, guarded by
  ``implementation-ready``; the same move passes without the added guard);
* ``spec-kitty-pre-review`` reads what the pre-review gate found, not whether it let
  the move through: new failures refuse the move with blocking off, a clean run
  passes, and a skip or no coverage is indeterminate (Operator ruling 25 Dec 2026).

A rollback the CLI forces for the wire contract (``in_review -> planned``) is not
used for the guard case: force bypasses guards, as it always has.

A Mission recorded without a lifecycle makes no move at all: ``tests/next/test_absence_means_none.py``.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
import yaml

from typer.testing import CliRunner

from runtime.next.lifecycle_definition import RecordedLifecycle
from runtime.next.mission_definition import load_mission_definition
from specify_cli.cli.commands.agent import tasks
from specify_cli.review.artifacts import ReviewCycleArtifact
from specify_cli.review.baseline import BaselineFailure
from specify_cli.review.pre_review_gate import GateOutcome, GateVerdict, ScopeResult
from specify_cli.status import GuardContext, Lane, StatusEvent, validate_transition
from specify_cli.status.models import ReviewResult
from specify_cli.status.store import read_events
from tests._support.status_seed import seed_status_event
from tests._support.mission_definition import record_mission_type
from tests.specify_cli.cli.commands.agent.test_tasks_move_task_cli_4899 import (
    _FEEDBACK_BODY,
    _PARITY_MISSION_SLUG,
    _build_in_review_repo,
    _move_task_cli,
)

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

_FOUNDATION = Path(__file__).resolve().parents[1] / "next" / "fixtures" / "lifecycles" / "foundation"
_LIFECYCLE_FILE = "lifecycles/work-package.lifecycle.yaml"
_DEFINITION_FILE = "software-dev.mission-type.yaml"

Edit = Callable[[Path], None]


def _edit_yaml(path: Path, change: Callable[[dict[str, Any]], object]) -> None:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def _without_in_review_to_planned(definition: Path) -> None:
    """Remove the edge ``in_review -> planned`` and the review step's move along it."""

    def drop_edge(data: dict[str, Any]) -> None:
        data["transitions"] = [item for item in data["transitions"] if not (item["from"] == "in_review" and item["to"] == "planned")]

    def drop_move(data: dict[str, Any]) -> None:
        review = next(step for step in data["steps"] if step["id"] == "review")
        review["work_package_moves"] = [move for move in review["work_package_moves"] if move["transition"] != {"from": "in_review", "to": "planned"}]

    _edit_yaml(definition / _LIFECYCLE_FILE, drop_edge)
    _edit_yaml(definition / _DEFINITION_FILE, drop_move)


def _implementation_ready_on_in_progress_to_blocked(definition: Path) -> None:
    """Add ``implementation-ready`` to ``in_progress -> blocked``, an edge the foundation leaves unguarded."""

    def add_guard(data: dict[str, Any]) -> None:
        data["work_package_lifecycle"]["add_guards"] = [
            {"transition": {"from": "in_progress", "to": "blocked"}, "guard": [{"ref": "implementation-ready"}]},
        ]

    _edit_yaml(definition / _DEFINITION_FILE, add_guard)


def _with_blocked_to_planned(definition: Path) -> None:
    """Add the edge ``blocked -> planned``, which the lifecycle may declare and Events 12 cannot record unforced."""

    def add_edge(data: dict[str, Any]) -> None:
        data["transitions"].append({"from": "blocked", "to": "planned"})

    _edit_yaml(definition / _LIFECYCLE_FILE, add_edge)


def _sent_back_to_in_progress(feature_dir: Path) -> None:
    """Seed the review's send-back, so the WP stands in ``in_progress``."""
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


def _in_review_mission(root: Path, edit: Edit | None = None, *, in_progress: bool = False) -> tuple[Path, Path, Path]:
    """The #4899 in-review repository, its Mission recording the foundation software-dev, ``edit`` applied first."""
    repo, feature_dir, sub_artifact_dir = _build_in_review_repo(root)
    if in_progress:
        _sent_back_to_in_progress(feature_dir)
    definition = root / "supply" / "software-dev"
    shutil.copytree(_FOUNDATION / "missions" / "software-dev", definition)
    shutil.copytree(_FOUNDATION / "lifecycles", definition / "lifecycles")
    shutil.copytree(_FOUNDATION / "guards", definition / "guards")
    if edit is not None:
        edit(definition)
    record_mission_type(feature_dir, source=definition)
    subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "record the mission-type definition"], cwd=repo, check=True, capture_output=True)
    (repo / "feedback.md").write_text(_FEEDBACK_BODY, encoding="utf-8")
    return repo, feature_dir, sub_artifact_dir


@pytest.mark.parametrize("target", [Lane.PLANNED, Lane.IN_PROGRESS])
def test_the_foundation_lifecycle_accepts_the_review_loop(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target: Lane) -> None:
    repo, feature_dir, _sub = _in_review_mission(tmp_path)
    monkeypatch.chdir(repo)

    result = _move_task_cli(mission_slug=_PARITY_MISSION_SLUG, to=target.value, feedback_file=repo / "feedback.md")

    assert result.exit_code == 0, result.stdout
    last = read_events(feature_dir)[-1]
    assert (last.from_lane, last.to_lane) == (Lane.IN_REVIEW, target)


def test_a_move_whose_edge_the_record_removed_is_refused_by_name_and_writes_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, feature_dir, sub_artifact_dir = _in_review_mission(tmp_path, _without_in_review_to_planned)
    events_before = read_events(feature_dir)
    monkeypatch.chdir(repo)

    refused = _move_task_cli(mission_slug=_PARITY_MISSION_SLUG, to="planned", feedback_file=repo / "feedback.md")

    assert refused.exit_code != 0
    assert "in_review -> planned is not an edge of this Mission's lifecycle 'work-package'" in refused.stdout
    assert read_events(feature_dir) == events_before
    assert ReviewCycleArtifact.latest(sub_artifact_dir) is None

    # The other rejection edge stays: the refusal is the removed edge's, not the review loop's.
    allowed = _move_task_cli(mission_slug=_PARITY_MISSION_SLUG, to="in_progress", feedback_file=repo / "feedback.md")
    assert allowed.exit_code == 0, allowed.stdout
    assert read_events(feature_dir)[-1].to_lane == Lane.IN_PROGRESS


def test_an_edge_events_12_cannot_record_is_refused_at_the_move_and_writes_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, feature_dir, _sub = _in_review_mission(tmp_path, _with_blocked_to_planned, in_progress=True)
    monkeypatch.chdir(repo)
    blocked = _move_task_cli(mission_slug=_PARITY_MISSION_SLUG, to="blocked", feedback_file=None)
    assert blocked.exit_code == 0, blocked.stdout
    events_before = read_events(feature_dir)

    refused = _move_task_cli(mission_slug=_PARITY_MISSION_SLUG, to="planned", feedback_file=repo / "feedback.md")

    assert refused.exit_code != 0
    assert "LIFECYCLE_NOT_RECORDABLE" in refused.stdout
    assert "blocked -> planned" in refused.stdout
    args = [
        "move-task",
        "WP01",
        "--to",
        "planned",
        "--mission",
        _PARITY_MISSION_SLUG,
        "--no-auto-commit",
        "--review-feedback-file",
        str(repo / "feedback.md"),
        "--json",
    ]
    payload = json.loads(CliRunner().invoke(tasks.app, args).stdout)
    assert (payload["code"], payload["codes"]) == ("invalid_transition", ["LIFECYCLE_NOT_RECORDABLE"])
    assert read_events(feature_dir) == events_before


@pytest.mark.parametrize("added_guard", [False, True], ids=["unguarded", "guarded"])
def test_a_guard_the_record_adds_refuses_the_move_it_guards(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, added_guard: bool) -> None:
    edit = _implementation_ready_on_in_progress_to_blocked if added_guard else None
    repo, feature_dir, _sub = _in_review_mission(tmp_path, edit, in_progress=True)
    events_before = read_events(feature_dir)
    monkeypatch.chdir(repo)

    result = _move_task_cli(mission_slug=_PARITY_MISSION_SLUG, to="blocked", feedback_file=None)

    if not added_guard:
        assert result.exit_code == 0, result.stdout
        assert read_events(feature_dir)[-1].to_lane == Lane.BLOCKED
        return
    assert result.exit_code != 0
    assert "guard 'implementation-ready' fail" in result.stdout
    assert read_events(feature_dir) == events_before


# -- every door: the pipeline's own decision (``validate_transition``) -----------------


def _recorded_lifecycle(root: Path, edit: Edit | None = None) -> RecordedLifecycle:
    definition = root / "software-dev"
    shutil.copytree(_FOUNDATION / "missions" / "software-dev", definition)
    shutil.copytree(_FOUNDATION / "lifecycles", definition / "lifecycles")
    shutil.copytree(_FOUNDATION / "guards", definition / "guards")
    if edit is not None:
        edit(definition)
    lifecycle = load_mission_definition(definition).lifecycle
    assert lifecycle is not None
    return lifecycle


def test_the_pipeline_refuses_a_removed_edge_forced_or_not(tmp_path: Path) -> None:
    """Doors other than ``move-task`` (``agent status emit``) meet the same decision.

    Force bridges the guards of a declared edge, never the edge (FR-009, DM 01MASSDEFA844XX33R5JWQA7AR).
    """
    lifecycle = _recorded_lifecycle(tmp_path, _without_in_review_to_planned)
    review = ReviewResult(reviewer="rita", verdict="changes_requested", reference="review-cycle://WP01/1")
    removed = "Illegal transition: in_review -> planned is not an edge of the lifecycle 'work-package'"

    assert validate_transition("in_review", "planned", GuardContext(actor="rita", review_result=review), lifecycle=lifecycle) == (False, removed)
    assert validate_transition("in_review", "planned", GuardContext(actor="op", reason="reopen", force=True), lifecycle=lifecycle) == (False, removed)
    assert validate_transition("in_review", "planned", GuardContext(actor="op", force=True), lifecycle=lifecycle)[0] is False


@pytest.mark.parametrize(("source", "target"), [("done", "planned"), ("canceled", "planned"), ("canceled", "canceled"), ("done", "done")])
def test_force_never_leaves_a_terminal_state(tmp_path: Path, source: str, target: str) -> None:
    """Terminal means terminal (DM 01MASVE6ABTG14NRCDNFDK1V94): no move leaves done or canceled, a self-edge included."""
    lifecycle = _recorded_lifecycle(tmp_path)
    forced = GuardContext(actor="op", reason="reopen it", force=True, review_ref="review-cycle://WP01/1")

    assert validate_transition(source, target, forced, lifecycle=lifecycle) == (
        False,
        f"Illegal transition: {source} -> {target} is not an edge of the lifecycle 'work-package'",
    )


def test_cores_integrity_checks_hold_whatever_the_lifecycle_declares(tmp_path: Path) -> None:
    """Plan D2: review_result present and consistent on an unforced exit from in_review; review_ref on the gated rewinds."""
    lifecycle = _recorded_lifecycle(tmp_path)
    review = ReviewResult(reviewer="rita", verdict="changes_requested", reference="review-cycle://WP01/1")

    missing = validate_transition("in_review", "planned", GuardContext(actor="rita"), lifecycle=lifecycle)
    assert missing == (False, "Transition from in_review requires review_result (structured review outcome)")
    inconsistent = validate_transition("in_review", "planned", GuardContext(actor="rita", review_result=review, review_ref="elsewhere"), lifecycle=lifecycle)
    assert inconsistent == (False, "review_ref must match review_result.reference")
    assert validate_transition("in_review", "planned", GuardContext(actor="rita", review_result=review), lifecycle=lifecycle) == (True, None)

    forced_rewind = validate_transition("for_review", "in_progress", GuardContext(actor="op", reason="rewind", force=True), lifecycle=lifecycle)
    assert forced_rewind == (False, "Illegal transition: for_review -> in_progress is not an edge of the lifecycle 'work-package'")
    unforced_rewind = validate_transition("approved", "in_progress", GuardContext(actor="op"), lifecycle=lifecycle)
    assert unforced_rewind == (False, "Transition requires review_ref (review feedback reference)")
    assert validate_transition("planned", "genesis", GuardContext(actor="op", reason="x", force=True), lifecycle=lifecycle)[0] is False


# -- what the pre-review gate found decides ``spec-kitty-pre-review`` ------------------


def _pre_review_only(definition: Path) -> None:
    """``in_progress -> for_review`` guarded by ``spec-kitty-pre-review`` alone."""

    def only_pre_review(data: dict[str, Any]) -> None:
        for item in data["transitions"]:
            if item["from"] == "in_progress" and item["to"] == "for_review":
                item["guard"] = [{"ref": "spec-kitty-pre-review"}]

    _edit_yaml(definition / _LIFECYCLE_FILE, only_pre_review)


def _submit(feature_dir: Path, lifecycle: RecordedLifecycle, policy_metadata: dict[str, Any] | None) -> None:
    """Move WP01 ``in_progress -> for_review`` through the pipeline every status door shares."""
    from specify_cli.status.models import TransitionRequest
    from specify_cli.status.transition_pipeline import prepare_transition

    prepare_transition(
        request=TransitionRequest(
            feature_dir=feature_dir,
            mission_slug=feature_dir.name,
            wp_id="WP01",
            to_lane="for_review",
            actor="claude",
            policy_metadata=policy_metadata,
        ),
        feature_dir=feature_dir,
        mission_slug=feature_dir.name,
        mission_id=None,
        from_lane=Lane.IN_PROGRESS,
        lifecycle=lifecycle,
        # The subtask and evidence readers are not under test: the edge carries no guard that reads them.
        resolve_subtasks_dir=lambda feature_dir, *_args, **_kwargs: feature_dir,
        infer_subtasks_complete=lambda *_args, **_kwargs: True,
        infer_implementation_evidence=lambda *_args, **_kwargs: True,
    )


def _gate_found(outcome: GateOutcome) -> dict[str, Any]:
    """The ``policy_metadata`` an unforced ``move-task`` puts on the ``for_review`` hop when the gate's run found ``outcome``.

    Built by the gate's own translation (``_mt_translate_gate_verdicts``) with blocking off, so the
    record is the one ``move-task`` writes on a move the gate lets through.
    """
    from specify_cli.cli.commands.agent.tasks_move_task_gates import _mt_translate_gate_verdicts

    failures = (BaselineFailure(test="tests/test_widget.py::test_margin", error="AssertionError", file="tests/test_widget.py:3"),)
    verdict = GateVerdict(
        outcome=outcome,
        scope=ScopeResult.from_override(("tests/test_widget.py",)),
        new_failures=failures if outcome is GateOutcome.NEW_FAILURES else (),
    )
    effect = _mt_translate_gate_verdicts([verdict], block_enabled=False, force=False)
    return {"pre_review_gate": effect.metadata}


def _gate_skipped_by_the_operator() -> dict[str, Any]:
    """The record the escape hatch (``--skip-pre-review-gate`` / ``SPEC_KITTY_SKIP_PRE_REVIEW_GATE``) writes."""
    from specify_cli.cli.commands.agent.tasks_move_task_gates import _mt_emit_skipped_gate

    state = SimpleNamespace(json_output=True, pre_review_gate_metadata=None)
    # The escape hatch reads and writes only these two fields of the move's state (``json_output`` silences its console line).
    _mt_emit_skipped_gate(cast(Any, state), None, "--skip-pre-review-gate")
    assert state.pre_review_gate_metadata is not None
    return {"pre_review_gate": state.pre_review_gate_metadata}


def _with_on_indeterminate(value: str) -> Edit:
    def edit(definition: Path) -> None:
        _pre_review_only(definition)
        _edit_yaml(definition / "guards" / "spec-kitty-pre-review.guard.yaml", lambda data: data.__setitem__("on_indeterminate", value))

    return edit


_PRE_REVIEW_FAILS = "guard 'spec-kitty-pre-review' fail: The pre-review gate found new failures on this move"
_PRE_REVIEW_INDETERMINATE = "guard 'spec-kitty-pre-review' indeterminate"


def test_the_pre_review_guard_refuses_a_move_whose_gate_found_new_failures(tmp_path: Path) -> None:
    """The finding decides, not whether the gate let the move through: the repository has not opted into blocking."""
    from specify_cli.status.emit import TransitionError

    lifecycle = _recorded_lifecycle(tmp_path / "definition", _with_on_indeterminate("pass"))
    feature_dir = tmp_path / "kitty-specs" / "099-pre-review"
    feature_dir.mkdir(parents=True)

    with pytest.raises(TransitionError, match=f"refused by the lifecycle 'work-package': {_PRE_REVIEW_FAILS}"):
        _submit(feature_dir, lifecycle, _gate_found(GateOutcome.NEW_FAILURES))


@pytest.mark.parametrize("on_indeterminate", ["pass", "block"])
def test_the_pre_review_guard_passes_a_move_whose_gate_found_no_new_failures(tmp_path: Path, on_indeterminate: str) -> None:
    lifecycle = _recorded_lifecycle(tmp_path / "definition", _with_on_indeterminate(on_indeterminate))
    feature_dir = tmp_path / "kitty-specs" / "099-pre-review"
    feature_dir.mkdir(parents=True)

    _submit(feature_dir, lifecycle, _gate_found(GateOutcome.NO_NEW_FAILURES))


_NO_FINDING: dict[str, Callable[[], dict[str, Any] | None]] = {
    "operator-skip": _gate_skipped_by_the_operator,
    "no-coverage": lambda: _gate_found(GateOutcome.NO_COVERAGE),
    "undeclared-skip": lambda: _gate_found(GateOutcome.SKIPPED),
    "unverified-baseline": lambda: _gate_found(GateOutcome.UNVERIFIED_BASELINE),
    "source-mismatch": lambda: _gate_found(GateOutcome.SOURCE_MISMATCH),
    "no-gate-ran": lambda: None,
}


@pytest.mark.parametrize("record", list(_NO_FINDING), ids=list(_NO_FINDING))
@pytest.mark.parametrize("on_indeterminate", ["pass", "block"])
def test_a_gate_with_no_finding_is_indeterminate(tmp_path: Path, record: str, on_indeterminate: str) -> None:
    """A skip (the operator's escape hatch included) or no coverage is no finding: ``on_indeterminate`` decides."""
    from specify_cli.status.emit import TransitionError

    lifecycle = _recorded_lifecycle(tmp_path / "definition", _with_on_indeterminate(on_indeterminate))
    feature_dir = tmp_path / "kitty-specs" / "099-pre-review"
    feature_dir.mkdir(parents=True)
    policy_metadata = _NO_FINDING[record]()

    if on_indeterminate == "pass":
        _submit(feature_dir, lifecycle, policy_metadata)
        return
    with pytest.raises(TransitionError, match=_PRE_REVIEW_INDETERMINATE):
        _submit(feature_dir, lifecycle, policy_metadata)


def test_move_task_refuses_a_submission_whose_gate_found_new_failures_with_blocking_off(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The foundation lifecycle, unedited: its ``spec-kitty-pre-review`` refuses what the gate found, whatever the block toggle.

    The repository has not opted into blocking (``review.fail_on_pre_review_regression``), so the
    gate itself lets the move through; the lifecycle's guard refuses it by name, nothing is
    written, and ``--force`` still bridges it. The gate's finding is injected where the gate
    collects its verdicts; the translation, the record and the move are the real ones.
    """
    from specify_cli.cli.commands.agent import tasks_move_task_gates

    repo, feature_dir, _sub = _in_review_mission(tmp_path, in_progress=True)
    failures = (BaselineFailure(test="tests/test_widget.py::test_margin", error="AssertionError", file="tests/test_widget.py:3"),)
    found = GateVerdict(outcome=GateOutcome.NEW_FAILURES, scope=ScopeResult.from_override(("tests/test_widget.py",)), new_failures=failures)
    monkeypatch.setattr(tasks_move_task_gates, "_mt_collect_transition_gate_verdicts", lambda *_args: [found])
    monkeypatch.setattr(tasks, "_validate_ready_for_review", lambda *_args, **_kwargs: (True, []))
    monkeypatch.delenv("SPEC_KITTY_SKIP_PRE_REVIEW_GATE", raising=False)
    monkeypatch.chdir(repo)
    marked = CliRunner().invoke(tasks.app, ["mark-status", "T001", "--wp", "WP01", "--status", "done", "--mission", _PARITY_MISSION_SLUG, "--no-auto-commit"])
    assert marked.exit_code == 0, marked.stdout
    events_before = read_events(feature_dir)

    refused = _move_task_cli(mission_slug=_PARITY_MISSION_SLUG, to="for_review", feedback_file=None, agent="claude")

    assert refused.exit_code != 0
    output = " ".join(refused.stdout.split())
    assert "refused by the lifecycle 'work-package'" in output
    assert "guard 'spec-kitty-pre-review' fail" in output
    assert read_events(feature_dir) == events_before

    forced = CliRunner().invoke(
        tasks.app,
        [
            "move-task",
            "WP01",
            "--to",
            "for_review",
            "--mission",
            _PARITY_MISSION_SLUG,
            "--agent",
            "claude",
            "--no-auto-commit",
            "--force",
            "--note",
            "known flaky widget test",
        ],
    )
    assert forced.exit_code == 0, forced.stdout
    last = read_events(feature_dir)[-1]
    assert (last.from_lane, last.to_lane, last.force) == (Lane.IN_PROGRESS, Lane.FOR_REVIEW, True)


# -- one reading policy: an unreadable record refuses the move by name -----------------


def _alter_record(feature_dir: Path) -> None:
    """Change the recorded lifecycle without an amendment: the record no longer matches its fingerprint."""
    lifecycle_file = next((feature_dir / "mission-type").rglob("work-package.lifecycle.yaml"))
    lifecycle_file.write_text(lifecycle_file.read_text(encoding="utf-8") + "# altered\n", encoding="utf-8")


def _break_record(feature_dir: Path) -> None:
    """Make the recorded definition unparseable."""
    definition_file = next((feature_dir / "mission-type").rglob("*.mission-type.yaml"))
    definition_file.write_text("steps: [\n", encoding="utf-8")


@pytest.mark.parametrize(
    ("damage", "code"),
    [(_alter_record, "MISSION_DEFINITION_ALTERED"), (_break_record, "MISSION_DEFINITION_MALFORMED")],
    ids=["altered", "unreadable"],
)
def test_move_task_refuses_a_record_it_cannot_read_by_name_and_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, damage: Callable[[Path], None], code: str
) -> None:
    repo, feature_dir, sub_artifact_dir = _in_review_mission(tmp_path)
    damage(feature_dir)
    events_before = read_events(feature_dir)
    monkeypatch.chdir(repo)

    refused = _move_task_cli(mission_slug=_PARITY_MISSION_SLUG, to="planned", feedback_file=repo / "feedback.md")

    assert refused.exit_code != 0
    assert code in refused.stdout
    assert "Nothing was written" in refused.stdout
    assert read_events(feature_dir) == events_before
    assert ReviewCycleArtifact.latest(sub_artifact_dir) is None


@pytest.mark.parametrize(
    ("damage", "code"),
    [(_alter_record, "MISSION_DEFINITION_ALTERED"), (_break_record, "MISSION_DEFINITION_MALFORMED")],
    ids=["altered", "unreadable"],
)
def test_the_status_door_refuses_a_record_it_cannot_read_with_the_definition_code(tmp_path: Path, damage: Callable[[Path], None], code: str) -> None:
    """``agent status emit`` and ``agent action implement`` write through this door."""
    from specify_cli.status.emit import TransitionError, emit_status_transition

    _repo, feature_dir, _sub = _in_review_mission(tmp_path)
    damage(feature_dir)
    events_before = read_events(feature_dir)

    with pytest.raises(TransitionError, match=rf"^\[{code}\] Cannot decide the move"):
        emit_status_transition(feature_dir=feature_dir, mission_slug=_PARITY_MISSION_SLUG, wp_id="WP01", to_lane="blocked", actor="claude", reason="waiting")

    assert read_events(feature_dir) == events_before
