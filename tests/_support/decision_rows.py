"""Decision rows in tests: what Core sent for a decision, and served histories supplied by hand (WP15).

* :func:`sent_decision_rows` reads the decision rows Core sent to a :class:`~tests._support.ledger_harness.PredeterminedLedger`
  (one keyed write per row) -- the command, never a service's answer.
* :func:`served_history` builds the ``mission_history`` answer a test supplies, row by row, from explicit payloads.
  It derives nothing from the writes (the stub stays stateless).
* :func:`decision_mission` writes a Mission directory a decision can be recorded for: ``meta.json`` with a ULID
  ``mission_id`` and a Mission Type, and the recorded definition every 4.0 Mission carries. When a test binds a
  :class:`~tests._support.ledger_harness.PredeterminedLedger` through :func:`ledger_for_missions`, the Mission's
  ledger is said to exist too (``started``), as it does once ``agent mission create`` recorded MissionCreated:
  only MissionCreated starts a ledger, so a decision row on a Mission without one is refused.
"""

from __future__ import annotations

import contextlib
import json
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ulid import ULID

from specify_cli.status.read_client import History

__all__ = [
    "SentRow",
    "decision_mission",
    "every_mission_started",
    "ledger_for_missions",
    "started_ledger",
    "opened_payload",
    "sent_decision_rows",
    "served_history",
    "served_row",
]

_DECISION_PREFIX = "DecisionPoint"
_AT = "2026-12-28T09:00:00+00:00"


@dataclass(frozen=True)
class SentRow:
    """One decision row Core sent: its type, payload and envelope ``at``, and the write's ``Idempotency-Key``."""

    event_type: str
    payload: dict[str, Any]
    at: str
    mission_id: str
    idempotency_key: str | None


def sent_decision_rows(ledger: Any) -> list[SentRow]:
    """Every decision row Core sent to *ledger* (a ``PredeterminedLedger``), in send order."""
    sent: list[SentRow] = []
    for what, _mission, request, key in ledger.writes:
        if what != "mission_rows":
            continue
        for wrapped in request.rows:
            row = wrapped.actual_instance
            if row.event_type.startswith(_DECISION_PREFIX):
                sent.append(SentRow(row.event_type, row.payload.to_dict(), row.at, row.mission_id, key))
    return sent


_ledgers: list[Any] = []


@contextlib.contextmanager
def ledger_for_missions(ledger: Any) -> Iterator[Any]:
    """For the scope, every Mission :func:`decision_mission` makes has its ledger started in *ledger*."""
    _ledgers.append(ledger)
    try:
        yield ledger
    finally:
        _ledgers.remove(ledger)


class _EveryMissionStarted(dict[tuple[str, ...], Any]):
    """Served shapes where every Mission's overview is served: each was made by ``agent mission create``."""

    def __missing__(self, key: tuple[str, ...]) -> Any:
        if len(key) == 2 and key[0] == "mission_overview":
            return {"missionId": key[1], "ledger": "read", "missionLedger": "read"}
        raise KeyError(key)


def every_mission_started(ledger: Any) -> Any:
    """Say every Mission of the test has a ledger (MissionCreated recorded), for setups that make Missions by fixture.

    Only the existence of each ledger is answered; every other read stays what the test supplies.
    """
    served = _EveryMissionStarted(ledger.served)
    ledger.served = served
    return ledger


def started_ledger(ledger: Any, mission_dir: Path) -> str:
    """Start the ledger of the Mission in *mission_dir* (its ``meta.json`` ``mission_id``) in *ledger*; the id."""
    mission_id = str(json.loads((mission_dir / "meta.json").read_text(encoding="utf-8"))["mission_id"])
    ledger.started(mission_id)
    return mission_id


def decision_mission(repo_root: Path, slug: str, *, mission_id: str | None = None, mission_type: str = "software-dev") -> Path:
    """``kitty-specs/<slug>/`` with ``meta.json`` (a ULID ``mission_id``) and the recorded definition; its ledger started."""
    from tests._support.mission_definition import record_mission_type

    feature_dir = repo_root / "kitty-specs" / slug
    feature_dir.mkdir(parents=True, exist_ok=True)
    mission_id = mission_id or str(ULID())
    meta = {"mission_id": mission_id, "mission_slug": slug, "mission_type": mission_type}
    (feature_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    record_mission_type(feature_dir, mission_type)
    for ledger in _ledgers:
        ledger.started(mission_id)
    return feature_dir


def opened_payload(decision_id: str, *, mission_slug: str = "demo", step_id: str = "step-1", input_key: str = "team_size", **overrides: Any) -> dict[str, Any]:
    """A contract-valid ``DecisionPointOpened`` payload, overridable field by field."""
    payload: dict[str, Any] = {
        "origin_surface": "planning_interview",
        "decision_point_id": decision_id,
        "run_id": decision_id,
        "mission_slug": mission_slug,
        "mission_type": "software-dev",
        "phase": "SPECIFY",
        "origin_flow": "specify",
        "question": "How large is the team?",
        "options": ["1-5", "6-20"],
        "input_key": input_key,
        "step_id": step_id,
        "actor_id": "alice",
        "actor_type": "human",
        "state_entered_at": _AT,
    }
    payload.update(overrides)
    return payload


def served_row(event_type: str, mission_id: str, payload: dict[str, Any], *, at: str = _AT, event_id: str | None = None) -> Any:
    """One served history item (``MissionHistoryItem``) holding the row the test spells out."""
    from openkitty_events_mission_status_client.models.mission_history_item import MissionHistoryItem

    return MissionHistoryItem.from_dict(
        {
            "event_id": event_id or str(ULID()),
            "row": {
                "event_type": event_type,
                "mission_id": mission_id,
                "at": at,
                "definition": {"marker": "ungoverned"},
                "payload": payload,
            },
            "sent_at": at,
        }
    )


def served_history(*rows: Any) -> History:
    """The ``mission_history`` answer holding *rows* (from :func:`served_row`), in that record order."""
    return History(tuple(rows), ())
