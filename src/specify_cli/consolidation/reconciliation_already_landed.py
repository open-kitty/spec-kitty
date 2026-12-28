"""The content verdict for a landing that moved nothing: the target already held the Mission's change.

A fresh squash ``consolidate`` can find nothing to land, for example after a verified landing
whose teardown refused, the printed release sequence and an abort. :meth:`MergeOutcomeVerifier.verify`
judges ``window base..target``, which is then empty, so on its own it would pass the Mission's
content unjudged. :func:`verify_already_landed` judges what such a landing would have carried:
the Mission's own change since it last shared history with the pre-run target
(``merge-base(window base, mission)..mission``), by the gate's own squash blob attribution
(#5013), never a second implementation of it. Every non-bookkeeping path the Mission changed
must carry an approved lane's blob or deletion, or inherited history's; one that does not FAILs,
so content no approval covers still refuses although it is already on the target.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from specify_cli.consolidation.git_probes import GitProbeError, merge_base_of
from specify_cli.consolidation.reconciliation_claim_types import ApprovedWpCommitSet
from specify_cli.consolidation.reconciliation_verifier import (
    _REFUSE_WINDOW_BASE_UNRESOLVED,
    Divergence,
    MergeOutcomeVerifier,
    VerifyResult,
    _with_attribution_hint,
)


def verify_already_landed(repo_root: Path, mission_ref: str, claim: ApprovedWpCommitSet) -> VerifyResult:
    """PASS / FAIL / REFUSE for the Mission change at *mission_ref* that the target already holds.

    The attribution authority is the claim's authored blobs and deletions plus every approved code
    lane's recorded final state (:attr:`ApprovedWpCommitSet.approved_lane_content`): a lane already
    folded into the Mission branch has no commits left in the claim, but its approved content does.
    A ``None`` window base or a git probe error REFUSEs. A hand-built claim passes, as in ``verify``.
    """
    if not claim.enforce_closed_world:
        return VerifyResult.passed()
    window_base = claim.excluded_window_base
    if window_base is None:
        return VerifyResult.refused(_REFUSE_WINDOW_BASE_UNRESOLVED)
    verifier = MergeOutcomeVerifier(repo_root)
    try:
        shared = merge_base_of(repo_root, window_base, mission_ref)
        # The gate's own squash axis, over the Mission's change instead of the empty landing window.
        blobs, deletions = verifier._unattributable_content_squash(mission_ref, _with_approved_final_state(claim), shared)
    except GitProbeError as exc:
        return VerifyResult.refused(f"a git probe failed while verifying the Mission change already on the target: {exc}")
    if blobs or deletions:
        return _with_attribution_hint(VerifyResult.failed(Divergence(unattributable_blobs=tuple(blobs), unattributable_deletions=tuple(deletions))), claim)
    return VerifyResult.passed()


def _with_approved_final_state(claim: ApprovedWpCommitSet) -> ApprovedWpCommitSet:
    """*claim* whose authored blobs and deletions also hold every approved code lane's final per-path state."""
    states = [(path, blob) for lane in claim.approved_lane_content for path, blob in lane.final_state.items()]
    blobs = {(path, blob) for path, blob in states if blob is not None}
    deletions = {path for path, blob in states if blob is None}
    return replace(claim, authored_blobs=claim.authored_blobs | blobs, authored_deletions=claim.authored_deletions | deletions)
