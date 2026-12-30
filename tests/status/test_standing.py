"""What a state means when a lifecycle's landing can be entered without landing, or left again."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import cast

import pytest

from runtime.next.lifecycle_definition import RecordedLifecycle
from specify_cli.status.standing import Standing, is_kept_out, landing_needs_history, standing_of
from tests._support.standing import INCORPORATION_KEY, pinned_lifecycle

pytestmark = [pytest.mark.unit, pytest.mark.fast]

_LAND = ("accepted", "landed")


@dataclass(frozen=True)
class _Lifecycle:
    """A lifecycle that lands work, may reopen it, and closes it either way: what the released ones never do."""

    edges: tuple[tuple[str, str], ...] = (("open", "accepted"), _LAND, ("landed", "open"), ("landed", "closed"), ("open", "closed"), ("open", "parked"))
    terminal_states: frozenset[str] = frozenset({"closed"})
    excluded_states: frozenset[str] = frozenset({"parked"})

    def land_edges(self) -> tuple[tuple[str, str], ...]:
        return (_LAND,)


def _lifecycle(*more: tuple[str, str]) -> RecordedLifecycle:
    return cast(RecordedLifecycle, _Lifecycle(edges=(*_Lifecycle.edges, *more)))


@pytest.mark.parametrize(
    ("moves", "standing"),
    [
        pytest.param([_LAND, ("landed", "closed")], Standing.LANDED, id="closed-after-landing"),
        pytest.param([_LAND, ("landed", "open"), ("open", "closed")], Standing.ENDED, id="reopened-then-closed"),
        pytest.param([("open", "closed")], Standing.ENDED, id="closed-without-landing"),
    ],
)
def test_the_recorded_moves_decide_whether_closed_work_landed(moves: Iterable[tuple[str, str]], standing: Standing) -> None:
    assert landing_needs_history(_lifecycle(), ["closed"])
    assert standing_of(_lifecycle(), "closed", moves) is standing


def test_history_is_read_only_where_the_state_cannot_tell() -> None:
    assert not landing_needs_history(_lifecycle(), ["landed"])
    assert landing_needs_history(_lifecycle(("open", "landed")), ["landed"])
    assert not landing_needs_history(pinned_lifecycle(), pinned_lifecycle().state_ids)


def test_work_on_hold_in_an_excluded_state_is_kept_out() -> None:
    assert standing_of(_lifecycle(), "parked") is Standing.ON_HOLD
    assert is_kept_out({INCORPORATION_KEY: Standing.ON_HOLD.value})
