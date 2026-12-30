"""What the Mission's ledger says about one work package, as a consolidation test asserts it."""

from __future__ import annotations

from pathlib import Path

from specify_cli.status import Lane, StatusEvent, read_events
from specify_cli.status.reducer import materialize_snapshot


def wp_lane(feature_dir: Path, wp_id: str) -> Lane:
    """The state the read service reports for *wp_id*."""
    return Lane(materialize_snapshot(feature_dir).work_packages[wp_id]["lane"])


def moves_into(feature_dir: Path, wp_id: str, lane: Lane) -> list[StatusEvent]:
    """Every recorded move of *wp_id* into *lane*, in ledger order."""
    return [event for event in read_events(feature_dir) if event.wp_id == wp_id and event.to_lane == lane]
