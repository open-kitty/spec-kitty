"""Lane-weighted progress computation for spec-kitty work packages.

This module provides a pure-function implementation of weighted progress
that reflects true pipeline advancement, from the stage each served row records
(:class:`~specify_cli.status.standing.WorkStage`), never from a state's name. A WP being
worked on contributes more than one not started, and less than one that is finished.

The computation is intentionally side-effect-free. No file I/O occurs
inside ``compute_weighted_progress``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from specify_cli.identity.aliases import with_tracked_mission_slug_aliases
from specify_cli.mission_metadata import mission_identity_fields

from .models import Lane, StatusSnapshot
from .standing import WorkStage, recorded_stage

#: What each stage of a work package counts for. A stage missing here counts for nothing: work held, dropped,
#: or in a state no step of the Mission works on is no forward progress Core can speak for.
STAGE_WEIGHTS: dict[WorkStage, float] = {
    WorkStage.NOT_STARTED: 0.0,
    WorkStage.CLAIMED: 0.05,
    WorkStage.WORKING: 0.3,
    WorkStage.WAITING: 0.6,
    WorkStage.REVIEWING: 0.7,
    WorkStage.APPROVED: 0.8,
    WorkStage.FINISHED: 1.0,
}

PROGRESS_SEMANTICS = "weighted_readiness"


def compute_done_percentage(done_count: int, total_count: int) -> float:
    """Return done-only completion percentage for display and JSON output."""
    if total_count <= 0:
        return 0.0
    return done_count / total_count * 100.0


@dataclass
class WPProgress:
    """Per-WP progress breakdown."""

    wp_id: str
    lane: str
    lane_weight: float
    wp_weight: float
    fractional_progress: float  # lane_weight * wp_weight

    def to_dict(self) -> dict[str, Any]:
        return {
            "wp_id": self.wp_id,
            "lane": self.lane,
            "lane_weight": self.lane_weight,
            "wp_weight": self.wp_weight,
            "fractional_progress": self.fractional_progress,
        }


@dataclass
class ProgressResult:
    """Weighted progress result for a feature.

    JSON-serialisable for machine consumption.
    """

    mission_slug: str
    percentage: float
    done_count: int
    total_count: int
    per_lane_counts: dict[str, int] = field(default_factory=dict)
    per_wp: list[WPProgress] = field(default_factory=list)
    mission_number: str | None = None
    mission_type: str | None = None

    @property
    def done_percentage(self) -> float:
        """Done-only completion percentage."""
        return compute_done_percentage(self.done_count, self.total_count)

    def to_dict(self) -> dict[str, Any]:
        return with_tracked_mission_slug_aliases(
            {
                **mission_identity_fields(
                    self.mission_slug,
                    self.mission_number,
                    self.mission_type,
                ),
                "percentage": round(self.percentage, 4),
                "progress_semantics": PROGRESS_SEMANTICS,
                "weighted_percentage": round(self.percentage, 4),
                "done_percentage": round(self.done_percentage, 4),
                "done_count": self.done_count,
                "total_count": self.total_count,
                "per_lane_counts": self.per_lane_counts,
                "per_wp": [wp.to_dict() for wp in self.per_wp],
            }
        )


def compute_weighted_progress(
    snapshot: StatusSnapshot,
    wp_weights: dict[str, float] | None = None,
) -> ProgressResult:
    """Compute lane-weighted progress from a status snapshot.

    This is a pure function — it does not read or write files.

    The formula is::

        percentage = sum(wp_weight[wp] * stage_weight[wp.stage])
                     / sum(wp_weight[wp])
                     * 100

    A Mission whose WPs are all being worked on (weight 0.3) returns approximately 30%,
    not 0%; one whose WPs are all finished returns 100%.

    Args:
        snapshot: Materialised snapshot of the feature state.
        wp_weights: Optional per-WP weight overrides (default: 1.0 each).

    Returns:
        A :class:`ProgressResult` with percentage, per-lane counts,
        and per-WP breakdown.
    """
    work_packages = snapshot.work_packages
    if not work_packages:
        return ProgressResult(
            mission_slug=snapshot.mission_slug,
            percentage=0.0,
            done_count=0,
            total_count=0,
            per_lane_counts={},
            per_wp=[],
            mission_number=snapshot.mission_number,
            mission_type=snapshot.mission_type,
        )

    per_lane_counts: dict[str, int] = {}
    per_wp: list[WPProgress] = []
    weighted_sum = 0.0
    weight_total = 0.0
    done_count = 0

    for wp_id, wp_state in sorted(work_packages.items()):
        # Defensive default matches the write side (#1775 review M4 / I3 parity);
        # reduce() always sets "lane", so this default is effectively unreachable.
        lane = wp_state.get("lane", Lane.GENESIS)
        wp_weight = (wp_weights or {}).get(wp_id, 1.0)
        stage = recorded_stage(wp_state)
        lw = STAGE_WEIGHTS.get(stage, 0.0) if stage is not None else 0.0
        fractional = wp_weight * lw

        weighted_sum += fractional
        weight_total += wp_weight
        per_lane_counts[lane] = per_lane_counts.get(lane, 0) + 1

        if stage is WorkStage.FINISHED:
            done_count += 1

        per_wp.append(
            WPProgress(
                wp_id=wp_id,
                lane=lane,
                lane_weight=lw,
                wp_weight=wp_weight,
                fractional_progress=fractional,
            )
        )

    percentage = (weighted_sum / weight_total * 100.0) if weight_total > 0 else 0.0

    return ProgressResult(
        mission_slug=snapshot.mission_slug,
        percentage=percentage,
        done_count=done_count,
        total_count=len(work_packages),
        per_lane_counts=per_lane_counts,
        per_wp=per_wp,
        mission_number=snapshot.mission_number,
        mission_type=snapshot.mission_type,
    )
