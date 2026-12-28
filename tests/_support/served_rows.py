"""Served Mission-level history, built by hand for a test (the stub and the stand-in derive no read from writes)."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from ulid import ULID

__all__ = ["serve_mission_created", "served_history", "served_wire_page", "state_created_ledger"]


def _row(mission_id: str, event_type: str, at: str, payload: Mapping[str, Any]) -> dict[str, Any]:
    from specify_cli.status.row_definition import DefinitionMarkerKind, mission_row_definition

    definition = mission_row_definition(None, marker=DefinitionMarkerKind.UNGOVERNED).to_dict()
    return {"event_type": event_type, "mission_id": mission_id, "at": at, "definition": definition, "payload": dict(payload)}


def served_wire_page(mission_id: str, rows: Iterable[tuple[str, str, Mapping[str, Any]]]) -> dict[str, Any]:
    """One ``MissionHistoryPage`` as wire JSON: each ``(event_type, at, payload)`` in record order, ids minted here."""
    items = [{"event_id": str(ULID()), "sent_at": at, "row": _row(mission_id, event_type, at, payload)} for event_type, at, payload in rows]
    return {"missionId": mission_id, "rows": items, "anomalies": [], "next": None}


def served_history(mission_id: str, rows: Iterable[tuple[str, str, Mapping[str, Any]]]) -> Any:
    """The :class:`~specify_cli.status.read_client.History` the read seam answers with, for ``predetermined_ledger.serve``."""
    from openkitty_events_mission_status_client import MissionHistoryPage

    from specify_cli.status.read_client import History

    page = MissionHistoryPage.from_dict(served_wire_page(mission_id, rows))
    return History(tuple(page.rows), ())


#: The ``MissionCreated`` payload fields a Mission's ``meta.json`` records at create.
_CREATED_FIELDS = ("mission_slug", "mission_type", "friendly_name", "purpose_tldr", "purpose_context", "target_branch", "created_at")


def serve_mission_created(ledger: Any, meta: Mapping[str, Any]) -> None:
    """Supply, by hand from ``meta.json``, the one ``MissionCreated`` row create wrote (the read the resume probe makes).

    Built from the Mission's own creation metadata, never from what the stand-in recorded.
    """
    payload = {**{field: meta[field] for field in _CREATED_FIELDS}, "mission_number": None, "wp_count": 0}
    mission_id = str(meta["mission_id"])
    ledger.serve("mission_history", mission_id, served_history(mission_id, [("MissionCreated", str(meta["created_at"]), payload)]))


def state_created_ledger(mission_id: str) -> None:
    """State, for the in-process stand-in bound now, that the Mission's ledger exists: its create sent ``MissionCreated``.

    For a factory or test whose Mission was really created (``MissionCreated`` went through the write seam);
    the stateless stand-in cannot know it. Under the recording stub or the real services it does nothing.
    """
    from specify_cli.status import ledger_services
    from tests._support.ledger_harness import PredeterminedLedger

    seams = ledger_services._seams
    ledger = getattr(seams[1], "__self__", None) if seams is not None else None
    if isinstance(ledger, PredeterminedLedger):
        ledger.started(mission_id)
