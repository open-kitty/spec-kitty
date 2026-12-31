"""Canonical status engine for spec-kitty work package lifecycle.

Public API surface — all consumers import from this package.

The Mission's ledger, held by the Events services, is the sole authority for
mutable WP state. No frontmatter reads or writes occur in this module.
"""

from pathlib import Path
from typing import TYPE_CHECKING

from specify_cli.frontmatter import FrontmatterError

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from typing import Any

    from openkitty_events_mission_write_client import DefinitionReference

    from runtime.next.mission_definition import MissionDefinition

    from .read_client import History
    from .write_client import EventsWriteClient

from .models import (
    AgentAssignment,
    CurrentWpState,
    DoneEvidence,
    EventStream,
    GuardContext,
    InnerStateChanged,
    Lane,
    NON_DISPLAY_LANES,
    RepoEvidence,
    ReviewApproval,
    ReviewOverride,
    ReviewResult,
    Status,
    StatusEvent,
    SubtaskStatus,
    SubtaskValue,
    TERMINAL_SUBTASK_STATES,
    WP_ID_PATTERN,
    is_subtask_terminal,
    normalize_wp_id,
    resolve_subtask_status_alias,
    StatusSnapshot,
    TransitionRequest,
    ULID_PATTERN,
    VerificationResult,
    WPInnerStateDelta,
    FORCE_NOTE_HINT,
    FORCE_NOTE_REQUIRED,
    MIGRATION_ACTOR_PREFIX,
    SEED_SHAPED_IDENTITY_REFUSAL,
    actor_compact_identity,
    actor_full_identity,
    actor_identities_independent,
    review_separation,
    ReviewSeparation,
    actor_identity_str,
    is_migration_actor,
    refuse_seed_shaped_identity,
    decode_actor,
    parse_agent_boundary_string,
    get_all_lanes,
    get_all_lane_values,
    ProfileSource,
)
from .reducer import (
    SNAPSHOT_FILENAME,
    ReviewResultLookup,
    event_sourced_review_result,
    materialize_snapshot,
    review_result_from_state,
    wp_snapshot_state,
)
from .store import (
    EVENTS_FILENAME,
    StoreError,
    read_event_stream,
    read_events,
)
from .transitions import (
    CANONICAL_LANES,
    TERMINAL_LANES,
    is_terminal,
    lifecycle_allows_edge,
    refused_by_guards,
    resolve_lane_alias,
    validate_transition,
)
from .verdict_vocab import (
    # 2026-08-07 (landing fix, verdict-seam-write-unification #3245): promoted
    # onto the facade so the four repo-wide callers of the artifact<->event
    # verdict bridge (agent_utils.status, tasks_parsing_validation,
    # tasks_verdict_persistence) resolve it WITHOUT a direct
    # ``specify_cli.status.verdict_vocab`` import
    # (test_status_module_boundary.py SR-2).
    is_changes_requested,
    to_artifact_verdict,
    # WP01 (verdict-seam-boundary-hardening-01KZG179, FR-001/FR-006): promoted
    # the REST of the verdict_vocab public surface onto the facade -- WP02's
    # consumer migration needs EventVerdict (proof/events.py) and the three
    # constants (tasks_move_task.py) resolvable
    # WITHOUT a direct ``specify_cli.status.verdict_vocab`` import, same as the
    # two symbols promoted above.
    APPROVED,
    CHANGES_REQUESTED,
    EventVerdict,
    REJECTED,
    artifact_verdicts,
    emission_artifact_verdicts,
    emission_event_verdict,
    event_verdicts,
    is_approved,
    to_event_verdict,
)
from .review_result_parse import (
    # WP08 (worktree-root-resolution, FR-010/FR-011): promoted onto the facade
    # so the verdict surface (``agent status emit``) validates
    # ``--review-result-json`` through the status parser WITHOUT a direct
    # ``specify_cli.status.review_result_parse`` import
    # (test_status_module_boundary.py). Depends only on .models/.verdict_vocab,
    # both imported above -- no cycle.
    parse_review_result_json,
)
from .transition_context import (
    TransitionContext,
)
from .wp_state import (
    WPState,
    annotate,
    state_label,
    wp_state_for,
)
from .actor import (
    MERGE_ACTOR,
    ActorRole,
    actor_from_option,
    build_status_actor,
    build_system_actor,
    compose_status_actor,
    recorded_identity,
    role_for_hop,
    role_for_wp,
)
from .claim_release import planned_claim_release_fields
from .emit import (
    TransitionError,
    build_claim_policy_metadata,
    build_resolved_actor,
    build_self_asserting_actor,
    claim_policy_metadata,
    emit_inner_state_changed,
    emit_resolved_binding,
    emit_status_transition,
    done_move_evidence,
    readable_mission_work,
    resolve_mission_work,
    resolve_work_package_lifecycle,
)
from .transition_action_executor import (
    TRANSITION_ACTION_NOT_EXECUTABLE,
    ActionContext,
    Incorporation,
    TransitionActionRefused,
    actions_on,
    check_executable,
    mission_definition,
    mission_lifecycle,
)
from .operator_acts import (
    DISCONTINUED_KEY,
    OPERATOR,
    act_head,
    discontinuations,
    standing_acts,
)
from .standing import (
    accepted_states,
    INCORPORATION_KEY,
    STAGE_KEY,
    WorkStage,
    recorded_stage,
    Standing,
    delivers,
    ends_unlanded,
    finishes,
    has_ended,
    is_accepted,
    is_delivered,
    is_discontinued,
    is_finished,
    is_kept_out,
    is_undeclared,
    recorded_standing,
    satisfies_dependency,
    unfinished_wp_ids,
    unlanded_wp_ids,
    will_not_land,
)
from .resolved_binding import (
    ResolvedBinding,
)
from .work_states import (
    WorkStates,
    recorded_work_states,
    work_states,
)
from .wp_view import (
    AuthoredGroup,
    ResolvedGroup,
    WPView,
    reconstruct_wp_view,
    resolved_group_from_state,
)
from .wp_metadata import (
    WPMetadata,
    _Builder,
    OwnedFilesDeclaration,
    owned_files_declaration,
    read_authored_wp_frontmatter,
    read_authored_wp_frontmatter_lenient,
    read_wp_frontmatter,
    wp_task_files,
)
from .wp_status_metadata import (
    WPStatusChangeMetadata,
)

# The canonical renderer of a ``StatusEvent`` as its ``WPStatusChanged`` payload
# (#6449): the mission-state dry-run builds the payload through the contract model
# instead of hand-shaping a second dict.
from .wp_review import (
    review_override_of,
    resolve_snapshot_review,
)
from .lane_reader import (
    CanonicalStatusNotFoundError,
    LEGACY_UNINITIALIZED_SENTINEL,
    get_all_wp_lanes,
    get_all_wp_snapshots,
    get_wp_lane,
    has_event_log,
)
from .views import (
    git_operation_in_progress,
)
from .progress import (
    PROGRESS_SEMANTICS,
    ProgressResult,
    WPProgress,
    compute_done_percentage,
    compute_weighted_progress,
)
from .adapters import (
    fire_resolved_binding_fanout,
    fire_status_fanout,
    register_resolved_binding_fanout_handler,
    register_status_fanout_handler,
)
from .bootstrap import (
    BootstrapResult,
    bootstrap_canonical_state,
)
from .identity_audit import (
    IDENTITY_STATES,
    RESIDUE_REASONS,
    IdentityState,
    audit_repo,
    classify_mission,
    classify_walk_entry,
    find_ambiguous_selectors,
    find_duplicate_prefixes,
    summarize,
)
from .locking import (
    BOUNDED_STATUS_LOCK_TIMEOUT_SECONDS,
    UNBOUNDED_LOCK_WAIT,
    FeatureStatusLockTimeoutError,
    feature_status_lock,
)
from .preflight import (
    is_dossier_snapshot,
)
from .lifecycle import (
    MISSION_ABANDONED_THRESHOLD_DAYS,
    MISSION_RECENT_COMPLETION_WINDOW_DAYS,
    MISSION_CANCELLED_CODE,
    MISSION_STALE_THRESHOLD_DAYS,
    MissionLifecycleResult,
    cancelled_mission_refusal,
    derive_mission_lifecycle,
    is_mission_completed,
    is_mission_merged,
    merge_marker_at,
    PostMissionRow,
    reviewer_self_approvals,
)
from .validate import (
    ValidationResult,
    validate_done_evidence,
    validate_transition_legality,
)
from .aggregate import (
    ActiveWPStatus,
    CoordAuthorityUnavailable,
    InvalidMissionSlug,
    MissionMetadataUnavailable,
    MissionStatus,
)
from .lifecycle_events import (
    FOLLOW_UP_RECORDED,
    LIFECYCLE_EVENT_TYPES,
    POST_MISSION_LIFECYCLE_EVENT_TYPES,
    MISSION_CREATED,
    MISSION_REOPENED,
    PLAN_COMPLETED,
    PLAN_STARTED,
    REVIEWER_SELF_APPROVAL,
    SPECIFY_COMPLETED,
    SPECIFY_STARTED,
    TASKS_COMPLETED,
    TASKS_STARTED,
    WP_CREATED,
    MissionNotCompletedError,
    LifecycleFact,
    artifact_phase_fact,
    emit_follow_up_recorded,
    emit_mission_created,
    specify_started_payload,
    is_missing_ledger_refusal,
    emit_mission_cancelled,
    emit_mission_reopened,
    emit_reviewer_self_approval,
    record_lifecycle_facts_once,
    wp_created_fact,
    has_non_bootstrap_status_history,
    is_rewritten_lifecycle_envelope,
    _resolve_local_actor,
)
from .served_status import follow_served_rows, served_rows
from .tail_reader import (
    EMPTY_DIGEST,
    ResumeRefused,
    TailCursor,
    poll_once,
    tail_events,
    validate_resume_cursor,
)

from .views import (
    format_post_mission_events,
)
from .review_roles import (
    IMPLEMENTER_RESUBMISSION_ROLE,
    implementer_identities,
    generic_implementation_claimants,
    implementer_claim_target,
    implementer_release_target,
    independent_of_implementers,
    weakest_review_separation,
    is_latest_implementer,
    latest_implementer_actor,
    latest_implementer_event,
    latest_implementer_identity,
    latest_review_claimant,
    profileless_claim_warning,
    profileless_identity_warning,
    resubmitter_may_be_implementer,
    settled_unstarted,
)
from .review_standing import REVIEW_CLAIM_NOT_SEPARATED, judge_review
from .work_package_lifecycle import (
    GENERIC_IMPLEMENTATION_ACTORS,
    ActorClass,
    REVIEWER_NOT_NAMED,
    classify_actor,
    reviewer_not_named_refusal,
    is_participant,
    is_stand_in,
    WorkPackageClaimConflict,
    WorkPackageStartRejected,
    _actor_key,
    start_implementation_status,
    start_review_status,
)
from .doctor import (
    LedgerRepair,
    repair_ledgers,
    run_doctor,
)
from .doctor_husks import (
    WORKTREES_DIRNAME,
    RegisteredWorktreePaths,
    WorkspaceHuskRegistrationError,
    fix_workspace_husks,
    registered_worktree_paths,
    scan_workspace_husks,
)
from .dup_key_repair import (
    DuplicateKeyRepairError,
    detect_duplicate_key_artifacts,
    find_duplicate_keys_in_text,
    plan_artifact_repair,
)

# WP03 (mixed-lane-authorship-soundness-01M3M7Y0, FR-001): the lane-head
# stamp key, re-exported so WP04's consolidation reader resolves it via
# ``from specify_cli.status import LANE_HEAD_KEY`` -- SR-2
# (test_status_module_boundary.py) forbids a direct
# ``specify_cli.status.lane_head`` import outside this package.
# WP07 (consolidation-window-provenance-01M6Y84D, FR-002): the window-open key,
# re-exported the same way for the consolidation reader (WP08).
from .lane_head import (
    LANE_HEAD_KEY,
    # #7802: the pre-sync approval stamp key and the clone-local ref the review sync records.
    LANE_HEAD_PRESYNC_KEY,
    clear_pre_resolution_base,
    pre_resolution_base_ref,
    review_presync_ref,
    sits_on_through_merges,
    # review-context-wp-diff-01M774QF (#7578): the review range reads the live write-branch head
    # through the facade (SR-2); a re-export marker only, not advertised in ``__all__``.
    read_lane_head as read_lane_head,
)

# consolidation-window-provenance-01M6Y84D pre-PR fold (M5): the one ``wp_window`` codec,
# shared by the status writer and the consolidation reader, re-exported for SR-2.
from .wp_window import (
    WP_WINDOW_KEY,
    ParsedWpWindow,
    RecordedGapReason,
    parse_wp_window,
)

# review-context-wp-diff-01M774QF (#7578): the one FR-021 window-opener selector, moved here
# from ``consolidation/wp_attribution.py`` so ``runtime`` and ``review`` share it; SR-2.
from .wp_window_selector import (
    OpenerSelection,
    WindowGap,
    WindowGapReason,
    WindowOpen,
    is_migration_event,
    stamp_of,
    window_open_of,
    window_opener_events,
)

# concurrent-mission-writers-01M4BT23 WP01 (#5819): the Mission write primitive
# and the single_branch checkout claim lock. Kept in their own import block and
# their own ``__all__`` region below.
from .locking import (
    CHECKOUT_CLAIM_LOCK_TIMEOUT_SECONDS,
    write_checkout_claim_lock,
)
from .mission_write import (
    MISSION_WRITE_LOCK_TIMEOUT_SECONDS,
    locked_rewrite_text,
    mission_lock_key,
    mission_write_lock,
    registered_hold,
    transaction_lock_key,
)

# The write-service client shapes (ADR 2026-10-27-1), promoted onto the facade so the
# service launcher, resolution and `spec-kitty service` CLI (#6590) reach them without a
# direct status-submodule import (test_status_module_boundary.py).

# The one status read door (ADR 2026-11-06-2), re-exported so callers outside the
# status package import it from here (status module boundary, #7276).
from specify_cli.status.read_surface import (
    StatusReadSource,
    StatusReadSurface,
    decide_status_read,
    materialize_status,
    non_lane_checkout_holding_branch,
    read_status_events,
    read_status_stream,
    resolve_primary_partition_dir,
    resolve_status_read,
    topic_holder_mission_dir,
)

# lifecycle-consumption-and-legality-01MAMSVZ WP06 (coordinated out-of-map edit, R1): guard
# evaluation, re-exported so ``runtime.next.runtime_bridge_engine`` judges a step transition's
# guards through the facade (SR-2) instead of importing ``status.guards`` submodules.
from specify_cli.status.guards import (
    AssetVerdict,
    GuardInputs,
    GuardOutcome,
    GuardResult,
    TransitionEdge,
    decide,
    evaluate,
    run_asset_guard_on,
)

# authored-states-and-asset-guards WP15: the Mission-level row types, for the writers and readers
# of Mission rows (record_mission_event, mission_history below).
from specify_cli.status.mission_rows import MissionRowRefused, MissionRowType
from specify_cli.status.read_client import CoreReadCode, StatusReadRefused
from specify_cli.status.write_client import CoreWriteCode, StatusWriteRefused


def ledger_write_seam(repo_root: Path) -> "EventsWriteClient":
    """The launcher-bound Events write seam for *repo_root* (:func:`.ledger_services.write_seam`).

    Lazy: ``ledger_services`` reaches the service launcher, whose protocol module imports this package.
    """
    from .ledger_services import write_seam

    return write_seam(repo_root)


def mission_home(mission_dir: Path, artifact: str) -> Path:
    """The Mission directory that holds planning *artifact* (:func:`._mission_home.mission_home`)."""
    from ._mission_home import mission_home as _mission_home

    return _mission_home(mission_dir, artifact)


def require_mission_ledger(repo_root: Path, mission_id: str) -> None:
    """Refuse ``MISSION_LEDGER_NOT_FOUND`` by name when the Mission has no ledger (:func:`.mission_rows.require_mission_ledger`)."""
    from .mission_rows import require_mission_ledger as _require_mission_ledger

    _require_mission_ledger(repo_root, mission_id)


def work_package_row_definition(definition: "MissionDefinition") -> "DefinitionReference":
    """The ``definition`` of a work-package row (:func:`.row_definition.work_package_row_definition`)."""
    from .row_definition import work_package_row_definition as _work_package_row_definition

    reference: DefinitionReference = _work_package_row_definition(definition)
    return reference


def record_mission_event(
    feature_dir: Path,
    repo_root: Path,
    event_type: "MissionRowType",
    payload: "Mapping[str, Any]",
    *,
    actor: str,
    at: str | None = None,
    idempotency_key: str | None = None,
) -> str:
    """Write one Mission-level row for the Mission in *feature_dir* (:func:`.mission_rows.record_mission_event`)."""
    from .mission_rows import record_mission_event as _record_mission_event

    event_id: str = _record_mission_event(feature_dir, repo_root, event_type, payload, actor=actor, at=at, idempotency_key=idempotency_key)
    return event_id


def record_mission_events(
    feature_dir: Path,
    repo_root: Path,
    events: "Sequence[tuple[MissionRowType, Mapping[str, Any]]]",
    *,
    actor: str,
    idempotency_key: str | None = None,
    expected_previous_event_id: str | None = None,
) -> None:
    """Write Mission-level rows as one ordered group, all or nothing (:func:`.mission_rows.record_mission_events`)."""
    from .mission_rows import record_mission_events as _record_mission_events

    _record_mission_events(feature_dir, repo_root, events, actor=actor, idempotency_key=idempotency_key, expected_previous_event_id=expected_previous_event_id)


def mission_history(repo_root: Path, mission_id: str, event_types: "Sequence[MissionRowType]" = (), *, order: str = "asc", limit: int | None = None) -> "History":
    """The Mission's rows as served, in record order (:func:`.mission_rows.mission_history`)."""
    from .mission_rows import mission_history as _mission_history

    history: History = _mission_history(repo_root, mission_id, event_types, order=order, limit=limit)
    return history


def created_missions(repo_root: Path, mid8: str) -> "tuple[Any, ...]":
    """The served ``MissionCreated`` row of each Mission whose id starts with *mid8* (:func:`.mission_rows.created_missions`)."""
    from .mission_rows import created_missions as _created_missions

    rows: tuple[Any, ...] = _created_missions(repo_root, mid8)
    return rows


def require_project_activation(location: Path) -> None:
    """Refuse ``CHARTER_POINTER_UNREADABLE`` when the project of *location* could not name its Charter activation on a ledger row.

    The write seam refuses such a row itself; a command that writes one only after other changes
    asks here first, so that it stops with nothing changed.
    """
    from .ledger_services import project_activation

    project_activation(location)


def feature_event_log_missing_error(feature_dir: Path) -> str:
    """The error for a Mission the Events services hold no ledger for."""
    from .uninitialized_hint import feature_event_log_missing_error as _feature_event_log_missing_error

    return str(_feature_event_log_missing_error(feature_dir))


def uninitialized_status_error(mission_slug: str, wp_id: str, feature_dir: Path) -> str:
    """Return the cycle-aware missing-status message without eager dependency-graph imports."""
    from .uninitialized_hint import uninitialized_status_error as _uninitialized_status_error

    return str(_uninitialized_status_error(mission_slug, wp_id, feature_dir))


# WP13 (IC-07c) retired ``COORD_OWNED_STATUS_FILES`` -- the canonical status
# artifacts (event log + snapshot) frozenset -- onto the single canonical churn
# owner (``coordination.coherence.is_toolchain_generated_churn`` /
# ``mission_runtime.MissionArtifactKind.STATUS_STATE``, FR-012). Consumers that
# used to import this frozenset now classify by kind/path through that owner
# instead of a locally-duplicated basename set. ``EVENTS_FILENAME`` /
# ``SNAPSHOT_FILENAME`` remain -- only the derived exemption frozenset (and its
# 8 consumer call sites) was retired.

__all__ = [
    # PR 4 (#6195): the Events write seam and the work-package row definition, for the EventBridge adapter.
    "ledger_write_seam",
    # authored-states-and-asset-guards WP15: Mission-level rows, written and read through the Events services.
    "MissionRowType",
    "created_missions",
    "mission_history",
    "record_mission_event",
    "record_mission_events",
    "mission_home",
    "require_mission_ledger",
    "require_project_activation",
    "MissionRowRefused",
    "CoreReadCode",
    "CoreWriteCode",
    "StatusWriteRefused",
    "StatusReadRefused",
    "work_package_row_definition",
    # Transition actions (Charter ADR-0096): the executor's public face for consolidation.
    "TRANSITION_ACTION_NOT_EXECUTABLE",
    "ActionContext",
    "Incorporation",
    "TransitionActionRefused",
    "actions_on",
    "check_executable",
    "mission_definition",
    "INCORPORATION_KEY",
    "STAGE_KEY",
    "WorkStage",
    "recorded_stage",
    "Standing",
    "is_accepted",
    "delivers",
    "accepted_states",
    "ends_unlanded",
    "finishes",
    "has_ended",
    "is_delivered",
    "is_finished",
    "satisfies_dependency",
    "DISCONTINUED_KEY",
    "OPERATOR",
    "act_head",
    "discontinuations",
    "is_discontinued",
    "is_kept_out",
    "standing_acts",
    "is_undeclared",
    "recorded_standing",
    "unfinished_wp_ids",
    "unlanded_wp_ids",
    "will_not_land",
    "mission_lifecycle",
    # lifecycle-consumption-and-legality-01MAMSVZ WP06 (R1): guard evaluation for step transitions.
    "GuardInputs",
    "GuardOutcome",
    "GuardResult",
    "TransitionEdge",
    "decide",
    "evaluate",
    # authored-states-and-asset-guards-01MAPJKZ WP04: an asset guard on a step transition.
    "AssetVerdict",
    "run_asset_guard_on",
    "StatusReadSource",
    "StatusReadSurface",
    "decide_status_read",
    "materialize_status",
    "follow_served_rows",
    "served_rows",
    "non_lane_checkout_holding_branch",
    "read_status_events",
    "read_status_stream",
    "resolve_primary_partition_dir",
    "resolve_status_read",
    "topic_holder_mission_dir",
    "ActiveWPStatus",
    "LANE_HEAD_KEY",
    "LANE_HEAD_PRESYNC_KEY",
    "WP_WINDOW_KEY",
    "WorkStates",
    "recorded_work_states",
    "work_states",
    "ParsedWpWindow",
    "RecordedGapReason",
    "parse_wp_window",
    # review-context-wp-diff-01M774QF (#7578): the FR-021 window-opener selector.
    "OpenerSelection",
    "WindowGap",
    "WindowGapReason",
    "WindowOpen",
    "is_migration_event",
    "clear_pre_resolution_base",
    "pre_resolution_base_ref",
    "review_presync_ref",
    "sits_on_through_merges",
    "stamp_of",
    "window_open_of",
    "window_opener_events",
    # WP05 (verdict-seam-write-unification-01KZ9Q35, out-of-map): promoted onto
    # the facade so every verdict-authority reader (tasks_verdict_persistence,
    # agent_utils.status, tasks_parsing_validation, workflow_cores/executor)
    # can resolve the event-sourced verdict WITHOUT a direct
    # ``specify_cli.status.reducer`` import (SR-2, test_status_module_boundary.py).
    # This file is not in WP05's owned_files, but the promotion is a single,
    # mechanical two-name addition required by the contract's own stated public
    # API (contracts/verdict-authority-read.md names
    # ``event_sourced_review_result``/``ReviewResultLookup`` as the read seam);
    # without it the reader collapse cannot happen through the facade at all.
    "ReviewResultLookup",
    "event_sourced_review_result",
    # WP01 (verdict-seam-boundary-hardening-01KZG179, FR-006): promoted beside
    # its sibling ``event_sourced_review_result`` above -- the
    # snapshot-in-hand variant of the same read seam
    # (contracts/verdict-authority-read.md) so
    # ``post_merge/review_artifact_consistency.py`` can resolve it through
    # the facade instead of re-implementing the decode locally (C-002).
    "review_result_from_state",
    # WP08 (worktree-root-resolution, FR-010/FR-011): the canonical
    # ``--review-result-json`` parser, promoted onto the facade so both verdict
    # surfaces validate through it without a direct submodule import.
    "parse_review_result_json",
    "AgentAssignment",
    "CurrentWpState",
    "actor_compact_identity",
    "actor_full_identity",
    "REVIEW_CLAIM_NOT_SEPARATED",
    "actor_identities_independent",
    "judge_review",
    "review_separation",
    "ReviewSeparation",
    "actor_identity_str",
    "is_migration_actor",
    "_actor_key",
    "EventStream",
    "InnerStateChanged",
    "ReviewOverride",
    "Status",
    "SubtaskStatus",
    "SubtaskValue",
    "TERMINAL_SUBTASK_STATES",
    "WP_ID_PATTERN",
    "normalize_wp_id",
    "is_subtask_terminal",
    "resolve_subtask_status_alias",
    "WPInnerStateDelta",
    "annotate",
    "build_claim_policy_metadata",
    "planned_claim_release_fields",
    "claim_policy_metadata",
    "build_resolved_actor",
    "FrontmatterError",
    "parse_agent_boundary_string",
    "emit_inner_state_changed",
    "emit_resolved_binding",
    "ResolvedBinding",
    "AuthoredGroup",
    "ResolvedGroup",
    "WPView",
    "reconstruct_wp_view",
    "resolved_group_from_state",
    "review_override_of",
    "read_event_stream",
    "OwnedFilesDeclaration",
    "owned_files_declaration",
    "read_authored_wp_frontmatter",
    "read_authored_wp_frontmatter_lenient",
    "wp_task_files",
    "CoordAuthorityUnavailable",
    "BOUNDED_STATUS_LOCK_TIMEOUT_SECONDS",
    "UNBOUNDED_LOCK_WAIT",
    "FeatureStatusLockTimeoutError",
    "GuardContext",
    "IdentityState",
    "InvalidMissionSlug",
    "MissionMetadataUnavailable",
    "LIFECYCLE_EVENT_TYPES",
    "is_rewritten_lifecycle_envelope",
    "POST_MISSION_LIFECYCLE_EVENT_TYPES",
    "FOLLOW_UP_RECORDED",
    "MISSION_CREATED",
    "MISSION_CANCELLED_CODE",
    "MISSION_REOPENED",
    "WP_CREATED",
    "MissionStatus",
    "PLAN_COMPLETED",
    "PLAN_STARTED",
    "REVIEWER_SELF_APPROVAL",
    "SPECIFY_COMPLETED",
    "SPECIFY_STARTED",
    "TASKS_COMPLETED",
    "TASKS_STARTED",
    "MissionNotCompletedError",
    "TransitionRequest",
    "FORCE_NOTE_HINT",
    "FORCE_NOTE_REQUIRED",
    "MIGRATION_ACTOR_PREFIX",
    "SEED_SHAPED_IDENTITY_REFUSAL",
    "refuse_seed_shaped_identity",
    "GENERIC_IMPLEMENTATION_ACTORS",
    "ActorClass",
    "REVIEWER_NOT_NAMED",
    "reviewer_not_named_refusal",
    "classify_actor",
    "is_participant",
    "is_stand_in",
    "IMPLEMENTER_RESUBMISSION_ROLE",
    "implementer_identities",
    "independent_of_implementers",
    "weakest_review_separation",
    "is_latest_implementer",
    "latest_implementer_actor",
    "latest_implementer_event",
    "latest_implementer_identity",
    "implementer_claim_target",
    "generic_implementation_claimants",
    "implementer_release_target",
    "latest_review_claimant",
    "profileless_claim_warning",
    "profileless_identity_warning",
    "resubmitter_may_be_implementer",
    "settled_unstarted",
    "WorkPackageClaimConflict",
    # #6400: the structured actor for a free-text --actor option.
    "actor_from_option",
    "WorkPackageStartRejected",
    "LifecycleFact",
    "artifact_phase_fact",
    "emit_follow_up_recorded",
    "emit_mission_created",
    "specify_started_payload",
    "is_missing_ledger_refusal",
    "PostMissionRow",
    "reviewer_self_approvals",
    "cancelled_mission_refusal",
    "emit_mission_cancelled",
    "emit_mission_reopened",
    "_resolve_local_actor",
    "emit_reviewer_self_approval",
    "record_lifecycle_facts_once",
    "wp_created_fact",
    "format_post_mission_events",
    "has_non_bootstrap_status_history",
    "materialize_snapshot",
    "EMPTY_DIGEST",
    "ResumeRefused",
    "TailCursor",
    "poll_once",
    "tail_events",
    "validate_resume_cursor",
    "LedgerRepair",
    "repair_ledgers",
    "run_doctor",
    "DuplicateKeyRepairError",
    "detect_duplicate_key_artifacts",
    "find_duplicate_keys_in_text",
    "plan_artifact_repair",
    "start_implementation_status",
    "start_review_status",
    "CanonicalStatusNotFoundError",
    "LEGACY_UNINITIALIZED_SENTINEL",
    "MISSION_ABANDONED_THRESHOLD_DAYS",
    "MISSION_RECENT_COMPLETION_WINDOW_DAYS",
    "MISSION_STALE_THRESHOLD_DAYS",
    "MissionLifecycleResult",
    "ProgressResult",
    "ReviewResult",
    "TransitionContext",
    "WPProgress",
    "WPState",
    "PROGRESS_SEMANTICS",
    "compute_done_percentage",
    "compute_weighted_progress",
    "derive_mission_lifecycle",
    "is_mission_completed",
    "is_mission_merged",
    "merge_marker_at",
    "CANONICAL_LANES",
    "DoneEvidence",
    "EVENTS_FILENAME",
    "Lane",
    "NON_DISPLAY_LANES",
    "get_all_lanes",
    "get_all_lane_values",
    "RepoEvidence",
    "ReviewApproval",
    "SNAPSHOT_FILENAME",
    "StatusEvent",
    "decode_actor",
    "StatusSnapshot",
    "StoreError",
    "TERMINAL_LANES",
    "TransitionError",
    "readable_mission_work",
    "resolve_mission_work",
    "resolve_work_package_lifecycle",
    "ULID_PATTERN",
    "ValidationResult",
    "VerificationResult",
    "WORKTREES_DIRNAME",
    "RegisteredWorktreePaths",
    "WorkspaceHuskRegistrationError",
    "WPMetadata",
    "_Builder",
    "BootstrapResult",
    "audit_repo",
    "bootstrap_canonical_state",
    "classify_mission",
    # #5875: ``doctor identity`` (cli/commands/_identity_audit.py) reads these
    # through the facade, never the ``status.identity_audit`` submodule (SR-2).
    "classify_walk_entry",
    "IDENTITY_STATES",
    "RESIDUE_REASONS",
    "feature_status_lock",
    "find_ambiguous_selectors",
    "find_duplicate_prefixes",
    "fix_workspace_husks",
    "is_dossier_snapshot",
    "register_resolved_binding_fanout_handler",
    "register_status_fanout_handler",
    "summarize",
    "uninitialized_status_error",
    "build_self_asserting_actor",
    # #6400: the structured status actor and the role rule (``status.actor``).
    "ActorRole",
    "build_status_actor",
    "compose_status_actor",
    # #6722: the system writers' actor (same keys, role ``system``).
    "build_system_actor",
    "MERGE_ACTOR",
    "role_for_wp",
    "ProfileSource",
    "recorded_identity",
    "role_for_hop",
    "emit_status_transition",
    "get_all_wp_lanes",
    "get_all_wp_snapshots",
    "get_wp_lane",
    "git_operation_in_progress",
    "has_event_log",
    "is_terminal",
    "fire_resolved_binding_fanout",
    "fire_status_fanout",
    "WPStatusChangeMetadata",
    "read_events",
    "read_wp_frontmatter",
    "resolve_lane_alias",
    "resolve_snapshot_review",
    # WP01 (verdict-seam-boundary-hardening-01KZG179, FR-001/FR-006): promoted
    # the REST of the verdict_vocab public surface onto the facade -- mirrors
    # the comment on the ``is_changes_requested``/``to_artifact_verdict``
    # import above (test_status_module_boundary.py SR-2).
    "APPROVED",
    "CHANGES_REQUESTED",
    "EventVerdict",
    "REJECTED",
    "artifact_verdicts",
    "emission_artifact_verdicts",
    "emission_event_verdict",
    "event_verdicts",
    "is_approved",
    "to_event_verdict",
    "is_changes_requested",
    "to_artifact_verdict",
    "validate_done_evidence",
    "validate_transition",
    "done_move_evidence",
    "lifecycle_allows_edge",
    "refused_by_guards",
    "validate_transition_legality",
    "wp_snapshot_state",
    "state_label",
    "wp_state_for",
    "registered_worktree_paths",
    "scan_workspace_husks",
    # concurrent-mission-writers-01M4BT23 WP01 (#5819): Mission write primitive.
    "CHECKOUT_CLAIM_LOCK_TIMEOUT_SECONDS",
    "MISSION_WRITE_LOCK_TIMEOUT_SECONDS",
    "locked_rewrite_text",
    "mission_lock_key",
    "mission_write_lock",
    "registered_hold",
    "transaction_lock_key",
    "write_checkout_claim_lock",
]
