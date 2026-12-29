"""Retrospective rows in tests: a Mission that can carry them, the rows a write sent, and served histories.

A retrospective row is a Mission-level row (``contracts/mission-write``): the Mission needs a
``mission_id`` in ``meta.json`` and a recorded definition. :func:`seed_retro_mission` makes one.

* In-process tests read the rows they wrote from :class:`~tests._support.ledger_harness.PredeterminedLedger`
  with :func:`written_rows`.
* A read is supplied by hand: :func:`history_item` builds one served item (wire JSON, as the read service
  answers it) and :func:`served_history` the ``History`` the read seam returns. Nothing is derived from
  writes (the stand-ins stay stateless).
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from ulid import ULID

from specify_cli.status.read_client import History
from tests._support.ledger_harness import PredeterminedLedger
from tests._support.mission_definition import record_mission_type

__all__ = ["history_item", "seed_retro_mission", "served_history", "written_rows"]

_AT = "2026-05-19T10:00:00+00:00"


def seed_retro_mission(feature_dir: Path, mission_id: str, mission_slug: str | None = None, **meta: Any) -> Path:
    """Give *feature_dir* a ``meta.json`` naming *mission_id* and a recorded definition; returns *feature_dir*."""
    feature_dir.mkdir(parents=True, exist_ok=True)
    meta_path = feature_dir / "meta.json"
    existing = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    existing.update({"mission_id": mission_id, "mission_slug": mission_slug or feature_dir.name, **meta})
    meta_path.write_text(json.dumps(existing), encoding="utf-8")
    record_mission_type(feature_dir)
    return feature_dir


def written_rows(ledger: PredeterminedLedger) -> list[Any]:
    """Every Mission-level row the stand-in write seam was sent, typed (``event_type``, ``payload``, ...)."""
    return [row.actual_instance for what, _mid, request, _key in ledger.writes if what == "mission_rows" for row in request.rows]


def history_item(event_type: str, mission_id: str, payload: Mapping[str, Any], *, event_id: str | None = None) -> dict[str, Any]:
    """One served Mission history item (wire JSON) of *event_type* with *payload*."""
    return {
        "event_id": event_id or str(ULID()),
        "sent_at": _AT,
        "row": {
            "event_type": event_type,
            "mission_id": mission_id,
            "at": _AT,
            "definition": {"definition_ref": "software-dev", "revision": "sha256:" + "0" * 64},
            "payload": dict(payload),
        },
    }


def served_history(*items: Mapping[str, Any]) -> History:
    """The ``History`` the read seam returns for *items* (in the order given, as the service served them)."""
    from openkitty_events_mission_status_client import MissionHistoryItem

    return History(tuple(MissionHistoryItem.from_dict(dict(item)) for item in items), ())
