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
