"""Steps are chosen and left by what the recorded definition declares (FR-005, SC-001, SC-002; plan D3-D5).

Driven through ``next`` (query and advance) and ``move-task`` against real git
repositories whose Missions record the Open Packs foundation ``software-dev``
(#502, with its work-package lifecycle), the same definition with its steps
renamed ``build`` and ``inspect`` (US2), and Missions recorded without a lifecycle:

* a Work Package's activity is the first step whose declared moves leave its
  standing (D3): implement for a claimable or in-progress package, review for a
  submitted one; the renamed definition gives ``build`` / ``inspect`` for the same
  boards, so no step id selects behaviour;
* a package is handed out only from an entry state the step's verb starts from, so a
  blocked package is not (``agent action implement`` refuses it), and a step whose only
  packages are held answers that it is in progress, as the incumbent does;
* a step is left only when every package stands in its ``completes_when`` (D4):
  implement is not left while a package is in progress (US1-4), and is left once
  every package is handed off;
* a step-renamed definition's lifecycle is the one ``move-task`` reads: removing
  an edge and the inspect step's move along it refuses that move (SC-001's control);
* the foundation lifecycle accepts every move Core's incumbent machine accepts, and
  refuses the incumbent's refusals (the edge sets are equal, the guards agree);
* what this Core cannot record (Crossroads research-inquiry) is refused by name, and
  a Mission with no Work Packages (a literary one) runs its steps with no board.

Missions recorded without a lifecycle keep the incumbent reading; their ratchets are
``test_finalized_task_routing.py``, ``test_next_dependency_wedge_5669.py``,
``tests/runtime/next/test_advance_guard_*.py`` and
``test_runtime_bridge_cancel_provenance.py``.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import yaml

from mission_runtime import MissionTopology
from runtime.next.decision import DecisionKind
from runtime.next.lifecycle_definition import LifecycleNotRecordableError, _incumbent_lifecycle
from runtime.next.mission_definition import FROZEN_DEFINITION_DIRNAME, load_mission_definition
from specify_cli.status import GuardContext, Lane, StatusEvent, validate_transition
from specify_cli.status.models import ReviewResult
from specify_cli.status.store import read_events
from tests._support.mission_definition import record_mission_type, record_without_lifecycle
from tests._support.status_seed import seed_status_event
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


def _mission(repo: Path, wps: dict[str, Lane], mission_type: str | None, *, mission_slug: str = "001-definition-driven") -> tuple[Path, str]:
    """A single_branch Mission on ``main`` with a finalized board, recording ``mission_type`` from the
    lifecycle fixtures (``None``: the pinned definition with its lifecycle removed, as recorded before Core read lifecycles)."""
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test User")
    (repo / ".kittify").mkdir()
    feature_dir = repo / "kitty-specs" / mission_slug
    tasks_dir = feature_dir / "tasks"
    tasks_dir.mkdir(parents=True)
    (feature_dir / "meta.json").write_text(json.dumps(direct_on_main_meta(mission_type or _SOFTWARE_DEV)), encoding="utf-8")
    if mission_type is None:
        record_without_lifecycle(feature_dir)
    else:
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

    return query_current_state("ivan", mission_slug, repo, analysis_currency=analysis_is_current)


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
    _mission(repo, {"WP01": lane}, mission_type)

    decision = _query(repo, "001-definition-driven")

    assert decision.kind == DecisionKind.query
    assert decision.mission_state == _STEP_NAMES[mission_type][activity]
    assert decision.preview_step == _STEP_NAMES[mission_type][activity]


@pytest.mark.parametrize("mission_type", [_SOFTWARE_DEV, _RENAMED])
def test_a_board_every_step_has_completed_goes_to_acceptance(tmp_path: Path, mission_type: str) -> None:
    """``approved`` is a source of the review step's rework moves, but review's ``completes_when`` holds for it."""
    repo = _repo(tmp_path)
    _mission(repo, {"WP01": Lane.APPROVED, "WP02": Lane.DONE}, mission_type)

    decision = _query(repo, "001-definition-driven")

    assert decision.mission_state == "accept"


@pytest.mark.parametrize("mission_type", [_SOFTWARE_DEV, _RENAMED, None], ids=["software-dev", "renamed-dev", "no-lifecycle"])
def test_a_blocked_work_package_is_not_handed_out(tmp_path: Path, mission_type: str | None) -> None:
    """The implementation step declares ``blocked -> in_progress``, but its verb (``agent action implement``)
    starts a package only from the initial state and refuses a blocked one, so ``next`` neither names the
    step for a blocked board nor hands the package out: the answer is the incumbent's, word for word."""
    build = _STEP_NAMES[mission_type or _SOFTWARE_DEV][0]
    repo = _repo(tmp_path)
    _feature_dir, mission_slug = _mission(repo, {"WP01": Lane.BLOCKED}, mission_type)

    board = _query(repo, mission_slug)
    advance_to_step(repo, mission_slug, mission_type or _SOFTWARE_DEV, build)
    advanced = _advance(repo, mission_slug)

    assert (board.mission_state, board.reason) == ("blocked", "no actionable wp")
    assert advanced.kind == DecisionKind.blocked
    assert advanced.wp_id is None
    assert advanced.reason == f"No actionable work package (no actionable wp). Inspect the board: `spec-kitty agent tasks status --mission {mission_slug}`."


@pytest.mark.parametrize("mission_type", [_SOFTWARE_DEV, _RENAMED, None], ids=["software-dev", "renamed-dev", "no-lifecycle"])
def test_a_package_held_in_review_is_reported_in_progress(tmp_path: Path, mission_type: str | None) -> None:
    """A package the review step's own move took to ``in_review`` is held by its reviewer: the advancing
    loop says the step is in progress, as the incumbent does, never that a lost race hid the package."""
    inspect = _STEP_NAMES[mission_type or _SOFTWARE_DEV][1]
    repo = _repo(tmp_path)
    _feature_dir, mission_slug = _mission(repo, {"WP01": Lane.IN_REVIEW}, mission_type)
    advance_to_step(repo, mission_slug, mission_type or _SOFTWARE_DEV, inspect)

    decision = _advance(repo, mission_slug)

    assert decision.kind == DecisionKind.blocked
    assert decision.reason == f"No actionable work package ({inspect} in progress). Inspect the board: `spec-kitty agent tasks status --mission {mission_slug}`."


def test_a_mission_recorded_without_a_lifecycle_keeps_the_incumbent_board(tmp_path: Path) -> None:
    """NFR-002: the legacy reading holds an in-review package as the incumbent did (the positive control of the
    recorded rows above, where the review step declares moves out of in_review)."""
    repo = _repo(tmp_path)
    _mission(repo, {"WP01": Lane.IN_REVIEW}, None)

    decision = _query(repo, "001-definition-driven")

    assert decision.mission_state == "blocked"
    assert decision.reason == "review in progress"


def test_the_coordination_topology_reads_the_board_from_its_lifecycle(tmp_path: Path) -> None:
    """lanes_with_coord: the board lives on the coordination surface, the definition on PRIMARY."""
    repo = _repo(tmp_path)
    mission_slug = "lwc-definition-driven"
    feature_dir, _coord = scaffold_coord_software_dev(repo, mission_slug, MissionTopology.LANES_WITH_COORD, wps={"WP01": "for_review"})
    shutil.rmtree(feature_dir / FROZEN_DEFINITION_DIRNAME)
    record_mission_type(feature_dir, _RENAMED, source=_supply(tmp_path, _RENAMED))
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "record the renamed definition")

    decision = _query(repo, mission_slug)

    assert decision.mission_state == "inspect"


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


def test_the_incumbent_implement_is_not_left_while_a_package_is_in_review(tmp_path: Path) -> None:
    """C-004's difference, by its positive control: the incumbent reading keeps implement while a
    package is in review; the foundation's authored ``completes_when`` (above) does not."""
    repo = _repo(tmp_path)
    _feature_dir, mission_slug = _mission(repo, {"WP01": Lane.FOR_REVIEW, "WP02": Lane.IN_REVIEW}, None)
    advance_to_step(repo, mission_slug, _SOFTWARE_DEV, "implement")

    decision = _advance(repo, mission_slug)

    assert decision.step_id == "implement"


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


# ---------------------------------------------------------------------------
# The foundation lifecycle accepts every move the incumbent machine accepts
# ---------------------------------------------------------------------------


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
        dependency_ready=True,
    )


def test_the_foundation_lifecycle_accepts_every_move_the_incumbent_machine_accepts(tmp_path: Path) -> None:
    foundation = load_mission_definition(_supply(tmp_path, _SOFTWARE_DEV)).lifecycle
    incumbent = _incumbent_lifecycle()
    assert foundation is not None
    assert set(foundation.edges) == set(incumbent.edges)

    for source, target in incumbent.edges:
        context = _complete_context(source, target)
        assert validate_transition(source, target, context, lifecycle=incumbent) == (True, None), (source, target)
        assert validate_transition(source, target, context, lifecycle=foundation) == (True, None), (source, target)


@pytest.mark.parametrize(
    ("source", "target", "missing"),
    [
        ("planned", "claimed", {"dependency_ready": False}),
        ("claimed", "in_progress", {"dependency_ready": False}),
        ("in_progress", "for_review", {"subtasks_complete": False}),
        ("in_review", "approved", {"review_result": None}),
        ("approved", "planned", {"review_ref": None}),
    ],
    ids=["claim-unready", "start-unready", "submit-incomplete", "approve-unreviewed", "reopen-unreferenced"],
)
def test_the_foundation_refuses_what_the_incumbent_refuses(tmp_path: Path, source: str, target: str, missing: dict[str, object]) -> None:
    import dataclasses

    from specify_cli.core.dependency_graph import DependencyReadiness

    foundation = load_mission_definition(_supply(tmp_path, _SOFTWARE_DEV)).lifecycle
    assert foundation is not None
    context = dataclasses.replace(_complete_context(source, target), **missing)
    # The shell gives the incumbent machine its dependency verdict on the context and the
    # recorded lifecycle's ``dependency-ready`` guard the same verdict as ``readiness``.
    readiness = DependencyReadiness(wp_id="WP01", dependencies=("WP00",), unsatisfied=("WP00",)) if missing.get("dependency_ready") is False else None

    assert validate_transition(source, target, context, lifecycle=_incumbent_lifecycle())[0] is False
    assert validate_transition(source, target, context, lifecycle=foundation, readiness=readiness)[0] is False


# ---------------------------------------------------------------------------
# What this Core cannot record, and a Mission with no Work Packages
# ---------------------------------------------------------------------------


def test_the_crossroads_research_inquiry_lifecycle_is_refused_by_name(tmp_path: Path) -> None:
    pack = _FIXTURES / "research-inquiry"
    definition = tmp_path / "architectural-research"
    shutil.copytree(pack / "missions" / "architectural-research", definition)
    shutil.copytree(pack / "lifecycles", definition / "lifecycles")
    shutil.copytree(pack / "guards", definition / "guards")

    with pytest.raises(LifecycleNotRecordableError) as refused:
        load_mission_definition(definition)

    assert refused.value.error_code == "LIFECYCLE_NOT_RECORDABLE"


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
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "seed a literary mission")

    first = _advance(repo, mission_slug)
    second = _advance(repo, mission_slug)

    assert (first.kind, first.step_id, first.wp_id) == (DecisionKind.step, "draft", None)
    assert (second.kind, second.step_id, second.wp_id) == (DecisionKind.step, "edit", None)
