"""Lifecycle rows: the Mission-level lifecycle writers, and the filters for old local rows.

A Mission's lifecycle rows (``MissionCreated``, the Specify/Plan/Tasks phases, ``WPCreated``,
``ReviewerSelfApproval``, ``MissionReopened`` and ``FollowUpRecorded``) are written through the
Events services by :func:`specify_cli.status.mission_rows.record_mission_event`, as the generated
client's payload models; each writer returns the minted ``event_id``. Nothing here writes them to a
local file. ``MissionCreated`` is the one write that starts a Mission's ledger (FR-004).

The former project-level ``ProjectInitialized`` row and its log are retired (Operator ruling,
Decision Moment 01MASGC2E0CR4T75DPBNMESCCK); with it went the last local appender.

What stays local:

* The event-type registry (:data:`LIFECYCLE_EVENT_TYPES`, :data:`AUTHORITATIVE_NON_LANE_EVENT_TYPES`)
  lets the readers and repairs of ``status.events.jsonl`` skip the lifecycle rows earlier releases
  wrote there. Those files stay as they are; nothing reads their lifecycle rows.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any
from collections.abc import Iterable, Mapping, Sequence

from kernel.clock import now_utc_iso

from .models import Lane as _Lane
from .mission_rows import MissionRowType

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


def mission_event_log_path(feature_dir: Path) -> Path:
    """Return the canonical mission-level event log path for *feature_dir*."""
    return feature_dir / MISSION_EVENTS_FILENAME


# ---------------------------------------------------------------------------
# The Mission lifecycle writers (Events services)
# ---------------------------------------------------------------------------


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


def is_missing_ledger_refusal(exc: BaseException) -> bool:
    """Whether *exc* refuses a lifecycle write because the Mission has no ledger (``MISSION_LEDGER_NOT_FOUND``, FR-004).

    A Mission recorded before Events 13 has none, and only ``agent mission create`` starts one. Callers
    whose phase writes are otherwise non-blocking let this refusal through, so the command names it.
    """
    from specify_cli.status.mission_rows import MissionRowRefused

    return isinstance(exc, MissionRowRefused) and exc.error_code == MissionRowRefused.LEDGER_NOT_FOUND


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
    specify_started: Any | None = None,
) -> str:
    """Write the Mission's ``MissionCreated`` row: the one write that starts its ledger (FR-004). Returns its ``event_id``.

    *feature_dir* is the Mission directory holding ``meta.json`` (its ``mission_id`` addresses the ledger)
    and the recorded definition. *payload* comes from
    :func:`specify_cli.core.mission_payload.build_mission_created_payload`. *specify_started* (a
    ``SpecifyStartedPayload``) rides the same write, after ``MissionCreated``: one ordered group, all or
    nothing, so the specify phase is open from the ledger's first write (#1067).
    """
    from specify_cli.status.mission_rows import record_mission_events

    events = [(MissionRowType.MISSION_CREATED, payload.to_dict())]
    if specify_started is not None:
        events.append((MissionRowType.SPECIFY_STARTED, specify_started.to_dict()))
    created_id: str = record_mission_events(feature_dir, repo_root, events, actor=actor)[0]
    return created_id


@dataclass(frozen=True)
class LifecycleFact:
    """One phase or ``WPCreated`` row to record: its type and the generated client's payload model."""

    event_type: MissionRowType
    payload: Any


#: The phase rows :func:`artifact_phase_fact` builds, by ``event_type``.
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


def specify_started_payload(mission_slug: str, *, actor: str, artifact_path: str | None, at: str | None = None) -> Any:
    """The generated client's ``SpecifyStartedPayload`` (for the create, which sends it with ``MissionCreated``)."""
    fields: dict[str, Any] = {"mission_slug": mission_slug, "actor": actor, "at": at or now_utc_iso()}
    if artifact_path is not None:
        fields["artifact_path"] = artifact_path
    return _phase_payload(SPECIFY_STARTED, fields)


def artifact_phase_fact(
    event_type: str,
    *,
    mission_slug: str,
    mission_number: int | None = None,
    actor: str = "cli",
    artifact_path: str | None = None,
    summary: str | None = None,
    wp_count: int | None = None,
    at: str | None = None,
) -> LifecycleFact:
    """A Specify/Plan/Tasks phase row, for :func:`record_lifecycle_facts_once`.

    The payload is the generated client's model for *event_type*: ``artifact_path`` is optional on a
    Started row and required on a Completed one, ``summary`` is Completed-only and ``wp_count`` is
    ``TasksCompleted``-only (a field the contract does not carry is not sent).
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
    return LifecycleFact(MissionRowType(event_type), _phase_payload(event_type, fields))


def wp_created_fact(
    *,
    mission_slug: str,
    wp_id: str,
    wp_title: str,
    wp_path: str | None = None,
    depends_on: Iterable[str] | None = None,
    actor: str = "cli",
    mission_number: int | None = None,
    created_at: str | None = None,
) -> LifecycleFact:
    """The ``WPCreated`` row of *wp_id*, for :func:`record_lifecycle_facts_once`."""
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
    return LifecycleFact(MissionRowType.WP_CREATED, payload)


def _fact_identity(event_type: str, payload: Any) -> tuple[str, str | None]:
    """What makes a phase or ``WPCreated`` row the same fact: its type, and the work package or the artifact's file name.

    The file name, not the path: a coordination checkout and the repository root name one artifact differently.
    """
    if event_type == WP_CREATED:
        return (event_type, payload.wp_id)
    artifact_path = getattr(payload, "artifact_path", None)
    return (event_type, Path(artifact_path).name if artifact_path else None)


def record_lifecycle_facts_once(feature_dir: Path, repo_root: Path, facts: Sequence[LifecycleFact], *, actor: str) -> tuple[str, ...]:
    """Record those of *facts* the Mission's ledger does not hold yet; the minted ``event_id`` of each row written.

    Re-running ``setup-plan`` or ``finalize-tasks`` therefore never records a phase or a work package's creation
    twice (Operator ruling, 28 Dec 2026). The Mission's history is read once per call, and the missing rows are
    sent in the given order as one all-or-nothing write (one per :data:`MAX_ROWS_PER_WRITE` rows); when none is
    missing, nothing is sent. A Mission with no ledger is refused ``MISSION_LEDGER_NOT_FOUND`` (FR-004).
    """
    from specify_cli.status.lifecycle import served_lifecycle_rows  # noqa: PLC0415 -- lifecycle imports this module
    from specify_cli.status.mission_rows import MAX_ROWS_PER_WRITE, record_mission_events

    types = tuple(dict.fromkeys(fact.event_type.value for fact in facts))
    held = {_fact_identity(row.event_type, row.payload) for row in served_lifecycle_rows(feature_dir, types, repo_root)}
    missing = [(fact.event_type, fact.payload.to_dict()) for fact in facts if _fact_identity(fact.event_type.value, fact.payload) not in held]
    event_ids: list[str] = []
    for start in range(0, len(missing), MAX_ROWS_PER_WRITE):
        event_ids.extend(record_mission_events(feature_dir, repo_root, missing[start : start + MAX_ROWS_PER_WRITE], actor=actor))
    return tuple(event_ids)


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
    "mission_event_log_path",
    "emit_mission_created",
    "is_missing_ledger_refusal",
    "specify_started_payload",
    "LifecycleFact",
    "artifact_phase_fact",
    "wp_created_fact",
    "record_lifecycle_facts_once",
    "emit_reviewer_self_approval",
    "emit_mission_reopened",
    "emit_follow_up_recorded",
    "has_non_bootstrap_status_history",
]
