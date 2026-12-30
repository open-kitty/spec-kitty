"""Focused tests for the destroyed-lane guard's pure decision table.

WP01 campsite split (single-branch-topology-honesty-01M3M22V, T001/T003):
``_refuse_if_lane_destroyed`` was restructured into a pure decision function
(``_destroyed_lane_verdict``) plus a thin effect wrapper that raises. These
tests pin the decision table directly -- no git repo, no status surface, no
``WorkspaceContext`` required -- independent of how ``_refuse_if_lane_
destroyed`` gathers its inputs in production.

See ``src/specify_cli/lanes/worktree_allocator.py`` (``_destroyed_lane_verdict``) and
``../../kitty-specs/implement-lane-recut-and-planning-commit-integrity-01M3CM55/
data-model.md#4889-destroyed-lane-decision-table``.
"""

from __future__ import annotations

import pytest

from specify_cli.lanes.worktree_allocator import (
    _destroyed_lane_verdict,
)
from tests._support.standing import foundation_work_states

pytestmark = [pytest.mark.unit, pytest.mark.fast]


def test_no_context_proceeds_even_when_other_inputs_would_otherwise_refuse() -> None:
    """No persisted context short-circuits to ``proceed`` (FR-001, fresh lane)."""
    verdict = _destroyed_lane_verdict(
        has_context=False,
        allocated=True,
        status_unreadable=True,
        base_reachable=False,
    )
    assert verdict == "proceed"


def test_unreadable_status_with_context_refuses_unreadable() -> None:
    """A confirmed context plus an unreadable status surface fails closed."""
    verdict = _destroyed_lane_verdict(
        has_context=True,
        allocated=False,
        status_unreadable=True,
        base_reachable=False,
    )
    assert verdict == "refuse_unreadable"


def test_trigger_state_with_unreachable_base_refuses_destroyed() -> None:
    """Lane work refuses when the base never landed."""
    verdict = _destroyed_lane_verdict(
        has_context=True,
        allocated=True,
        status_unreadable=False,
        base_reachable=False,
    )
    assert verdict == "refuse_destroyed"


def test_trigger_state_with_reachable_base_proceeds() -> None:
    """FR-009 resume: a reachable base waves the guard through even in a trigger state."""
    verdict = _destroyed_lane_verdict(
        has_context=True,
        allocated=True,
        status_unreadable=False,
        base_reachable=True,
    )
    assert verdict == "proceed"


def test_non_trigger_state_proceeds_regardless_of_base_reachability() -> None:
    """A state no branch was made for, and finished work, are never a trigger, base or not."""
    verdict = _destroyed_lane_verdict(
        has_context=True,
        allocated=False,
        status_unreadable=False,
        base_reachable=False,
    )
    assert verdict == "proceed"


def test_lane_work_starts_after_the_claim_and_ends_with_acceptance() -> None:
    assert foundation_work_states().allocated == {"in_progress", "blocked", "for_review", "in_review"}
