"""Rework-vs-override classification through the real ``move-task`` CLI (#5196).

Mission ``rework-is-not-an-override``. A forced *rework* claim after a rejection is not an
override and must light no probe. The arbiter override itself (a forced ``planned -> approved``)
and the forced ``planned -> for_review`` resubmission are retired here: neither is an edge of the
recorded lifecycle, and force no longer creates one (FR-009;
``tests/status/test_force_bridges_guards_only.py`` covers that refusal).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.specify_cli.cli.commands.agent import _rework_loop_harness as h

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]


# ``planned -> for_review`` is not an edge of the recorded lifecycle (force never creates one,
# FR-009; tests/status/test_force_bridges_guards_only.py covers that refusal): only the declared
# rework claim is left to classify.
@pytest.mark.parametrize("target", ["claimed"])
def test_forced_rework_after_rejection_is_not_an_override(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target: str) -> None:
    """FR-004: the legacy ``--force`` habit on a rework move records no override."""
    m = h.build_mission(tmp_path, monkeypatch)
    h.drive_to_for_review(m)
    h.reject(m, "in_review_to_planned", allow_force=True)

    result = h.move(m, h.WP, target, h.IMPLEMENTER, "--force")

    assert result.exit_code == 0, result.output
    probes = h.override_probes(m, move_output=result.output)
    assert probes["cli_marker"] is False, f"forced rework announced an override: {result.output}"
    assert not any(probes.values()), probes
