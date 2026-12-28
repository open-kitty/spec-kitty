"""The content verdict for a landing that moved nothing: the target already held the Mission's change.

A fresh squash ``consolidate`` can find nothing to land, for example after a verified landing
whose teardown refused, the printed release sequence and an abort. :meth:`MergeOutcomeVerifier.verify`
judges ``window base..target``, which is then empty, so on its own it would pass the Mission's
content unjudged. An empty landing is no evidence by itself (#8667), so
:func:`verify_already_landed` asks for two positive facts:

* **Presence.** The target holds every approved code lane's final state, path by path. The gate's
  presence axis does not settle this: it leaves a path the target changed to the axes over the
  landing window, and that window is empty here. A landing reverted or overwritten by hand
  therefore refuses, and so does a lane with no commit beyond the claim base.
* **Attribution.** The Mission's own change since it last shared history with the pre-run target
  (``merge-base(window base, mission)..mission``) carries nothing unapproved, by the gate's own
  squash blob attribution (#5013). Content that entered the target before that shared history is
  outside this change and is not judged.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from specify_cli.consolidation.git_probes import GitProbeError, merge_base_of, path_state_at
from specify_cli.consolidation.reconciliation_authorship import _unsuperseded_holders
from specify_cli.consolidation.reconciliation_claim_types import ApprovedWpCommitSet
from specify_cli.consolidation.reconciliation_verifier import (
    _REFUSE_WINDOW_BASE_UNRESOLVED,
    Divergence,
    MergeOutcomeVerifier,
    VerifyResult,
    _with_attribution_hint,
)


def _missing_from_target(repo_root: Path, target_ref: str, claim: ApprovedWpCommitSet, verifier: MergeOutcomeVerifier) -> str | None:
    """Why *target_ref* is not shown to hold every approved code lane's final state, or ``None`` when it is.

    A path several lanes hold must carry the state of one no other lane was built atop. Raises
    :class:`GitProbeError` when the target cannot be read.
    """
    contents = claim.approved_lane_content
    unproven = sorted(lane.lane_id for lane in contents if not lane.final_state)
    if unproven or not contents:
        named = f"approved lane(s) {', '.join(unproven)} have" if unproven else "the Mission has"
        return f"this run landed nothing, and {named} no commits of their own left to compare with the target, so the approved work is not shown to be there"
    absent = []
    for path in sorted({path for lane in contents for path in lane.final_state}):
        if verifier._is_bookkeeping_path(path, claim):
            continue
        holders = _unsuperseded_holders([lane for lane in contents if path in lane.final_state])
        if path_state_at(repo_root, target_ref, path) not in {holder.final_state[path] for holder in holders}:
            absent.append(path)
    if absent:
        return f"this run landed nothing, and '{target_ref}' does not hold the approved version of: {', '.join(absent)}"
    return None


def verify_already_landed(repo_root: Path, target_ref: str, mission_ref: str, claim: ApprovedWpCommitSet) -> VerifyResult:
    """PASS / FAIL / REFUSE for a landing that moved nothing because *target_ref* already holds the Mission's change.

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
        if (missing := _missing_from_target(repo_root, target_ref, claim, verifier)) is not None:
            return VerifyResult.refused(missing)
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
