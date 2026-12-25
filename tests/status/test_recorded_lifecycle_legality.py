"""A Work Package's moves are the recorded lifecycle's edges whose guards pass (FR-003, SC-001).

Driven through the real ``agent tasks move-task`` CLI against a real git repository
(the #4899 harness: one WP driven event by event into ``in_review``), with the
Mission's definition recorded the way ``agent mission create`` records it:

* the Open Packs foundation software-dev (#502), whose lifecycle declares every
  incumbent move, accepts the review loop's moves (the positive control);
* the same definition with the edge ``in_review -> planned`` and the review step's
  move along it removed refuses that move by name and writes nothing (SC-001's
  control: the lifecycle is actually read);
* an edge the lifecycle declares but Events 12 cannot record unforced (``blocked ->
  planned``) is accepted at supply and refused at the move, by name, with nothing written
  (spec C-005 at the move, Operator ruling 25 Dec 2026);
* a guard the record adds to an edge refuses a move that edge otherwise allows
  (``in_progress -> blocked``, which the foundation leaves unguarded, guarded by
  ``implementation-ready``; the same move passes without the added guard).

A rollback the CLI forces for the wire contract (``in_review -> planned``) is not
used for the guard case: force bypasses guards, as it always has.

A Mission recorded without a lifecycle keeps Core's incumbent machine; its ratchets
are ``tests/status/test_transitions.py`` and ``tests/specify_cli/status/test_wp_state.py``.
"""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml

from runtime.next.lifecycle_definition import RecordedLifecycle
from runtime.next.mission_definition import load_mission_definition
from specify_cli.review.artifacts import ReviewCycleArtifact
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


def test_the_pipeline_refuses_a_removed_edge_and_force_still_bridges_it(tmp_path: Path) -> None:
    """Doors other than ``move-task`` (``agent status emit``, ``orchestrator-api``) meet the same decision."""
    lifecycle = _recorded_lifecycle(tmp_path, _without_in_review_to_planned)
    review = ReviewResult(reviewer="rita", verdict="changes_requested", reference="review-cycle://WP01/1")

    ok, error = validate_transition("in_review", "planned", GuardContext(actor="rita", review_result=review), lifecycle=lifecycle)
    assert not ok
    assert error == "Illegal transition: in_review -> planned is not an edge of the lifecycle 'work-package'"

    assert validate_transition("in_review", "planned", GuardContext(actor="op", reason="reopen", force=True), lifecycle=lifecycle) == (True, None)
    assert validate_transition("in_review", "planned", GuardContext(actor="op", force=True), lifecycle=lifecycle)[0] is False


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
    assert forced_rewind[0] is False
    assert "requires review_ref" in (forced_rewind[1] or "")
    assert validate_transition("planned", "genesis", GuardContext(actor="op", reason="x", force=True), lifecycle=lifecycle)[0] is False


# -- the pre-review gate's verdict reaches ``spec-kitty-pre-review`` ------------------


def _pre_review_only_and_blocking(definition: Path) -> None:
    """``in_progress -> for_review`` guarded by ``spec-kitty-pre-review`` alone, blocking when it has no verdict."""

    def only_pre_review(data: dict[str, Any]) -> None:
        for item in data["transitions"]:
            if item["from"] == "in_progress" and item["to"] == "for_review":
                item["guard"] = [{"ref": "spec-kitty-pre-review"}]

    def block_on_indeterminate(data: dict[str, Any]) -> None:
        data["on_indeterminate"] = "block"

    _edit_yaml(definition / _LIFECYCLE_FILE, only_pre_review)
    _edit_yaml(definition / "guards" / "spec-kitty-pre-review.guard.yaml", block_on_indeterminate)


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


def _gate_record(outcome: str, *, blocked: bool = False) -> dict[str, Any]:
    """The ``pre_review_gate`` record ``move-task`` puts on the ``for_review`` hop (the gate's own shape)."""
    return {"pre_review_gate": {"outcome": outcome, "blocked": blocked, "block_enabled": blocked, "force_bypassed": False}}


@pytest.mark.parametrize("outcome", ["no_new_failures", "no_coverage"])
def test_the_pre_review_guard_passes_a_move_the_gate_let_through(tmp_path: Path, outcome: str) -> None:
    lifecycle = _recorded_lifecycle(tmp_path / "definition", _pre_review_only_and_blocking)
    feature_dir = tmp_path / "kitty-specs" / "099-pre-review"
    feature_dir.mkdir(parents=True)

    _submit(feature_dir, lifecycle, _gate_record(outcome))


@pytest.mark.parametrize(
    ("record", "finding"),
    [
        (None, "guard 'spec-kitty-pre-review' indeterminate"),
        (_gate_record("skipped"), "guard 'spec-kitty-pre-review' indeterminate"),
        (_gate_record("new_failures", blocked=True), "guard 'spec-kitty-pre-review' fail"),
    ],
    ids=["no-gate-ran", "gate-skipped", "gate-stopped-it"],
)
def test_the_pre_review_guard_refuses_without_a_passing_verdict(tmp_path: Path, record: dict[str, Any] | None, finding: str) -> None:
    from specify_cli.status.emit import TransitionError

    lifecycle = _recorded_lifecycle(tmp_path / "definition", _pre_review_only_and_blocking)
    feature_dir = tmp_path / "kitty-specs" / "099-pre-review"
    feature_dir.mkdir(parents=True)

    with pytest.raises(TransitionError, match=finding):
        _submit(feature_dir, lifecycle, record)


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
