"""A Mission's authoritative progression record: its run rows in the Events ledger.

The Mission's own history is the authority over where its run stands; the clone-local
run journal under ``.kittify/runtime/runs/`` is a reconstructible execution cache, never
the sole authority (Architect ruling of 23 December 2026, Crossroads Undertaking II, A).
Events owns that history: every row is written through the write service and read back
through the read service (:mod:`specify_cli.status.mission_rows`), in the write contract's
own types, so Core keeps no second ledger for ``next``:

* the run begun: ``MissionRunStarted``;
* a step completed, with its result: ``NextStepAutoCompleted``;
* the transition taken: ``NextStepIssued``, from ``from_step`` on ``event`` to ``step_id``,
  or ``MissionRunCompleted`` for the definition's end. The row carries the outcomes of the
  transition's guards, so a replay takes a guarded branch from it and never judges the
  guards again (``engine.recorded_move``). The service checks ``from_step`` against the
  Mission's recorded position, so two performers cannot both take the same step.

Acceptance is not here; it has its own record (``meta.json``'s acceptance).

Two guarantees, each the engine's (:data:`~runtime.next._internal_runtime.engine.ProgressionRecorder`):
an advance's rows are recorded here BEFORE the engine writes its own journal and
cursor, and if they cannot be recorded the advance does not happen
(:class:`ProgressionRecordUnwritable`). And a clone with no run of its own rebuilds the
run from the recorded history (:func:`recorded_run_rows`), instead of silently starting
a new one.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from mission_runtime import MissionArtifactKind, OwnedCheckout, placement_seam
from runtime.next._internal_runtime import RecordedHistoryError
from runtime.next._internal_runtime.schema import MissionRuntimeError
from specify_cli.core.errors import StructuredError
from specify_cli.status import CoreReadCode, MissionRowType, StatusReadRefused, mission_history, record_mission_events

__all__ = [
    "ProgressionRecordUnwritable",
    "ProgressionRecorderCall",
    "progression_recorder",
    "record_run_start",
    "recorded_run_rows",
]

#: The row types a run is rebuilt from.
_RUN_ROW_TYPES = (
    MissionRowType.MISSION_RUN_STARTED,
    MissionRowType.NEXT_STEP_ISSUED,
    MissionRowType.NEXT_STEP_AUTO_COMPLETED,
    MissionRowType.MISSION_RUN_COMPLETED,
)
#: The row types that name the authority the step they leave was left under (its ``role``, ADR-0097 decision 5).
_AUTHORITY_ROW_TYPES = frozenset(_RUN_ROW_TYPES[1:])

_Rows = list[tuple[str, dict[str, Any]]]


class ProgressionRecordUnwritable(MissionRuntimeError):
    """The advance could not be recorded in the Mission's ledger; it was not made.

    ``error_code`` is the refusal's own code when the cause carries one
    (``MISSION_LEDGER_NOT_FOUND``, ``MISSION_STEP_MOVED``, ``EVENTS_SERVICE_UNREACHABLE``, ...).
    """

    error_code = "PROGRESSION_RECORD_UNWRITABLE"

    def __init__(self, mission_slug: str, cause: Exception) -> None:
        super().__init__(f"The progression of {mission_slug} could not be recorded, so nothing was advanced: {cause}")
        if isinstance(cause, StructuredError):
            self.error_code = cause.error_code


class ProgressionHistoryMultipleRuns(RecordedHistoryError):
    """The Mission's ledger holds more than one ``MissionRunStarted``; one run is never chosen silently."""

    error_code = "PROGRESSION_HISTORY_MULTIPLE_RUNS"


class ProgressionRecorderCall:
    """A :data:`~runtime.next._internal_runtime.engine.ProgressionRecorder` that remembers whether it wrote."""

    def __init__(self, record: Callable[[_Rows], None]) -> None:
        self._record = record
        self.recorded = False

    def __call__(self, rows: _Rows) -> None:
        self._record(rows)
        self.recorded = self.recorded or bool(rows)


def _record(repo_root: Path, mission_slug: str, rows: _Rows, *, actor: str, owned: OwnedCheckout | None, expected_previous_event_id: str | None = None) -> None:
    """Record *rows* as one group; any failure raises :class:`ProgressionRecordUnwritable`."""
    try:
        home = placement_seam(repo_root, mission_slug, owned=owned).read_dir(MissionArtifactKind.PRIMARY_METADATA)
        events = [(MissionRowType(event_type), payload) for event_type, payload in rows]
        record_mission_events(home, repo_root, events, actor=actor, expected_previous_event_id=expected_previous_event_id)
    except Exception as exc:
        raise ProgressionRecordUnwritable(mission_slug, exc) from exc


def progression_recorder(
    repo_root: Path,
    mission_slug: str,
    *,
    actor: str,
    owned: OwnedCheckout | None = None,
    authority: Mapping[str, str] | None = None,
) -> ProgressionRecorderCall:
    """The recorder an advance of ``mission_slug`` hands the engine.

    It records the advance's rows as one ordered group, all or nothing. ``authority`` is the
    authority the step left was left under, carried by each row of the advance.
    """

    def record(rows: _Rows) -> None:
        if authority is not None:
            rows = [(kind, {**payload, "authority": dict(authority)} if kind in _AUTHORITY_ROW_TYPES else payload) for kind, payload in rows]
        _record(repo_root, mission_slug, rows, actor=actor, owned=owned)

    return ProgressionRecorderCall(record)


def record_run_start(repo_root: Path, mission_slug: str, row: tuple[str, dict[str, Any]], *, mission_id: str | None, owned: OwnedCheckout | None) -> None:
    """Record a new run's ``MissionRunStarted``, only while the Mission has no run.

    The write names the last row this check saw, so of two performers starting the same
    Mission at once one is refused (``MISSION_ROW_MOVED``) instead of recording a second run.
    """
    try:
        history = mission_history(repo_root, mission_id).rows if mission_id else ()
    except StatusReadRefused as exc:
        raise ProgressionRecordUnwritable(mission_slug, exc) from exc
    if any(item.row.actual_instance.event_type == MissionRowType.MISSION_RUN_STARTED for item in history):
        raise ProgressionRecordUnwritable(mission_slug, RuntimeError("another performer started its run meanwhile; run next again to join it"))
    _record(repo_root, mission_slug, [row], actor="system", owned=owned, expected_previous_event_id=history[-1].event_id if history else None)


def recorded_run_rows(repo_root: Path, mission_slug: str, *, mission_id: str | None) -> _Rows:
    """The recorded rows of the Mission's run, ``(event_type, payload)`` from its ``MissionRunStarted`` on; empty when none.

    A Mission with no ledger has no recorded run. Any other read the service refuses
    propagates (:class:`~specify_cli.status.read_client.StatusReadRefused`): a history that
    could not be read is never reported as one that is not there. More than one
    ``MissionRunStarted`` raises :class:`ProgressionHistoryMultipleRuns`.
    """
    if mission_id is None:
        return []
    try:
        history = mission_history(repo_root, mission_id, _RUN_ROW_TYPES)
    except StatusReadRefused as refused:
        if refused.code is CoreReadCode.LEDGER_NOT_FOUND:
            return []
        raise
    rows = [(str(row.event_type), row.payload.to_dict()) for row in (item.row.actual_instance for item in history.rows)]
    runs = [str(payload["run_id"]) for event_type, payload in rows if event_type == MissionRowType.MISSION_RUN_STARTED]
    if len(runs) > 1:
        raise ProgressionHistoryMultipleRuns(
            f"The ledger of {mission_slug} holds {len(runs)} runs ({', '.join(runs)}): two clones each started the Mission "
            "and their histories were joined. Nothing was advanced; one run is never chosen silently."
        )
    return [row for row in rows if row[1].get("run_id") == runs[0]] if runs else []
