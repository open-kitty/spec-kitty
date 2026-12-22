"""The target-presence axis of the squash reconciliation gate (#7862, ``TARGET_CHANGE_REVERTED``).

Every other squash axis asks whether the landed content is approved content. None asks
whether the landing keeps what the TARGET did meanwhile, so a reviewed resolution that kept a
lane's version of a path over a target fix landed at exit 0 with the fix gone. Under
``--strategy merge`` the per-commit closed world already fails that landing (#7857).

The rule (Operator ruling of 21 Dec 2026 on #7862, ADR ``2026-09-29-1`` Amendment
2026-12-22): a path the target changed inside the window must land as the target's own state,
or as git's clean merge of the target's change and the approved content. A target change
reaches a lane in one of two ways, and each is judged where it can be dropped:

* **through a merge of the target into the lane** (an integration merge): the merge must carry
  the target's side, or git's clean merge of its two parents, for every path the target changed
  in the range it brought in. A hand resolution that keeps the lane's version drops the change.
* **after the lane's last integration** (``merge-base(pre-run target tip, lane tip)``): the
  landed state must be git's clean merge of the lane tips and the pre-run target tip, which is
  what a squash landing that keeps both sides produces.

Both use git's own merge (``git merge-tree --write-tree``: merge-ort, rename detection,
git-derived merge bases) behind the merge attribute guard, so a clean sync followed by more
work on the merged lines, or a rename of a path the target edited, still passes. Anything else
is a FAIL, which rolls back through the one rollback authority like every other divergence.

Read-only. A git probe error propagates as :class:`GitProbeError`, so the caller REFUSEs.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from specify_cli.consolidation.git_probes import (
    MergeFoldCache,
    changed_paths_between,
    changed_paths_in_range,
    is_ancestor_strict,
    merge_base_of,
    merge_fold_state,
    merge_fold_tree,
    merges_in_range,
    path_state_at,
)
from specify_cli.consolidation.reconciliation_authorship import _unsuperseded_holders
from specify_cli.consolidation.reconciliation_claim_types import ApprovedLaneContent, ApprovedWpCommitSet, RevertedTargetChange
from specify_cli.consolidation.reconciliation_kernel import _is_bookkeeping


class _TargetProbe:
    """The git reads of one verification, each made once: lane integration points and target merges."""

    def __init__(self, repo_root: Path, window_base: str, judged: frozenset[str]) -> None:
        self.repo = repo_root
        self.window_base = window_base
        self.judged = judged
        self.fold_cache: MergeFoldCache = {}
        self._integrated: dict[str, str] = {}
        self._target_merges: dict[str, list[_TargetMerge]] = {}
        self._unkept: dict[str, dict[str, tuple[str | None, str | None]]] = {}

    def integrated_base(self, tip: str) -> str:
        """The newest target commit a lane tip has integrated: ``merge-base(pre-run target tip, tip)``."""
        if tip not in self._integrated:
            self._integrated[tip] = merge_base_of(self.repo, self.window_base, tip)
        return self._integrated[tip]

    def target_merges(self, tip: str) -> list[_TargetMerge]:
        """Every merge of a target commit reachable from *tip* only, with the paths the target changed in its range.

        The changed paths (``merge-base(first parent, target parent)..target parent``) are read once
        per merge, so a path the target left alone in that range costs no further read.
        """
        if tip not in self._target_merges:
            found: list[_TargetMerge] = []
            for sha, parents in merges_in_range(self.repo, self.window_base, tip):
                for parent in parents[1:]:
                    if not is_ancestor_strict(self.repo, parent, self.window_base):
                        continue
                    base = merge_base_of(self.repo, parents[0], parent)
                    changed = frozenset(path for _status, path in changed_paths_in_range(self.repo, base, parent))
                    found.append(_TargetMerge(sha, parents[0], parent, changed))
            self._target_merges[tip] = found
        return self._target_merges[tip]

    def unkept(self, target_merge: _TargetMerge, judged: frozenset[str]) -> dict[str, tuple[str | None, str | None]]:
        """The *judged* paths the target changed in *target_merge*'s range that the merge does not keep.

        Maps each such path to ``(state the merge carries, git's clean merge or None when it
        conflicts)``. A path is kept when the merge carries the target's side or git's clean merge
        of the merge's two parents. One verdict per merge: one batched attribute guard call, one
        cached ``merge-tree`` fold and one tree diff for all its paths, whatever the number of
        holders asking.
        """
        if target_merge.sha not in self._unkept:
            paths = sorted(target_merge.target_changed & judged)
            verdict: dict[str, tuple[str | None, str | None]] = {}
            if paths:
                parents = (target_merge.first_parent, target_merge.target_parent)
                tree, conflicted = merge_fold_tree(self.repo, parents, paths, fold_cache=self.fold_cache, attributes_source=self.window_base)
                differs = {path for _status, path in changed_paths_between(self.repo, tree, target_merge.sha)} | conflicted
                for path in (path for path in paths if path in differs):
                    merged = path_state_at(self.repo, target_merge.sha, path)
                    if merged != path_state_at(self.repo, target_merge.target_parent, path):
                        verdict[path] = (merged, None if path in conflicted else path_state_at(self.repo, tree, path))
            self._unkept[target_merge.sha] = verdict
        return self._unkept[target_merge.sha]


@dataclass(frozen=True)
class _TargetMerge:
    """One merge of a target commit into a lane: the merge, its two parents, and the paths the target changed in its range."""

    sha: str
    first_parent: str
    target_parent: str
    target_changed: frozenset[str]


def claim_reverted_target_changes(repo_root: Path, claim: ApprovedWpCommitSet, *, window_base: str, landed_ref: str) -> list[RevertedTargetChange]:
    """The axis for one claim, as the squash content check runs it (``MergeOutcomeVerifier._verify_squash_content``).

    Mission bookkeeping is skipped (it is not content). A path a canceled WP touched is still
    judged: the canceled-content axis judges the canceled WP's content, never whether the target's
    own change survived. A no-op for a claim without ``approved_lane_content`` (every hand-built
    claim).
    """
    if not claim.approved_lane_content:
        return []
    return reverted_target_changes(
        repo_root,
        claim.approved_lane_content,
        window_base=window_base,
        landed_ref=landed_ref,
        skip=lambda path: _is_bookkeeping(path, claim.mission_slug, claim.planning_prefix),
    )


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
    judged elsewhere (bookkeeping). One entry per path at most.
    """
    holders_by_path: dict[str, list[ApprovedLaneContent]] = {}
    for content in contents:
        if content.tip is None:
            continue  # a hand-built content names no lane commit to judge
        for path in content.final_state:
            holders_by_path.setdefault(path, []).append(content)
    if not holders_by_path:
        return []
    live_by_path: dict[str, list[ApprovedLaneContent]] = {}
    for _status, path in changed_paths_in_range(repo_root, window_base, landed_ref):
        holders = holders_by_path.get(path)
        if holders and not skip(path):
            live_by_path[path] = sorted(_unsuperseded_holders(holders), key=lambda holder: holder.lane_id)
    probe = _TargetProbe(repo_root, window_base, frozenset(live_by_path))
    reverted: list[RevertedTargetChange] = []
    for path, live in live_by_path.items():
        entry = _dropped_in_integration(probe, path, live, contents) or _dropped_since_integration(probe, path, live, landed_ref)
        if entry is not None:
            reverted.append(entry)
    return reverted


def _dropped_in_integration(
    probe: _TargetProbe, path: str, holders: Sequence[ApprovedLaneContent], contents: Sequence[ApprovedLaneContent]
) -> RevertedTargetChange | None:
    """A merge of the target into a holder lane that resolved *path* without the target's change.

    The entry names every approved lane whose tip reaches the merge, so a merge made on a
    dependency lane is named there and not only on the lane built atop it.
    """
    for tip in (holder.tip for holder in holders if holder.tip is not None):
        for target_merge in probe.target_merges(tip):
            unkept = probe.unkept(target_merge, probe.judged).get(path)
            if unkept is None:
                continue  # the target left the path alone in this merge's range, or the merge kept its change
            merged, clean_merge = unkept
            carriers = [content for content in contents if content.tip is not None and is_ancestor_strict(probe.repo, target_merge.sha, content.tip)]
            return _entry(carriers or holders, path, path_state_at(probe.repo, probe.window_base, path), merged, clean_merge, target_merge.sha)
    return None


def _dropped_since_integration(probe: _TargetProbe, path: str, holders: Sequence[ApprovedLaneContent], landed_ref: str) -> RevertedTargetChange | None:
    """A target change made after the holders' last integration that the landing does not carry."""
    target = path_state_at(probe.repo, probe.window_base, path)
    tips = [holder.tip for holder in holders if holder.tip is not None]
    if all(path_state_at(probe.repo, probe.integrated_base(tip), path) == target for tip in tips):
        return None  # the target left the path alone since every holder last integrated it
    landed = path_state_at(probe.repo, landed_ref, path)
    if landed == target:
        return None
    clean, expected = merge_fold_state(probe.repo, (*tips, probe.window_base), path, fold_cache=probe.fold_cache, attributes_source=probe.window_base)
    if clean and landed == expected:
        return None
    return _entry(holders, path, target, landed, expected if clean else None, None)


def _entry(
    holders: Sequence[ApprovedLaneContent], path: str, target: str | None, landed: str | None, clean_merge: str | None, merge: str | None
) -> RevertedTargetChange:
    return RevertedTargetChange(
        wp_ids=tuple(wp_id for holder in holders for wp_id in holder.wp_ids),
        lane_ids=tuple(holder.lane_id for holder in holders),
        path=path,
        target_state=target,
        landed_state=landed,
        clean_merge=clean_merge,
        merge_commit=merge,
    )


__all__ = ["RevertedTargetChange", "claim_reverted_target_changes", "reverted_target_changes"]
