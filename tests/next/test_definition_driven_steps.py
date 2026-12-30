"""Steps are chosen and left by what the recorded definition declares (FR-005, SC-001, SC-002; plan D3-D5).

Driven through ``next`` (query and advance) and ``move-task`` against real git
repositories whose Missions record the Open Packs foundation ``software-dev``
(#502, with its work-package lifecycle), the same definition with its steps
renamed ``build`` and ``inspect`` (US2):

* a Work Package's activity is the first step whose declared moves leave its
  standing (D3): implement for a claimable or in-progress package, review for a
  submitted one; the renamed definition gives ``build`` / ``inspect`` for the same
  boards, so no step id selects behaviour;
* a package is handed out only from an entry state the step's verb starts from, so a
  blocked package is not (``agent action implement`` refuses it), and a step whose only
  packages are held answers that it is in progress;
* a step is left only when every package stands in its ``completes_when`` (D4):
  implement is not left while a package is in progress (US1-4), and is left once
  every package is handed off;
* a step-renamed definition's lifecycle is the one ``move-task`` reads: removing
  an edge and the inspect step's move along it refuses that move (SC-001's control);
* what this Core cannot record (Crossroads research-inquiry) is refused by name, and
  a Mission with no Work Packages (a literary one) runs its steps with no board.

A Mission recorded without a lifecycle has no Work Packages: ``test_absence_means_none.py``.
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

from mission_runtime import MissionTopology
from runtime.next.decision import DecisionKind
from runtime.next.mission_definition import FROZEN_DEFINITION_DIRNAME, load_mission_definition
from specify_cli.core.dependency_graph import DependencyReadiness
from specify_cli.status import GuardContext, Lane, StatusEvent, validate_transition
from specify_cli.status.models import ReviewResult
from specify_cli.status.store import read_events
from tests._support.mission_definition import record_mission_type
from tests._support.status_seed import seed_status_event, start_ledger
from tests.lane_test_utils import write_single_lane_manifest
from tests.runtime._next_mission_scaffold import advance_to_step, analysis_is_current, direct_on_main_meta, scaffold_coord_software_dev

pytestmark = [pytest.mark.git_repo]

_FIXTURES = Path(__file__).resolve().parent / "fixtures" / "lifecycles"
_FOUNDATION = _FIXTURES / "foundation"
_SOFTWARE_DEV = "software-dev"
_RENAMED = "renamed-dev"
_LIFECYCLE_FILE = "lifecycles/work-package.lifecycle.yaml"

#: The two step names each definition gives the work of implementing and of reviewing.
_STEP_NAMES = {_SOFTWARE_DEV: ("implement", "review"), _RENAMED: ("build", "inspect")}

Edit = Callable[[Path], None]


def _supply(root: Path, mission_type: str, edit: Edit | None = None) -> Path:
    """A self-contained definition directory: the foundation type with its lifecycle and guards."""
    definition = root / "supply" / mission_type
    shutil.copytree(_FOUNDATION / "missions" / mission_type, definition)
    shutil.copytree(_FOUNDATION / "lifecycles", definition / "lifecycles")
    shutil.copytree(_FOUNDATION / "guards", definition / "guards")
    if edit is not None:
        edit(definition)
    return definition


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


def _seed(feature_dir: Path, mission_slug: str, wp_id: str, lane: Lane) -> None:
    seed_status_event(
        feature_dir,
        StatusEvent(
            event_id=f"seed-{wp_id}-{lane}",
            mission_slug=mission_slug,
            wp_id=wp_id,
            from_lane=Lane.PLANNED,
            to_lane=lane,
            at="2026-01-01T00:00:00+00:00",
            actor="fixture",
            force=True,
            execution_mode="worktree",
            reason="seeded board",
        ),
    )


def _mission(repo: Path, wps: dict[str, Lane], mission_type: str, *, mission_slug: str = "001-definition-driven") -> tuple[Path, str]:
    """A single_branch Mission on ``main`` with a finalized board, recording ``mission_type`` from the lifecycle fixtures."""
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test User")
    (repo / ".kittify").mkdir()
    feature_dir = repo / "kitty-specs" / mission_slug
    tasks_dir = feature_dir / "tasks"
    tasks_dir.mkdir(parents=True)
    (feature_dir / "meta.json").write_text(json.dumps(direct_on_main_meta(mission_type)), encoding="utf-8")
    record_mission_type(feature_dir, mission_type, source=_supply(repo.parent, mission_type))
    (feature_dir / "spec.md").write_text("# Spec\n\n## Functional Requirements\n- FR-001: x\n", encoding="utf-8")
    (feature_dir / "plan.md").write_text("# Plan\n", encoding="utf-8")
    (feature_dir / "tasks.md").write_text("# Tasks\n", encoding="utf-8")
    write_single_lane_manifest(feature_dir, wp_ids=tuple(wps))
    for wp_id, lane in wps.items():
        (tasks_dir / f"{wp_id}.md").write_text(
            f"---\nwork_package_id: {wp_id}\ndependencies: []\ntitle: {wp_id}\nrequirement_refs: [FR-001]\n---\n# {wp_id}\n",
            encoding="utf-8",
        )
        _seed(feature_dir, mission_slug, wp_id, lane)
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "seed a finalized board")
    return feature_dir, mission_slug


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    return repo


def _query(repo: Path, mission_slug: str) -> Any:
    from runtime.next.runtime_bridge import query_current_state

    return query_current_state("ivan", mission_slug, repo)


def _advance(repo: Path, mission_slug: str) -> Any:
    from runtime.next.decision import decide_next

    return decide_next("ivan", mission_slug, "success", repo, analysis_currency=analysis_is_current)


# ---------------------------------------------------------------------------
# D3: a Work Package's activity is the step whose declared moves leave its standing
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("mission_type", [_SOFTWARE_DEV, _RENAMED])
@pytest.mark.parametrize(
    ("lane", "activity"),
    [(Lane.PLANNED, 0), (Lane.IN_PROGRESS, 0), (Lane.FOR_REVIEW, 1), (Lane.IN_REVIEW, 1)],
    ids=["planned", "in_progress", "for_review", "in_review"],
)
def test_the_board_names_the_step_whose_moves_leave_the_standing(tmp_path: Path, mission_type: str, lane: Lane, activity: int) -> None:
    repo = _repo(tmp_path)
    _feature_dir, mission_slug = _mission(repo, {"WP01": lane}, mission_type)
    advance_to_step(repo, mission_slug, mission_type, _STEP_NAMES[mission_type][0])

    decision = _query(repo, mission_slug)

    assert decision.kind == DecisionKind.query
    assert decision.mission_state == _STEP_NAMES[mission_type][0]
    assert decision.preview_step == _STEP_NAMES[mission_type][activity]


def test_a_finalized_board_is_known_by_its_record_not_by_a_planning_file(tmp_path: Path) -> None:
    """A Mission whose planning wrote no ``tasks.md`` is handed its work package like any other."""
    repo = _repo(tmp_path)
    feature_dir, mission_slug = _mission(repo, {"WP01": Lane.PLANNED}, _RENAMED)
    advance_to_step(repo, mission_slug, _RENAMED, _STEP_NAMES[_RENAMED][0])
    (feature_dir / "tasks.md").unlink()

    decision = _query(repo, mission_slug)

    assert decision.preview_step == _STEP_NAMES[_RENAMED][0]
    assert decision.wp_id == "WP01"


@pytest.mark.parametrize("mission_type", [_SOFTWARE_DEV, _RENAMED])
def test_a_board_every_step_has_completed_hands_out_nothing(tmp_path: Path, mission_type: str) -> None:
    """``approved`` is a source of the review step's rework moves, but review's ``completes_when`` holds for it,
    so the run leaves the review step for acceptance."""
    inspect = _STEP_NAMES[mission_type][1]
    repo = _repo(tmp_path)
    _feature_dir, mission_slug = _mission(repo, {"WP01": Lane.APPROVED, "WP02": Lane.DONE}, mission_type)
    advance_to_step(repo, mission_slug, mission_type, inspect)

    assert _query(repo, mission_slug).preview_step is None
    assert _advance(repo, mission_slug).mission_state == "accept"


@pytest.mark.parametrize("mission_type", [_SOFTWARE_DEV, _RENAMED], ids=["software-dev", "renamed-dev"])
def test_a_blocked_work_package_is_not_handed_out(tmp_path: Path, mission_type: str) -> None:
    """The implementation step declares ``blocked -> in_progress``, but its verb (``agent action implement``)
    starts a package only from the initial state and refuses a blocked one, so ``next`` neither names the
    step for a blocked board nor hands the package out: the answer says the step is in progress."""
    build = _STEP_NAMES[mission_type][0]
    repo = _repo(tmp_path)
    _feature_dir, mission_slug = _mission(repo, {"WP01": Lane.BLOCKED}, mission_type)

    advance_to_step(repo, mission_slug, mission_type, build)
    board = _query(repo, mission_slug)
    advanced = _advance(repo, mission_slug)

    assert (board.mission_state, board.preview_step, board.reason) == (build, None, "no actionable wp")
    assert advanced.kind == DecisionKind.blocked
    assert advanced.wp_id is None
    assert advanced.reason == f"No actionable work package (no actionable wp). Inspect the board: `spec-kitty agent tasks status --mission {mission_slug}`."


@pytest.mark.parametrize("mission_type", [_SOFTWARE_DEV, _RENAMED], ids=["software-dev", "renamed-dev"])
def test_a_package_held_in_review_is_reported_in_progress(tmp_path: Path, mission_type: str) -> None:
    """A package the review step's own move took to ``in_review`` is held by its reviewer: the advancing
    loop says the step is in progress, never that a lost race hid the package."""
    inspect = _STEP_NAMES[mission_type][1]
    repo = _repo(tmp_path)
    _feature_dir, mission_slug = _mission(repo, {"WP01": Lane.IN_REVIEW}, mission_type)
    advance_to_step(repo, mission_slug, mission_type, inspect)

    decision = _advance(repo, mission_slug)

    assert decision.kind == DecisionKind.blocked
    assert decision.reason == f"No actionable work package ({inspect} in progress). Inspect the board: `spec-kitty agent tasks status --mission {mission_slug}`."


def test_the_coordination_topology_reads_the_board_from_its_lifecycle(tmp_path: Path) -> None:
    """lanes_with_coord: the board lives on the coordination surface, the definition on PRIMARY."""
    repo = _repo(tmp_path)
    mission_slug = "lwc-definition-driven"
    feature_dir, _coord = scaffold_coord_software_dev(repo, mission_slug, MissionTopology.LANES_WITH_COORD, wps={"WP01": "for_review"})
    shutil.rmtree(feature_dir / FROZEN_DEFINITION_DIRNAME)
    record_mission_type(feature_dir, _RENAMED, source=_supply(tmp_path, _RENAMED))
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "record the renamed definition")

    advance_to_step(repo, mission_slug, _RENAMED, "build")

    decision = _query(repo, mission_slug)

    assert (decision.mission_state, decision.preview_step) == ("build", "inspect")


# ---------------------------------------------------------------------------
# D4 through the advancing loop: a step is left only when its completes_when holds
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("mission_type", [_SOFTWARE_DEV, _RENAMED])
def test_implementation_is_not_left_while_a_work_package_is_in_progress(tmp_path: Path, mission_type: str) -> None:
    """US1-4: WP02 is in progress, so the implementation step's completes_when does not hold."""
    build, inspect = _STEP_NAMES[mission_type]
    repo = _repo(tmp_path)
    _feature_dir, mission_slug = _mission(repo, {"WP01": Lane.FOR_REVIEW, "WP02": Lane.IN_PROGRESS}, mission_type)
    advance_to_step(repo, mission_slug, mission_type, build)

    decision = _advance(repo, mission_slug)

    assert decision.step_id == build
    assert decision.mission_state == build
    assert decision.action != inspect


@pytest.mark.parametrize("mission_type", [_SOFTWARE_DEV, _RENAMED])
def test_implementation_is_left_once_every_work_package_is_handed_off(tmp_path: Path, mission_type: str) -> None:
    build, inspect = _STEP_NAMES[mission_type]
    repo = _repo(tmp_path)
    _feature_dir, mission_slug = _mission(repo, {"WP01": Lane.FOR_REVIEW, "WP02": Lane.IN_REVIEW}, mission_type)
    advance_to_step(repo, mission_slug, mission_type, build)

    decision = _advance(repo, mission_slug)

    assert decision.kind == DecisionKind.step
    assert (decision.step_id, decision.action, decision.wp_id) == (inspect, inspect, "WP01")


@pytest.mark.parametrize("mission_type", [_SOFTWARE_DEV, _RENAMED])
def test_a_work_package_prompt_is_the_authored_step_with_its_declared_moves(tmp_path: Path, mission_type: str) -> None:
    """D5: the step's authored prompt plus Core's generic lines, whatever the step is called."""
    build, inspect = _STEP_NAMES[mission_type]
    repo = _repo(tmp_path)
    _feature_dir, mission_slug = _mission(repo, {"WP01": Lane.FOR_REVIEW}, mission_type)
    advance_to_step(repo, mission_slug, mission_type, build)

    decision = _advance(repo, mission_slug)

    assert (decision.action, decision.wp_id) == (inspect, "WP01")
    prompt = Path(decision.prompt_file).read_text(encoding="utf-8")
    assert f"{inspect.upper()}: WP01" in prompt
    assert f"({inspect})" in prompt  # the authored step, rendered from the recorded definition
    assert "WP01 stands in for_review" in prompt
    # The start of review goes through the step's verb, which claims the review and checks origin freshness.
    assert f"spec-kitty agent action review WP01 --agent ivan --mission {mission_slug}" in prompt
    assert "move-task WP01 --to in_review" not in prompt
    assert "REVIEW RANGE (WP01):" in prompt  # the range Core computes for every review-verb step (#7403)
    assert "APPROVE:" not in prompt  # Core's own review text is the definition's to carry


@pytest.mark.parametrize("mission_type", [_SOFTWARE_DEV, _RENAMED])
def test_the_review_verdicts_are_printed_runnable(tmp_path: Path, mission_type: str) -> None:
    """Every printed move out of ``in_review`` carries what Core's own checks need: a rework or reset
    names its feedback file (D2), an approval does not."""
    from runtime.next.prompt_builder import build_prompt

    inspect = _STEP_NAMES[mission_type][1]
    repo = _repo(tmp_path)
    feature_dir, mission_slug = _mission(repo, {"WP01": Lane.IN_REVIEW}, mission_type)

    prompt, path = build_prompt(inspect, feature_dir, mission_slug, "WP01", "ivan", repo, mission_type)
    path.unlink()

    assert "WP01 stands in in_review" in prompt
    assert f"spec-kitty agent tasks move-task WP01 --to approved --mission {mission_slug}" in prompt
    assert f"spec-kitty agent tasks move-task WP01 --to done --mission {mission_slug}" in prompt
    for rework in ("in_progress", "planned"):
        assert f"spec-kitty agent tasks move-task WP01 --to {rework} --review-feedback-file <feedback-file> --mission {mission_slug}" in prompt


# ---------------------------------------------------------------------------
# SC-001's control through move-task: the renamed definition's lifecycle is read
# ---------------------------------------------------------------------------


def _without_in_review_to_planned(definition: Path) -> None:
    """Remove the edge ``in_review -> planned`` and the inspect step's move along it."""
    lifecycle = definition / _LIFECYCLE_FILE
    data = yaml.safe_load(lifecycle.read_text(encoding="utf-8"))
    data["transitions"] = [item for item in data["transitions"] if not (item["from"] == "in_review" and item["to"] == "planned")]
    lifecycle.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    path = definition / f"{_RENAMED}.mission-type.yaml"
    type_data = yaml.safe_load(path.read_text(encoding="utf-8"))
    inspect = next(step for step in type_data["steps"] if step["id"] == "inspect")
    inspect["work_package_moves"] = [move for move in inspect["work_package_moves"] if move["transition"] != {"from": "in_review", "to": "planned"}]
    path.write_text(yaml.safe_dump(type_data, sort_keys=False), encoding="utf-8")


@pytest.mark.parametrize("removed", [False, True], ids=["declared", "removed"])
def test_move_task_decides_from_the_renamed_definitions_lifecycle(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, removed: bool) -> None:
    from tests.specify_cli.cli.commands.agent.test_tasks_move_task_cli_4899 import (
        _FEEDBACK_BODY,
        _PARITY_MISSION_SLUG,
        _build_in_review_repo,
        _move_task_cli,
    )

    repo, feature_dir, _sub = _build_in_review_repo(tmp_path)
    shutil.rmtree(feature_dir / FROZEN_DEFINITION_DIRNAME, ignore_errors=True)  # the fixture's own record
    record_mission_type(feature_dir, _RENAMED, source=_supply(tmp_path, _RENAMED, _without_in_review_to_planned if removed else None))
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "record the renamed definition")
    (repo / "feedback.md").write_text(_FEEDBACK_BODY, encoding="utf-8")
    events_before = read_events(feature_dir)
    monkeypatch.chdir(repo)

    result = _move_task_cli(mission_slug=_PARITY_MISSION_SLUG, to="planned", feedback_file=repo / "feedback.md")

    if not removed:
        assert result.exit_code == 0, result.stdout
        assert read_events(feature_dir)[-1].to_lane == Lane.PLANNED
        return
    assert result.exit_code != 0
    assert "in_review -> planned is not an edge of this Mission's lifecycle 'work-package'" in result.stdout
    assert read_events(feature_dir) == events_before


def test_move_task_names_the_mission_s_own_states_when_it_declares_no_such_state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.specify_cli.cli.commands.agent.test_tasks_move_task_cli_4899 import _PARITY_MISSION_SLUG, _build_in_review_repo, _move_task_cli

    repo, feature_dir, _sub = _build_in_review_repo(tmp_path)
    events_before = read_events(feature_dir)
    monkeypatch.chdir(repo)

    result = _move_task_cli(mission_slug=_PARITY_MISSION_SLUG, to="lit", feedback_file=None)

    assert result.exit_code != 0
    assert "Invalid lane 'lit'. Expected one of planned, claimed, in_progress, for_review, in_review, approved, blocked, done, canceled." in result.stdout
    assert read_events(feature_dir) == events_before


# ---------------------------------------------------------------------------
# ``agent action`` performs a step the definition names (#8712)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("mission_type", [_SOFTWARE_DEV, _RENAMED])
@pytest.mark.parametrize(("verb", "standing"), [("implement", Lane.PLANNED), ("review", Lane.FOR_REVIEW)])
def test_a_verb_asks_the_provider_about_the_step_it_performs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mission_type: str, verb: str, standing: Lane) -> None:
    """A provider knows the Mission Type's steps; asked about ``implement`` it refused a type whose step is ``build``."""
    from specify_cli.cli.commands.agent.workflow_executor import refuse_without_governance
    from specify_cli.core import governance_provider

    asked: list[str | None] = []

    def _answer(_root: Path, *, mission_type: str | None, action: str | None, operation: str) -> Any:
        asked.append(action)
        return governance_provider.NotEstablished()

    monkeypatch.setattr(governance_provider, "preflight", _answer)
    repo = _repo(tmp_path)
    _feature_dir, mission_slug = _mission(repo, {"WP01": standing}, mission_type)
    performed = dict(zip(("implement", "review"), _STEP_NAMES[mission_type], strict=True))[verb]

    assert refuse_without_governance(repo, mission_slug, action=verb, wp_id="WP01") == performed
    assert asked == [performed]


def test_the_printed_verdicts_go_where_the_judging_steps_moves_do(tmp_path: Path) -> None:
    """``agent action review`` closes with the moves the step declares; one it does not declare is not offered."""
    from specify_cli.cli.commands.agent.workflow_executor import render_review_completion_commands

    repo = _repo(tmp_path)
    feature_dir, mission_slug = _mission(repo, {"WP01": Lane.IN_REVIEW}, _RENAMED)
    shutil.rmtree(feature_dir / FROZEN_DEFINITION_DIRNAME)
    record_mission_type(feature_dir, _RENAMED, source=_supply(tmp_path / "without", _RENAMED, _without_in_review_to_planned))

    approve, send_back = render_review_completion_commands(
        main_repo_root=repo,
        normalized_wp_id="WP01",
        mission_slug=mission_slug,
        review_feedback_path=Path("feedback.md"),
        reviewer_identity="ivan",
        approve_note="Reviewed",
    )

    assert "move-task WP01 --to approved " in approve
    assert "move-task WP01 --to in_progress --review-feedback-file feedback.md " in send_back


# ---------------------------------------------------------------------------
# The foundation lifecycle decides every move along its edges on their evidence
# ---------------------------------------------------------------------------


#: The verdict the write path supplies for a work package that depends on nothing.
_READY = DependencyReadiness(wp_id="WP01", dependencies=(), unsatisfied=())


def _complete_context(source: str, target: str) -> GuardContext:
    """Everything a move can ask for, with an approving verdict where the move approves."""
    verdict = "approved" if target in ("approved", "done") else "changes_requested"
    review = ReviewResult(reviewer="rita", verdict=verdict, reference="review-cycle://WP01/1")
    approval = SimpleNamespace(review=SimpleNamespace(reviewer="rita", verdict="approved", reference="review-cycle://WP01/1"))
    return GuardContext(
        actor="ivan",
        workspace_context="lane-a",
        subtasks_complete=True,
        implementation_evidence_present=True,
        reason="the move's reason",
        review_ref="review-cycle://WP01/1",
        review_result=review if source == "in_review" or target in ("approved", "done") else None,
        evidence=approval if target in ("approved", "done") and source != "in_review" else None,
    )


def test_the_foundation_lifecycle_accepts_every_move_along_its_edges_given_their_evidence(tmp_path: Path) -> None:
    foundation = load_mission_definition(_supply(tmp_path, _SOFTWARE_DEV)).lifecycle
    assert foundation is not None

    for source, target in foundation.edges:
        context = _complete_context(source, target)
        assert validate_transition(source, target, context, lifecycle=foundation, readiness=_READY) == (True, None), (source, target)


@pytest.mark.parametrize(
    ("source", "target", "missing"),
    [
        ("planned", "claimed", {"readiness": ("WP00",)}),
        ("claimed", "in_progress", {"readiness": ("WP00",)}),
        ("in_progress", "for_review", {"subtasks_complete": False}),
        ("in_review", "approved", {"review_result": None}),
        ("approved", "planned", {"review_ref": None}),
    ],
    ids=["claim-unready", "start-unready", "submit-incomplete", "approve-unreviewed", "reopen-unreferenced"],
)
def test_the_foundation_refuses_a_move_without_its_evidence(tmp_path: Path, source: str, target: str, missing: dict[str, object]) -> None:
    import dataclasses

    missing = dict(missing)

    foundation = load_mission_definition(_supply(tmp_path, _SOFTWARE_DEV)).lifecycle
    assert foundation is not None
    unready = cast("tuple[str, ...]", missing.pop("readiness", ()))
    context = dataclasses.replace(_complete_context(source, target), **missing)
    readiness = DependencyReadiness(wp_id="WP01", dependencies=("WP00",), unsatisfied=unready)

    assert validate_transition(source, target, context, lifecycle=foundation, readiness=readiness)[0] is False


# ---------------------------------------------------------------------------
# A lifecycle with states of its own, and a Mission with no Work Packages
# ---------------------------------------------------------------------------


def test_the_crossroads_research_inquiry_lifecycle_is_read_as_declared(tmp_path: Path) -> None:
    pack = _FIXTURES / "research-inquiry"
    definition = tmp_path / "architectural-research"
    shutil.copytree(pack / "missions" / "architectural-research", definition)
    shutil.copytree(pack / "lifecycles", definition / "lifecycles")
    shutil.copytree(pack / "guards", definition / "guards")

    lifecycle = load_mission_definition(definition).lifecycle

    assert lifecycle is not None and lifecycle.initial == "proposed"
    assert lifecycle.terminal_states == {"accepted", "rejected"}


def _literary_definition(root: Path) -> Path:
    """A Mission Type with no Work Packages: two writing steps, no lifecycle, no moves."""
    definition = root / "literary"
    (definition / "steps").mkdir(parents=True)
    steps = []
    for step_id in ("draft", "edit"):
        (definition / "steps" / f"{step_id}.prompt.md").write_text(f"{step_id.title()} the piece.\n", encoding="utf-8")
        steps.append({"id": step_id, "title": step_id.title(), "description": f"{step_id} it", "prompt_path": f"steps/{step_id}.prompt.md"})
    data = {"schema_version": "1.0", "id": "literary", "title": "Literary", "description": "Write a piece", "steps": steps}
    (definition / "literary.mission-type.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return definition


def test_a_mission_with_no_work_packages_runs_its_steps_with_no_board(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test User")
    (repo / ".kittify").mkdir()
    mission_slug = "002-literary"
    feature_dir = repo / "kitty-specs" / mission_slug
    feature_dir.mkdir(parents=True)
    (feature_dir / "meta.json").write_text(json.dumps(direct_on_main_meta("literary")), encoding="utf-8")
    record_mission_type(feature_dir, "literary", source=_literary_definition(tmp_path))
    start_ledger(feature_dir)
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "seed a literary mission")

    first = _advance(repo, mission_slug)
    second = _advance(repo, mission_slug)

    assert (first.kind, first.step_id, first.wp_id) == (DecisionKind.step, "draft", None)
    assert (second.kind, second.step_id, second.wp_id) == (DecisionKind.step, "edit", None)
