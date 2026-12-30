"""``status doctor`` classifies finished work packages by the canonical ``status_lanes.TERMINAL_LANES``."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests._support.standing import served_row
from specify_cli.status.doctor import check_blanked_runtime_slots, check_orphan_workspaces
from specify_cli.status_lanes import TERMINAL_LANES

pytestmark = [pytest.mark.unit, pytest.mark.fast]


class TestDoctorTerminalLaneParity:
    """T004: the retired local terminal-lane sets equal the canonical authority."""

    def test_terminal_lanes_is_exactly_done_and_canceled(self) -> None:
        # Pins the value the retired ``_TERMINAL_LANES`` / inline
        # ``{Lane.DONE, Lane.CANCELED}`` duplicates carried before dedup.
        assert frozenset({"done", "canceled"}) == TERMINAL_LANES

    def test_blanked_runtime_slot_check_still_skips_done_wp(self) -> None:
        snapshot = {"work_packages": {"WP01": served_row("done", agent="")}}

        findings = check_blanked_runtime_slots(snapshot)

        assert findings == []

    def test_blanked_runtime_slot_check_still_skips_canceled_wp(self) -> None:
        snapshot = {"work_packages": {"WP01": served_row("canceled", agent="")}}

        findings = check_blanked_runtime_slots(snapshot)

        assert findings == []

    def test_blanked_runtime_slot_check_still_flags_active_wp(self) -> None:
        snapshot = {"work_packages": {"WP01": served_row("in_progress", agent="")}}

        findings = check_blanked_runtime_slots(snapshot)

        assert len(findings) == 1

    def test_orphan_workspaces_still_treats_done_and_canceled_as_terminal(self, tmp_path: Path) -> None:
        worktrees_dir = tmp_path / ".worktrees"
        worktrees_dir.mkdir()
        (worktrees_dir / "wp01-parity-lane-a").mkdir()

        snapshot = {
            "work_packages": {
                "WP01": served_row("done"),
                "WP02": served_row("canceled"),
            }
        }

        findings = check_orphan_workspaces(tmp_path, "wp01-parity", snapshot)

        assert len(findings) == 1

    def test_orphan_workspaces_still_treats_active_wp_as_not_terminal(self, tmp_path: Path) -> None:
        worktrees_dir = tmp_path / ".worktrees"
        worktrees_dir.mkdir()
        (worktrees_dir / "wp01-parity-lane-a").mkdir()

        snapshot = {
            "work_packages": {
                "WP01": served_row("done"),
                "WP02": served_row("in_progress"),
            }
        }

        findings = check_orphan_workspaces(tmp_path, "wp01-parity", snapshot)

        assert findings == []
