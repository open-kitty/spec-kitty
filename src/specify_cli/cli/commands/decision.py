"""Decision Moment CLI subgroup — ``spec-kitty agent decision ...``

Exposes six subcommands that map directly to the decisions service, verifier,
and store:

    open      — open a new decision moment
    resolve   — resolve a decision with a final answer
    defer     — defer a decision for later resolution
    cancel    — cancel a decision (no longer relevant)
    verify    — cross-check deferred decisions against inline markers
    list      — list the mission's recorded decision moments

All subcommands output JSON to stdout and exit 0 on success, 1 on structured error.
"""

from __future__ import annotations

from specify_cli.core.errors import StructuredError
from specify_cli.core.paths import locate_project_root
from specify_cli.missions._read_path_resolver import (
    StatusReadPathNotFound,
    resolve_feature_dir_for_mission,
)
import json
import re as _re
from pathlib import Path
from typing import NoReturn

import typer

from mission_runtime import ActionContextError, OwnedCheckout, OwnedRefusalCode

from specify_cli.cli.commands._owned_checkout import (
    OwnedCheckoutOption,
    echo_stale_copy_warning,
    emit_owned_refusal,
    resolve_owned_or_adopt,
    stale_copy_payload,
)

from specify_cli.core.config import AI_CHOICES
from specify_cli.core.local_operator import local_actor, local_operator, recognised_agent
from specify_cli.decisions import DecisionIndexReadError
from specify_cli.decisions.models import (
    ActorType,
    DecisionErrorCode,
    DecisionOpenResponse,
    DecisionStatus,
    DecisionTerminalResponse,
    IndexEntry,
    OriginFlow,
)
from specify_cli.decisions.service import (
    DecisionError,
    cancel_decision,
    defer_decision,
    open_decision,
    resolve_decision,
)
from specify_cli.decisions.service import _ledger_dir as _resolve_ledger_dir
from specify_cli.decisions.verify import verify as _verify_decisions

decision_app = typer.Typer(
    name="decision",
    help="Decision Moment ledger for interview questions.",
    no_args_is_help=True,
)

_ACTOR_HELP = "Who is recorded (default: the agent it runs in, else SPEC_KITTY_OPERATOR)"

# Safe slug pattern: must start with an alphanumeric character and contain only
# alphanumeric characters, hyphens, and underscores.  This rejects path traversal
# payloads such as ``../../etc/passwd`` or ``../evil`` before they reach
# filesystem operations.
_SAFE_SLUG_RE = _re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]*$")


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


def _resolve_repo_root_and_slug(mission_handle: str) -> tuple[Path, str]:
    """Return ``(repo_root, mission_slug)`` for a mission handle.

    The mission handle may be a full slug, a bare ``mid8``, a full ULID, or a
    numeric prefix; it is canonicalized to the resolved mission directory's
    name when that directory exists (F-001 — the same boundary pattern as the
    agent ``_find_mission_slug`` helpers), so the slug persisted downstream
    (decisions/index.json, the DM artifact, the DecisionPointOpened event) is
    identical across handle forms. Handles that resolve to no existing mission
    keep their raw form, preserving the historical MISSION_NOT_FOUND path.

    ``repo_root`` is the **canonical root authority** (``locate_project_root``),
    the same authority the read-path resolver itself anchors on — so the root
    used here agrees with the coord-aware resolved path the resolver returns.
    When no project root is found the current working directory is used (test
    fixtures pass ``tmp_path`` as the cwd).

    FR-003 / C-IC03 (single authority): this helper performs NO private
    walk-up-to-``kitty-specs/`` and NO escape-validation of the *resolved* path.
    The resolved mission directory is whatever the single canonical resolver
    returns (it may legitimately live in a coordination worktree, i.e. outside
    ``repo_root/kitty-specs/``); asserting it stays under the primary base was
    the dead second authority that rejected valid coord handles. We validate the
    RAW operator token (the input boundary) and trust the resolver's output
    (DIR-031).

    Security: the mission_handle is validated against ``_SAFE_SLUG_RE`` to
    prevent path-traversal attacks (RISK-1 from mission review 01KPWT8P). This
    rejection on the **raw** token is preserved.

    Raises:
        typer.BadParameter: when the raw handle contains path traversal.
        ActionContextError: when the canonical resolver cannot resolve the
            handle (e.g. ``COORDINATION_BRANCH_DELETED``). Callers structure it
            via :func:`_handle_action_context_error` rather than letting it
            surface as a raw traceback (the live #8 symptom).
    """
    # Reject path-traversal payloads early, before any filesystem access. This
    # guards the RAW operator token only — the resolver's output is trusted.
    if not _SAFE_SLUG_RE.match(mission_handle):
        raise typer.BadParameter(
            f"Invalid --mission value {mission_handle!r}: must match {_SAFE_SLUG_RE.pattern}",
            param_hint="'--mission'",
        )

    # Canonical root authority — agrees with the resolver's own anchor (C-001:
    # adopt the existing root authority, never re-derive via a private walk).
    repo_root = locate_project_root() or Path.cwd()

    # Single authority: resolve the mission directory through the one
    # coord-aware resolver. F-001: the resolved directory's NAME (not the raw
    # handle) is the canonical slug persisted downstream. Handles that resolve
    # to no existing mission keep their raw form so the service's
    # MISSION_NOT_FOUND behaviour is unchanged.
    #
    # WP09/FR-001 (kind-correct — deliberately EXCLUDED from the `read_dir(kind)`
    # migration): this call is NOT a plain "give me kind X's home" read. It
    # relies on `resolve_feature_dir_for_mission`'s wrapped
    # `resolve_action_context` to fail closed with a structured
    # `ActionContextError` (e.g. `COORDINATION_BRANCH_DELETED`) — the #8 live
    # symptom fix pinned by
    # `tests/specify_cli/cli/commands/test_decision_single_authority.py`.
    # Neither `read_dir(kind)` partition leg replicates that validation:
    # `PRIMARY_METADATA` routes through the deliberately topology-blind
    # `primary_feature_dir_for_mission` (no coord-branch liveness check at
    # all), and the STATUS-partition leg's `candidate_feature_dir_for_mission`
    # never raises on an unresolvable coord topology either (it degrades to a
    # best-known candidate for the caller to diagnose). Routing this site onto
    # the seam would silently swallow the fail-closed diagnostic, so it keeps
    # calling the richer resolver directly.
    resolved = resolve_feature_dir_for_mission(repo_root, mission_handle).resolve()
    if resolved.is_dir():
        return repo_root, resolved.name
    return repo_root, mission_handle


def _open_response_to_dict(
    resp: DecisionOpenResponse,
    *,
    origin_flow: OriginFlow,
    mission_slug: str,
    step_id: str | None,
    slot_key: str | None,
    input_key: str,
) -> dict:  # type: ignore[type-arg]
    """Serialize DecisionOpenResponse to a plain dict."""
    rerun_safe = resp.decision_id != "DRY_RUN"
    return {
        "contract": "decision_open_v3",
        "decision_id": resp.decision_id,
        "idempotent": resp.idempotent,
        "mission_id": resp.mission_id,
        "artifact_path": resp.artifact_path,
        "event_id": resp.event_id,
        "recovery": {
            "rerun_safe": rerun_safe,
            "idempotency_key": {
                "mission_id": resp.mission_id,
                "mission_slug": mission_slug,
                "origin_flow": origin_flow.value,
                "step_id": step_id,
                "slot_key": slot_key,
                "input_key": input_key,
            },
        },
    }


def _terminal_response_to_dict(resp: DecisionTerminalResponse) -> dict:  # type: ignore[type-arg]
    """Serialize DecisionTerminalResponse to a plain dict."""
    return {
        "decision_id": resp.decision_id,
        "status": resp.status.value,
        "terminal_outcome": resp.terminal_outcome,
        "idempotent": resp.idempotent,
        "event_id": resp.event_id,
    }


def _handle_decision_error(exc: DecisionError) -> None:
    """Emit structured JSON error to stderr and raise Exit(1)."""
    payload = {
        "error": str(exc),
        "code": exc.code.value,
        "details": exc.details,
    }
    typer.echo(json.dumps(payload, sort_keys=True), err=True)
    raise typer.Exit(1)


def _echo_decision_payload(payload: dict[str, object], owned: OwnedCheckout | None) -> None:
    if owned is not None:
        payload.update(stale_copy_payload(owned))
        echo_stale_copy_warning(owned)
    typer.echo(json.dumps(payload, sort_keys=True))


def _resolve_decision_context(mission_handle: str, owned_claim: Path | None) -> tuple[Path, str, OwnedCheckout | None]:
    """Validate ownership once; reuse its mission directory as identity authority."""
    if not _SAFE_SLUG_RE.match(mission_handle):
        raise typer.BadParameter(f"Invalid --mission value {mission_handle!r}", param_hint="'--mission'")
    from specify_cli.core.owned_mission import LIFECYCLE_OWNED_TOPOLOGIES

    repo_root = locate_project_root() or Path.cwd()
    try:
        owned = resolve_owned_or_adopt(repo_root, owned_claim, mission_handle, cwd=Path.cwd(), allowed_topologies=LIFECYCLE_OWNED_TOPOLOGIES)
    except ActionContextError as exc:
        # FR-009 (ADR 2026-10-27-2): the owned refusal is the C2 owned refusal on
        # stdout (these verbs always print JSON). Only this call is wrapped, so a
        # non-owned resolver error raised below keeps ``_handle_action_context_error``.
        emit_owned_refusal(exc, json_output=True)
    if owned is not None:
        return repo_root, owned.mission_dir.name, owned
    repo_root, slug = _resolve_repo_root_and_slug(mission_handle)
    return repo_root, slug, None


#: Deliberately narrower than ``_owned_checkout._registered_owned_error_codes``:
#: a refusal raised AFTER owned resolution (the ledger write-containment, the
#: repair-runtime-lock path checks) only ever carries an ``OwnedRefusalCode``
#: member. The resolution-time ``MISSION_CONTEXT_*`` and registry-read codes are
#: rendered once, in ``_resolve_decision_context``; matching them here would turn
#: a post-resolution ``MISSION_CONTEXT_*`` resolver error into an owned refusal.
_OWNED_REFUSAL_CODES: frozenset[str] = frozenset(member.value for member in OwnedRefusalCode)


def _handle_action_context_error(exc: ActionContextError, owned: OwnedCheckout | None = None) -> None:
    """Render a read-path resolver failure as a structured typed diagnostic.

    FR-003 / C-IC03: the canonical resolver raises :class:`ActionContextError`
    carrying its real ``code`` (e.g. ``COORDINATION_BRANCH_DELETED``,
    ``MISSION_AMBIGUOUS_SELECTOR``, ``STATUS_READ_PATH_NOT_FOUND``). The operator
    MUST see that structured payload — never an uncaught Rich traceback (the
    live #8 symptom). Mirrors the GOOD-citizen pattern in
    ``agent context resolve`` (``agent/context.py``).

    #6353 (ADR 2026-10-27-2): on an owned run (``owned`` is the validated
    fact), an error carrying a registered :class:`OwnedRefusalCode` -- e.g. the
    decision ledger's write-containment ``OWNED_MISSION_PATH_REFUSED`` -- is an
    owned refusal, so it renders through :func:`emit_owned_refusal` as the C2
    owned refusal on stdout. Every other code keeps ``{error, code}`` on stderr.
    """
    if owned is not None and exc.code in _OWNED_REFUSAL_CODES:
        emit_owned_refusal(exc, json_output=True)
    payload = {
        "error": str(exc),
        "code": exc.code,
    }
    typer.echo(json.dumps(payload, sort_keys=True), err=True)
    raise typer.Exit(1)


def _handle_status_read_path_error(exc: StatusReadPathNotFound) -> None:
    """Render a Mission directory the read door cannot resolve as ``{"error", "code", "next_step"}`` JSON.

    Never an uncaught traceback (#5113). The code is the error's own ``error_code``.
    """
    payload = {
        "error": str(exc),
        "code": exc.error_code,
        "next_step": getattr(exc, "next_step", None),
    }
    typer.echo(json.dumps(payload, sort_keys=True), err=True)
    raise typer.Exit(1)


def _handle_events_refusal(exc: StructuredError) -> NoReturn:
    """Render a decision row the Events side refused (or could not take) as a structured diagnostic.

    WP15: a decision row is a write to the Mission's Events ledger. A refusal carries a stable
    ``error_code`` -- ``MISSION_LEDGER_NOT_FOUND`` for a Mission whose ledger was never started (FR-004:
    only ``agent mission create`` starts one), or the write client's named outcome -- and nothing was
    written. It is ``{error, code}`` on stderr and exit 1, never a traceback.
    """
    payload = {"error": str(exc), "code": exc.error_code}
    typer.echo(json.dumps(payload, sort_keys=True), err=True)
    raise typer.Exit(1)


def _handle_index_read_error(exc: DecisionIndexReadError) -> None:
    """Render a corrupt ``decisions/index.json`` as a structured diagnostic.

    FR-003/FR-004/FR-005 (#4642): every subcommand reaches
    :func:`specify_cli.decisions.store.load_index` (directly, via the
    verifier, or via the decisions service), which raises
    :class:`DecisionIndexReadError` fail-closed when the index exists but is
    corrupt (malformed JSON, non-UTF-8 bytes, or schema-invalid). That
    exception MUST NOT escape as a raw traceback — mirrors
    :func:`_handle_decision_error`: a structured ``{code, error, details}``
    payload to stderr, then ``typer.Exit(1)``. ``str(exc)`` already carries
    the fail-closed explanation and the ``run: spec-kitty doctor`` recovery
    hint (see :class:`DecisionIndexReadError.__init__`).
    """
    payload = {
        "code": "DECISION_INDEX_UNREADABLE",
        "error": str(exc),
        "details": {
            "index_path": str(exc.index_path),
            "cause": str(exc.cause),
        },
    }
    typer.echo(json.dumps(payload, sort_keys=True), err=True)
    raise typer.Exit(1)


# ---------------------------------------------------------------------------
# Subcommand: open
# ---------------------------------------------------------------------------


#: The flows a Decision Moment can be opened in. ``charter`` stays a readable value of
#: ``OriginFlow`` for existing records, but Core runs no charter interview now, so it
#: opens none (Operation Afterimage R5).
_OPENABLE_FLOWS: tuple[OriginFlow, ...] = (OriginFlow.SPECIFY, OriginFlow.PLAN)


def _opener(stated: str | None) -> tuple[str, ActorType]:
    """Who opens the decision, and whether that is a person or an agent (#8870).

    *stated* (``--actor``) is an agent when its tool part (``tool[:model[:profile[:role]]]``) is one
    Core supports. Without it, the opener is the agent this command runs in, else the operator.
    """
    if stated:
        return stated, ActorType.LLM if stated.split(":", 1)[0].strip() in AI_CHOICES else ActorType.HUMAN
    agent = recognised_agent()
    return (agent, ActorType.LLM) if agent else (local_operator(), ActorType.HUMAN)


@decision_app.command("open")
def cmd_open(  # noqa: PLR0913
    mission: str = typer.Option(..., "--mission", help="Mission handle (slug, mission_id, or mid8)"),
    flow: str = typer.Option(..., "--flow", help="Origin flow: specify | plan"),
    input_key: str = typer.Option(..., "--input-key", help="The input key this decision governs"),
    question: str = typer.Option(..., "--question", help="Human-readable question text"),
    step_id: str | None = typer.Option(None, "--step-id", help="Interview step identifier"),
    slot_key: str | None = typer.Option(None, "--slot-key", help="Slot key (use when step_id unavailable)"),
    options: str | None = typer.Option(None, "--options", help="Candidate answers as a JSON array string"),
    actor: str | None = typer.Option(None, "--actor", help=_ACTOR_HELP),
    dry_run: bool = typer.Option(False, "--dry-run", help="Validate without writing"),
    json_out: bool = typer.Option(True, "--json/--no-json", help="Output JSON (default true)"),  # noqa: ARG001
    owned_checkout: OwnedCheckoutOption = None,
) -> None:
    """Open a new Decision Moment or return idempotently if one already exists."""
    # Validate flow
    try:
        origin_flow = OriginFlow(flow)
        if origin_flow not in _OPENABLE_FLOWS:
            raise ValueError(flow)
    except ValueError:
        valid = ", ".join(f.value for f in _OPENABLE_FLOWS)
        err = DecisionError(
            code=DecisionErrorCode.MISSING_STEP_OR_SLOT,
            details={"flow": flow, "valid_values": valid},
            message=f"Invalid --flow value {flow!r}. Must be one of: {valid}",
        )
        _handle_decision_error(err)
        return  # unreachable — _handle_decision_error raises

    # Parse options JSON
    parsed_options: tuple[str, ...] = ()
    if options is not None:
        try:
            raw = json.loads(options)
        except json.JSONDecodeError as json_exc:
            err = DecisionError(
                code=DecisionErrorCode.MISSING_STEP_OR_SLOT,
                details={"options": options, "parse_error": str(json_exc)},
                message=f"--options must be a valid JSON array string, got: {options!r}",
            )
            _handle_decision_error(err)
            return
        if not isinstance(raw, list):
            err = DecisionError(
                code=DecisionErrorCode.MISSING_STEP_OR_SLOT,
                details={"options": options},
                message="--options must be a JSON array (list), got a non-list value",
            )
            _handle_decision_error(err)
            return
        parsed_options = tuple(str(item) for item in raw)

    try:
        repo_root, mission_slug, owned = _resolve_decision_context(mission, owned_checkout)
    except ActionContextError as exc:
        _handle_action_context_error(exc)
        return  # unreachable — _handle_action_context_error raises

    opener, opener_type = _opener(actor)
    try:
        resp = open_decision(
            repo_root,
            mission_slug,
            origin_flow=origin_flow,
            input_key=input_key,
            question=question,
            options=parsed_options,
            step_id=step_id,
            slot_key=slot_key,
            actor=opener,
            actor_type=opener_type,
            dry_run=dry_run,
            owned=owned,
        )
    except DecisionError as exc:
        _handle_decision_error(exc)
        return
    except DecisionIndexReadError as exc:
        _handle_index_read_error(exc)
        return  # unreachable — _handle_index_read_error raises
    except StatusReadPathNotFound as exc:
        # #5113: a directory the read door cannot resolve, rendered structured.
        _handle_status_read_path_error(exc)
        return  # unreachable — _handle_status_read_path_error raises
    except ActionContextError as exc:
        _handle_action_context_error(exc, owned)
    except StructuredError as exc:
        _handle_events_refusal(exc)

    _echo_decision_payload(
        _open_response_to_dict(resp, origin_flow=origin_flow, mission_slug=mission_slug, step_id=step_id, slot_key=slot_key, input_key=input_key),
        owned,
    )


# ---------------------------------------------------------------------------
# Subcommand: resolve
# ---------------------------------------------------------------------------


@decision_app.command("resolve")
def cmd_resolve(  # noqa: PLR0913
    decision_id: str = typer.Argument(..., help="ULID identifier of the decision to resolve"),
    mission: str = typer.Option(..., "--mission", help="Mission handle"),
    final_answer: str = typer.Option(..., "--final-answer", help="The chosen answer (non-empty)"),
    other_answer: bool = typer.Option(False, "--other-answer", help="True if answer is a write-in"),
    rationale: str | None = typer.Option(None, "--rationale", help="Explanation of the choice"),
    resolved_by: str | None = typer.Option(None, "--resolved-by", help="Identity of resolver"),
    actor: str | None = typer.Option(None, "--actor", help=_ACTOR_HELP),
    dry_run: bool = typer.Option(False, "--dry-run", help="Validate without writing"),
    json_out: bool = typer.Option(True, "--json/--no-json", help="Output JSON (default true)"),  # noqa: ARG001
    owned_checkout: OwnedCheckoutOption = None,
) -> None:
    """Resolve a decision with a concrete final answer."""
    try:
        repo_root, mission_slug, owned = _resolve_decision_context(mission, owned_checkout)
    except ActionContextError as exc:
        _handle_action_context_error(exc)
        return  # unreachable — _handle_action_context_error raises

    try:
        resp = resolve_decision(
            repo_root,
            mission_slug,
            decision_id,
            final_answer=final_answer,
            other_answer=other_answer,
            rationale=rationale,
            resolved_by=resolved_by,
            actor=actor or local_actor(),
            dry_run=dry_run,
            owned=owned,
        )
    except DecisionError as exc:
        _handle_decision_error(exc)
        return
    except DecisionIndexReadError as exc:
        _handle_index_read_error(exc)
        return  # unreachable — _handle_index_read_error raises
    except StatusReadPathNotFound as exc:
        # #5113: a directory the read door cannot resolve, rendered structured.
        _handle_status_read_path_error(exc)
        return  # unreachable — _handle_status_read_path_error raises
    except ActionContextError as exc:
        _handle_action_context_error(exc, owned)
    except StructuredError as exc:
        _handle_events_refusal(exc)

    _echo_decision_payload(_terminal_response_to_dict(resp), owned)


# ---------------------------------------------------------------------------
# Subcommand: defer
# ---------------------------------------------------------------------------


@decision_app.command("defer")
def cmd_defer(
    decision_id: str = typer.Argument(..., help="ULID identifier of the decision to defer"),
    mission: str = typer.Option(..., "--mission", help="Mission handle"),
    rationale: str = typer.Option(..., "--rationale", help="Explanation of why it's being deferred (required)"),
    resolved_by: str | None = typer.Option(None, "--resolved-by", help="Identity of deferring party"),
    actor: str | None = typer.Option(None, "--actor", help=_ACTOR_HELP),
    dry_run: bool = typer.Option(False, "--dry-run", help="Validate without writing"),
    json_out: bool = typer.Option(True, "--json/--no-json", help="Output JSON (default true)"),  # noqa: ARG001
    owned_checkout: OwnedCheckoutOption = None,
) -> None:
    """Defer a decision for later resolution."""
    if not rationale.strip():
        err = DecisionError(
            code=DecisionErrorCode.MISSING_STEP_OR_SLOT,
            details={"field": "rationale"},
            message="--rationale must be a non-empty string",
        )
        _handle_decision_error(err)
        return

    try:
        repo_root, mission_slug, owned = _resolve_decision_context(mission, owned_checkout)
    except ActionContextError as exc:
        _handle_action_context_error(exc)
        return  # unreachable — _handle_action_context_error raises

    try:
        resp = defer_decision(
            repo_root,
            mission_slug,
            decision_id,
            rationale=rationale,
            resolved_by=resolved_by,
            actor=actor or local_actor(),
            dry_run=dry_run,
            owned=owned,
        )
    except DecisionError as exc:
        _handle_decision_error(exc)
        return
    except DecisionIndexReadError as exc:
        _handle_index_read_error(exc)
        return  # unreachable — _handle_index_read_error raises
    except StatusReadPathNotFound as exc:
        # #5113: a directory the read door cannot resolve, rendered structured.
        _handle_status_read_path_error(exc)
        return  # unreachable — _handle_status_read_path_error raises
    except ActionContextError as exc:
        _handle_action_context_error(exc, owned)
    except StructuredError as exc:
        _handle_events_refusal(exc)

    _echo_decision_payload(_terminal_response_to_dict(resp), owned)


# ---------------------------------------------------------------------------
# Subcommand: cancel
# ---------------------------------------------------------------------------


@decision_app.command("cancel")
def cmd_cancel(
    decision_id: str = typer.Argument(..., help="ULID identifier of the decision to cancel"),
    mission: str = typer.Option(..., "--mission", help="Mission handle"),
    rationale: str = typer.Option(..., "--rationale", help="Explanation of why it's being canceled (required)"),
    resolved_by: str | None = typer.Option(None, "--resolved-by", help="Identity of canceling party"),
    actor: str | None = typer.Option(None, "--actor", help=_ACTOR_HELP),
    dry_run: bool = typer.Option(False, "--dry-run", help="Validate without writing"),
    json_out: bool = typer.Option(True, "--json/--no-json", help="Output JSON (default true)"),  # noqa: ARG001
    owned_checkout: OwnedCheckoutOption = None,
) -> None:
    """Cancel a decision (deemed no longer relevant)."""
    if not rationale.strip():
        err = DecisionError(
            code=DecisionErrorCode.MISSING_STEP_OR_SLOT,
            details={"field": "rationale"},
            message="--rationale must be a non-empty string",
        )
        _handle_decision_error(err)
        return

    try:
        repo_root, mission_slug, owned = _resolve_decision_context(mission, owned_checkout)
    except ActionContextError as exc:
        _handle_action_context_error(exc)
        return  # unreachable — _handle_action_context_error raises

    try:
        resp = cancel_decision(
            repo_root,
            mission_slug,
            decision_id,
            rationale=rationale,
            resolved_by=resolved_by,
            actor=actor or local_actor(),
            dry_run=dry_run,
            owned=owned,
        )
    except DecisionError as exc:
        _handle_decision_error(exc)
        return
    except DecisionIndexReadError as exc:
        _handle_index_read_error(exc)
        return  # unreachable — _handle_index_read_error raises
    except StatusReadPathNotFound as exc:
        # #5113: a directory the read door cannot resolve, rendered structured.
        _handle_status_read_path_error(exc)
        return  # unreachable — _handle_status_read_path_error raises
    except ActionContextError as exc:
        _handle_action_context_error(exc, owned)
    except StructuredError as exc:
        _handle_events_refusal(exc)

    _echo_decision_payload(_terminal_response_to_dict(resp), owned)


# ---------------------------------------------------------------------------
# Subcommand: verify
# ---------------------------------------------------------------------------


@decision_app.command("verify")
def cmd_verify(
    mission: str = typer.Option(..., "--mission", help="Mission handle"),
    fail_on_stale: bool = typer.Option(
        True,
        "--fail-on-stale/--no-fail-on-stale",
        help="Exit non-zero when findings are present (default true)",
    ),
    json_out: bool = typer.Option(True, "--json/--no-json", help="Output JSON (default true)"),  # noqa: ARG001
    owned_checkout: OwnedCheckoutOption = None,
) -> None:
    """Cross-check deferred decisions against inline sentinel markers."""
    try:
        repo_root, mission_slug, owned = _resolve_decision_context(mission, owned_checkout)
    except ActionContextError as exc:
        _handle_action_context_error(exc)
        return  # unreachable — _handle_action_context_error raises

    # #4966/FR-003 fold (pre-PR squad, completing WP03's residual): the
    # decision LEDGER content (``decisions/index.json``, and the ``spec.md`` /
    # ``plan.md`` docs this verifier cross-checks against it) lives in the
    # SAME PRIMARY-partition dir the write path (``open``/``resolve``/
    # ``defer``/``cancel`` in ``decisions/service.py``) already resolves via
    # ``_ledger_dir`` (``DECISION_LEDGER``, a PRIMARY-partition kind). Previously this
    # read routed through ``resolve_handle_to_read_path``, which on a
    # MATERIALIZED status-only coord husk returns the COORD worktree — a
    # directory the ledger writer never touches — so ``verify`` silently
    # reported a false "clean" (empty ledger, no markers) on a mission with a
    # real deferred decision. Reuse the ONE existing ledger-dir authority
    # (do not add a second/third resolver here).
    try:
        mission_dir = _resolve_ledger_dir(repo_root, mission_slug, owned=owned)
    except ActionContextError as exc:
        _handle_action_context_error(exc, owned)

    try:
        result = _verify_decisions(mission_dir, mission_slug)
    except DecisionIndexReadError as exc:
        _handle_index_read_error(exc)
        return  # unreachable — _handle_index_read_error raises

    findings_list = [
        {
            "kind": f.kind,
            "decision_id_or_ref": f.decision_id_or_ref,
            "location": f.location,
            "detail": f.detail,
        }
        for f in result.findings
    ]

    diverged = _ledger_divergence_findings(repo_root, mission_slug, mission_dir) if owned is None else []
    findings_list.extend(diverged)

    payload: dict[str, object] = {
        "status": "drift" if findings_list else "clean",
        "deferred_count": result.deferred_count,
        "marker_count": result.marker_count,
        "findings": findings_list,
    }

    _echo_decision_payload(payload, owned)

    # #6300: a decisions index that disagrees with its ledger is a corrupted record,
    # not a staleness nit, so it exits 1 whatever --fail-on-stale says.
    if diverged:
        raise typer.Exit(1)
    if result.findings and fail_on_stale:
        raise typer.Exit(1)


_LEDGER_DIVERGED = "DECISION_LEDGER_DIVERGED"


def _ledger_divergence_findings(repo_root: Path, mission_slug: str, ledger_dir: Path) -> list[dict[str, str | None]]:
    """#6300: one ``DECISION_LEDGER_DIVERGED`` finding per decision whose index and ledger rows disagree.

    Reuses the reconciliation ``spec-kitty doctor decisions`` runs (``_decisions_doctor._diagnose``),
    so ``verify`` and the doctor judge the same ledger by the same rule. A Mission the Events
    services hold no ledger for (``MISSION_LEDGER_NOT_FOUND``, FR-004) has no ledger divergence to
    judge; ``verify`` still checks its markers, and ``doctor decisions`` refuses it by name.
    """
    from specify_cli.cli.commands import _decisions_doctor  # noqa: PLC0415 — cold-import discipline

    try:
        report, _grouped = _decisions_doctor._diagnose(repo_root, ledger_dir, mission_slug, ledger_home=False)
    except StructuredError as exc:
        if not _decisions_doctor.is_ledger_not_found(exc):
            raise
        return []
    repair = f"Run `spec-kitty doctor decisions --mission {mission_slug}` to see the divergence, and `--repair` to rebuild the index from the ledger."
    findings: list[dict[str, str | None]] = []

    def add(decision_id: str | None, detail: str) -> None:
        findings.append({"kind": _LEDGER_DIVERGED, "decision_id_or_ref": decision_id, "location": None, "detail": f"{detail} {repair}"})

    for mismatch in report.status_mismatch:
        add(
            mismatch.get("decision_id"),
            f"The decisions index says {mismatch.get('index_status')!r}, but its ledger says {mismatch.get('folded_status')!r}.",
        )
    for decision_id in report.missing_from_index:
        add(decision_id, "The decision is in the ledger but missing from the decisions index.")
    for decision_id in report.orphaned_in_index:
        add(decision_id, "The decision is in the decisions index but has no row in the ledger.")
    for decision_id in report.malformed_folds:
        add(decision_id, "The decision's rows in the ledger cannot be folded.")
    return findings


# ---------------------------------------------------------------------------
# Subcommand: list
# ---------------------------------------------------------------------------


def _entry_to_dict(entry: IndexEntry) -> dict[str, object]:
    """Serialize one IndexEntry for ``decision list`` output."""
    return {
        "decision_id": entry.decision_id,
        "status": entry.status.value,
        "origin_flow": entry.origin_flow.value,
        "input_key": entry.input_key,
        "question": entry.question,
        "step_id": entry.step_id,
        "slot_key": entry.slot_key,
        "final_answer": entry.final_answer,
        "rationale": entry.rationale,
        "created_at": entry.created_at.isoformat(),
        "resolved_at": entry.resolved_at.isoformat() if entry.resolved_at else None,
        "resolved_by": entry.resolved_by,
    }


@decision_app.command("list")
def cmd_list(
    mission: str = typer.Option(..., "--mission", help="Mission handle (slug, mission_id, or mid8)"),
    status: str | None = typer.Option(None, "--status", help="Only list decisions in this status: open | resolved | deferred | canceled"),
    json_out: bool = typer.Option(True, "--json/--no-json", help="Output JSON (default true)"),  # noqa: ARG001
    owned_checkout: OwnedCheckoutOption = None,
) -> None:
    """List the mission's recorded decision moments (read-only)."""
    # Optional status filter — validated at the CLI boundary the same way
    # ``cmd_open`` validates ``--flow`` (structured error naming the valid
    # values, never a raw traceback).
    status_filter: DecisionStatus | None = None
    if status is not None:
        try:
            status_filter = DecisionStatus(status)
        except ValueError:
            valid = ", ".join(s.value for s in DecisionStatus)
            _handle_decision_error(
                DecisionError(
                    code=DecisionErrorCode.MISSING_STEP_OR_SLOT,
                    details={"status": status, "valid_values": valid},
                    message=f"Invalid --status value {status!r}. Must be one of: {valid}",
                )
            )
            return  # unreachable — _handle_decision_error raises

    try:
        repo_root, mission_slug, owned = _resolve_decision_context(mission, owned_checkout)
    except ActionContextError as exc:
        _handle_action_context_error(exc)
        return  # unreachable — _handle_action_context_error raises

    # #4966/FR-003 fold (pre-PR squad, completing WP03's residual): read the
    # ledger from the SAME PRIMARY-partition dir the write path resolves via
    # ``decisions/service.py::_ledger_dir`` — see the identical rationale in
    # ``cmd_verify`` above. Previously this read routed through
    # ``resolve_handle_to_read_path``, which on a MATERIALIZED status-only
    # coord husk returns the COORD worktree the ledger writer never touches,
    # so ``list`` silently reported an empty ledger.
    try:
        mission_dir = _resolve_ledger_dir(repo_root, mission_slug, owned=owned)
    except ActionContextError as exc:
        _handle_action_context_error(exc, owned)

    from specify_cli.decisions.store import load_index

    try:
        index = load_index(mission_dir)
    except DecisionIndexReadError as exc:
        _handle_index_read_error(exc)
        return  # unreachable — _handle_index_read_error raises

    entries = sorted(index.entries, key=lambda e: (e.created_at, e.decision_id))
    if status_filter is not None:
        entries = [e for e in entries if e.status is status_filter]

    payload: dict[str, object] = {
        "contract": "decision_list_v1",
        "mission_slug": mission_slug,
        "mission_id": index.mission_id or None,
        "count": len(entries),
        "decisions": [_entry_to_dict(e) for e in entries],
    }
    _echo_decision_payload(payload, owned)


__all__ = ["decision_app"]


_RUNTIME_LOCK_PRECONDITION_REFUSED = "RUNTIME_LOCK_PRECONDITION_REFUSED"
_RUNTIME_LOCK_RACE = "RUNTIME_LOCK_RACE"
_RUNTIME_LOCK_REPAIR_FAILED = "RUNTIME_LOCK_REPAIR_FAILED"


class _RuntimeLockRaceError(RuntimeError):
    """Index or staging state of the lock changed while the owner lock was awaited."""


def _runtime_lock_git(root: Path, *args: str, check: bool = True) -> str:
    """Read selected Git state; ``check=False`` returns "" on failure instead of raising."""
    import subprocess

    return subprocess.run(["git", *args], cwd=root, check=check, capture_output=True, text=True).stdout.strip()


def _runtime_lock_error_code(exc: Exception) -> str:
    """Map a repair failure to its stable machine-readable code.

    #6763: the lock acquire goes through
    :func:`specify_cli.decisions.lock.decisions_lock`, so a timed-out wait
    arrives as the one decisions-lock refusal and keeps its own code
    (``DECISION_LOCK_TIMEOUT``) -- the same code every other decisions command
    emits, never ``RUNTIME_LOCK_REPAIR_FAILED``.
    """
    from specify_cli.decisions import lock as _decisions_lock

    if _decisions_lock.is_lock_timeout(exc):
        return DecisionErrorCode.LOCK_TIMEOUT.value
    if isinstance(exc, _RuntimeLockRaceError):
        return _RUNTIME_LOCK_RACE
    if isinstance(exc, ValueError):
        return _RUNTIME_LOCK_PRECONDITION_REFUSED
    return _RUNTIME_LOCK_REPAIR_FAILED


def _echo_runtime_lock_failure(exc: Exception) -> NoReturn:
    """Print a non-owned repair failure as ``{status, code, message}`` and exit(1)."""
    typer.echo(json.dumps({"status": "error", "code": _runtime_lock_error_code(exc), "message": str(exc)}))
    raise typer.Exit(1) from exc


def _runtime_lock_preflight(owned: OwnedCheckout) -> tuple[Path, Path, bool, bool]:
    """Validate only the service-owned lock and its local ignore file."""
    from kernel.git import status_entries, tracked_paths
    from specify_cli.decisions.lock import lock_path as _decisions_lock_path

    from specify_cli.decisions.service import _runtime_lock_ignore_state

    lock = _decisions_lock_path(owned.mission_dir)
    ignore, ignored = _runtime_lock_ignore_state(owned)
    relative_lock = str(lock.relative_to(owned.owned_root))
    relative_ignore = str(ignore.relative_to(owned.owned_root))
    for entry in status_entries(owned.owned_root, pathspecs=(relative_lock, relative_ignore), untracked="all"):
        # An untracked service lock is normal; operator ignore edits and
        # any staged/unstaged tracked-lock change belong to the operator.
        if not (entry.is_untracked and str(entry.path) == relative_lock):
            raise ValueError("Runtime lock repair refuses preexisting changes or staging on its lock or .gitignore")
    tracked = bool(tracked_paths(owned.owned_root, pathspecs=(relative_lock,)))
    return lock, ignore, tracked, ignored


def _repair_runtime_lock(owned: OwnedCheckout, *, dry_run: bool) -> dict[str, object]:
    """Untrack one exact service lock without unlinking its synchronization inode.

    #6763: the acquire is :func:`specify_cli.decisions.lock.decisions_lock`,
    the single owner of the decisions lock and its refusal, so a busy lock raises
    ``DecisionError(LOCK_TIMEOUT)`` (rendered by
    :func:`_echo_runtime_lock_failure` as ``DECISION_LOCK_TIMEOUT``) instead of
    the raw ``LockAcquireTimeout``. It stays AFTER the preflight and the
    dry-run/no-change short-circuits, so a refusal at the acquire still writes
    nothing.
    """
    from kernel.git import tracked_paths
    from mission_runtime import MissionArtifactKind, placement_seam
    from specify_cli.decisions import lock as _decisions_lock
    from specify_cli.git.commit_helpers import preflight_commit, safe_commit
    from specify_cli.decisions.service import _ensure_runtime_lock_ignore, _restore_runtime_lock_ignore, _runtime_lock_ignore_state

    lock, ignore, tracked, ignored = _runtime_lock_preflight(owned)
    paths = (ignore, lock) if tracked else (ignore,)
    target = placement_seam(owned.repository_root, owned.mission_slug, owned=owned).write_target(MissionArtifactKind.PRIMARY_METADATA)
    message = f"chore(decisions): stop tracking runtime lock for {owned.mission_slug}"
    preflight_commit(repo_root=owned.owned_root, worktree_root=owned.owned_root, target=target, message=message, paths=paths, owned=owned)
    payload: dict[str, object] = {
        "status": "ok",
        "mission_slug": owned.mission_slug,
        "dry_run": dry_run,
        "tracked": tracked,
        "ignored": ignored,
        "changed": tracked or not ignored,
    }
    if dry_run or not payload["changed"]:
        return payload
    # All destinations have been validated before creating the owner lock.
    lock.parent.mkdir(parents=True, exist_ok=True)
    with _decisions_lock.decisions_lock(lock, timeout_s=_decisions_lock.ACQUIRE_TIMEOUT_S, mission_slug=owned.mission_slug, decision_id=None):
        # The OS lock holder metadata itself changes the tracked lock bytes;
        # don't interpret that owned write as an operator modification.
        ignore, ignored_now = _runtime_lock_ignore_state(owned)
        relative_lock = str(lock.relative_to(owned.owned_root))
        if bool(tracked_paths(owned.owned_root, pathspecs=(relative_lock,))) != tracked:
            raise _RuntimeLockRaceError("Runtime lock index changed while waiting for the owner lock")
        if _runtime_lock_git(owned.owned_root, "diff", "--cached", "HEAD", "--", relative_lock):
            raise _RuntimeLockRaceError("Runtime lock staging changed while waiting for the owner lock")
        parent = _runtime_lock_git(owned.owned_root, "rev-parse", "HEAD")
        old_ignore = ignore.read_bytes() if ignore.exists() else None
        written_ignore: bytes | None = None
        try:
            if not ignored_now:
                _ensure_runtime_lock_ignore(owned)
            written_ignore = ignore.read_bytes() if ignore.exists() else None
            commit_paths = paths if written_ignore is not None else (lock,)
            result = safe_commit(
                repo_root=owned.owned_root,
                worktree_root=owned.owned_root,
                target=target,
                message=message,
                paths=commit_paths,
                owned=owned,
                expected_parent_sha=parent,
                expected_path_bytes={ignore: written_ignore} if written_ignore is not None else {},
                index_only_removals=(lock,) if tracked else (),
                runtime_lock_path=lock,
            )
        except Exception:
            # Ref updates are conditional. Restore our ignore bytes only when
            # the branch has not moved and nobody subsequently changed them.
            # check=False: a failing rev-parse must not mask the original error.
            if (
                _runtime_lock_git(owned.owned_root, "rev-parse", "HEAD", check=False) == parent
                and written_ignore is not None
                and ignore.read_bytes() == written_ignore
            ):
                _restore_runtime_lock_ignore(ignore, old_ignore, written_ignore)
            raise
        payload["commit"] = result.sha
        if result.diagnostic:
            # The commit already landed: report it, never an error.
            payload["warning"] = result.diagnostic
    return payload


@decision_app.command("repair-runtime-lock")
def cmd_repair_runtime_lock(
    mission: str = typer.Option(..., "--mission", help="Mission whose decision runtime lock needs repair"),
    owned_checkout: OwnedCheckoutOption = None,
    dry_run: bool = typer.Option(False, "--dry-run", help="Validate and inspect without acquiring the lock or writing"),
) -> None:
    """Stop tracking the exact decision lock in an explicitly owned mission.

    Also adds the exact ignore rule to the Mission's decisions/.gitignore when
    the lock is untracked but not ignored.
    """
    from specify_cli.cli.commands._owned_checkout import resolve_owned_or_refuse
    from specify_cli.core.owned_mission import LIFECYCLE_OWNED_TOPOLOGIES

    if owned_checkout is None:
        raise typer.BadParameter("repair-runtime-lock requires explicit --owned-checkout")
    owned = resolve_owned_or_refuse(
        locate_project_root() or Path.cwd(),
        owned_checkout,
        mission,
        cwd=Path.cwd(),
        allowed_topologies=LIFECYCLE_OWNED_TOPOLOGIES,
        json_output=True,
    )
    if owned is None:
        raise typer.Exit(1)
    try:
        payload = _repair_runtime_lock(owned, dry_run=dry_run)
    except ActionContextError as exc:
        # #6353 (ADR 2026-10-27-2): an owned refusal raised after resolution
        # (e.g. ``OWNED_MISSION_PATH_REFUSED`` from ``owned.files([lock])``) is
        # the C2 owned refusal on stdout; any other code keeps the
        # ``{status, code, message}`` shape.
        if exc.code in _OWNED_REFUSAL_CODES:
            emit_owned_refusal(exc, json_output=True)
        _echo_runtime_lock_failure(exc)
    except Exception as exc:
        _echo_runtime_lock_failure(exc)
    typer.echo(json.dumps(payload))
