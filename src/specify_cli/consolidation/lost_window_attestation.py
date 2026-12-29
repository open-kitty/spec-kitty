"""Operator attestation that reviewed work may land without a work window (Operator ruling, 29 Dec 2026).

Under a lifecycle that names ``implementation-ready`` on ``approved -> done`` (Open Packs v0.6.0),
``consolidate`` cannot record that move for a work package whose work window cannot be determined:
one claimed before its moves were stamped, one whose recorded opening commit is on no branch any more
(a squashed pull request), or one with no ``lanes.json``. ``spec-kitty consolidate --attest-lost-window
<WP> --attest-reason "<what you checked>"`` lets the operator state that the approved work is there.

**What it lifts.** ``EVIDENCE_WINDOW_UNCOMPUTABLE`` on ``approved -> done``, for that work package
only. A window that can be read and holds no change to ``owned_files`` (``IMPLEMENTATION_MISSING``)
stands, as do unreadable evidence and ownership. It is no review: the other guards on the edge, the
approval-stamp bound and the review-artifact gate judge the work package as before.

**Record shape.** Like the other ``consolidate`` attestations
(:mod:`~specify_cli.consolidation.approved_attestation`): a forced ``approved -> approved`` operator
transition through the canonical transactional status seam, with
``policy_metadata["attestation"] = "lost_window"``. It holds until the work package moves
(``wp_evidence.lost_window_attested``), so a re-run needs no second one.

**Before anything moves.** :func:`landing_evidence_refusal` asks the guard's own evidence reader
for every work package the run would record ``done``, so ``consolidate`` and its ``--dry-run`` refuse
up front instead of rolling a landing back.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from specify_cli.consolidation.canceled_attestation import ATTEST_REASON_FLAG, ATTESTATION_KEY, AttestationError
from specify_cli.consolidation.wp_evidence import EVIDENCE_WINDOW_UNCOMPUTABLE, LOST_WINDOW
from specify_cli.coordination.types import Refused
from specify_cli.lanes.models import LanesManifest
from specify_cli.status import Lane, StatusEvent, StoreError, TransitionRequest, build_system_actor
from specify_cli.status_lanes import OPERATOR_REASON_SOURCE

if TYPE_CHECKING:
    from specify_cli.status.emit import DoneMoveEvidence

ATTEST_LOST_WINDOW_FLAG = "--attest-lost-window"
#: The done bookkeeping of an approved work package would be refused by ``implementation-ready``.
LANDING_EVIDENCE_REFUSED = "LANDING_EVIDENCE_REFUSED"

_REASON_PREFIX = "operator attests reviewed work whose work window is lost: "
_NOTHING_RECORDED = "Nothing was recorded."


def _done_move_evidence(
    main_repo: Path, mission_slug: str, lanes_manifest: LanesManifest, excluded_canceled_wp_ids: frozenset[str]
) -> Mapping[str, DoneMoveEvidence]:
    """The guard's evidence for each approved work package the run would record ``done``.

    Empty when the Mission's status or definition cannot be read here (the run's own readers refuse that by name).
    """
    from mission_runtime import MissionArtifactKind, placement_seam

    from specify_cli.coordination.status_service import StatusSurfaceRefUnreadable
    from specify_cli.status import TransitionError, done_move_evidence

    planning_dir = placement_seam(main_repo, mission_slug).read_dir(MissionArtifactKind.WORK_PACKAGE_TASK)
    wp_ids = [wp_id for lane in lanes_manifest.lanes for wp_id in lane.wp_ids if wp_id not in excluded_canceled_wp_ids]
    try:
        found: dict[str, DoneMoveEvidence] = done_move_evidence(main_repo, mission_slug, planning_dir, wp_ids)
    except (TransitionError, FileNotFoundError, StoreError, StatusSurfaceRefUnreadable):
        return {}
    return found


def landing_evidence_refusal(
    main_repo: Path,
    mission_slug: str,
    lanes_manifest: LanesManifest,
    *,
    attested: Sequence[str] = (),
    excluded_canceled_wp_ids: frozenset[str] | None = None,
) -> Refused | None:
    """``LANDING_EVIDENCE_REFUSED`` when the run could not record an approved work package ``done``, else ``None``. Read-only.

    *attested* are the work packages this run names with ``--attest-lost-window``: each one's lost
    window is lifted, and one attested by an earlier run may be named again, so the same command can be
    re-run. Raises :class:`AttestationError` for a name that has no lost window to attest.
    """
    from specify_cli.consolidation.done_bookkeeping import acceptably_canceled_wp_ids

    if excluded_canceled_wp_ids is None:
        excluded_canceled_wp_ids = frozenset(acceptably_canceled_wp_ids(main_repo, mission_slug))
    evidence = _done_move_evidence(main_repo, mission_slug, lanes_manifest, excluded_canceled_wp_ids)
    refused = {wp_id: (found.code, found.detail) for wp_id, found in evidence.items() if found.code is not None}
    already_attested = {wp_id for wp_id, found in evidence.items() if found.lost_window_attested}
    not_lost = [wp_id for wp_id in attested if wp_id not in already_attested and refused.get(wp_id, ("", ""))[0] != EVIDENCE_WINDOW_UNCOMPUTABLE]
    if not_lost:
        raise AttestationError(
            f"{ATTEST_LOST_WINDOW_FLAG} applies only to an approved work package whose work window cannot be determined; "
            f"not one: {', '.join(not_lost)}. {_NOTHING_RECORDED}"
        )
    remaining = {wp_id: found for wp_id, found in refused.items() if wp_id not in attested}
    if not remaining:
        return None
    lost = [wp_id for wp_id, (code, _detail) in remaining.items() if code == EVIDENCE_WINDOW_UNCOMPUTABLE]
    lines = "; ".join(f"{wp_id} [{code}] {detail}" for wp_id, (code, detail) in remaining.items())
    return Refused(
        error_code=LANDING_EVIDENCE_REFUSED,
        message=f"the Mission's lifecycle does not let consolidate record this work as done: {lines}.",
        destination_ref=lanes_manifest.target_branch,
        next_step=_next_step(mission_slug, lost, others=len(lost) < len(remaining)),
    )


def _next_step(mission_slug: str, lost: Sequence[str], *, others: bool) -> str:
    steps: list[str] = []
    if lost:
        flags = " ".join(f"{ATTEST_LOST_WINDOW_FLAG} {wp_id}" for wp_id in lost)
        steps.append(
            f"after checking that the reviewed work of {', '.join(lost)} is there, run "
            f'spec-kitty consolidate --mission {mission_slug} {flags} {ATTEST_REASON_FLAG} "<what you checked>"'
        )
    if others:
        steps.append("a work package whose window holds no change to its owned_files goes back for rework, or declares owned_files: [] when it owes none")
    return "; ".join(steps) + "."


def record_lost_window_attestation(
    *,
    repo_root: Path,
    feature_dir: Path,
    mission_slug: str,
    wp_id: str,
    reason: str,
    actor: str,
    retarget: tuple[str, str] | None = None,
) -> StatusEvent | None:
    """Append ONE attestation for the approved *wp_id* through the canonical transactional seam.

    *feature_dir* is the PRIMARY, meta-bearing Mission directory; *retarget* is a consolidate
    retarget's ``(recorded, new)`` pair (#7692). The events contract requires evidence on a move into
    ``approved``: it names the operator and the attestation, and no reader takes it for a review
    (``wp_evidence.is_lost_window_attestation``).
    """
    from specify_cli.coordination.status_transition import emit_status_transition_transactional

    request = TransitionRequest(
        feature_dir=feature_dir,
        mission_slug=mission_slug,
        wp_id=wp_id,
        to_lane=Lane.APPROVED,
        actor=build_system_actor(actor),
        repo_root=repo_root,
        force=True,
        reason=f"{_REASON_PREFIX}{reason.strip()}",
        reason_source=OPERATOR_REASON_SOURCE,
        evidence={"review": {"reviewer": actor, "verdict": "approved", "reference": f"operator-attestation:{wp_id}"}},
        policy_metadata={ATTESTATION_KEY: LOST_WINDOW},
    )
    return emit_status_transition_transactional(request, retarget=retarget)


__all__ = [
    "ATTEST_LOST_WINDOW_FLAG",
    "LANDING_EVIDENCE_REFUSED",
    "landing_evidence_refusal",
    "record_lost_window_attestation",
]
