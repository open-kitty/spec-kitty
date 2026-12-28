"""Mission-corpus walk helpers and the WP-status backfill writer (#5579).

The runtime-state backfill this module was named for (frontmatter and checkbox state
seeded as events, verified, then stamped as ``status_phase``) is retired. What remains is
the containment-checked ``kitty-specs/`` walk that ``migrate backfill-wp-status`` and
``migrate backfill-verdict-provenance`` share, and the only writer of the WP-status
backfill, whose planner (``wp_status_backfill``) is pure.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    pass

from specify_cli.context.mission_resolver import (
    is_kitty_specs_residue,
    probe_tracked_mission_paths,
    residue_notice,
)
from specify_cli.core.paths import assert_safe_path_segment
from specify_cli.core.utils import ensure_within_any
from specify_cli.status import (
    feature_status_lock,
    mission_lock_key,
    read_event_stream,
)
from specify_cli.status._unsafe import append_event_stream_atomic_verified
from specify_cli.workspace import canonicalize_feature_dir
from specify_cli.workspace.root_resolver import resolve_status_lock_root

from .snapshot_refresh import MISSION_STATUS_ERRORS, refresh_snapshot_if_present
from .wp_status_backfill import COORD_SURFACE_LIVE, WpStatusPlan, coordination_surface_is_live, plan_wp_status_backfill

logger = logging.getLogger(__name__)


class MissionSelectorRejectedError(ValueError):
    """The ``--mission`` selector is unsafe or names a Mission directory outside ``kitty-specs/``.

    A :class:`ValueError` subclass so existing ``except ValueError`` callers keep
    working, but distinct so the CLI maps *only* a selector refusal -- never an
    unrelated ``ValueError`` raised by the planner -- to ``MISSION_SELECTOR_REJECTED``.
    """


def _mission_dirs(repo_root: Path, mission_slug: str | None) -> list[Path]:
    """Return the contained mission directories a corpus walk should visit.

    The one containment rule of the corpus walks (``ensure_within_any`` under ``kitty-specs/``, a safe-segment selector,
    symlink escapes skipped or refused). An absent ``kitty-specs/`` or an unknown
    slug yields an empty list (with a warning), never an error.

    A ``kitty-specs/`` child that is residue, not a Mission (#6669), is left out
    of the walk, whether found by the scan or named by *mission_slug*. The git
    ``tracked`` set is computed once per walk. The skip is logged through
    ``residue_notice`` (INFO); the per-Mission result types are unchanged
    (additive-only JSON). ``migrate backfill-wp-status`` names the skipped
    folders itself, through :func:`residue_mission_dirs`.
    """
    missions, residue = _partition_mission_dirs(repo_root, mission_slug)
    for folder in residue:
        logger.info("Skipping %s", residue_notice(f"kitty-specs/{folder.name}"))
    return missions


def walked_mission_dirs(repo_root: Path) -> list[Path]:
    """Return the ``kitty-specs/`` Missions a corpus walk visits, without logging (#5875, D6).

    The same containment and write-seam residue rule (:func:`is_kitty_specs_residue`)
    as :func:`_mission_dirs`, so a CLI that validates a selector or a manifest
    against it agrees with the walk: a tracked ``spec.md``-only folder that
    Mission selection does not list is still a Mission here. Reads only.
    """
    return _partition_mission_dirs(repo_root, None)[0]


def residue_mission_dirs(repo_root: Path, mission_slug: str | None) -> list[Path]:
    """Return the ``kitty-specs/`` residue folders a corpus walk leaves untouched (#6669).

    The complement of :func:`_mission_dirs` under the same containment and residue
    rule (one probe of the tracked paths), so a CLI can name what the walk skipped.
    Reads only; never logs.
    """
    return _partition_mission_dirs(repo_root, mission_slug)[1]


def _partition_mission_dirs(repo_root: Path, mission_slug: str | None) -> tuple[list[Path], list[Path]]:
    """Split the contained ``kitty-specs/`` children into ``(missions, residue)``."""
    kitty_specs = repo_root / "kitty-specs"
    if not kitty_specs.is_dir():
        logger.warning("kitty-specs/ not found at %s", repo_root)
        return [], []

    if mission_slug is not None:
        try:
            assert_safe_path_segment(mission_slug)
        except ValueError as exc:
            raise MissionSelectorRejectedError(str(exc)) from exc
        if not (kitty_specs / mission_slug).is_dir():
            logger.warning("No mission directory found for slug %r", mission_slug)
            return [], []
        selected = kitty_specs / mission_slug
        try:
            contained = ensure_within_any(selected, roots=[kitty_specs])
        except ValueError as exc:
            raise MissionSelectorRejectedError(f"Mission directory resolves outside kitty-specs: {selected}") from exc
        return _without_residue([contained], repo_root)

    candidates: list[Path] = []
    for entry in sorted(kitty_specs.iterdir()):
        if not entry.is_dir():
            continue
        try:
            candidates.append(ensure_within_any(entry, roots=[kitty_specs]))
        except ValueError:
            logger.warning(
                "Skipping mission directory that resolves outside kitty-specs: %s",
                entry,
            )
    return _without_residue(candidates, repo_root)


def _without_residue(mission_dirs: list[Path], repo_root: Path) -> tuple[list[Path], list[Path]]:
    """Split *mission_dirs* into ``(kept, residue)``, probing git once for the whole walk."""
    tracked = probe_tracked_mission_paths(repo_root)
    kept: list[Path] = []
    residue: list[Path] = []
    for mission_dir in mission_dirs:
        if is_kitty_specs_residue(mission_dir, repo_root=repo_root, tracked=tracked):
            residue.append(mission_dir)
        else:
            kept.append(mission_dir)
    return kept, residue


@dataclass(frozen=True)
class WpStatusBackfillResult:
    """Per-mission result from :func:`apply_wp_status_backfill`.

    Counts are **events** (a finished Mission's WP contributes a ``planned`` seed
    and a forced ``done``).

    Attributes:
        feature_dir: Canonicalized mission directory the run targeted.
        slug: Directory name used as the mission slug.
        seeded: Events appended this run (0 on dry-run, on a no-op, on error).
        would_seed: New events the plan holds after id-dedupe (also set when written).
        files_only: WP ids with a file but no lane events, sorted.
        snapshot_only: WP ids in the snapshot without a file, sorted (reported only).
        malformed: ``tasks/`` file names skipped for unusable frontmatter.
        terminal_reason: Evidence cited for the forced ``done`` events, if any.
        status_json_refreshed: ``status.json`` was regenerated (only if it existed).
        refresh_error: ``status.json`` regeneration failed AFTER a successful append.
            The events are durable, so this is a warning, never an ``error``.
        skip_reason: Why nothing was written, when that is not an error
            (``COORD_SURFACE_LIVE`` for a refused live-coordination Mission).
        error: Unrecoverable per-mission error text (the plan or the append failed), else ``None``.
    """

    feature_dir: Path
    slug: str
    seeded: int = 0
    would_seed: int = 0
    files_only: tuple[str, ...] = ()
    snapshot_only: tuple[str, ...] = ()
    malformed: tuple[str, ...] = ()
    terminal_reason: str | None = None
    status_json_refreshed: bool = False
    refresh_error: str | None = None
    skip_reason: str | None = None
    error: str | None = None


def _wp_status_result(plan: WpStatusPlan, feature_dir: Path, **fields: Any) -> WpStatusBackfillResult:
    """Build a result carrying the plan's gap and evidence plus per-outcome *fields*."""
    return WpStatusBackfillResult(
        feature_dir=feature_dir,
        slug=plan.slug,
        files_only=tuple(sorted(plan.gap.files_only)),
        snapshot_only=tuple(sorted(plan.gap.snapshot_only)),
        malformed=plan.gap.malformed,
        terminal_reason=plan.evidence.description if plan.evidence is not None else None,
        **fields,
    )


def apply_wp_status_backfill(
    feature_dir: Path,
    *,
    dry_run: bool = False,
    evidence: Mapping[str, str] | None = None,
) -> WpStatusBackfillResult:
    """Seed the lane events a Mission's WP files lack, so the snapshot counts them.

    Plans with :func:`~specify_cli.migration.wp_status_backfill.plan_wp_status_backfill`
    and appends under the mission status lock, with id-dedupe and one
    ``append_event_stream_atomic_verified`` call.
    The write target is ``canonicalize_feature_dir(feature_dir)``: a Mission whose
    coordination branch is gone degrades to the PRIMARY-partition directory and no
    branch is ever minted. A Mission whose status surface is a **live**
    coordination surface (:func:`~specify_cli.migration.wp_status_backfill.coordination_surface_is_live`)
    is refused with ``skip_reason`` ``COORD_SURFACE_LIVE``: the PRIMARY-partition
    log is not its authority, so nothing is planned or written (not even on
    dry-run). The event log is created when absent. ``status.json`` is
    regenerated only if it already exists.

    Args:
        feature_dir: kitty-specs mission directory (canonicalized here).
        dry_run: Report the plan; write nothing.
        evidence: Optional evidence manifest ``{mission slug: reason}`` marking a
            Mission finished when ``meta.json`` carries no ``merged_at`` /
            ``accepted_at``.

    Returns:
        A :class:`WpStatusBackfillResult`; never raises for a per-mission store
        or IO failure (reported in ``error``).
    """
    feature_dir = canonicalize_feature_dir(feature_dir)
    slug = feature_dir.name
    if not (feature_dir / "tasks").is_dir():
        return WpStatusBackfillResult(feature_dir=feature_dir, slug=slug, skip_reason="no tasks/ directory")
    # Before the lock: the liveness probe may run git, which the locked section avoids.
    refused, probed = _refused_for_live_coordination(feature_dir)
    if refused:
        return WpStatusBackfillResult(feature_dir=feature_dir, slug=slug, skip_reason=COORD_SURFACE_LIVE)
    lock_root = resolve_status_lock_root(feature_dir, None)
    try:
        with feature_status_lock(lock_root, mission_lock_key(feature_dir, repo_root=lock_root)):
            return _apply_wp_status_backfill_locked(feature_dir, dry_run=dry_run, evidence=evidence, coord_probed=probed)
    except MISSION_STATUS_ERRORS as exc:
        return WpStatusBackfillResult(feature_dir=feature_dir, slug=slug, error=f"{type(exc).__name__}: {exc}")


def _refused_for_live_coordination(feature_dir: Path) -> tuple[bool, bool]:
    """Return ``(refuse, probed)``: whether *feature_dir* has WPs to seed AND a live coordination surface.

    The liveness probe can cost a remote lookup per Mission (a deleted coordination
    branch falls through to the remote-ref primitive), so it only runs for a Mission
    that actually has a WP file the snapshot lacks; a Mission with nothing to seed
    is reported by the normal path without touching git (``probed`` is ``False``).
    An unreadable log or a corrupt ``meta.json`` is left to the locked path, which
    reports it as the Mission's error. This pre-lock verdict can go stale, so the
    locked section re-checks whenever it finds work and ``probed`` is ``False``.
    """
    try:
        needs_seeding = bool(plan_wp_status_backfill(feature_dir).gap.files_only)
    except MISSION_STATUS_ERRORS:
        return False, False
    if not needs_seeding:
        return False, False
    return coordination_surface_is_live(feature_dir), True


def _apply_wp_status_backfill_locked(
    feature_dir: Path,
    *,
    dry_run: bool,
    evidence: Mapping[str, str] | None,
    coord_probed: bool,
) -> WpStatusBackfillResult:
    """Plan, dedupe against the log, and append; caller holds the status lock.

    *coord_probed* says the pre-lock liveness probe already ran and cleared the
    Mission. When it did not (the pre-lock plan was empty, e.g. a WP file landed
    or the log changed before the lock was taken), a non-empty locked plan is
    probed here, so no seed is ever appended without a liveness verdict.
    """
    plan = plan_wp_status_backfill(feature_dir, manifest=evidence)
    stream = read_event_stream(feature_dir)
    existing_ids = {event.event_id for event in (*stream.transitions, *stream.annotations)}
    new_events = [event for event in plan.events if event.event_id not in existing_ids]

    if not new_events:
        return _wp_status_result(plan, feature_dir, skip_reason="nothing new to seed (idempotent)")
    if not coord_probed and coordination_surface_is_live(feature_dir):
        return WpStatusBackfillResult(feature_dir=feature_dir, slug=plan.slug, skip_reason=COORD_SURFACE_LIVE)
    if dry_run:
        return _wp_status_result(plan, feature_dir, would_seed=len(new_events), skip_reason="dry-run (no write)")

    append_event_stream_atomic_verified(feature_dir, new_events)
    logger.info("Seeded %d WP-status event(s) for %s", len(new_events), plan.slug)
    refreshed, refresh_error = refresh_snapshot_if_present(feature_dir)
    return _wp_status_result(
        plan,
        feature_dir,
        seeded=len(new_events),
        would_seed=len(new_events),
        status_json_refreshed=refreshed,
        refresh_error=refresh_error,
    )


def apply_wp_status_backfill_repo(
    repo_root: Path,
    *,
    mission: str | None = None,
    dry_run: bool = False,
    evidence: Mapping[str, str] | None = None,
) -> list[WpStatusBackfillResult]:
    """Walk ``kitty-specs/`` and apply :func:`apply_wp_status_backfill` per mission.

    The ``_mission_dirs`` containment rule applies: a safe-segment selector, ``ensure_within_any`` under
    ``kitty-specs/``, escapes skipped (walk) or refused (selector).

    Args:
        repo_root: Absolute path to the repository root.
        mission: Scope the walk to this mission directory name.
        dry_run: Report plans; write nothing.
        evidence: Evidence manifest ``{mission slug: reason}``.

    Returns:
        One :class:`WpStatusBackfillResult` per mission directory visited.
    """
    return [apply_wp_status_backfill(feature_dir, dry_run=dry_run, evidence=evidence) for feature_dir in _mission_dirs(repo_root, mission)]


__all__ = [
    "MissionSelectorRejectedError",
    "WpStatusBackfillResult",
    # ``apply_wp_status_backfill`` (the per-mission engine) is deliberately NOT exported: the
    # only public entry is the containment-checked repo walk below, which is what the CLI
    # calls. The dead-symbol gate requires an ``__all__`` name to have a caller outside this
    # module; the engine's single caller is that walk (an intra-module reference).
    "apply_wp_status_backfill_repo",
]
