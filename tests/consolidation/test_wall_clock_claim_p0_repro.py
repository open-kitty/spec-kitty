"""Regression guard for the P0 #4941: a rejection minted on a slower clock is not lost to the gate.

The gate's claim reads work-package membership from the Mission's ledger, which orders moves by
receipt. A writer's ``at`` never decides which move holds.

The #4941 sequence, with real temp git, the real services and the real emitter:

1. Reviewer A approves WP02 from a machine whose clock is 10 minutes ahead, so the approval row
   carries an ``at`` in the future.
2. Reviewer B, on a correct clock, rejects WP02 through :func:`emit_status_transition`
   (``approved -> in_progress``), stamped with the real time, before the approval's ``at``.
3. The rejection holds: the consolidation claim drops WP02, so ``consolidate`` cannot land rejected
   content on the target. (Before the fix, the wall-clock order dropped the rejection instead.)

A control runs the same emit with the approval stamped in the past.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import tests.consolidation.test_reconciliation as recon_fixture
from kernel.clock import now_utc, timedelta
from tests._support.default_ledger import use_empty_services
from specify_cli.consolidation.reconciliation import build_approved_wp_set
from specify_cli.lanes.models import LanesManifest
from specify_cli.status.emit import emit_status_transition
from specify_cli.status.reducer import materialize_snapshot

pytestmark = [pytest.mark.git_repo]

#: How far reviewer A's clock runs ahead of reviewer B's.
_CLOCK_SKEW = timedelta(minutes=10)


def _mission_with_approval_at(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, approval_at: str | None) -> tuple[Path, Path, LanesManifest, str]:
    """Build WP01 + WP02 approved; restamp WP02's approval at *approval_at* (None keeps the fixture's past stamp).

    Every row is written without ``lamport_clock``, as the CLI writes lane transitions.
    """
    original = recon_fixture._commit_status_log

    def _write_like_the_cli(repo: Path, feature_dir: Path, events: list[dict[str, object]], message: str) -> None:
        rows = [{k: v for k, v in event.items() if k != "lamport_clock"} for event in events]
        for row in rows:
            if approval_at is not None and row["wp_id"] == "WP02" and row["to_lane"] == "approved":
                row["at"] = approval_at
        original(repo, feature_dir, rows, message)

    monkeypatch.setattr(recon_fixture, "_commit_status_log", _write_like_the_cli)
    tmp_path.mkdir()
    return recon_fixture._build_mission(tmp_path, approved_wps=("WP01", "WP02"))


def _reviewer_b_rejects(feature_dir: Path) -> None:
    """Reject WP02 through the real emitter on the real clock."""
    emit_status_transition(
        feature_dir,
        wp_id="WP02",
        to_lane="in_progress",
        actor="reviewer-b",
        mission_slug=recon_fixture._MISSION_SLUG,
        reason="review: changes requested",
        review_ref="review-feedback-WP02",
    )


def _wp02_lane(feature_dir: Path) -> str:
    return str((materialize_snapshot(feature_dir).work_packages or {}).get("WP02", {}).get("lane", ""))


def test_rejection_on_a_slower_clock_leaves_the_claim(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Control: approval stamped in the past, so the rejection is honored. This proves the
    # fixture, the emitter call and the claim wiring before the reproduction runs.
    repo, feature_dir, manifest, coord_base = _mission_with_approval_at(tmp_path / "control", monkeypatch, None)
    assert _wp02_lane(feature_dir) == "approved", "setup: WP02 is not approved before the rejection"
    _reviewer_b_rejects(feature_dir)
    claim = build_approved_wp_set(repo, feature_dir, manifest, coord_base_ref=coord_base)
    assert claim.surface_resolved, f"setup: the claim did not resolve: {claim.refusal}"
    assert set(claim.approved) == {"WP01"}, "setup: an on-time rejection was not honored"

    # Reproduction: the only change is that reviewer A's clock runs 10 minutes ahead.
    use_empty_services()
    future = (now_utc() + _CLOCK_SKEW).isoformat()
    repo, feature_dir, manifest, coord_base = _mission_with_approval_at(tmp_path / "skewed", monkeypatch, future)
    assert _wp02_lane(feature_dir) == "approved", "setup: WP02 is not approved before the rejection"
    _reviewer_b_rejects(feature_dir)
    claim = build_approved_wp_set(repo, feature_dir, manifest, coord_base_ref=coord_base)
    assert claim.surface_resolved, f"setup: the claim did not resolve: {claim.refusal}"
    assert "WP01" in claim.approved
    assert "WP02" not in claim.approved, (
        "#4941: reviewer B's rejection was accepted, yet the consolidation claim keeps WP02 as approved "
        f"(WP02 is {_wp02_lane(feature_dir)!r}), so consolidate would land rejected content on the target."
    )
