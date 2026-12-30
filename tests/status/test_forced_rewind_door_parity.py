"""#6514: the forced-rewind refusal is one rule, so every write door answers identically.

WP01 put the ``review_ref`` requirement in the work-package state machine and read it from
the auditor via one predicate. The generic write door's refusal and its pointer-carrying
acceptance are pinned on ``agent status emit`` in
``tests/status/test_forced_rewind_requires_review_ref.py``
(``test_invalid_forced_rewind_is_refused_before_append`` and
``test_pointer_carrying_forced_rewind_still_appends``). This module keeps the other half:
``move-task``'s own rewind along Open Packs v0.6.0's declared withdraw edge, refused without a
review unless the caller forces it (#8742); force crosses only declared edges (FR-009). The second
generic door this module once drove, the orchestrator API's ``transition``, was retired with
that interface (#8569).
"""

from __future__ import annotations

import json
import re
import shlex
from pathlib import Path

import pytest
from typer.testing import CliRunner

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]


@pytest.fixture(autouse=True)
def _disable_emit_side_effects(monkeypatch: pytest.MonkeyPatch) -> None:
    """Neutralize the fire-and-forget fan-out: this module tests the rewind only."""
    import specify_cli.status.emit as status_emit

    monkeypatch.setattr(status_emit, "_status_fan_out", lambda *args, **kwargs: None)


def _move_task(m: object, *extra: str):
    """Invoke the real ``move-task`` app for WP01 -> in_progress."""
    from specify_cli.cli.commands.agent.tasks import app as tasks_app

    return CliRunner().invoke(
        tasks_app,
        ["move-task", "WP01", "--to", "in_progress", "--mission", m.mission_slug, "--json", *extra],  # type: ignore[attr-defined]
    )


def _last_move(m: object) -> dict[str, object]:
    from tests.specify_cli.cli.commands.agent import _rework_loop_harness as h

    moves: list[dict[str, object]] = [event for event in h.events(m) if "from_lane" in event]  # type: ignore[arg-type]
    return moves[-1]


def test_an_unforced_rewind_the_guard_refuses_moves_nothing_and_says_how_to_continue(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """#8742: v0.6.0 guards the withdraw edge (``for_review -> in_progress``) with ``review-ref``, and ``move-task`` adds no force of its own.

    That edge records no ``--review-feedback-file``, so the refusal offers only the forced move, and
    the command it prints runs.
    """
    from tests.specify_cli.cli.commands.agent import _rework_loop_harness as h

    m = h.build_mission(tmp_path, monkeypatch)
    h.drive_to_for_review(m)
    before = h.events(m)

    refused = _move_task(m)

    assert refused.exit_code == 1, refused.output
    payload = json.loads(refused.output)
    assert "guard 'review-ref' fail" in payload["error"]
    assert "--review-feedback-file" not in payload["error"]
    assert (payload["code"], payload["current_lane"], payload["requested_lane"]) == ("invalid_transition", "for_review", "in_progress")
    assert h.events(m) == before

    printed = re.search(r"spec-kitty agent tasks (move-task .*--force --note .*)$", payload["error"], flags=re.MULTILINE)
    assert printed is not None, payload["error"]
    from specify_cli.cli.commands.agent.tasks import app as tasks_app

    forced = CliRunner().invoke(tasks_app, [*shlex.split(printed.group(1)), "--json"])

    assert forced.exit_code == 0, forced.output
    last = _last_move(m)
    assert (last["from_lane"], last["to_lane"], last["force"]) == ("for_review", "in_progress", True)
    assert last.get("review_ref") is None
    # The edge's operator authority is decided at the move (asserted while no resolver answers).
    assert '"kind": "operator"' in forced.output and "the edge for_review -> in_progress" in forced.output


def test_move_task_explicit_force_rewind_lands_on_the_declared_edge_only(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """FR-009: the explicit ``--force`` form lands because v0.6.0 declares the edge; force bridges its guards, not an edge.

    The control is the same force across an edge v0.6.0 does not declare (``for_review -> planned``):
    refused by name with nothing written (DM 01MASSDEFA844XX33R5JWQA7AR).
    """
    from specify_cli.cli.commands.agent.tasks import app as tasks_app
    from tests.specify_cli.cli.commands.agent import _rework_loop_harness as h

    m = h.build_mission(tmp_path, monkeypatch)
    h.drive_to_for_review(m)
    before = h.events(m)

    skipped = CliRunner().invoke(
        tasks_app,
        ["move-task", "WP01", "--to", "planned", "--mission", m.mission_slug, "--json", "--force", "--note", "skip ahead"],  # type: ignore[attr-defined]
    )
    assert skipped.exit_code != 0, skipped.output
    assert "for_review -> planned is not an edge" in skipped.output
    assert h.events(m) == before

    result = _move_task(m, "--force", "--note", "source boundary changed")

    assert result.exit_code == 0, result.output
    last = _last_move(m)
    assert (last["from_lane"], last["to_lane"]) == ("for_review", "in_progress")
    assert last.get("review_ref") is None
