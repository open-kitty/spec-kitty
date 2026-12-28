"""WPState: how a Work Package standing in each lane is counted and shown.

The state objects decide no move (FR-005: Core holds no work-package lifecycle of its
own); a move is decided by the Mission's recorded lifecycle (``tests/status/test_transitions.py``).
What remains of them is their classification, verified here.
"""

from __future__ import annotations

import pytest

from specify_cli.status.models import Lane
from specify_cli.status.wp_state import wp_state_for

pytestmark = pytest.mark.fast


class TestStateProperties:
    """Verify properties of all 9 concrete states."""

    @pytest.mark.parametrize(
        "lane_str,expected_terminal",
        [
            ("planned", False),
            ("claimed", False),
            ("in_progress", False),
            ("for_review", False),
            ("in_review", False),
            ("approved", False),
            ("done", True),
            ("blocked", False),
            ("canceled", True),
        ],
    )
    def test_is_terminal(self, lane_str: str, expected_terminal: bool):
        state = wp_state_for(lane_str)
        assert state.is_terminal == expected_terminal

    @pytest.mark.parametrize(
        "lane_str,expected_blocked",
        [
            ("planned", False),
            ("claimed", False),
            ("in_progress", False),
            ("for_review", False),
            ("in_review", False),
            ("approved", False),
            ("done", False),
            ("blocked", True),
            ("canceled", False),
        ],
    )
    def test_is_blocked(self, lane_str: str, expected_blocked: bool):
        state = wp_state_for(lane_str)
        assert state.is_blocked == expected_blocked

    @pytest.mark.parametrize(
        "lane_str,expected_bucket",
        [
            ("planned", "not_started"),
            ("claimed", "in_flight"),
            ("in_progress", "in_flight"),
            ("for_review", "review"),
            ("in_review", "review"),
            ("approved", "review"),
            ("done", "terminal"),
            ("blocked", "in_flight"),
            ("canceled", "terminal"),
        ],
    )
    def test_progress_bucket(self, lane_str: str, expected_bucket: str):
        state = wp_state_for(lane_str)
        assert state.progress_bucket() == expected_bucket

    @pytest.mark.parametrize(
        "lane_str,expected_category",
        [
            ("planned", "Planned"),
            ("claimed", "In Progress"),
            ("in_progress", "In Progress"),
            ("for_review", "Review"),
            ("in_review", "In Progress"),
            ("approved", "Approved"),
            ("done", "Done"),
            ("blocked", "Blocked"),
            ("canceled", "Canceled"),
        ],
    )
    def test_display_category(self, lane_str: str, expected_category: str):
        state = wp_state_for(lane_str)
        assert state.display_category() == expected_category

    @pytest.mark.parametrize(
        "lane_str,expected",
        [
            ("planned", True),
            ("claimed", True),
            ("in_progress", True),
            ("for_review", True),
            ("in_review", True),
            ("approved", True),
            ("done", False),
            ("blocked", False),
            ("canceled", False),
        ],
    )
    def test_is_run_affecting(self, lane_str: str, expected: bool):
        """is_run_affecting returns True for active lanes, False for terminal/blocked."""
        state = wp_state_for(lane_str)
        assert state.is_run_affecting == expected

    def test_unknown_lane_raises(self):
        """wp_state_for raises ValueError for unknown lane."""
        with pytest.raises(ValueError, match="Unknown lane"):
            wp_state_for("nonexistent")
