"""Retrospective lifecycle rows: ``RetrospectiveCaptured``, ``RetrospectiveCaptureFailed``, ``RetrospectiveSkipped``.

Each is a Mission-level row of the Mission's ledger, written through
:func:`specify_cli.status.mission_rows.record_mission_event` (``contracts/mission-write``). The row is
addressed by the Mission's ``mission_id`` (``meta.json`` of its durable home) and names the definition
the Mission recorded; its payload is the generated client's model for the row type. Core sends no
event id, Lamport clock or schema version: the service mints the id and orders the ledger.

Readers ask the read service for these rows
(:func:`specify_cli.status.mission_rows.mission_history`); nothing here names a ledger file.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, Protocol

from specify_cli.retrospective.schema import (
    GenRetrospectiveRecord,
    ProvenanceKind,
    RecordValidationError,
)
from specify_cli.retrospective.writer import repo_relative_record_path, resolve_retrospective_home
from specify_cli.core.constants import RETROSPECTIVE_FILENAME

if TYPE_CHECKING:
    from openkitty_events_mission_write_client import RetrospectiveActor

    from specify_cli.status import MissionRowType

__all__ = ["Actor", "ActorKind", "FailureCategory", "SkipReasonSource", "emit_capture_failed", "emit_captured", "emit_skipped"]

ActorKind = Literal["human", "agent", "runtime"]
FailureCategory = Literal["missing_artifacts", "generator_exception", "schema_validation_error", "io_error", "other"]
SkipReasonSource = Literal["cli_flag", "config_flag", "ci_environment"]


@dataclass
class Actor:
    """Who made the row (the payload's ``actor``; its ``id`` is also the write's request actor)."""

    kind: ActorKind
    id: str
    display: str | None = None


class _Payload(Protocol):
    """A generated payload model (validated when built)."""

    def to_dict(self) -> dict[str, Any]: ...


def _retro_actor(actor: Actor) -> RetrospectiveActor:
    from openkitty_events_mission_write_client import RetrospectiveActor

    return RetrospectiveActor(kind=actor.kind, id=actor.id, display=actor.display)


def _record(repo_root: Path, mission_slug: str, row_type: MissionRowType, payload: _Payload, actor: Actor) -> str:
    """Write one row for the Mission in its durable home; the minted ``event_id``."""
    from specify_cli.status import record_mission_event

    if not mission_slug:
        raise ValueError("mission_slug must be non-empty to determine the Mission")
    feature_dir = resolve_retrospective_home(repo_root, mission_slug)
    event_id: str = record_mission_event(feature_dir, repo_root, row_type, payload.to_dict(), actor=actor.id)
    return event_id


def emit_captured(record: GenRetrospectiveRecord, repo_root: Path, *, provenance_kind: ProvenanceKind, actor: Actor) -> str:
    """Record a ``RetrospectiveCaptured`` row for *record*; the minted ``event_id``.

    Defense-in-depth: refuses ``provenance_kind == "synthesize_fabricate"`` with
    ``record.findings_status == "has_findings"`` (T014 / FR-014).

    Raises:
        RecordValidationError: synthesize_fabricate + has_findings.
        ValueError: Empty mission_slug on record.
        MissionRowRefused / StatusWriteRefused: the row could not be written; nothing was recorded.
    """
    from openkitty_events_mission_write_client import RetrospectiveCapturedPayload

    from specify_cli.status import MissionRowType

    if provenance_kind == "synthesize_fabricate" and record.findings_status == "has_findings":
        raise RecordValidationError(
            violation="synthesize_fabricate_findings_status_mismatch",
            detail=(
                "synthesize_fabricate provenance_kind MUST imply findings_status=ran_no_findings; "
                f"got findings_status={record.findings_status!r}. See data-model.md invariants."
            ),
        )
    if not record.mission_slug:
        raise ValueError("record.mission_slug must be non-empty to determine the Mission")

    # FR-001/003 (#2119): the record lives in the durable PRIMARY home; #5868: the row names it
    # repository-relative, so it never carries the operator's absolute home path.
    canonical_path = resolve_retrospective_home(repo_root, record.mission_slug) / RETROSPECTIVE_FILENAME
    payload = RetrospectiveCapturedPayload(
        actor=_retro_actor(actor),
        findings_status=record.findings_status,
        record_path=repo_relative_record_path(canonical_path, repo_root),
        generator_version=record.generator_version,
        policy_source=dict(record.policy_source),
        provenance_kind=provenance_kind,
        proposal_count=len(record.proposals),
        evidence_ref_count=len(record.evidence_refs),
    )
    return _record(repo_root, record.mission_slug, MissionRowType.RETROSPECTIVE_CAPTURED, payload, actor)


def emit_capture_failed(
    mission_slug: str,
    repo_root: Path,
    *,
    failure_category: FailureCategory,
    failure_message: str,
    remediation_hint: str | None,
    policy_source: dict[str, str],
    attempted_provenance_kind: ProvenanceKind,
    missing_artifacts: list[str] | None,
    actor: Actor,
) -> str:
    """Record a ``RetrospectiveCaptureFailed`` row (a capture that failed under ``failure_policy: warn``).

    Not written under ``failure_policy: block`` (the completion block carries the failure) or
    ``enabled: false`` (no attempt made). Returns the minted ``event_id``.
    """
    from openkitty_events_mission_write_client import RetrospectiveCaptureFailedPayload

    from specify_cli.status import MissionRowType

    payload = RetrospectiveCaptureFailedPayload(
        actor=_retro_actor(actor),
        failure_category=failure_category,
        failure_message=failure_message,
        remediation_hint=remediation_hint,
        policy_source=dict(policy_source),
        attempted_provenance_kind=attempted_provenance_kind,
        missing_artifacts=missing_artifacts,
    )
    return _record(repo_root, mission_slug, MissionRowType.RETROSPECTIVE_CAPTURE_FAILED, payload, actor)


def emit_skipped(
    mission_slug: str,
    repo_root: Path,
    *,
    skip_reason: str,
    skip_reason_source: SkipReasonSource,
    policy_source: dict[str, str],
    actor: Actor,
    would_have_attempted: bool = True,
) -> str:
    """Record a ``RetrospectiveSkipped`` row with its reason; the minted ``event_id``.

    ``spec-kitty retrospect backfill --emit-skipped`` writes it for a Mission it skips.

    Raises:
        ValueError: ``skip_reason`` is empty (the contract requires one).
    """
    from openkitty_events_mission_write_client import RetrospectiveSkippedPayload

    from specify_cli.status import MissionRowType

    if not skip_reason or not skip_reason.strip():
        raise ValueError("skip_reason MUST be non-empty per RetrospectiveSkipped contract")
    payload = RetrospectiveSkippedPayload(
        actor=_retro_actor(actor),
        skip_reason=skip_reason,
        skip_reason_source=skip_reason_source,
        policy_source=dict(policy_source),
        bypassed_provenance_kind="runtime_strict_gate",
        would_have_attempted=would_have_attempted,
    )
    return _record(repo_root, mission_slug, MissionRowType.RETROSPECTIVE_SKIPPED, payload, actor)
