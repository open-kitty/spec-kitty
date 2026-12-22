"""The target-presence axis of the squash reconciliation gate (#7862, ``TARGET_CHANGE_REVERTED``).

Every other squash axis asks whether the landed content is approved content. None asks
whether the landing keeps what the TARGET did meanwhile, so a reviewed resolution that kept a
lane's version of a path over a target fix landed at exit 0 with the fix gone. Under
``--strategy merge`` the per-commit closed world already fails that landing (#7857).

The rule (Operator ruling of 21 Dec 2026 on #7862, ADR ``2026-09-29-1`` Amendment
2026-12-22): a path the target changed after the approved lane(s) holding it were cut must
land as the target's own state, or as the clean merge of the target's change and those lanes'
approved content. Anything else is a FAIL, which rolls back through the one rollback
authority like every other divergence.

Read-only. A git probe error propagates as :class:`GitProbeError`, so the caller REFUSEs.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path

from specify_cli.consolidation.git_probes import changed_paths_in_range, merge_base_of, path_state_at, three_way_merge_state
from specify_cli.consolidation.reconciliation_authorship import _unsuperseded_holders
from specify_cli.consolidation.reconciliation_claim_types import ApprovedLaneContent, RevertedTargetChange


class _TargetBases:
    """Per lane, the target commit its chain was cut from: ``merge-base(pre-run target tip, fork point)``.

    The fork point (:attr:`ApprovedLaneContent.fork_point`) is the commit the lane was cut
    from and does not move when the lane later merges the target. For a lane built atop
    another lane it is a commit of that lane, so the merge base with the target is where the
    chain left the target. A hand-built content has no fork point and reads as cut from the
    pre-run target (the target then changed nothing it holds). One ``git merge-base`` per lane.
    """

    def __init__(self, repo_root: Path, window_base: str) -> None:
        self._repo = repo_root
        self._window_base = window_base
        self._bases: dict[str, str] = {}

    def __call__(self, content: ApprovedLaneContent) -> str:
        if content.fork_point is None:
            return self._window_base
        if content.lane_id not in self._bases:
            self._bases[content.lane_id] = merge_base_of(self._repo, self._window_base, content.fork_point)
        return self._bases[content.lane_id]


def reverted_target_changes(
    repo_root: Path,
    contents: Sequence[ApprovedLaneContent],
    *,
    window_base: str,
    landed_ref: str,
    skip: Callable[[str], bool],
) -> list[RevertedTargetChange]:
    """Paths the landing at *landed_ref* changes that drop a target change made inside the window.

    Only a path the squash window ``window_base..landed_ref`` changes can drop anything (an
    untouched path still holds the target's state). A path no approved lane holds is the
    blob-attribution axis's (its content is attributable or not), and *skip* names the paths
    judged elsewhere (bookkeeping, canceled WP content). For every other path the holders no
    other holder was built atop are judged: when the target's pre-run state equals the state
    each of them was cut from, the target left the path alone and nothing is checked.
    Otherwise the target's state is merged with each holder's approved change against that
    holder's own base (:func:`three_way_merge_state`, an explicit base: a lane that merged
    the target must not count the target's side as its own), and the landed state must be
    that clean merge.
    """
    holders_by_path: dict[str, list[ApprovedLaneContent]] = {}
    for content in contents:
        for path in content.final_state:
            holders_by_path.setdefault(path, []).append(content)
    if not holders_by_path:
        return []
    target_base = _TargetBases(repo_root, window_base)
    reverted: list[RevertedTargetChange] = []
    for _status, path in changed_paths_in_range(repo_root, window_base, landed_ref):
        holders = holders_by_path.get(path)
        if not holders or skip(path):
            continue
        entry = _judge_path(repo_root, path, _unsuperseded_holders(holders), window_base, landed_ref, target_base)
        if entry is not None:
            reverted.append(entry)
    return reverted


def _judge_path(
    repo_root: Path,
    path: str,
    holders: Sequence[ApprovedLaneContent],
    window_base: str,
    landed_ref: str,
    target_base: _TargetBases,
) -> RevertedTargetChange | None:
    """The verdict for ONE path (the body of :func:`reverted_target_changes`)."""
    target = path_state_at(repo_root, window_base, path)
    starts = [(holder, path_state_at(repo_root, target_base(holder), path)) for holder in sorted(holders, key=lambda holder: holder.lane_id)]
    if all(start == target for _holder, start in starts):
        return None  # the target left the path alone since every holder was cut
    clean, merged = True, target
    for holder, start in starts:
        clean, merged = three_way_merge_state(repo_root, start, merged, holder.final_state[path])
        if not clean:
            break
    landed = path_state_at(repo_root, landed_ref, path)
    if clean and landed == merged:
        return None
    return RevertedTargetChange(
        wp_ids=tuple(wp_id for holder, _start in starts for wp_id in holder.wp_ids),
        lane_ids=tuple(holder.lane_id for holder, _start in starts),
        path=path,
        target_state=target,
        landed_state=landed,
        clean_merge=merged if clean else None,
    )


__all__ = ["reverted_target_changes"]
