"""A merged Mission reads as completed, whatever its leftover coordination checkout holds (#4090).

``spec-kitty consolidate`` can leave a coordination checkout behind whose committed status, written by
an earlier release, stops at ``approved``. ``retrospect create``'s completion check once read that
leftover and refused a completed Mission as ``MISSION_NOT_COMPLETED``, while ``doctor`` read the
repository root checkout and saw every work package done. Status now comes from the Mission's ledger:
the leftover file decides nothing.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from specify_cli.cli.commands.retrospect import _check_mission_completed
from specify_cli.context.mission_resolver import ResolvedMission
from specify_cli.core.constants import KITTY_SPECS_DIR
from specify_cli.status import Lane, StatusEvent
from tests._support.status_seed import seed_status_events

pytestmark = [pytest.mark.integration]

_SLUG = "merged-4090-01KTDVHZ"
_MID = "01KTDVHZKGCHCW6HQ4V577PNES"
_MID8 = "01KTDVHZ"
_N_WPS = 11

_CHAIN = ["planned", "claimed", "in_progress", "for_review", "in_review", "approved"]


def _write_meta(mission_dir: Path, *, merged_at: str | None) -> None:
    """Write a coord mission ``meta.json``, optionally carrying ``merged_at``."""
    mission_dir.mkdir(parents=True, exist_ok=True)
    meta: dict[str, object] = {
        "mission_slug": _SLUG,
        "mission_id": _MID,
        "mid8": _MID8,
        "mission_type": "software-dev",
        "coordination_branch": f"kitty/mission-{_SLUG}",
        "topology": "coord",
    }
    if merged_at is not None:
        meta["merged_at"] = merged_at
    (mission_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")


def _record_lanes(primary_dir: Path, chain: list[str]) -> None:
    """Record ``_N_WPS`` work packages moving through *chain* in the Mission's ledger."""
    seed_status_events(
        primary_dir,
        [
            StatusEvent(
                event_id=f"wp{number:02d}-{lane}",
                mission_slug=_SLUG,
                wp_id=f"WP{number:02d}",
                from_lane=Lane(previous),
                to_lane=Lane(lane),
                at="2026-08-30T00:00:00+00:00",
                actor="claude",
                force=True,
                execution_mode="worktree",
            )
            for number in range(1, _N_WPS + 1)
            for previous, lane in zip(["genesis", *chain], chain, strict=False)
        ],
    )


def _leave_a_stale_coordination_checkout(repo_root: Path) -> None:
    """The leftover: a coordination checkout whose stored log ends at ``approved``."""
    husk = repo_root / ".worktrees" / f"{_SLUG}-coord" / KITTY_SPECS_DIR / _SLUG
    _write_meta(husk, merged_at=None)
    rows = [{"wp_id": f"WP{number:02d}", "from_lane": "in_review", "to_lane": "approved"} for number in range(1, _N_WPS + 1)]
    (husk / "status.events.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


@pytest.mark.parametrize(("chain", "open_count"), [([*_CHAIN, "done"], 0), (_CHAIN, _N_WPS)], ids=["all-done", "still-approved"])
def test_retrospect_reads_completion_from_the_ledger(tmp_path: Path, chain: list[str], open_count: int) -> None:
    primary_dir = tmp_path / KITTY_SPECS_DIR / _SLUG
    _write_meta(primary_dir, merged_at="2026-08-30T02:00:00+00:00")
    _record_lanes(primary_dir, chain)
    _leave_a_stale_coordination_checkout(tmp_path)

    resolved = ResolvedMission(mission_id=_MID, mission_slug=_SLUG, feature_dir=primary_dir, mid8=_MID8)

    assert len(_check_mission_completed(resolved, tmp_path)) == open_count
