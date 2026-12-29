"""Decision Point rows, written to the Mission's ledger through the Events services.

A decision's opening is one ``DecisionPointOpened`` row; its close is one ``DecisionPointResolved``,
``DecisionPointDeferred`` or ``DecisionPointCanceled`` row (Events 13: a deferral and a cancellation
are their own row types). Rows go through
the status facade's ``record_mission_event`` (the Mission-level writers' one door), each payload is the generated client's
model for its row type, and the service mints the row's ``event_id``.

**Each row is one keyed write whose rows are fixed by the decisions index.** The
``Idempotency-Key`` is ``<mission_id>:<decision_id>:<event_type>`` and the row is built from the index
entry alone: ``at`` and ``state_entered_at`` are the entry's ``created_at`` (opening) or
``resolved_at`` (close), never the current clock. So re-sending a decision's row after an interrupted
command is answered with the first write's id, and appends nothing, when that write landed, and
appends the row once when it did not. The service recognises the retry; Core never reads the ledger
to find out.

Values applied when the IndexEntry doesn't supply a value:
    - ``phase``:        ``entry.origin_flow.value.upper()``   (e.g. "SPECIFY")
    - ``run_id``:       ``decision_id``                       (no run context in V1)
    - ``actor_type``:   ``"human"``
    - ``mission_type``: the Mission Type recorded in ``meta.json`` (never assumed)
    - ``step_id`` (wire): ``entry.step_id`` if set, else ``entry.slot_key``
    - ``rationale`` of a deferral or cancellation: ``"no rationale"`` when the entry records none

Public API:
    emit_decision_opened(repo_root, mission_slug, *, decision_id, entry, actor) -> str
    emit_decision_resolved(repo_root, mission_slug, *, decision_id, entry, actor) -> str
"""

from __future__ import annotations

from mission_runtime import MissionArtifactKind, OwnedCheckout, placement_seam
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kernel.mission_type_key import read_mission_type
from specify_cli.core.paths import MissionMetaReadError, load_meta_fail_closed
from specify_cli.decisions.models import DecisionError, DecisionErrorCode, DecisionStatus, IndexEntry

if TYPE_CHECKING:
    from specify_cli.status import MissionRowType

__all__ = [
    "ORIGIN_SURFACE",
    "emit_decision_opened",
    "emit_decision_resolved",
    "terminal_row_type",
]

#: The surface every decision Core opens comes from (the contract's ``origin_surface`` value).
ORIGIN_SURFACE = "planning_interview"
#: The kind of actor that opens a decision (the contract's ``actor_type`` value).
_ACTOR_TYPE = "human"
#: The ``terminal_outcome`` a ``DecisionPointResolved`` row carries (always ``resolved`` under Events 13).
_RESOLVED_OUTCOME = "resolved"
#: A deferral or cancellation needs a rationale on the wire; the entry may record none.
_NO_RATIONALE = "no rationale"

#: The row that closes a decision, by the status the index entry records (the contract's ``event_type`` values).
_TERMINAL_ROW_TYPES: dict[DecisionStatus, str] = {
    DecisionStatus.RESOLVED: "DecisionPointResolved",
    DecisionStatus.DEFERRED: "DecisionPointDeferred",
    DecisionStatus.CANCELED: "DecisionPointCanceled",
}
_OPENED_ROW_TYPE = "DecisionPointOpened"


def terminal_row_type(status: DecisionStatus) -> MissionRowType:
    """The row type that records a decision closing in *status* (``KeyError`` for ``OPEN``).

    Function-local import: ``decisions.emit`` sits on the ``charter`` command's cold-import path
    (tests/architectural/test_cold_import_status_boundary.py, #1461).
    """
    from specify_cli.status import MissionRowType

    return MissionRowType(_TERMINAL_ROW_TYPES[status])


def _primary_dir(repo_root: Path, mission_slug: str, *, owned: OwnedCheckout | None) -> Path:
    primary_dir: Path = placement_seam(repo_root, mission_slug, owned=owned).read_dir(MissionArtifactKind.PRIMARY_METADATA)
    return primary_dir


def recorded_mission_type(repo_root: Path, mission_slug: str, *, owned: OwnedCheckout | None = None) -> str:
    """Return the Mission Type recorded in the Mission's ``meta.json``.

    Decision rows carry the Mission's own type; none is assumed. A Mission
    whose ``meta.json`` records no type (a legacy Mission that was never
    backfilled) is refused with ``MISSION_NOT_FOUND`` naming the backfill.
    """
    try:
        meta = load_meta_fail_closed(_primary_dir(repo_root, mission_slug, owned=owned))
    except MissionMetaReadError as exc:
        raise DecisionError(
            code=DecisionErrorCode.MISSION_NOT_FOUND,
            details={"mission_slug": mission_slug},
            message=f"Failed to read meta.json for mission {mission_slug!r}: {exc}",
        ) from exc
    mission_type = read_mission_type(meta) if meta is not None else None
    if mission_type is None:
        raise DecisionError(
            code=DecisionErrorCode.MISSION_NOT_FOUND,
            details={"mission_slug": mission_slug, "reason": "mission_type_unrecorded"},
            message=(
                f"Mission {mission_slug!r} records no Mission Type in its meta.json, so its decision events "
                "cannot name one, and Spec Kitty does not assume one. Nothing was written. A Mission that still "
                "carries the legacy `mission` field gets it from `spec-kitty migrate backfill-mission-type`. Otherwise record "
                "the definition it was planned under with `spec-kitty mission-type record <mission> <definition>`, then "
                "run `spec-kitty doctor mission-state --fix`, which takes the Mission Type from that record."
            ),
        )
    return mission_type


def _record(
    repo_root: Path,
    mission_slug: str,
    event_type: MissionRowType,
    payload: dict[str, Any],
    *,
    decision_id: str,
    at: str,
    actor: str,
    owned: OwnedCheckout | None,
) -> str:
    """Send one decision row as its own keyed write; the row's ``event_id`` (the first write's, on a retry)."""
    from specify_cli.mission_metadata import resolve_mission_identity
    from specify_cli.status import record_mission_event

    feature_dir = _primary_dir(repo_root, mission_slug, owned=owned)
    mission_id = resolve_mission_identity(feature_dir).mission_id
    key = f"{mission_id}:{decision_id}:{event_type.value}"
    event_id: str = record_mission_event(feature_dir, repo_root, event_type, payload, actor=actor, at=at, idempotency_key=key)
    return event_id


def emit_decision_opened(
    repo_root: Path,
    mission_slug: str,
    *,
    decision_id: str,
    entry: IndexEntry,
    actor: str,
    owned: OwnedCheckout | None = None,
) -> str:
    """Record the ``DecisionPointOpened`` row of *entry*; returns the row's ``event_id``.

    Sending it again for the same entry is the same keyed write (module docstring).
    """
    at = entry.created_at.isoformat()
    payload: dict[str, Any] = {
        "origin_surface": ORIGIN_SURFACE,
        "decision_point_id": decision_id,
        "run_id": decision_id,  # default: use decision_id as run_id in V1
        "mission_slug": entry.mission_slug,
        "mission_type": recorded_mission_type(repo_root, mission_slug, owned=owned),
        "phase": entry.origin_flow.value.upper(),
        "origin_flow": entry.origin_flow.value,
        "question": entry.question,
        "options": list(entry.options),
        "input_key": entry.input_key,
        "step_id": entry.step_id if entry.step_id is not None else (entry.slot_key or ""),
        "actor_id": actor,
        "actor_type": _ACTOR_TYPE,
        "state_entered_at": at,
    }
    from specify_cli.status import MissionRowType

    return _record(repo_root, mission_slug, MissionRowType(_OPENED_ROW_TYPE), payload, decision_id=decision_id, at=at, actor=actor, owned=owned)


def _terminal_payload(entry: IndexEntry, *, decision_id: str, mission_type: str, closed_by: str, at: str) -> dict[str, Any]:
    common: dict[str, Any] = {
        "origin_surface": ORIGIN_SURFACE,
        "decision_point_id": decision_id,
        "run_id": decision_id,
        "mission_slug": entry.mission_slug,
        "mission_type": mission_type,
        "state_entered_at": at,
    }
    if entry.status is DecisionStatus.RESOLVED:
        return {
            **common,
            "terminal_outcome": _RESOLVED_OUTCOME,
            "final_answer": entry.final_answer or "",
            "other_answer": entry.other_answer,
            "rationale": entry.rationale,
            "resolved_by": closed_by,
        }
    closer = "deferred_by" if entry.status is DecisionStatus.DEFERRED else "canceled_by"
    return {**common, "rationale": entry.rationale or _NO_RATIONALE, closer: closed_by}


def emit_decision_resolved(
    repo_root: Path,
    mission_slug: str,
    *,
    decision_id: str,
    entry: IndexEntry,
    actor: str,
    owned: OwnedCheckout | None = None,
) -> str:
    """Record the row that closes *entry* in its status (resolved, deferred or canceled); returns its ``event_id``.

    *entry* is the index entry AFTER the terminal state was applied. The closer is
    ``entry.resolved_by``, else *actor*; the row's time is ``entry.resolved_at``.
    """
    if entry.resolved_at is None:
        raise ValueError(f"decision {decision_id!r} records no resolved_at, so its terminal row has no time")
    at = entry.resolved_at.isoformat()
    payload = _terminal_payload(
        entry,
        decision_id=decision_id,
        mission_type=recorded_mission_type(repo_root, mission_slug, owned=owned),
        closed_by=entry.resolved_by or actor,
        at=at,
    )
    return _record(repo_root, mission_slug, terminal_row_type(entry.status), payload, decision_id=decision_id, at=at, actor=actor, owned=owned)
