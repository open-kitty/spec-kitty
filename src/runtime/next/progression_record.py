"""A Mission's authoritative progression record: its committed ``mission-events.jsonl``.

The Architect's ruling of 23 December 2026 (Crossroads Undertaking II, A): an
undertaking's progression is recorded in the Mission's committed
``mission-events.jsonl``; the clone-local run journal under
``.kittify/runtime/runs/`` may remain a reconstructible execution cache, never
the sole authority. The record reuses the Events library's ``mission_next``
payload contracts, whose semantics fit each fact the run engine states:

* a step issued: ``NextStepIssued``;
* the question an issued step leaves open, and the declared event that answered
  it: ``DecisionInputRequested`` (its ``options`` are the step's declared
  events) and ``DecisionInputAnswered``;
* a step completed with its result: ``NextStepAutoCompleted``;
* the step transition taken (from step, to step, event; FR-006, plan D1): the
  step left is the ``NextStepAutoCompleted``, the event the ``DecisionInputAnswered``
  written with it (none: ``next``), and the step gone to the ``NextStepIssued`` that
  follows it, or ``MissionRunCompleted`` for the definition's end. Where guards chose
  the transition, a replay takes it from these rows and never judges the guards again
  (``engine.recorded_transition_target``). The guards' outcomes are not recorded: the
  ``mission_next`` payloads are closed (``extra="forbid"``) and Events has no carrier
  for them yet (spec-kitty-events #393, with #390);
* the definition's terminal reached: ``MissionRunCompleted``; and the run begun:
  ``MissionRunStarted``.

Acceptance is not here; it has its own record (``meta.json``'s acceptance).

Two guarantees, each the engine's (:data:`~runtime.next._internal_runtime.engine.ProgressionRecorder`):
an advance's rows are appended here BEFORE the engine writes its own journal and
cursor, and if they cannot be appended the advance does not happen
(:class:`ProgressionRecordUnwritable`). And a clone that holds the committed
history but no run of its own rebuilds that run from it
(:func:`recorded_run_rows`), instead of silently starting a new history.

Rows use the log's existing envelope (``type``, ``timestamp``, ``mission``,
``payload``); the payload is the canonical Events model, dumped. ``next`` writes
no other row there (``MissionNextInvoked`` is retired, Decision Moment
01MASGC7MC7G20RYWWD1AMAYW4); rows an earlier release wrote are skipped.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from kernel.clock import now_utc_iso
from kernel.event_log_append import append_event_log_lines
from mission_runtime import MissionArtifactKind, OwnedCheckout, placement_seam
from runtime.next._internal_runtime import RecordedHistoryError
from runtime.next._internal_runtime.schema import MissionRuntimeError
from specify_cli.mission_v1.events import MISSION_EVENTS_FILE as _MISSION_EVENTS_FILE
from specify_cli.mission_v1.events import mission_event_log_commit_refusal
from spec_kitty_events.mission_next import MISSION_NEXT_EVENT_TYPES, MISSION_RUN_STARTED

__all__ = [
    "ProgressionRecordUnwritable",
    "ProgressionRecorderCall",
    "progression_recorder",
    "recorded_run_rows",
    "run_rows_from_log",
]


#: The Mission's committed event log; its one authority is ``specify_cli.mission_v1.events``.
_LOG_NAME: str = str(_MISSION_EVENTS_FILE)


class ProgressionRecordUnwritable(MissionRuntimeError):
    """The Mission's progression record could not be appended; the advance was not made."""

    error_code = "PROGRESSION_RECORD_UNWRITABLE"


class ProgressionRecordUncommittable(ProgressionRecordUnwritable):
    """The record could be appended but never committed where it is written (the commit door refuses); not advanced."""

    error_code = "PROGRESSION_RECORD_UNCOMMITTABLE"


class ProgressionRecordMalformed(RecordedHistoryError):
    """The Mission's log holds a line that is not a JSON object (a conflict marker, a torn write); never skipped."""

    error_code = "PROGRESSION_RECORD_MALFORMED"


class ProgressionHistoryMultipleRuns(RecordedHistoryError):
    """The Mission's record holds more than one ``MissionRunStarted`` (two clones' histories merged); never guessed at."""

    error_code = "PROGRESSION_HISTORY_MULTIPLE_RUNS"


def _write_log(repo_root: Path, mission_slug: str, owned: OwnedCheckout | None) -> Path:
    """Where the record is appended: the Mission's status-state directory (coordination-aware)."""
    return placement_seam(repo_root, mission_slug, owned=owned).write_dir(MissionArtifactKind.STATUS_STATE).path / _LOG_NAME


def _read_log_text(repo_root: Path, mission_slug: str, owned: OwnedCheckout | None, surface: Any = None) -> str:
    """The record's text at the Mission's one status read source (ADR 2026-11-06-2); ``""`` when absent.

    The door decides the source: a Mission directory in a checkout, or a committed ref
    (an unmaterialized coordination worktree reads its coordination branch).
    """
    from specify_cli.coordination import status_service
    from specify_cli.status import resolve_status_read

    if surface is None:
        surface = resolve_status_read(repo_root, mission_slug, owned=owned)
    if surface.path is not None:
        log = surface.path / _LOG_NAME
        return log.read_text(encoding="utf-8") if log.is_file() else ""
    assert surface.ref is not None
    read = status_service.read_status_ref(surface.repo_root, surface.ref, f"kitty-specs/{surface.mission_dir_name}/{_LOG_NAME}")
    return "" if read.data is None else read.data.decode("utf-8", errors="replace")


class ProgressionRecorderCall:
    """A :data:`~runtime.next._internal_runtime.engine.ProgressionRecorder` that remembers whether it wrote.

    ``recorded`` is true once a row was appended, so the caller knows the
    operation produced progression that must reach a commit.
    """

    def __init__(self, record: Callable[[list[tuple[str, dict[str, Any]]]], None]) -> None:
        self._record = record
        self.recorded = False

    def __call__(self, rows: list[tuple[str, dict[str, Any]]]) -> None:
        self._record(rows)
        self.recorded = self.recorded or bool(rows)


def progression_recorder(
    repo_root: Path,
    mission_slug: str,
    mission_type: str,
    *,
    mission_id: str | None,
    owned: OwnedCheckout | None = None,
) -> ProgressionRecorderCall:
    """The recorder an advance of ``mission_slug`` hands the engine.

    It appends each row, naming the Mission (``mission_id``, ``mission_slug``)
    where the engine left them unset, in one locked append. Any failure to
    resolve the log or append to it raises :class:`ProgressionRecordUnwritable`.
    """

    def record(rows: list[tuple[str, dict[str, Any]]]) -> None:
        try:
            location = placement_seam(repo_root, mission_slug, owned=owned).write_dir(MissionArtifactKind.STATUS_STATE)
            log = location.path / _LOG_NAME
        except Exception as exc:
            raise ProgressionRecordUnwritable(
                f"The progression record of {mission_slug} ({_LOG_NAME}) has no place to be written, so nothing was advanced: {type(exc).__name__}: {exc}"
            ) from exc
        # An owned checkout commits its own changeset; every other caller's log is committed
        # through the commit door, which is asked first: a record that could never be
        # committed is never written, and the progression is refused (Operator ruling,
        # 23 Dec 2026: a working-copy row is not durable Mission history).
        refusal = None if owned is not None else mission_event_log_commit_refusal(repo_root, mission_slug, log, location.surface_root)
        if refusal is not None:
            raise ProgressionRecordUncommittable(
                f"The progression record of {mission_slug} ({log}) could not be committed where it is written, so nothing was advanced: "
                f"{refusal.rstrip('.')}. Record the Mission on a branch its writes may reach: a Mission created by "
                "`spec-kitty agent mission create` works on its own topic branch, and `--commit-to-target` lets a "
                "single_branch Mission's writes reach its own target."
            )
        try:
            lines = [
                json.dumps(
                    {
                        "type": event_type,
                        "timestamp": now_utc_iso(),
                        "mission": mission_type,
                        "payload": {**payload, "mission_id": payload.get("mission_id") or mission_id, "mission_slug": payload.get("mission_slug") or mission_slug},
                    },
                    sort_keys=True,
                )
                for event_type, payload in rows
            ]
            append_event_log_lines(log, lines)
        except Exception as exc:
            raise ProgressionRecordUnwritable(
                f"The progression record of {mission_slug} ({_LOG_NAME}) could not be written, so nothing was advanced: {type(exc).__name__}: {exc}"
            ) from exc

    return ProgressionRecorderCall(record)


def recorded_run_rows(
    repo_root: Path,
    mission_slug: str,
    *,
    mission_id: str | None,
    owned: OwnedCheckout | None = None,
    for_write: bool = False,
    surface: Any = None,
) -> list[tuple[str, dict[str, Any]]]:
    """The recorded rows of the Mission's latest run, from its ``MissionRunStarted`` on; empty when none.

    Only progression rows (the Events ``mission_next`` types) of this Mission are
    read: other rows of the log (an earlier release's ``MissionNextInvoked``), rows of another
    Mission and blank lines are skipped. A missing log means no recorded history.

    Two refusals, both :class:`~runtime.next._internal_runtime.engine.RecordedHistoryError`
    subclasses, so a caller that reports a coded refusal for a history that does not
    replay reports these the same way:

    * a line that is not a JSON object (a merge's conflict markers, a torn write)
      raises :class:`ProgressionRecordMalformed` (``PROGRESSION_RECORD_MALFORMED``);
    * more than one ``MissionRunStarted`` of this Mission (two clones' histories
      unioned by the ``mission-events.jsonl`` merge driver) raises
      :class:`ProgressionHistoryMultipleRuns` (``PROGRESSION_HISTORY_MULTIPLE_RUNS``).

    A valid single-run log returns exactly what it did before these refusals.

    ``for_write``: the caller is about to record (a run start); the log is read
    where it will be written, through the write seam, which materializes a
    coordination worktree the way the record's own append would, so a run is
    never started beside a committed history it could not see. A read-only caller
    (a query) reads through the status read door, a checkout or a committed ref,
    and answers "no history" when the door cannot answer, writing nothing. A
    caller that already holds the door's answer passes it as ``surface``.
    """
    if for_write:
        try:
            text = _write_log(repo_root, mission_slug, owned).read_text(encoding="utf-8")
        except (OSError, ValueError):
            text = ""
    else:
        try:
            text = _read_log_text(repo_root, mission_slug, owned, surface)
        except Exception:  # noqa: BLE001 -- a read-only caller writes nothing; a door that cannot answer is "no history here"
            return []
    return run_rows_from_log(text, mission_slug, mission_id=mission_id)


def run_rows_from_log(text: str, mission_slug: str, *, mission_id: str | None) -> list[tuple[str, dict[str, Any]]]:
    """The latest run's progression rows of ``mission_slug`` in the log ``text`` (see :func:`recorded_run_rows`)."""
    rows: list[tuple[str, dict[str, Any]]] = []
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            entry = None
        if not isinstance(entry, dict):
            raise ProgressionRecordMalformed(
                f"Line {number} of the progression record of {mission_slug} ({_LOG_NAME}) is not a JSON object "
                f"({line[:40]!r}); a merge left conflict markers or a write was torn. Nothing was read or advanced. "
                "Resolve the file to one JSON object per line (the `spec-kitty merge-driver-mission-events` merge "
                "driver unions both sides' rows), commit it, then run next again."
            )
        if entry.get("type") not in MISSION_NEXT_EVENT_TYPES:
            continue
        payload = entry.get("payload")
        if not isinstance(payload, dict) or not _names_mission(payload, mission_slug, mission_id):
            continue
        rows.append((str(entry["type"]), payload))
    starts = [index for index, (event_type, _payload) in enumerate(rows) if event_type == MISSION_RUN_STARTED]
    if not starts:
        return []
    if len(starts) > 1:
        runs = ", ".join(str(rows[index][1].get("run_id")) for index in starts)
        raise ProgressionHistoryMultipleRuns(
            f"The progression record of {mission_slug} ({_LOG_NAME}) holds {len(starts)} runs ({runs}): two clones "
            "each started or advanced the Mission and their records were merged. Nothing was advanced; one run is "
            "never chosen silently. Keep one run's rows in mission-events.jsonl (remove the other's, its "
            "MissionRunStarted included), commit it, remove .kittify/runtime, then run next again."
        )
    latest = rows[starts[-1] :]
    run_id = latest[0][1].get("run_id")
    return [row for row in latest if row[1].get("run_id") == run_id]


def _names_mission(payload: dict[str, Any], mission_slug: str, mission_id: str | None) -> bool:
    if mission_id is not None and payload.get("mission_id") is not None:
        return bool(payload.get("mission_id") == mission_id)
    return bool(payload.get("mission_slug") == mission_slug)
