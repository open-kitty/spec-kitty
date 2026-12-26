"""Pin Core's lane vocabulary with a literal ratchet.

``specify_cli.status_lanes`` holds Core's own lane names (Events 13 holds no
lane list; until Events 12 they mirrored the package's ``Lane`` enum, #6448).
``CANONICAL_LANES`` (the authorable subset) is ``PACKAGE_LANES`` less
``NON_AUTHORABLE_LANES``. The literals below are the guarantee: any change to
the names or their order must be made here too, deliberately.
"""

from __future__ import annotations

import pytest

from specify_cli import status_lanes
from specify_cli.status.event_log_merge import _FORWARD_RANK
from specify_cli.status.models import Lane as CliLane

pytestmark = pytest.mark.fast

_EXPECTED_CANONICAL_LANES: tuple[str, ...] = (
    "planned",
    "claimed",
    "in_progress",
    "for_review",
    "in_review",
    "approved",
    "done",
    "blocked",
    "canceled",
)
_READ_SENTINEL = "uninitialized"


def test_package_lanes_are_genesis_then_the_canonical_lanes_in_order() -> None:
    assert ("genesis", *_EXPECTED_CANONICAL_LANES) == status_lanes.PACKAGE_LANES


def test_canonical_lanes_are_package_lanes_minus_non_authorable_in_order() -> None:
    derived = tuple(lane for lane in status_lanes.PACKAGE_LANES if lane not in status_lanes.NON_AUTHORABLE_LANES)
    assert derived == status_lanes.CANONICAL_LANES
    # The literal is the ratchet proving the derivation changed no behaviour.
    assert _EXPECTED_CANONICAL_LANES == status_lanes.CANONICAL_LANES


def test_genesis_is_the_only_non_authorable_lane() -> None:
    assert frozenset({"genesis"}) == status_lanes.NON_AUTHORABLE_LANES
    assert "genesis" not in status_lanes.CANONICAL_LANES


def test_cli_lane_enum_matches_package_plus_read_sentinel() -> None:
    cli_values = {lane.value for lane in CliLane}
    assert cli_values == set(status_lanes.PACKAGE_LANES) | {_READ_SENTINEL}


def test_event_log_merge_forward_rank_excludes_genesis_and_keeps_order() -> None:
    assert "genesis" not in _FORWARD_RANK
    ordered = sorted(_FORWARD_RANK, key=_FORWARD_RANK.__getitem__)
    assert ordered == ["planned", "claimed", "in_progress", "for_review", "in_review", "approved", "done"]
