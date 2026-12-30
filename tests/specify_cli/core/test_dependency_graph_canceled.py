"""Which ended dependencies free a dependent work package (FR-009, SC-005).

A dependency an operator ended without landing, giving a reason, is a documented removal, and so is one an
operator discontinued. One that ended with no operator's reason stays in the way (FR-003).
"""

from __future__ import annotations

from typing import Any

import pytest

from specify_cli.core.dependency_graph import dependency_readiness_for_wp, ensure_wp_claim_preconditions
from specify_cli.status import INCORPORATION_KEY, Standing
from specify_cli.status.reducer import materialize_snapshot
from specify_cli.status_lanes import OPERATOR_REASON_SOURCE
from tests._support.mission_definition import ensure_recorded_lifecycle
from tests._support.standing import served_row

pytestmark = [pytest.mark.unit, pytest.mark.fast]


@pytest.mark.parametrize(
    ("row", "satisfied"),
    [
        pytest.param(served_row("canceled", reason_source=OPERATOR_REASON_SOURCE), True, id="ended-by-an-operator"),
        pytest.param({"lane": "in_progress", INCORPORATION_KEY: Standing.DISCONTINUED.value, "reason_source": OPERATOR_REASON_SOURCE}, True, id="discontinued"),
        pytest.param(served_row("canceled", reason_source="auto"), False, id="ended-with-no-operator-reason"),
        pytest.param(served_row("in_progress", reason_source=OPERATOR_REASON_SOURCE), False, id="a-stray-reason-on-open-work"),
        pytest.param(None, False, id="no-row"),
    ],
)
def test_an_ended_dependency_frees_its_dependent_only_with_an_operators_reason(row: dict[str, Any] | None, satisfied: bool) -> None:
    readiness = dependency_readiness_for_wp("WP02", ["WP01"], {"WP01": row} if row is not None else {})

    assert readiness.unsatisfied == (() if satisfied else ("WP01",))


class TestImplementClaimGateThreadsProvenance:
    """The `spec-kitty implement WP##` claim gate (`ensure_wp_claim_preconditions`
    in `core/dependency_graph.py`, fed by the served status) is the primary claim command (CLAUDE.md: "the only supported
    way to prepare a workspace"). It must thread provenance so a dependent of a
    canceled-with-operator-provenance WP is claimable — otherwise the #2945 strand
    trap stays open on the main path even though the pure gate is fixed (review REJECT).
    """

    @staticmethod
    def _seed(status_dir: Any, wp01_reason_source: str) -> None:
        ensure_recorded_lifecycle(status_dir)
        from specify_cli.status.models import Lane, StatusEvent
        from tests._support.status_seed import seed_status_event

        def ev(event_id: str, wp: str, frm: Lane, to: Lane, reason_source: str | None = None) -> StatusEvent:
            return StatusEvent(
                event_id=event_id,
                mission_slug="099-terminal-state",
                wp_id=wp,
                from_lane=frm,
                to_lane=to,
                at="2026-08-28T00:00:00+00:00",
                actor="claude",
                force=False,
                execution_mode="worktree",
                reason=("replan" if reason_source else None),
                reason_source=reason_source,
            )

        # WP01: bootstrapped then canceled (provenance varies per case).
        seed_status_event(status_dir, ev("01AA", "WP01", Lane.GENESIS, Lane.PLANNED))
        seed_status_event(status_dir, ev("01AB", "WP01", Lane.PLANNED, Lane.CANCELED, wp01_reason_source))
        # WP02: the dependent, finalized to planned (non-genesis) so the gate runs.
        seed_status_event(status_dir, ev("01AC", "WP02", Lane.GENESIS, Lane.PLANNED))

    def test_operator_canceled_dependency_admits_claim(self, tmp_path: Any) -> None:
        from specify_cli.status_lanes import OPERATOR_REASON_SOURCE

        self._seed(tmp_path, OPERATOR_REASON_SOURCE)
        # Must NOT raise: the documented cancellation resolves WP02's dependency.
        ensure_wp_claim_preconditions("WP02", ["WP01"], materialize_snapshot(tmp_path).work_packages)

    def test_synthetic_canceled_dependency_still_blocks_claim(self, tmp_path: Any) -> None:
        import pytest as _pytest

        self._seed(tmp_path, "synthetic")
        with _pytest.raises(ValueError, match="dependencies_not_satisfied"):
            ensure_wp_claim_preconditions("WP02", ["WP01"], materialize_snapshot(tmp_path).work_packages)
