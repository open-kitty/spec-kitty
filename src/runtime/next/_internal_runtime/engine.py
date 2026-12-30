"""Mission run engine for deterministic `next()` progression."""

# Internalized from spec-kitty-runtime 0.4.3 as part of
# `shared-package-boundary-cutover-01KQ22DS` (mission). See
# `runtime-standalone-package-retirement-01KQ20Z8` for the upstream
# public-API inventory.
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import tempfile
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

import yaml
from pydantic import BaseModel, ConfigDict

from kernel.event_log_append import append_event_log_lines
from kernel.clock import now_utc_iso
from runtime.next.run_lock import run_cursor_lock
from runtime.next._internal_runtime.events import (
    MISSION_RUN_COMPLETED,
    STEP_TRANSITION_REFUSED,
    MISSION_RUN_STARTED,
    NEXT_STEP_AUTO_COMPLETED,
    NEXT_STEP_ISSUED,
    NullEmitter,
    RowPayload,
    RuntimeEventEmitter,
)
from runtime.next._internal_runtime.planner import plan_next
from runtime.next._internal_runtime.schema import (
    DEFAULT_EVENT,
    END,
    ContextType,
    MissionPolicySnapshot,
    MissionRunSnapshot,
    MissionRuntimeError,
    MissionTemplate,
    NextDecision,
    PromptTransition,
    effective_transitions,
    load_mission_template_file,
)


ResultType = Literal["success", "failed", "blocked"]


class TransitionEventError(MissionRuntimeError):
    """A reported event does not select exactly one transition of the issued step; nothing was written."""

    error_code = "NEXT_EVENT_INVALID"


class TransitionEventRequiredError(TransitionEventError):
    """The issued step declares only evented transitions and the result named none."""

    error_code = "NEXT_EVENT_REQUIRED"


class TransitionEventNotDeclaredError(TransitionEventError):
    """The result named an event the issued step does not declare (or named one with no step issued)."""

    error_code = "NEXT_EVENT_NOT_DECLARED"


class StepTransitionNoGuardPassesError(TransitionEventError):
    """Of the issued step's transitions on the reported event, none has guards that all pass.

    ``step_id``, ``event`` and ``outcomes`` (every guard judged, as :attr:`GuardVerdict.outcomes`)
    say what was refused, for :func:`refused_transition_row`.
    """

    error_code = "STEP_TRANSITION_NO_GUARD_PASSES"

    def __init__(self, message: str, *, step_id: str, event: str | None, outcomes: tuple[dict[str, Any], ...] = ()) -> None:
        super().__init__(message)
        self.step_id, self.event, self.outcomes = step_id, event, outcomes


class StepTransitionAmbiguousError(TransitionEventError):
    """Of the issued step's transitions on the reported event, more than one has guards that all pass."""

    error_code = "STEP_TRANSITION_AMBIGUOUS"


#: Chooses the transition a completed step takes among its candidates: the transitions of
#: ``step_id`` on ``event`` (``None``: on no event), in authored order, at least one guarded.
#: It returns the one taken, or raises a :class:`TransitionEventError` naming why none is,
#: before anything is written. A live advance builds it with :func:`choose_by_guards` from the
#: :data:`TransitionGuardCheck` its caller injects (``runtime_bridge_engine``, which holds the
#: facts guards read); a replay uses one that reads the record instead.
TransitionChooser = Callable[[str, str | None, tuple[PromptTransition, ...]], PromptTransition]


@dataclass(frozen=True)
class GuardVerdict:
    """How the guards of one transition judged it."""

    #: What keeps the transition from being taken; empty when every blocking guard on it passes.
    refusals: tuple[str, ...] = ()
    #: Each guard's outcome in the write contract's ``GuardOutcome`` shape, recorded with the transition taken, or with its refusal.
    outcomes: tuple[dict[str, Any], ...] = ()


#: Judges one guarded transition for :func:`choose_by_guards`.
TransitionGuardCheck = Callable[[str, str | None, PromptTransition], GuardVerdict]


def _guards_not_evaluated(_step_id: str, _event: str | None, transition: PromptTransition) -> GuardVerdict:
    """A caller that injects no guard check cannot show a guarded transition passes, so it does not."""
    names = ", ".join(guard.ref for guard in transition.guards)
    return GuardVerdict(refusals=(f"its guards ({names}) were not evaluated by this caller",))


def choose_by_guards(check: TransitionGuardCheck) -> TransitionChooser:
    """The chooser that takes the one candidate whose guards pass under ``check``.

    An unguarded candidate passes. None passing raises :class:`StepTransitionNoGuardPassesError`,
    more than one :class:`StepTransitionAmbiguousError`; each names the step, the event and,
    for every candidate, where it goes and why it does or does not pass.
    """

    def choose(step_id: str, event: str | None, candidates: tuple[PromptTransition, ...]) -> PromptTransition:
        verdicts = [(candidate, check(step_id, event, candidate) if candidate.guards else GuardVerdict()) for candidate in candidates]
        passing = [candidate for candidate, verdict in verdicts if not verdict.refusals]
        if len(passing) == 1:
            return passing[0]
        on = f"event {event!r}" if event else "no event"
        if not passing:
            detail = "; ".join(f"to {candidate.to!r}: {'; '.join(verdict.refusals)}" for candidate, verdict in verdicts)
            raise StepTransitionNoGuardPassesError(
                f"Step '{step_id}' is left on {on} by {len(candidates)} guarded transition(s), and the guards of none pass ({detail}).",
                step_id=step_id,
                event=event,
                outcomes=tuple(outcome for _candidate, verdict in verdicts for outcome in verdict.outcomes),
            )
        targets = ", ".join(repr(candidate.to) for candidate in passing)
        raise StepTransitionAmbiguousError(
            f"Step '{step_id}' is left on {on} by more than one transition whose guards pass (to {targets}); "
            "exactly one must pass for the step to be left, so none is chosen."
        )

    return choose


def _chooser(guard_check: TransitionGuardCheck | None) -> TransitionChooser | None:
    """The chooser a live advance takes a guarded branch with: :func:`choose_by_guards` over the caller's ``guard_check``."""
    return choose_by_guards(guard_check) if guard_check is not None else None


def declared_events(template: MissionTemplate, step_id: str) -> tuple[str, ...]:
    """The events ``step_id`` may be completed on, in authored order, each once; empty when it is left on no event only."""
    events = (transition.event for transition in effective_transitions(template.steps, step_id) if transition.event)
    return tuple(dict.fromkeys(events))


def select_transition(template: MissionTemplate, step_id: str, event: str | None, choose: TransitionChooser | None = None) -> PromptTransition:
    """The one transition of ``step_id`` that ``event`` takes (``None``: the transition on no event).

    The candidates are the step's transitions on ``event``. One unguarded candidate is
    taken, as before guards existed; otherwise ``choose`` (default: guards not
    evaluated, so only unguarded candidates pass) takes the one whose guards pass, or
    raises :class:`StepTransitionNoGuardPassesError` / :class:`StepTransitionAmbiguousError`.

    Raises :class:`TransitionEventRequiredError` when the step is left only on a
    declared event and none was named, and :class:`TransitionEventNotDeclaredError`
    when the named event (or no event) is not one the step declares.
    """
    if event == DEFAULT_EVENT:
        # Charter ADR-0050: `next` is the transition on no event, reported live or replayed from a
        # recorded answer, as the definition reader records an authored `event: next` (#8524).
        event = None
    transitions = effective_transitions(template.steps, step_id)
    candidates = tuple(transition for transition in transitions if transition.event == event)
    if len(candidates) == 1 and not candidates[0].guards:
        return candidates[0]
    if candidates:
        return (choose or choose_by_guards(_guards_not_evaluated))(step_id, event, candidates)
    events = declared_events(template, step_id)
    choices = ", ".join(repr(name) for name in events)
    if event is None:
        raise TransitionEventRequiredError(f"Step '{step_id}' is completed on one of its declared events ({choices}); report one with the result.")
    accepted = [choices] if choices else []
    if any(t.event is None for t in transitions):
        accepted.append("no event (a plain success)")
    raise TransitionEventNotDeclaredError(f"Step '{step_id}' declares no transition on event {event!r}; it is left on: {', or '.join(accepted) or 'nothing'}.")


class MissionRunRef(BaseModel):
    model_config = ConfigDict(frozen=True)

    run_id: str
    run_dir: str
    mission_key: str
    # NEW — back-references to the concrete Mission (FR-026/FR-027)
    # Optional for backward-compat: existing runs without these fields load with None defaults.
    mission_id: str | None = None  # canonical ULID from meta.json
    mission_slug: str | None = None  # human-readable slug


def _runtime_runs_dir(run_store: Path | None = None) -> Path:
    if run_store is not None:
        return run_store
    return Path.cwd() / ".kittify" / "runtime" / "runs"


def _append_event(run_dir: Path, event_type: str, payload: dict[str, Any]) -> None:
    event_file = run_dir / "run.events.jsonl"
    # canonical-producer-exempt: #1248 -- local runtime journal mirrors package-retired schema.
    event = {
        "event_type": event_type,
        "timestamp": now_utc_iso(),
        "payload": payload,
    }
    # One locked O_APPEND write plus fsync per event; a torn last line left
    # by a crash is refused rather than extended (#6606).
    # interim-locked-append: retires at the #6193 handover (kernel.event_log_append).
    append_event_log_lines(event_file, [json.dumps(event, sort_keys=True, default=str)])


def _read_snapshot(run_dir: Path) -> MissionRunSnapshot:
    with open(run_dir / "state.json", encoding="utf-8") as handle:
        raw = json.load(handle)
    return MissionRunSnapshot.model_validate(raw)


def _write_snapshot(run_dir: Path, snapshot: MissionRunSnapshot) -> None:
    # FR-015/FR-006: stage the cursor in a UNIQUE same-directory tmp file (same
    # filesystem), fsync, then publish with os.replace (atomic on POSIX and
    # NTFS) -- the ``reducer.materialize`` shape. The staging name is unique
    # (``mkstemp``) so two writers to one run_dir never collide on the staging
    # path and lose/corrupt a write (the fixed ``state.json.tmp`` footgun); a
    # crash at any point leaves either the previous complete state.json or the
    # new one, never a torn file.
    target = run_dir / "state.json"
    fd, tmp_name = tempfile.mkstemp(dir=run_dir, prefix="state.json.", suffix=".tmp")
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(snapshot.model_dump(mode="json"), handle, indent=2, sort_keys=True, default=str)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, target)
    except BaseException:
        with contextlib.suppress(OSError):
            tmp.unlink()
        raise


def _freeze_template(run_dir: Path, template: MissionTemplate, template_path: str) -> str:
    """Freeze the template into the run directory and return its SHA-256 hash.

    The frozen copy is the verbatim YAML bytes from disk if the path exists,
    otherwise a canonical YAML dump of the loaded template.
    """
    source_path = Path(template_path)
    if source_path.exists() and source_path.is_file():
        yaml_bytes = source_path.read_bytes()
    else:
        yaml_bytes = yaml.dump(template.model_dump(), default_flow_style=False, sort_keys=True).encode("utf-8")

    frozen_path = run_dir / "mission_template_frozen.yaml"
    frozen_path.write_bytes(yaml_bytes)

    return hashlib.sha256(yaml_bytes).hexdigest()  # noqa: TID251 - production raw SHA-256 owner


def _load_frozen_template(run_dir: Path) -> MissionTemplate:
    """Load the frozen template from the run directory."""
    frozen_path = run_dir / "mission_template_frozen.yaml"
    if not frozen_path.exists():
        raise MissionRuntimeError(f"Frozen template not found: {frozen_path}")
    return load_mission_template_file(frozen_path)


def run_started_row(run_id: str, mission_key: str, *, mission_slug: str | None) -> tuple[str, dict[str, Any]]:
    """The ``MissionRunStarted`` row of a run: started by the system, for ``mission_key``."""
    actor = {"actor_id": "system", "actor_type": "service"}
    return MISSION_RUN_STARTED, {"run_id": run_id, "mission_type": mission_key, "actor": actor, "mission_slug": mission_slug}


def start_mission_run(
    template: MissionTemplate,
    template_path: str,
    inputs: dict[str, Any] | None,
    policy_snapshot: MissionPolicySnapshot,
    run_store: Path | None = None,
    emitter: RuntimeEventEmitter | None = None,
    mission_slug: str | None = None,  # FR-028/FR-029: back-ref to concrete mission
    mission_id: str | None = None,  # FR-028/FR-029: canonical ULID from meta.json
) -> MissionRunRef:
    """Start and persist a new mission run of ``template``, freezing it into the run.

    The template is the one the caller was given (a Mission's recorded definition);
    the engine resolves nothing itself. ``template_path`` names where it came from
    and backs drift detection.
    """
    emitter = emitter or NullEmitter()

    runs_dir = _runtime_runs_dir(run_store)
    run_id = uuid4().hex
    _event_type, started = run_started_row(run_id, template.mission.key, mission_slug=mission_slug)
    run_dir = runs_dir / run_id
    run_dir.mkdir(parents=True, exist_ok=False)

    # Freeze template and compute hash.
    template_hash = _freeze_template(run_dir, template, template_path)

    snapshot = MissionRunSnapshot(
        run_id=run_id,
        mission_key=template.mission.key,
        template_path=template_path,
        template_hash=template_hash,
        policy_snapshot=policy_snapshot,
        issued_step_id=None,
        completed_steps=[],
        inputs=inputs or {},
        blocked_reason=None,
        mission_id=mission_id,
        mission_slug=mission_slug,
    )
    _write_snapshot(run_dir, snapshot)
    _append_event(run_dir, MISSION_RUN_STARTED, started)
    emitter.emit_mission_run_started(started)

    return MissionRunRef(
        run_id=run_id,
        run_dir=str(run_dir),
        mission_key=template.mission.key,
        mission_id=mission_id,
        mission_slug=mission_slug,
    )


#: The rows a run is rebuilt from, in recorded order: ``(event_type, payload)``.
RecordedRows = Iterable[tuple[str, dict[str, Any]]]


class RecordedHistoryError(MissionRuntimeError):
    """A recorded progression history that does not replay against the run's template."""

    error_code = "PROGRESSION_HISTORY_INVALID"


class RecordedHistoryDiverged(RecordedHistoryError):
    """The run's local cache and its committed record disagree; neither is guessed to be right."""

    error_code = "PROGRESSION_HISTORY_DIVERGED"


def _row_key(event_type: str, payload: Mapping[str, Any]) -> tuple[object, ...]:
    """What identifies a progression row across the cache and the record (not its timestamps or envelope)."""
    return (event_type, payload.get("run_id"), payload.get("from_step"), payload.get("event"), payload.get("step_id"), payload.get("result"))


def journal_rows(run_dir: Path) -> list[tuple[str, dict[str, Any]]]:
    """The run journal's rows, ``(event_type, payload)``, in written order."""
    path = run_dir / "run.events.jsonl"
    if not path.is_file():
        return []
    rows: list[tuple[str, dict[str, Any]]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            entry = json.loads(line)
            rows.append((str(entry["event_type"]), dict(entry["payload"])))
    return rows


def journal_holds(run_dir: Path, recorded: RecordedRows) -> bool:
    """Whether the run's journal holds exactly the *recorded* rows (:func:`_row_key`), no more and no fewer."""
    return [_row_key(t, p) for t, p in journal_rows(run_dir)] == [_row_key(t, p) for t, p in recorded]


def refuse_unrecorded_run(run_dir: Path) -> None:
    """Refuse a local run whose Mission's ledger holds no run at all: the ledger is the authority, not the cache."""
    if journal_rows(run_dir):
        raise RecordedHistoryDiverged(
            "This clone holds a run of the Mission, but the Mission's ledger records none: the ledger lost its rows, or a development "
            "build of 4.0 wrote them elsewhere. Nothing was advanced. If the rows can be recovered, restore the Mission's ledger. "
            "Otherwise remove .kittify/runtime and run next again: the Mission then starts at its first step."
        )


#: The cursor fields a replay of the record determines; a cache whose ``state.json`` differs
#: in any of them is not the record's run, whatever its journal says.
_CURSOR_FIELDS: tuple[str, ...] = ("issued_step_id", "completed_steps", "position", "blocked_reason")


def cache_against_record(
    run_dir: Path,
    recorded: list[tuple[str, dict[str, Any]]],
    template: MissionTemplate,
) -> Literal["same", "rebuild"]:
    """How a run's local cache stands against its committed record (rows from ``MissionRunStarted`` on).

    The record is the authority; the cache (journal and ``state.json``) only reflects it.

    * ``same``: the journal holds exactly the recorded rows and ``state.json``'s cursor is
      the cursor the record replays to.
    * ``rebuild``: the cache can be rebuilt from the record. Either the journal is a strict
      prefix of the record (another clone advanced and its record was pulled, or an advance
      crashed after recording and before journaling), or the journal matches but
      ``state.json`` does not hold the record's cursor (an advance crashed after journaling
      and before writing it, or the file was edited). The cache never overrides the record.

    A journal holding rows the record lacks (the ledger was put back to an earlier state)
    raises :class:`RecordedHistoryDiverged`: continuing would build on a record with rows missing.
    So does a journal that departs from the record. A record that does not replay raises
    :class:`RecordedHistoryError`.
    """
    cached = journal_rows(run_dir)
    cache_keys = [_row_key(t, p) for t, p in cached]
    record_keys = [_row_key(t, p) for t, p in recorded]
    if record_keys[: len(cache_keys)] != cache_keys:
        if cache_keys[: len(record_keys)] == record_keys:
            raise RecordedHistoryDiverged(
                f"The run's local cache holds {len(cache_keys) - len(record_keys)} progression row(s) the Mission's "
                "ledger does not: the ledger lost rows an earlier advance recorded (for instance it was put back to an "
                "earlier state). Nothing was advanced. If the rows can be recovered, restore the Mission's ledger; if the "
                "ledger is right, remove this clone's run cache (.kittify/runtime) so the run is rebuilt from it, and "
                "repeat the advance whose rows were lost. Then run next again."
            )
        raise RecordedHistoryDiverged(
            "The run's local cache and the Mission's ledger disagree "
            f"({len(cache_keys)} cached rows, {len(record_keys)} recorded, differing from row "
            f"{next(i for i, (a, b) in enumerate(zip(cache_keys, record_keys, strict=False)) if a != b) + 1}); nothing was advanced. "
            "If the ledger is right, remove .kittify/runtime to rebuild the run from it."
        )
    if len(cache_keys) < len(record_keys):
        return "rebuild"
    try:
        cursor = _read_snapshot(run_dir)
    except (OSError, ValueError):
        return "rebuild"  # an unreadable cursor is rebuilt from the record, which says where the run stands
    replayed = recorded_cursor(template, recorded, mission_slug=cursor.mission_slug, mission_id=cursor.mission_id)
    if any(getattr(cursor, name) != getattr(replayed, name) for name in _CURSOR_FIELDS):
        return "rebuild"
    return "same"


def recorded_cursor(
    template: MissionTemplate,
    rows: list[tuple[str, dict[str, Any]]],
    *,
    template_path: str = "",
    policy_snapshot: MissionPolicySnapshot | None = None,
    mission_slug: str | None = None,
    mission_id: str | None = None,
) -> MissionRunSnapshot:
    """The cursor the recorded ``rows`` (beginning with ``MissionRunStarted``) replay to (pure)."""
    if not rows or rows[0][0] != MISSION_RUN_STARTED:
        raise RecordedHistoryError("A recorded run history begins with MissionRunStarted.")
    start = MissionRunSnapshot(
        run_id=str(rows[0][1]["run_id"]),
        mission_key=template.mission.key,
        template_path=template_path,
        template_hash="",
        policy_snapshot=policy_snapshot or MissionPolicySnapshot(),
        inputs={"mission_slug": mission_slug} if mission_slug else {},
        mission_id=mission_id,
        mission_slug=mission_slug,
    )
    return replay_recorded_history(template, start, rows)


def replay_recorded_history(template: MissionTemplate, snapshot: MissionRunSnapshot, rows: RecordedRows) -> MissionRunSnapshot:
    """The cursor a run reaches by replaying its recorded rows from ``snapshot`` (pure).

    The same rules as a live advance: an issued step, and a completion that takes the
    step's declared transition (:func:`apply_result`) on the event the move after it
    records (:func:`recorded_move`). Where guards chose that transition, they are
    not evaluated again: the record says which was taken (:func:`_recorded_choice`).
    Rows of another run are skipped. A row that
    cannot be replayed (a completion with no step issued, an event no transition
    takes) raises :class:`RecordedHistoryError`: a history that disagrees with its
    recorded definition is refused, never guessed at.
    """
    rows = [row for row in rows if row[1].get("run_id") == snapshot.run_id]
    for index, (event_type, payload) in enumerate(rows):
        if event_type == NEXT_STEP_ISSUED:
            snapshot = snapshot.model_copy(update={"issued_step_id": payload["step_id"], "blocked_reason": None})
        elif event_type == NEXT_STEP_AUTO_COMPLETED:
            if snapshot.issued_step_id != payload["step_id"]:
                raise RecordedHistoryError(f"Recorded completion of step {payload['step_id']!r} while {snapshot.issued_step_id!r} was issued.")
            move = recorded_move(rows[index + 1 :]) if payload["result"] == "success" else None
            event = None if move is None or move.event == DEFAULT_EVENT else move.event
            try:
                snapshot, _completed = apply_result(snapshot, payload["result"], template=template, event=event, choose=_recorded_choice(move))
            except TransitionEventError as exc:
                raise RecordedHistoryError(f"Recorded completion of step {payload['step_id']!r} does not replay: {exc}") from exc
    return snapshot


@dataclass(frozen=True)
class RecordedMove:
    """A step transition as the record states it: the step left, the event, and where it went (:data:`END` for the end)."""

    from_step: str | None
    event: str
    to: str


def recorded_move(rows_after_completion: RecordedRows) -> RecordedMove | None:
    """The move a completed step took: the run's next ``NextStepIssued`` or ``MissionRunCompleted``; ``None`` when neither follows."""
    for event_type, payload in rows_after_completion:
        if event_type == NEXT_STEP_ISSUED:
            return RecordedMove(payload.get("from_step"), str(payload["event"]), str(payload["step_id"]))
        if event_type == MISSION_RUN_COMPLETED:
            return RecordedMove(payload.get("from_step"), str(payload["event"]), END)
    return None


def _recorded_choice(move: RecordedMove | None) -> TransitionChooser:
    """The chooser a replay takes a guarded branch with: the candidate the record says was taken.

    Guards are judged once, when the step is left, against facts of that moment; a
    replay never judges them again. A record that names no candidate's target does not
    replay against the definition and raises :class:`RecordedHistoryError`.
    """

    def choose(step_id: str, event: str | None, candidates: tuple[PromptTransition, ...]) -> PromptTransition:
        target = None if move is None else move.to
        for candidate in candidates:
            if candidate.to == target:
                return candidate
        on = f"event {event!r}" if event else "no event"
        raise RecordedHistoryError(
            f"Recorded completion of step {step_id!r} on {on} is followed by {target!r}, which none of its transitions on that event goes to "
            f"({', '.join(repr(candidate.to) for candidate in candidates)})."
        )

    return choose


def restore_mission_run(
    template: MissionTemplate,
    template_path: str,
    rows: list[tuple[str, dict[str, Any]]],
    policy_snapshot: MissionPolicySnapshot,
    run_store: Path | None = None,
    mission_slug: str | None = None,
    mission_id: str | None = None,
) -> MissionRunRef:
    """Rebuild a run's clone-local cache from its recorded history (a fresh clone holding it).

    ``rows`` begin with the run's ``MissionRunStarted``; the run keeps that
    ``run_id``. Its journal holds the rows as recorded, and its cursor is their
    replay (:func:`replay_recorded_history`). Nothing is recorded or emitted:
    the history already says what happened.
    """
    if not rows or rows[0][0] != MISSION_RUN_STARTED:
        raise RecordedHistoryError("A recorded run history begins with MissionRunStarted.")
    run_id = str(rows[0][1]["run_id"])
    run_dir = _runtime_runs_dir(run_store) / run_id
    ref = MissionRunRef(run_id=run_id, run_dir=str(run_dir), mission_key=template.mission.key, mission_id=mission_id, mission_slug=mission_slug)
    # Under the run's cursor lock, so two starts that both find no run cannot both replay
    # it, the slower overwriting an advance the faster one already made.
    with run_cursor_lock(run_dir):
        if (run_dir / "state.json").is_file():
            # Already rebuilt (a concurrent start of the same Mission restored it first): the same run.
            return ref
        _rebuild_run(run_dir, template, template_path, rows, policy_snapshot, run_id, mission_slug, mission_id)
    return ref


def defer_cache_to_record(
    run_ref: MissionRunRef,
    load_template: Callable[[], tuple[MissionTemplate, str]],
    read_recorded: Callable[[], list[tuple[str, dict[str, Any]]]],
    policy_snapshot: MissionPolicySnapshot,
    *,
    mission_slug: str | None,
    mission_id: str | None,
) -> bool:
    """Bring an existing run's cache in line with its committed record, which is the authority.

    Returns whether that moved the cache to another position: the step this clone last handed out
    is then not the one the Mission stands at (a cursor that could not be read counts as moved).

    Under the run's cursor lock, so the record is read and compared against a cache no
    advance is writing: ``read_recorded`` is called inside it. A record holding no run
    refuses a cache that holds one (:func:`refuse_unrecorded_run`). A record of
    another run raises :class:`RecordedHistoryDiverged`; otherwise the cache is rebuilt
    whenever :func:`cache_against_record` says so.
    """
    run_dir = Path(run_ref.run_dir)
    with run_cursor_lock(run_dir):
        recorded = read_recorded()
        if not recorded:
            refuse_unrecorded_run(run_dir)
            return False
        recorded_run = recorded[0][1].get("run_id")
        if recorded_run != run_ref.run_id:
            # Two histories of one Mission: this clone's run and the one the record carries.
            raise RecordedHistoryDiverged(
                f"The Mission's committed record carries run {recorded_run}; this clone's cache holds run {run_ref.run_id}. Nothing was advanced."
            )
        template, template_path = load_template()
        if cache_against_record(run_dir, recorded, template) == "same":
            return False
        cached = _cached_position(run_dir)
        _rebuild_run(run_dir, template, template_path, recorded, policy_snapshot, run_ref.run_id, mission_slug, mission_id)
        return cached is None or cached != _cached_position(run_dir)


def _cached_position(run_dir: Path) -> tuple[str | None, list[str]] | None:
    """The step the cache holds as handed out, and those completed before it; ``None`` when it cannot be read."""
    try:
        cursor = _read_snapshot(run_dir)
    except (OSError, ValueError):
        return None
    return cursor.issued_step_id, list(cursor.completed_steps)


def _rebuild_run(
    run_dir: Path,
    template: MissionTemplate,
    template_path: str,
    rows: list[tuple[str, dict[str, Any]]],
    policy_snapshot: MissionPolicySnapshot,
    run_id: str,
    mission_slug: str | None,
    mission_id: str | None,
) -> None:
    replayed = recorded_cursor(template, rows, template_path=template_path, policy_snapshot=policy_snapshot, mission_slug=mission_slug, mission_id=mission_id)
    run_dir.mkdir(parents=True, exist_ok=True)
    journal = run_dir / "run.events.jsonl"
    if journal.exists():
        journal.unlink()
    template_hash = _freeze_template(run_dir, template, template_path)
    _write_snapshot(run_dir, replayed.model_copy(update={"template_hash": template_hash}))
    for event_type, payload in rows:
        if payload.get("run_id") == run_id:
            _append_event(run_dir, event_type, payload)


class AdvancePlan(BaseModel):
    """What one ``next_step`` will do, computed WITHOUT writing or emitting
    anything (owned-checkout-lifecycle-authority WP11, review cycle 1
    findings 3/4).

    ``snapshot`` is the run state the ``decision`` was planned from -- the
    result applied -- but not yet holding the issuance (``issued_step_id``),
    which :func:`_commit_advance` adds.
    """

    model_config = ConfigDict(frozen=True)

    source: MissionRunSnapshot
    snapshot: MissionRunSnapshot
    decision: NextDecision
    result: ResultType
    completed_step_id: str | None
    # The step id the CALLER evaluated before this advance was planned (the
    # bridge's bootstrap ``issued_step_id``). ``commit_advance`` refuses the
    # plan when the live on-disk ``issued_step_id`` no longer equals it -- the
    # expected-step compare-and-swap that closes the bootstrap->plan window
    # (#5682). ``None`` (the default) preserves the pre-existing contract for
    # callers that do not supply it.
    expected_issued_step: str | None = None
    #: The event the result reported; ``None`` when there is none.
    event: str | None = None
    #: The outcomes of the guards of the transition the completed step takes, as recorded with it.
    guard_outcomes: tuple[dict[str, Any], ...] = ()

    @property
    def leaves_step(self) -> bool:
        """Whether this advance leaves the issued step: reported ``success``, with somewhere to go."""
        return self.completed_step_id is not None and self.result == "success" and self.decision.kind != "blocked"


def apply_result(
    snapshot: MissionRunSnapshot,
    result: ResultType,
    *,
    template: MissionTemplate | None = None,
    event: str | None = None,
    choose: TransitionChooser | None = None,
) -> tuple[MissionRunSnapshot, str | None]:
    """The engine's one "complete the issued step" prelude (pure).

    Returns ``(snapshot, completed_step_id)``: the issued step moves to
    ``completed_steps`` on ``success``, which also clears a ``blocked_reason`` an
    earlier report left. ``failed`` / ``blocked`` record a ``blocked_reason`` and
    leave the step issued, so the next ``success`` completes it (Operator decision,
    29 Dec 2026).
    ``completed_step_id`` is ``None`` (and the snapshot unchanged) when no
    step was issued.

    With the run's ``template``, a ``success`` also takes the transition the
    issued step declares on ``event`` (:func:`select_transition`, a guarded branch
    chosen by ``choose``) and records where it goes in ``position``. An event that selects no transition raises a
    :class:`TransitionEventError` before anything changes; an event reported
    with no step issued, or with a result other than ``success``, is refused the
    same way, never dropped.
    """
    completed_step_id = snapshot.issued_step_id
    if event is not None and (result != "success" or not completed_step_id):
        raise TransitionEventNotDeclaredError(
            f"Event {event!r} was reported with result {result!r} and issued step {completed_step_id!r}; an event completes an issued step with result 'success'."
        )
    if not completed_step_id:
        return snapshot, None
    completed_steps = list(snapshot.completed_steps)
    blocked_reason = snapshot.blocked_reason
    position = snapshot.position
    if result == "success":
        if template is not None:
            position = select_transition(template, completed_step_id, event, choose).to
        if completed_step_id not in completed_steps:
            completed_steps.append(completed_step_id)
        blocked_reason = None
    else:
        blocked_reason = f"Step '{completed_step_id}' was reported {result}. When its work is done, report it with `--result success`: the run then goes on."
    applied = snapshot.model_copy(
        update={
            "issued_step_id": None if result == "success" else completed_step_id,
            "completed_steps": completed_steps,
            "blocked_reason": blocked_reason,
            "position": position,
        },
    )
    return applied, completed_step_id


def check_reported_event(run_dir: Path, result: str, event: str | None, guard_check: TransitionGuardCheck | None = None) -> None:
    """Refuse, writing nothing, a result whose event selects no transition of the run's issued step.

    A ``success`` must name one of the issued step's declared events when it is
    left only on declared events, and may name only one it declares; an event
    with any other result, or with no step issued, is refused. The same rule
    :func:`apply_result` applies when the advance is planned, read here so a
    caller can refuse before its own gates run, a guarded branch judged by the same
    ``guard_check`` (:func:`choose_by_guards`). Raises :class:`TransitionEventError`.
    """
    snapshot = _read_snapshot(run_dir)
    issued = snapshot.issued_step_id
    if event is not None and (result != "success" or issued is None):
        raise TransitionEventNotDeclaredError(
            f"Event {event!r} was reported with result {result!r} and issued step {issued!r}; an event completes an issued step with result 'success'."
        )
    if result == "success" and issued is not None:
        select_transition(_load_frozen_template(run_dir), issued, event, _chooser(guard_check))


def declared_event_transitions(run_dir: Path, step_id: str) -> list[dict[str, str]] | None:
    """The events ``step_id`` of the run's frozen template may be completed on, each with the step it goes to.

    ``None`` when the step is left on no event only.
    """
    template = _load_frozen_template(run_dir)
    events = [{"event": t.event, "to": t.to} for t in effective_transitions(template.steps, step_id) if t.event]
    return events or None


def existing_template_path(snapshot: MissionRunSnapshot) -> Path | None:
    """The on-disk template path for drift detection, when it still exists."""
    if not snapshot.template_path:
        return None
    candidate = Path(snapshot.template_path)
    return candidate if candidate.exists() else None


def plan_advance(
    run_ref: MissionRunRef,
    agent_id: str,
    result: ResultType = "success",
    policy_snapshot: MissionPolicySnapshot | None = None,
    actor_context: dict[str, Any] | None = None,
    *,
    expected_issued_step: str | None = None,
    event: str | None = None,
    guard_check: TransitionGuardCheck | None = None,
) -> AdvancePlan:
    """Compute what ``next_step`` will issue -- WITHOUT persisting or emitting.

    The engine's single planning authority: applies ``result`` to the issued
    step (:func:`apply_result`) and plans the next step from the frozen template
    (passing the live template path for drift detection). :func:`next_step`
    commits exactly this plan, so
    a caller that inspects it first (the bridge resolves a WP-iteration
    step's workspace before the advance is persisted) can never see a
    different step than the one that is then issued.
    """
    run_dir = Path(run_ref.run_dir)
    snapshot = _read_snapshot(run_dir)
    source = snapshot
    # Use caller-provided policy, else fall back to persisted policy from run start.
    policy = policy_snapshot or snapshot.policy_snapshot
    # Plan from the frozen template, not the live file.
    template = _load_frozen_template(run_dir)
    live_template_path = existing_template_path(snapshot)
    context = {**(actor_context or {}), "agent_id": agent_id}

    passed: list[GuardVerdict] = []

    def judge(step_id: str, on: str | None, transition: PromptTransition) -> GuardVerdict:
        verdict = (guard_check or _guards_not_evaluated)(step_id, on, transition)
        if not verdict.refusals:
            passed.append(verdict)  # exactly one candidate passes, or none is chosen
        return verdict

    snapshot, completed_step_id = apply_result(snapshot, result, template=template, event=event, choose=choose_by_guards(judge))
    decision = plan_next(snapshot, template, policy, actor_context=context, live_template_path=live_template_path)

    return AdvancePlan(
        source=source,
        snapshot=snapshot,
        decision=decision,
        result=result,
        completed_step_id=completed_step_id,
        expected_issued_step=expected_issued_step,
        event=event,
        guard_outcomes=passed[0].outcomes if passed else (),
    )


def _actor(agent_id: str) -> dict[str, Any]:
    return {"actor_id": agent_id, "actor_type": "llm"}


#: Records an advance's progression rows in the Mission's ledger before the engine writes its own
#: journal and cursor (the Mission's history is the authority, Architect ruling of 23 Dec 2026). It is
#: given ``(event_type, payload)`` pairs in the order the engine will append them; if it raises,
#: nothing is written or emitted, so the run is exactly as it was.
ProgressionRecorder = Callable[[list[tuple[str, dict[str, Any]]]], None]


@dataclass(frozen=True)
class _Row:
    """One progression row an advance writes: its type, its payload, and the :class:`RuntimeEventEmitter` method that emits it."""

    event_type: str
    payload: RowPayload
    emit: str


def _issued_row(snapshot: MissionRunSnapshot, agent_id: str, step_id: str, *, from_step: str | None, event: str | None, guard_outcomes: object = ()) -> _Row:
    """The ``NextStepIssued`` row: the Mission moves from ``from_step`` (``None``: its first step) to ``step_id`` on ``event``."""
    payload = _move_payload(snapshot, agent_id, from_step, event, guard_outcomes) | {"step_id": step_id, "agent_id": agent_id}
    return _Row(NEXT_STEP_ISSUED, payload, "emit_next_step_issued")


def _move_payload(snapshot: MissionRunSnapshot, agent_id: str, from_step: str | None, event: str | None, guard_outcomes: object) -> dict[str, Any]:
    payload = {
        "run_id": snapshot.run_id,
        "actor": _actor(agent_id),
        "mission_slug": snapshot.mission_slug,
        "from_step": from_step,
        "event": event or DEFAULT_EVENT,
    }
    return payload | ({"guard_outcomes": list(guard_outcomes)} if isinstance(guard_outcomes, tuple) and guard_outcomes else {})


def refused_transition_row(run_id: str, agent_id: str, refused: StepTransitionNoGuardPassesError) -> tuple[str, dict[str, Any]] | None:
    """The ``StepTransitionRefused`` row of *refused*, ``(event_type, payload)``; ``None`` when no guard was judged.

    It moves nothing, so it is no progression row: it is in no journal, and no replay reads it.
    """
    if not refused.outcomes:
        return None
    payload = {
        "run_id": run_id,
        "from_step": refused.step_id,
        "event": refused.event or DEFAULT_EVENT,
        "actor": _actor(agent_id),
        "guard_outcomes": list(refused.outcomes),
    }
    return STEP_TRANSITION_REFUSED, payload


def _advance_rows(plan: AdvancePlan, agent_id: str) -> list[_Row]:
    """The rows :func:`_commit_advance` writes for ``plan``.

    A success records the step left (``NextStepAutoCompleted``) and the transition it took
    (from step, event, to step, guard outcomes): ``NextStepIssued`` for the step gone to, or
    ``MissionRunCompleted`` for the end. The two are one group, so a step is never recorded
    left without where it went: a success that leads nowhere (the decision is ``blocked``)
    records nothing. A ``failed`` or ``blocked`` report records the completion row alone.
    """
    snapshot, decision = plan.snapshot, plan.decision
    left = plan.completed_step_id
    rows: list[_Row] = []
    if left is not None and (plan.leaves_step or plan.result != "success"):
        completed = {
            "run_id": snapshot.run_id,
            "step_id": left,
            "agent_id": agent_id,
            "result": plan.result,
            "actor": _actor(agent_id),
            "mission_slug": snapshot.mission_slug,
        }
        rows.append(_Row(NEXT_STEP_AUTO_COMPLETED, completed, "emit_next_step_auto_completed"))
    if decision.kind == "step" and decision.step_id:
        rows.append(_issued_row(snapshot, agent_id, decision.step_id, from_step=left, event=plan.event, guard_outcomes=plan.guard_outcomes))
    elif decision.kind == "terminal" and left is not None:
        # Only on the transition into terminal (last step just completed), not on re-polls.
        finished = _move_payload(snapshot, agent_id, left, plan.event, plan.guard_outcomes) | {"mission_type": snapshot.mission_key}
        rows.append(_Row(MISSION_RUN_COMPLETED, finished, "emit_mission_run_completed"))
    return rows


def _write_rows(run_dir: Path, rows: list[_Row], emitter: RuntimeEventEmitter, record: ProgressionRecorder | None) -> None:
    """Record ``rows`` first (if a recorder is given), then append each to the journal and emit it."""
    if record is not None and rows:
        record([(row.event_type, dict(row.payload)) for row in rows])
    for row in rows:
        _append_event(run_dir, row.event_type, dict(row.payload))
        getattr(emitter, row.emit)(row.payload)


def _commit_advance(
    run_ref: MissionRunRef,
    plan: AdvancePlan,
    agent_id: str,
    emitter: RuntimeEventEmitter,
    *,
    before_run_completed: Callable[[], None] | None = None,
    record: ProgressionRecorder | None = None,
) -> None:
    """Persist + emit a plan: the events in their historical order, then the snapshot.

    ``before_run_completed`` is an abort-only guard: on the transition into
    terminal it runs first, before anything is appended or emitted. If it
    raises, the error propagates and nothing was written -- no event, no
    emission, no ``state.json`` -- so a retry starts from the run exactly as it
    was. It is not called on a re-poll of an already-terminal run (no completed
    step).

    ``record`` (a :data:`ProgressionRecorder`) is given the rows before the
    journal and the cursor are written; if it raises, nothing is written either:
    an advance whose authoritative record cannot be written does not happen."""
    run_dir = Path(run_ref.run_dir)
    snapshot = plan.snapshot
    decision = plan.decision

    if before_run_completed is not None and decision.kind == "terminal" and plan.completed_step_id is not None:
        before_run_completed()

    if plan.completed_step_id is not None and plan.result == "success" and not plan.leaves_step:
        return  # the step has nowhere to go, so it is not left: the run stays exactly as it was
    _write_rows(run_dir, _advance_rows(plan, agent_id), emitter, record)
    # ``snapshot`` keeps the step issued while it stands reported failed or blocked.
    issued = decision.step_id if decision.kind == "step" and decision.step_id else snapshot.issued_step_id
    _write_snapshot(run_dir, snapshot.model_copy(update={"issued_step_id": issued}))


def next_step(
    run_ref: MissionRunRef,
    agent_id: str,
    result: ResultType = "success",
    policy_snapshot: MissionPolicySnapshot | None = None,
    actor_context: dict[str, Any] | None = None,
    emitter: RuntimeEventEmitter | None = None,
    *,
    before_run_completed: Callable[[], None] | None = None,
    event: str | None = None,
    record: ProgressionRecorder | None = None,
    guard_check: TransitionGuardCheck | None = None,
) -> NextDecision:
    """Advance current issued step and compute the next deterministic decision.

    Plans from the frozen template, not the live file. Passes live template
    path for drift detection. Uses persisted policy_snapshot from run state;
    caller override takes precedence. Plan (:func:`plan_advance`) then commit
    (:func:`_commit_advance`) -- the two halves share one plan.

    ``before_run_completed`` is the same abort-only guard :func:`commit_advance`
    takes: called on the transition into terminal, before anything is appended
    or emitted; if it raises, nothing was written.
    """
    # Plan AND commit under ONE per-run-dir lock hold (FR-003): the plan reads
    # the cursor and the commit rewrites it, so planning outside the lock would
    # let two callers both plan from the same state and both commit (#5854).
    # Holding the lock across both halves makes the plan trivially fresh, so no
    # separate staleness check is needed here -- ``_refuse_stale_plan`` stays the
    # one authority for callers (``commit_advance``) whose plan predates the lock.
    # The lock is non-reentrant: ``plan_advance`` and ``_commit_advance`` never
    # acquire it themselves. ``before_run_completed`` (the abort-only retrospective
    # gate, #5884/FR-010) runs inside ``_commit_advance`` -- i.e. under the lock,
    # before completion is appended or emitted; if it raises nothing was written.
    with run_cursor_lock(Path(run_ref.run_dir)):
        plan = plan_advance(run_ref, agent_id, result, policy_snapshot=policy_snapshot, actor_context=actor_context, event=event, guard_check=guard_check)
        _commit_advance(run_ref, plan, agent_id, emitter or NullEmitter(), before_run_completed=before_run_completed, record=record)
    return plan.decision


def reissue_blocked_step(run_ref: MissionRunRef, agent_id: str, emitter: RuntimeEventEmitter, record: ProgressionRecorder | None = None) -> bool:
    """Issue the run's own step again when it was reported failed or blocked; returns whether it was.

    For a success that keeps the run at its step (it hands out more work): no completion
    is recorded, so the new ``NextStepIssued`` is what says the block is cleared. A step
    that is not blocked is left alone, nothing written.
    """
    run_dir = Path(run_ref.run_dir)
    with run_cursor_lock(run_dir):
        snapshot = _read_snapshot(run_dir)
        if snapshot.issued_step_id is None or not snapshot.blocked_reason:
            return False
        held = snapshot.issued_step_id
        _write_rows(run_dir, [_issued_row(snapshot, agent_id, held, from_step=held, event=None)], emitter, record)
        _write_snapshot(run_dir, snapshot.model_copy(update={"blocked_reason": None}))
    return True


class StaleAdvancePlan(MissionRuntimeError):
    """The run's persisted state changed after the plan was computed."""


def commit_advance(
    run_ref: MissionRunRef,
    plan: AdvancePlan,
    agent_id: str,
    emitter: RuntimeEventEmitter | None = None,
    *,
    before_run_completed: Callable[[], None] | None = None,
    record: ProgressionRecorder | None = None,
) -> NextDecision:
    """Commit a plan a caller already computed with :func:`plan_advance`.

    The caller planned first (the bridge resolves a WP-iteration step's
    workspace before anything is persisted) and commits THAT plan -- the
    engine does not plan a second time. The plan is refused with
    :class:`StaleAdvancePlan`, writing nothing, when the run's persisted state
    is no longer the state it was planned from (or no longer carries the step
    the caller evaluated at bootstrap, ``plan.expected_issued_step``):
    committing it would overwrite newer progress or complete a step this caller
    never ran (#5682). Two overlapping committers are additionally serialised by
    the per-run-dir lock below, so neither the plan→commit window nor the
    commit→commit window can let two writers both pass and both append (#5854).

    ``before_run_completed`` is an abort-only guard called on the transition
    into terminal, after the stale-plan check and before anything is appended
    or emitted; if it raises, the error propagates and nothing was written (no
    event, no emission, no ``state.json``), so an abort leaves the run exactly
    as it was.

    The whole re-read -> validate -> append -> write is serialised under the
    per-run-dir cursor lock (FR-003): the re-read, both staleness checks, and
    :func:`_commit_advance`'s writes all happen under one held lock, so two
    overlapping advances cannot both pass the check and both append (#5854). A
    contended lock that cannot be acquired within the bounded wait raises
    :class:`kernel.locks.LockAcquireTimeout`, which the caller maps to a
    ``blocked`` Decision.
    """
    run_dir = Path(run_ref.run_dir)
    with run_cursor_lock(run_dir):
        _refuse_stale_plan(run_dir, plan)
        _commit_advance(run_ref, plan, agent_id, emitter or NullEmitter(), before_run_completed=before_run_completed, record=record)
    return plan.decision


def _refuse_stale_plan(run_dir: Path, plan: AdvancePlan) -> None:
    """Refuse a plan the run moved past -- the ONE staleness authority, with a
    widened window (#5682). Call inside the run-cursor lock.

    Two coverings, same :class:`StaleAdvancePlan` authority:

    * ``live != plan.source`` -- the run changed between plan and commit (the
      pre-existing plan->commit check).
    * ``live.issued_step_id != plan.expected_issued_step`` (when the caller
      supplied an expected step) -- the run's issued step is no longer the one
      the caller evaluated at bootstrap, so a peer landed in the bootstrap->plan
      window; committing would complete a step this caller never ran.
    """
    live = _read_snapshot(run_dir)
    if live != plan.source:
        raise StaleAdvancePlan(f"Run '{plan.source.run_id}' changed after the advance was planned; plan again.")
    if plan.expected_issued_step is not None and live.issued_step_id != plan.expected_issued_step:
        raise StaleAdvancePlan(
            f"Run '{plan.source.run_id}' issued step changed since it was evaluated "
            f"(expected {plan.expected_issued_step!r}, found {live.issued_step_id!r}); plan again."
        )


def validate_binding(value: Any, context_type: ContextType) -> tuple[bool, str | None]:
    """Validate a resolved binding against declared validation rules.

    Args:
        value: The resolved value to validate
        context_type: ContextType with validation rules

    Returns:
        (is_valid, error_message) tuple
        If valid: (True, None)
        If invalid: (False, human-readable error message)
    """
    if not context_type.validation:
        # No validation rules; binding is valid
        return (True, None)

    # Validate each rule
    for rule_name, rule_value in context_type.validation.items():
        is_valid, error = _validate_rule(value, rule_name, rule_value)
        if not is_valid:
            return (False, error)

    return (True, None)


def _validate_rule(value: Any, rule_name: str, rule_value: Any) -> tuple[bool, str | None]:
    """Validate a single rule.

    Args:
        value: The value to validate
        rule_name: Name of the validation rule
        rule_value: The rule specification/pattern (optional, depends on rule type)

    Returns:
        (is_valid, error_message) tuple

    Validation rules:
    - artifact_exists: Check if file exists at path (uses bound value as path, or rule_value if provided)
    - path_exists: Check if directory exists (uses bound value as path, or rule_value if provided)
    - slug_format: Check if value matches regex pattern (uses rule_value as pattern)
    """
    if rule_name == "artifact_exists":
        # Check if file exists at the path
        # Boolean True → validate bound value; False → skip; string → explicit path override
        if isinstance(rule_value, bool):
            if not rule_value:
                return (True, None)  # rule disabled
            check_path = str(value)
        elif rule_value:
            check_path = str(rule_value)  # explicit path override
        else:
            check_path = str(value)  # None/falsy → use bound value
        path = Path(check_path)
        if not path.exists() or not path.is_file():
            if rule_value and not isinstance(rule_value, bool):
                return (False, f"artifact_exists rule failed: expected artifact at {rule_value}, got {value}")
            else:
                return (False, f"artifact_exists: Artifact does not exist at {value}")
        return (True, None)

    elif rule_name == "path_exists":
        # Check if directory exists
        # Boolean True → validate bound value; False → skip; string → explicit path override
        if isinstance(rule_value, bool):
            if not rule_value:
                return (True, None)  # rule disabled
            check_path = str(value)
        elif rule_value:
            check_path = str(rule_value)  # explicit path override
        else:
            check_path = str(value)  # None/falsy → use bound value
        path = Path(check_path)
        if not path.exists() or not path.is_dir():
            if rule_value and not isinstance(rule_value, bool):
                return (False, f"path_exists rule failed: expected directory at {rule_value}, got {value}")
            else:
                return (False, f"path_exists: Directory does not exist at {value}")
        return (True, None)

    elif rule_name == "slug_format":
        # Check if value matches regex pattern
        # rule_value MUST be provided for this rule (the regex pattern)
        pattern = str(rule_value)
        if not re.match(f"^{pattern}$", str(value)):
            return (False, f"slug_format rule failed: value '{value}' does not match pattern '{pattern}'")
        return (True, None)

    else:
        return (False, f"Unknown validation rule '{rule_name}': supported rules are artifact_exists, path_exists, slug_format")
