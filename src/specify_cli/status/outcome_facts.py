"""The operational facts a Work Package move leaves on the ledger (Charter ADR-0096; Events 13, #459).

A move along an edge that declares ``on_transition`` actions is an attempt with consequences, so
what happened is recorded as facts beside the transition row, never inside it:

* ``emission``, when an ``emit`` action runs. Recording the fact is the emission: the row is the
  authored event, and it stands whatever follows it;
* ``landing``, when a ``land`` action is executed by the incorporation consolidation performed;
* ``progression_outcome``, when the attempt ends: ``taken`` (naming the transition row) or
  ``refused`` (naming what failed and what had already run).

The facts of one attempt share its ``attempt_id``: a ULID per attempted move, or the consolidation's
id for a consolidation's moves (a ``landing`` carries it as its ``consolidation_id``). Events has no
fact for a ``run`` action: a ``taken`` outcome means it succeeded, and a ``refused`` one names it.

Facts are written through the write seam, as every other row is. A landing's ``Idempotency-Key`` is
derived from the attempt, and its row holds nothing that differs between two tellings of the same
landing, so a resumed consolidation that records it again is answered with the first row's id.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ulid import ULID

from kernel.clock import now_utc_iso
from specify_cli.status.ledger_services import write_seam

if TYPE_CHECKING:
    from openkitty_events_mission_write_client import DefinitionReference

    from specify_cli.status.models import StatusEvent
    from specify_cli.status.transition_action_executor import Incorporation

__all__ = ["MoveAttempt", "new_attempt_id"]


def new_attempt_id() -> str:
    """The identity of one attempted move."""
    return str(ULID())


@dataclass(frozen=True)
class MoveAttempt:
    """One attempt at one Work Package move, and the door its facts are recorded through.

    ``event`` is the move's built row, not yet recorded: the facts take its Mission, Work Package,
    actor and states. ``edge_event`` is the lifecycle edge's event and ``authority`` the record the
    transition row will carry, when the edge requires one.
    """

    attempt_id: str
    write_location: Path
    mission_id: str
    event: StatusEvent
    edge_event: str
    definition: DefinitionReference
    authority: Mapping[str, str] | None = None

    def record_emission(self, event_type: tuple[str, str], action_index: int) -> str:
        """Emit the authored event ``(namespace, type)``; the id of the row, which is the event's own."""
        namespace, name = event_type
        payload: dict[str, Any] = {
            "fact_type": "emission",
            "attempt_id": self.attempt_id,
            "event": {"namespace": namespace, "type": name},
            "transition": {"from": str(self.event.from_lane), "to": str(self.event.to_lane), "event": self.edge_event},
            "action_index": action_index,
            "definition": self.definition.to_dict(),
        }
        if self.authority is not None:
            payload["authority"] = dict(self.authority)
        return self._record(payload)

    def record_landing(self, incorporation: Incorporation) -> str:
        """Record the landing *incorporation* made of this Work Package's content; a repeat is answered, not added."""
        payload = {
            "fact_type": "landing",
            "consolidation_id": incorporation.consolidation_id,
            "content_revision": incorporation.content_revision,
            "target": incorporation.target,
            "target_revision": incorporation.target_revision,
            "strategy": incorporation.strategy,
        }
        repeatable = uuid.uuid5(uuid.NAMESPACE_OID, f"landing\n{incorporation.consolidation_id}\n{self.event.wp_id}")
        return self._record({key: value for key, value in payload.items() if value}, at=incorporation.landed_at, key=str(repeatable))

    def record_taken(self, transition_event_id: str) -> str:
        """Record that the progression was taken by the transition row *transition_event_id*."""
        return self._record({**self._outcome("taken"), "lane_event_id": transition_event_id})

    def record_refused(self, reason: str) -> str:
        """Record that the progression was refused, and why."""
        return self._record({**self._outcome("refused"), "reason": reason})

    def _outcome(self, result: str) -> dict[str, Any]:
        return {
            "fact_type": "progression_outcome",
            "attempt_id": self.attempt_id,
            "occurrence": self.edge_event,
            "from_state": str(self.event.from_lane),
            "transition": {"to": str(self.event.to_lane), "event": self.edge_event},
            "result": result,
            "definition": self.definition.to_dict(),
        }

    def _record(self, payload: Mapping[str, Any], *, at: str | None = None, key: str | None = None) -> str:
        from openkitty_events_mission_write_client import OperationalFactRow

        actor = self.event.actor
        row = OperationalFactRow.from_dict(
            {
                "kind": "operational_fact",
                "mission_id": self.mission_id,
                "wp_id": self.event.wp_id,
                "at": at or now_utc_iso(),
                "actor": dict(actor) if isinstance(actor, Mapping) else actor,
                "payload": dict(payload),
            }
        )
        if row is None:  # the generated reader's answer to an absent body; this one is never absent
            raise ValueError("an operational fact needs a body")
        (event_id,) = write_seam(self.write_location).record_operational_fact(self.mission_id, row, idempotency_key=f"{self.mission_id}:{key or new_attempt_id()}")
        return str(event_id)
