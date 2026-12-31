"""#6699: ``--review-feedback-file`` is never validated and then silently dropped.

Landing fold verdict (development-assist-test-cleanup): KEPT as a permanent
issue-named guard — the repo's established convention (see
test_issue_2684_subtask_completion_event_sourced.py and siblings); the fix has
landed, so this is no longer a red-first pin but the standing guard for the
feedback-file edge contract recorded in
kitty-specs/honest-feedback-file-drop-01M66FMD/contracts/.

``move-task`` resolves the file on every edge, but only the rejection writer
and the approval writer consume it. On edges that write no review cycle the
file used to be validated and then dropped without a word. These tests drive
the production Typer app through the shared rework-loop harness:

* ``in_progress -> for_review`` with the flag must REFUSE (exit 1) naming the
  edge, writing nothing; the remaining edges are covered by the parametrised
  guard matrix below.
* An arbiter override into ``approved`` with the flag keeps the #6652 stderr
  warning and records only the ``--note`` (ratchet: passes pre-fix; pinned here
  end-to-end because it was only pinned at writer level).
* Unit matrix on the pure guard: the refusal arms exactly on non-recordable
  edges and leaves the recordable-edge messages byte-stable.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from specify_cli.cli.commands.agent.tasks_transition_core import (
    Emit,
    RefuseExit1,
    _guard_feedback_file,
    decide_transition,
)
from tests.specify_cli.cli.commands.agent._rework_loop_harness import (
    IMPLEMENTER,
    REVIEWER,
    WP,
    build_mission,
    drive_to_for_review,
    events,
    move,
    review_cycle_files,
)
from tests.specify_cli.cli.commands.agent.test_tasks_transition_core import _base_request

pytestmark = pytest.mark.slow


def _feedback(m: Any, name: str = "feedback.md") -> Path:
    path = m.repo / name
    path.write_text("## Review feedback\n\nPlease fix the thing.\n", encoding="utf-8")
    return path


def _lane_events(m: Any) -> list[dict[str, Any]]:
    return [e for e in events(m) if "to_lane" in e and "from_lane" in e]


# ---------------------------------------------------------------------------
# RED on the pre-fix tree: non-review edges must refuse the flag.
# ---------------------------------------------------------------------------


def test_feedback_file_on_in_progress_to_for_review_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    m = build_mission(tmp_path, monkeypatch)
    assert move(m, WP, "claimed", IMPLEMENTER).exit_code == 0
    assert move(m, WP, "in_progress", IMPLEMENTER).exit_code == 0
    hops_before = len(_lane_events(m))

    result = move(m, WP, "for_review", IMPLEMENTER, "--review-feedback-file", str(_feedback(m)))

    assert result.exit_code == 1, result.output
    assert "--review-feedback-file" in result.output
    assert "from 'in_progress' to 'for_review'" in result.output
    assert "no review cycle" in result.output
    # NFR-001: nothing durable — no lane hop, no review cycle.
    assert len(_lane_events(m)) == hops_before
    assert _lane_events(m)[-1]["to_lane"] == "in_progress"
    assert review_cycle_files(m) == []


def test_rejection_edge_still_requires_the_feedback_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    m = build_mission(tmp_path, monkeypatch)
    drive_to_for_review(m)
    assert move(m, WP, "in_review", REVIEWER).exit_code == 0

    missing = move(m, WP, "planned", REVIEWER)

    assert missing.exit_code == 1, missing.output
    assert "REVIEW_FEEDBACK_REQUIRED: " in missing.output and "requires review feedback" in missing.output
    as_json = move(m, WP, "planned", REVIEWER, "--json")
    assert json.loads(as_json.stdout)["error_code"] == "REVIEW_FEEDBACK_REQUIRED"
    assert _lane_events(m)[-1]["to_lane"] == "in_review"


# The arbiter-override ratchets (a forced ``planned -> approved``) are retired: that move exists
# only where force creates an edge, which it no longer does (FR-009;
# tests/status/test_force_bridges_guards_only.py covers the refusal).


# ---------------------------------------------------------------------------
# Unit matrix on the pure guard (#6699): the refusal arms exactly on the
# non-recordable edges.
# ---------------------------------------------------------------------------


@pytest.mark.fast
@pytest.mark.parametrize(
    ("old_lane", "target_lane"),
    [
        ("planned", "claimed"),
        ("claimed", "in_progress"),
        ("in_progress", "for_review"),
        ("for_review", "in_review"),
        ("for_review", "in_progress"),  # forced rework edge: writes no review cycle either (#6699)
        ("in_progress", "blocked"),
        ("planned", "canceled"),
    ],
)
def test_guard_refuses_feedback_file_on_non_recordable_edges(old_lane: str, target_lane: str, tmp_path: Path) -> None:
    refusal = _guard_feedback_file(
        _base_request(
            old_lane=old_lane,
            target_lane=target_lane,
            feedback_provided=True,
            feedback_source=str(tmp_path / "fb.md"),
            feedback_exists=True,
            feedback_is_file=True,
            feedback_content=None,
        )
    )
    assert isinstance(refusal, RefuseExit1), f"{old_lane} -> {target_lane} must refuse the flag"
    assert f"from '{old_lane}' to '{target_lane}'" in refusal.error
    assert "--review-feedback-file" in refusal.error
    assert "no review cycle" in refusal.error


@pytest.mark.fast
def test_guard_refusal_message_names_the_recordable_families_and_the_note_escape(tmp_path: Path) -> None:
    """NFR-002 wording pins (reviewer nit 2): families + --note suggestion drift-visible."""
    refusal = _guard_feedback_file(
        _base_request(
            old_lane="in_progress",
            target_lane="for_review",
            feedback_provided=True,
            feedback_source=str(tmp_path / "fb.md"),
            feedback_exists=True,
            feedback_is_file=True,
            feedback_content=None,
        )
    )
    assert isinstance(refusal, RefuseExit1)
    assert "review-rejection edges" in refusal.error
    assert "--to planned" in refusal.error
    assert "in_review -> in_progress" in refusal.error
    # #6955: the approved reopen records the supplied pointer, so the refusal must
    # not deny that arm to an operator who hits a genuinely non-recordable edge.
    assert "approved -> in_progress" in refusal.error
    assert "approval edges" in refusal.error
    assert "approved / --to done" in refusal.error
    assert "--note" in refusal.error


@pytest.mark.fast
@pytest.mark.parametrize(
    ("old_lane", "target_lane"),
    [
        ("in_review", "planned"),  # review-rejection edge
        ("in_review", "in_progress"),  # re-implement edge (#4899)
        ("approved", "in_progress"),  # approved-implementation reopen (#6955: records the pointer)
        ("in_review", "approved"),  # approval edge
        ("planned", "done"),  # approval edge
    ],
)
def test_guard_leaves_recordable_edges_alone(old_lane: str, target_lane: str, tmp_path: Path) -> None:
    req = _base_request(
        old_lane=old_lane,
        target_lane=target_lane,
        feedback_provided=True,
        feedback_source=str(tmp_path / "fb.md"),
        feedback_exists=True,
        feedback_is_file=True,
        feedback_content="feedback\n",
    )
    assert _guard_feedback_file(req) is None, f"{old_lane} -> {target_lane} must not refuse a usable file"
    # And the full decision still emits on these edges (no new guard slot bites).
    outcome = decide_transition(req)
    assert isinstance(outcome, Emit), f"{old_lane} -> {target_lane}: {outcome!r}"


@pytest.mark.fast
def test_guard_no_flag_is_silent_on_every_edge() -> None:
    assert _guard_feedback_file(_base_request(old_lane="in_progress", target_lane="for_review")) is None


@pytest.mark.fast
def test_guard_edge_arm_precedes_the_path_checks(tmp_path: Path) -> None:
    """A bogus path on a non-recordable edge gets the edge message, not 'not found'."""
    refusal = _guard_feedback_file(
        _base_request(
            old_lane="in_progress",
            target_lane="for_review",
            feedback_provided=True,
            feedback_source=str(tmp_path / "does-not-exist.md"),
            feedback_exists=False,
            feedback_is_file=False,
        )
    )
    assert isinstance(refusal, RefuseExit1)
    assert "no review cycle" in refusal.error
    assert "not found" not in refusal.error
