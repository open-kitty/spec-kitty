"""Public API for the invocation package.

This package provides the core primitives for profile-governed invocations:
- ProfileInvocationExecutor — opens, records and closes standalone Ops
- OpStartedEvent / OpCompletedEvent — the v2 JSONL audit trail event models
- InvocationWriter — append-only JSONL writer
- Structured error types
- MinimalViableTrailPolicy — three-tier trail contract
- tier_eligible / promote_to_evidence — tier helpers
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from specify_cli.invocation.errors import (
    AlreadyClosedError,
    InvocationError,
    InvocationWriteError,
    LegacyRecordError,
)
from specify_cli.invocation.lifecycle import (
    LIFECYCLE_LOG_RELATIVE_PATH,
    LifecycleGroup,
    append_lifecycle_record,
    compute_pairing_rate,
    doctor_orphan_report,
    find_latest_unpaired_started,
    find_orphans,
    group_by_action,
    lifecycle_log_path,
    make_canonical_action_id,
    read_lifecycle_records,
    write_paired_completion,
    write_started,
)
from specify_cli.invocation.record import (
    EvidenceArtifact,
    MINIMAL_VIABLE_TRAIL_POLICY,
    MinimalViableTrailPolicy,
    OpCompletedEvent,
    OpStartedEvent,
    ProfileInvocationPhase,
    ProfileInvocationRecord,
    TIER_3_ACTIONS,
    TierEligibility,
    TierPolicy,
    parse_op_event,
    promote_to_evidence,
    tier_eligible,
    validate_invocation_id,
)
from specify_cli.invocation.writer import InvocationWriter

# ``executor`` is the heaviest submodule of this package (it reaches the git
# commit helpers). Importing ANY submodule runs this ``__init__``, so its
# re-exports are deferred via PEP 562 to keep the ``next`` hot path's cold start
# lean (NFR-003, #614).
if TYPE_CHECKING:
    from specify_cli.invocation.executor import (
        InvocationPayload,
        ProfileInvocationExecutor,
    )

_LAZY_EXPORTS: dict[str, str] = {
    "InvocationPayload": "executor",
    "ProfileInvocationExecutor": "executor",
}


def __getattr__(name: str) -> Any:
    """Lazily resolve the ``executor`` re-exports (PEP 562)."""
    submodule = _LAZY_EXPORTS.get(name)
    if submodule is not None:
        import importlib

        module = importlib.import_module(f"specify_cli.invocation.{submodule}")
        value = getattr(module, name)
        globals()[name] = value  # cache so __getattr__ fires at most once per name
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "AlreadyClosedError",
    "EvidenceArtifact",
    "InvocationError",
    "InvocationPayload",
    "InvocationWriteError",
    "InvocationWriter",
    "LIFECYCLE_LOG_RELATIVE_PATH",
    "LegacyRecordError",
    "LifecycleGroup",
    "MINIMAL_VIABLE_TRAIL_POLICY",
    "MinimalViableTrailPolicy",
    "OpCompletedEvent",
    "OpStartedEvent",
    "ProfileInvocationExecutor",
    "ProfileInvocationPhase",
    "ProfileInvocationRecord",
    "TIER_3_ACTIONS",
    "TierEligibility",
    "TierPolicy",
    "append_lifecycle_record",
    "compute_pairing_rate",
    "doctor_orphan_report",
    "find_latest_unpaired_started",
    "find_orphans",
    "group_by_action",
    "lifecycle_log_path",
    "make_canonical_action_id",
    "parse_op_event",
    "promote_to_evidence",
    "read_lifecycle_records",
    "tier_eligible",
    "validate_invocation_id",
    "write_paired_completion",
    "write_started",
]
