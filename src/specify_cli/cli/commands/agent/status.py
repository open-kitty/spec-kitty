"""Canonical status management commands for AI agents.

Provides CLI access to the status pipeline:
- ``spec-kitty agent status emit`` -- record a lane transition
"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any

import typer
from mission_runtime import MissionArtifactKind, placement_seam
from specify_cli.cli.console import console
from rich.table import Table

from specify_cli.cli.selector_resolution import resolve_mission_handle
from specify_cli.core import authority
from specify_cli.core.paths import locate_project_root, get_main_repo_root
from specify_cli.missions._read_path_resolver import (
    MissionSelectorAmbiguous,
    resolve_bare_modern_mission_dir_name,
)
from specify_cli.status import StoreError
from specify_cli.status import normalize_wp_id, parse_review_result_json, refuse_seed_shaped_identity

if TYPE_CHECKING:
    from runtime.next.lifecycle_definition import RecordedLifecycle
    from specify_cli.status import LedgerRepair, MissionStatus
    from specify_cli.status.read_surface import StatusReadSurface

logger = logging.getLogger(__name__)

#: The read door failed closed (a deleted coordination branch,
#: a worktree on the wrong branch, an unreadable worktree registry).
STATUS_SURFACE_UNAVAILABLE = "status_surface_unavailable"

app = typer.Typer(
    name="status",
    help="Canonical status management commands",
    no_args_is_help=True,
)

PROJECT_ROOT_NOT_FOUND = "Could not locate project root"


def _find_mission_slug(
    explicit_mission: str | None = None,
    *,
    json_output: bool = False,
    repo_root: Path | None = None,
) -> str:
    """Require an explicit mission slug.

    When repo_root is supplied, the handle is resolved via the canonical
    mission resolver which handles ambiguous numeric-prefix handles, mid8
    prefixes, and full ULID forms.

    Args:
        explicit_mission: Mission slug provided explicitly.
        json_output: Propagate to resolver error rendering.
        repo_root: Repository root; if provided, enables canonical resolver.

    Returns:
        Mission slug (e.g., "034-feature-name")

    Raises:
        typer.Exit: If the mission slug is not provided.
    """
    if not explicit_mission or not explicit_mission.strip():
        err = "--mission <slug> is required"
        if json_output:
            print(json.dumps({"error": err}))
        else:
            console.print(f"[red]Error:[/red] {err}")
        raise typer.Exit(1)

    raw_handle = explicit_mission.strip()
    if repo_root is not None:
        try:
            legacy_dir = placement_seam(get_main_repo_root(repo_root), raw_handle).read_dir(MissionArtifactKind.PRIMARY_METADATA)
        except MissionSelectorAmbiguous as exc:
            # Same shape as tasks_shared._find_mission_slug (#241): this
            # read-path resolver family raises BEFORE resolve_mission_handle
            # runs, so the ambiguous case must map onto the SAME shared
            # {"success": False, "error_code": ..., "error": ..., "handle":
            # ..., "candidates": [...]} envelope resolve_mission_handle emits
            # below, not a bare {"error": str(exc)}.
            envelope = {
                "success": False,
                "error_code": exc.error_code,
                "error": str(exc),
                "handle": exc.handle,
                "candidates": exc.candidates,
            }
            if json_output:
                print(json.dumps(envelope))
                raise typer.Exit(1) from None
            console.print(f"[red]Error:[/red] {exc}")
            raise typer.Exit(2) from None
        if legacy_dir.exists():
            # F-001: the candidate resolver canonicalizes mid8/ULID/numeric
            # handles, so the resolved directory's NAME — not the raw operator
            # handle — is the canonical mission slug downstream consumers need.
            return legacy_dir.name
        # C6 (WP05): the bare-modern-slug resolution is the ONE shared seam in
        # ``missions._read_path_resolver`` — the CLI consumes it rather than keeping
        # a byte-for-byte glob clone (NFR-004 single-definition).
        if resolved_bare := resolve_bare_modern_mission_dir_name(get_main_repo_root(repo_root), raw_handle):
            return resolved_bare
        try:
            resolved = resolve_mission_handle(raw_handle, repo_root, json_mode=json_output)
            return resolved.mission_slug
        except (SystemExit, typer.Exit):
            if legacy_dir.exists():
                return legacy_dir.name
            raise

    return raw_handle


def _output_result(json_mode: bool, data: dict, success_message: str | None = None):
    """Output result in JSON or human-readable format."""
    if json_mode:
        print(json.dumps(data))
    elif success_message:
        console.print(success_message)


def _output_error(json_mode: bool, error_message: str, diagnostic: dict | None = None):
    """Output error in JSON or human-readable format."""
    if json_mode:
        print(json.dumps(diagnostic if diagnostic is not None else {"error": error_message}))
    else:
        console.print(f"[red]Error:[/red] {error_message}")


def _load_mission_status_for_command(
    explicit_mission: str | None = None,
    *,
    json_output: bool = False,
) -> tuple[MissionStatus, str, Path]:
    """Locate the project, resolve the Mission and load its ``MissionStatus`` aggregate.

    The aggregate resolves the declared status read source on demand
    (``ms.status_read_surface()``, the one read door, ADR 2026-11-06-2) beside the write
    anchor ``ms.read_dir``.

    Returns:
        (mission_status, mission_slug, main_repo_root)

    Raises:
        typer.Exit: If resolution fails
    """
    cwd = Path.cwd().resolve()
    repo_root = locate_project_root(cwd)

    if repo_root is None:
        console.print(f"[red]Error:[/red] {PROJECT_ROOT_NOT_FOUND}")
        raise typer.Exit(1)

    mission_slug = _find_mission_slug(
        explicit_mission=explicit_mission,
        json_output=json_output,
        repo_root=repo_root,
    )
    main_repo_root = get_main_repo_root(repo_root)
    return _resolve_mission_status_for_repo(main_repo_root, mission_slug, json_output), mission_slug, main_repo_root


def _read_surface_or_refuse(ms: MissionStatus, json_output: bool) -> StatusReadSurface | None:
    """The aggregate's declared status read source, or a structured refusal.

    The door fails closed; each failure becomes a ``status_surface_unavailable`` error, with a JSON envelope
    under ``--json``, never an escaped exception.
    """
    from specify_cli.coordination.surface_resolver import WorktreeRegistryUnavailable
    from specify_cli.coordination.workspace import CoordinationWorkspaceBranchMismatch
    from specify_cli.missions._read_path_resolver import StatusReadPathNotFound

    try:
        return ms.status_read_surface()
    except (StatusReadPathNotFound, CoordinationWorkspaceBranchMismatch, WorktreeRegistryUnavailable) as exc:
        diagnostic = {"error": str(exc), "error_code": STATUS_SURFACE_UNAVAILABLE, "cause": getattr(exc, "error_code", type(exc).__name__)}
        _output_error(json_output, str(exc), diagnostic=diagnostic)
        raise typer.Exit(1) from exc


def _status_dir_or_refuse(ms: MissionStatus, json_output: bool) -> Path:
    """The Mission directory a status check reads: the declared source's, or the PRIMARY one when no checkout holds it."""
    surface = _read_surface_or_refuse(ms, json_output)
    return ms.read_dir if surface is None else surface.parser_dir


def _status_dir_for_command(
    explicit_mission: str | None,
    *,
    json_output: bool,
) -> tuple[Path, str, Path]:
    """``(status_dir, mission_slug, main_repo_root)`` for a path-based status check.

    ``status_dir`` is the declared source's Mission directory (:func:`_status_dir_or_refuse`).
    """
    ms, mission_slug, main_repo_root = _load_mission_status_for_command(explicit_mission, json_output=json_output)
    return _status_dir_or_refuse(ms, json_output), mission_slug, main_repo_root


def _read_mission_events(ms: MissionStatus) -> list[Any]:
    """Lane transitions from the aggregate's declared source (the one read door)."""
    from specify_cli.status import read_events
    from specify_cli.status import read_status_events

    surface = ms.status_read_surface()
    if surface is None:
        return list(read_events(ms.read_dir))
    return read_status_events(surface)


def _resolve_mission_status_for_repo(
    main_repo_root: Path,
    mission_slug: str,
    json_output: bool = False,
) -> Any:
    """Resolve the coord-aware ``MissionStatus`` aggregate for a mission.

    Centralises ``MissionStatus.load`` + fail-closed error handling so callers
    that need the aggregate itself (not just its ``read_dir``) do not have to
    ``load()`` twice. FR-004 routes status writes through the returned
    aggregate's ``transition()`` method.

    Returns:
        The resolved :class:`~specify_cli.status.MissionStatus` aggregate.

    Raises:
        typer.Exit: If the slug is invalid or the coord authority is
            unavailable / metadata cannot be trusted (fail closed).
    """
    from specify_cli.coordination.surface_resolver import CoordinationBranchDeleted
    from specify_cli.status import (
        CoordAuthorityUnavailable,
        InvalidMissionSlug,
        MissionMetadataUnavailable,
        MissionStatus,
    )

    try:
        ms = MissionStatus.load(repo_root=main_repo_root, mission_slug=mission_slug)
    # ``CoordinationBranchDeleted`` (WP05 / T025): the aggregate now propagates the
    # converged coord-deleted hard-fail VERBATIM, so the CLI surfaces it as a clean
    # fail-closed error (#1848) rather than letting it escape uncaught.
    except (CoordinationBranchDeleted, CoordAuthorityUnavailable, MissionMetadataUnavailable, InvalidMissionSlug) as exc:
        _output_error(json_output, str(exc))
        raise typer.Exit(1)
    if ms.mission_id is None:
        # A checkout without the Mission's ``meta.json`` cannot say which ledger is meant. When
        # that is because the Mission lives on another branch, the placement names it (#8176).
        from mission_runtime import ActionContextError, MissionArtifactKind, PlanningCheckoutMissing, resolve_placement_only

        try:
            resolve_placement_only(main_repo_root, mission_slug, kind=MissionArtifactKind.STATUS_STATE)
        except (ActionContextError, PlanningCheckoutMissing) as exc:
            _output_error(json_output, str(exc))
            raise typer.Exit(1)
    return ms


def _enforce_emit_for_review_gate(
    json_output: bool,
    main_repo_root: Path,
    mission_slug: str,
    wp_id: str,
    to: str,
    force: bool,
) -> None:
    """Reject an in_progress->for_review emit with no lane commit (FR-011).

    Thin CLI adapter over the shared, surface-neutral gate leaf
    (:func:`specify_cli.lanes.for_review_gate.evaluate_for_review_gate`), the
    same gate ``move-task`` applies, so both surfaces enforce identical
    semantics (a WP with zero commits on its lane branch cannot reach
    ``for_review``). No-ops when the alias-resolved target lane is not
    ``for_review``, when bypassed (``--force``), or when the gate does not
    apply (no ``lanes.json``, or the WP is not in any lane) -- the leaf
    decides those cases and returns a passing decision.

    Raises:
        typer.Exit: With code 1 when the gate rejects the transition.
    """
    from specify_cli.lanes.for_review_gate import (
        GateDecision,
        evaluate_for_review_gate,
    )
    from specify_cli.status import Lane, resolve_lane_alias

    if resolve_lane_alias(to) != Lane.FOR_REVIEW:
        return

    decision: GateDecision = evaluate_for_review_gate(main_repo_root, mission_slug, wp_id, force=force)
    if not decision.passed:
        _output_error(
            json_output,
            decision.reason,
            {
                "error": decision.reason,
                "wp_id": wp_id,
                "lane_id": decision.lane_id,
            },
        )
        raise typer.Exit(1)


def _resolve_wp_arg(wp_id: str | None, wp: str | None) -> str:
    """Resolve the positional WP id and ``--wp`` into one validated, upper-cased id.

    Raises ``ValueError`` (rendered by ``emit``'s error handler) when neither is
    given, when both are given and differ, or when the id is not ``WP<digits>``.
    """
    if wp_id is not None and wp is not None and normalize_wp_id(wp_id) != normalize_wp_id(wp):
        raise ValueError(f"Positional WP ID '{wp_id}' and --wp '{wp}' must match when both are supplied")
    chosen = wp_id if wp_id is not None else wp
    if chosen is None:
        raise ValueError("A work package ID is required (positional or --wp)")
    return normalize_wp_id(chosen)


def _emit_actor(ms: MissionStatus, wp_id: str, to_lane: str, actor: str, *, records_review_verdict: bool = False) -> dict[str, str | None]:
    """The structured 4-key actor ``agent status emit`` records (#6400, FR-011).

    ``--actor`` is free text: its bare tool fills ``tool`` and a compact
    ``tool:model:profile`` segment fills ``model``/``profile``; ``role`` comes from the
    hop out of the WP's current lane (:func:`~specify_cli.status.role_for_wp`), or is
    ``reviewer`` when the event records a ``--review-result`` verdict (#8099). A value
    the compact parser rejects or one with more than four segments is stored whole as
    ``tool``, as before (``actor_from_option``). A ``migration:``-shaped value never
    reaches this builder: ``emit`` refuses it up front (#6754).
    """
    from specify_cli.status import actor_from_option, role_for_wp

    structured: dict[str, str | None] = actor_from_option(actor, role_for_wp(ms.read_dir, wp_id, to_lane, records_review_verdict=records_review_verdict))
    return structured


def _emit_result(event: Any, actor: str, decided: list[authority.AuthorityDecision]) -> tuple[dict[str, object], str]:
    """``agent status emit``'s result and its human line; the authority the move required is shown until Events 13.0.0 records it (FR-019, WP05)."""
    result: dict[str, object] = {
        "event_id": event.event_id,
        "wp_id": event.wp_id,
        "work_package_id": event.wp_id,
        "from_lane": str(event.from_lane),
        "to_lane": str(event.to_lane),
        # The output keeps echoing ``--actor`` as given; the event stores the structured actor.
        "actor": actor,
    }
    message = f"[green]OK[/green] {event.wp_id}: {event.from_lane} -> {event.to_lane} (event: {event.event_id[:12]}...)"
    if decided:
        result["authority"] = [decision.to_output() for decision in decided]
        message += "".join(f"\n{decision.line()}" for decision in decided)
    return result, message


@app.command()
def emit(
    wp_id: Annotated[str | None, typer.Argument(help="Work package ID (e.g., WP01)")] = None,
    to: Annotated[
        str,
        typer.Option(
            "--to",
            help="Target lane (e.g., claimed, in_progress, for_review, approved, done)",
        ),
    ] = ...,
    actor: Annotated[
        str,
        typer.Option(
            "--actor",
            help=("Who is making this transition (a 'migration:'-prefixed identity is refused: reconstruction seeds are written in-process by migrations only)"),
        ),
    ] = ...,
    mission: Annotated[
        str | None,
        typer.Option("--mission", help="Mission slug (required in multi-mission repos)"),
    ] = None,
    wp: Annotated[str | None, typer.Option("--wp", help="Work package ID (alternative to positional ID)")] = None,
    force: Annotated[bool, typer.Option("--force", help="Force transition bypassing guards")] = False,
    reason: Annotated[str | None, typer.Option("--reason", help="Reason for forced transition (required with --force out of in_review or approved)")] = None,
    evidence_json: Annotated[str | None, typer.Option("--evidence-json", help="JSON string with done evidence")] = None,
    review_ref: Annotated[str | None, typer.Option("--review-ref", help="Review feedback reference")] = None,
    review_result_json: Annotated[
        str | None,
        typer.Option(
            "--review-result-json",
            help="JSON structured review outcome for transitions from in_review",
        ),
    ] = None,
    workspace_context: Annotated[
        str | None,
        typer.Option(
            "--workspace-context",
            help="Workspace context identifier for claimed->in_progress",
        ),
    ] = None,
    subtasks_complete: Annotated[
        bool | None,
        typer.Option(
            "--subtasks-complete",
            help="Whether required subtasks are complete for in_progress->for_review",
        ),
    ] = None,
    implementation_evidence_present: Annotated[
        bool | None,
        typer.Option(
            "--implementation-evidence-present",
            help="Whether implementation evidence exists for in_progress->for_review",
        ),
    ] = None,
    execution_mode: Annotated[str, typer.Option("--execution-mode", help="Execution mode (worktree or direct_repo)")] = "worktree",
    json_output: Annotated[bool, typer.Option("--json", help="Machine-readable JSON output")] = False,
) -> None:
    """Emit a status transition event for a work package.

    Records a lane transition in the Mission's ledger, validates the
    transition against the state machine, materializes a snapshot, and
    updates legacy compatibility views.

    Examples:
        spec-kitty agent status emit WP01 --to claimed --actor claude
        spec-kitty agent status emit --wp WP01 --to claimed --actor claude
        spec-kitty agent status emit WP01 --to approved --actor claude --review-result-json '{"reviewer": "alice", "verdict": "approved", "reference": "PR#1"}'
        spec-kitty agent status emit WP01 --to in_progress --actor claude --force --reason "resuming after crash"
    """
    try:
        # #6754: a caller-supplied reconstruction-seed identity is refused before anything is
        # read, locked, allocated or appended. Only an in-process migration writes a seed.
        refuse_seed_shaped_identity(actor, option="--actor")
        wp_id = _resolve_wp_arg(wp_id, wp)
        # Resolve repo root
        cwd = Path.cwd().resolve()
        repo_root = locate_project_root(cwd)
        if repo_root is None:
            _output_error(json_output, PROJECT_ROOT_NOT_FOUND)
            raise typer.Exit(1)

        main_repo_root = get_main_repo_root(repo_root)

        # Resolve feature slug
        mission_slug = _find_mission_slug(explicit_mission=mission, json_output=json_output, repo_root=repo_root)

        # Resolve coord-aware mission aggregate via MissionStatus.load(). The
        # aggregate is retained (not just its read_dir) so the write below can
        # route through it without loading twice (FR-004).
        ms = _resolve_mission_status_for_repo(main_repo_root, mission_slug, json_output)
        feature_dir = ms.read_dir

        # Parse evidence JSON if provided
        evidence = None
        if evidence_json is not None:
            try:
                evidence = json.loads(evidence_json)
            except json.JSONDecodeError as exc:
                example = '{"review": {"reviewer": "alice", "verdict": "approved", "reference": "PR#1"}}'
                _output_error(
                    json_output,
                    f"Invalid JSON in --evidence-json: {exc}\nExpected valid JSON object, e.g.: '{example}'",
                )
                raise typer.Exit(1)

        # Parse/validate the structured review verdict through the hoisted
        # parser (``status.review_result_parse``, FR-010/FR-013).
        review_result = None
        if review_result_json is not None:
            try:
                review_result = parse_review_result_json(review_result_json)
            except ValueError as exc:
                _output_error(json_output, str(exc))
                raise typer.Exit(1)

        # FR-011: the shared, topology-aware for_review commit gate -- no-ops
        # unless the alias-resolved target lane is for_review; it runs
        # immediately before the transition is emitted.
        _enforce_emit_for_review_gate(json_output, main_repo_root, mission_slug, wp_id, to, force)

        # Lazy import to avoid circular imports
        from specify_cli.status import Lane, TransitionError
        from specify_cli.status import TransitionRequest, claim_policy_metadata, resolve_lane_alias
        from specify_cli.lanes.lane_tip import record_tip_for_wp

        # FR-004: the MissionStatus aggregate is the sole write entry point.
        # ms.transition() validates and delegates to the transactional path,
        # so this is behavior-preserving relative to the prior direct call.
        # FR-017: the authority an edge requires is decided at the door; it is noted here for the output.
        with authority.collect_decisions() as decided:
            event = ms.transition(
                TransitionRequest(
                    feature_dir=feature_dir,
                    mission_slug=mission_slug,
                    wp_id=wp_id,
                    to_lane=to,
                    actor=_emit_actor(ms, wp_id, to, actor, records_review_verdict=review_result is not None),
                    force=force,
                    reason=reason,
                    evidence=evidence,
                    review_ref=review_ref,
                    review_result=review_result,
                    workspace_context=workspace_context,
                    subtasks_complete=subtasks_complete,
                    implementation_evidence_present=implementation_evidence_present,
                    execution_mode=execution_mode,
                    repo_root=main_repo_root,
                    # #5781: a claim records the claiming agent through the one claim-sidecar
                    # builder, like every other claim path; emit has no live shell to stamp.
                    policy_metadata=claim_policy_metadata(None, actor) if resolve_lane_alias(to) == Lane.CLAIMED else None,
                )
            )

        # T032 (#5115 review cycle 2, Issue 2): this for_review transition
        # does not always auto-commit (unlike move-task), so under a foreign
        # post-commit hook it is otherwise the only chance to record this
        # lane's tip before a later touch. Gated on the RESOLVED lane (not
        # the pre-transition gate decision, which loses lane_branch under
        # --force) so a forced transition still records. Best-effort: never
        # raises, never fails a transition that has already landed.
        if event.to_lane == Lane.FOR_REVIEW:
            record_tip_for_wp(main_repo_root, mission_slug, wp_id)

        reloaded = ms
        try:
            reloaded = type(ms).load(
                repo_root=main_repo_root,
                mission_slug=mission_slug,
            )
        except Exception as reload_exc:  # noqa: BLE001
            logger.debug(
                "Could not reload mission status after transition for %s: %s",
                mission_slug,
                reload_exc,
            )

        from specify_cli.consolidation.approved_bound import approval_warnings
        from specify_cli.status import profileless_claim_warning

        for warning in approval_warnings(event, lambda: _read_mission_events(reloaded), repo_root=main_repo_root, mission_slug=mission_slug):
            typer.echo(warning, err=True)
        try:
            claim_warning = profileless_claim_warning(event)
        except Exception:
            # Advisory only, printed after the transition landed (#7712): an event the
            # shell cannot classify never turns a recorded transition into a failed command.
            logger.debug("could not classify the claim warning for a persisted event", exc_info=True)
            claim_warning = None
        # #7712: kept out of --json runs, whose merged output must stay one JSON document.
        if claim_warning is not None and not json_output:
            typer.echo(claim_warning, err=True)

        _output_result(json_output, *_emit_result(event, actor, decided))

    except typer.Exit:
        raise
    except Exception as exc:
        # Check if it's a TransitionError (imported lazily above)
        try:
            from specify_cli.status import TransitionError

            if isinstance(exc, TransitionError):
                _output_error(json_output, str(exc))
                raise typer.Exit(1)
        except ImportError:
            pass
        _output_error(json_output, str(exc))
        raise typer.Exit(1)


# ---------------------------------------------------------------------------
# Doctor command (WP12)
# ---------------------------------------------------------------------------


def _repair_ledgers_or_exit(feature_dir: Path, json_output: bool) -> list[LedgerRepair]:
    """Repair the Mission's ledgers; a refusal is reported by its own code and exits 1."""
    from specify_cli.core.errors import StructuredError
    from specify_cli.status import repair_ledgers

    try:
        return list(repair_ledgers(feature_dir, actor="operator"))
    except (StructuredError, StoreError) as exc:
        _output_error(json_output, f"The ledgers were not repaired: {exc}")
        raise typer.Exit(1) from exc


@app.command()
def doctor(
    mission: Annotated[
        str | None,
        typer.Option("--mission", help="Mission slug"),
    ] = None,
    stale_claimed: Annotated[
        int,
        typer.Option("--stale-claimed-days", help="Threshold for stale claims (days)"),
    ] = 7,
    stale_in_progress: Annotated[
        int,
        typer.Option(
            "--stale-in-progress-days",
            help="Threshold for stale in-progress (days)",
        ),
    ] = 14,
    fix: Annotated[
        bool,
        typer.Option("--fix", help="First repair a torn last row of the Mission's ledgers (a complete unreadable line stays for you to correct)"),
    ] = False,
    json_output: Annotated[
        bool,
        typer.Option("--json", help="Machine-readable JSON output"),
    ] = False,
) -> None:
    """Run health checks for status hygiene.

    Detects project-level issues (stale claims, orphan workspaces, drift).
    Exit code 0 = healthy, 1 = issues found.

    An interrupted write can leave an incomplete last row in a ledger. Reads leave it out and
    no finding names it, but writes to the Mission are refused. --fix repairs it and says so.

    Examples:
        spec-kitty agent status doctor
        spec-kitty agent status doctor --mission 034-my-feature --fix
        spec-kitty agent status doctor --mission 034-my-feature
        spec-kitty agent status doctor --stale-claimed-days 3 --json
    """
    from specify_cli.status import run_doctor

    feature_dir, mission_slug, repo_root = _status_dir_for_command(mission, json_output=json_output)
    repairs = _repair_ledgers_or_exit(feature_dir, json_output) if fix else []

    try:
        result = run_doctor(
            feature_dir=feature_dir,
            mission_slug=mission_slug,
            repo_root=repo_root,
            stale_claimed_days=stale_claimed,
            stale_in_progress_days=stale_in_progress,
        )
    except FileNotFoundError as e:
        if json_output:
            console.print_json(json.dumps({"error": str(e), "healthy": False}))
        else:
            console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)

    overall_healthy = result.is_healthy

    if json_output:
        report = {
            "mission_slug": result.mission_slug,
            "healthy": overall_healthy,
            "findings": [
                {
                    "severity": str(f.severity),
                    "category": str(f.category),
                    "wp_id": f.wp_id,
                    "message": f.message,
                    "recommended_action": f.recommended_action,
                }
                for f in result.findings
            ],
        }
        if fix:
            report["repairs"] = [asdict(repair) for repair in repairs]
        console.print_json(json.dumps(report))
    else:
        # Project-specific section
        console.print(f"\n[bold]Mission Status: {result.mission_slug}[/bold]")
        for repair in repairs:
            console.print(f"  Repair, {repair.summary}")
        if result.is_healthy:
            console.print("  [green]Healthy[/green]")
        else:
            console.print("  [yellow]Issues found[/yellow]")
            table = Table(title="Doctor Findings")
            table.add_column("Severity", style="bold")
            table.add_column("Category")
            table.add_column("WP")
            table.add_column("Message")
            table.add_column("Action")
            for f in result.findings:
                severity_style = "red" if f.severity == "error" else "yellow"
                table.add_row(
                    f"[{severity_style}]{f.severity}[/{severity_style}]",
                    str(f.category),
                    f.wp_id or "-",
                    f.message,
                    f.recommended_action,
                )
            console.print(table)

    raise typer.Exit(0 if overall_healthy else 1)


# ---------------------------------------------------------------------------
# Lifecycle command (MVP stale/abandoned surface)
# ---------------------------------------------------------------------------


@app.command()
def lifecycle(
    mission: Annotated[
        str | None,
        typer.Option("--mission", help="Mission slug"),
    ] = None,
    json_output: Annotated[
        bool,
        typer.Option("--json", help="Machine-readable JSON output"),
    ] = False,
) -> None:
    """Show the canonical lifecycle state for one mission.

    This is the product-facing state layer above raw WP lanes. It answers
    whether a mission is active, recently completed, stale, abandoned, or
    now just recoverable/archive history.
    """
    from specify_cli.status import derive_mission_lifecycle, materialize_snapshot

    feature_dir, mission_slug, _repo_root = _status_dir_for_command(mission, json_output=json_output)
    try:
        materialize_snapshot(feature_dir)  # a Mission without a ledger is refused, not shown as one with no work
        result = derive_mission_lifecycle(feature_dir)
    except StoreError as exc:
        _output_error(json_output, str(exc))
        raise typer.Exit(1)

    if json_output:
        print(json.dumps(result.to_dict()))
        raise typer.Exit(0)

    table = Table(show_header=False, box=None)
    table.add_column("Key", style="dim")
    table.add_column("Value")
    table.add_row("Mission", result.mission_slug)
    table.add_row("State", result.state)
    table.add_row("Default Surface", result.surface_state or "off")
    table.add_row("Reason", result.reason)
    table.add_row("Completion", f"{result.completion_pct:.1f}%")
    table.add_row("Work Packages", str(result.total_wps))
    table.add_row("Active WPs", str(result.active_wp_count))
    table.add_row("Review WPs", str(result.review_wp_count))
    table.add_row("Blocked WPs", str(result.blocked_wp_count))
    table.add_row("Terminal WPs", str(result.terminal_wp_count))
    table.add_row("Age", f"{result.age_days}d" if result.age_days is not None else "unknown")
    table.add_row(
        "Last Activity",
        result.last_activity_at.isoformat() if result.last_activity_at is not None else "unknown",
    )
    console.print()
    console.print(f"[bold]Mission Lifecycle: {mission_slug}[/bold]")
    console.print(table)

    # WP02 / T009: render post-mission lifecycle history (re-opens + follow-ups).
    from specify_cli.status import format_post_mission_events

    history_lines = format_post_mission_events(result.post_mission_events)
    if history_lines:
        console.print()
        console.print("[bold]Post-mission History[/bold]")
        for line in history_lines:
            console.print(f"  • {line}")
    raise typer.Exit(0)


# ---------------------------------------------------------------------------
# Validate command (WP11)
# ---------------------------------------------------------------------------


def _collect_status_validation_findings(feature_dir: Path, result: Any) -> bool:
    """Populate validation findings from the Mission's served history.

    Returns False when there are no events to validate.
    """
    from specify_cli.status import read_events, validate_done_evidence, validate_transition_legality

    status_events = [event.to_dict() for event in read_events(feature_dir)]
    if not status_events:
        # A Mission with no work-package move needs no lifecycle to be judged by.
        return False

    lifecycle = _recorded_lifecycle_or_finding(feature_dir, result)
    if lifecycle is not None:
        result.errors.extend(validate_transition_legality(status_events, lifecycle))
    result.errors.extend(validate_done_evidence(status_events))
    return True


def _recorded_lifecycle_or_finding(feature_dir: Path, result: Any) -> RecordedLifecycle | None:
    """The lifecycle the log's transitions are checked by; without one, ``None`` and one finding that says why.

    A warning for a Mission that recorded no definition or no lifecycle: there is nothing to check
    its log by, which says nothing about whether the log is sound (FR-005).
    An error for a record that was altered or cannot be read.
    """
    from runtime.next.lifecycle_definition import MissionHasNoWorkPackagesError
    from runtime.next.mission_definition import MissionDefinitionNotFoundError
    from specify_cli.status import TransitionError, resolve_work_package_lifecycle

    try:
        return resolve_work_package_lifecycle(feature_dir)
    except (TransitionError, MissionHasNoWorkPackagesError) as exc:
        unrecorded = isinstance(exc, MissionHasNoWorkPackagesError) or isinstance(exc.__cause__, MissionDefinitionNotFoundError)
        (result.warnings if unrecorded else result.errors).append(f"Transition legality not checked: {exc}")
        return None


@app.command()
def validate(
    mission: Annotated[
        str | None,
        typer.Option("--mission", help="Mission slug (required in multi-mission repos)"),
    ] = None,
    json_output: Annotated[
        bool,
        typer.Option("--json", help="Machine-readable JSON output"),
    ] = False,
) -> None:
    """Validate canonical status model integrity.

    Checks the Mission's served history: transition legality against the recorded
    lifecycle, and done-evidence completeness.

    Exit code 0 for pass (no errors), exit code 1 for fail (any errors).
    Warnings do not cause failure.

    Examples:
        spec-kitty agent status validate
        spec-kitty agent status validate --mission 034-my-feature
        spec-kitty agent status validate --json
    """
    from specify_cli.status import ValidationResult

    cwd = Path.cwd().resolve()
    repo_root = locate_project_root(cwd)
    if repo_root is None:
        if json_output:
            print(json.dumps({"error": PROJECT_ROOT_NOT_FOUND}))
        else:
            console.print(f"[red]Error:[/red] {PROJECT_ROOT_NOT_FOUND}")
        raise typer.Exit(1)

    mission_slug = _find_mission_slug(explicit_mission=mission, json_output=json_output, repo_root=repo_root)

    main_repo_root = get_main_repo_root(repo_root)
    ms = _resolve_mission_status_for_repo(main_repo_root, mission_slug, json_output)
    feature_dir = _status_dir_or_refuse(ms, json_output)

    if not feature_dir.exists():
        msg = f"Mission directory not found: {feature_dir}"
        _output_error(json_output, msg)
        raise typer.Exit(1)

    result = ValidationResult()

    try:
        has_events = _collect_status_validation_findings(feature_dir, result)
    except StoreError as exc:
        _output_error(json_output, str(exc))
        raise typer.Exit(1) from exc
    if not has_events:
        if json_output:
            print(
                json.dumps(
                    {
                        "mission_slug": mission_slug,
                        "passed": True,
                        "errors": [],
                        "warnings": [],
                        "error_count": 0,
                        "warning_count": 0,
                    }
                )
            )
        else:
            console.print(f"[green]Status Validation: {mission_slug}[/green]")
            console.print("No events to validate.")
            console.print("[green]Result: PASS[/green]")
        raise typer.Exit(0)

    if json_output:
        print(
            json.dumps(
                {
                    "mission_slug": mission_slug,
                    "passed": result.passed,
                    "errors": result.errors,
                    "warnings": result.warnings,
                    "error_count": len(result.errors),
                    "warning_count": len(result.warnings),
                }
            )
        )
    else:
        console.print(f"\n[bold]Status Validation: {mission_slug}[/bold]")
        console.print("-" * 50)

        if result.errors:
            console.print(f"[red]Errors: {len(result.errors)}[/red]")
            for error in result.errors:
                console.print(f"  - {error}")

        if result.warnings:
            console.print(f"[yellow]Warnings: {len(result.warnings)}[/yellow]")
            for warning in result.warnings:
                console.print(f"  - {warning}")

        if result.passed:
            if result.warnings:
                console.print(f"\n[green]Result: PASS[/green] ({len(result.warnings)} warning(s))")
            else:
                console.print("\n[green]Result: PASS[/green]")
        else:
            console.print("\n[red]Result: FAIL[/red]")

    raise typer.Exit(0 if result.passed else 1)


# ---------------------------------------------------------------------------
# Reconcile command (WP13)
# ---------------------------------------------------------------------------


@app.command()
def reconcile(
    mission: Annotated[
        str | None,
        typer.Option("--mission", help="Mission slug (required in multi-mission repos)"),
    ] = None,
    _dry_run: Annotated[
        bool,
        typer.Option("--dry-run/--apply", help="Preview vs persist reconciliation events"),
    ] = True,
    _target_repo: Annotated[
        list[Path] | None,
        typer.Option("--target-repo", "-t", help="Target repo path(s) to scan"),
    ] = None,
    json_output: Annotated[
        bool,
        typer.Option("--json", help="Machine-readable JSON output"),
    ] = False,
) -> None:
    """[REMOVED] Cross-repo reconciliation has been removed.

    The canonical status model uses the event log as sole authority.
    Cross-repo drift detection via frontmatter scanning is no longer
    supported. Use ``spec-kitty agent status validate`` to check
    the Mission's ledger.

    Examples:
        spec-kitty agent status validate --mission 034-feature-name
    """
    if mission is not None:
        _find_mission_slug(explicit_mission=mission, json_output=json_output)

    msg = (
        "The reconcile command has been removed. "
        "The Mission's ledger is the sole authority for work-package state. "
        "Use 'spec-kitty agent status validate' to check it."
    )
    if json_output:
        print(json.dumps({"error": msg}))
    else:
        console.print(f"[red]Removed:[/red] {msg}")
    raise typer.Exit(1)
