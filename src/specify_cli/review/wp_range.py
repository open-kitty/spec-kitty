"""The review range of a work package: one owner of its range, provenance and owned-file pathspecs (#7578, IC-03).

:func:`resolve_wp_review_range` yields a :class:`WpReviewRange` on every topology: the commits
between the work package's **window open** and its newest ``for_review`` **submission**, the
owned-file commit list, numstat and out-of-map split, and how far the branch has moved past the
submitted tip. Both review entry points render from this one value (FR-012, wired in WP05/WP07);
this module renders nothing.

Resolution (each derived anchor must be an ancestor of the tip, or it is skipped):

* **Tip**: the newest non-migration ``for_review`` event of the work package after its window
  opener (never the live head). Its ``policy_metadata.lane_head`` stamp
  (``RECORDED_SUBMISSION``); else unavailable.
* **Base**: the recorded window open (``status.window_open_of``, ``RECORDED_WINDOW``); else the
  opener event's own ``lane_head`` (``OPENER_LANE_HEAD``); else unavailable.
* **Planning lane.** Its moves are stamped at the branch its work is written to (FR-022), so its
  range is read like any other. No commit introduces a status row, so none is looked up. A
  planning-lane range whose commits all touch only bookkeeping paths is unavailable
  (``planning_range_bookkeeping_only``, #7759). A work package missing from ``lanes.json`` has no
  stamp and no range.
* ``gap`` names why the recorded value was not used (the first reason seen).

Listing (a constant number of git calls, NFR-002). Pathspecs use git's default wildcard matching
(``*`` crosses ``/``, like ``fnmatch``): never ``--literal-pathspecs`` and never the ``:(glob)``
magic, so the printed review command matches the same paths. The Mission's bookkeeping prefixes
follow the resolved Mission directory name, never the caller's handle (a mid8 or ULID works):

* ``commits``: ``git log --reverse base..tip -- <listing pathspecs>``, which is exactly what the
  printed review command lists: both read :attr:`WpReviewRange.listing_pathspecs` (the owned
  pathspecs, or ``.`` plus the bookkeeping excludes when no ``owned_files`` are declared). Merge commits follow git's default walk (no ``-m``, default
  history simplification): a merge is listed when its combined diff touches the owned files, so
  the list keeps equal to the printed command; ``files`` is the tree diff ``base..tip``, which
  includes merged-in content.
* ``files`` and ``out_of_map``: one ``numstat`` tree diff ``base..tip`` without the bookkeeping
  paths, split by ``ownership.matches_owned`` (the evidence axis' matcher, so review and
  ``IMPLEMENTATION_MISSING`` agree).
* ``out_of_map_only_commits``: the non-bookkeeping commits of the range that are not in ``commits``.
* ``outside_pathspecs`` (#8807): the complement of the owned pathspecs inside the range, ``.`` with
  an ``:(exclude)`` per owned glob and per bookkeeping entry, so a printed command over them reaches
  exactly what ``out_of_map`` lists and what the ``out_of_map_only_commits`` touch. An approval covers
  the whole window, not the owned paths (ADR ``2026-10-04-5``), so the renderer prints commands over
  both. The window is what keeps a lane-mate's work out: a work package that ran earlier on the lane
  committed before ``base``, a later one after ``tip``. A commit another work package or branch made
  *inside* the window (a merge into the lane, a foreign commit on a shared target, parallel claims)
  is reached by the outside commands, and by no owned-file command unless it touches an owned file.
* ``merges``: every merge commit of ``base..tip``, oldest first, from
  ``git rev-list --merges --reverse base..tip`` with no pathspec (no history simplification applies
  without one, so no ``--full-history`` is needed). It does not reuse
  the commit list's pathspecs: under them default history simplification drops a merge whose
  combined diff leaves the owned files alone, and a conflict resolution can hide a novel line in
  content a sibling already had approved. The list exists so the reviewer reads each merge's own
  resolution (FR-007 of Mission ``approved-lane-resolution-route``); ``remerge_available`` says
  whether this git can show it (``git show --remerge-diff``, git >= 2.36), probed only when a
  merge was found.
* ``moved_past``: non-bookkeeping commits on the write branch after the tip
  (``status.read_lane_head``), so the work package's own status commits never count. A tip that
  is not an ancestor of the live head (a rewritten lane) sets ``tip_off_branch`` instead and
  leaves ``moved_past`` at 0.

Bookkeeping is ``lanes.for_review_gate.status_only_excluded_prefixes`` (``.kittify/`` included).
``owned_pathspecs`` also excludes every bookkeeping prefix (plus the Mission's ``tasks.md``, as one
exact path) that an owned glob can reach, judged by the glob's literal lead (the text before its first wildcard), so a
commit that touches only bookkeeping paths is never listed, whatever the owned files are.

Known residuals: work packages running in parallel on one lane with unscoped or overlapping
``owned_files`` see each other's commits in their ranges (strict ``xfail``
``test_parallel_claims_window_is_not_over_wide``); and a range whose base equals its tip is
valid but empty (the block says so; it is not unavailable).

Fail-soft (FR-013, NFR-004): nothing here raises. A status surface that cannot be read is an
``UNAVAILABLE`` range with gap ``status_unreadable``; a failed listing keeps the range, leaves that
list empty and names the step in ``listing_gap``.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

from kernel.git import GitCommandError, empty_tree, numstat_entries, run_git
from mission_runtime import (
    OwnedCheckout,
    is_single_branch,
)
from specify_cli.git.merge_tree_probe import check_attr_source_available, remerge_diff_available
from specify_cli.lanes.for_review_gate import mission_tasks_index_path, status_only_excluded_prefixes
from specify_cli.mission_metadata import load_meta_or_empty
from specify_cli.ownership.matching import matches_owned, owned_patterns
from specify_cli.status import (
    OpenerSelection,
    StatusEvent,
    StatusReadSurface,
    WindowGapReason,
    WindowOpen,
    WorkStates,
    is_migration_event,
    read_lane_head,
    read_status_events,
    recorded_work_states,
    resolve_status_read,
    stamp_of,
    window_open_of,
    window_opener_events,
)

# ``RangeCommit`` stays a public module-level name outside ``__all__`` until a ``src/`` caller
# imports it: the dead-symbol gate counts an ``__all__`` member only through a caller outside this module.
__all__ = [
    "FileChange",
    "RangeSource",
    "RangeStatus",
    "WpReviewRange",
    "bookkeeping_pathspecs",
    "mission_bookkeeping_pathspecs",
    "resolve_wp_review_range",
]

logger = logging.getLogger(__name__)

_EXCLUDE = ":(exclude)"
_ALL_PATHS = "."
_WILDCARDS = frozenset("*?[")


class RangeSource(StrEnum):
    """Where an end of the range came from (data-model ``WpReviewRange``)."""

    RECORDED_WINDOW = "recorded_window"
    OPENER_LANE_HEAD = "opener_lane_head"
    RECORDED_SUBMISSION = "recorded_submission"
    NONE = "none"


class RangeStatus(StrEnum):
    """``RECORDED``: both ends recorded; ``DERIVED``: either end derived; ``UNAVAILABLE``: no range."""

    RECORDED = "recorded"
    DERIVED = "derived"
    UNAVAILABLE = "unavailable"


class RangeGap(StrEnum):
    """Why a recorded value was not used (closed set; the window reasons reuse ``WindowGapReason``'s values)."""

    NOT_RECORDED = "not_recorded"
    LANE_BRANCH_MISSING = "lane_branch_missing"
    CAPTURE_FAILED = "capture_failed"
    NOT_ON_LANE = "not_on_lane"
    NO_SUBMISSION = "no_submission"
    UNRESOLVABLE_SHA = "unresolvable_sha"
    STATUS_UNREADABLE = "status_unreadable"
    #: A derived planning-lane range whose commits all touch only bookkeeping paths (#7759).
    PLANNING_RANGE_BOOKKEEPING_ONLY = "planning_range_bookkeeping_only"


#: Each window gap reason as the range's own gap (an explicit map, so a new reason fails the check in the tests, never a resolution).
_WINDOW_GAPS: dict[WindowGapReason, RangeGap] = {
    WindowGapReason.NOT_RECORDED: RangeGap.NOT_RECORDED,
    WindowGapReason.CAPTURE_FAILED: RangeGap.CAPTURE_FAILED,
    WindowGapReason.LANE_BRANCH_MISSING: RangeGap.LANE_BRANCH_MISSING,
    WindowGapReason.NOT_ON_LANE: RangeGap.NOT_ON_LANE,
}


@dataclass(frozen=True, slots=True)
class RangeCommit:
    """One implementation commit of the range (full SHA)."""

    sha: str
    subject: str


@dataclass(frozen=True, slots=True)
class FileChange:
    """Added / removed line counts of one owned path; both ``None`` for a binary file."""

    path: str
    added: int | None
    removed: int | None


@dataclass(frozen=True, slots=True)
class WpReviewRange:
    """A work package's review range with provenance (data-model ``WpReviewRange``).

    Invariant: ``status is UNAVAILABLE`` iff ``base is None or tip is None`` (and then both are ``None``). Beyond the data
    model, ``listing_gap`` names a listing step that failed (the range itself still holds), and ``tip_off_branch`` is
    set when the submitted tip is not an ancestor of the write branch's live head (a rewritten lane): ``moved_past`` is
    then ``0``, because a count from a tip the branch no longer holds would mean nothing. ``merges`` lists every merge
    commit of ``base..tip`` (full history, no pathspec) and ``remerge_available`` whether this git can show each one's
    resolution. ``attributes_source`` is the Mission's target branch tip when the range was resolved (the pre-run
    target tip the FR-010 merge guard trusts, never the range base: a ``merge=union`` committed on the lane before
    the window opened is in the base). When the target cannot be read it is the empty tree (no committed attribute
    applies) and ``attributes_from_target`` is false; ``None`` only when git cannot name even that. ``attr_source_available`` says whether this
    git can pin it (``--attr-source``, git >= 2.40). The three are probed only when the range has merges or its merge
    listing failed; the renderer reads them and runs nothing.
    """

    wp_id: str
    base: str | None
    tip: str | None
    base_source: RangeSource
    tip_source: RangeSource
    gap: str | None
    status: RangeStatus
    moved_past: int = 0
    commits: tuple[RangeCommit, ...] = ()
    out_of_map_only_commits: int = 0
    files: tuple[FileChange, ...] = ()
    out_of_map: tuple[str, ...] = ()
    owned_pathspecs: tuple[str, ...] = ()
    listing_gap: str | None = None
    bookkeeping_pathspecs: tuple[str, ...] = ()
    tip_off_branch: bool = False
    merges: tuple[str, ...] = ()
    remerge_available: bool = True
    attributes_source: str | None = None
    attributes_from_target: bool = True
    attr_source_available: bool = True

    def __post_init__(self) -> None:
        unavailable = self.status is RangeStatus.UNAVAILABLE
        ends = (self.base, self.tip)
        if (unavailable and ends != (None, None)) or (not unavailable and None in ends):
            raise ValueError(f"an UNAVAILABLE review range has neither end, any other has both: {self.status}, base={self.base}, tip={self.tip}")

    @property
    def merges_unlisted(self) -> bool:
        """Whether the merge listing step failed, so ``merges`` is empty for want of a listing, not of merges."""
        return _MERGES_STEP in (self.listing_gap or "").split(", ")

    @property
    def listing_pathspecs(self) -> tuple[str, ...]:
        """The pathspecs the commit list was listed with and the printed review commands carry (one value)."""
        return _listing_scope(self.owned_pathspecs, self.bookkeeping_pathspecs)

    @property
    def outside_pathspecs(self) -> tuple[str, ...]:
        """The pathspecs that reach what the range changed outside the owned files (#8807); empty when unscoped.

        ``.`` minus every owned glob and minus the Mission's bookkeeping: the complement of
        :attr:`listing_pathspecs` within the range, so the two together reach every
        non-bookkeeping change the approval covers. Its length follows the owned globs, never the
        number of out-of-map paths. An unscoped range lists everything already.
        """
        owned = tuple(spec for spec in self.owned_pathspecs if not spec.startswith(_EXCLUDE))
        if not owned:
            return ()
        return (_ALL_PATHS, *(f"{_EXCLUDE}{spec}" for spec in owned), *self.bookkeeping_pathspecs)

    @property
    def has_outside_changes(self) -> bool:
        """Whether the range holds a change outside the owned files, or may hold one the listing could not read.

        A failed listing of the out-of-map paths or commits leaves them empty for want of a listing,
        so a scoped range with such a gap counts: the reviewer is shown the outside commands either way.
        """
        if not self.outside_pathspecs:
            return False
        unlisted = _OUTSIDE_STEPS.intersection((self.listing_gap or "").split(", "))
        return bool(self.out_of_map or self.out_of_map_only_commits or unlisted)

    @classmethod
    def unavailable(cls, wp_id: str, gap: str, owned_pathspecs: tuple[str, ...] = ()) -> WpReviewRange:
        """A range that could not be determined, naming why."""
        return cls(
            wp_id=wp_id,
            base=None,
            tip=None,
            base_source=RangeSource.NONE,
            tip_source=RangeSource.NONE,
            gap=gap,
            status=RangeStatus.UNAVAILABLE,
            owned_pathspecs=owned_pathspecs,
        )


# --------------------------------------------------------------------------- pathspecs


def _literal_lead(pattern: str) -> str:
    """*pattern* up to its first wildcard character (all of it when it has none)."""
    for index, char in enumerate(pattern):
        if char in _WILDCARDS:
            return pattern[:index]
    return pattern


def _owned_pathspecs(owned_files: Sequence[str], mission_dir_name: str) -> tuple[str, ...]:
    """The owned globs, plus an ``:(exclude)`` for every bookkeeping prefix an owned glob can reach.

    A glob can reach a prefix when one of the two is a prefix of the other's literal lead, so the
    test errs towards excluding; a glob that cannot reach any bookkeeping path gets no exclude.
    """
    patterns: tuple[str, ...] = owned_patterns(owned_files)
    leads = [_literal_lead(pattern) for pattern in patterns]
    reached = [spec for prefix, spec in _bookkeeping_candidates(mission_dir_name) if any(prefix.startswith(lead) or lead.startswith(prefix) for lead in leads)]
    return (*patterns, *(f"{_EXCLUDE}{spec}" for spec in reached))


def _bookkeeping_candidates(mission_dir_name: str) -> tuple[tuple[str, str], ...]:
    """Each bookkeeping entry as ``(literal prefix, pathspec)``.

    The gate's bookkeeping entries are prefixes (``status.`` means ``status.*``), so they keep the
    wildcard; the task index is one exact file, so an owned ``tasks.md.bak`` is never excluded.
    """
    tasks_index = mission_tasks_index_path(mission_dir_name)
    return (*((prefix, f"{prefix}*") for prefix in status_only_excluded_prefixes(mission_dir_name)), (tasks_index, tasks_index))


def _owned_are_bookkeeping(owned_files: Sequence[str], mission_dir_name: str) -> bool:
    """Whether every declared owned glob lies inside the bookkeeping set (none declared: ``False``).

    A glob is inside it when its literal lead starts with a bookkeeping prefix, or when it is the
    task index itself.
    """
    patterns = owned_patterns(owned_files)
    if not patterns:
        return False
    candidates = _bookkeeping_candidates(mission_dir_name)
    return all(any(pattern == spec if prefix == spec else _literal_lead(pattern).startswith(prefix) for prefix, spec in candidates) for pattern in patterns)


def _bookkeeping_excludes(mission_slug: str) -> tuple[str, ...]:
    """``:(exclude)`` pathspecs for the status-only prefixes and the task index (git's default, non-literal matching)."""
    prefixes = tuple(f"{_EXCLUDE}{prefix}*" for prefix in status_only_excluded_prefixes(mission_slug))
    return (*prefixes, f"{_EXCLUDE}{mission_tasks_index_path(mission_slug)}")


def bookkeeping_pathspecs(mission_dir_name: str) -> tuple[str, ...]:
    """The ``:(exclude)`` pathspecs of the Mission's own bookkeeping, as every range carries them.

    For a caller that diffs a window of its own (the bulk-edit gate's planning-lane window, #7726)
    and must leave out exactly what the review range leaves out.
    """
    return _bookkeeping_excludes(mission_dir_name)


def mission_bookkeeping_pathspecs(mission_dir_name: str) -> tuple[str, ...]:
    """The ``:(exclude)`` pathspecs of the Mission's own status files and task index only.

    :func:`bookkeeping_pathspecs` also leaves out all of ``.kittify/``, which is right for counting
    a range's commits but wrong for judging content: the bulk-edit gate must still judge a
    ``.kittify/`` edit the occurrence map forbids (#7726), so its diff uses this narrower set.
    """
    return tuple(spec for spec in _bookkeeping_excludes(mission_dir_name) if spec.startswith(f"{_EXCLUDE}kitty-specs/"))


def _listing_scope(owned_pathspecs: tuple[str, ...], bookkeeping: tuple[str, ...]) -> tuple[str, ...]:
    """The commit list's pathspecs: the owned ones, or every path but bookkeeping when none are declared."""
    return owned_pathspecs or (_ALL_PATHS, *bookkeeping)


# --------------------------------------------------------------------------- resolution


@dataclass
class _Context:
    """What one resolution reads: the events, the opener selection and a memoized ancestry probe."""

    repo_root: Path
    wp_id: str
    surface: StatusReadSurface
    events: list[StatusEvent]
    #: What each state of the recorded lifecycle means for a work window.
    states: WorkStates
    selection: OpenerSelection
    #: The write branch's live head (``status.read_lane_head``), ``None`` when it has none.
    live_head: str | None
    #: Whether a lane branch stamps this work package (``False`` for the planning lane, C-009).
    lane_stamped: bool
    ancestry: dict[tuple[str, str], bool] = field(default_factory=dict)

    @property
    def first_opener(self) -> StatusEvent | None:
        """The cycle's earliest opener, a skipped ``lane_branch_missing`` one included: the tip comes after it."""
        openers = (*self.selection.skipped, *self.selection.candidates)
        return openers[0] if openers else None

    @property
    def base_opener(self) -> StatusEvent | None:
        """The opener the window binds to (the first candidate), else the first skipped one."""
        openers = (*self.selection.candidates, *self.selection.skipped)
        return openers[0] if openers else None

    def is_ancestor(self, ancestor: str, descendant: str) -> bool:
        """Whether *ancestor* is an ancestor of (or equal to) *descendant*; a git failure reads as False."""
        if ancestor == descendant:
            return True
        key = (ancestor, descendant)
        if key not in self.ancestry:
            try:
                result = run_git(self.repo_root, "merge-base", "--is-ancestor", ancestor, descendant, check=False)
            except GitCommandError:
                logger.debug("ancestry probe %s..%s failed", ancestor, descendant, exc_info=True)
                self.ancestry[key] = False
            else:
                self.ancestry[key] = result.returncode == 0
        return self.ancestry[key]


def _submission(ctx: _Context) -> StatusEvent | None:
    """The newest non-migration move that handed the work package over after its window opener (P14)."""
    opener = ctx.first_opener
    if opener is None:
        return None
    start = ctx.events.index(opener)
    own = [event for event in ctx.events[start + 1 :] if event.wp_id == ctx.wp_id and not is_migration_event(event)]
    submissions = [event for event in own if event.to_lane in ctx.states.submitted]
    return submissions[-1] if submissions else None


def _select_tip(ctx: _Context) -> tuple[str | None, RangeSource, RangeGap | None]:
    submission = _submission(ctx)
    if submission is None:
        return None, RangeSource.NONE, RangeGap.NO_SUBMISSION
    stamped = stamp_of(submission)
    if stamped is None:
        return None, RangeSource.NONE, RangeGap.NOT_RECORDED
    return stamped, RangeSource.RECORDED_SUBMISSION, None


def _select_base(ctx: _Context, tip: str) -> tuple[str | None, RangeSource, RangeGap | None]:
    outcome = window_open_of(ctx.events, ctx.wp_id, states=ctx.states, on_lane=lambda sha: ctx.is_ancestor(sha, tip), is_ancestor=ctx.is_ancestor)
    if isinstance(outcome, WindowOpen):
        return outcome.sha, RangeSource.RECORDED_WINDOW, None
    gap = _WINDOW_GAPS[outcome.reason]
    opener = ctx.base_opener
    stamped = stamp_of(opener) if opener is not None else None
    if stamped is not None and ctx.is_ancestor(stamped, tip):
        return stamped, RangeSource.OPENER_LANE_HEAD, gap
    return None, RangeSource.NONE, gap


# --------------------------------------------------------------------------- listing

#: The merge listing's step name in ``listing_gap`` (FR-007): the renderer prints a manual fallback when it failed.
_MERGES_STEP = "merges"
_OUT_OF_MAP_COMMITS_STEP = "out-of-map commits"
_NUMSTAT_STEP = "numstat"
#: The steps that fill ``out_of_map`` and ``out_of_map_only_commits``: when one failed, nothing says the range is clean outside the owned files.
_OUTSIDE_STEPS = frozenset({_OUT_OF_MAP_COMMITS_STEP, _NUMSTAT_STEP})


@dataclass
class _Listing:
    commits: tuple[RangeCommit, ...] = ()
    out_of_map_only_commits: int = 0
    files: tuple[FileChange, ...] = ()
    out_of_map: tuple[str, ...] = ()
    moved_past: int = 0
    merges: tuple[str, ...] = ()
    failed: list[str] = field(default_factory=list)

    def attempt(self, step: str, action: Callable[[], None]) -> None:
        """Run one listing step; a git failure leaves its fields at their defaults and names the step."""
        try:
            action()
        except GitCommandError as exc:
            logger.debug("review range listing step %s failed: %s", step, exc)
            self.failed.append(step)


def _log(repo_root: Path, rev_range: str, fmt: str, pathspecs: Sequence[str]) -> list[str]:
    result = run_git(repo_root, "log", "--reverse", "--no-show-signature", f"--format={fmt}", rev_range, "--", *pathspecs)
    return [line for line in result.stdout.decode("utf-8", "replace").splitlines() if line]


def _list_commits(repo_root: Path, rev_range: str, scope: Sequence[str]) -> tuple[RangeCommit, ...]:
    commits = []
    for line in _log(repo_root, rev_range, "%H %s", scope):
        sha, _, subject = line.partition(" ")
        commits.append(RangeCommit(sha=sha, subject=subject))
    return tuple(commits)


def _list_stat(repo_root: Path, base: str, tip: str, excludes: Sequence[str], patterns: tuple[str, ...]) -> tuple[tuple[FileChange, ...], tuple[str, ...]]:
    """One tree diff ``base..tip`` without bookkeeping, split into owned changes and out-of-map paths."""
    owned: list[FileChange] = []
    outside: set[str] = set()
    for entry in numstat_entries(repo_root, base, tip, pathspecs=(_ALL_PATHS, *excludes), glob=True):
        path = str(entry.path)
        if not patterns or matches_owned(path, patterns):
            owned.append(FileChange(path=path, added=entry.added, removed=entry.deleted))
        else:
            outside.add(path)
    return tuple(sorted(owned, key=lambda change: change.path)), tuple(sorted(outside))


def _count(repo_root: Path, rev_range: str, excludes: Sequence[str]) -> int:
    result = run_git(repo_root, "rev-list", "--count", rev_range, "--", _ALL_PATHS, *excludes)
    return int(result.stdout.decode("ascii", "replace").strip() or "0")


@dataclass(frozen=True)
class _ListingRequest:
    repo_root: Path
    base: str
    tip: str
    owned_pathspecs: tuple[str, ...]
    patterns: tuple[str, ...]
    bookkeeping: tuple[str, ...]
    head: str | None


def _listing(request: _ListingRequest) -> _Listing:
    """Fill the commit list, stat, out-of-map split and moved-past count at a constant git cost."""
    listing = _Listing()
    rev_range = f"{request.base}..{request.tip}"
    owned_excludes = tuple(spec for spec in request.owned_pathspecs if spec.startswith(_EXCLUDE))
    scope = _listing_scope(request.owned_pathspecs, request.bookkeeping)

    def _commits() -> None:
        listing.commits = _list_commits(request.repo_root, rev_range, scope)

    def _out_of_map_only() -> None:
        if not request.patterns:
            return
        listed = {commit.sha for commit in listing.commits}
        relevant = _log(request.repo_root, rev_range, "%H", (_ALL_PATHS, *request.bookkeeping, *owned_excludes))
        listing.out_of_map_only_commits = len([sha for sha in relevant if sha not in listed])

    def _stat() -> None:
        listing.files, outside = _list_stat(request.repo_root, request.base, request.tip, (*request.bookkeeping, *owned_excludes), request.patterns)
        listing.out_of_map = outside if request.patterns else ()

    def _moved_past() -> None:
        if request.head is not None and request.head != request.tip:
            listing.moved_past = _count(request.repo_root, f"{request.tip}..{request.head}", request.bookkeeping)

    listing.attempt("commits", _commits)
    listing.attempt(_OUT_OF_MAP_COMMITS_STEP, _out_of_map_only)
    listing.attempt(_NUMSTAT_STEP, _stat)

    def _merges() -> None:
        # No pathspec: simplification under the owned pathspecs would drop a merge (FR-007).
        result = run_git(request.repo_root, "rev-list", "--merges", "--reverse", rev_range)
        listing.merges = tuple(line for line in result.stdout.decode("ascii", "replace").split() if line)

    listing.attempt("moved-past", _moved_past)
    listing.attempt(_MERGES_STEP, _merges)
    return listing


# --------------------------------------------------------------------------- entry point


def _read_context(repo_root: Path, mission_slug: str, wp_id: str, owned: OwnedCheckout | None) -> _Context | None:
    """The door's events for *wp_id* (C-006), or ``None`` when the status surface cannot be read."""
    try:
        surface = resolve_status_read(repo_root, mission_slug, owned=owned)
        events = read_status_events(surface)
        states = recorded_work_states(surface.parser_dir, owned=owned)
    except Exception:  # fail-soft (NFR-004): the door raises several types; any of them is an unavailable range, never a raise
        logger.debug("review range: status surface of %s unreadable", mission_slug, exc_info=True)
        return None
    selection = window_opener_events(events, wp_id, cycle=True, states=states)
    reading = read_lane_head(repo_root=repo_root, mission_slug=surface.mission_dir_name, wp_id=wp_id, owned=owned)
    lane_stamped = bool(reading.on_own_branch)
    return _Context(
        repo_root=repo_root,
        wp_id=wp_id,
        surface=surface,
        events=events,
        states=states,
        selection=selection,
        live_head=reading.sha,
        lane_stamped=lane_stamped,
    )


def _bookkeeping_only_planning_range(ctx: _Context, base: str, tip: str, bookkeeping: Sequence[str], *, owned_files: Sequence[str] = ()) -> bool:
    """Whether a derived planning-lane range holds nothing but bookkeeping commits (#7759).

    Only a work package no lane branch stamps, on a non-``single_branch`` topology, is judged (the
    status-event path of rulings Q10 / Q12); code-lane ranges are never withheld. A work package
    whose owned paths are all bookkeeping is never withheld either: its own commits are exactly
    what the count leaves out. The count uses the range's own bookkeeping excludes. A failed count
    keeps the range (fail-soft, NFR-004).
    """
    if ctx.lane_stamped or is_single_branch(ctx.surface.topology) or base == tip:
        return False
    if _owned_are_bookkeeping(owned_files, ctx.surface.mission_dir_name):
        return False
    try:
        return _count(ctx.repo_root, f"{base}..{tip}", bookkeeping) == 0
    except GitCommandError:
        logger.debug("review range: bookkeeping count of %s..%s failed", base, tip, exc_info=True)
        return False


def _target_tip(ctx: _Context) -> str | None:
    """The Mission's target branch tip (the attribute source the FR-010 guard trusts), ``None`` when it cannot be read."""
    target = load_meta_or_empty(ctx.surface.parser_dir).get("target_branch")
    if not isinstance(target, str) or not target:
        return None
    try:
        result = run_git(ctx.repo_root, "rev-parse", "--verify", "--quiet", f"refs/heads/{target}^{{commit}}")
    except GitCommandError:
        logger.debug("review range: target branch %s of %s unreadable", target, ctx.surface.mission_dir_name, exc_info=True)
        return None
    sha = result.stdout.decode("ascii", "replace").strip()
    return sha or None


@dataclass(frozen=True)
class _MergeReview:
    """What the resolution commands need beyond the merge list: this git's abilities and the trusted attribute source."""

    remerge_available: bool = True
    attr_source_available: bool = True
    attributes_source: str | None = None
    attributes_from_target: bool = True


def _empty_tree(repo_root: Path) -> str | None:
    """git's empty tree id in this repository's object format, or ``None`` when git cannot say."""
    try:
        return empty_tree(repo_root) or None
    except GitCommandError:
        logger.debug("review range: the empty tree id of %s is unreadable", repo_root, exc_info=True)
        return None


def _merge_review(ctx: _Context, listing: _Listing) -> _MergeReview:
    """Probe git and read the target tip only when there is a merge to show, or the merge listing failed (NFR-001)."""
    if not listing.merges and _MERGES_STEP not in listing.failed:
        return _MergeReview()
    target = _target_tip(ctx)
    return _MergeReview(
        remerge_available=remerge_diff_available(ctx.repo_root),
        attr_source_available=check_attr_source_available(ctx.repo_root),
        # Never the range base: it can hold a lane-committed ``merge=union`` (review cycle 1).
        attributes_source=target if target is not None else _empty_tree(ctx.repo_root),
        attributes_from_target=target is not None,
    )


def _status_of(base_source: RangeSource, tip_source: RangeSource) -> RangeStatus:
    recorded = base_source is RangeSource.RECORDED_WINDOW and tip_source is RangeSource.RECORDED_SUBMISSION
    return RangeStatus.RECORDED if recorded else RangeStatus.DERIVED


def resolve_wp_review_range(
    repo_root: Path,
    mission_slug: str,
    wp_id: str,
    *,
    owned_files: Sequence[str],
    owned: OwnedCheckout | None = None,
) -> WpReviewRange:
    """Resolve *wp_id*'s review range with provenance, its owned-file listing and moved-past count.

    Never raises: an undeterminable range is ``UNAVAILABLE`` with a named ``gap`` (FR-013).
    """
    ctx = _read_context(repo_root, mission_slug, wp_id, owned)
    if ctx is None:
        # The Mission directory is unknown here (the handle may be a mid8 or ULID), so no bookkeeping exclude is built from it.
        return WpReviewRange.unavailable(wp_id, RangeGap.STATUS_UNREADABLE, owned_patterns(owned_files))
    owned_pathspecs = _owned_pathspecs(owned_files, ctx.surface.mission_dir_name)
    tip, tip_source, tip_gap = _select_tip(ctx)
    if tip is None:
        return WpReviewRange.unavailable(wp_id, tip_gap or RangeGap.UNRESOLVABLE_SHA, owned_pathspecs)
    base, base_source, base_gap = _select_base(ctx, tip)
    if base is None:
        return WpReviewRange.unavailable(wp_id, base_gap or RangeGap.UNRESOLVABLE_SHA, owned_pathspecs)
    bookkeeping = _bookkeeping_excludes(ctx.surface.mission_dir_name)
    if _bookkeeping_only_planning_range(ctx, base, tip, bookkeeping, owned_files=owned_files):
        return WpReviewRange.unavailable(wp_id, RangeGap.PLANNING_RANGE_BOOKKEEPING_ONLY, owned_pathspecs)
    head = ctx.live_head
    tip_off_branch = head is not None and not ctx.is_ancestor(tip, head)
    listing = _listing(
        _ListingRequest(
            repo_root=repo_root,
            base=base,
            tip=tip,
            owned_pathspecs=owned_pathspecs,
            patterns=owned_patterns(owned_files),
            bookkeeping=bookkeeping,
            head=None if tip_off_branch else head,
        )
    )
    merge_review = _merge_review(ctx, listing)
    return WpReviewRange(
        wp_id=wp_id,
        base=base,
        tip=tip,
        base_source=base_source,
        tip_source=tip_source,
        gap=base_gap or tip_gap,
        status=_status_of(base_source, tip_source),
        moved_past=listing.moved_past,
        commits=listing.commits,
        out_of_map_only_commits=listing.out_of_map_only_commits,
        files=listing.files,
        out_of_map=listing.out_of_map,
        owned_pathspecs=owned_pathspecs,
        listing_gap=", ".join(listing.failed) or None,
        bookkeeping_pathspecs=bookkeeping,
        tip_off_branch=tip_off_branch,
        merges=listing.merges,
        remerge_available=merge_review.remerge_available,
        attributes_source=merge_review.attributes_source,
        attributes_from_target=merge_review.attributes_from_target,
        attr_source_available=merge_review.attr_source_available,
    )
