"""Served Mission-level history, built by hand for a test (the stub and the stand-in derive no read from writes)."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ulid import ULID

if TYPE_CHECKING:
    from tests._support.events_stub import EventsStub

__all__ = ["serve_mission_created", "serve_mission_created_to_cli", "serve_self_approvals", "served_history", "served_wire_page", "state_created_ledger"]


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
    mission_id = str(meta["mission_id"])
    ledger.serve("mission_history", mission_id, served_history(mission_id, [_created_row(meta)]))


def serve_mission_created_to_cli(read: EventsStub, meta: Mapping[str, Any]) -> None:
    """The same row for a CLI child: *read* answers the ``MissionCreated`` history read with it."""
    mission_id = str(meta["mission_id"])
    read.serve(f"/missions/{mission_id}/history?eventType=MissionCreated&order=asc&limit=500", served_wire_page(mission_id, [_created_row(meta)]))


def _created_row(meta: Mapping[str, Any]) -> tuple[str, str, Mapping[str, Any]]:
    return "MissionCreated", str(meta["created_at"]), {**{field: meta[field] for field in _CREATED_FIELDS}, "mission_number": None, "wp_count": 0}


def state_created_ledger(mission_id: str, *, created: Mapping[str, Any] | None = None) -> None:
    """State, for the in-process stand-in bound now, that the Mission's ledger exists: its create sent ``MissionCreated``.

    For a factory or test that writes a Mission's files by hand instead of creating it (the stand-in knows of a
    ``MissionCreated`` it acknowledged itself). *created* (the ``meta.json`` written) also serves that row.
    Under the recording stub or the real services it does nothing.
    """
    from specify_cli.status import ledger_services
    from tests._support.ledger_harness import PredeterminedLedger

    seams = ledger_services._seams
    ledger = getattr(seams[1], "__self__", None) if seams is not None else None
    if isinstance(ledger, PredeterminedLedger):
        ledger.started(mission_id)
        if created is not None:
            told = {"friendly_name": "Fixture", "purpose_tldr": "Fixture.", "purpose_context": "Fixture.", "created_at": "2026-12-28T09:00:00+00:00"}
            serve_mission_created(ledger, {**told, **created})


def serve_self_approvals(ledger: Any, feature_dir: Path, approvals: Iterable[Mapping[str, Any]], *, mission_id: str = "01J6XW9KQT7M0YB3N4R5CQZ2EX") -> None:
    """Give *feature_dir* a ``meta.json`` naming *mission_id* and serve, by hand, its ``ReviewerSelfApproval`` rows."""
    import json

    meta = feature_dir / "meta.json"
    if not meta.exists():
        meta.write_text(json.dumps({"mission_id": mission_id, "mission_slug": feature_dir.name}), encoding="utf-8")
    at = "2026-12-28T09:00:00+00:00"
    rows = [("ReviewerSelfApproval", at, {"mission_slug": feature_dir.name, "fallback_approved": True, "timestamp": at, **approval}) for approval in approvals]
    ledger.serve("mission_history", mission_id, served_history(mission_id, rows))
