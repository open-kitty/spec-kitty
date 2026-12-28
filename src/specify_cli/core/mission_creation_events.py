"""Creation lifecycle events and the coordination status-surface seed.

Moved from ``mission_creation.py`` (#5634); reshaped by the decision-core and seam
cleanups. ``mission_creation`` re-exports every name defined here. A call to a name
tests patch on ``mission_creation``, or to a function another ``mission_creation*``
module owns, goes through a lazy in-function
``from specify_cli.core import mission_creation as _mc`` import (never at module scope).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mission_runtime import (
    MissionArtifactKind,
    MissionTopology,
    WriteLocation,
    placement_seam,
)
from specify_cli.core.mission_creation_decisions import (
    is_coordination_routed,
)
from specify_cli.core.owned_mission import OwnedCreateRoot
from specify_cli.core.mission_creation_errors import CoordCreateEventsCommitError, MissionCreationError
from specify_cli.core.mission_creation_identity import _Purpose
from specify_cli.core.mission_creation_meta import _META_KEY_CREATED_AT, _META_KEY_MISSION_TYPE, _MetaBuild
from specify_cli.core.mission_creation_rollback import CreateRollbackJournal, _CoordCreateRollbackContext

logger = logging.getLogger("specify_cli.core.mission_creation")


def _emit_create_events(
    *,
    feature_dir: Path,
    mission_slug_formatted: str,
    meta: dict[str, Any],
    planning_branch: str,
    resolved_root: Path,
    write_root: Path,
    purpose: _Purpose,
    normalized_friendly_name: str,
    spec_file: Path,
) -> None:
    """Write ``MissionCreated`` then ``SpecifyStarted`` to the Mission's ledger.

    ``MissionCreated`` is the one write that starts the ledger (FR-004), addressed by the
    ``mission_id`` and the definition ``feature_dir`` already records. It runs before the create's
    commits, so a create whose commit then fails and keeps its scaffold is resumable (#7494); a
    create rolled back after it leaves a ledger no local Mission names (its rows cannot be taken
    back). A refused or failed write fails the create (:class:`MissionCreationError`).
    ``SpecifyStarted`` (#1067) is best-effort, as before: the specify phase entry point.
    """
    from specify_cli.core import mission_creation as _mc
    from specify_cli.status import SPECIFY_STARTED, _resolve_local_actor, emit_artifact_phase, emit_mission_created

    creation_actor = _resolve_local_actor()
    try:
        payload = _mc.build_mission_created_payload(
            mission_slug=mission_slug_formatted,
            mission_number=None,
            mission_type=str(meta[_META_KEY_MISSION_TYPE]),  # set at create from the recorded definition
            target_branch=planning_branch,
            wp_count=0,
            friendly_name=normalized_friendly_name,
            purpose_tldr=purpose.tldr,
            purpose_context=purpose.context,
            created_at=str(meta[_META_KEY_CREATED_AT]) if meta.get(_META_KEY_CREATED_AT) else None,
            actor=creation_actor,
        )
        emit_mission_created(feature_dir, resolved_root, payload, actor=creation_actor)
    except Exception as _created_exc:  # noqa: BLE001 -- every failure of the ledger-starting write fails the create by name
        raise MissionCreationError(
            f"MissionCreated could not be recorded for {mission_slug_formatted!r}, so the Mission has no ledger: {_created_exc}"
        ) from _created_exc

    try:
        emit_artifact_phase(
            feature_dir,
            resolved_root,
            event_type=SPECIFY_STARTED,
            mission_slug=mission_slug_formatted,
            actor="spec-kitty mission create",
            artifact_path=(str(spec_file.relative_to(write_root)) if spec_file.is_relative_to(write_root) else "spec.md"),
        )
    except Exception as _phase_evt_exc:  # noqa: BLE001
        logger.debug("SpecifyStarted was not recorded for %s: %s", mission_slug_formatted, _phase_evt_exc)


def _commit_coord_create_events(
    resolved_root: Path,
    mission_slug_formatted: str,
    mission_id: str,
    status_dir: Path,
) -> None:
    """Commit the coordination surface's status log onto the coordination branch at create (T031/D6/D4).

    The creation rows themselves go to the Mission's ledger (:func:`_emit_create_events`); this
    commit gives the coordination branch its (empty) ``status.events.jsonl`` from birth, as the
    target scaffold does for a topology without one. Runs UNCONDITIONALLY for every
    coordination-routed create, even when the target scaffold commit is a disclosed bootstrap skip
    (T032, FR-002a). Raises (never silently swallows) on anything but a genuine commit or a benign
    already-committed no-op, so the outer failure-atomic wrapper's rollback
    (:func:`_rollback_coordination_surface`) runs.

    Carries the ONE shared seed-marker trailer (``COORD_SEED_TRAILER``, D4), so a coordination
    branch this create minted is post-fix from birth and is never later mistaken for one needing
    the pre-fix carry-over seed (``coord_seed.coord_branch_is_post_fix``).
    """
    from specify_cli.coordination.commit_outcome import STATUS_COMMITTED, STATUS_UNCHANGED
    from specify_cli.coordination.commit_router import commit_for_mission
    from specify_cli.coordination.coord_seed import COORD_SEED_TRAILER
    from specify_cli.git.protection_policy import ProtectionPolicy

    log = status_dir / "status.events.jsonl"
    log.touch(exist_ok=True)
    policy = ProtectionPolicy.resolve_for_mission(resolved_root, mission_slug_formatted)
    message = f"chore({mission_slug_formatted}): record mission creation\n\n{COORD_SEED_TRAILER}: {mission_id}"
    result = commit_for_mission(
        resolved_root,
        mission_slug_formatted,
        files=(log,),
        message=message,
        policy=policy,
        kind=MissionArtifactKind.STATUS_STATE,
    )
    if result.status not in (STATUS_COMMITTED, STATUS_UNCHANGED):
        raise CoordCreateEventsCommitError(
            f"Failed to commit mission-creation events onto the coordination branch "
            f"for {mission_slug_formatted!r}: status={result.status!r} diagnostic={result.diagnostic!r}"
        )


@dataclass(frozen=True, slots=True)
class _CoordCreateSeed:
    """Where T031's create-time coordination seed landed, or that it did not run."""

    status_dir: Path | None
    rollback_ctx: _CoordCreateRollbackContext | None


def _seed_coord_surface_for_create(
    *,
    resolved_root: Path,
    mission_slug_formatted: str,
    mid8: str,
    topology: MissionTopology,
    meta_build: _MetaBuild,
    owned: OwnedCreateRoot | None,
    rollback_journal: CreateRollbackJournal | None,
) -> _CoordCreateSeed:
    """T031 (D6): materialize + seed the coordination surface for a coordination-routed create.

    Runs ONLY for ``COORD`` / ``LANES_WITH_COORD`` -- ``lanes`` /
    ``single_branch`` return ``_CoordCreateSeed(None, None)`` unchanged
    (C-008). Two further guards keep this a no-op without crashing:

    * ``coordination_branch_skipped_reason`` is set -- ``ensure_coordination_branch``
      declined to mint a real branch (the target does not resolve to a ref;
      synthetic/test contexts). There is no coordination branch to seed.
    * ``owned`` is not ``None`` -- an owned create's ``OwnedCreateMission`` is
      not the ``mission_runtime.OwnedCheckout`` :func:`placement_seam` / the
      coordination write-location accessor require, so an owned
      coordination-routed create (a SUPPORTED path, FR-022's
      ``TestFr022CoordinationTwin`` ratchet -- review cycle 2, B5' ruling
      reversed) never seeds the coordination surface. Its ``MissionCreated``
      / ``SpecifyStarted`` events land on ``feature_dir`` in the owned
      checkout instead (``_emit_create_events``'s own ``status_dir``
      default), and ``_scaffold_mission_dir`` / ``_build_create_result``
      both ALSO gate their own coordination-routed branches on ``owned is
      None`` so that log is scaffolded AND committed in the owned checkout
      exactly as at base (``e7b085d26c``). This is a named residual
      (INV-COORD-HOME): an owned coordination create's status log lives in
      its own PRIMARY dir, never the coordination surface itself --
      follow-up tracked separately, not fixed here.

    ``rollback_journal`` (review cycle 2 B2, HIGH): the context is
    recorded in this journal IMMEDIATELY after it is built, BEFORE
    :meth:`~mission_runtime.PlacementSeam.write_dir` is called below.
    ``write_dir`` can itself raise AFTER it has already materialized the
    coordination worktree and/or run the pre-fix seed (a seed failure,
    ``STATUS_LOCK_HELD``, a git-probe failure) -- appending only once this
    function RETURNS successfully would lose the rollback context for
    exactly the half-built-coordination-surface failure T032/US1.5 exists to
    prevent (the minted branch is then left orphaned: the generic rollback's
    ``git branch -D`` fails because the branch is still checked out in the
    worktree).
    """
    from specify_cli.missions._create import topology_mints_coordination_branch

    if not topology_mints_coordination_branch(topology):
        return _CoordCreateSeed(status_dir=None, rollback_ctx=None)
    coordination_branch = meta_build.meta.get("coordination_branch")
    if not isinstance(coordination_branch, str) or meta_build.coordination_branch_skipped_reason is not None:
        return _CoordCreateSeed(status_dir=None, rollback_ctx=None)
    rollback_ctx = _CoordCreateRollbackContext(
        repo_root=resolved_root,
        mission_slug_formatted=mission_slug_formatted,
        mid8=mid8,
        coordination_branch=coordination_branch,
        coordination_branch_created=meta_build.coordination_branch_created,
        pre_seed_coord_tip=meta_build.coordination_branch_pre_seed_tip,
        creation_base=meta_build.coordination_branch_creation_base,
    )
    if rollback_journal is not None:
        rollback_journal.record_coord(rollback_ctx)
    if not is_coordination_routed(mints_coordination=topology_mints_coordination_branch(topology), owned=owned is not None):
        return _CoordCreateSeed(status_dir=None, rollback_ctx=rollback_ctx)
    location: WriteLocation = placement_seam(resolved_root, mission_slug_formatted, owned=None).write_dir(MissionArtifactKind.STATUS_STATE)
    return _CoordCreateSeed(status_dir=location.path, rollback_ctx=rollback_ctx)
