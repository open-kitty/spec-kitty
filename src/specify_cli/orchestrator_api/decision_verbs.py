"""orchestrator-api decision verbs (#5628).

``open-decision``, ``resolve-decision``, ``defer-decision`` and
``cancel-decision``. Registered on the app by ``commands.py``. The former
``answer-decision`` verb was withdrawn with the runtime decision-input
mechanism (ruling (c), 20 December 2026; contract 2.0.0).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, NoReturn

if TYPE_CHECKING:
    from mission_runtime import ActionContextError, OwnedCheckout
    from specify_cli.decisions.models import OriginFlow
    from specify_cli.decisions.service import DecisionError, DecisionEventLogReadError
    from specify_cli.decisions.store import DecisionIndexReadError

import typer

from specify_cli.core.contract_gate import is_allowed_error_code, validate_outbound_payload

from .envelope import (
    make_envelope,
)


from . import _common
from ._common import (
    _HELP_ACTOR,
    _HELP_MISSION_SLUG,
    _HELP_POLICY,
    _emit,
    _fail,
    _parse_policy_or_fail,
)


# PR-CONTRACT-002 (severity 2): a fallback for the ONE case the allow-list
# guard below exists to catch -- a ``DecisionError`` whose ``code.value`` is
# NOT registered in ``upstream_contract.json``'s ``allowed_error_codes``
# (e.g. ``DecisionErrorCode.VERIFY_DRIFT``, dormant today but reachable the
# moment ``decisions/service.py`` starts raising it). Itself contract-
# registered (see ``upstream_contract.json``), so the guard's own fallback
# can never re-trigger the same violation it exists to prevent.
_DECISION_UNREGISTERED_CODE_FALLBACK = "DECISION_OPERATION_FAILED"


def _fail_from_decision_error(cmd: str, exc: DecisionError) -> NoReturn:
    """Fail from a ``DecisionError``, guarding against an unregistered
    ``exc.code.value`` reaching the public ``error_code`` field verbatim.

    open/resolve/defer/cancel-decision each catch ``DecisionError`` and, pre-
    fix, trusted ``exc.code.value`` unconditionally -- correct for the seven
    ``DecisionErrorCode`` members ``decisions/service.py`` actually raises
    today (all seven ARE contract-registered), but structurally unsafe: NOTHING
    at runtime cross-checked the propagated code against
    ``upstream_contract.json``'s ``allowed_error_codes`` allow-list, and the
    static ``TestAllowedErrorCodes`` regex check
    (``tests/contract/test_orchestrator_api.py``) only sees a literal quoted
    string passed directly as ``_fail``'s second argument -- a variable
    expression like ``exc.code.value`` is invisible to it. A future code
    path raising the currently-dormant ``DecisionErrorCode.VERIFY_DRIFT``
    (unregistered) -- or any other not-yet-registered member added later --
    would silently emit a CI-invisible contract violation. This is the ONE place that
    membership check happens; an unregistered code degrades to the
    registered ``_DECISION_UNREGISTERED_CODE_FALLBACK`` code instead of
    leaking through, with the real code preserved as diagnostic ``data`` for
    debugging (never silently dropped, never exposed as the public
    ``error_code``).
    """
    code = exc.code.value
    if is_allowed_error_code("orchestrator_api", code):
        _fail(cmd, code, str(exc), exc.details)
    _fail(
        cmd,
        _DECISION_UNREGISTERED_CODE_FALLBACK,
        str(exc),
        {**exc.details, "unregistered_error_code": code},
    )


def _fail_decision_index_unreadable(cmd: str, mission: str, exc: DecisionIndexReadError) -> NoReturn:
    """Fail-closed on a corrupt ``decisions/index.json`` reached from a
    decision WRITE verb (open/resolve/defer/cancel-decision).

    Pre-fix (#4642 follow-up review finding), these four verbs caught ONLY
    ``DecisionError`` -- ``DecisionIndexReadError`` is a ``RuntimeError``, not
    a ``DecisionError``, so it escaped as a raw traceback with EMPTY stdout,
    violating this file's JSON-first machine contract. Reuses the SAME
    ``DESIGN_STATUS_EVENT_LOG_UNREADABLE`` envelope the ``design-status``
    read verb already emits for this identical exception (:func:`design_status`)
    -- that code is the one ``DecisionIndexReadError`` code already registered
    in ``upstream_contract.json``'s ``allowed_error_codes`` for this file, so
    reusing it keeps the write verbs' error surface consistent with the read
    verb's without expanding the contract.
    """
    _fail(
        cmd,
        "DESIGN_STATUS_EVENT_LOG_UNREADABLE",
        f"decisions/index.json could not be read cleanly for mission {mission!r}: {exc}",
        {"mission_slug": mission, "error": str(exc)},
    )


def _fail_decision_event_log_unreadable(cmd: str, mission: str, exc: DecisionEventLogReadError) -> NoReturn:
    """Fail-closed on a corrupt ``status.events.jsonl`` reached from a
    decision WRITE verb's idempotent re-open repair path (open/resolve/
    defer/cancel-decision).

    Mirrors :func:`_fail_decision_index_unreadable` (#2899 pre-PR squad
    follow-up): ``DecisionEventLogReadError`` (``decisions/service.py``,
    mission cli-error-surface-seam/WP07/#4746) is a ``RuntimeError``, not a
    ``DecisionError`` -- pre-fix these four verbs caught only ``DecisionError``
    and ``DecisionIndexReadError``, so this exception escaped as a raw
    traceback with EMPTY stdout, violating this file's JSON-first machine
    contract. Reuses the SAME ``DESIGN_STATUS_EVENT_LOG_UNREADABLE`` envelope
    code the sibling ``DecisionIndexReadError`` handler and ``design-status``
    already emit -- both are event-log/index read failures registered under
    that one contract code, so reusing it keeps the write verbs' error
    surface consistent without expanding the contract.
    """
    _fail(
        cmd,
        "DESIGN_STATUS_EVENT_LOG_UNREADABLE",
        f"status.events.jsonl could not be read cleanly for mission {mission!r}: {exc}",
        {"mission_slug": mission, "error": str(exc)},
    )


# ── Commands 15-18: open/resolve/defer/cancel-decision (Mechanism A) ────────
#
# WP05: OriginFlow-keyed decisions/index.json ledger verbs (FR-006/007/008/
# 009, FR-012, C-001/003). Wrap ``decisions/service.py``'s four pure
# functions 1:1 -- the SAME functions the host-CLI ``spec-kitty agent
# decision open|resolve|defer|cancel`` subcommands call
# (``cli/commands/decision.py``). Deliberately do NOT reuse
# ``decision.py``'s own ``_open_response_to_dict``/``_terminal_response_to_dict``/
# ``_handle_decision_error`` helpers -- those are CLI-layer presentation code;
# this WP shapes its own ``data`` dict independently and translates
# ``DecisionError`` into this module's ``_fail``/``make_envelope`` shape,
# matching how ``start-review`` independently shapes its own response rather
# than reusing ``next_cmd.py``'s print helpers.


_HELP_DECISION_ID = "Decision ledger entry ID (ULID)"
_HELP_ORIGIN_FLOW = "Origin flow: charter | specify | plan"
_HELP_RATIONALE_REQUIRED = "Explanation of why (required)"
_HELP_RESOLVED_BY = "Identity of the resolving/deferring/canceling party (falls back to --actor)"
_HELP_OWNED_CHECKOUT = "Path to a linked owned checkout that owns this mission (single_branch only); omit for the repository-root checkout"


def _fail_from_owned_error(cmd: str, exc: ActionContextError) -> NoReturn:
    """Fail from an owned-checkout resolver refusal, guarding its code against the allow-list.

    #5874: mirrors :func:`_fail_from_decision_error`. A contract-registered
    code (e.g. ``MISSION_NOT_FOUND``) passes through verbatim; an owned
    refusal code not yet in ``upstream_contract.json``'s orchestrator_api
    ``allowed_error_codes`` (``OWNED_*``, ``MISSION_CONTEXT_UNRESOLVED``,
    ``MISSION_CONTEXT_CONFLICT``, ``OWNERSHIP_*``) degrades to the registered
    fallback with the real code preserved as diagnostic ``data`` -- never
    leaked verbatim onto the public ``error_code`` field, never silently
    dropped. Registering the owned codes in the orchestrator_api contract is a
    separate, contract-touching follow-up.
    """
    code = exc.code
    if is_allowed_error_code("orchestrator_api", code):
        _fail(cmd, code, str(exc))
    _fail(cmd, _DECISION_UNREGISTERED_CODE_FALLBACK, str(exc), {"unregistered_error_code": code})


def _resolve_owned_decision_context(cmd: str, mission: str, owned_checkout: str | None) -> tuple[Path, Path, OwnedCheckout | None]:
    """Resolve the repo root, the mission dir (identity authority), and the validated owned fact.

    #5874 orchestrator-api parity with the host CLI's
    ``decision.py::_resolve_decision_context``: a validated ``--owned-checkout``
    (or a flagless caller checkout that owns the mission) is threaded as
    ``owned`` so every downstream placement reads and writes under the owned
    checkout; a non-owned caller keeps the canonical repository-root resolution
    (``_resolve_mission_dir_or_fail``). Ownership refusals fail before any
    service call.
    """
    from mission_runtime import ActionContextError
    from specify_cli.cli.commands._owned_checkout import resolve_owned_or_adopt
    from specify_cli.core.owned_mission import LIFECYCLE_OWNED_TOPOLOGIES

    main_repo_root = _common._get_main_repo_root()
    claim = Path(owned_checkout) if owned_checkout else None
    try:
        owned = resolve_owned_or_adopt(main_repo_root, claim, mission, cwd=Path.cwd(), allowed_topologies=LIFECYCLE_OWNED_TOPOLOGIES)
    except ActionContextError as exc:
        _fail_from_owned_error(cmd, exc)
    if owned is not None:
        return main_repo_root, owned.mission_dir, owned
    return main_repo_root, _common._resolve_mission_dir_or_fail(cmd, main_repo_root, mission), None


def _validate_origin_flow_or_fail(cmd: str, origin: str) -> OriginFlow:
    """Validate ``--origin`` against ``OriginFlow``'s three members (FR-012).

    Rejects BEFORE calling into ``decisions/service.py`` -- an invalid origin
    must never reach the service layer and be silently accepted or
    misfiled. Deliberately a DIFFERENT error_code than the host CLI's own
    ``--flow`` validation (which reuses ``DecisionErrorCode.MISSING_STEP_OR_SLOT``
    for this case, ``decision.py`` ``cmd_open`` -- a confusing reused code
    this WP does not propagate): FR-012 is an orchestrator-api-specific scope
    guard with its own dedicated code.

    Only ``open-decision`` calls this helper (T026): ``resolve``/``defer``/
    ``cancel``-decision operate on an EXISTING ``decision_id`` whose origin
    was already validated at open time, and their
    ``decisions/service.py`` functions take no ``origin_flow`` parameter at
    all (confirmed from ``resolve_decision``/``defer_decision``/
    ``cancel_decision``'s own signatures) -- wiring this guard into those
    verbs would be inventing a flag their service layer does not need.
    """
    from specify_cli.decisions.models import OriginFlow as _OriginFlow

    try:
        return _OriginFlow(origin)
    except ValueError:
        valid = ", ".join(flow.value for flow in _OriginFlow)
        _fail(
            cmd,
            "INVALID_ORIGIN_FLOW",
            f"Invalid --origin value {origin!r}. Must be one of: {valid}",
            {"origin": origin, "valid_values": valid},
        )


def _parse_decision_options_or_fail(cmd: str, options: str | None) -> tuple[str, ...]:
    """Parse ``--options`` (a JSON array string, matching the host CLI's own
    ``cmd_open`` flag shape, ``decision.py``) or ``_fail`` (NoReturn) on
    malformed input.
    """
    if options is None:
        return ()
    try:
        raw = json.loads(options)
    except json.JSONDecodeError as exc:
        _fail(
            cmd,
            "USAGE_ERROR",
            f"--options must be a valid JSON array string, got: {options!r}",
            {"options": options, "parse_error": str(exc)},
        )
    if not isinstance(raw, list):
        _fail(
            cmd,
            "USAGE_ERROR",
            "--options must be a JSON array (list), got a non-list value",
            {"options": options},
        )
    return tuple(str(item) for item in raw)


def _validate_rationale_or_fail(cmd: str, rationale: str) -> None:
    """Reject an empty/whitespace-only ``--rationale`` BEFORE the service
    layer is ever called (WP05-001 review fix).

    Mirrors the host CLI's OWN ``cmd_defer``/``cmd_cancel`` guard verbatim
    (``decision.py:341-348``/``391-398``): identical emptiness check
    (``not rationale.strip()``), identical reused
    ``DecisionErrorCode.MISSING_STEP_OR_SLOT`` code (already registered in
    ``upstream_contract.json`` -- no new code needed), identical
    ``{"field": "rationale"}`` details shape and message text. Pre-fix,
    neither ``defer_decision``/``cancel_decision`` NOR
    ``decisions/service.py``'s own ``_terminal_command`` performed this
    check, so an empty rationale was silently accepted and persisted to the
    ledger on disk -- a live-reproduced behavioural fork from the host CLI
    (WP05 review finding WP05-001).
    """
    if rationale.strip():
        return
    from specify_cli.decisions.models import DecisionErrorCode

    _fail(
        cmd,
        DecisionErrorCode.MISSING_STEP_OR_SLOT.value,
        "--rationale must be a non-empty string",
        {"field": "rationale"},
    )


def open_decision(  # noqa: PLR0913
    mission: str = typer.Option(..., "--mission", help=_HELP_MISSION_SLUG),
    origin: str = typer.Option(..., "--origin", help=_HELP_ORIGIN_FLOW),
    input_key: str = typer.Option(..., "--input-key", help="The input key this decision governs"),
    question: str = typer.Option(..., "--question", help="Human-readable question text"),
    step_id: str = typer.Option(None, "--step-id", help="Interview step identifier"),
    slot_key: str = typer.Option(None, "--slot-key", help="Slot key (use when step_id unavailable)"),
    options: str = typer.Option(None, "--options", help="Candidate answers as a JSON array string"),
    actor: str = typer.Option(..., "--actor", help=_HELP_ACTOR),
    policy: str = typer.Option(None, "--policy", help=_HELP_POLICY),
    owned_checkout: str = typer.Option(None, "--owned-checkout", help=_HELP_OWNED_CHECKOUT),
) -> None:
    """Open a new Decision Moment ledger entry, or return idempotently if one
    already exists (FR-006). Wraps ``decisions/service.py.open_decision`` 1:1.
    """
    cmd = "open-decision"

    if not policy:
        _fail(cmd, "POLICY_METADATA_REQUIRED", "--policy is required for open-decision")
        return
    _parse_policy_or_fail(cmd, policy)

    origin_flow = _validate_origin_flow_or_fail(cmd, origin)
    parsed_options = _parse_decision_options_or_fail(cmd, options)

    main_repo_root, mission_dir, owned = _resolve_owned_decision_context(cmd, mission, owned_checkout)

    from specify_cli.decisions.service import DecisionError, DecisionEventLogReadError
    from specify_cli.decisions.service import open_decision as _svc_open_decision
    from specify_cli.decisions.store import DecisionIndexReadError

    try:
        resp = _svc_open_decision(
            main_repo_root,
            mission,
            origin_flow=origin_flow,
            input_key=input_key,
            question=question,
            options=parsed_options,
            step_id=step_id,
            slot_key=slot_key,
            actor=actor,
            owned=owned,
        )
    except DecisionError as exc:
        _fail_from_decision_error(cmd, exc)
        return
    except DecisionIndexReadError as exc:
        _fail_decision_index_unreadable(cmd, mission, exc)
        return
    except DecisionEventLogReadError as exc:
        _fail_decision_event_log_unreadable(cmd, mission, exc)
        return

    data = {
        **_common._mission_identity_payload(mission_dir),
        "decision_id": resp.decision_id,
        "status": "open",
        "idempotent": resp.idempotent,
        "artifact_path": resp.artifact_path,
        "event_lamport": resp.event_lamport,
    }
    validate_outbound_payload(data, "orchestrator_api")
    envelope = make_envelope(command=cmd, success=True, data=data)
    _emit(envelope)


def resolve_decision(  # noqa: PLR0913
    mission: str = typer.Option(..., "--mission", help=_HELP_MISSION_SLUG),
    decision_id: str = typer.Option(..., "--decision-id", help=_HELP_DECISION_ID),
    final_answer: str = typer.Option(..., "--final-answer", help="The chosen answer (non-empty)"),
    other_answer: bool = typer.Option(False, "--other-answer", help="True if answer is a write-in"),
    rationale: str = typer.Option(None, "--rationale", help="Explanation of the choice"),
    resolved_by: str = typer.Option(None, "--resolved-by", help=_HELP_RESOLVED_BY),
    actor: str = typer.Option(..., "--actor", help=_HELP_ACTOR),
    policy: str = typer.Option(None, "--policy", help=_HELP_POLICY),
    owned_checkout: str = typer.Option(None, "--owned-checkout", help=_HELP_OWNED_CHECKOUT),
) -> None:
    """Resolve a decision with a concrete final answer (FR-007). Wraps
    ``decisions/service.py.resolve_decision`` 1:1.

    Terminal-transition rejection (Edge Cases, spec.md): resolving an
    already-terminal decision with a DIFFERENT outcome/payload is NOT
    pre-checked here -- it is the service layer's own
    ``DecisionError(TERMINAL_CONFLICT)``, propagated verbatim, matching the
    host-CLI ``decision_app resolve`` subcommand's own error code. A
    redundant pre-check here could drift from the service layer's own
    validation.
    """
    cmd = "resolve-decision"

    if not policy:
        _fail(cmd, "POLICY_METADATA_REQUIRED", "--policy is required for resolve-decision")
        return
    _parse_policy_or_fail(cmd, policy)

    main_repo_root, mission_dir, owned = _resolve_owned_decision_context(cmd, mission, owned_checkout)

    from specify_cli.decisions.service import DecisionError, DecisionEventLogReadError
    from specify_cli.decisions.service import resolve_decision as _svc_resolve_decision
    from specify_cli.decisions.store import DecisionIndexReadError

    try:
        resp = _svc_resolve_decision(
            main_repo_root,
            mission,
            decision_id,
            final_answer=final_answer,
            other_answer=other_answer,
            rationale=rationale,
            resolved_by=resolved_by,
            actor=actor,
            owned=owned,
        )
    except DecisionError as exc:
        _fail_from_decision_error(cmd, exc)
        return
    except DecisionIndexReadError as exc:
        _fail_decision_index_unreadable(cmd, mission, exc)
        return
    except DecisionEventLogReadError as exc:
        _fail_decision_event_log_unreadable(cmd, mission, exc)
        return

    data = {
        **_common._mission_identity_payload(mission_dir),
        "decision_id": resp.decision_id,
        "status": resp.status.value,
        "terminal_outcome": resp.terminal_outcome,
        "idempotent": resp.idempotent,
        "event_lamport": resp.event_lamport,
    }
    validate_outbound_payload(data, "orchestrator_api")
    envelope = make_envelope(command=cmd, success=True, data=data)
    _emit(envelope)


def defer_decision(
    mission: str = typer.Option(..., "--mission", help=_HELP_MISSION_SLUG),
    decision_id: str = typer.Option(..., "--decision-id", help=_HELP_DECISION_ID),
    rationale: str = typer.Option(..., "--rationale", help=_HELP_RATIONALE_REQUIRED),
    resolved_by: str = typer.Option(None, "--resolved-by", help=_HELP_RESOLVED_BY),
    actor: str = typer.Option(..., "--actor", help=_HELP_ACTOR),
    policy: str = typer.Option(None, "--policy", help=_HELP_POLICY),
    owned_checkout: str = typer.Option(None, "--owned-checkout", help=_HELP_OWNED_CHECKOUT),
) -> None:
    """Defer a decision for later resolution (FR-008). Wraps
    ``decisions/service.py.defer_decision`` 1:1.
    """
    cmd = "defer-decision"

    if not policy:
        _fail(cmd, "POLICY_METADATA_REQUIRED", "--policy is required for defer-decision")
        return
    _parse_policy_or_fail(cmd, policy)
    _validate_rationale_or_fail(cmd, rationale)

    main_repo_root, mission_dir, owned = _resolve_owned_decision_context(cmd, mission, owned_checkout)

    from specify_cli.decisions.service import DecisionError, DecisionEventLogReadError
    from specify_cli.decisions.service import defer_decision as _svc_defer_decision
    from specify_cli.decisions.store import DecisionIndexReadError

    try:
        resp = _svc_defer_decision(
            main_repo_root,
            mission,
            decision_id,
            rationale=rationale,
            resolved_by=resolved_by,
            actor=actor,
            owned=owned,
        )
    except DecisionError as exc:
        _fail_from_decision_error(cmd, exc)
        return
    except DecisionIndexReadError as exc:
        _fail_decision_index_unreadable(cmd, mission, exc)
        return
    except DecisionEventLogReadError as exc:
        _fail_decision_event_log_unreadable(cmd, mission, exc)
        return

    data = {
        **_common._mission_identity_payload(mission_dir),
        "decision_id": resp.decision_id,
        "status": resp.status.value,
        "terminal_outcome": resp.terminal_outcome,
        "idempotent": resp.idempotent,
        "event_lamport": resp.event_lamport,
    }
    validate_outbound_payload(data, "orchestrator_api")
    envelope = make_envelope(command=cmd, success=True, data=data)
    _emit(envelope)


def cancel_decision(
    mission: str = typer.Option(..., "--mission", help=_HELP_MISSION_SLUG),
    decision_id: str = typer.Option(..., "--decision-id", help=_HELP_DECISION_ID),
    rationale: str = typer.Option(..., "--rationale", help=_HELP_RATIONALE_REQUIRED),
    resolved_by: str = typer.Option(None, "--resolved-by", help=_HELP_RESOLVED_BY),
    actor: str = typer.Option(..., "--actor", help=_HELP_ACTOR),
    policy: str = typer.Option(None, "--policy", help=_HELP_POLICY),
    owned_checkout: str = typer.Option(None, "--owned-checkout", help=_HELP_OWNED_CHECKOUT),
) -> None:
    """Cancel a decision (deemed no longer relevant) (FR-009). Wraps
    ``decisions/service.py.cancel_decision`` 1:1.
    """
    cmd = "cancel-decision"

    if not policy:
        _fail(cmd, "POLICY_METADATA_REQUIRED", "--policy is required for cancel-decision")
        return
    _parse_policy_or_fail(cmd, policy)
    _validate_rationale_or_fail(cmd, rationale)

    main_repo_root, mission_dir, owned = _resolve_owned_decision_context(cmd, mission, owned_checkout)

    from specify_cli.decisions.service import DecisionError, DecisionEventLogReadError
    from specify_cli.decisions.service import cancel_decision as _svc_cancel_decision
    from specify_cli.decisions.store import DecisionIndexReadError

    try:
        resp = _svc_cancel_decision(
            main_repo_root,
            mission,
            decision_id,
            rationale=rationale,
            resolved_by=resolved_by,
            actor=actor,
            owned=owned,
        )
    except DecisionError as exc:
        _fail_from_decision_error(cmd, exc)
        return
    except DecisionIndexReadError as exc:
        _fail_decision_index_unreadable(cmd, mission, exc)
        return
    except DecisionEventLogReadError as exc:
        _fail_decision_event_log_unreadable(cmd, mission, exc)
        return

    data = {
        **_common._mission_identity_payload(mission_dir),
        "decision_id": resp.decision_id,
        "status": resp.status.value,
        "terminal_outcome": resp.terminal_outcome,
        "idempotent": resp.idempotent,
        "event_lamport": resp.event_lamport,
    }
    validate_outbound_payload(data, "orchestrator_api")
    envelope = make_envelope(command=cmd, success=True, data=data)
    _emit(envelope)
