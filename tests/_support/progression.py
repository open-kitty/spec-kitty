"""Read back what ``next`` recorded in a Mission's ledger, through the Events read service."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from specify_cli.status.mission_rows import MissionRowType, mission_history
from tests._support.mission_layout import mission_dir_of

__all__ = ["events_taken", "progression_rows", "refused_transitions"]

_TYPES = (MissionRowType.MISSION_RUN_STARTED, MissionRowType.NEXT_STEP_ISSUED, MissionRowType.NEXT_STEP_AUTO_COMPLETED, MissionRowType.MISSION_RUN_COMPLETED)


def progression_rows(repo: Path, mission_slug: str) -> list[tuple[str, dict[str, Any]]]:
    """The run's recorded rows, ``(event_type, payload)``, in ledger order."""
    return _rows(repo, mission_slug, _TYPES)


def refused_transitions(repo: Path, mission_slug: str) -> list[dict[str, Any]]:
    """The payload of each recorded ``StepTransitionRefused`` row, in ledger order."""
    return [payload for _kind, payload in _rows(repo, mission_slug, (MissionRowType.STEP_TRANSITION_REFUSED,))]


def _rows(repo: Path, mission_slug: str, types: tuple[MissionRowType, ...]) -> list[tuple[str, dict[str, Any]]]:
    meta = json.loads((mission_dir_of(repo, mission_slug) / "meta.json").read_text(encoding="utf-8"))
    rows = (item.row.actual_instance for item in mission_history(repo, meta["mission_id"], types).rows)
    return [(str(row.event_type), row.payload.to_dict()) for row in rows]


def events_taken(rows: list[tuple[str, dict[str, Any]]]) -> list[tuple[str, str]]:
    """``(from_step, event)`` of each transition the run took on an event of its own (not ``next``)."""
    return [(payload["from_step"], payload["event"]) for _kind, payload in rows if payload.get("event", "next") != "next"]
