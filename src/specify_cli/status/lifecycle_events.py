"""Lifecycle rows: the Mission-level lifecycle writers, and the filters for old local rows.

A Mission's lifecycle rows (``MissionCreated``, the Specify/Plan/Tasks phases, ``WPCreated``,
``ReviewerSelfApproval``, ``MissionReopened`` and ``FollowUpRecorded``) are written through the
Events services by :func:`specify_cli.status.mission_rows.record_mission_event`, as the generated
client's payload models; each writer returns the minted ``event_id``. Nothing here writes them to a
local file. ``MissionCreated`` is the one write that starts a Mission's ledger (FR-004).

What stays local:

* ``ProjectInitialized`` is a project-level event in ``<repo_root>/.kittify/canonical-events.jsonl``
  (:func:`emit_project_initialized` and the appender behind it); it is not a Mission row.
* The event-type registry (:data:`LIFECYCLE_EVENT_TYPES`, :data:`AUTHORITATIVE_NON_LANE_EVENT_TYPES`)
  lets the readers and repairs of ``status.events.jsonl`` skip the lifecycle rows earlier releases
  wrote there. Those files stay as they are; nothing reads their lifecycle rows.
"""

from __future__ import annotations

import json
import logging
from contextlib import AbstractContextManager, nullcontext
from pathlib import Path
from typing import TYPE_CHECKING, Any
from collections.abc import Iterable, Mapping

from kernel.clock import datetime, now_utc, now_utc_iso, parse_iso
from spec_kitty_events import PROJECT_INITIALIZED
from specify_cli.workspace.root_resolver import WorkspaceRootNotFound, resolve_canonical_root

from .locking import feature_status_lock, project_event_log_lock
from .mission_write import mission_lock_key
from .models import Lane as _Lane
from .mission_rows import MissionRowType
from .store import append_raw_rows_atomic

if TYPE_CHECKING:
    from openkitty_events_mission_write_client import MissionCreatedPayload

logger = logging.getLogger(__name__)


class MissionNotCompletedError(RuntimeError):
    """Raised when a post-mission lifecycle event is emitted before completion.

    Post-mission facts (``MissionReopened`` / ``FollowUpRecorded``) are only
    valid once a mission has reached completion (#1926). This is the producer
    side of the invariant the sibling events-package reducer enforces on the
    consumer side. The emit helpers raise this fail-closed *before* writing any
    event, so a rejected emit leaves the log untouched.
    """

    def __init__(self, action: str, mission_slug: str) -> None:
        self.action = action
        self.mission_slug = mission_slug
        super().__init__(f"cannot {action}: mission {mission_slug!r} has not completed/merged")


# ---------------------------------------------------------------------------
# Event type constants: the Mission-level rows are named by Core's own
# :class:`~specify_cli.status.mission_rows.MissionRowType` (checked against the
# Events contract); ``ProjectInitialized`` is not a Mission row.
# ---------------------------------------------------------------------------

MISSION_CREATED: str = MissionRowType.MISSION_CREATED.value
SPECIFY_STARTED: str = MissionRowType.SPECIFY_STARTED.value
SPECIFY_COMPLETED: str = MissionRowType.SPECIFY_COMPLETED.value
PLAN_STARTED: str = MissionRowType.PLAN_STARTED.value
PLAN_COMPLETED: str = MissionRowType.PLAN_COMPLETED.value
TASKS_STARTED: str = MissionRowType.TASKS_STARTED.value
TASKS_COMPLETED: str = MissionRowType.TASKS_COMPLETED.value
WP_CREATED: str = MissionRowType.WP_CREATED.value
REVIEWER_SELF_APPROVAL: str = MissionRowType.REVIEWER_SELF_APPROVAL.value
MISSION_REOPENED: str = MissionRowType.MISSION_REOPENED.value
FOLLOW_UP_RECORDED: str = MissionRowType.FOLLOW_UP_RECORDED.value

# The post-mission lifecycle event types (WP01 / FR-001): the SINGLE public
# owner of this membership (#2884), read by ``status/lifecycle.py``. They record
# facts about a mission *after* it merged or closed: a re-open returning it to an
# actionable state, and a follow-up commit/PR attributed to it.
POST_MISSION_LIFECYCLE_EVENT_TYPES = frozenset({MISSION_REOPENED, FOLLOW_UP_RECORDED})

LIFECYCLE_EVENT_TYPES = frozenset(
    {
        PROJECT_INITIALIZED,
        MISSION_CREATED,
        SPECIFY_STARTED,
        SPECIFY_COMPLETED,
        PLAN_STARTED,
        PLAN_COMPLETED,
        TASKS_STARTED,
        TASKS_COMPLETED,
        WP_CREATED,
        REVIEWER_SELF_APPROVAL,
        MISSION_REOPENED,
        FOLLOW_UP_RECORDED,
    }
)

PROJECT_EVENTS_FILENAME = "canonical-events.jsonl"
MISSION_EVENTS_FILENAME = "status.events.jsonl"


# ---------------------------------------------------------------------------
# Authoritative non-lane event-type registry (#4897)
# ---------------------------------------------------------------------------

# The Decision Moment Protocol's own ``event_type`` vocabulary
# (``decisions/emit.py``, ``widen/flow.py``). ``status.events.jsonl`` is
# these events' CANONICAL store, NOT a prunable mirror:
# ``decisions/index_fold.py`` rebuilds ``decisions/index.json`` FROM this
# log. Before this registry existed, ``migration/mission_state.py``'s
# ``_is_preserved_non_lane_row`` believed the opposite -- that
# ``decisions/index.json`` was canonical and this copy disposable -- and
# quarantined these rows out of a healthy mission on every
# ``doctor mission-state --fix`` (#4897).
_DECISION_POINT_EVENT_TYPES: frozenset[str] = frozenset(
    {
        "DecisionPointOpened",
        "DecisionPointResolved",
        "DecisionPointDeferred",
        "DecisionPointCanceled",
        "DecisionPointWidened",
    }
)

#: SINGLE authority (#4897) for "this ``event_type`` row is an authoritative
#: non-lane record that shares ``status.events.jsonl`` and MUST survive
#: every repair/prune pass over that file". Consulted by BOTH the durable
#: reader (:func:`specify_cli.status.store.is_non_lane_event`) and the
#: mission-state repair
#: (:func:`specify_cli.migration.mission_state._is_preserved_non_lane_row`).
#: Before this registry existed the two consulted divergent hand-maintained
#: sets -- the reader treated ANY ``event_type`` as non-lane while the
#: repair preserved only :data:`LIFECYCLE_EVENT_TYPES` -- which silently
#: quarantined ``DecisionPoint*`` rows out from under a healthy mission
#: (#4897), continuing a recurring whack-a-field class (#2376 retrospective,
#: #3066 ``WPStatusChanged``, #3541 ``review_result``). A future event type
#: that both the reader and the repair must agree is non-lane-and-preserved
#: belongs in this union, not in a new parallel list in either consumer.
AUTHORITATIVE_NON_LANE_EVENT_TYPES: frozenset[str] = LIFECYCLE_EVENT_TYPES | _DECISION_POINT_EVENT_TYPES


#: ``schema_version`` of the rows the retired ``migrate_lifecycle_envelope`` migration wrote.
_REWRITTEN_ENVELOPE_SCHEMA_VERSION = "3.0.0"

#: The keys that migration added to every row it rewrote.
_REWRITTEN_ENVELOPE_ADDED_KEYS = frozenset({"build_id", "causation_id", "correlation_id", "data_tier", "lamport_clock", "node_id"})


def is_rewritten_lifecycle_envelope(row: Mapping[str, Any]) -> bool:
    """Return True when *row* is a lifecycle row the retired envelope migration rewrote (#8095).

    ``migrate_lifecycle_envelope`` rewrote lifecycle rows that carried a ``project_uuid``
    from the shape this module writes to a 14-key envelope: ``schema_version`` ``"3.0.0"``,
    no ``aggregate_type``, and six added keys. It skipped rows without a ``project_uuid``
    and ``ReviewerSelfApproval`` rows. The migration is removed and nothing rewrites such
    rows back, so a log a 4.0.0 pre-release migrated may still hold them. They record the
    same ``event_type`` and ``payload`` as before; a reader that checks the envelope accepts
    this one historical shape beside the current one. No writer produces it.
    """
    event_type = row.get("event_type")
    return (
        row.get("schema_version") == _REWRITTEN_ENVELOPE_SCHEMA_VERSION
        and "aggregate_type" not in row
        and row.get("project_uuid") is not None
        and _REWRITTEN_ENVELOPE_ADDED_KEYS.issubset(row)
        and isinstance(event_type, str)
        and event_type in LIFECYCLE_EVENT_TYPES
        and event_type != REVIEWER_SELF_APPROVAL
    )


def is_authoritative_non_lane_event_type(event_type: object) -> bool:
    """Return True when *event_type* is a known authoritative non-lane type.

    Typed ``object`` (not ``str``) because every call site passes
    ``row.get("event_type")`` directly, which may be any JSON value -- or
    absent, i.e. ``None`` -- for a malformed row.
    """
    return isinstance(event_type, str) and event_type in AUTHORITATIVE_NON_LANE_EVENT_TYPES


# ---------------------------------------------------------------------------
# Path resolvers
# ---------------------------------------------------------------------------


def project_event_log_path(repo_root: Path) -> Path:
    """Return the canonical project-level event log path for *repo_root*."""
    return repo_root / ".kittify" / PROJECT_EVENTS_FILENAME


def mission_event_log_path(feature_dir: Path) -> Path:
    """Return the canonical mission-level event log path for *feature_dir*."""
    return feature_dir / MISSION_EVENTS_FILENAME


# ---------------------------------------------------------------------------
# Reading & writing
# ---------------------------------------------------------------------------


def _iso_str_to_datetime(iso: str | None) -> datetime | None:
    """Parse an ISO-8601 string to a timezone-aware datetime, or return None.

    Used at payload-construction boundaries where callers pass ``str | None``
    but the ``spec_kitty_events`` 6.0.0 Pydantic models expect ``datetime | None``.
    ``datetime.fromisoformat`` handles the full RFC 3339 / ISO 8601 subset that
    Python's own ``datetime.isoformat()`` produces, so round-trips are lossless.
    """
    if iso is None:
        return None
    return parse_iso(iso)


def _generate_event_id() -> str:
    try:
        from ulid import ULID

        return str(ULID())
    except Exception:  # pragma: no cover — fallback for stripped envs
        import uuid

        return uuid.uuid4().hex


def _read_lifecycle_lines(path: Path) -> list[dict[str, Any]]:
    """Best-effort read of lifecycle event dicts from a JSONL file.

    Tolerates missing files, blank lines, and corrupted lines (the
    bad lines are skipped with a debug log). Only entries that carry
    a top-level ``event_type`` are returned: any sibling format (e.g.
    ``WPStatusChanged`` payloads written by the status reducer) is
    filtered out so callers can scan lifecycle history in isolation.
    """
    if not path.exists():
        return []
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        logger.debug("Could not read lifecycle log %s: %s", path, exc)
        return []
    return _lifecycle_events_from_text(text)


def _lifecycle_events_from_text(text: str) -> list[dict[str, Any]]:
    """Lifecycle event dicts from raw JSONL text: blank and non-JSON lines skipped, only rows with a string ``event_type``."""
    out: list[dict[str, Any]] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            logger.debug("Skipping non-JSON lifecycle line")
            continue
        if isinstance(obj, dict) and isinstance(obj.get("event_type"), str):
            out.append(obj)
    return out


def _atomic_append(path: Path, line: str) -> None:
    """Append a single serialized JSON line to *path*, crash-safely.

    F2-T1 (F2.md section 2.2/3.3): this used to be a plain ``O_APPEND``
    write with no locking and no temp-file+rename, structurally different
    from -- and racing against -- ``status/store.py``'s crash-safe primitive
    that also writes this same file. It now delegates to the shared
    write-ahead-then-atomic-rename primitive
    (:func:`specify_cli.status.store.append_raw_rows_atomic`) instead, so
    both writers of ``status.events.jsonl`` / ``.kittify/canonical-events.jsonl``
    use the identical durability mechanism. Locking is the caller's
    responsibility (:func:`append_lifecycle_event` acquires the lock that
    owns *path* before calling this). Kept as a named, single-line-oriented
    seam (rather than inlining) so existing write-failure tests can keep
    monkeypatching this exact name (compatibility, F2.md section 3.4).

    Behavior change, explicitly named (F2.md section 3.4 review follow-up):
    because this now delegates to ``append_raw_rows_atomic``, every lifecycle
    row is run through ``store.sanitize_event_for_log`` before it hits disk,
    same as ``StatusEvent`` rows. Previously lifecycle rows were never
    sanitized. No lifecycle payload field currently collides with the PII
    field set that helper strips (``machine_name``, ``hostname``,
    ``workspace_path``, ``developer_name``, ``developer_email``) or its
    ``session_started_at``/``session_ended_at`` rewrite, so there is no
    observed behavior change today -- but a future lifecycle payload field
    that happens to share one of those names will now be silently stripped,
    and that is intentional, not an oversight.
    """
    append_raw_rows_atomic(path, [json.loads(line)])


def _lifecycle_write_lock(repo_root: Path | None, mission_dir: Path | None) -> AbstractContextManager[Path | None]:
    """Return the lock context that guards a lifecycle log writer.

    Mission-scoped writes (``mission_dir`` provided, i.e. every appender
    except ``ProjectInitialized``) use the SAME mission-keyed
    :func:`feature_status_lock` that ``status/emit.py``'s
    ``emit_status_transition`` uses for ``status.events.jsonl`` -- this is
    what closes the F2-T1 lost-write race, since both writers now serialize
    on one lock file. Project-scoped writes (``ProjectInitialized``) use the
    sibling :func:`project_event_log_lock`. When *repo_root* cannot be
    resolved (the log path is not inside any git repo -- an edge case for
    ad-hoc/non-repo callers) locking is skipped, matching this module's
    pre-existing best-effort, never-raise contract; the write itself still
    goes through the crash-safe primitive either way.
    """
    if repo_root is None:
        return nullcontext()
    lock: AbstractContextManager[Path | None] = (
        feature_status_lock(repo_root, mission_lock_key(mission_dir, repo_root=repo_root)) if mission_dir is not None else project_event_log_lock(repo_root)
    )
    return lock


# canonical-producer-exempt: #1198 -- local lifecycle JSONL envelope.
def _build_envelope(
    event_type: str,
    payload: Mapping[str, Any],
    *,
    aggregate_id: str,
    aggregate_type: str,
    project_uuid: str | None = None,
    project_slug: str | None = None,
    schema_version: str = "5.0.0",
) -> dict[str, Any]:
    return {  # canonical-producer-exempt: #1198 — see function-level comment above
        "event_id": _generate_event_id(),
        "event_type": event_type,
        "aggregate_id": aggregate_id,
        "aggregate_type": aggregate_type,
        "schema_version": schema_version,
        "timestamp": now_utc_iso(),
        "payload": dict(payload),
        "project_uuid": project_uuid,
        "project_slug": project_slug,
    }


def _repo_root_for_lifecycle_log(log_path: Path | None) -> Path | None:
    """Resolve the canonical repo root for *log_path* via ``resolve_canonical_root``.

    Routes to the existing public pure resolver (D-12 / FR-001) — CWD-invariant
    across primary checkout, coord worktree, and submodule topologies.  Returns
    ``None`` when the log path is absent or not inside any git repo.
    """
    if log_path is None:
        return None
    try:
        return Path(resolve_canonical_root(log_path.parent))
    except WorkspaceRootNotFound:
        return None


def fanout_lifecycle_event(
    envelope: Mapping[str, Any],
    *,
    log_path: Path | None,
) -> None:
    """Offer a persisted lifecycle *envelope* to registered fan-out handlers.

    This is the explicit fan-out half of lifecycle emission. It never
    writes the local JSONL log; callers that need the traditional composed
    behavior should continue to use :func:`append_lifecycle_event`.

    Passes *log_path*'s directory straight through as the fan-out ``repo_root``
    rather than pre-resolving it with :func:`_repo_root_for_lifecycle_log`
    (git-only, no ``.kittify`` fallback), so an unresolvable log path is not
    collapsed to ``None`` here (#5181/m2). Registered handlers receive only
    ``envelope`` and ``log_path``; ``repo_root`` is absorbed by the adapter.
    """
    from specify_cli.status.adapters import fire_lifecycle_fanout

    repo_root = log_path.parent if log_path is not None else None
    fire_lifecycle_fanout(envelope=envelope, log_path=log_path, repo_root=repo_root)


def _match_lifecycle_event(
    candidate: Mapping[str, Any],
    *,
    event_type: str,
    dedup_keys: Mapping[str, Any],
) -> bool:
    if candidate.get("event_type") != event_type:
        return False
    payload = candidate.get("payload") or {}
    if not isinstance(payload, Mapping):
        return False
    return all(_dedup_value_matches(key, payload.get(key), expected) for key, expected in dedup_keys.items())


def _dedup_value_matches(key: str, actual: Any, expected: Any) -> bool:
    if actual == expected:
        return True
    if key == "artifact_path" and isinstance(actual, str) and isinstance(expected, str):
        return Path(actual).name == Path(expected).name
    return False


def has_lifecycle_event(
    log_path: Path,
    *,
    event_type: str,
    dedup_keys: Mapping[str, Any],
) -> bool:
    """Return True if the log already contains a matching lifecycle event."""
    return any(_match_lifecycle_event(entry, event_type=event_type, dedup_keys=dedup_keys) for entry in _read_lifecycle_lines(log_path))


def persist_lifecycle_event_local(
    log_path: Path,
    event_type: str,
    payload: Mapping[str, Any],
    *,
    aggregate_id: str,
    aggregate_type: str,
    project_uuid: str | None = None,
    project_slug: str | None = None,
    dedup_keys: Mapping[str, Any] | None = None,
    mission_slug: str | None = None,
    repo_root: Path | None = None,
) -> dict[str, Any] | None:
    """Persist a lifecycle event locally without invoking fan-out handlers.

    Returns the persisted event envelope, or ``None`` when the append was
    skipped because an event with the same ``(event_type, dedup_keys)``
    tuple is already on disk. Failures fall back to a debug log; the
    function never raises so callers can chain it safely behind a
    fire-and-forget ``contextlib.suppress`` if they choose.

    ``mission_slug`` (F2-T1, F2.md section 3.3): pass the mission's slug for
    every mission-scoped appender (all of them except
    :func:`emit_project_initialized`) so the write is serialized under the
    SAME lock ``status/emit.py``'s ``emit_status_transition`` uses for that
    mission's ``status.events.jsonl`` -- closing the lost-write race between
    the two writers of that file. Leave it ``None`` for project-scoped
    writes (``.kittify/canonical-events.jsonl``), which lock on the sibling
    :func:`specify_cli.status.locking.project_event_log_lock` instead. The
    external return-value/never-raises contract is unchanged either way.

    ``repo_root`` (owned-checkout-lifecycle-authority WP09, review cycle 1
    issue 3, out-of-map declared edit): an optional caller-supplied lock
    root that skips :func:`_repo_root_for_lifecycle_log`'s
    ``resolve_canonical_root``/``get_main_repo_root`` walk when given. The
    lock itself resolves via the git COMMON dir either way
    (``feature_status_lock``/``project_event_log_lock``), which an owned
    checkout shares with its repository root by construction, so this is
    behaviour-preserving for every existing caller (default ``None`` keeps
    the resolve-from-``log_path`` path unchanged) -- it only lets an owned
    caller supply ``owned.repository_root`` directly instead of an owned
    checkout's write ever calling ``get_main_repo_root`` (the "the fact is
    the single internal representation" rule).
    """
    if event_type not in LIFECYCLE_EVENT_TYPES:
        logger.debug("Refusing to append unknown lifecycle event type %r", event_type)
        return None

    if dedup_keys and has_lifecycle_event(log_path, event_type=event_type, dedup_keys=dedup_keys):
        logger.debug(
            "Lifecycle event %s already present in %s; skipping append",
            event_type,
            log_path,
        )
        return None

    envelope = _build_envelope(
        event_type,
        payload,
        aggregate_id=aggregate_id,
        aggregate_type=aggregate_type,
        project_uuid=project_uuid,
        project_slug=project_slug,
    )
    resolved_repo_root = repo_root if repo_root is not None else _repo_root_for_lifecycle_log(log_path)
    try:
        with _lifecycle_write_lock(resolved_repo_root, log_path.parent if mission_slug is not None else None):
            _atomic_append(log_path, json.dumps(envelope, sort_keys=True))
    except OSError as exc:
        logger.warning("Could not persist %s event to %s: %s", event_type, log_path, exc)
        return None
    return envelope


def append_lifecycle_event(
    log_path: Path,
    event_type: str,
    payload: Mapping[str, Any],
    *,
    aggregate_id: str,
    aggregate_type: str,
    project_uuid: str | None = None,
    project_slug: str | None = None,
    dedup_keys: Mapping[str, Any] | None = None,
    mission_slug: str | None = None,
    repo_root: Path | None = None,
) -> dict[str, Any] | None:
    """Persist locally, then offer the same envelope to the lifecycle fan-out.

    This preserves the historical composed behavior for existing callers.
    Local persistence remains authoritative: a skipped or failed local write
    returns ``None`` and does not invoke a fan-out handler.

    ``repo_root``: see :func:`persist_lifecycle_event_local` -- passed
    straight through (owned-checkout-lifecycle-authority WP13, out-of-map
    declared edit).
    """
    envelope = persist_lifecycle_event_local(
        log_path,
        event_type,
        payload,
        aggregate_id=aggregate_id,
        aggregate_type=aggregate_type,
        project_uuid=project_uuid,
        project_slug=project_slug,
        dedup_keys=dedup_keys,
        mission_slug=mission_slug,
        repo_root=repo_root,
    )
    if envelope is not None:
        fanout_lifecycle_event(envelope, log_path=log_path)
    return envelope


# ---------------------------------------------------------------------------
# Convenience helpers (per event type)
# ---------------------------------------------------------------------------


def emit_project_initialized(
    repo_root: Path,
    *,
    project_uuid: str,
    project_slug: str | None,
    actor: str = "cli",
    runtime_version: str | None = None,
    initialized_at: str | None = None,
) -> dict[str, Any] | None:
    """Record a local ``ProjectInitialized`` event for *repo_root*.

    Idempotent on ``project_uuid``: re-running ``spec-kitty init`` (or any
    bootstrap flow) on an already-initialized project is a no-op.

    The payload is constructed via the canonical
    :class:`spec_kitty_events.project_lifecycle.ProjectInitializedPayload`
    so producer-time validation rejects any field that drifts from the
    contract (issues Priivacy-ai/spec-kitty#1198 / #1200).
    """
    from spec_kitty_events.project_lifecycle import ProjectInitializedPayload

    log_path = project_event_log_path(repo_root)
    payload = ProjectInitializedPayload(
        project_uuid=project_uuid,
        project_slug=project_slug,
        actor=actor,
        runtime_version=runtime_version,
        initialized_at=_iso_str_to_datetime(initialized_at) or now_utc(),
    ).model_dump(mode="json", exclude_none=False)
    return append_lifecycle_event(
        log_path,
        PROJECT_INITIALIZED,
        payload,
        aggregate_id=project_uuid,
        aggregate_type="Project",
        project_uuid=project_uuid,
        project_slug=project_slug,
        dedup_keys={"project_uuid": project_uuid},
    )


def _resolve_local_actor() -> str:
    """Resolve the opaque actor identifier for locally emitted mission moments.

    Same convention as the interview/charter ``_resolve_actor`` helpers (git
    ``user.email``, else ``"cli"``): an identifier, never free text, recorded
    verbatim, whatever its length. Never raises: an unresolvable identity
    degrades to ``"cli"``.
    """
    import subprocess

    try:
        result = subprocess.run(
            ["git", "config", "user.email"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        email = result.stdout.strip()
        if email:
            return email
    except Exception:  # noqa: BLE001 — git may be absent or misconfigured; fall back to "cli" identity
        pass
    return "cli"


def _record(feature_dir: Path, repo_root: Path, event_type: MissionRowType, payload: Any, *, actor: str, at: str | None = None) -> str:
    """Write one lifecycle row through the Mission-level writers' one door; its minted ``event_id``."""
    from specify_cli.status.mission_rows import record_mission_event

    event_id: str = record_mission_event(feature_dir, repo_root, event_type, payload.to_dict(), actor=actor, at=at)
    return event_id


def emit_mission_created(
    feature_dir: Path,
    repo_root: Path,
    payload: MissionCreatedPayload,
    *,
    actor: str,
) -> str:
    """Write the Mission's ``MissionCreated`` row: the one write that starts its ledger (FR-004). Returns its ``event_id``.

    *feature_dir* is the Mission directory holding ``meta.json`` (its ``mission_id`` addresses the ledger)
    and the recorded definition. *payload* comes from
    :func:`specify_cli.core.mission_payload.build_mission_created_payload`.
    """
    return _record(feature_dir, repo_root, MissionRowType.MISSION_CREATED, payload, actor=actor)


#: The phase rows :func:`emit_artifact_phase` writes, by ``event_type``.
_PHASE_TYPES: frozenset[str] = frozenset({SPECIFY_STARTED, SPECIFY_COMPLETED, PLAN_STARTED, PLAN_COMPLETED, TASKS_STARTED, TASKS_COMPLETED})


def _phase_payload(event_type: str, fields: dict[str, Any]) -> Any:
    from openkitty_events_mission_write_client import (
        PlanCompletedPayload,
        PlanStartedPayload,
        SpecifyCompletedPayload,
        SpecifyStartedPayload,
        TasksCompletedPayload,
        TasksStartedPayload,
    )

    models: dict[str, Any] = {
        SPECIFY_STARTED: SpecifyStartedPayload,
        SPECIFY_COMPLETED: SpecifyCompletedPayload,
        PLAN_STARTED: PlanStartedPayload,
        PLAN_COMPLETED: PlanCompletedPayload,
        TASKS_STARTED: TasksStartedPayload,
        TASKS_COMPLETED: TasksCompletedPayload,
    }
    return models[event_type](**fields)


def emit_artifact_phase(
    feature_dir: Path,
    repo_root: Path,
    *,
    event_type: str,
    mission_slug: str,
    mission_number: int | None = None,
    actor: str = "cli",
    artifact_path: str | None = None,
    summary: str | None = None,
    wp_count: int | None = None,
    at: str | None = None,
) -> str:
    """Write a Specify/Plan/Tasks phase row for the Mission in *feature_dir*; its ``event_id``.

    The payload is the generated client's model for *event_type*: ``artifact_path`` is optional on a
    Started row and required on a Completed one, ``summary`` is Completed-only and ``wp_count`` is
    ``TasksCompleted``-only (a field the contract does not carry is not sent). Each call is one write:
    a re-run of the producing command records the phase again, as a fact of that run.
    """
    if event_type not in _PHASE_TYPES:
        raise ValueError(f"Unsupported artifact phase event_type: {event_type!r}")
    fields: dict[str, Any] = {"mission_slug": mission_slug, "mission_number": mission_number, "actor": actor, "at": at or now_utc_iso()}
    if artifact_path is not None:
        fields["artifact_path"] = artifact_path
    if event_type.endswith("Completed") and summary is not None:
        fields["summary"] = summary
    if event_type == TASKS_COMPLETED:
        fields["wp_count"] = wp_count
    return _record(feature_dir, repo_root, MissionRowType(event_type), _phase_payload(event_type, fields), actor=actor, at=at)


def emit_wp_created(
    feature_dir: Path,
    repo_root: Path,
    *,
    mission_slug: str,
    wp_id: str,
    wp_title: str,
    wp_path: str | None = None,
    depends_on: Iterable[str] | None = None,
    actor: str = "cli",
    mission_number: int | None = None,
    created_at: str | None = None,
) -> str:
    """Write a ``WPCreated`` row for *wp_id*; its ``event_id`` (a re-run of finalize-tasks records it again)."""
    from openkitty_events_mission_write_client import WPCreatedPayload

    payload = WPCreatedPayload(
        mission_slug=mission_slug,
        mission_number=mission_number,
        wp_id=wp_id,
        wp_title=wp_title,
        wp_path=wp_path,
        depends_on=list(depends_on or []),
        actor=actor,
        created_at=created_at or now_utc_iso(),
    )
    return _record(feature_dir, repo_root, MissionRowType.WP_CREATED, payload, actor=actor)


def emit_reviewer_self_approval(
    feature_dir: Path,
    repo_root: Path,
    *,
    mission_slug: str,
    wp_id: str,
    implementing_actor: str,
    intended_reviewer: str,
    failure_reason: str,
    fallback_approved: bool = True,
    at: str | None = None,
) -> str:
    """Write that a WP was approved by its implementing actor after reviewer failure; its ``event_id``.

    The payload is the generated client's ``ReviewerSelfApprovalPayload``, so one the contract rejects
    (an empty ``failure_reason``, say) raises before anything is sent (#6438).
    """
    from openkitty_events_mission_write_client import ReviewerSelfApprovalPayload

    payload = ReviewerSelfApprovalPayload(
        mission_slug=mission_slug,
        wp_id=wp_id,
        implementing_actor=implementing_actor,
        intended_reviewer=intended_reviewer,
        failure_reason=failure_reason,
        fallback_approved=fallback_approved,
        timestamp=at or now_utc_iso(),
    )
    return _record(feature_dir, repo_root, MissionRowType.REVIEWER_SELF_APPROVAL, payload, actor=implementing_actor, at=at)


def _require_mission_completed(feature_dir: Path, *, action: str, mission_slug: str) -> None:
    """Fail-closed guard: raise unless the mission has reached completion (#1926).

    Lazy-imports :func:`is_mission_completed` to avoid a circular import
    (``lifecycle`` imports event-type constants from this module).
    """
    from specify_cli.status.lifecycle import is_mission_completed  # noqa: PLC0415

    if not is_mission_completed(feature_dir):
        raise MissionNotCompletedError(action, mission_slug)


def emit_mission_reopened(
    feature_dir: Path,
    repo_root: Path,
    *,
    mission_slug: str,
    reason: str,
    reopened_by: str,
    cleared_merge: Mapping[str, Any] | None = None,
    reopened_at: str | None = None,
) -> str:
    """Write that a merged/closed Mission was returned to an actionable state; its ``event_id``.

    Written *each* time (every re-open is a distinct fact). ``derive_mission_lifecycle`` treats a
    ``MissionReopened`` that postdates the last merge marker as the authority that makes the Mission
    actionable again (FR-002). ``cleared_merge`` is the snapshot of the ``merged_*`` fields the re-open
    command clears from ``meta.json`` afterwards, kept for audit.

    Fail-closed (#1926): a Mission can only be re-opened once it has reached completion; otherwise
    :class:`MissionNotCompletedError` is raised before anything is written. The payload is the generated
    client's ``MissionReopenedPayload`` (``reason`` non-empty), so a payload the contract rejects fails
    after the completion guard and before the write.
    """
    _require_mission_completed(feature_dir, action="re-open", mission_slug=mission_slug)
    from openkitty_events_mission_write_client import MissionReopenedPayload

    at = reopened_at or now_utc_iso()
    payload = MissionReopenedPayload(
        mission_slug=mission_slug,
        reason=reason,
        reopened_by=reopened_by,
        reopened_at=at,
        cleared_merge=dict(cleared_merge) if cleared_merge is not None else None,
    )
    return _record(feature_dir, repo_root, MissionRowType.MISSION_REOPENED, payload, actor=reopened_by, at=at)


def _follow_up_payload(follow_up_type: str, *, mission_slug: str, commit_sha: str | None, pr_number: int | None, recorded_by: str) -> Any:
    from openkitty_events_mission_write_client import FollowUpCommit, FollowUpPullRequest, FollowUpRecordedPayload

    if follow_up_type == "commit":
        if not commit_sha:
            raise ValueError("commit_sha is required when follow_up_type == 'commit'")
        return FollowUpRecordedPayload(FollowUpCommit(follow_up_type="commit", commit_sha=commit_sha, mission_slug=mission_slug, recorded_by=recorded_by))
    if follow_up_type == "pr":
        if pr_number is None:
            raise ValueError("pr_number is required when follow_up_type == 'pr'")
        return FollowUpRecordedPayload(FollowUpPullRequest(follow_up_type="pr", pr_number=pr_number, mission_slug=mission_slug, recorded_by=recorded_by))
    raise ValueError(f"follow_up_type must be 'commit' or 'pr', got {follow_up_type!r}")


def _follow_up_reference(payload: Any) -> tuple[str, object] | None:
    """``("commit", sha)`` or ``("pr", number)`` of a served or built ``FollowUpRecorded`` payload."""
    instance = getattr(payload, "actual_instance", payload)
    sha = getattr(instance, "commit_sha", None)
    if sha is not None:
        return ("commit", sha)
    number = getattr(instance, "pr_number", None)
    return ("pr", number) if number is not None else None


def emit_follow_up_recorded(
    feature_dir: Path,
    repo_root: Path,
    *,
    mission_slug: str,
    follow_up_type: str,
    commit_sha: str | None = None,
    pr_number: int | None = None,
    recorded_by: str,
    recorded_at: str | None = None,
) -> str | None:
    """Record a follow-up commit or PR against an already-completed Mission; its ``event_id``, or ``None`` when already recorded.

    ``follow_up_type`` is ``"commit"`` (requires ``commit_sha``) or ``"pr"`` (requires ``pr_number``).
    Fail-closed (#1926): a follow-up is a post-mission fact; recording one against a Mission that never
    completed raises :class:`MissionNotCompletedError` before anything is written.

    Idempotent on the reference: when the Mission's history already holds a ``FollowUpRecorded`` row
    naming the same commit (or the same PR), nothing is written and ``None`` is returned. A commit and
    the PR that contains it are distinct facts.
    """
    payload = _follow_up_payload(follow_up_type, mission_slug=mission_slug, commit_sha=commit_sha, pr_number=pr_number, recorded_by=recorded_by)
    _require_mission_completed(feature_dir, action="record follow-up", mission_slug=mission_slug)
    from specify_cli.status.lifecycle import post_mission_rows  # noqa: PLC0415 -- lifecycle imports this module

    reference = _follow_up_reference(payload)
    for row in post_mission_rows(feature_dir, repo_root):
        if row.event_type == FOLLOW_UP_RECORDED and _follow_up_reference(row.payload) == reference:
            return None
    return _record(feature_dir, repo_root, MissionRowType.FOLLOW_UP_RECORDED, payload, actor=recorded_by, at=recorded_at)


# ---------------------------------------------------------------------------
# Diagnostics / merge guard helpers
# ---------------------------------------------------------------------------


def _iter_status_event_objects(text: str) -> Iterable[dict[str, Any]]:
    """Yield reducer-style status events from raw mission log text."""
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and "event_type" not in obj:
            yield obj


def _is_bootstrap_status_event(obj: Mapping[str, Any]) -> bool:
    """Return True when the reducer event is a canonical bootstrap seed.

    Post-FSM (#1775 review M6) the canonical seed is ``genesis -> planned`` with
    ``force=False`` (``genesis -> planned`` is a real allowed edge, so finalize no
    longer forces it). The legacy forced ``planned -> planned`` seed is still
    recognised so historical event logs keep classifying correctly.
    """
    to_lane = obj.get("to_lane")
    if to_lane != "planned":
        return False
    from_lane = obj.get("from_lane")
    if from_lane == _Lane.GENESIS:
        return True
    # Legacy forced bootstrap seed (pre-FSM): planned -> planned with force=True.
    return bool(obj.get("force")) and from_lane in (None, "planned")


def has_non_bootstrap_status_history(feature_dir: Path) -> bool:
    """Return True when the mission status log contains a non-bootstrap event.

    Bootstrap-only history is the pathological state described in
    issue #1069: the canonical event log contains only forced
    ``planned -> planned`` events emitted by ``finalize-tasks`` even
    though work packages have advanced past planned on the local
    filesystem. This helper reads ``status.events.jsonl`` directly
    (without invoking the status reducer) so it can be used as a
    cheap pre-merge guard.
    """
    log_path = mission_event_log_path(feature_dir)
    if not log_path.exists():
        return False
    try:
        text = log_path.read_text(encoding="utf-8")
    except OSError:
        return False
    for obj in _iter_status_event_objects(text):
        to_lane = obj.get("to_lane")
        if to_lane != "planned":
            return True
        if _is_bootstrap_status_event(obj):
            # Bootstrap planned event — skip.
            continue
        # Non-bootstrap planned event (e.g. legitimate planned -> planned
        # repair with a non-None from_lane mismatch is unreachable but
        # treat any other planned event defensively as real history).
        return True
    return False


__all__ = [
    "PROJECT_INITIALIZED",
    "MISSION_CREATED",
    "SPECIFY_STARTED",
    "SPECIFY_COMPLETED",
    "PLAN_STARTED",
    "PLAN_COMPLETED",
    "TASKS_STARTED",
    "TASKS_COMPLETED",
    "WP_CREATED",
    "REVIEWER_SELF_APPROVAL",
    "MISSION_REOPENED",
    "FOLLOW_UP_RECORDED",
    "LIFECYCLE_EVENT_TYPES",
    "AUTHORITATIVE_NON_LANE_EVENT_TYPES",
    "is_authoritative_non_lane_event_type",
    "is_rewritten_lifecycle_envelope",
    "MISSION_EVENTS_FILENAME",
    "project_event_log_path",
    "mission_event_log_path",
    "fanout_lifecycle_event",
    "append_lifecycle_event",
    "has_lifecycle_event",
    "emit_project_initialized",
    "emit_mission_created",
    "emit_artifact_phase",
    "emit_wp_created",
    "emit_reviewer_self_approval",
    "emit_mission_reopened",
    "emit_follow_up_recorded",
    "has_non_bootstrap_status_history",
]
