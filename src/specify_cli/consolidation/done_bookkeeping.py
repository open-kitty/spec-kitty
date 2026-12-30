"""Done/approved bookkeeping for the merge seam.

Mission #2057 (decompose ``cli/commands/merge.py``) — IC-08 / WP08.

Done/approved transition emission, the canonical / target-branch done asserts,
the resume reconcile, and the per-WP recording loop moved out of the command
shim. ``_mark_wp_merged_done`` (CC22) and ``_assert_merged_wps_done_on_target``
(CC16) were decomposed into focused helpers (each <= 15 CC, FR-005) preserving
the PLANNED-fallback / force-done / dedup branching exactly. ``_mark_wp_merged_done``
is the per-WP step of the recording loop. One-way import: this module never imports the
command shim.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

import typer

from specify_cli.cli.console import console
from specify_cli.core.git_ops import run_command
from specify_cli.consolidation._constants import logger
from specify_cli.consolidation.lost_window_attestation import LostWindowAttestation
from specify_cli.consolidation.state import ConsolidationState, save_state
from specify_cli.lanes.single_branch_landing import is_single_branch_meta, stored_mission_meta
from specify_cli.status import MERGE_ACTOR, Standing, build_system_actor, is_finished, recorded_standing, will_not_land
from mission_runtime import MissionArtifactKind, placement_seam

if TYPE_CHECKING:
    from mission_runtime import OwnedCheckout
    from runtime.next.lifecycle_definition import RecordedLifecycle
    from specify_cli.status import DoneEvidence, EventStream, StatusSnapshot
    from specify_cli.status.read_surface import StatusReadSurface
    from specify_cli.status import Incorporation


def _current_status(repo_root: Path, mission_slug: str, owned: OwnedCheckout | None) -> StatusSnapshot:
    """The Mission's status through the read door (the owned checkout's own surface when *owned*)."""
    from specify_cli.status import materialize_status, resolve_status_read

    return materialize_status(resolve_status_read(repo_root, mission_slug, owned=owned))


def current_wp_rows(repo_root: Path, mission_slug: str) -> Mapping[str, Mapping[str, Any]]:
    """Each work package's status row as the ledger holds it now; a status that cannot be read is refused."""
    rows: Mapping[str, Mapping[str, Any]] = _current_status(repo_root, mission_slug, None).work_packages
    return rows


def acceptably_canceled_wp_ids(repo_root: Path, mission_slug: str, *, owned: OwnedCheckout | None = None) -> set[str]:
    """The work packages this consolidation leaves out: their work ended without landing, and an operator gave the reason.

    The one authority for that exclusion (FR-004 / FR-009): the run's ``all_wp_ids``, the landing
    bookkeeping and the claim all read it. The Mission's recorded lifecycle decides which states end work
    without landing it (``status.standing.will_not_land``); no state name does. One that does not say why it
    ended is not returned, so it still fails the readiness check.

    Leaving a work package out says nothing about its commits: the claim judges those, and refuses a
    branch that still holds work whose state does not declare it excluded (Charter ADR-0099, decision 3).

    A status that cannot be read is refused, never "nothing is left out": the kept-out work of a
    mixed lane would then land. With *owned* (``accept --owned-checkout``) the status is read from the
    owned checkout's own surface, because the repository root does not hold an owned-only Mission.
    """
    snapshot = _current_status(repo_root, mission_slug, owned)
    return {wp_id for wp_id, row in snapshot.work_packages.items() if will_not_land(row) and is_finished(row)}


#: ``MERGE_ACTOR`` (the identity every merge-time bookkeeping write records, #6722) is
#: defined in ``specify_cli.status.actor`` and re-exported here; the write and the
#: done-write refusal probe build their actor from that one value.


def _resolve_merge_actor(repo_root: Path) -> str:
    """Resolve the actor identity for merge-time audit records.

    Priority: SPEC_KITTY_AGENT env var -> git config user.name ->
    GIT_AUTHOR_NAME -> USER/USERNAME. Falls back to ``<unknown>`` only if
    every source is empty, which should not happen in a properly
    configured environment. This mirrors the resolver pattern used by
    _merge_actor in scripts/tasks/tasks_cli.py so override audit records
    carry a real identity instead of <unknown>.
    """
    agent_env = os.environ.get("SPEC_KITTY_AGENT")
    if agent_env and agent_env.strip():
        return agent_env.strip()
    try:
        ret, out, _err = run_command(["git", "config", "user.name"], capture=True, cwd=repo_root)
        if ret == 0 and out and out.strip():
            return str(out).strip()
    except Exception:  # noqa: BLE001, S110 — actor resolution must never break merge
        pass
    # Final-tier fallback: environment username. Comment preserved deliberately
    # because reviewers ask why this exists — see Fix 2 / FR-008 post-merge follow-up.
    return os.environ.get("GIT_AUTHOR_NAME") or os.environ.get("USER") or os.environ.get("USERNAME") or "<unknown>"


def _accepting_reviewer(event_stream: EventStream, wp_id: str, accepted_state: str) -> str:
    """The reviewer the landing's evidence names: the actor of *wp_id*'s latest move into *accepted_state*.

    Never the snapshot ``agent`` slot: that is the claim holder, i.e. the implementer, and
    every claim path fills it (#5781), so reading it would record a work package's
    implementer as its own reviewer. ``unknown`` when no acceptance is on the log, or when the
    latest one was recorded by a migration (``migration:*``): a migration restamps states and
    never reviews, so it is not named as the reviewer and no earlier acceptance stands in for it.
    """
    from specify_cli.status import actor_identity_str, is_migration_actor

    for event in reversed(event_stream.transitions):
        if event.wp_id == wp_id and str(event.to_lane) == accepted_state:
            if is_migration_actor(event.actor):
                return "unknown"
            return actor_identity_str(event.actor) or "unknown"
    return "unknown"


def _resolve_snapshot_done_evidence(
    state: Mapping[str, Any] | None,
    wp_id: str,
) -> DoneEvidence | None:
    """Build DoneEvidence from the reduced-snapshot ``review`` slot, else None.

    IC-04 / FR-006 / D-05: the event-sourced replacement for the deleted
    frontmatter done-evidence synthesis. The reviewer identity comes from the
    reduced snapshot's ``review.actor`` (the backfill seeds the historical
    approval there) — never the frontmatter reviewer field. Consumes the shared
    review-slot reader (``status.resolve_snapshot_review``) so the merge gate and
    the CLI interpret the slot identically (D-14). A WP with no ``review`` slot —
    or a slot carrying an empty ``actor`` — yields ``None`` (treated as absent),
    so the caller falls through to the lane-approved evidence.
    """
    from specify_cli.status import (
        APPROVED,
        DoneEvidence,
        ReviewApproval,
        review_override_of,
    )

    override = review_override_of(state)
    if override is None:
        return None
    reviewer = override.actor.strip()
    if not reviewer:
        return None
    return DoneEvidence(
        review=ReviewApproval(
            reviewer=reviewer,
            verdict=APPROVED,
            reference=f"snapshot-review:{wp_id}",
        )
    )


def _resolve_wp_path(primary_feature_dir: Path, wp_id: str) -> Path | None:
    """Return the first ``tasks/<wp_id>*.md`` path, or None when absent."""
    for candidate in sorted((primary_feature_dir / "tasks").glob(f"{wp_id}*.md")):
        if candidate.exists():
            return candidate
    return None


def land_edge_leaving(lifecycle: RecordedLifecycle, state: str) -> tuple[str, str] | None:
    """The one land-carrying edge of *lifecycle* that leaves *state*; ``None`` when none, or more than one, does.

    Read from the recorded lifecycle (Operator ruling, 28 Dec 2026): consolidation executes
    the ``land`` of the edges it traverses, and no state name decides which those are. The
    done bookkeeping takes this edge, and the preflight checks the same one.
    """
    edges = [edge for edge in lifecycle.land_edges() if edge[0] == state]
    return edges[0] if len(edges) == 1 else None


def _mark_wp_merged_done(
    repo_root: Path,
    mission_slug: str,
    wp_id: str,
    target_branch: str,
    attestation: LostWindowAttestation = LostWindowAttestation(),
    incorporation: Incorporation | None = None,
) -> None:
    """Record the landing of a merged WP along the land-carrying edge its recorded lifecycle declares.

    The move is the one such edge that leaves the WP's state, into whichever state its author
    named, and *incorporation* (this consolidation's) is what executes its ``land``
    (``transition_action_executor``). Several WPs landed by one consolidation all name that
    one incorporation. The preflight refused every state no single such edge leaves
    (``preflight.refuse_unexecutable_land_actions``), so meeting one here is only warned about:
    the landing check that follows fails the run.

    *attestation* is the run's ``--attest-lost-window`` request; the landing move of a work package it names carries it.

    A WP whose current state is already landed is skipped, so that retries are idempotent.
    """
    # FR-003 (#2185): the WP markdown lives under ``tasks/`` (WORK_PACKAGE_TASK,
    # PRIMARY-partition) on the PRIMARY checkout post-#2106. Route by kind so the WP
    # file lookup resolves the durable PRIMARY home regardless of topology — the
    # kind-aware seam folds PRIMARY-partition reads onto the topology-blind primary
    # dir, so it does NOT route to the STATUS-only ``-coord`` husk (which carries
    # status files but no task markdown). This is the canonical seam the rest of the
    # planning reads use; the historical "do not use the read-path resolver" comment
    # predated the kind-aware split and was self-contradicting. The status-transactional
    # legs below keep this same meta-bearing PRIMARY dir (they resolve/commit to the
    # coordination branch internally — they must NOT be handed the coord worktree dir).
    primary_feature_dir = placement_seam(repo_root, mission_slug).read_dir(MissionArtifactKind.WORK_PACKAGE_TASK)
    wp_path = _resolve_wp_path(primary_feature_dir, wp_id)
    if wp_path is None:
        console.print(f"[yellow]Warning:[/yellow] Could not locate WP file for {wp_id}; skipping merge-complete status update.")
        return

    # Transactional status helpers receive the primary meta-bearing feature
    # dir so they can resolve/commit to the coordination branch. Passing the
    # coord worktree dir loses meta in status-only coord worktrees and degrades
    # writes into local, non-durable file edits. The annotation-aware
    # transactional read below performs the authoritative status validation
    # without requiring a coordination worktree to be materialized.
    feature_dir = primary_feature_dir
    from specify_cli.coordination.status_transition import (
        emit_status_transition_transactional,
        read_event_stream_transactional,
        read_current_wp_state_transactional,
    )
    from specify_cli.status import (
        APPROVED,
        DoneEvidence,
        ReviewApproval,
        TransitionError,
        TransitionRequest,
        mission_lifecycle,
        wp_snapshot_state,
    )

    row = wp_snapshot_state(feature_dir, wp_id)
    # Dedup guard (retry idempotence): the WP's CURRENT state is already landed.
    # Deliberately not "a landing exists anywhere in its history" (#5046 landing,
    # FR-011 recovery; Refs #4967 (partial)): a WP whose landing was recorded by a
    # consolidation whose gate then FAILed, and afterwards reopened for governed
    # rework, must be recorded landed again once its rework is re-merged.
    if recorded_standing(row) is Standing.LANDED:
        return

    event_stream = read_event_stream_transactional(
        feature_dir=feature_dir,
        mission_slug=mission_slug,
        repo_root=repo_root,
    )
    lane = read_current_wp_state_transactional(
        feature_dir=feature_dir,
        mission_slug=mission_slug,
        wp_id=wp_id,
        repo_root=repo_root,
    ).lane
    lifecycle = mission_lifecycle(primary_feature_dir)
    edge = land_edge_leaving(lifecycle, lane.value) if lifecycle is not None else None
    if edge is None:
        console.print(f"[yellow]Warning:[/yellow] {wp_id} is in '{lane.value}', and no single land-carrying edge of its lifecycle leaves it; not landed.")
        return

    # IC-04 / FR-006 / C-001 / D-05: the snapshot ``review`` slot is the event-sourced
    # evidence source. A WP with no review slot names the actor of its latest acceptance.
    evidence = _resolve_snapshot_done_evidence(row, wp_id) or DoneEvidence(
        review=ReviewApproval(
            reviewer=_accepting_reviewer(event_stream, wp_id, edge[0]),
            verdict=APPROVED,
            reference=f"lane-approved:{wp_id}",
        )
    )

    try:
        # WP07 / FR-008: tag the done transition with merge_phase=lane_integrated
        # so consumers can audit which WPs were integrated via the two-stage
        # merge pipeline (lane -> coordination branch -> target branch) and
        # which target branch they landed on. The transition is emitted once
        # per WP after Stage 1 (lane->coord) completes and before Stage 2
        # (coord->target) runs the post-merge bookkeeping.
        #
        # #7354: that record is only honest on a lane topology. A
        # ``single_branch`` Mission runs its WPs on the write checkout
        # (``execution_mode: direct_repo``) and integrates no lanes, so its
        # done event must state what actually happened — no lane integration —
        # instead of carrying a ``lane_integrated`` + ``worktree`` audit stamp
        # for a merge that never happened.
        direct_repo = is_single_branch_meta(stored_mission_meta(repo_root, mission_slug))
        emit_status_transition_transactional(
            TransitionRequest(
                feature_dir=feature_dir,
                mission_slug=mission_slug,
                wp_id=wp_id,
                to_lane=edge[1],
                actor=build_system_actor(MERGE_ACTOR),
                reason=(f"{wp_id} landed on {target_branch} (single_branch, no lane consolidation)" if direct_repo else f"Merged {wp_id} into {target_branch}")
                + attestation.reason_suffix(wp_id),
                incorporation=incorporation,
                evidence=evidence.to_dict(),
                workspace_context=f"merge:{repo_root}",
                repo_root=repo_root,
                execution_mode="direct_repo" if direct_repo else "worktree",
                policy_metadata={
                    "merge_phase": "direct_repo" if direct_repo else "lane_integrated",
                    "target_branch": target_branch,
                    **attestation.policy_metadata(wp_id),
                },
            ),
        )
    except TransitionError as exc:
        console.print(f"[yellow]Warning:[/yellow] Failed to record the landing of {wp_id}: {exc}")
        return
    if wp_id in attestation.wp_ids:
        console.print(f"[yellow]⚠️  Operator attestation recorded for the lost work window of {wp_id} by {attestation.actor}:[/yellow] {attestation.reason.strip()}")


def _wps_not_landed(surface: StatusReadSurface, wp_ids: list[str]) -> list[str]:
    """``<wp>=<state>`` for every WP of *wp_ids* that *surface* does not show landed.

    A WP with no event reads ``uninitialized`` (the unseeded sentinel), never landed.
    """
    from specify_cli.status import Lane, materialize_status

    work_packages = materialize_status(surface).work_packages
    incomplete: list[str] = []
    for wp_id in wp_ids:
        row = work_packages.get(wp_id)
        if recorded_standing(row) is not Standing.LANDED:
            incomplete.append(f"{wp_id}={row.get('lane', Lane.GENESIS) if row is not None else Lane.UNINITIALIZED}")
    return incomplete


def _assert_merged_wps_landed(
    repo_root: Path,
    mission_slug: str,
    wp_ids: list[str],
) -> None:
    """Fail the merge if the ledger does not show every merged WP landed."""
    from specify_cli.status import CoreReadCode, StatusReadRefused, StoreError, resolve_status_read

    # Read through the one status read door, so reads are on the same side as
    # the writes in _mark_wp_merged_done (fixes coordination-branch divergence).
    surface = resolve_status_read(repo_root, mission_slug)

    try:
        incomplete = _wps_not_landed(surface, wp_ids)
    except StoreError as exc:
        if isinstance(exc, StatusReadRefused) and exc.code is CoreReadCode.LEDGER_NOT_FOUND:
            console.print(
                "[red]Error:[/red] Post-merge status validation could not run: "
                f"{mission_slug} has no status ledger. Code was integrated, but the landing of its work packages cannot be confirmed."
            )
        else:
            console.print(f"[red]Error:[/red] Post-merge status validation failed: could not read the status of {mission_slug} ({exc})")
        raise typer.Exit(1) from exc

    if incomplete:
        console.print("[red]Error:[/red] Post-merge status validation failed: the Mission's ledger does not show these merged work packages landed.")
        console.print(f"  Offending WPs: {', '.join(incomplete)}")
        raise typer.Exit(1)


def _durably_landed(*, repo_root: Path, mission_slug: str, candidate_wps: list[str]) -> list[str]:
    """The WPs among *candidate_wps* the Mission's ledger shows landed now; none when the Mission cannot be resolved.

    A refused read raises: it is never an empty history (FR-004).
    """
    from specify_cli.status import materialize_status, resolve_status_read

    try:
        surface = resolve_status_read(repo_root, mission_slug)
    except Exception:  # noqa: BLE001 — unresolvable Mission: nothing is confirmed, so every landing is recorded again
        return []
    rows = materialize_status(surface).work_packages
    return [wp_id for wp_id in candidate_wps if recorded_standing(rows.get(wp_id)) is Standing.LANDED]


def _reconcile_completed_wps_for_resume(*, mission_slug: str, merge_state: ConsolidationState, repo_root: Path) -> set[str]:
    """Return the completed WPs the Mission's ledger still shows landed.

    FR-007: ``ConsolidationState.completed_wps`` is an advisory hint only. The authority
    for resume progress is the Mission's ledger (:func:`_durably_landed`). A completion the
    ledger does not confirm is dropped, so the retry records the landing instead of skipping the
    WP and failing validation.

    The check reads the WP's CURRENT state, never "a landing exists somewhere in its history"
    (#5046 landing, FR-011 recovery): a WP landed by a consolidation whose gate then FAILed, and
    afterwards reopened for governed rework, is no longer landed. Skipping it would fail
    post-merge validation forever, so the documented FAIL recovery ("revert through a
    surviving WP, re-run") could never succeed.
    """
    if not merge_state.completed_wps:
        return set()

    confirmed = _durably_landed(repo_root=repo_root, mission_slug=mission_slug, candidate_wps=merge_state.completed_wps)
    if len(confirmed) != len(merge_state.completed_wps):
        dropped = sorted(set(merge_state.completed_wps) - set(confirmed))
        logger.info(
            "Recording again the landing of WPs whose resume state outlived the ledger's evidence: %s",
            ", ".join(dropped),
        )
        merge_state.completed_wps = confirmed
        save_state(merge_state, repo_root)
    return set(confirmed)


def _record_merged_wps_done_for_merge(
    *,
    main_repo: Path,
    mission_slug: str,
    lanes_manifest: object,
    target_branch: str,
    merge_state: ConsolidationState,
    all_wp_ids: list[str],
    attestation: LostWindowAttestation = LostWindowAttestation(),
    incorporation: Incorporation | None = None,
) -> None:
    """Record the landing of every merged WP and check the ledger shows it.

    *incorporation* is this consolidation's: the one landing that executes the ``land``
    action of every WP's land-carrying edge taken here (``_mark_wp_merged_done``).
    """
    console.print("  [dim]Recording the landing of merged work packages...[/dim]")
    completed_set = _reconcile_completed_wps_for_resume(
        mission_slug=mission_slug,
        merge_state=merge_state,
        repo_root=main_repo,
    )
    # FR-004 / FR-009: a WP whose work ended without landing takes no land edge here. Its
    # record is untouched: the WP is skipped, not moved.
    excluded_canceled = acceptably_canceled_wp_ids(main_repo, mission_slug)
    for lane in lanes_manifest.lanes:  # type: ignore[attr-defined]
        for wp_id in lane.wp_ids:
            if wp_id in excluded_canceled:
                console.print(f"  [dim]Skipping {wp_id} (its work ended without landing)[/dim]")
                continue
            if wp_id in completed_set:
                console.print(f"  [dim]Skipping {wp_id} (already recorded as landed)[/dim]")
                continue

            merge_state.set_current_wp(wp_id)
            save_state(merge_state, main_repo)

            _mark_wp_merged_done(main_repo, mission_slug, wp_id, target_branch, attestation, incorporation)

            merge_state.mark_wp_complete(wp_id)
            save_state(merge_state, main_repo)
            completed_set.add(wp_id)

    _assert_merged_wps_landed(main_repo, mission_slug, all_wp_ids)


__all__ = [
    "acceptably_canceled_wp_ids",
    "current_wp_rows",
    "_resolve_merge_actor",
    "_record_merged_wps_done_for_merge",
]
