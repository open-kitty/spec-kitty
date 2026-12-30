"""Owned-file evidence of a work package: the inputs of the ``implementation-ready`` guard and the planning-lane credit rule.

**The guard (FR-024, FR-025; Operator ruling of 28 Dec 2026).** :func:`owned_change_verdict`
decides whether a work package's work window holds a change to its ``owned_files``. The work window
opens at the ``policy_metadata.wp_window`` recorded on the move that opened the work package's
current cycle (``claimed`` / ``in_progress``, #7403, :func:`~specify_cli.status.window_open_of`) and
runs to the head of the branch its work is written to now (:func:`~specify_cli.status.read_lane_head`:
its lane branch, a ``single_branch`` Mission's write branch, an owned checkout's, or, since FR-022,
the planning lane's write branch). No planning-specific window is read. A window that is not
recorded or cannot be read, and ownership that cannot be resolved, are indeterminate, never a pass:
the guard's ``on_indeterminate`` decides (Open Packs v0.6.0 refuses). A task file that authors
``owned_files: []`` declares that the work package owes no implementation (:class:`WpOwnership`);
an omitted key declares nothing.

**Retired (Operator ruling, 28 Dec 2026).** Core's interim owned-file and review-independence
checks at ``accept``, ``consolidate`` and ``move-task`` (``IMPLEMENTATION_MISSING``,
``REVIEW_NOT_INDEPENDENT``, ``IMPLEMENTATION_UNREADABLE``, ``EVIDENCE_WINDOW_UNCOMPUTABLE``,
``OWNERSHIP_UNRESOLVED``, their ``SINGLE_BRANCH_*`` aliases and ``OWNED_IMPLEMENTATION_MISSING``)
are deleted for every definition: the recorded lifecycle's guards are the authority. The codes
below are the guard's evidence codes.

**The planning-lane credit rule (kept, FR-021).** Before a default Mission (``topology_source:
default``) lands, its planning lane writes to the Mission branch (the coordination branch), and
consolidation credits a planning work package's authorship only on its own window
``<commit introducing its window-opening status event>..<Mission branch>``
(:func:`planning_evidence_window`), bounded by its approval (:func:`planning_approval_end`), with
ownership read as committed (:func:`read_wp_ownership_at_ref`; ``consolidation.planning_lane_walk``).
"""

from __future__ import annotations

import functools
import logging
import re
import tempfile
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from specify_cli.consolidation.canceled_attestation import ATTESTATION_KEY
from specify_cli.consolidation.git_probes import GitProbeError, _has_branch_ref, changed_paths_in_range, resolve_commit, sha_reachable_from
from specify_cli.lanes.compute import is_planning_lane
from specify_cli.lanes.for_review_gate import status_only_excluded_prefixes
from specify_cli.lanes.models import ExecutionLane, LanesManifest
from specify_cli.ownership.matching import matches_owned, owned_patterns
from specify_cli.status import OwnedFilesDeclaration, is_migration_actor
from specify_cli.status_lanes import REVIEWED_LANES

if TYPE_CHECKING:
    from mission_runtime import OwnedCheckout

logger = logging.getLogger(__name__)

IMPLEMENTATION_MISSING = "IMPLEMENTATION_MISSING"
IMPLEMENTATION_UNREADABLE = "IMPLEMENTATION_UNREADABLE"
EVIDENCE_WINDOW_UNCOMPUTABLE = "EVIDENCE_WINDOW_UNCOMPUTABLE"
OWNERSHIP_UNRESOLVED = "OWNERSHIP_UNRESOLVED"

#: ``policy_metadata[ATTESTATION_KEY]`` value of a no-implementation attestation. Its flag
#: (``--attest-no-implementation``) is removed and none is recorded any more; records already in a
#: status log are still read, so they are never taken for a review approval
#: (``planning_approval_end``, ``preflight``).
NO_IMPLEMENTATION = "no_implementation"

#: ``policy_metadata[ATTESTATION_KEY]`` value of a lost-window attestation
#: (``consolidate --attest-lost-window``, ``lost_window_attestation``).
LOST_WINDOW = "lost_window"

_APPROVED_MEMBERSHIP_LANES: frozenset[str] = REVIEWED_LANES


def _bookkeeping_prefixes(mission_slug: str) -> tuple[str, ...]:
    """Path prefixes that never count as implementation (the one evidence / ``for_review`` exclusion list)."""
    prefixes: tuple[str, ...] = status_only_excluded_prefixes(mission_slug)
    return prefixes


def _is_evidence_path(path: str, mission_slug: str) -> bool:
    """True when *path* is not Mission bookkeeping (the status log, ``meta.json``, ``.kittify/`` and the other tool-written Mission files)."""
    return not path.replace("\\", "/").startswith(_bookkeeping_prefixes(mission_slug))


def evidence_paths(repo_root: Path, window: tuple[str, str], mission_slug: str) -> frozenset[str]:
    """The non-bookkeeping paths whose content differs across *window*; raises :class:`GitProbeError` when unreadable."""
    base, tip = window
    return frozenset(path for _status, path in changed_paths_in_range(repo_root, base, tip) if _is_evidence_path(path, mission_slug))


def has_owned_change(paths: Iterable[str], patterns: Sequence[str]) -> bool:
    """True when some changed path matches the work package's ownership *patterns* (none: never)."""
    return bool(patterns) and any(matches_owned(path, patterns) for path in paths)


class PlanningWindowUnresolved(Exception):
    """A default Mission's planning evidence window cannot be proven (#7860, NFR-002): refuse, never pass.

    ``code`` is the neutral code to refuse with (``EVIDENCE_WINDOW_UNCOMPUTABLE`` when the start
    cannot be determined, ``IMPLEMENTATION_UNREADABLE`` when ``meta.json``, the event log or git
    cannot be read); ``detail`` says why.
    """

    def __init__(self, code: str, detail: str, *, opener_recorded: bool | None = None) -> None:
        self.code = code
        self.detail = detail
        #: ``False`` when no window-opening (claim) status event is recorded (one reopen then starts a
        #: window), ``True`` when one is recorded but its window is not usable (two reopens),
        #: ``None`` when the cause says nothing about the opener (an unreadable log, write branch or
        #: git; review 8), so :func:`planning_window_restart` prints its shared text (review 7).
        self.opener_recorded = opener_recorded
        super().__init__(f"{code}: {detail}")


#: How a refusal names the planning lane's write branch of a default Mission that has not landed.
MISSION_BRANCH_PHRASE = "the Mission branch (the coordination branch)"


_NO_OPENER = "no window-opening (claim) status event is recorded"
_RECOMMIT = (
    "commit the change to each of its owned_files again (a commit made before the new claim does not count), move it to "
    "for_review, have it reviewed and approved, then re-run"
)


def planning_window_restart(wp: str, mission: str, *, opener_recorded: bool | None = None) -> str:
    """How to start a new evidence window for a planning work package whose recorded window is not usable (#7860 review 6).

    Driven end to end through the CLI for an approved work package with no claim event and for one
    whose recorded window is not on the branch: ``implement`` refuses an approved work package
    (#7754), and a move to ``planned`` out of review is rework that keeps the old claim as the window
    start (``window_opener_events(cycle=True)``), so only a move to ``planned`` from ``claimed`` or
    ``in_progress`` starts a new window. The old work predates the new claim and no longer counts.

    *opener_recorded* (review 7, :attr:`PlanningWindowUnresolved.opener_recorded`) picks the steps:
    ``False`` (no window-opening event is recorded, so the first claim opens the window) needs one
    reopen; ``True`` (one is recorded but its window is not usable) needs two; ``None`` (a
    shared text that cannot know) prints both and says which applies when.
    """
    reopen = f"`spec-kitty agent tasks move-task {wp} --to planned --review-feedback-file <file> --mission {mission}`"
    implement = f"`spec-kitty agent action implement {wp} --agent <agent> --mission {mission}`"
    starts = f"which starts it at the head of {MISSION_BRANCH_PHRASE}"
    if opener_recorded is False:
        return (
            f"{_NO_OPENER} for {wp}, so its first claim starts the window: if {wp} is approved, done, for_review or in_review, "
            f"first reopen it with {reopen} (the work package is reviewed and approved again); claim it with {implement}, "
            f"{starts}; {_RECOMMIT}"
        )
    first = f"if {wp} is approved, done, for_review or in_review, first reopen it with {reopen} and claim it with {implement} "
    second = f"run {reopen} again (a move to planned from claimed or in_progress starts a new window) and {implement}, {starts}"
    if opener_recorded:
        return (
            f"{first}(a move out of review keeps the old claim as the window start, and the work package is reviewed and approved "
            f"again); then start a new window: {second}; {_RECOMMIT}"
        )
    return (
        f"{first}(the work package is reviewed and approved again); when a window-opening (claim) status event is recorded but "
        f"its window is not usable, a move out of review keeps that old claim as the window start, so then start a new window: "
        f"{second}; when none is recorded, that first claim already starts the window; {_RECOMMIT}"
    )


def _planning_window_end(repo_root: Path, lanes_manifest: LanesManifest) -> str | None:
    """The Mission branch when a default Mission that has not landed writes its planning lane there, else ``None``.

    Reads the one write-branch rule (``mission_runtime.planning_write_ref``, looked up at call
    time); a Mission with no ``meta.json`` anywhere (legacy) or an explicit topology reads
    ``None`` (FR-006).
    """
    import mission_runtime

    try:
        ref = mission_runtime.planning_write_ref(repo_root, lanes_manifest.mission_slug, lanes_manifest.target_branch)
    except (mission_runtime.PlanningWriteRefUnavailable, mission_runtime.PlanningCheckoutMissing) as exc:
        raise PlanningWindowUnresolved(IMPLEMENTATION_UNREADABLE, f"the branch its planning lane writes to cannot be decided ({exc})") from exc
    return ref.branch if ref.on_mission_branch else None


def _planning_upstreams(repo_root: Path, lanes_manifest: LanesManifest, mission_branch: str) -> Callable[[], tuple[str, ...]]:
    return functools.partial(_upstream_refs, repo_root, lanes_manifest.mission_slug, mission_branch, None)


def _planning_window_start(repo_root: Path, lanes_manifest: LanesManifest, wp_id: str, events: Sequence[Any] | None, mission_branch: str) -> str:
    """The commit *wp_id*'s recorded work window opens at on *mission_branch* (operator ruling 2026-11-25).

    The ``wp_window`` its current cycle's opening move recorded, read by the rule every other work
    window uses (:func:`_work_window_open`, a rebased branch included). Raises
    :class:`PlanningWindowUnresolved` when the history or git is unreadable, no opener is recorded, or
    the recorded window is not usable on the Mission branch.
    """
    from specify_cli.status import window_opener_events

    if events is None:
        raise PlanningWindowUnresolved(IMPLEMENTATION_UNREADABLE, "the status history could not be read")
    selection = window_opener_events(events, wp_id, cycle=True)
    if not (selection.candidates or selection.skipped):
        raise PlanningWindowUnresolved(EVIDENCE_WINDOW_UNCOMPUTABLE, f"{_NO_OPENER} for {wp_id}", opener_recorded=False)
    try:
        start, why = _work_window_open(repo_root, events, wp_id, mission_branch, _planning_upstreams(repo_root, lanes_manifest, mission_branch))
    except GitProbeError as exc:
        raise PlanningWindowUnresolved(IMPLEMENTATION_UNREADABLE, f"git could not read the history of the Mission branch {mission_branch} ({exc})") from exc
    if start is None:
        raise PlanningWindowUnresolved(EVIDENCE_WINDOW_UNCOMPUTABLE, f"on the Mission branch {mission_branch}, {why}", opener_recorded=True)
    return start


def _newest_forced_approval(events: Sequence[Any], wp_id: str) -> Any | None:
    """*wp_id*'s newest recorded move into ``approved`` that is no review approval (an operator's forced move, never an attestation), or ``None``.

    The fallback bound of :func:`planning_approval_end`: the documented remedy for a dropped
    planning work package forces it to ``approved`` and attests it, and no review is recorded.
    Taking that recorded operator act as the end still bounds the credit (later changes never
    count); a review approval, when there is one, always decides first.
    """
    newest: Any | None = None
    for event in events:
        if event.wp_id != wp_id or str(event.to_lane) != "approved" or is_migration_actor(getattr(event, "actor", "")):
            continue
        if not _is_no_implementation_attestation(event):
            newest = event
    return newest


def planning_approval_end(repo_root: Path, lanes_manifest: LanesManifest, wp_id: str, events: Sequence[Any] | None) -> str:
    """The head of the Mission branch that *wp_id*'s newest approval recorded, the end of its credit window (#7860 review M1).

    The planning lane's approval bound, as the approval stamp is a code lane's: a change to an owned
    path after the head the approval was recorded at is never approved authorship. The approval is
    the one the code lanes' bound reads (``approved_bound.newest_approval_event``: not the
    ``approved -> done`` restamp, not a migration event, not a forced move that records no review);
    with none, the newest forced move into ``approved`` (:func:`_newest_forced_approval`). Its
    ``lane_head`` is followed to its copy on a rebased branch, like the window start.
    Raises :class:`PlanningWindowUnresolved` when the history or git is unreadable, no approval is
    recorded, the shape is not the Mission-branch window, or the approval recorded no head that is on it.
    """
    from specify_cli.consolidation.approved_bound import newest_approval_event
    from specify_cli.status import stamp_of

    if events is None:
        raise PlanningWindowUnresolved(IMPLEMENTATION_UNREADABLE, "the status history could not be read")
    mission_branch = _planning_window_end(repo_root, lanes_manifest)
    if mission_branch is None:
        raise PlanningWindowUnresolved(EVIDENCE_WINDOW_UNCOMPUTABLE, f"the planning lane of {lanes_manifest.mission_slug} does not write to the Mission branch")
    approval = newest_approval_event(events, wp_id) or _newest_forced_approval(events, wp_id)
    if approval is None:
        raise PlanningWindowUnresolved(EVIDENCE_WINDOW_UNCOMPUTABLE, f"no approval is recorded for {wp_id}")
    recorded = stamp_of(approval)
    if recorded is None:
        raise PlanningWindowUnresolved(EVIDENCE_WINDOW_UNCOMPUTABLE, f"the approval of {wp_id} recorded no branch head")
    try:
        if sha_reachable_from(repo_root, recorded, mission_branch):
            return recorded
        end, miss = _rebased_open(repo_root, recorded, mission_branch, _planning_upstreams(repo_root, lanes_manifest, mission_branch))
    except GitProbeError as exc:
        raise PlanningWindowUnresolved(IMPLEMENTATION_UNREADABLE, f"git could not read the history of the Mission branch {mission_branch} ({exc})") from exc
    if end is None:
        raise PlanningWindowUnresolved(EVIDENCE_WINDOW_UNCOMPUTABLE, f"the head {recorded} the approval of {wp_id} recorded is not on {mission_branch}, and {miss}")
    return end


def planning_evidence_window(
    repo_root: Path,
    lanes_manifest: LanesManifest,
    lane: ExecutionLane,
    wp_id: str,
    events: Callable[[], Sequence[Any] | None],
) -> tuple[str, str] | None:
    """The ONE decision of a planning work package's evidence window (#7860, FR-003/FR-005/FR-010).

    ``(start, mission_branch)`` for a work package of the planning lane of a default Mission that
    has not landed: the start is where the work package's recorded work window opens on the
    Mission branch, so Mission content authored before the claim never
    counts. ``None`` for every other shape (a code lane, an explicit topology, a landed or legacy
    Mission), where the planning-lane credit rule does not apply. *events* returns the status events in
    append order (``None`` when unreadable); it is called only for the shape that needs it.
    Raises :class:`PlanningWindowUnresolved` when the end or the start cannot be proven.
    """
    if not is_planning_lane(lane):
        return None
    end = _planning_window_end(repo_root, lanes_manifest)
    if end is None:
        return None
    return (_planning_window_start(repo_root, lanes_manifest, wp_id, events(), end), end)


@dataclass(frozen=True)
class OwnedChangeVerdict:
    """What one work package's owned-file evidence came to at a move (:func:`owned_change_verdict`).

    ``code`` is ``None`` when its work window holds a change to its ``owned_files``; otherwise
    ``IMPLEMENTATION_MISSING`` (the window was read and holds none) or an indeterminate code
    (``EVIDENCE_WINDOW_UNCOMPUTABLE``: no window is recorded or there is no branch to bound it;
    ``IMPLEMENTATION_UNREADABLE``: the status log or the window cannot be read). ``window`` is the
    ``(open, tip)`` diffed when there is one; ``detail`` says why there is none or why it could not be read.
    """

    code: str | None
    window: tuple[str, str] | None = None
    detail: str = ""

    @property
    def present(self) -> bool:
        return self.code is None


#: Why a work package with no lane branch or write branch has no work window.
_NO_WINDOW_BRANCH = "it has no lane branch or write branch whose head bounds a work window (no lanes.json, or no lanes.json entry)"


#: Why the recorded window-open commit has no rebased copy to follow, by ``follow_pin_by_patch_id`` miss.
_REBASE_MISS = {
    "no_patch_id": "it carries no change to follow",
    "no_match": "no commit on the branch carries its change",
    "ambiguous": "more than one commit on the branch carries its change",
    "upstream_only": "only the branch it was rebased onto carries its change",
}


def _rebased_open(repo_root: Path, recorded: str, tip: str, upstream_refs: Callable[[], tuple[str, ...]]) -> tuple[str | None, str]:
    """``(SHA, "")`` of the rebased copy of the *recorded* window-open commit on *tip*, or ``(None, why)`` (Operator ruling, 29 Dec 2026).

    A rebase rewrites SHAs and keeps each commit's change, so the copy is the one commit with the
    same patch-id, found by the rule the planning pin follows
    (:func:`~specify_cli.lanes.planning_base.follow_pin_by_patch_id`). None, or more than one, is no
    copy: the window stays unusable, never guessed. Raises :class:`GitProbeError` when git fails.
    """
    from specify_cli.lanes.planning_base import follow_pin_by_patch_id

    try:
        resolve_commit(repo_root, recorded)
    except GitProbeError:
        return None, "the commit is not in this clone"
    follow = follow_pin_by_patch_id(repo_root, recorded, tip, upstream_refs=upstream_refs())
    return follow.sha, "" if follow.miss is None else _REBASE_MISS[follow.miss]


def _work_window_open(repo_root: Path, events: Sequence[Any], wp_id: str, tip: str, upstream_refs: Callable[[], tuple[str, ...]]) -> tuple[str | None, str]:
    """``(open SHA, "")`` of *wp_id*'s recorded work window on *tip*, or ``(None, why)`` when it has none (a typed gap).

    A recorded commit that a rebase took off the branch is followed to its copy (:func:`_rebased_open`).
    """
    from specify_cli.status import WindowGapReason, WindowOpen, window_open_of

    def is_ancestor(ancestor: str, descendant: str) -> bool:
        reachable: bool = sha_reachable_from(repo_root, ancestor, descendant)
        return reachable

    outcome = window_open_of(events, wp_id, on_lane=lambda sha: is_ancestor(sha, tip), is_ancestor=is_ancestor)
    if isinstance(outcome, WindowOpen):
        return outcome.sha, ""
    cause = f": {outcome.detail}" if outcome.detail else ""
    if outcome.reason is WindowGapReason.NOT_ON_LANE and outcome.sha:
        copy, miss = _rebased_open(repo_root, outcome.sha, tip, upstream_refs)
        if copy is not None:
            return copy, ""
        cause = f": {outcome.sha} is not on the branch, and {miss}"
    return None, f"its work window is not usable ({outcome.reason.report_text}{cause})"


def _upstream_refs(repo_root: Path, mission_slug: str, branch: str, owned: OwnedCheckout | None) -> tuple[str, ...]:
    """The branches whose copy of a commit is not the Mission's own, for the write branch *branch*."""
    from specify_cli.lanes.planning_base import upstream_refs_of
    from specify_cli.lanes.single_branch_landing import stored_mission_meta

    target = stored_mission_meta(repo_root, mission_slug, owned=owned).get("target_branch")
    return upstream_refs_of(repo_root, branch, target if isinstance(target, str) else "")


def _planning_window_before_landing(
    repo_root: Path, mission_slug: str, wp_id: str, events: Sequence[Any], landed_head: str, written_to: str
) -> tuple[str, str] | None:
    """``(open SHA, Mission branch tip)`` of a planning work package whose window opened before its Mission landed, else ``None``.

    A default Mission's planning lane writes to the Mission branch until the landing and to
    *written_to*, the target, after it. ``consolidate`` records ``done`` after the landing, and a
    squash leaves the recorded window start off the target, so that window is read where the work
    was written. ``None`` when the start is on *landed_head*, or there is no such branch.
    Raises :class:`GitProbeError` when git fails.
    """
    from specify_cli.lanes.single_branch_landing import stored_mission_meta
    from specify_cli.status import WindowGapReason, WindowOpen, window_open_of

    def is_ancestor(ancestor: str, descendant: str) -> bool:
        reachable: bool = sha_reachable_from(repo_root, ancestor, descendant)
        return reachable

    outcome = window_open_of(events, wp_id, on_lane=lambda sha: is_ancestor(sha, landed_head), is_ancestor=is_ancestor)
    if isinstance(outcome, WindowOpen) or outcome.reason is not WindowGapReason.NOT_ON_LANE:
        return None
    mission_branch = stored_mission_meta(repo_root, mission_slug).get("mission_branch")
    if not isinstance(mission_branch, str) or not mission_branch or mission_branch == written_to:
        return None
    ref = f"refs/heads/{mission_branch}"
    if not _has_branch_ref(repo_root, ref):
        return None
    tip = resolve_commit(repo_root, ref)
    start, _why = _work_window_open(repo_root, events, wp_id, tip, functools.partial(_upstream_refs, repo_root, mission_slug, mission_branch, None))
    return None if start is None else (start, tip)


def owned_change_verdict(
    repo_root: Path,
    mission_slug: str,
    wp_id: str,
    patterns: Sequence[str],
    events: Callable[[], Sequence[Any] | None],
    *,
    owned: OwnedCheckout | None = None,
) -> OwnedChangeVerdict:
    """The one decision of whether *wp_id*'s work window holds a change to its ``owned_files`` (``implementation-ready``, FR-025).

    The window runs from the ``wp_window`` its current cycle's opening move recorded to the head of
    the branch its work is written to now, read by the same reader that stamps both
    (:func:`~specify_cli.status.read_lane_head`, with the same *owned* fact). It is a tree diff
    without Mission bookkeeping, so a change committed and then reverted counts as nothing. When a
    rebase took the recorded opening commit off that branch, the window opens at its one rebased
    copy (:func:`_rebased_open`). A planning work package of a landed Mission is read where its
    window opened (:func:`_planning_window_before_landing`). *events*
    returns the status events in append order (``None`` when unreadable).
    """
    from specify_cli.status import read_lane_head

    reading = read_lane_head(repo_root=repo_root, mission_slug=mission_slug, wp_id=wp_id, owned=owned)
    if reading.sha is None or reading.branch is None:
        why = reading.detail if reading.cause is not None else _NO_WINDOW_BRANCH
        return OwnedChangeVerdict(code=EVIDENCE_WINDOW_UNCOMPUTABLE, detail=why)
    recorded = events()
    if recorded is None:
        return OwnedChangeVerdict(code=IMPLEMENTATION_UNREADABLE, detail="the Mission's recorded status could not be read")
    tip = reading.sha
    open_sha: str | None
    try:
        planned = _planning_window_before_landing(repo_root, mission_slug, wp_id, recorded, tip, reading.branch) if reading.planning_lane else None
        if planned is not None:
            (open_sha, tip), why = planned, ""
        else:
            open_sha, why = _work_window_open(repo_root, recorded, wp_id, tip, functools.partial(_upstream_refs, repo_root, mission_slug, reading.branch, owned))
    except GitProbeError as exc:
        return OwnedChangeVerdict(code=IMPLEMENTATION_UNREADABLE, detail=str(exc))
    if open_sha is None:
        return OwnedChangeVerdict(code=EVIDENCE_WINDOW_UNCOMPUTABLE, detail=why)
    verdict = OwnedChangeVerdict(code=None, window=(open_sha, tip))
    try:
        paths = evidence_paths(repo_root, (open_sha, tip), mission_slug)
    except GitProbeError as exc:
        return replace(verdict, code=IMPLEMENTATION_UNREADABLE, detail=str(exc))
    if has_owned_change(paths, patterns):
        return verdict
    return replace(verdict, code=IMPLEMENTATION_MISSING)


def guard_evidence(
    repo_root: Path,
    mission_slug: str,
    planning_dir: Path,
    wp_id: str,
    events: Callable[[], Sequence[Any] | None],
    *,
    owned: OwnedCheckout | None = None,
    lost_window_attested: bool = False,
) -> tuple[str | None, str]:
    """``(code, detail)`` of the ``implementation-ready`` guard's owned-file evidence for *wp_id*; ``code`` is ``None`` when it passes.

    The one answer both the move (``status.emit._infer_owned_change``) and consolidate's check before
    anything moves (``status.done_move_evidence``) read. A task file that authors ``owned_files: []``
    owes no implementation, so it passes with no change (Operator ruling, 28 Dec 2026); an omitted key
    declares nothing. *lost_window_attested* says that the move itself carries the operator's
    ``consolidate --attest-lost-window`` attestation (Operator ruling, 29 Dec 2026): it lifts a work
    window that cannot be determined, and nothing else.
    """
    declared, unresolved = read_wp_ownership_declared(repo_root, mission_slug, planning_dir, [wp_id], owned=owned)
    ownership = declared.get(wp_id)
    if ownership is None:
        return OWNERSHIP_UNRESOLVED, f"{wp_id}'s owned_files cannot be read ({unresolved.get(wp_id, 'no task file declares it')})"
    if ownership.owes_no_implementation:
        return None, f"{wp_id} declares owned_files: [] (it owes no implementation)"
    verdict = owned_change_verdict(repo_root, mission_slug, wp_id, ownership.patterns, events, owned=owned)
    if verdict.code == EVIDENCE_WINDOW_UNCOMPUTABLE and lost_window_attested:
        return None, f"{wp_id} has no work window ({verdict.detail}); the operator attested its reviewed work at consolidate"
    return verdict.code, _evidence_detail(wp_id, verdict)


def _evidence_detail(wp_id: str, verdict: OwnedChangeVerdict) -> str:
    """What the evidence read: the work window diffed, or why there is none."""
    if verdict.window is None:
        return (
            f"{wp_id} has no work window: {verdict.detail}. Reset it to planned from in_progress "
            "with --review-feedback-file (a reset out of review keeps the old window), "
            "claim it again and commit its change after that claim, "
            "or, when the work is there and reviewed, move it to approved with --force and a --note that says so. "
            "Only `spec-kitty consolidate` moves it to done; there, --attest-lost-window covers a window that is lost"
        )
    base, tip = verdict.window
    if verdict.present:
        return f"{wp_id}'s work window {base}..{tip} changes its owned_files"
    if verdict.detail:
        return f"{wp_id}'s work window {base}..{tip} could not be read: {verdict.detail}"
    return f"no change to {wp_id}'s owned_files in its work window {base}..{tip}"


def is_lost_window_attestation(policy_metadata: Mapping[str, object] | None) -> bool:
    """True iff *policy_metadata* marks a ``consolidate --attest-lost-window`` attestation."""
    return bool(policy_metadata) and (policy_metadata or {}).get(ATTESTATION_KEY) == LOST_WINDOW


def is_no_implementation_attestation(policy_metadata: Mapping[str, object] | None) -> bool:
    """True iff *policy_metadata* marks a (historical) no-implementation attestation."""
    return bool(policy_metadata) and (policy_metadata or {}).get(ATTESTATION_KEY) == NO_IMPLEMENTATION


def _is_no_implementation_attestation(event: Any) -> bool:
    metadata = getattr(event, "policy_metadata", None) or {}
    return metadata.get(ATTESTATION_KEY) == NO_IMPLEMENTATION and not is_migration_actor(getattr(event, "actor", ""))


def _approved_wp_ids(work_packages: Mapping[str, Any], excluded_canceled_wp_ids: frozenset[str]) -> list[str]:
    """Approved (or already-done), non-canceled work package ids of the reduced snapshot, sorted."""
    return sorted(
        wp for wp, state in work_packages.items() if wp not in excluded_canceled_wp_ids and str((state or {}).get("lane", "")) in _APPROVED_MEMBERSHIP_LANES
    )


def _wp_task_dir(repo_root: Path, mission_slug: str, feature_dir: Path, *, owned: OwnedCheckout | None = None) -> Path:
    """The mission dir the ``tasks/`` work-package files are read from.

    Without *owned*, ``WORK_PACKAGE_TASK`` belongs to PRIMARY, never a possibly stale
    coordination copy (#2118). A validated *owned* fact selects the placement seam's
    owned authority instead (#7099). Missing ownership fails closed in either case;
    *feature_dir* is retained for compatibility, never used as a fallback.
    """
    from mission_runtime import MissionArtifactKind, placement_seam

    del feature_dir  # never a fallback: see the docstring
    primary: Path = placement_seam(repo_root, mission_slug, owned=owned).read_dir(MissionArtifactKind.WORK_PACKAGE_TASK)
    return primary


_REASON_MAX = 160
_WP_PREFIX = re.compile(r"^(WP\d+)")


def _failure_summary(exc: Exception) -> str:
    """One line naming the error class and a short message (pydantic errors read as ``msg: 'field'``)."""
    from pydantic import ValidationError

    if isinstance(exc, ValidationError):
        message = "; ".join(f"{err['msg']}: {', '.join(repr(str(part)) for part in err['loc'])}" for err in exc.errors())
    else:
        message = " ".join(str(exc).split())
    if len(message) > _REASON_MAX:
        message = message[: _REASON_MAX - 3] + "..."
    return f"{type(exc).__name__}: {message}"


def read_wp_ownership(
    repo_root: Path,
    mission_slug: str,
    feature_dir: Path,
    wp_ids: Iterable[str],
    *,
    owned: OwnedCheckout | None = None,
) -> tuple[dict[str, tuple[str, ...]], dict[str, str], Path]:
    """The wanted work packages' authored ownership globs, why each other one is unresolved, and the ``tasks/`` dir read.

    Ownership comes from static frontmatter, never runtime state. A work package that is absent from
    the first mapping is unresolved (fail closed, #7149) and the ``implementation-ready`` guard reads
    it as ``OWNERSHIP_UNRESOLVED`` (indeterminate); the second mapping holds a one-line reason for it. Unresolved means a
    missing or unreadable ``tasks/`` directory, a task file that exists but could not be read or
    validated, no task file declaring the id, or an id declared by more than one task file (or by one
    file while another could not be read), so no single declaration can be trusted. A resolved work
    package maps to its normalised patterns; an omitted ``owned_files`` maps to ``()`` like an authored
    empty list. Callers that must tell the two apart (the ``implementation-ready`` guard: an authored
    ``owned_files: []`` declares that the work package owes no implementation, an absent key declares
    nothing) read :func:`read_wp_ownership_declared`, the same parse. *owned* threads the
    validated owned-checkout fact to the one ``tasks/`` read (:func:`_wp_task_dir`, #7099).
    """
    tasks_dir = _wp_task_dir(repo_root, mission_slug, feature_dir, owned=owned) / "tasks"
    return _ownership_in_tasks_dir(tasks_dir, set(wp_ids))


def read_wp_ownership_at_ref(repo_root: Path, mission_slug: str, wp_ids: Iterable[str], ref: str) -> tuple[dict[str, tuple[str, ...]], dict[str, str]]:
    """The wanted work packages' authored ownership globs as committed at *ref*, and why each other one is unresolved.

    The same reader as :func:`read_wp_ownership` over the ``kitty-specs/<slug>/tasks/WP*.md`` files
    committed at *ref* (copied into a scratch directory), never the working tree: an uncommitted
    edit cannot change what a verdict credits (#7860 review M2). A *ref* whose ``tasks/`` tree
    cannot be listed or whose task file cannot be read leaves the affected work packages
    unresolved (fail closed).
    """
    from kernel.git import GitCommandError, blob_at, tree_paths

    wanted = set(wp_ids)
    rel = f"kitty-specs/{mission_slug}/tasks"
    try:
        entries = sorted(str(path) for path in tree_paths(repo_root, ref, pathspecs=(f"{rel}/",)))
    except GitCommandError as exc:
        return {}, dict.fromkeys(wanted, f"the tasks directory could not be listed at {ref} ({_failure_summary(exc)})")
    with tempfile.TemporaryDirectory(prefix="wp-ownership-") as scratch:
        tasks_dir = Path(scratch) / "tasks"
        tasks_dir.mkdir()
        for entry in entries:
            parent, _sep, name = entry.rpartition("/")
            if parent != rel or not (name.startswith("WP") and name.endswith(".md")):
                continue
            try:
                blob = blob_at(repo_root, ref, entry)
            except GitCommandError:
                blob = None
            # An unreadable committed file stays visible as an unreadable (empty) one.
            (tasks_dir / name).write_bytes(blob if blob is not None else b"")
        resolved, reasons, _dir = _ownership_in_tasks_dir(tasks_dir, wanted)
    return resolved, {wp: reason.replace(str(tasks_dir), f"{ref}:{rel}") for wp, reason in reasons.items()}


@dataclass(frozen=True)
class WpOwnership:
    """One work package's resolved ownership: what its task file declares and the normalised patterns."""

    declaration: OwnedFilesDeclaration
    patterns: tuple[str, ...]

    @property
    def owes_no_implementation(self) -> bool:
        """True only for an authored ``owned_files: []`` (Operator ruling, 28 Dec 2026); an absent key never."""
        return self.declaration is OwnedFilesDeclaration.DECLARED_NONE


def read_wp_ownership_declared(
    repo_root: Path,
    mission_slug: str,
    feature_dir: Path,
    wp_ids: Iterable[str],
    *,
    owned: OwnedCheckout | None = None,
) -> tuple[dict[str, WpOwnership], dict[str, str]]:
    """:func:`read_wp_ownership` with each declaration kept (declared paths, declared none, or absent)."""
    tasks_dir = _wp_task_dir(repo_root, mission_slug, feature_dir, owned=owned) / "tasks"
    declared, reasons, _tasks = _declared_ownership_in_tasks_dir(tasks_dir, set(wp_ids))
    return declared, reasons


def _ownership_in_tasks_dir(tasks_dir: Path, wanted: set[str]) -> tuple[dict[str, tuple[str, ...]], dict[str, str], Path]:
    """:func:`read_wp_ownership`'s reader over one ``tasks/`` directory."""
    declared, reasons, read_dir = _declared_ownership_in_tasks_dir(tasks_dir, wanted)
    return {wp: ownership.patterns for wp, ownership in declared.items()}, reasons, read_dir


def _declared_ownership_in_tasks_dir(tasks_dir: Path, wanted: set[str]) -> tuple[dict[str, WpOwnership], dict[str, str], Path]:
    """The one parse of the wanted work packages' ownership declarations in one ``tasks/`` directory."""
    from specify_cli.status import owned_files_declaration, read_authored_wp_frontmatter, wp_task_files

    try:
        wp_files = wp_task_files(tasks_dir)
    except OSError as exc:
        logger.debug("evidence: could not list %s", tasks_dir, exc_info=True)
        return {}, dict.fromkeys(wanted, f"the tasks directory could not be read ({tasks_dir}: {_failure_summary(exc)})"), tasks_dir
    resolved: dict[str, WpOwnership] = {}
    declared_in: dict[str, list[str]] = {}
    failures: dict[str, str] = {}
    unattributed: list[str] = []
    for wp_file in wp_files:
        try:
            meta, _body = read_authored_wp_frontmatter(wp_file)
        except Exception as exc:  # noqa: BLE001 — an unreadable WP file leaves it unresolved; the caller fails closed
            logger.debug("evidence: could not read WP frontmatter at %s", wp_file, exc_info=True)
            prefix = _WP_PREFIX.match(wp_file.name)
            if prefix:
                failures.setdefault(prefix.group(1), f"its task file {wp_file.name} exists but could not be read ({_failure_summary(exc)})")
            else:
                unattributed.append(wp_file.name)
            continue
        if meta.work_package_id in wanted:
            declared_in.setdefault(meta.work_package_id, []).append(wp_file.name)
            resolved[meta.work_package_id] = WpOwnership(owned_files_declaration(meta), owned_patterns(meta.owned_files))
    conflicts: dict[str, str] = {}
    for wp, names in declared_in.items():
        if len(names) > 1:
            conflicts[wp] = f"{wp} is declared by {len(names)} task files: {', '.join(names)}"
        elif wp in failures:
            conflicts[wp] = f"{failures[wp]}, while {names[0]} also declares {wp}"
    for wp in conflicts:
        del resolved[wp]
    suffix = f" ({len(unattributed)} task file(s) could not be read: {', '.join(unattributed)})" if unattributed else ""

    def _default(wp: str) -> str:
        if not tasks_dir.is_dir():
            return f"the tasks directory does not exist ({tasks_dir})"
        return f"no task file under {tasks_dir} declares work_package_id {wp}{suffix}"

    reasons = {wp: conflicts.get(wp) or failures.get(wp) or _default(wp) for wp in wanted if wp not in resolved}
    return resolved, reasons, tasks_dir


def _merge_base(repo_root: Path, left: str, right: str) -> str:
    """:func:`~specify_cli.core.vcs.git.git_merge_base`, failing closed: raises :class:`GitProbeError` when it cannot be read."""
    from specify_cli.core.vcs.git import git_merge_base

    sha: str | None = git_merge_base(repo_root, left, right)
    if not sha:
        raise GitProbeError(f"git merge-base {left} {right} could not be read")
    return sha


__all__ = [
    "EVIDENCE_WINDOW_UNCOMPUTABLE",
    "IMPLEMENTATION_MISSING",
    "IMPLEMENTATION_UNREADABLE",
    "LOST_WINDOW",
    "NO_IMPLEMENTATION",
    "OWNERSHIP_UNRESOLVED",
    "OwnedChangeVerdict",
    "PlanningWindowUnresolved",
    "evidence_paths",
    "guard_evidence",
    "has_owned_change",
    "is_lost_window_attestation",
    "is_no_implementation_attestation",
    "owned_change_verdict",
    "planning_approval_end",
    "planning_evidence_window",
    "planning_window_restart",
    "read_wp_ownership",
    "read_wp_ownership_declared",
    "WpOwnership",
    "read_wp_ownership_at_ref",
]
