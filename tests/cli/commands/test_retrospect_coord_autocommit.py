"""``spec-kitty retrospect create`` / ``backfill`` on a coordination-topology mission.

On a ``coord`` / ``lanes_with_coord`` mission the retrospective record lives in the
primary checkout and its rows (``RetrospectiveCaptured`` / ``CaptureFailed`` /
``Skipped``) are Mission-level rows of the Events ledger, sent to the (stubbed)
write service. The auto-commit goes through the STANDARD mission commit router
(``commit_for_mission``, kind ``RETROSPECTIVE``): the record is committed on the
mission's target branch; no event log is written or committed on either surface,
so the coordination branch does not move. A protected target branch (``main``)
refuses the record with a warning.

The fixture is a real coord mission (``build_coord_mission``: real ``git init``,
coordination branch, materialized coordination worktree) with a recorded
definition. WP01 is walked to ``done`` through the production status seam and
committed on the coordination branch, as the done bookkeeping would be. A
generator fault is injected where no real coord fixture reaches the branch.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from specify_cli.cli.commands.retrospect import app as retrospect_app
from specify_cli.coordination.surface_resolver import resolve_status_surface
from specify_cli.coordination.workspace import CoordinationWorkspace
from specify_cli.status.emit import emit_status_transition
from specify_cli.status.models import TransitionRequest
from tests._support.events_stub import StubbedEvents
from tests._support.landing import LANDED
from tests._support.mission_definition import record_without_guards
from tests.cli.commands.test_retrospect import sent_rows
from tests.terminus.conftest import CoordMission, build_coord_mission
from tests.terminus.conftest import _git_out as git_out

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

RUNNER = CliRunner()
_DONE_EVIDENCE = {"review": {"reviewer": "reviewer-renata", "verdict": "approved", "reference": "review-WP01"}}
_UNPROTECTED_TARGET = "feature/retrospect-coord"
_COMPLETED_AT = "2026-04-27T09:00:00+00:00"
_WINDOW = ["--since", "2026-04-01", "--until", "2026-05-31"]


def _completed_coord_mission(tmp_path: Path, events: StubbedEvents, *, target_branch: str = "main") -> tuple[CoordMission, Path]:
    """A coord mission whose only WP is ``done`` on the coordination branch; returns (mission, coord worktree)."""
    mission = build_coord_mission(tmp_path, target_branch=target_branch)
    events.read.serve_ledger(mission.mission_id)  # MissionCreated started the Mission's ledger
    repo = mission.repo
    (repo / ".kittify").mkdir(exist_ok=True)
    (repo / ".kittify" / "config.yaml").write_text("auto_commit: true\n", encoding="utf-8")
    # The history below is only read here, so the recorded lifecycle asks for no implementation or review evidence.
    record_without_guards(mission.feature_dir, ("implementation-ready", "review-independent"))
    git_out(repo, "add", "--", ".kittify", str(mission.feature_dir))
    git_out(repo, "commit", "-q", "-m", "chore: enable auto-commit, record the definition")

    surface = resolve_status_surface(repo, mission.slug)
    coord_root = CoordinationWorkspace.worktree_path(repo, mission.slug, mission.mid8)
    assert surface.is_relative_to(coord_root), f"fixture must put the canonical event log in the coord worktree: {surface}"
    emit_status_transition(
        TransitionRequest(
            feature_dir=surface.parent,
            wp_id="WP01",
            to_lane="done",
            actor="reviewer-renata",
            evidence=_DONE_EVIDENCE,
            incorporation=LANDED,
            mission_slug=mission.slug,
            repo_root=repo,
        ),
        fan_out=False,
    )
    git_out(coord_root, "add", "--", f"kitty-specs/{mission.slug}/status.events.jsonl")
    git_out(coord_root, "commit", "-q", "-m", "chore: WP01 done")
    return mission, coord_root


def _run(repo: Path, monkeypatch: pytest.MonkeyPatch, *args: str) -> Any:
    monkeypatch.chdir(repo)
    return RUNNER.invoke(retrospect_app, [*args, "--json"])


def _run_create(repo: Path, slug: str, monkeypatch: pytest.MonkeyPatch) -> tuple[int, str, str]:
    result = _run(repo, monkeypatch, "create", "--mission", slug)
    return result.exit_code, result.stdout, result.stderr


def _logs(mission: CoordMission, coord_root: Path) -> tuple[str, str]:
    """The primary checkout's and the coordination worktree's ``status.events.jsonl`` as they are now."""
    events_rel = f"kitty-specs/{mission.slug}/status.events.jsonl"
    primary, coord = mission.repo / events_rel, coord_root / events_rel
    return (primary.read_text(encoding="utf-8") if primary.exists() else "", coord.read_text(encoding="utf-8") if coord.exists() else "")


def _register_for_backfill(mission: CoordMission) -> None:
    """Register the mission, completed inside ``_WINDOW``, in the backfill registry."""
    registry = mission.repo / ".kittify" / "missions" / mission.mission_id
    registry.mkdir(parents=True)
    (registry / "meta.json").write_text(
        json.dumps({"mission_id": mission.mission_id, "mission_slug": mission.slug, "completed_at": _COMPLETED_AT}),
        encoding="utf-8",
    )


def test_create_commits_the_record_on_an_unprotected_target_and_sends_the_row(
    tmp_path: Path, canonical_home: None, monkeypatch: pytest.MonkeyPatch, stubbed_events: StubbedEvents
) -> None:
    mission, coord_root = _completed_coord_mission(tmp_path, stubbed_events, target_branch=_UNPROTECTED_TARGET)
    repo = mission.repo
    record_rel = f"kitty-specs/{mission.slug}/retrospective.yaml"
    message = f"chore(retrospective): author retrospective for {mission.slug}"
    target_before = git_out(repo, "rev-parse", _UNPROTECTED_TARGET)
    coord_before = git_out(repo, "rev-parse", mission.coord_branch)
    logs_before = _logs(mission, coord_root)

    exit_code, stdout, stderr = _run_create(repo, mission.slug, monkeypatch)

    assert exit_code == 0, stderr
    assert json.loads(stdout)["result"] == "success"
    assert stderr == ""
    # One commit on the target branch, carrying only the record, byte-identical to the file on disk.
    assert git_out(repo, "log", "--format=%s", f"{target_before}..{_UNPROTECTED_TARGET}") == message
    assert git_out(repo, "show", "--name-only", "--format=", _UNPROTECTED_TARGET) == record_rel
    assert git_out(repo, "show", f"{_UNPROTECTED_TARGET}:{record_rel}") == (repo / record_rel).read_text(encoding="utf-8").strip()
    assert git_out(repo, "status", "--porcelain", "--", record_rel) == ""
    # The row went to the Mission's ledger; neither event log was touched, the coordination branch did not move.
    (captured,) = sent_rows(stubbed_events, "RetrospectiveCaptured")
    assert captured["mission_id"] == mission.mission_id
    # #5868: the row records the repository-relative path (not the absolute record_path stdout echoes).
    assert captured["record_path"] == record_rel
    assert git_out(repo, "rev-parse", mission.coord_branch) == coord_before
    assert _logs(mission, coord_root) == logs_before


def test_create_on_a_protected_target_warns_about_the_record(
    tmp_path: Path, canonical_home: None, monkeypatch: pytest.MonkeyPatch, stubbed_events: StubbedEvents
) -> None:
    mission, coord_root = _completed_coord_mission(tmp_path, stubbed_events)
    repo = mission.repo
    record_rel = f"kitty-specs/{mission.slug}/retrospective.yaml"
    main_before = git_out(repo, "rev-parse", "main")
    coord_before = git_out(repo, "rev-parse", mission.coord_branch)

    exit_code, stdout, stderr = _run_create(repo, mission.slug, monkeypatch)

    assert exit_code == 0, stderr
    assert json.loads(stdout)["result"] == "success"
    # The protected target refused the record: main did not move, the record is untracked,
    # and stderr says why, naming the record (and only the record).
    assert git_out(repo, "rev-parse", "main") == main_before
    assert git_out(repo, "status", "--porcelain", "--", record_rel) == f"?? {record_rel}"
    warning = " ".join(stderr.split())
    assert "target branch 'main' is protected" in warning
    assert "commit it from a topic branch (never the coordination branch) and land it through a pull request" in warning
    assert "mission branch" not in warning
    assert str(repo / record_rel) in stderr.replace("\n", "")
    assert "status.events.jsonl" not in warning
    # The row was still sent; the coordination branch has nothing to carry.
    assert len(sent_rows(stubbed_events, "RetrospectiveCaptured")) == 1
    assert git_out(repo, "rev-parse", mission.coord_branch) == coord_before


def test_backfill_commits_the_record_and_sends_the_captured_row(
    tmp_path: Path, canonical_home: None, monkeypatch: pytest.MonkeyPatch, stubbed_events: StubbedEvents
) -> None:
    mission, coord_root = _completed_coord_mission(tmp_path, stubbed_events, target_branch=_UNPROTECTED_TARGET)
    repo = mission.repo
    _register_for_backfill(mission)
    record_rel = f"kitty-specs/{mission.slug}/retrospective.yaml"
    message = f"chore(retrospective): backfill retrospective for {mission.slug}"
    target_before = git_out(repo, "rev-parse", _UNPROTECTED_TARGET)
    coord_before = git_out(repo, "rev-parse", mission.coord_branch)
    logs_before = _logs(mission, coord_root)

    result = _run(repo, monkeypatch, "backfill", *_WINDOW)

    assert result.exit_code == 0, result.output
    report = json.loads(result.stdout)
    assert report["created"] == 1, report
    assert result.stderr == ""
    (captured,) = sent_rows(stubbed_events, "RetrospectiveCaptured")
    assert captured["provenance_kind"] == "backfill"
    # The record reached the target branch in one commit; no log moved anywhere.
    assert git_out(repo, "log", "--format=%s", f"{target_before}..{_UNPROTECTED_TARGET}") == message
    assert git_out(repo, "show", "--name-only", "--format=", _UNPROTECTED_TARGET) == record_rel
    assert git_out(repo, "rev-parse", mission.coord_branch) == coord_before
    assert _logs(mission, coord_root) == logs_before


def test_backfill_emit_skipped_sends_a_skipped_row(tmp_path: Path, canonical_home: None, monkeypatch: pytest.MonkeyPatch, stubbed_events: StubbedEvents) -> None:
    mission, coord_root = _completed_coord_mission(tmp_path, stubbed_events, target_branch=_UNPROTECTED_TARGET)
    repo = mission.repo
    assert _run(repo, monkeypatch, "create", "--mission", mission.slug).exit_code == 0
    _register_for_backfill(mission)
    logs_before = _logs(mission, coord_root)

    result = _run(repo, monkeypatch, "backfill", "--emit-skipped", *_WINDOW)

    assert result.exit_code == 0, result.output
    (skip,) = json.loads(result.stdout)["skipped"]
    assert skip["reason"] == "already_exists"
    (row,) = sent_rows(stubbed_events, "RetrospectiveSkipped")
    assert (row["mission_id"], row["skip_reason"]) == (mission.mission_id, "backfill_skip: already_exists")
    assert _logs(mission, coord_root) == logs_before


@pytest.mark.parametrize(
    ("fault", "category"),
    [(FileNotFoundError("tasks.md vanished"), "missing_artifacts"), (RuntimeError("generator crashed"), "generator_exception")],
    ids=["missing-artifacts", "generator-crash"],
)
def test_backfill_emit_failures_sends_a_failed_row(
    tmp_path: Path, canonical_home: None, monkeypatch: pytest.MonkeyPatch, stubbed_events: StubbedEvents, fault: Exception, category: str
) -> None:
    """Injected: no real coord mission makes the deterministic generator fail."""
    mission, coord_root = _completed_coord_mission(tmp_path, stubbed_events, target_branch=_UNPROTECTED_TARGET)
    repo = mission.repo
    _register_for_backfill(mission)
    logs_before = _logs(mission, coord_root)

    with patch("specify_cli.cli.commands.retrospect.generate_retrospective", side_effect=fault):
        result = _run(repo, monkeypatch, "backfill", "--emit-failures", *_WINDOW)

    assert result.exit_code == 0, result.output
    (failure,) = json.loads(result.stdout)["failed"]
    assert failure["failure_category"] == category
    (row,) = sent_rows(stubbed_events, "RetrospectiveCaptureFailed")
    assert (row["mission_id"], row["failure_category"]) == (mission.mission_id, category)
    assert _logs(mission, coord_root) == logs_before
