"""The run holds the Mission's position; the board only hands out work (S1b-β, direction §3.3).

``next`` reads the Mission's step from its recorded run, never from the lanes of its work
packages. The board says which work package a step that moves work packages hands out next,
and that is all:

* a Mission whose work packages are finalized but which has no recorded position starts at
  its definition's first step (Operator ruling, 29 December 2026);
* a board that is finished, busy or blocked never moves the run, forward or back;
* a run that reached the end of its definition is ``terminal`` whatever the board says;
* an accepted Mission whose run never advanced is ``terminal`` and starts no run, from the
  acceptance its ``meta.json`` records and only while no work package moved since (#7553);
* at a step whose work package is already in progress, ``next`` names the resume command
  (#5929, #7565).
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

import pytest
from typer.testing import CliRunner
from ulid import ULID

from runtime.next.decision import Decision, DecisionKind
from specify_cli import app as cli_app
from specify_cli.status.models import Lane, StatusEvent
from tests._support.status_seed import seed_status_events
from tests.next.test_finalized_task_routing import _scaffold
from tests._support.mission_definition import PINNED_DEFINITIONS, record_mission_type
from tests.runtime._next_mission_scaffold import analysis_is_current

if TYPE_CHECKING:
    from runtime.next.board_status import BoardStatus

pytestmark = [pytest.mark.git_repo, pytest.mark.regression]

runner = CliRunner()

_NOT_DISPATCHABLE = "BOARD_STEP_NOT_DISPATCHABLE"
_ROW_KINDS = frozenset({DecisionKind.blocked, DecisionKind.terminal})
_SEED_AT = "2026-01-01T00:00:00+00:00"
_FRESH_ACCEPTANCE = "2026-02-01T00:00:00+00:00"
_AGENT = "claude"
_RUN_INDEX = Path(".kittify") / "runtime" / "feature-runs.json"
_RUNS_DIR = Path(".kittify") / "runtime" / "runs"


# ---------------------------------------------------------------------------
# Fixture
# ---------------------------------------------------------------------------


def _commit(repo: Path, message: str) -> None:
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-q", "--allow-empty", "-m", message], cwd=repo, check=True, capture_output=True)


def _transition(slug: str, wp_id: str, from_lane: Lane, to_lane: Lane, at: str, actor: str = "fixture") -> StatusEvent:
    return StatusEvent(
        event_id=f"extra-{wp_id}-{to_lane}-{at}",
        mission_slug=slug,
        wp_id=wp_id,
        from_lane=from_lane,
        to_lane=to_lane,
        at=at,
        actor=actor,
        force=True,
        execution_mode="worktree",
        reason="fixture reopen" if to_lane is Lane.IN_PROGRESS else None,
    )


def _board(
    tmp_path: Path,
    wps: dict[str, Lane],
    *,
    accepted_at: str | None = None,
    extra: Iterable[tuple[str, Lane, Lane, str] | tuple[str, Lane, Lane, str, str]] = (),
) -> tuple[Path, str, Path]:
    """A finalized software-dev board with a minted ULID ``mission_id`` (the lifecycle key).

    ``accepted_at`` is written the way ``record_acceptance`` writes it; ``extra`` appends
    ``(wp_id, from, to, at[, actor])`` transitions after the ``_SEED_AT`` seed.
    """
    repo = tmp_path / "repo"
    repo.mkdir()
    feature_dir, slug = _scaffold(repo, wps)
    record_mission_type(feature_dir)
    meta_path = feature_dir / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["mission_id"] = str(ULID())
    if accepted_at is not None:
        meta.update({"accepted_at": accepted_at, "accepted_by": "operator", "acceptance_mode": "local"})
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    events = [_transition(slug, *row) for row in extra]
    if events:
        seed_status_events(feature_dir, events)
    _commit(repo, "finalize board fixture")
    return repo, slug, feature_dir


def _tree_digest(repo: Path) -> dict[str, bytes]:
    """Every file of the checkout (``.git/`` excluded) as relative path -> its bytes (the fixture is small)."""
    digest: dict[str, bytes] = {}
    for path in sorted(repo.rglob("*")):
        rel = path.relative_to(repo)
        if (rel.parts and rel.parts[0] == ".git") or not path.is_file():
            continue
        digest[rel.as_posix()] = path.read_bytes()
    return digest


def _events_path(slug: str) -> str:
    return f"kitty-specs/{slug}/mission-events.jsonl"


def _rows(repo: Path, slug: str) -> list[dict[str, object]]:
    path = repo / _events_path(slug)
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _row_payload(row: dict[str, object]) -> dict[str, object]:
    payload = row.get("payload")
    return payload if isinstance(payload, dict) else row


def _run_artifacts(repo: Path) -> tuple[bool, list[str]]:
    runs = repo / _RUNS_DIR
    files = sorted(p.relative_to(repo).as_posix() for p in runs.rglob("*") if p.is_file()) if runs.is_dir() else []
    return (repo / _RUN_INDEX).is_file(), files


def _invoke_next(repo: Path, slug: str, result: str, monkeypatch: pytest.MonkeyPatch) -> tuple[int, dict[str, object]]:
    monkeypatch.chdir(repo)
    outcome = runner.invoke(cli_app, ["next", "--agent", _AGENT, "--mission", slug, "--result", result, "--json"])
    assert outcome.stdout.strip(), outcome.output
    return outcome.exit_code, json.loads(outcome.stdout)


def _unmoved_cli_call(repo: Path, slug: str, result: str, monkeypatch: pytest.MonkeyPatch) -> tuple[int, dict[str, object]]:
    """One CLI call that issues no step: the tree changes only by one blocked/terminal row."""
    before = _tree_digest(repo)
    rows_before = _rows(repo, slug)
    runs_before = _run_artifacts(repo)
    code, payload = _invoke_next(repo, slug, result, monkeypatch)
    after = _tree_digest(repo)
    changed = {path for path in before.keys() | after.keys() if before.get(path) != after.get(path)}
    assert changed == {_events_path(slug)}, (payload, sorted(changed))
    rows_after = _rows(repo, slug)
    assert rows_after[: len(rows_before)] == rows_before
    new_rows = rows_after[len(rows_before) :]
    assert len(new_rows) == 1, new_rows
    assert _row_payload(new_rows[0]).get("decision_kind") in _ROW_KINDS, new_rows[0]
    assert _run_artifacts(repo) == runs_before
    return code, payload


def _bridge(repo: Path, slug: str, result: str = "success") -> Decision:
    from runtime.next.runtime_bridge import decide_next_via_runtime

    return decide_next_via_runtime(_AGENT, slug, result, repo, analysis_currency=analysis_is_current)


def _query(repo: Path, slug: str) -> Decision:
    from runtime.next.runtime_bridge import query_current_state

    return query_current_state(_AGENT, slug, repo)


def _unmoved_bridge_call(repo: Path, slug: str, result: str = "success") -> Decision:
    """A bridge call that issues no step leaves the whole checkout untouched."""
    before = _tree_digest(repo)
    decision = _bridge(repo, slug, result)
    assert _tree_digest(repo) == before, decision.to_dict()
    return decision


def _seed_run_at(repo: Path, slug: str, step_id: str) -> Path:
    from runtime.next.runtime_bridge import get_or_start_run
    from tests.runtime._next_mission_scaffold import advance_to_step

    advance_to_step(repo, slug, "software-dev", step_id)
    return Path(get_or_start_run(slug, repo, "software-dev").run_dir)


def _run_position(run_dir: Path) -> tuple[str | None, tuple[str, ...]]:
    from runtime.next._internal_runtime.engine import _read_snapshot

    snapshot = _read_snapshot(run_dir)
    return snapshot.issued_step_id, tuple(snapshot.completed_steps)


def _lifecycle_phases(repo: Path) -> list[tuple[str, str]]:
    from specify_cli.invocation.lifecycle import read_lifecycle_records

    return [(record.phase, record.canonical_action_id) for record in read_lifecycle_records(repo)]


def _advance_board(repo: Path, slug: str, feature_dir: Path, wp_id: str, from_lane: Lane, to_lane: Lane, at: str) -> None:
    seed_status_events(feature_dir, [_transition(slug, wp_id, from_lane, to_lane, at)])
    _commit(repo, f"{wp_id} -> {to_lane}")


# ---------------------------------------------------------------------------
# The board never sets the position
# ---------------------------------------------------------------------------


_BOARDS = {
    "claimable": {"WP01": Lane.PLANNED},
    "in-progress": {"WP01": Lane.IN_PROGRESS},
    "for-review": {"WP01": Lane.FOR_REVIEW},
    "blocked": {"WP01": Lane.BLOCKED},
    "finished": {"WP01": Lane.APPROVED, "WP02": Lane.DONE},
    "canceled": {"WP01": Lane.CANCELED},
    "no-work-packages": {},
}


@pytest.mark.parametrize("board", list(_BOARDS))
def test_a_mission_without_a_recorded_position_starts_at_the_first_step(board: str, tmp_path: Path) -> None:
    """Operator ruling, 29 December 2026: no special case for a board finalized outside ``next``."""
    repo, slug, _ = _board(tmp_path, _BOARDS[board])

    query = _query(repo, slug)
    decision = _bridge(repo, slug)

    assert (query.mission_state, query.preview_step) == ("not_started", "discovery"), query.to_dict()
    assert decision.kind == DecisionKind.step, decision.to_dict()
    assert (decision.mission_state, decision.action, decision.wp_id) == ("discovery", "discovery", None)


@pytest.mark.parametrize("board", ["claimable", "in-progress", "finished"])
def test_a_planning_step_advances_to_its_successor_whatever_the_board_says(board: str, tmp_path: Path) -> None:
    repo, slug, _ = _board(tmp_path, _BOARDS[board])
    run_dir = _seed_run_at(repo, slug, "specify")

    query = _query(repo, slug)
    decision = _bridge(repo, slug)

    assert (query.mission_state, query.preview_step, query.wp_id) == ("specify", None, None), query.to_dict()
    assert (decision.kind, decision.mission_state) == (DecisionKind.step, "plan"), decision.to_dict()
    assert _run_position(run_dir)[0] == "plan"


_PLANNED = ["spec.md", "plan.md", "tasks.md", "tasks/WP*.md"]


def _write_the_plan(repo: Path, feature_dir: Path, *, mapped: bool = True) -> None:
    for name in ("spec.md", "plan.md", "tasks.md"):
        (feature_dir / name).write_text(f"# {name}\n\n- **FR-001**: The work to be done, written by its author.\n", encoding="utf-8")
    if mapped:
        work_package = feature_dir / "tasks" / "WP01.md"
        text = work_package.read_text(encoding="utf-8")
        work_package.write_text(text.replace("title: WP01", "title: WP01\nrequirement_refs: [FR-001]"), encoding="utf-8")
    _commit(repo, "plan the Mission")


def test_steps_already_done_are_confirmed_not_performed_again(tmp_path: Path) -> None:
    """A Mission planned without ``next`` (Architect, 29 December 2026): its position still starts at step one.

    Each planning step says that its work exists and how to confirm it, and only the reported
    completion moves the run.
    """
    repo, slug, feature_dir = _board(tmp_path, {"WP01": Lane.PLANNED})
    _write_the_plan(repo, feature_dir)

    issued = [_bridge(repo, slug) for _ in range(5)]

    assert [(decision.mission_state, decision.existing_work) for decision in issued] == [
        ("discovery", _PLANNED),
        ("specify", ["spec.md"]),
        ("plan", ["plan.md"]),
        ("tasks", ["tasks.md", "tasks/WP*.md"]),
        ("analyze", ["analysis-report.md"]),
    ]
    for decision in issued:
        prompt = Path(str(decision.prompt_file)).read_text(encoding="utf-8")
        assert prompt.startswith("## Check before you start: this step may already be done")
        assert f"spec-kitty next --agent {_AGENT} --mission {slug} --result success" in prompt
        assert "Mission type: " in prompt, "the step's own instructions stay in the prompt"
    work = _bridge(repo, slug)
    assert (work.mission_state, work.wp_id, work.existing_work) == ("implement", "WP01", None)


def test_a_step_whose_own_check_fails_is_not_taken_for_work_done(tmp_path: Path) -> None:
    """The files are filled in, but a work package maps to no requirement: ``tasks`` still has work to do."""
    repo, slug, feature_dir = _board(tmp_path, {"WP01": Lane.PLANNED})
    _write_the_plan(repo, feature_dir, mapped=False)
    _seed_run_at(repo, slug, "plan")

    decision = _bridge(repo, slug)

    assert (decision.mission_state, decision.existing_work) == ("tasks", None), decision.to_dict()
    prompt = Path(str(decision.prompt_file)).read_text(encoding="utf-8")
    assert prompt.startswith("## Before you start: part of this step's work already exists"), "the work that is there is named"
    assert "FR-001" in prompt.split("Mission type: ")[0], "and so is what the check misses"


@pytest.mark.parametrize("scaffold", ["template", "empty", "missing"])
def test_an_unfilled_output_is_not_taken_for_work_done(scaffold: str, tmp_path: Path) -> None:
    """``create`` copies the definition's template to ``spec.md``: the file exists, the work does not."""
    repo, slug, feature_dir = _board(tmp_path, {})
    for name in ("spec.md", "plan.md", "tasks.md"):
        (feature_dir / name).unlink()
    if scaffold == "template":
        (feature_dir / "spec.md").write_bytes((feature_dir / "mission-type" / "templates" / "spec-template.md").read_bytes())
    elif scaffold == "empty":
        (feature_dir / "spec.md").write_text("", encoding="utf-8")
    _commit(repo, "scaffold")

    issued = [_bridge(repo, slug) for _ in range(2)]

    assert [(decision.mission_state, decision.existing_work) for decision in issued] == [("discovery", None), ("specify", None)]
    assert "may already be done" not in Path(str(issued[1].prompt_file)).read_text(encoding="utf-8")


def test_the_board_picks_the_work_and_the_position_stays(tmp_path: Path) -> None:
    """A step that moves work packages hands out the board's next one; ``test_next_dependency_wedge_5669.py`` holds the review case."""
    repo, slug, _ = _board(tmp_path, {"WP01": Lane.FOR_REVIEW, "WP02": Lane.PLANNED})
    run_dir = _seed_run_at(repo, slug, "implement")

    query = _query(repo, slug)
    decision = _bridge(repo, slug)

    assert (query.mission_state, query.preview_step, query.wp_id) == ("implement", "implement", "WP02"), query.to_dict()
    assert decision.kind == DecisionKind.step, decision.to_dict()
    assert (decision.mission_state, decision.action, decision.wp_id) == ("implement", "implement", "WP02")
    assert _run_position(run_dir)[0] == "implement"


def test_a_rejected_package_is_reworked_without_leaving_review(tmp_path: Path) -> None:
    repo, slug, _ = _board(tmp_path, {"WP01": Lane.PLANNED})
    run_dir = _seed_run_at(repo, slug, "review")

    decision = _bridge(repo, slug)

    assert (decision.mission_state, decision.action, decision.wp_id) == ("review", "implement", "WP01"), decision.to_dict()
    assert _run_position(run_dir)[0] == "review"


def test_a_finished_board_walks_its_remaining_steps_to_the_end(tmp_path: Path) -> None:
    """The run ends through its own steps, and only then does the query name acceptance."""
    repo, slug, _ = _board(tmp_path, {"WP01": Lane.APPROVED})
    _seed_run_at(repo, slug, "implement")

    states = [_bridge(repo, slug).mission_state for _ in range(2)]
    assert states == ["review", "accept"]
    before_the_end = _query(repo, slug)
    finished = _bridge(repo, slug)

    assert before_the_end.next_command == f"spec-kitty next --agent {_AGENT} --mission {slug} --result success"
    assert (finished.kind, finished.mission_state) == (DecisionKind.terminal, "done"), finished.to_dict()
    assert _query(repo, slug).next_command == f"spec-kitty accept --mission {slug}"


@pytest.mark.parametrize("entered", ["implement", "review"])
def test_a_step_every_package_completes_asks_for_confirmation_on_entry(entered: str, tmp_path: Path) -> None:
    """Nothing is left to hand out: the performer confirms the step; it is neither refused nor performed without a package."""
    repo, slug, _ = _board(tmp_path, {"WP01": Lane.APPROVED})
    _seed_run_at(repo, slug, {"implement": "analyze", "review": "implement"}[entered])

    decision = _bridge(repo, slug)

    assert (decision.kind, decision.mission_state, decision.action, decision.wp_id) == (DecisionKind.step, entered, entered, None), decision.to_dict()
    prompt = Path(str(decision.prompt_file)).read_text(encoding="utf-8")
    assert "has nothing left to do" in prompt
    assert f"spec-kitty next --agent {_AGENT} --mission {slug} --result success" in prompt
    assert "agent action" not in prompt, "there is no work package to act on"
    assert _bridge(repo, slug).mission_state == {"implement": "review", "review": "accept"}[entered]


@pytest.mark.parametrize("step", ["implement", "review"])
def test_a_busy_package_is_named_on_entering_its_step(step: str, tmp_path: Path) -> None:
    lane = {"implement": Lane.IN_PROGRESS, "review": Lane.IN_REVIEW}[step]
    repo, slug, _ = _board(tmp_path, {"WP01": lane})
    _seed_run_at(repo, slug, {"implement": "analyze", "review": "implement"}[step])

    first, second = _bridge(repo, slug), _bridge(repo, slug)

    assert (first.error_code, first.next_command) == (second.error_code, second.next_command)
    assert first.next_command is not None and f"spec-kitty agent action {step} WP01" in first.next_command, first.to_dict()


# ---------------------------------------------------------------------------
# Work reopened after the run left the steps that move it
# ---------------------------------------------------------------------------

_REOPENED = [("WP02", Lane.APPROVED, Lane.PLANNED, "2026-01-02T00:00:00+00:00")]


@pytest.mark.parametrize("at", ["accept", "done"])
def test_work_reopened_after_review_is_handed_out(at: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The run stays where it is; ``next`` hands out the reopened package, and goes on once it is approved again."""
    repo, slug, feature_dir = _board(tmp_path, {"WP01": Lane.APPROVED, "WP02": Lane.APPROVED})
    run_dir = _seed_run_at(repo, slug, "accept")
    if at == "done":
        assert _bridge(repo, slug).kind == DecisionKind.terminal
    before = _run_position(run_dir)
    _advance_board(repo, slug, feature_dir, *_REOPENED[0])

    query = _query(repo, slug)
    code, payload = _invoke_next(repo, slug, "success", monkeypatch)

    assert (query.mission_state, query.preview_step, query.wp_id) == (at, "implement", "WP02"), query.to_dict()
    assert query.next_command == f"spec-kitty next --agent {_AGENT} --mission {slug} --result success"
    assert (code, payload["kind"], payload["mission_state"], payload["action"], payload["wp_id"]) == (0, "step", at, "implement", "WP02"), payload
    assert _run_position(run_dir) == before

    _advance_board(repo, slug, feature_dir, "WP02", Lane.PLANNED, Lane.IN_PROGRESS, "2026-01-03T00:00:00+00:00")
    busy = _bridge(repo, slug)
    assert (busy.kind, busy.error_code) == (DecisionKind.blocked, _NOT_DISPATCHABLE), busy.to_dict()
    assert busy.next_command is not None and "agent action implement WP02" in busy.next_command

    _advance_board(repo, slug, feature_dir, "WP02", Lane.IN_PROGRESS, Lane.APPROVED, "2026-01-04T00:00:00+00:00")
    assert _bridge(repo, slug).kind == DecisionKind.terminal


# ---------------------------------------------------------------------------
# A step reported failed or blocked
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("result", ["failed", "blocked"])
def test_a_success_clears_the_block_of_a_failed_step(result: str, tmp_path: Path) -> None:
    """The step stays the run's own while it is blocked; its next success goes on, and the failure stays recorded."""
    from runtime.next._internal_runtime.engine import _CURSOR_FIELDS, _load_frozen_template, _read_snapshot, replay_recorded_history

    def _cursor(snapshot: Any) -> dict[str, Any]:
        return {name: getattr(snapshot, name) for name in _CURSOR_FIELDS}

    repo, slug, feature_dir = _board(tmp_path, {"WP01": Lane.PLANNED})
    _write_the_plan(repo, feature_dir)
    run_dir = _seed_run_at(repo, slug, "plan")

    stopped = _bridge(repo, slug, result)
    asked = _query(repo, slug)
    again = _bridge(repo, slug, result)

    assert (stopped.kind, again.kind) == (DecisionKind.blocked, DecisionKind.blocked), stopped.to_dict()
    assert stopped.mission_state == "plan", stopped.to_dict()
    assert stopped.reason is not None and "'plan'" in stopped.reason and "--result success" in stopped.reason
    assert (asked.mission_state, asked.reason) == ("plan", stopped.reason), asked.to_dict()
    assert asked.next_command == f"spec-kitty next --agent {_AGENT} --mission {slug} --result success"

    resumed = _bridge(repo, slug, "success")

    assert (resumed.kind, resumed.mission_state) == (DecisionKind.step, "tasks"), resumed.to_dict()
    assert _query(repo, slug).reason is None
    rows = [json.loads(line) for line in (run_dir / "run.events.jsonl").read_text(encoding="utf-8").splitlines()]
    ends = [row["payload"]["result"] for row in rows if row["event_type"] == "NextStepAutoCompleted" and row["payload"]["step_id"] == "plan"]
    assert ends == [result, result, "success"], "the failures stay in the history"

    # A clone rebuilds its run from the recorded rows: both reports replay to the same cursor.
    template, live = _load_frozen_template(run_dir), _read_snapshot(run_dir)
    start = live.model_copy(update={"issued_step_id": None, "completed_steps": [], "position": None, "pending_decision_id": None, "blocked_reason": None})
    assert _cursor(replay_recorded_history(template, start, [(row["event_type"], row["payload"]) for row in rows])) == _cursor(live)


@pytest.mark.parametrize("result", ["failed", "blocked"])
def test_a_success_clears_the_block_of_a_step_that_hands_out_work(result: str, tmp_path: Path) -> None:
    """The step is not finished, so the run stays at it: it hands out the next package, blocked no more, and says so in the record."""
    from runtime.next._internal_runtime.engine import _load_frozen_template, _read_snapshot, cache_against_record, journal_rows

    repo, slug, _ = _board(tmp_path, {"WP01": Lane.APPROVED, "WP02": Lane.PLANNED})
    run_dir = _seed_run_at(repo, slug, "implement")
    assert _bridge(repo, slug, result).kind == DecisionKind.blocked

    resumed = _bridge(repo, slug)

    assert (resumed.kind, resumed.mission_state, resumed.wp_id) == (DecisionKind.step, "implement", "WP02"), resumed.to_dict()
    assert resumed.progression_recorded is True
    assert _query(repo, slug).reason is None
    assert _read_snapshot(run_dir).blocked_reason is None
    rows = journal_rows(run_dir)
    assert cache_against_record(run_dir, rows, _load_frozen_template(run_dir)) == "same", "the record alone says the block is cleared"
    _bridge(repo, slug)
    assert journal_rows(run_dir) == rows, "an unblocked step records nothing more"


def test_a_failed_step_is_still_held_by_its_own_check(tmp_path: Path) -> None:
    """The success that would clear the block is judged like any other: a step whose check refuses is not left."""
    repo, slug, _ = _board(tmp_path, {"WP01": Lane.PLANNED})
    run_dir = _seed_run_at(repo, slug, "tasks")
    (repo / "kitty-specs" / slug / "tasks.md").unlink()
    _bridge(repo, slug, "failed")

    refused = _bridge(repo, slug, "success")

    assert refused.mission_state == "tasks" and refused.guard_failures, refused.to_dict()
    assert _run_position(run_dir)[0] == "tasks"


# ---------------------------------------------------------------------------
# A task file that is not text
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("stands_at", ["discovery", "tasks", "analyze"])
def test_an_unreadable_task_file_never_ends_in_a_traceback(stands_at: str, tmp_path: Path) -> None:
    """An issued step is delivered whatever the files hold, and a step that needs the file says which one it is."""
    repo, slug, feature_dir = _board(tmp_path, {"WP01": Lane.PLANNED})
    _write_the_plan(repo, feature_dir)
    task_file = feature_dir / "tasks" / "WP01.md"
    task_file.write_bytes(task_file.read_bytes() + b"\xe9\n")
    _commit(repo, "a Latin-1 byte")
    run_dir = None if stands_at == "discovery" else _seed_run_at(repo, slug, stands_at)

    issued = [_bridge(repo, slug) for _ in range(2)]

    if run_dir is None:
        assert [(decision.kind, decision.mission_state) for decision in issued] == [(DecisionKind.step, "discovery"), (DecisionKind.step, "specify")]
    else:
        assert "WP01" in json.dumps(issued[1].to_dict()), issued[1].to_dict()
        assert _run_position(run_dir)[0] == stands_at, "the run does not move onto work it cannot read"


# ---------------------------------------------------------------------------
# An accepted Mission whose run never advanced
# ---------------------------------------------------------------------------


def test_accepted_mission_is_terminal_on_every_call(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """SC-001 (#7553): repeated advances stay terminal, start no run and record no step."""
    repo, slug, _ = _board(tmp_path, {"WP01": Lane.APPROVED, "WP02": Lane.DONE}, accepted_at=_FRESH_ACCEPTANCE)

    for _ in range(3):
        code, payload = _unmoved_cli_call(repo, slug, "success", monkeypatch)
        assert code == 0, payload
        assert payload["kind"] == DecisionKind.terminal, payload
        assert payload["mission_state"] == "done", payload

    query = _query(repo, slug)
    assert query.mission_state == "done", query.to_dict()
    assert query.next_command == f"spec-kitty consolidate --mission {slug}"


@pytest.mark.parametrize(
    ("extra", "expect_terminal"),
    [
        pytest.param(
            [
                ("WP01", Lane.APPROVED, Lane.IN_PROGRESS, "2026-03-01T00:00:00+00:00"),
                ("WP01", Lane.IN_PROGRESS, Lane.APPROVED, "2026-03-02T00:00:00+00:00"),
            ],
            False,
            id="reopen-and-reapproval-is-no-longer-accepted",
        ),
        pytest.param(
            [("WP01", Lane.APPROVED, Lane.DONE, "2026-03-01T00:00:00+00:00", "merge")],
            True,
            id="consolidation-done-bookkeeping-is-not-a-fresh-transition",
        ),
        pytest.param(
            [("WP01", Lane.APPROVED, Lane.DONE, "2026-03-01T00:00:00+00:00", "operator")],
            False,
            id="non-merge-done-after-acceptance-is-fresh-work",
        ),
    ],
)
def test_acceptance_counts_only_while_no_package_moved_since(
    extra: list[tuple[str, Lane, Lane, str] | tuple[str, Lane, Lane, str, str]], expect_terminal: bool, tmp_path: Path
) -> None:
    """``accepted_at`` is sticky, so a package that moved afterwards makes it stale.

    Consolidation's system ``approved -> done`` (actor ``merge``) lands after ``accepted_at``
    but before the landing is recorded; it must not make an accepted Mission look stale.
    """
    repo, slug, _ = _board(tmp_path, {"WP01": Lane.APPROVED, "WP02": Lane.APPROVED}, accepted_at=_FRESH_ACCEPTANCE, extra=extra)

    decision = _bridge(repo, slug)

    expected = (DecisionKind.terminal, "done") if expect_terminal else (DecisionKind.step, "discovery")
    assert (decision.kind, decision.mission_state) == expected, decision.to_dict()


def test_acceptance_never_preempts_a_run_that_has_advanced(tmp_path: Path) -> None:
    repo, slug, _ = _board(tmp_path, {"WP01": Lane.APPROVED}, accepted_at=_FRESH_ACCEPTANCE)
    _seed_run_at(repo, slug, "review")

    decision = _bridge(repo, slug)

    assert (decision.kind, decision.mission_state) == (DecisionKind.step, "accept"), decision.to_dict()


# ---------------------------------------------------------------------------
# Work already in progress: the resume command (#5929, #7565; FR-016)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("busy_lane", [Lane.IN_PROGRESS, Lane.CLAIMED])
def test_a_busy_package_is_blocked_with_a_resume_command(busy_lane: Lane, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, slug, _ = _board(tmp_path, {"WP01": Lane.APPROVED, "WP02": busy_lane})
    _seed_run_at(repo, slug, "implement")

    code, payload = _unmoved_cli_call(repo, slug, "success", monkeypatch)

    assert code == 1
    assert payload["kind"] == DecisionKind.blocked, payload
    assert payload["error_code"] == _NOT_DISPATCHABLE, payload
    assert payload["mission_state"] == "implement", payload
    assert payload["next_command"] == f"spec-kitty agent action implement WP02 --agent {_AGENT} --mission {slug}", payload


def test_busy_wp_lookup_names_nothing_for_a_step_without_busy_lanes(tmp_path: Path) -> None:
    from runtime.next import runtime_bridge_decision_mapping as mapping

    from runtime.next.lifecycle_definition import mission_work
    from runtime.next.mission_definition import load_mission_definition

    work = mission_work(load_mission_definition(PINNED_DEFINITIONS / "software-dev"))
    assert mapping._board_step_busy_wp("accept", tmp_path, cast("BoardStatus", None), work) is None  # no lane is read for this step


# ---------------------------------------------------------------------------
# Lifecycle pairing: every advance pairs the previous issuance, on the raise path too
# ---------------------------------------------------------------------------


def test_a_dispatched_review_is_paired_when_the_step_is_left(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, slug, feature_dir = _board(tmp_path, {"WP01": Lane.FOR_REVIEW})
    _seed_run_at(repo, slug, "implement")
    code, dispatched = _invoke_next(repo, slug, "success", monkeypatch)
    assert code == 0 and dispatched["kind"] == DecisionKind.step and dispatched["action"] == "review", dispatched
    assert _lifecycle_phases(repo) == [("started", "review::review")]

    _advance_board(repo, slug, feature_dir, "WP01", Lane.FOR_REVIEW, Lane.APPROVED, "2026-01-02T00:00:00+00:00")
    code, payload = _invoke_next(repo, slug, "success", monkeypatch)

    assert (code, payload["mission_state"]) == (0, "accept"), payload
    assert _lifecycle_phases(repo)[:2] == [("started", "review::review"), ("completed", "review::review")]


def _pair_spy(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    from specify_cli.cli.commands import next_cmd

    paired: list[str] = []
    monkeypatch.setattr(next_cmd, "_pair_previous_lifecycle_record", lambda _agent, _slug, result, *_a, **_k: paired.append(result))
    return paired


def _decision(*, kind: str = DecisionKind.blocked, **fields: Any) -> Decision:
    return Decision(kind=kind, agent=_AGENT, mission_slug="m", mission="software-dev", mission_state="accept", timestamp=_SEED_AT, **fields)


def test_pairing_still_runs_when_decide_next_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    from specify_cli.cli.commands import next_cmd

    paired = _pair_spy(monkeypatch)
    sentinel = RuntimeError("decide_next failed")

    def _raise(*_a: object, **_k: object) -> Decision:
        raise sentinel

    monkeypatch.setattr(next_cmd, "decide_next", _raise)

    with pytest.raises(RuntimeError) as excinfo:
        next_cmd._decide_and_pair(_AGENT, "m", "failed", Path("."), True, owned=None)

    assert excinfo.value is sentinel
    assert paired == ["failed"]


def test_pairing_still_runs_when_meta_cannot_be_read(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    import typer

    from specify_cli.cli.commands import next_cmd
    from specify_cli.core.paths import MissionMetaReadError

    paired = _pair_spy(monkeypatch)

    def _raise(*_a: object, **_k: object) -> Decision:
        raise MissionMetaReadError(Path("kitty-specs/m/meta.json"), ValueError("bad json"))

    monkeypatch.setattr(next_cmd, "decide_next", _raise)

    with pytest.raises(typer.Exit):
        next_cmd._decide_and_pair(_AGENT, "m", "success", Path("."), True, owned=None)

    assert paired == ["success"]
    assert json.loads(capsys.readouterr().out)["error_code"] == "MISSION_META_READ_ERROR"


# ---------------------------------------------------------------------------
# T013: the human renderers print the next command
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("renderer", "fields", "next_line"),
    [
        pytest.param(
            "_print_standard_human",
            {"reason": "awaits acceptance", "next_command": "spec-kitty accept --mission m"},
            "  Next: spec-kitty accept --mission m",
            id="blocked",
        ),
        pytest.param(
            "_print_query_details",
            {"kind": DecisionKind.query, "reason": "preview", "next_command": "spec-kitty next --agent <agent> --mission m --result success"},
            "  Next: spec-kitty next --agent <agent> --mission m --result success",
            id="query",
        ),
        pytest.param("_print_standard_human", {"reason": "blocked"}, None, id="no-next-command-prints-no-next-line"),
    ],
)
def test_human_output_prints_the_next_command(renderer: str, fields: dict[str, Any], next_line: str | None, capsys: pytest.CaptureFixture[str]) -> None:
    from specify_cli.cli.commands import next_cmd

    getattr(next_cmd, renderer)(_decision(**fields))

    out = capsys.readouterr().out
    if next_line is None:
        assert "Next:" not in out
    else:
        assert next_line in out
