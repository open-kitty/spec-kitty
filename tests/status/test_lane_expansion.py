"""Scope: lane expansion unit tests — no real git or subprocesses."""

import pytest

from specify_cli.task_utils import LANES

pytestmark = pytest.mark.fast


class TestLaneExpansion:
    def test_lanes_tuple_values(self):
        """LANES matches the expected ordered set of canonical lane names."""
        # Arrange / Assumption check — constant from import
        # Act / Assert
        assert LANES == ("planned", "claimed", "in_progress", "for_review", "in_review", "approved", "done", "blocked", "canceled")
