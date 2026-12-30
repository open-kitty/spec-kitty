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
  guards again (``engine.recorded_move``).

Two performers cannot both leave the same step. The service checks ``from_step`` only on the
rows that move the Mission, not on a ``failed`` or ``blocked`` report, so every advance also
names the last row it was decided on (:func:`progression_recorder`).

Acceptance is not here; it has its own record (``meta.json``'s acceptance).

Two guarantees, each the engine's (:data:`~runtime.next._internal_runtime.engine.ProgressionRecorder`):
an advance's rows are recorded here BEFORE the engine writes its own journal and
cursor, and if they cannot be recorded the advance does not happen
(:class:`ProgressionRecordUnwritable`). And a clone with no run of its own rebuilds the
run from the recorded history (:func:`recorded_run_rows`), instead of silently starting
a new one.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any

from ulid import ULID

from mission_runtime import MissionArtifactKind, OwnedCheckout, placement_seam
from runtime.next._internal_runtime import RecordedHistoryError
from runtime.next._internal_runtime.engine import StepTransitionNoGuardPassesError, journal_holds, refused_transition_row
from runtime.next._internal_runtime.schema import MissionRuntimeError
from specify_cli.core.errors import StructuredError
from specify_cli.mission_metadata import resolve_mission_identity
from specify_cli.status import CoreWriteCode, MissionRowType, StatusReadRefused, StatusWriteRefused, mission_history, record_mission_events

__all__ = [
    "ProgressionOutcomeUnknown",
    "ProgressionRecordUnwritable",
    "ProgressionRecorderCall",
    "progression_recorder",
    "record_run_start",
    "record_refused_transition",
    "recorded_run_rows",
    "result_for_an_earlier_step",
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

#: How often an advance is sent again after a row that is not the run's (a decision, say) was recorded meanwhile.
_MAX_TAIL_READS = 3

_Rows = list[tuple[str, dict[str, Any]]]


class ProgressionRecordUnwritable(MissionRuntimeError):
    """The advance could not be recorded in the Mission's ledger; it was not made.

    ``error_code`` is the refusal's own code when the cause carries one
    (``MISSION_LEDGER_NOT_FOUND``, ``MISSION_STEP_MOVED``, ``EVENTS_SERVICE_UNREACHABLE``, ...).
    """

    error_code = "PROGRESSION_RECORD_UNWRITABLE"

    def __init__(self, mission_slug: str, cause: Exception) -> None:
        super().__init__(self._message(mission_slug, cause))
        if isinstance(cause, StructuredError):
            self.error_code = cause.error_code

    @staticmethod
    def _message(mission_slug: str, cause: Exception) -> str:
        return f"The progression of {mission_slug} could not be recorded, so nothing was advanced: {cause}"


class ProgressionOutcomeUnknown(ProgressionRecordUnwritable):
    """The write service never answered, and the ledger does not (yet) show the advance: it may still be recorded.

    A caller that repeats its result would report it for whatever step the Mission stands at then,
    so the message sends it to a ``next`` without a result first.
    """

    @staticmethod
    def _message(mission_slug: str, cause: Exception) -> str:
        return (
            f"Whether {mission_slug} was advanced is unknown: {cause}\n"
            f"Do not repeat the result yet. Run `spec-kitty next --mission {mission_slug}` without a result first: it says where the Mission stands."
        )


def result_for_an_earlier_step(mission_slug: str) -> ProgressionRecordUnwritable:
    """The refusal of a result reported by a clone that last handed out a step the Mission has left."""
    return ProgressionRecordUnwritable(
        mission_slug,
        StatusWriteRefused(
            CoreWriteCode.MISSION_STEP_MOVED,
            "the Mission has moved on since this clone last handed out a step, so the result may be for a step it already left. "
            f"Run `spec-kitty next --mission {mission_slug}` without a result to see where it stands, and report a result only for that step.",
        ),
    )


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


def _mission_home(repo_root: Path, mission_slug: str, owned: OwnedCheckout | None) -> Path:
    return placement_seam(repo_root, mission_slug, owned=owned).read_dir(MissionArtifactKind.PRIMARY_METADATA)


def _record(repo_root: Path, mission_slug: str, home: Path, rows: _Rows, *, actor: str, expected_previous_event_id: str | None) -> None:
    """Record *rows* as one group after the row *expected_previous_event_id* names.

    When the service never answered, the ledger is read back: rows under this write's own key
    mean it was recorded, and the advance goes on. Without them the outcome is unknown
    (:class:`ProgressionOutcomeUnknown`), because the request may still arrive.
    """
    mission_id = resolve_mission_identity(home).mission_id
    key = f"{mission_id}:{ULID()}"
    events = [(MissionRowType(event_type), payload) for event_type, payload in rows]
    try:
        record_mission_events(home, repo_root, events, actor=actor, idempotency_key=key, expected_previous_event_id=expected_previous_event_id)
    except StatusWriteRefused as exc:
        if not exc.outcome_unknown:
            raise
        if not (mission_id and _was_recorded(repo_root, mission_id, key, len(rows))):
            raise ProgressionOutcomeUnknown(mission_slug, exc) from exc


def _was_recorded(repo_root: Path, mission_id: str, key: str, count: int) -> bool:
    """Whether the ledger holds all *count* rows written under *key*; a ledger that cannot be read shows none."""
    try:
        history = mission_history(repo_root, mission_id).rows
    except StatusReadRefused:
        return False
    return len([item for item in history if item.idempotency_key == key]) == count


def _record_after_the_cache(repo_root: Path, mission_slug: str, run_dir: Path, rows: _Rows, *, actor: str, owned: OwnedCheckout | None) -> None:
    """Record *rows* only while the ledger holds exactly the run *run_dir* was planned from.

    The write names the last row that check read, so nothing another performer records in between
    is overlooked: the service refuses, and the check is made again. A row that is not the run's
    leaves the plan as good as it was; one that is refuses ``MISSION_STEP_MOVED``.
    """
    home = _mission_home(repo_root, mission_slug, owned)
    mission_id = resolve_mission_identity(home).mission_id
    for attempt in range(1, _MAX_TAIL_READS + 1):
        history = mission_history(repo_root, mission_id).rows if mission_id else ()
        if mission_id and not journal_holds(run_dir, _run_rows(mission_slug, history)):
            raise StatusWriteRefused(
                CoreWriteCode.MISSION_STEP_MOVED,
                "another performer moved the Mission since this command read it. "
                f"Run `spec-kitty next --mission {mission_slug}` without a result to see where it stands.",
            )
        try:
            _record(repo_root, mission_slug, home, rows, actor=actor, expected_previous_event_id=history[-1].event_id if history else None)
        except StatusWriteRefused as exc:
            if exc.code is not CoreWriteCode.MISSION_ROW_MOVED or attempt == _MAX_TAIL_READS:
                raise
        else:
            return


def progression_recorder(
    repo_root: Path,
    mission_slug: str,
    run_dir: Path,
    *,
    actor: str,
    owned: OwnedCheckout | None = None,
    authority: Mapping[str, str] | None = None,
) -> ProgressionRecorderCall:
    """The recorder an advance of ``mission_slug`` hands the engine.

    It records the advance's rows as one ordered group, all or nothing, and only on top of the
    progression the run in *run_dir* holds: the engine calls it under the run's cursor lock, with
    rows planned from that run, so a report from a performer the Mission has left behind is
    refused whatever its result. ``authority`` is the
    authority the step left was left under, carried by each row of the advance.
    """

    def record(rows: _Rows) -> None:
        if authority is not None:
            rows = [(kind, {**payload, "authority": dict(authority)} if kind in _AUTHORITY_ROW_TYPES else payload) for kind, payload in rows]
        try:
            _record_after_the_cache(repo_root, mission_slug, run_dir, rows, actor=actor, owned=owned)
        except ProgressionRecordUnwritable:
            raise
        except Exception as exc:
            raise ProgressionRecordUnwritable(mission_slug, exc) from exc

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
    try:
        home = _mission_home(repo_root, mission_slug, owned)
        _record(repo_root, mission_slug, home, [row], actor="system", expected_previous_event_id=history[-1].event_id if history else None)
    except ProgressionRecordUnwritable:
        raise
    except Exception as exc:
        raise ProgressionRecordUnwritable(mission_slug, exc) from exc


def record_refused_transition(repo_root: Path, mission_slug: str, run_id: str, refusal: Exception, *, actor: str, owned: OwnedCheckout | None) -> None:
    """Record that ``next`` refused to leave a step because none of its guards passed; any other *refusal* records nothing.

    The row moves nothing, so it names no expected last row.
    """
    row = refused_transition_row(run_id, actor, refusal) if isinstance(refusal, StepTransitionNoGuardPassesError) else None
    if row is not None:
        event_type, payload = row
        record_mission_events(_mission_home(repo_root, mission_slug, owned), repo_root, [(MissionRowType(event_type), payload)], actor=actor)


def recorded_run_rows(repo_root: Path, mission_slug: str, *, mission_id: str | None) -> _Rows:
    """The recorded rows of the Mission's run, ``(event_type, payload)`` from its ``MissionRunStarted`` on; empty when none.

    A read the service refuses propagates (:class:`~specify_cli.status.read_client.StatusReadRefused`),
    a missing ledger (``MISSION_LEDGER_NOT_FOUND``) included: neither is ever reported as an empty
    history. More than one ``MissionRunStarted`` raises :class:`ProgressionHistoryMultipleRuns`.
    """
    return _run_rows(mission_slug, mission_history(repo_root, mission_id, _RUN_ROW_TYPES).rows) if mission_id is not None else []


def _run_rows(mission_slug: str, history: Iterable[Any]) -> _Rows:
    """The run's rows among the served *history* items, ``(event_type, payload)``, from its ``MissionRunStarted`` on."""
    served = (item.row.actual_instance for item in history)
    rows = [(str(row.event_type), row.payload.to_dict()) for row in served if row.event_type in _RUN_ROW_TYPES]
    runs = [str(payload["run_id"]) for event_type, payload in rows if event_type == MissionRowType.MISSION_RUN_STARTED]
    if len(runs) > 1:
        raise ProgressionHistoryMultipleRuns(
            f"The ledger of {mission_slug} holds {len(runs)} runs ({', '.join(runs)}): two clones each started the Mission "
            "and their histories were joined. Nothing was advanced; one run is never chosen silently."
        )
    return [row for row in rows if row[1].get("run_id") == runs[0]] if runs else []
