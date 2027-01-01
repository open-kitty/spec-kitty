"""Creation lifecycle events.

Moved from ``mission_creation.py`` (#5634); reshaped by the decision-core and seam
cleanups. ``mission_creation`` re-exports every name defined here. A call to a name
tests patch on ``mission_creation``, or to a function another ``mission_creation*``
module owns, goes through a lazy in-function
``from specify_cli.core import mission_creation as _mc`` import (never at module scope).
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from mission_runtime import (
    MissionArtifactKind,
    MissionTopology,
    placement_seam,
)
from specify_cli.core.owned_mission import OwnedCreateRoot
from specify_cli.core.mission_creation_errors import MissionCreationError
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
    spec_file: Path | None,
) -> None:
    """Write ``MissionCreated`` then ``SpecifyStarted`` to the Mission's ledger, as one write.

    ``MissionCreated`` is the one write that starts the ledger (FR-004), addressed by the
    ``mission_id`` and the definition ``feature_dir`` already records. It runs before the create's
    commits, so a create whose commit then fails and keeps its scaffold is resumable (#7494); a
    create rolled back after it leaves a ledger no local Mission names (its rows cannot be taken
    back). ``SpecifyStarted`` (#1067, the specify phase entry point) rides the same write: only
    ``MissionCreated`` starts a ledger, so it goes first. It is not written for a Mission whose
    definition has no ``spec.md`` (*spec_file* is ``None``): no such phase started. A refused or failed write fails the create
    (:class:`MissionCreationError`).
    """
    from specify_cli.core import mission_creation as _mc
    from specify_cli.core.local_operator import local_operator
    from specify_cli.status import emit_mission_created, specify_started_payload

    creation_actor = local_operator()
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
        specify = (
            specify_started_payload(
                mission_slug_formatted,
                actor="spec-kitty mission create",
                artifact_path=(str(spec_file.relative_to(write_root)) if spec_file.is_relative_to(write_root) else "spec.md"),
            )
            if spec_file is not None
            else None
        )
        emit_mission_created(feature_dir, resolved_root, payload, actor=creation_actor, specify_started=specify)
    except Exception as _created_exc:  # noqa: BLE001 -- every failure of the ledger-starting write fails the create by name
        raise MissionCreationError(
            f"MissionCreated could not be recorded for {mission_slug_formatted!r}, so the Mission has no ledger: {_created_exc}"
        ) from _created_exc


def _open_coord_surface_for_create(
    *,
    resolved_root: Path,
    mission_slug_formatted: str,
    mid8: str,
    topology: MissionTopology,
    meta_build: _MetaBuild,
    owned: OwnedCreateRoot | None,
    rollback_journal: CreateRollbackJournal | None,
) -> None:
    """Materialize the coordination surface of a coordination-routed create (T031, D6).

    A no-op for ``lanes`` / ``single_branch`` (C-008), and when no coordination branch was minted
    (the target resolves to no ref: synthetic contexts). An owned create records the rollback
    context and opens no surface: its fact is not the ``mission_runtime.OwnedCheckout`` the write
    accessor takes, so the first coordination write materializes it.

    The rollback context is recorded BEFORE :meth:`~mission_runtime.PlacementSeam.write_dir` runs:
    that call can raise after it made the worktree, and the minted branch could then not be deleted.
    """
    from specify_cli.missions._create import topology_mints_coordination_branch

    if not topology_mints_coordination_branch(topology):
        return
    coordination_branch = meta_build.meta.get("coordination_branch")
    if not isinstance(coordination_branch, str) or meta_build.coordination_branch_skipped_reason is not None:
        return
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
    if owned is None:
        placement_seam(resolved_root, mission_slug_formatted, owned=None).write_dir(MissionArtifactKind.STATUS_STATE)
