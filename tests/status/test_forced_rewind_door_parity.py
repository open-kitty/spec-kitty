"""#6514: the forced-rewind refusal is one rule, so every write door answers identically.

WP01 put the ``review_ref`` requirement in the work-package state machine and read it from
the auditor via one predicate. The generic write door's refusal and its pointer-carrying
acceptance are pinned on ``agent status emit`` in
``tests/status/test_forced_rewind_requires_review_ref.py``
(``test_invalid_forced_rewind_is_refused_before_append`` and
``test_pointer_carrying_forced_rewind_still_appends``). This module keeps the other half:
``move-task``'s own forced rewind, which supplies its ``force-override`` sentinel, keeps
working. The second generic door this module once drove, the orchestrator API's
``transition``, was retired with that interface (#8569).
"""

from __future__ import annotations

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


def test_move_task_unforced_rewind_is_decided_by_the_recorded_lifecycle(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """T007, on a Mission that records the released software-dev (its foundation ``work-package`` lifecycle).

    Under Core's legacy reading ``move-task`` auto-promoted this backward move to a forced
    rewind. The recorded lifecycle has no ``for_review -> in_progress`` edge, so the unforced
    move is refused by name and writes no row; the explicit ``--force`` form below still lands,
    with the ``force-override`` sentinel rather than the ``review_ref: null`` of before #6514.
    """
    from tests.specify_cli.cli.commands.agent import _rework_loop_harness as h

    m = h.build_mission(tmp_path, monkeypatch)
    h.drive_to_for_review(m)
    before = h.events(m)

    result = _move_task(m)

    assert result.exit_code != 0, result.output
    assert "for_review -> in_progress is not an edge of this Mission's lifecycle 'work-package'" in result.output
    assert h.events(m) == before, "a refused move writes no row"


def test_move_task_explicit_force_rewind_also_carries_the_sentinel(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """T007 control: the explicit-``--force`` form of the same move is unchanged in shape."""
    from tests.specify_cli.cli.commands.agent import _rework_loop_harness as h

    m = h.build_mission(tmp_path, monkeypatch)
    h.drive_to_for_review(m)

    result = _move_task(m, "--force", "--note", "source boundary changed")

    assert result.exit_code == 0, result.output
    last = [event for event in h.events(m) if "from_lane" in event][-1]
    assert (last["from_lane"], last["to_lane"]) == ("for_review", "in_progress")
    assert last["review_ref"] == "force-override"
