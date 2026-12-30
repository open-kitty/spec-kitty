"""The lanes the board gives a column of their own."""

from __future__ import annotations

import pytest

from specify_cli.status.models import NON_DISPLAY_LANES, Lane


pytestmark = [pytest.mark.unit, pytest.mark.fast]


class TestDisplayLanes:
    """The display lanes are the nine board lanes."""

    def test_all_nine_lanes_accounted_for(self):
        """Every display Lane enum value has a slot in the by_lane grouping dict.

        'genesis' and 'uninitialized' are non-display lanes; neither is ever
        a board column, so both are excluded from the grouping dict by design
        (NON_DISPLAY_LANES).
        """
        expected_lanes = {lane.value for lane in Lane if lane not in NON_DISPLAY_LANES}
        grouping_lanes = {
            "planned",
            "claimed",
            "in_progress",
            "in_review",
            "for_review",
            "approved",
            "done",
            "blocked",
            "canceled",
        }
        assert expected_lanes == grouping_lanes
