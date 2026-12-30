"""The approved bound: which commit did review approve for a work package (#5668).

``consolidate`` builds an approved work package's claim from the live lane tip. A
commit added to the lane after review approved the work package therefore reads as
approved authorship on every axis and lands under a "verified" banner. The approval
stamp -- ``policy_metadata["lane_head"]`` of the work package's newest move into a state
its recorded lifecycle lands work from -- names the commit review saw. This module reads it (plan D-1) and checks one
code lane against it (plan D-2):

* an approved work package with no approval stamp refuses (``APPROVAL_STAMP_MISSING``);
  the stamp is never replaced by the lane tip;
* an approval stamp that is not on the lane (a rewritten lane) refuses
  (``APPROVAL_STAMP_NOT_ON_LANE``). The approval may also record ``lane_head_presync``, the lane
  tip before the review's own sync merge(s) (#7802); the effective stamp is whichever recorded
  stamp the lane contains (:func:`effective_stamp`), and a stamp whose object is not in this
  clone at all gets its own remedy (push the lane from the reviewer's clone);
* a content commit reachable from no approval stamp, from no anchor and not from the claim
  base refuses (``LANE_MOVED_AFTER_APPROVAL``). Nothing a canceled work package of the lane
  does covers a commit (#5720): this module reads no event of a canceled work package, so a commit that work package made after the approval, in its own stamped
  work window or not, refuses until the approved work package is approved again. The
  canceled-content checks then judge the lane the reviewer saw. The whole commit range is walked,
  never the first-parent spine: a late commit that arrives through a merge from a branch
  that is not an anchor is found. Merge commits and commits that touch only bookkeeping
  paths are tool-made movement and never count.

Pure functions over a status event list and git probes; no status write, no lane
state, no prompt. The claim builder calls it before any branch moves
(:func:`specify_cli.consolidation.reconciliation.build_approved_wp_set`).
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from kernel.git import GitCommandError, tree_entry
from specify_cli.core import git_ops
from specify_cli.status import LANE_HEAD_KEY, LANE_HEAD_PRESYNC_KEY, StatusEvent, is_migration_event, stamp_of

from .git_probes import (
    GitProbeError,
    changed_paths_of,
    commit_in_clone,
    commit_parents,
    commits_in_range,
    is_merge_commit,
    merge_own_changed_paths,
    paths_changed_against_parents,
    resolve_commit,
    sha_reachable_from,
)
from .wp_attribution import lane_exempt_commits

logger = logging.getLogger(__name__)

_MAX_NAMED_COMMITS = 3
_SHORT_SHA = 7
_STAMP_NAME = "approval stamp"
_STAMP_DEFINITION = f"{_STAMP_NAME} (the lane commit recorded when review approved it)"
_COMMAND_INDENT = "  "


class BoundRefusalCode(StrEnum):
    """The stable codes of the four refusals this module produces.

    ``RESOLUTION_MERGE_UNREVIEWED`` (FR-004) is the last member, so a renderer or code reader that
    iterates the enum keeps the three older codes first.
    """

    LANE_MOVED_AFTER_APPROVAL = "LANE_MOVED_AFTER_APPROVAL"
    APPROVAL_STAMP_MISSING = "APPROVAL_STAMP_MISSING"
    APPROVAL_STAMP_NOT_ON_LANE = "APPROVAL_STAMP_NOT_ON_LANE"
    RESOLUTION_MERGE_UNREVIEWED = "RESOLUTION_MERGE_UNREVIEWED"


class StampDetail(StrEnum):
    """Why no recorded approval stamp is on the lane (#7802); the refusal code stays ``APPROVAL_STAMP_NOT_ON_LANE``."""

    #: No recorded stamp names a commit in this clone: the reviewer's clone holds it and never pushed it.
    ABSENT_FROM_CLONE = "absent_from_clone"
    #: A recorded stamp is in this clone but the lane does not reach it: the lane was rewritten.
    NOT_ON_LANE = "not_on_lane"


@dataclass(frozen=True)
class StampVerdict:
    """The effective approval stamp of one approval on one lane tip (:func:`effective_stamp`).

    ``stamp`` is the newest recorded stamp the lane contains (``lane_head``, else
    ``lane_head_presync``), ``None`` when none is on the lane or the approval is unstamped.
    ``recorded`` is the approval's ``lane_head``. ``detail`` says why ``stamp`` is ``None`` for a
    stamped approval, and is ``None`` otherwise.
    """

    stamp: str | None
    recorded: str | None
    detail: StampDetail | None = None


def _recorded_sha(metadata: Mapping[str, object] | None, key: str) -> str | None:
    value = metadata.get(key) if isinstance(metadata, Mapping) else None
    return value if isinstance(value, str) and value else None


def effective_stamp(repo_root: Path, event_metadata: Mapping[str, object] | None, lane_tip: str) -> StampVerdict:
    """The recorded approval stamp *lane_tip* contains: ``lane_head`` when reachable, else ``lane_head_presync`` (#7802).

    *event_metadata* is the approval event's ``policy_metadata``. An approval with no ``lane_head``
    is unstamped (``StampVerdict(None, None)``): a pre-sync stamp alone never stands in for it.
    The pre-sync stamp is consulted only when ``lane_head`` is absent from this clone (the
    reviewer's unpushed sync merge). A ``lane_head`` present in the clone but off the lane means
    the lane was rewritten after the approval and refuses ``not_on_lane``. When no recorded stamp
    is on the lane the detail is ``absent_from_clone`` when neither names a commit in this clone,
    else ``not_on_lane``.

    The pre-sync stamp keeps the bound sound: the status pipeline records it only when every
    commit between it and ``lane_head`` is a merge commit, and both tiers of the bound drop merge
    commits, so measuring from it judges every content commit ``lane_head`` would have judged.
    A happy-path lane costs one ``merge-base --is-ancestor``, as before. A git failure in the
    absence probe raises :class:`~specify_cli.consolidation.git_probes.GitProbeError`.
    """
    head = _recorded_sha(event_metadata, LANE_HEAD_KEY)
    if head is None:
        return StampVerdict(None, None)
    if sha_reachable_from(repo_root, head, lane_tip):
        return StampVerdict(head, head)
    if commit_in_clone(repo_root, head):
        # ``lane_head`` is here but off the lane: the lane was rewritten after the approval.
        # The pre-sync fallback is only for a ``lane_head`` this clone never received
        # (the reviewer's unpushed sync merge), so it never stands in here (Tier R N1).
        return StampVerdict(None, head, StampDetail.NOT_ON_LANE)
    presync = _recorded_sha(event_metadata, LANE_HEAD_PRESYNC_KEY)
    if presync is None or presync == head:
        return StampVerdict(None, head, StampDetail.ABSENT_FROM_CLONE)
    if sha_reachable_from(repo_root, presync, lane_tip):
        return StampVerdict(presync, head)
    detail = StampDetail.NOT_ON_LANE if commit_in_clone(repo_root, presync) else StampDetail.ABSENT_FROM_CLONE
    return StampVerdict(None, head, detail)


@dataclass(frozen=True)
class BoundRefusal:
    """One lane the approved bound refuses, with what the operator needs to act."""

    code: BoundRefusalCode
    lane_id: str
    branch: str
    wp_ids: tuple[str, ...]
    commits: tuple[str, ...] = ()
    path: str | None = None
    stamp: str | None = None
    #: A window refusal only: the commit precedes every newest approval stamp on the branch, so ``wp_ids``
    #: names the first work package approved after it, and approving again cannot cover it.
    precedes_approvals: bool = False
    #: ``APPROVAL_STAMP_NOT_ON_LANE`` only: why no recorded stamp is on the lane (#7802).
    stamp_detail: StampDetail | None = None
    #: ``RESOLUTION_MERGE_UNREVIEWED`` only: how many non-bookkeeping paths the merge resolved itself.
    own_path_count: int = 0
    #: ``RESOLUTION_MERGE_UNREVIEWED`` only: the canceled work package whose window holds the merge, if any.
    canceled_wp: str | None = None
    #: ``RESOLUTION_MERGE_UNREVIEWED`` only: every own path equals one parent's committed entry (a one-sided resolution).
    kept_one_side: bool = False
    #: ``LANE_MOVED_AFTER_APPROVAL`` only: a work package kept out of the landing that a commit belongs to, and its state.
    kept_out: tuple[str, str] | None = None

    def render(self, mission_slug: str) -> str:
        """The operator-facing text of this one refusal, led by ``<CODE>: `` like the other claim refusals."""
        return render_refusals([self], mission_slug)


def _short(sha: str | None) -> str:
    return (sha or "")[:_SHORT_SHA]


#: What ``<file>`` in :func:`move_back_command` holds; printed with it.
FEEDBACK_FILE_HINT = "Say in <file> why the work goes back; only its path is recorded, so also tell the implementer and the reviewer."


def move_back_command(wp_id: str, mission_slug: str) -> str:
    """The command that sends *wp_id* of *mission_slug* back to ``in_progress`` for rework and re-review.

    The move must cite a review (the lifecycle's ``review-ref`` guard, #8742): ``<file>`` stands for that review.
    """
    return f"spec-kitty agent tasks move-task {wp_id} --to in_progress --mission {mission_slug} --review-feedback-file <file>"


class _StampTerm:
    """Names the approval stamp: defined on first use, short after, so a text defines it once."""

    def __init__(self) -> None:
        self._defined = False

    def __call__(self) -> str:
        if self._defined:
            return _STAMP_NAME
        self._defined = True
        return _STAMP_DEFINITION


def _distinct_wp_ids(group: Sequence[BoundRefusal]) -> list[str]:
    return list(dict.fromkeys(wp_id for refusal in group for wp_id in refusal.wp_ids))


def _send_back_recovery(wp_ids: Sequence[str], mission: str, purpose: str) -> list[str]:
    """The move-back block shared by the two refusals only a review can lift: one command per work package, then the re-approval."""
    pronoun = "it" if len(wp_ids) == 1 else "them"
    return [
        f"Recovery: send {', '.join(wp_ids)} back for review so {purpose}:",
        *(f"{_COMMAND_INDENT}{move_back_command(wp_id, mission)}" for wp_id in wp_ids),
        FEEDBACK_FILE_HINT,
        f"Then approve {pronoun} again and re-run spec-kitty consolidate.",
    ]


def _missing_block(group: Sequence[BoundRefusal], mission: str, term: _StampTerm) -> list[str]:
    findings: list[str] = []
    for refusal in group:
        for wp_id in refusal.wp_ids:
            suffix = "." if findings else ", so the commit review approved cannot be determined."
            findings.append(f"{wp_id} ({refusal.lane_id}) has no {term()}{suffix}")
    wps = _distinct_wp_ids(group)
    return [
        f"{BoundRefusalCode.APPROVAL_STAMP_MISSING.value}: {findings[0]}",
        *findings[1:],
        *_send_back_recovery(wps, mission, "the lane is reviewed and the approval records its lane commit"),
    ]


def _is_absent(refusal: BoundRefusal) -> bool:
    return refusal.stamp_detail is StampDetail.ABSENT_FROM_CLONE


def _not_on_lane_finding(refusal: BoundRefusal, term: _StampTerm) -> str:
    where = f"branch '{refusal.branch}' (lane {refusal.lane_id})"
    if _is_absent(refusal):
        return (
            f"{refusal.wp_ids[0]}'s {term()} is {_short(refusal.stamp)}, which is not in this clone: "
            f"the reviewer's clone recorded it and {where} here does not hold it."
        )
    return f"{refusal.wp_ids[0]}'s {term()} is {_short(refusal.stamp)}, which is not on {where}: the lane was rewritten after review approved it."


def _push_recovery(absent: Sequence[BoundRefusal]) -> list[str]:
    """The push alternative of an absent stamp (#7802): one ``git push`` per lane, run in the reviewer's clone."""
    branches = list(dict.fromkeys(refusal.branch for refusal in absent))
    return [
        f"Recovery for {', '.join(_distinct_wp_ids(absent))}: push the lane from the reviewer's clone, which holds that commit:",
        *(f"{_COMMAND_INDENT}git push <remote> {branch}" for branch in branches),
        "then re-run spec-kitty consolidate. Otherwise rework, review and approve again:",
    ]


def _not_on_lane_block(group: Sequence[BoundRefusal], mission: str, term: _StampTerm) -> list[str]:
    findings = [_not_on_lane_finding(refusal, term) for refusal in group]
    absent = [refusal for refusal in group if _is_absent(refusal)]
    purpose = "the lane is reviewed again" if absent else "the rewritten lane is reviewed"
    return [
        f"{BoundRefusalCode.APPROVAL_STAMP_NOT_ON_LANE.value}: {findings[0]}",
        *findings[1:],
        *(_push_recovery(absent) if absent else []),
        *_send_back_recovery(_distinct_wp_ids(group), mission, purpose),
    ]


def _moved_finding(refusal: BoundRefusal, term: _StampTerm) -> str:
    named = ", ".join(_short(sha) for sha in refusal.commits[:_MAX_NAMED_COMMITS])
    more = len(refusal.commits) - _MAX_NAMED_COMMITS
    if more > 0:
        named += f" and {more} more"
    return (
        f"branch '{refusal.branch}' ({refusal.lane_id} carries {', '.join(refusal.wp_ids)}) holds content committed after its {term()}: "
        f"{named} (e.g. '{refusal.path}'); see one with `git show {_short(refusal.commits[0])}`."
    )


def kept_out_lines(group: Sequence[BoundRefusal]) -> list[str]:
    """What a new approval alone does not clear: the branch holds work that must not land."""
    authors = dict.fromkeys(refusal.kept_out for refusal in group if refusal.kept_out is not None)
    return [
        f"{wp_id}'s work is kept out of the landing ({state}): once the work below is back in progress, revert it there, so the new review covers the revert."
        for wp_id, state in authors
    ]


def _moved_block(group: Sequence[BoundRefusal], mission: str, term: _StampTerm) -> list[str]:
    findings = [_moved_finding(refusal, term) for refusal in group]
    return [
        f"{BoundRefusalCode.LANE_MOVED_AFTER_APPROVAL.value}: {findings[0]}",
        *findings[1:],
        *kept_out_lines(group),
        *_send_back_recovery(_distinct_wp_ids(group), mission, "the new content is reviewed"),
    ]


def _unreviewed_merge_finding(refusal: BoundRefusal) -> str:
    head = (
        f"lane {refusal.lane_id} ({', '.join(refusal.wp_ids)}): merge {_short(refusal.commits[0])} carries its own content "
        f"on {refusal.own_path_count} path(s) (e.g. '{refusal.path}')"
    )
    side = " The merge kept one side of a conflicted path; the other side's change is dropped." if refusal.kept_one_side else ""
    if refusal.canceled_wp is not None:
        return f"{head} and was made inside canceled {refusal.canceled_wp}'s window, so no review approval of the lane covers it.{side}"
    return f"{head} and no review approval of the lane reaches it.{side}"


def _unreviewed_merge_block(group: Sequence[BoundRefusal], mission: str, term: _StampTerm) -> list[str]:
    """FR-004: one line per unreviewed resolution merge, then one recovery: send back, re-review so the new approval reaches it."""
    del term  # the approval stamp is not named here; the signature is the renderer's
    findings = [_unreviewed_merge_finding(refusal) for refusal in group]
    wp_ids = _distinct_wp_ids(group)
    merges = ", ".join(dict.fromkeys(_short(refusal.commits[0]) for refusal in group))
    canceled = [refusal for refusal in group if refusal.canceled_wp is not None]
    lines = [
        f"{BoundRefusalCode.RESOLUTION_MERGE_UNREVIEWED.value}: {findings[0]}",
        *findings[1:],
        f"Recovery: send {', '.join(wp_ids)} back for review:",
        *(f"{_COMMAND_INDENT}{move_back_command(wp_id, mission)}" for wp_id in wp_ids),
        FEEDBACK_FILE_HINT,
        'A work package that is already done needs --force --note "<why>" on that command.',
        f"Resolve the conflict if needed, submit for review, and have an independent reviewer approve again: the new approval must reach merge {merges}.",
    ]
    if canceled:
        named = ", ".join(dict.fromkeys(_short(refusal.commits[0]) for refusal in canceled))
        lines.append(f"A merge made inside a canceled work package's window stays refused after a new approval: rebuild the lane without merge {named}.")
    lines.append(f"Then re-run: spec-kitty consolidate --mission {mission}")
    return lines


def render_refusals(refusals: Sequence[BoundRefusal], mission_slug: str) -> str:
    """One operator-facing text for *refusals*: a short line per refused lane or work package, then ONE recovery block per code.

    The text starts with ``<CODE>: `` (the first code) and each further code
    starts its own block. The approval stamp is defined once. Every printed command carries
    *mission_slug*, so it runs as printed.
    """
    groups: dict[BoundRefusalCode, list[BoundRefusal]] = {}
    for refusal in refusals:
        groups.setdefault(refusal.code, []).append(refusal)
    term = _StampTerm()
    blocks = {
        BoundRefusalCode.LANE_MOVED_AFTER_APPROVAL: _moved_block,
        BoundRefusalCode.APPROVAL_STAMP_MISSING: _missing_block,
        BoundRefusalCode.APPROVAL_STAMP_NOT_ON_LANE: _not_on_lane_block,
        BoundRefusalCode.RESOLUTION_MERGE_UNREVIEWED: _unreviewed_merge_block,
    }
    # The three older codes keep their order of first appearance; FR-004's block always comes last,
    # so the first line (the first code) is never the new code beside an older one.
    last = BoundRefusalCode.RESOLUTION_MERGE_UNREVIEWED
    order: list[BoundRefusalCode] = [code for code in groups if code != last] + [code for code in groups if code == last]
    return "\n".join(line for code in order for line in blocks[code](groups[code], mission_slug, term))


def _newest_approval(events: Sequence[StatusEvent], wp_id: str, accepting: Collection[str]) -> StatusEvent | None:
    """*wp_id*'s newest acceptance: its last recorded move into a state of *accepting*, or ``None`` when it has none.

    *accepting* are the states the Mission's recorded lifecycle lands work from
    (:func:`~specify_cli.status.accepted_states`). Every such move counts, a forced one too: who may
    make it, and on what evidence, is the lifecycle's guards' business, decided when it was made.
    A migration-synthesized event (FR-011) records no acceptance.
    """
    return next((event for event in reversed(events) if event.wp_id == wp_id and event.to_lane in accepting and not is_migration_event(event)), None)


def newest_approval_event(events: Sequence[StatusEvent], wp_id: str, accepting: Collection[str]) -> StatusEvent | None:
    """*wp_id*'s newest approval event (the one :func:`approval_stamp` reads), or ``None`` when it has none."""
    return _newest_approval(events, wp_id, accepting)


def approval_metadata(events: Sequence[StatusEvent], wp_id: str, accepting: Collection[str]) -> Mapping[str, object] | None:
    """The ``policy_metadata`` of *wp_id*'s newest approval (the input of :func:`effective_stamp`), ``None`` when it has none."""
    newest = _newest_approval(events, wp_id, accepting)
    return None if newest is None else newest.policy_metadata


def approval_presync_stamp(events: Sequence[StatusEvent], wp_id: str, accepting: Collection[str]) -> str | None:
    """The ``lane_head_presync`` stamp of *wp_id*'s newest approval (#7802), ``None`` when it records none."""
    return _recorded_sha(approval_metadata(events, wp_id, accepting), LANE_HEAD_PRESYNC_KEY)


def approval_stamp(events: Sequence[StatusEvent], wp_id: str, accepting: Collection[str]) -> str | None:
    """The ``lane_head`` stamp of *wp_id*'s newest approval, or ``None`` when it has none (plan D-1).

    The newest approval decides: an approval with no stamp yields ``None`` even when an
    older approval had one.
    """
    newest = _newest_approval(events, wp_id, accepting)
    return None if newest is None else stamp_of(newest)


def _maps_to_code_lane(repo_root: Path, mission_slug: str, wp_id: str) -> bool:
    """True iff *wp_id* is assigned to a code (non-planning) lane of *mission_slug*; any lookup failure reads as False."""
    from mission_runtime import MissionArtifactKind, placement_seam

    from specify_cli.lanes.compute import is_planning_lane
    from specify_cli.lanes.persistence import read_lanes_json

    try:
        manifest = read_lanes_json(placement_seam(repo_root, mission_slug).read_dir(MissionArtifactKind.WORK_PACKAGE_TASK))
    except Exception:
        # The warning is advisory and printed after the transition landed: a lookup failure must not fail it.
        logger.debug("could not read lanes.json for %s to check %s's approval stamp", mission_slug, wp_id, exc_info=True)
        return False
    lane = None if manifest is None else manifest.lane_for_wp(wp_id)
    return lane is not None and not is_planning_lane(lane)


def _approval_is_bounded(repo_root: Path, mission_slug: str, wp_id: str) -> bool:
    """True iff ``consolidate`` bounds *wp_id*'s approval by its stamp; any lookup failure reads as False.

    Two shapes are bounded: a work package in a code (non-planning) lane
    (:func:`_maps_to_code_lane`), and every work package of a Mission whose STORED topology
    is ``single_branch`` with a minted Mission branch (S8, #7283). A commit-to-target
    ``single_branch`` Mission (write branch == target) and a ``lanes`` planning lane are
    not bounded (FR-078).
    """
    if _maps_to_code_lane(repo_root, mission_slug, wp_id):
        return True
    from specify_cli.lanes.single_branch_landing import minted_write_branch

    try:
        return minted_write_branch(repo_root, mission_slug) is not None
    except Exception:
        # The warning is advisory and printed after the transition landed: a lookup failure must not fail it.
        logger.debug("could not read meta.json for %s to check %s's approval stamp", mission_slug, wp_id, exc_info=True)
        return False


def unstamped_approval_warning(event: StatusEvent | None, *, repo_root: Path, feature_dir: Path, mission_slug: str) -> str | None:
    """The one-line warning for an acceptance that was persisted without an approval stamp, else ``None``.

    The stamp is best-effort (the status pipeline never refuses a transition for want of
    one), while ``consolidate`` refuses an approved work package that has none. This is
    what the shells that persist an approval print, so the operator learns it at approval
    time. Only a work package whose approval is bounded (:func:`_approval_is_bounded`) is
    warned about: a ``lanes`` planning lane and a commit-to-target ``single_branch`` Mission
    are never bounded. Advisory, and printed after the move landed: whatever it cannot read is no warning.
    """
    from specify_cli.status import accepted_states, resolve_work_package_lifecycle

    if event is None or stamp_of(event) is not None:
        return None
    try:
        if event.to_lane not in accepted_states(resolve_work_package_lifecycle(feature_dir)) or not _approval_is_bounded(repo_root, mission_slug, event.wp_id):
            return None
    except Exception:
        logger.debug("could not tell whether %s's move is an approval that needs a stamp", event.wp_id, exc_info=True)
        return None
    return (
        f"Warning: no lane head could be recorded for {event.wp_id}'s approval; `spec-kitty consolidate` will refuse it "
        f"({BoundRefusalCode.APPROVAL_STAMP_MISSING.value}) until it is approved again."
    )


def commits_beyond(repo_root: Path, tip: str, excluded: Sequence[str]) -> list[str]:
    """Commits reachable from *tip* and from none of *excluded*, newest first.

    The intersection of ``ref..tip`` over every excluded ref: the FULL commit range, a
    commit reached through any merge parent included, never the first-parent spine.
    *excluded* is never empty (both callers always pass the claim base or the lane's own
    validated tip). Raises :class:`~specify_cli.consolidation.git_probes.GitProbeError`
    when a ref does not resolve (fail-closed, as every sibling probe).
    """
    beyond: list[str] = commits_in_range(repo_root, excluded[0], tip)
    for ref in excluded[1:]:
        if not beyond:
            break
        reachable = set(commits_in_range(repo_root, ref, tip))
        beyond = [sha for sha in beyond if sha in reachable]
    return beyond


def content_commits(repo_root: Path, commits: Iterable[str], is_bookkeeping: Callable[[str], bool]) -> list[tuple[str, str]]:
    """The ``(sha, first content path)`` of every commit that is real content.

    Merge commits are tool-made movement (a dependency, mission-branch or target sync, or a
    lane auto-rebase that resolved a conflict itself) and a commit that touches only
    bookkeeping paths is housekeeping; neither counts.
    """
    content: list[tuple[str, str]] = []
    for sha in commits:
        if is_merge_commit(repo_root, sha):
            continue
        path = next((candidate for candidate in changed_paths_of(repo_root, sha) if not is_bookkeeping(candidate)), None)
        if path is not None:
            content.append((sha, path))
    return content


def merges_beyond(repo_root: Path, tip: str, excluded: Sequence[str], *, first_parent: bool = False) -> list[str]:
    """The merge commits reachable from *tip* that none of *excluded* reaches, newest first (FR-004).

    ONE history query (``git rev-list --merges <tip> ^<excluded>...``). By default it walks every
    parent, so a hand merge hidden behind a clean merge (off the first-parent spine) is found too;
    *first_parent* restricts it to the spine (``--first-parent``), the walk the gate's authorship
    reads. Raises :class:`~specify_cli.consolidation.git_probes.GitProbeError` on any git error: an
    unreadable history is never read as "no merge" (NFR-002).
    """
    walk = ["--first-parent"] if first_parent else []
    argv = ["git", "rev-list", *walk, "--merges", tip, *(f"^{ref}" for ref in excluded)]
    ret, out, err = git_ops.run_command(argv, capture=True, check_return=False, cwd=repo_root)
    if ret != 0:
        raise GitProbeError(f"git {' '.join(argv[1:])} failed (exit {ret}): {(err or '').strip()}")
    return [line.strip() for line in (out or "").splitlines() if line.strip()]


def _entry_key(repo_root: Path, ref: str, path: str) -> tuple[str, str] | None:
    entry = tree_entry(repo_root, ref, path)
    return None if entry is None else (entry.mode, entry.oid)


def kept_one_side(repo_root: Path, sha: str, own_paths: Sequence[str]) -> bool:
    """True iff every one of *own_paths* is, in merge *sha*'s committed tree, the same ``(mode, oid)`` as in one of its parents.

    Such a merge resolved each conflicted path by keeping one side, so the other side's change is
    dropped. Text only, never a verdict: any probe error reads as False (the refusal stands, the
    sentence is omitted), and a merge is never exempted for it.
    """
    if not own_paths:
        return False
    try:
        parents = commit_parents(repo_root, sha)
        return all(any(_entry_key(repo_root, sha, path) == _entry_key(repo_root, parent, path) for parent in parents) for path in own_paths)
    except (GitProbeError, GitCommandError, ValueError):
        logger.debug("merge %s: whether it kept one side cannot be read; the sentence is omitted", sha, exc_info=True)
        return False


def unreviewed_merge_candidates(
    repo_root: Path, merges: Iterable[str], own_stamps: Sequence[str], canceled_window: Mapping[str, str] | None = None
) -> tuple[str, ...]:
    """The merges of *merges* that no review covers: no own stamp reaches them, or they lie in a canceled window (FR-004).

    The one statement of which merges FR-004 judges, read by the claim-time verdict
    (:func:`unreviewed_resolution_merges`) and by the gate's advisory ``unreviewed_merges`` alike.
    The reach rule is the gate's own predicate
    (:func:`~specify_cli.consolidation.reconciliation_authorship.merge_reviewed_by_own_stamps`): only
    the merge's OWN lane's approval stamps count, pre-sync stamps included. A merge *canceled_window*
    names (``{merge: canceled work package}``) was made inside that canceled work package's window, so a
    later approval reaching it does not review it (addendum 6).
    """
    from .reconciliation_authorship import merge_reviewed_by_own_stamps

    window = canceled_window or {}
    return tuple(sha for sha in merges if sha in window or not merge_reviewed_by_own_stamps(repo_root, sha, own_stamps))


def _attributes_at(repo_root: Path, paths: Sequence[str], source: str) -> list[str]:
    from .merge_attribute_guard import check_merge_attributes

    return [values["merge"] for values in check_merge_attributes(repo_root, paths, source=source)]


def _recorded_merge_attributes_hold(repo_root: Path, sha: str, attributes_source: str | None) -> bool:
    """True iff a recorded merge *sha* was made under the merge attributes the claim trusts (binding addendum 1).

    The FR-010 guard runs on every path the merge changed against either parent, with the claim's
    pre-run target tip as *attributes_source*. The guard reads the checkout this run works in, while
    the tool made the merge in the lane's checkout: so the ``merge`` attribute of each path, read from
    the merge commit and from each parent (``git check-attr --source``, git >= 2.40), must also equal
    the one the target tip commits. Any refusal, probe error, missing source or older git is False:
    the merge is then judged as a hand merge (fail closed).
    """
    from specify_cli.git.merge_tree_probe import check_attr_source_available

    from .merge_attribute_guard import assert_registered_merge_behaviour

    if attributes_source is None:
        return False
    try:
        parents = commit_parents(repo_root, sha)
        paths = paths_changed_against_parents(repo_root, sha, parents)
        assert_registered_merge_behaviour(repo_root, paths, attributes_source=attributes_source)
        if not paths:
            return True
        if not check_attr_source_available(repo_root):
            return False
        trusted = _attributes_at(repo_root, paths, attributes_source)
        return all(_attributes_at(repo_root, paths, source) == trusted for source in (sha, *parents))
    except GitProbeError:
        logger.debug("recorded merge %s: its merge attributes cannot be confirmed; judged as a hand merge", sha, exc_info=True)
        return False


def _recorded_resolution_attributable(repo_root: Path, sha: str, own_paths: Sequence[str], attributes_source: str | None) -> bool:
    """True iff each of *own_paths* is, in merge *sha*, the ``(mode, oid)`` of one of its parents or of *attributes_source* (#5604 A2).

    The reconciliation gate never reads the auto-rebase record; it attributes a recorded merge's
    resolved bytes like any content. Bytes a parent or the claim's pre-run target tip already holds
    (a take-one-side or target-owned resolution) are attributable or unchanged on landing; any other
    resolution, made after the approval, is attributable to no approved work package, so the gate
    FAILs it. The claim skips only the first kind. Any probe error is False (the merge is refused).
    """
    if not own_paths:
        return True
    try:
        sources = [*commit_parents(repo_root, sha), *([attributes_source] if attributes_source else [])]
        return all(any(_entry_key(repo_root, sha, path) == _entry_key(repo_root, source, path) for source in sources) for path in own_paths)
    except (GitProbeError, GitCommandError, ValueError):
        logger.debug("recorded merge %s: whether its resolution is attributable cannot be read; it is refused", sha, exc_info=True)
        return False


def _own_paths(repo_root: Path, sha: str, attributes_source: str | None, memo: dict[str, tuple[str, ...]] | None) -> tuple[str, ...]:
    """*sha*'s own-content paths from THIS call of the raising probe; a success is stored in *memo* for the claim's advisory reader."""
    own = tuple(merge_own_changed_paths(repo_root, sha, attributes_source=attributes_source))
    if memo is not None:
        memo[sha] = own
    return own


def unreviewed_resolution_merges(
    repo_root: Path,
    *,
    lane_id: str,
    branch: str,
    wp_ids: Sequence[str],
    merges: Iterable[str],
    is_recorded: Callable[[str], bool],
    is_bookkeeping: Callable[[str], bool],
    attributes_source: str | None = None,
    canceled_window: Mapping[str, str] | None = None,
    memo: dict[str, tuple[str, ...]] | None = None,
) -> tuple[BoundRefusal, ...]:
    """``RESOLUTION_MERGE_UNREVIEWED`` refusals for *lane_id*: merges carrying their own content that no review covers (FR-004).

    *merges* are the lane's merges no review covers (:func:`unreviewed_merge_candidates` over
    :func:`merges_beyond`, every parent walked). *canceled_window* names the ones made inside a
    canceled work package's window, for the text. Each one is skipped when

    * its own content (:func:`~specify_cli.consolidation.git_probes.merge_own_changed_paths`, run
      here behind the FR-010 guard with *attributes_source*) has no non-bookkeeping path;
    * *is_recorded* says the tool made it (the auto-rebase record, exact SHA), its merge attributes
      hold (:func:`_recorded_merge_attributes_hold`) AND each own path kept a parent's or the target
      tip's entry (:func:`_recorded_resolution_attributable`, #5604 review fold A2: the only recorded
      resolutions the gate accepts); otherwise it is judged as a hand merge.

    The verdict comes only from this function's own probe call; *memo* only records a successful
    result for the claim's advisory reader. Every probe error, an *is_recorded* error included,
    raises :class:`~specify_cli.consolidation.git_probes.GitProbeError` (NFR-002): nothing passes
    for want of an answer.
    """
    refusals: list[BoundRefusal] = []
    for sha in merges:
        canceled_wp = (canceled_window or {}).get(sha)
        recorded = is_recorded(sha) and _recorded_merge_attributes_hold(repo_root, sha, attributes_source)
        own = [path for path in _own_paths(repo_root, sha, attributes_source, memo) if not is_bookkeeping(path)]
        if own and not (recorded and _recorded_resolution_attributable(repo_root, sha, own, attributes_source)):
            refusals.append(
                BoundRefusal(
                    BoundRefusalCode.RESOLUTION_MERGE_UNREVIEWED,
                    lane_id,
                    branch,
                    tuple(wp_ids),
                    commits=(sha,),
                    path=own[0],
                    own_path_count=len(own),
                    canceled_wp=canceled_wp,
                    kept_one_side=kept_one_side(repo_root, sha, own),
                )
            )
    return tuple(refusals)


def resolves_commit(repo_root: Path, ref: str) -> bool:
    """True iff *ref* names a commit now."""
    try:
        resolve_commit(repo_root, ref)
    except GitProbeError:
        return False
    return True


def approval_stamps(events: Sequence[StatusEvent], wp_ids: Iterable[str], accepting: Collection[str]) -> dict[str, str | None]:
    """``{wp_id: approval stamp or None}`` for *wp_ids*, in the given order (:func:`approval_stamp` each)."""
    return {wp_id: approval_stamp(events, wp_id, accepting) for wp_id in wp_ids}


def approval_presync_stamps(events: Sequence[StatusEvent], wp_ids: Iterable[str], accepting: Collection[str]) -> dict[str, str | None]:
    """``{wp_id: pre-sync stamp or None}`` for *wp_ids*, in the given order (:func:`approval_presync_stamp` each, #7802)."""
    return {wp_id: approval_presync_stamp(events, wp_id, accepting) for wp_id in wp_ids}


def _resolve_stamps(
    repo_root: Path,
    *,
    stamps: Mapping[str, str | None],
    presync_stamps: Mapping[str, str | None] | None,
    lane_id: str,
    branch: str,
    lane_tip: str,
) -> tuple[BoundRefusal | None, dict[str, str]]:
    """``(refusal, {wp_id: effective stamp})`` for *stamps* on *lane_tip* (the stamp-resolution half of :func:`check_lane`).

    Every work package with no stamp refuses together (``APPROVAL_STAMP_MISSING``), before any
    reachability probe; else the first work package, in *stamps* order, whose effective stamp
    (:func:`effective_stamp`: its ``lane_head``, else its *presync_stamps* entry) *lane_tip* does
    not reach refuses (``APPROVAL_STAMP_NOT_ON_LANE``, with the ``absent_from_clone`` /
    ``not_on_lane`` detail). A probe error raises
    :class:`~specify_cli.consolidation.git_probes.GitProbeError`.
    """
    missing = tuple(wp_id for wp_id, stamp in stamps.items() if stamp is None)
    if missing:
        return BoundRefusal(BoundRefusalCode.APPROVAL_STAMP_MISSING, lane_id, branch, missing), {}
    effective: dict[str, str] = {}
    for wp_id, stamp in stamps.items():
        metadata = {LANE_HEAD_KEY: stamp, LANE_HEAD_PRESYNC_KEY: (presync_stamps or {}).get(wp_id)}
        verdict = effective_stamp(repo_root, metadata, lane_tip)
        if verdict.stamp is None:
            refusal = BoundRefusal(BoundRefusalCode.APPROVAL_STAMP_NOT_ON_LANE, lane_id, branch, (wp_id,), stamp=stamp, stamp_detail=verdict.detail)
            return refusal, {}
        effective[wp_id] = verdict.stamp
    return None, effective


def check_lane(
    repo_root: Path,
    *,
    events: Sequence[StatusEvent],
    lane_id: str,
    branch: str,
    approved_wp_ids: Iterable[str],
    accepting: Collection[str],
    claim_base: str,
    anchors: Iterable[str],
    is_bookkeeping: Callable[[str], bool],
    tip: str | None = None,
    exempt: frozenset[str] | None = None,
) -> BoundRefusal | None:
    """Refuse *lane_id* when it is not within what review approved, else ``None`` (plan D-2).

    *accepting* are the lifecycle's accepted states (:func:`_newest_approval`).
    *branch* names the lane in the refusal; *tip* (default *branch*) is what is read, so a
    caller that froze the lane tip once reads exactly that commit. *anchors* are the
    lane-base anchors (dependency-lane tips, the target's pre-consolidation tip, the
    other lanes' approval stamps); *claim_base* bounds the lane's own range and must
    predate every commit the run merges (a live mission-branch tip does not).
    Only *approved_wp_ids* are read from *events*: a canceled work package of the lane
    covers no commit, whatever it recorded. Each approval is measured from its effective stamp
    (:func:`effective_stamp`, #7802). A lane with no commit
    beyond *claim_base* has nothing to bound and is not refused. A *claim_base* or lane tip that
    does not resolve raises :class:`~specify_cli.consolidation.git_probes.GitProbeError`: the
    check never passes for want of an answer, and every caller turns the error into a refusal.
    *exempt* is the lane's exempt set when the caller already computed it from *anchors*
    (:func:`~specify_cli.consolidation.wp_attribution.lane_exempt_commits`, once per lane,
    NFR-007); ``None`` computes it here, as every caller before the window model did.
    """
    refusal, _effective = check_lane_effective(
        repo_root,
        events=events,
        lane_id=lane_id,
        branch=branch,
        approved_wp_ids=approved_wp_ids,
        accepting=accepting,
        claim_base=claim_base,
        anchors=anchors,
        is_bookkeeping=is_bookkeeping,
        tip=tip,
        exempt=exempt,
    )
    return refusal


def check_lane_effective(
    repo_root: Path,
    *,
    events: Sequence[StatusEvent],
    lane_id: str,
    branch: str,
    approved_wp_ids: Iterable[str],
    accepting: Collection[str],
    claim_base: str,
    anchors: Iterable[str],
    is_bookkeeping: Callable[[str], bool],
    tip: str | None = None,
    exempt: frozenset[str] | None = None,
) -> tuple[BoundRefusal | None, dict[str, str] | None]:
    """:func:`check_lane`'s verdict plus ``{wp_id: effective stamp}`` (#7802), read with no extra git probe.

    The second item is ``None`` when the lane has no commit beyond *claim_base* (nothing to
    bound, nothing for a second tier to judge) or the lane refused on its stamps; otherwise it
    maps every work package of *approved_wp_ids* to the stamp the lane contains, which a second
    tier (``write_branch_bound``) uses as its window end.
    """
    lane_tip = tip or branch
    if not commits_in_range(repo_root, claim_base, lane_tip):
        return None, None
    approved = tuple(sorted(approved_wp_ids))
    refusal, effective = _resolve_stamps(
        repo_root,
        stamps=approval_stamps(events, approved, accepting),
        presync_stamps=approval_presync_stamps(events, approved, accepting),
        lane_id=lane_id,
        branch=branch,
        lane_tip=lane_tip,
    )
    if refusal is not None:
        return refusal, None
    covered = list(effective.values())
    exempt_set = lane_exempt_commits(repo_root, claim_base, anchors) if exempt is None else exempt
    beyond = [sha for sha in commits_beyond(repo_root, lane_tip, [claim_base, *covered]) if sha not in exempt_set]
    content = content_commits(repo_root, beyond, is_bookkeeping)
    if not content:
        return None, effective
    moved = BoundRefusal(
        BoundRefusalCode.LANE_MOVED_AFTER_APPROVAL,
        lane_id,
        branch,
        approved,
        commits=tuple(sha for sha, _path in content),
        path=content[0][1],
    )
    return moved, effective


__all__ = [
    "BoundRefusal",
    "BoundRefusalCode",
    "approval_presync_stamp",
    "approval_stamp",
    "approval_stamps",
    "check_lane",
    "check_lane_effective",
    "commits_beyond",
    "content_commits",
    "merges_beyond",
    "move_back_command",
    "render_refusals",
    "resolves_commit",
    "unreviewed_merge_candidates",
    "unreviewed_resolution_merges",
    "unstamped_approval_warning",
]
