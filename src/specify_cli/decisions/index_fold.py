"""Core's fold of a decision's ledger rows into an ``IndexEntry`` (T008).

Single source of truth for interpreting a decision's served rows
(``DecisionPointOpened`` and the ``DecisionPointResolved`` /
``DecisionPointDeferred`` / ``DecisionPointCanceled`` row that closes it, as
:func:`specify_cli.status.mission_rows.mission_history` serves them, in record
order) as :class:`~specify_cli.decisions.models.IndexEntry` records. Two
consumers share it so they cannot drift into two independent interpretations
of what a decision row means (``contracts/decisions-doctor.md``, "Single fold,
no second reducer"):

- the forward write path (:mod:`specify_cli.decisions.service`) builds the
  OPEN-state entry via :func:`build_opened_entry` and terminal transitions
  via :func:`apply_terminal` -- the exact same assembly the reconciler uses;
- the reconciler (``cli/commands/_decisions_doctor.py``) rebuilds
  ``index.json`` from the Mission's ledger via :func:`fold_rows`, which is
  built from the SAME two functions.

**Known wire-schema limitation (documented, not silently dropped):** the
opening row carries a single ``step_id`` string -- :mod:`specify_cli.
decisions.emit` collapses ``IndexEntry.step_id``/``IndexEntry.slot_key`` into
that one field (``entry.step_id if entry.step_id is not None else
entry.slot_key``). An entry opened via ``slot_key`` therefore reconstructs
with the value in ``step_id`` and ``slot_key=None``; a step_id-opened entry
(the common path) round-trips exactly.

Similarly, ``IndexEntry.summary_json`` is never placed on the wire, so the
fold always yields ``summary_json=None``.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

from kernel.clock import datetime, parse_iso

from specify_cli.decisions.models import (
    ActorType,
    DecisionStatus,
    IndexEntry,
    OriginFlow,
)
from specify_cli.status import MissionRowType

__all__ = [
    "TERMINAL_REOPEN",
    "FoldError",
    "is_allowed_terminal_reopen",
    "build_opened_entry",
    "apply_terminal",
    "DECISION_ROW_TYPES",
    "fold_rows",
    "group_decision_rows",
]


class FoldError(ValueError):
    """Raised when an event sequence cannot be folded into an ``IndexEntry``."""


#: The status each closing row type records, and the payload field naming who closed the decision.
_TERMINAL_ROWS: dict[str, tuple[DecisionStatus, str]] = {
    MissionRowType.DECISION_POINT_RESOLVED.value: (DecisionStatus.RESOLVED, "resolved_by"),
    MissionRowType.DECISION_POINT_DEFERRED.value: (DecisionStatus.DEFERRED, "deferred_by"),
    MissionRowType.DECISION_POINT_CANCELED.value: (DecisionStatus.CANCELED, "canceled_by"),
}

#: The row types of a decision's history, the ones :func:`group_decision_rows` keeps.
DECISION_ROW_TYPES: tuple[MissionRowType, ...] = (
    MissionRowType.DECISION_POINT_OPENED,
    MissionRowType.DECISION_POINT_RESOLVED,
    MissionRowType.DECISION_POINT_DEFERRED,
    MissionRowType.DECISION_POINT_CANCELED,
)
_DECISION_ROW_TYPE_VALUES: frozenset[str] = frozenset(t.value for t in DECISION_ROW_TYPES)


#: The legal terminal-to-terminal reopens of a decision, as ``(current, target)``
#: status values. Core's rule, defined once here (FR-009): the events package
#: carried it as ``DECISION_POINT_TERMINAL_REOPEN`` up to 12.x, and 13.0.0 no
#: longer holds it. The only legal reopen is a deferred decision later being
#: explicitly resolved; resolved and canceled stay terminal (the service's
#: TERMINAL_CONFLICT refusal covers those).
TERMINAL_REOPEN: frozenset[tuple[str, str]] = frozenset({(DecisionStatus.DEFERRED.value, DecisionStatus.RESOLVED.value)})

#: :data:`TERMINAL_REOPEN` as status pairs. Shared by BOTH the write path
#: (:func:`specify_cli.decisions.service._is_allowed_terminal_reopen`
#: delegates here) and the read-side fold below (:func:`_apply_terminal_row`)
#: (#4919), so the two cannot disagree.
_TERMINAL_REOPEN_STATUSES: frozenset[tuple[DecisionStatus, DecisionStatus]] = frozenset(
    (DecisionStatus(current), DecisionStatus(target)) for current, target in TERMINAL_REOPEN
)


def is_allowed_terminal_reopen(current: DecisionStatus, target: DecisionStatus) -> bool:
    """True when a decision already in *current* may still transition to *target*.

    The forward write path calls this to decide whether a terminal-to-terminal
    request is a legal reopen (deferred -> resolved) rather than a conflict;
    the fold below uses the identical rule to decide whether a later closing
    row may follow an earlier one (see :func:`_apply_terminal_row`).
    """
    return (current, target) in _TERMINAL_REOPEN_STATUSES


# ---------------------------------------------------------------------------
# Shared assemblers (used by BOTH the forward path and the fold below)
# ---------------------------------------------------------------------------


def build_opened_entry(
    *,
    decision_id: str,
    origin_flow: OriginFlow,
    step_id: str | None,
    slot_key: str | None,
    input_key: str,
    question: str,
    options: tuple[str, ...],
    created_at: datetime,
    opened_by: str,
    opened_by_type: ActorType,
    mission_id: str,
    mission_slug: str,
) -> IndexEntry:
    """Canonical constructor for a freshly-opened (``OPEN``) ``IndexEntry``.

    The forward write path (:func:`specify_cli.decisions.service.
    open_decision`) calls this directly with the caller's own
    ``step_id``/``slot_key`` (preserving whichever the caller supplied,
    losslessly); :func:`_fold_opened` below calls it with the wire's
    collapsed ``step_id`` and ``slot_key=None`` (see module docstring).
    """
    return IndexEntry(
        decision_id=decision_id,
        origin_flow=origin_flow,
        step_id=step_id,
        slot_key=slot_key,
        input_key=input_key,
        question=question,
        options=tuple(options),
        status=DecisionStatus.OPEN,
        created_at=created_at,
        opened_by=opened_by,
        opened_by_type=opened_by_type,
        mission_id=mission_id,
        mission_slug=mission_slug,
    )


def apply_terminal(
    entry: IndexEntry,
    *,
    status: DecisionStatus,
    final_answer: str | None,
    other_answer: bool,
    rationale: str | None,
    resolved_at: datetime,
    resolved_by: str | None,
    summary_json: dict[str, str] | None,
) -> IndexEntry:
    """Canonical terminal-state transition, shared by
    :func:`specify_cli.decisions.service._terminal_command` and
    :func:`_fold_resolved` below.

    ``summary_json`` is never available on the wire (module docstring), so
    the fold path always passes ``None`` here -- identical to what the
    forward path persists when a caller does not supply one.
    """
    return entry.model_copy(
        update={
            "status": status,
            "final_answer": final_answer,
            "other_answer": other_answer,
            "rationale": rationale,
            "resolved_at": resolved_at,
            "resolved_by": resolved_by,
            "summary_json": summary_json,
        }
    )


# ---------------------------------------------------------------------------
# rows -> IndexEntry fold
# ---------------------------------------------------------------------------


def _typed(served: Any) -> Any:
    """The typed row of one served history item (``MissionHistoryItem.row.actual_instance``)."""
    return served.row.actual_instance


def group_decision_rows(served_rows: Iterable[Any]) -> dict[str, list[Any]]:
    """The served decision rows by ``decision_point_id``, each group in record order; other row types are skipped."""
    grouped: dict[str, list[Any]] = {}
    for served in served_rows:
        row = _typed(served)
        if row is None or row.event_type not in _DECISION_ROW_TYPE_VALUES:
            continue
        grouped.setdefault(row.payload.decision_point_id, []).append(row)
    return grouped


def _opened_entry(openings: Sequence[Any]) -> IndexEntry:
    """The OPEN entry of the decision's opening; several openings must be the same row.

    The writer sends a decision's opening as one keyed write (:mod:`specify_cli.decisions.emit`), so a
    retry adds no second opening. Openings that differ refuse.
    """
    if not openings:
        raise FoldError("no DecisionPointOpened row for the decision")
    first = openings[0]
    if any(o.payload.to_dict() != first.payload.to_dict() for o in openings[1:]):
        raise FoldError("more than one DecisionPointOpened row for one decision_point_id with differing payloads")
    payload = first.payload
    return build_opened_entry(
        decision_id=payload.decision_point_id,
        origin_flow=OriginFlow(payload.origin_flow),
        step_id=payload.step_id,
        slot_key=None,
        input_key=payload.input_key,
        question=payload.question,
        options=tuple(payload.options),
        created_at=parse_iso(payload.state_entered_at),
        opened_by=payload.actor_id,
        opened_by_type=ActorType(payload.actor_type),
        mission_id=first.mission_id,
        mission_slug=payload.mission_slug,
    )


def _apply_terminal_row(entry: IndexEntry, row: Any) -> IndexEntry:
    """Close *entry* with *row*, a closing row that follows it in record order.

    An open decision takes any closing row; a closed one takes only a reopen
    :func:`is_allowed_terminal_reopen` allows (deferred, then resolved).
    """
    status, closer_field = _TERMINAL_ROWS[row.event_type]
    if entry.status is not DecisionStatus.OPEN and not is_allowed_terminal_reopen(entry.status, status):
        raise FoldError(f"a {row.event_type} row follows a decision already {entry.status.value}")
    payload = row.payload
    resolved = status is DecisionStatus.RESOLVED
    return apply_terminal(
        entry,
        status=status,
        final_answer=payload.final_answer if resolved else None,
        other_answer=bool(payload.other_answer) if resolved else False,
        rationale=payload.rationale,
        resolved_at=parse_iso(payload.state_entered_at),
        resolved_by=getattr(payload, closer_field),
        summary_json=None,
    )


def fold_rows(rows: Iterable[Any]) -> IndexEntry:
    """Fold one decision's typed rows, in record order, into its ``IndexEntry``.

    Args:
        rows: the typed rows (``DecisionPointOpenedRow``, ``...ResolvedRow``, ``...DeferredRow``,
            ``...CanceledRow``) of exactly ONE ``decision_point_id``, as the service served them.

    Raises:
        FoldError: no opening, openings that differ, or a closing row the reopen rule does not allow
            after the one before it.
    """
    materialized = list(rows)
    entry = _opened_entry([r for r in materialized if r.event_type == MissionRowType.DECISION_POINT_OPENED.value])
    for row in materialized:
        if row.event_type in _TERMINAL_ROWS:
            entry = _apply_terminal_row(entry, row)
    return entry
