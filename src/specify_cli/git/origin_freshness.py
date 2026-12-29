"""Origin freshness check: the ONE intent module every evidence gate calls (FR-006/007/009/010/017).

An *evidence gate* (consolidate, review preparation) reads a Mission's approved lane
branches from a clone. In a second clone that local copy can lag the remote
(#5780, #5758, #5759). This module turns kernel ref facts
(:mod:`kernel.git.remote`) into *freshness verdicts*, applies the per-gate
policy, resolves the operator opt-out and produces the refusal data and text.

Status is not checked here: it is read from the Events services, and no branch carries it.

It is data-only toward rendering: it never prints, never imports
``consolidation.entry_preflight`` and returns plain strings for callers to render.
A failed contact is NEVER read as "the branch is absent" (FR-006): it yields
``unreachable``, never ``remote_missing``.
"""

from __future__ import annotations

import os
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Literal

from kernel.git import GitCommandError, run_git
from kernel.git.remote import (
    FETCH_TIMEOUT,
    LS_REMOTE_TIMEOUT,
    RemoteUnreachable,
    configured_remotes,
    divergence,
    fetch_branches,
    remote_heads,
    resolve_remote,
    tracking_ref,
)
from specify_cli.coordination.surface_resolver import WorktreeRegistryUnavailable
from specify_cli.lanes._git import branch_exists, ref_exists
from specify_cli.lanes.compute import is_planning_lane, lane_created_branch, lane_fully_canceled
from specify_cli.lanes.models import LanesManifest
from specify_cli.missions._read_path_resolver import StatusReadPathNotFound
from specify_cli.status import StoreError, materialize_status, resolve_status_read

__all__ = [
    "ORIGIN_CHECK_CHOICES",
    "ORIGIN_CHECK_ENV",
    "ORIGIN_LANE_DIVERGED",
    "FreshnessState",
    "FreshnessVerdict",
    "OriginCheckMode",
    "OriginCheckSetting",
    "OriginFreshnessRefused",
    "ReviewLaneAction",
    "ReviewLaneKind",
    "approved_lane_branches",
    "check_branches",
    "enforce_merge_gate",
    "lane_diverged_text",
    "origin_not_checked_warning",
    "plan_review_lane",
    "review_warning_text",
    "resolve_origin_check_mode",
]

ORIGIN_CHECK_ENV = "SPEC_KITTY_ORIGIN_CHECK"

ORIGIN_LANE_STALE = "ORIGIN_LANE_STALE"
ORIGIN_LANE_DIVERGED = "ORIGIN_LANE_DIVERGED"
ORIGIN_UNREACHABLE = "ORIGIN_UNREACHABLE"
ORIGIN_REMOTE_AMBIGUOUS = "ORIGIN_REMOTE_AMBIGUOUS"
ORIGIN_COMPARE_FAILED = "ORIGIN_COMPARE_FAILED"


# --------------------------------------------------------------------------- mode (T014)


class OriginCheckMode(StrEnum):
    """How an evidence gate treats a failing freshness verdict."""

    ENFORCE = "enforce"
    WARN = "warn"
    OFF = "off"


OriginCheckSource = Literal["default", "flag", "environment", "environment-invalid"]


@dataclass(frozen=True)
class OriginCheckSetting:
    """The resolved mode, where it came from, and an optional diagnostic about the input."""

    mode: OriginCheckMode
    source: OriginCheckSource
    warning: str | None = None


_ALLOWED_MODE_VALUES: frozenset[str] = frozenset(mode.value for mode in OriginCheckMode)
#: The values ``--origin-check`` accepts, in declaration order (the one list every command's option shares).
ORIGIN_CHECK_CHOICES: tuple[str, ...] = tuple(mode.value for mode in OriginCheckMode)


def origin_not_checked_warning(setting: OriginCheckSetting) -> str:
    """The one warning ``off`` prints: no remote was contacted, so stale evidence is accepted."""
    return (
        f"Origin was not checked (origin check is {setting.mode.value}, source: {setting.source}): "
        "no remote was contacted, so a teammate's newer lane work on origin is not seen and a stale lane is accepted."
    )


def _parse_mode(value: str) -> OriginCheckMode | None:
    normalized = value.strip().lower()
    return OriginCheckMode(normalized) if normalized in _ALLOWED_MODE_VALUES else None


def resolve_origin_check_mode(flag: str | None) -> OriginCheckSetting:
    """Resolve the opt-out: ``--origin-check`` flag beats ``SPEC_KITTY_ORIGIN_CHECK`` beats ``enforce``.

    An unknown *environment* value enforces (source ``environment-invalid``) and carries a warning naming it; an
    unknown *flag* value is a programming error here (typer validates it as a
    Choice at the call sites) and raises :class:`ValueError`.
    """
    if flag is not None:
        parsed = _parse_mode(flag)
        if parsed is None:
            raise ValueError(f"unknown --origin-check value {flag!r}; expected one of: {', '.join(sorted(_ALLOWED_MODE_VALUES))}")
        return OriginCheckSetting(parsed, "flag")
    raw = os.environ.get(ORIGIN_CHECK_ENV, "").strip()
    if not raw:
        return OriginCheckSetting(OriginCheckMode.ENFORCE, "default")
    parsed = _parse_mode(raw)
    if parsed is None:
        warning = f"{ORIGIN_CHECK_ENV}={raw!r} is not one of {', '.join(sorted(_ALLOWED_MODE_VALUES))}; enforcing the origin freshness check."
        return OriginCheckSetting(OriginCheckMode.ENFORCE, "environment-invalid", warning)
    return OriginCheckSetting(parsed, "environment")


# --------------------------------------------------------------------------- verdicts (T015, T016)


class FreshnessState(StrEnum):
    """Foundation-agnostic classification of one local branch against its remote."""

    UP_TO_DATE = "up_to_date"
    BEHIND = "behind"
    AHEAD = "ahead"
    DIVERGED = "diverged"
    LOCAL_MISSING = "local_missing"
    REMOTE_MISSING = "remote_missing"
    UNREACHABLE = "unreachable"
    NO_REMOTE = "no_remote"
    NOT_CHECKED = "not_checked"
    REMOTE_AMBIGUOUS = "remote_ambiguous"
    COMPARE_FAILED = "compare_failed"


@dataclass(frozen=True)
class FreshnessVerdict:
    """One branch's freshness verdict.

    ``up_to_date`` and ``remote_missing`` are concluded only when the remote
    answered in this invocation. ``no_remote`` means the repository has no remote
    at all; ``remote_ambiguous`` means it has some but none owns the branch
    (``detail`` lists them), so freshness cannot be judged. ``remote_sha`` is the tip the remote listed
    (absent for ``remote_missing``/``unreachable``/``no_remote``/``remote_ambiguous``); the fetch
    that follows can only move the tracking ref forward from it. ``compare_failed``
    means the remote answered but git could not compare the two refs locally (a
    shallow boundary, a corrupt ref); ``detail`` carries the git error text.
    """

    branch: str
    remote: str | None
    state: FreshnessState
    behind: int = 0
    ahead: int = 0
    detail: str | None = None
    remote_sha: str | None = None
    #: Seconds the contact was given when it timed out (``unreachable`` only); ``None`` for any other failure.
    timeout_seconds: float | None = None


def _classify(behind: int, ahead: int) -> FreshnessState:
    """Counts to state."""
    if behind > 0:
        return FreshnessState.DIVERGED if ahead > 0 else FreshnessState.BEHIND
    if ahead > 0:
        return FreshnessState.AHEAD
    return FreshnessState.UP_TO_DATE


def _compare(repo_root: Path, remote: str, branch: str, remote_sha: str) -> FreshnessVerdict:
    """Compare a fetched, locally present branch with its tracking ref.

    Both sides are fully qualified: a bare branch name would let a tag of the
    same name outrank ``refs/heads`` and hide that the branch is behind.
    """
    local_ref = f"refs/heads/{branch}"
    remote_ref = tracking_ref(remote, branch)
    try:
        total = divergence(repo_root, local_ref, remote_ref)
    except GitCommandError as exc:
        # Fail closed: a comparison git cannot make is never read as "up to date".
        return FreshnessVerdict(branch, remote, FreshnessState.COMPARE_FAILED, detail=str(exc), remote_sha=remote_sha)
    return FreshnessVerdict(
        branch=branch,
        remote=remote,
        state=_classify(total.behind, total.ahead),
        behind=total.behind,
        ahead=total.ahead,
        remote_sha=remote_sha,
    )


def _vanished_detail(repo_root: Path, remote: str, branch: str) -> str | None:
    """A note when a branch this clone once saw on *remote* is no longer listed there (deleted on the remote?); local read."""
    if not ref_exists(repo_root, tracking_ref(remote, branch)):
        return None
    return f"{remote}/{branch} was seen here before, but {remote} no longer lists {branch}: it may have been deleted on {remote}"


def _check_remote(repo_root: Path, remote: str, branches: Sequence[str]) -> list[FreshnessVerdict]:
    """ONE ``ls-remote`` and, unless every tracking ref already equals the listed tip, ONE ``fetch`` for *remote* (NFR-001)."""
    names = list(dict.fromkeys(branches))
    try:
        heads = remote_heads(repo_root, remote, names)
        fetch_branches(repo_root, remote, [name for name in names if name in heads], known_tips=heads)
    except RemoteUnreachable as exc:
        timeout = (LS_REMOTE_TIMEOUT if "ls-remote" in exc.argv else FETCH_TIMEOUT) if exc.timed_out else None
        return [FreshnessVerdict(branch, remote, FreshnessState.UNREACHABLE, detail=str(exc), timeout_seconds=timeout) for branch in branches]
    verdicts: list[FreshnessVerdict] = []
    for branch in branches:
        sha = heads.get(branch)
        if sha is None:
            verdicts.append(FreshnessVerdict(branch, remote, FreshnessState.REMOTE_MISSING, detail=_vanished_detail(repo_root, remote, branch)))
        elif not branch_exists(repo_root, branch):
            verdicts.append(FreshnessVerdict(branch, remote, FreshnessState.LOCAL_MISSING, remote_sha=sha))
        else:
            verdicts.append(_compare(repo_root, remote, branch, sha))
    return verdicts


def _removed_remote_detail(repo_root: Path) -> str | None:
    """A note when this clone still holds remote-tracking refs although no remote is configured (the remote was removed); local read.

    A repository that never had a remote has no such refs and stays silent.
    """
    listed = run_git(repo_root, "for-each-ref", "--count=1", "--format=%(refname)", "refs/remotes/", check=False)
    if listed.returncode != 0 or not listed.stdout.strip():
        return None
    return (
        "This clone has remote-tracking refs but no remote is configured (the remote was removed?), so nothing was checked against origin: "
        "a teammate's newer lane work would not be seen"
    )


def _unresolved_remote_verdict(repo_root: Path, branch: str) -> FreshnessVerdict:
    """No remote owns *branch*: ``no_remote`` when none is configured, ``remote_ambiguous`` when several are and none applies.

    Local config reads only; nothing is contacted either way (NFR-003).
    """
    remotes = configured_remotes(repo_root)
    if not remotes:
        return FreshnessVerdict(branch, None, FreshnessState.NO_REMOTE, detail=_removed_remote_detail(repo_root))
    return FreshnessVerdict(branch, None, FreshnessState.REMOTE_AMBIGUOUS, detail=", ".join(remotes))


def check_branches(repo_root: Path, branches: Sequence[str]) -> list[FreshnessVerdict]:
    """Freshness verdicts for *branches*: resolve each one's remote (FR-017), contact each remote once, keep input order."""
    by_remote: dict[str, list[int]] = {}
    found: dict[int, FreshnessVerdict] = {}
    for index, branch in enumerate(branches):
        remote = resolve_remote(repo_root, branch)
        if remote is None:
            found[index] = _unresolved_remote_verdict(repo_root, branch)
        else:
            by_remote.setdefault(remote, []).append(index)
    for remote, indexes in by_remote.items():
        found.update(zip(indexes, _check_remote(repo_root, remote, [branches[i] for i in indexes]), strict=True))
    return [found[index] for index in range(len(branches))]


_CANCELED_LANE = "canceled"


def _canceled_wp_ids(repo_root: Path, mission_slug: str) -> frozenset[str]:
    """WP ids whose reduced lane is ``canceled``, read only; unreadable status yields none (over-select, never under).

    Reads the one status read door (ADR 2026-11-06-2, #7408): an unmaterialized coordination
    worktree reads the committed coordination branch instead of refusing. A door refusal
    (deleted coordination branch, unreadable ref or worktree registry) or a corrupt log
    selects every code lane.
    """
    try:
        snapshot = materialize_status(resolve_status_read(repo_root, mission_slug))
    except (OSError, StoreError, ValueError, StatusReadPathNotFound, WorktreeRegistryUnavailable):
        return frozenset()
    return frozenset(wp for wp, state in snapshot.work_packages.items() if isinstance(state, dict) and state.get("lane") == _CANCELED_LANE)


def approved_lane_branches(
    repo_root: Path,
    mission_slug: str,
    lanes_manifest: LanesManifest,
    *,
    completed_wps: frozenset[str] = frozenset(),
) -> list[str]:
    """Branches of the code lanes the freshness check covers: the one selection of the consolidation gate.

    Selects code lanes (planning lanes resolve to the target branch) that are not fully canceled and, on a resume, not already
    consolidated. This is "code lanes that are not fully canceled", not
    "approved lanes": it reads status only through the read-only seam and does
    not reuse the claim's ``excluded_canceled_wp_ids``, so it may over-select
    (an unreadable status log selects every code lane) and never under-selects.
    """
    canceled = _canceled_wp_ids(repo_root, mission_slug)
    selected: list[str] = []
    for lane in lanes_manifest.lanes:
        if is_planning_lane(lane) or lane_fully_canceled(lane, canceled):
            continue
        if lane.wp_ids and all(wp in completed_wps for wp in lane.wp_ids):
            continue
        selected.append(lane_created_branch(lanes_manifest, lane.lane_id))
    return selected


# --------------------------------------------------------------------------- merge gate policy (T017)

_STALE_STATES = frozenset({FreshnessState.BEHIND, FreshnessState.DIVERGED, FreshnessState.LOCAL_MISSING})
_OPT_OUT_LINE = f"Opt out (not recommended): --origin-check warn, or {ORIGIN_CHECK_ENV}=warn."
_REVIEW_OPT_OUT_LINE = f"Opt out (not recommended): {ORIGIN_CHECK_ENV}=warn."
_RERUN_LINE = "  Then re-run."
_NO_ANSWER = "the remote did not answer"


class OriginFreshnessRefused(RuntimeError):
    """An evidence gate refused because origin freshness could not be established or was stale.

    ``error_code`` is the first code, ``error_codes`` every distinct code in
    refusal order, ``verdicts`` the failing verdicts,
    ``headline`` the first refusal's one-line summary (the text may open with
    a diagnostic about the opt-out input) and ``str(exc)`` the full operator text.
    """

    def __init__(self, error_code: str, error_codes: list[str], verdicts: list[FreshnessVerdict], message: str, *, headline: str | None = None) -> None:
        super().__init__(message)
        self.headline = headline or message.splitlines()[0]
        self.error_code = error_code
        self.error_codes = error_codes
        self.verdicts = verdicts


@dataclass(frozen=True)
class _Violation:
    code: str
    verdict: FreshnessVerdict


def _code_for(verdict: FreshnessVerdict) -> str | None:
    """The plan's policy table: the refusal code a verdict earns at a merge-path gate, or ``None``."""
    if verdict.state is FreshnessState.UNREACHABLE:
        return ORIGIN_UNREACHABLE
    if verdict.state is FreshnessState.REMOTE_AMBIGUOUS:
        return ORIGIN_REMOTE_AMBIGUOUS
    if verdict.state is FreshnessState.COMPARE_FAILED:
        return ORIGIN_COMPARE_FAILED
    if verdict.state in _STALE_STATES:
        return ORIGIN_LANE_STALE
    return None


def _headline(code: str, verdict: FreshnessVerdict) -> str:
    """First line of a refusal: ``<CODE>: <branch> is <state> (<n> behind / <m> ahead of <remote>/<branch>)``."""
    where = f"{verdict.remote}/{verdict.branch}"
    if verdict.state is FreshnessState.UNREACHABLE:
        return f"{code}: {verdict.branch} is unreachable ({verdict.detail or _NO_ANSWER})"
    if verdict.state is FreshnessState.REMOTE_AMBIGUOUS:
        return f"{code}: {verdict.branch} has no single remote to check (remotes: {verdict.detail})"
    if verdict.state is FreshnessState.COMPARE_FAILED:
        return f"{code}: {verdict.branch} could not be compared with {where} ({verdict.detail or 'git could not compare the refs'})"
    if verdict.state is FreshnessState.LOCAL_MISSING:
        return f"{code}: {verdict.branch} is missing locally (it exists as {where})"
    return f"{code}: {verdict.branch} is {verdict.state.value} ({verdict.behind} behind / {verdict.ahead} ahead of {where})"


def _diverged_lane_remedy(remote: str | None, branch: str) -> list[str]:
    """The one remedy text for a diverged lane *branch*: integrate the remote one, or push the local one."""
    return [
        f"  Inspect: git log {branch}...{remote}/{branch}",
        f"  If the remote lane has work you need: git -C <lane worktree> merge {remote}/{branch}",
        f"  If the local lane is the truth: merge or rebase it onto {remote}/{branch} first, then git push {remote} {branch}",
        f"    (git push --force-with-lease would instead discard the commits on {remote}/{branch}: use it only if you mean to lose them.)",
        _RERUN_LINE,
    ]


def lane_diverged_text(headline: str, remote: str | None, branch: str) -> str:
    """A ``review`` refusal for a diverged lane *branch*: *headline*, the remedy, and the environment-only opt-out."""
    remedy = _diverged_lane_remedy(remote, branch)
    return "\n".join([headline, *remedy, _REVIEW_OPT_OUT_LINE])


def review_warning_text(headline: str, setting: OriginCheckSetting) -> str:
    """*headline* as a warning, naming the resolved setting (``review`` has no flag, so source is ``environment``)."""
    return f"{headline} (origin check is {setting.mode.value}, source: {setting.source})"


def _lane_remedy(verdict: FreshnessVerdict) -> list[str]:
    remote, lane = verdict.remote, verdict.branch
    if verdict.state is FreshnessState.DIVERGED:
        return _diverged_lane_remedy(remote, lane)
    if verdict.state is FreshnessState.LOCAL_MISSING:
        return [f"  Create it with: git branch {lane} {remote}/{lane}", _RERUN_LINE]
    return [
        f"  Update it with: git fetch {remote} {lane}",
        f"    then git branch -f {lane} {remote}/{lane}",
        f"    (or, when the lane is checked out: git -C <lane worktree> merge --ff-only {remote}/{lane})",
        _RERUN_LINE,
    ]


def _unreachable_remedy(verdict: FreshnessVerdict) -> list[str]:
    """Tell a slow remote (it timed out) from one that cannot be reached (it answered with an error)."""
    off_line = f"  If you cannot reach it from here at all, {ORIGIN_CHECK_ENV}=off (or --origin-check off) skips the contact and accepts a stale lane."
    if verdict.timeout_seconds is not None:
        return [
            f"  Remote {verdict.remote} did not answer within {verdict.timeout_seconds:g} s. It may only be slow: retry first.",
            f"  If it stays slow, opt out as below, or {ORIGIN_CHECK_ENV}=off to skip the contact.",
            _RERUN_LINE,
        ]
    askpass_line = (
        "  spec-kitty clears GIT_ASKPASS and SSH_ASKPASS for every remote contact. If your CI authenticates "
        "through an askpass helper, configure a non-interactive credential.helper (or http.extraHeader) instead; "
        f"{ORIGIN_CHECK_ENV}=warn (or --origin-check warn) is only a fallback, and relaxes just these origin-freshness gates."
    )
    return [f"  Check network access and credentials for remote {verdict.remote}.", askpass_line, off_line, _RERUN_LINE]


def _ambiguous_remote_remedy(verdict: FreshnessVerdict) -> list[str]:
    return [
        f"  Name the remote that owns it: git config branch.{verdict.branch}.remote <name>    (remotes: {verdict.detail})",
        _RERUN_LINE,
    ]


def _compare_failed_remedy(verdict: FreshnessVerdict) -> list[str]:
    return [
        f"  The remote answered, but git could not compare {verdict.branch} with {verdict.remote}/{verdict.branch} here (a shallow clone or a damaged ref).",
        f"  Deepen the history with: git fetch --unshallow {verdict.remote}    (or repair the ref), then re-run.",
        f"  If you cannot repair it, {ORIGIN_CHECK_ENV}=off (or --origin-check off) skips the check and accepts a stale lane.",
    ]


def _remedy(verdict: FreshnessVerdict) -> list[str]:
    if verdict.state is FreshnessState.REMOTE_AMBIGUOUS:
        return _ambiguous_remote_remedy(verdict)
    if verdict.state is FreshnessState.UNREACHABLE:
        return _unreachable_remedy(verdict)
    if verdict.state is FreshnessState.COMPARE_FAILED:
        return _compare_failed_remedy(verdict)
    return _lane_remedy(verdict)


def _violations(lanes: Iterable[FreshnessVerdict]) -> list[_Violation]:
    coded = ((_code_for(verdict), verdict) for verdict in lanes)
    return [_Violation(code, verdict) for code, verdict in coded if code is not None]


_NOTED_STATES = frozenset({FreshnessState.REMOTE_MISSING, FreshnessState.NO_REMOTE})


def _vanished_notes(lanes: Iterable[FreshnessVerdict]) -> list[str]:
    """Warnings, never refusals: a branch the remote no longer lists although this clone once saw it there, and a clone whose remote was removed."""
    notes = [v.detail for v in lanes if v.state in _NOTED_STATES and v.detail]
    return list(dict.fromkeys(notes))


def _warn_text(violation: _Violation, setting: OriginCheckSetting) -> str:
    return f"{_headline(violation.code, violation.verdict)} (origin check is {setting.mode.value}, source: {setting.source}; continuing)"


def enforce_merge_gate(
    lanes: Sequence[FreshnessVerdict],
    setting: OriginCheckSetting,
) -> list[str]:
    """Apply the merge-path policy: return warnings, or raise :class:`OriginFreshnessRefused`.

    In ``warn`` mode every would-be refusal becomes a warning naming the verdict
    and ``setting.source``.
    """
    warnings = [setting.warning] if setting.warning else []
    warnings.extend(_vanished_notes(lanes))
    violations = _violations(lanes)
    if not violations:
        return warnings
    if setting.mode is OriginCheckMode.WARN:
        return [*warnings, *(_warn_text(violation, setting) for violation in violations)]
    lines: list[str] = [*warnings]
    headlines: list[str] = []
    for violation in violations:
        headlines.append(_headline(violation.code, violation.verdict))
        lines.append(headlines[-1])
        lines.extend(_remedy(violation.verdict))
    lines.append(_OPT_OUT_LINE)
    codes = list(dict.fromkeys(violation.code for violation in violations))
    raise OriginFreshnessRefused(codes[0], codes, [violation.verdict for violation in violations], "\n".join(lines), headline=headlines[0])


# --------------------------------------------------------------------------- review lane plan (T018)


class ReviewLaneKind(StrEnum):
    """What review preparation should do with a lane branch."""

    KEEP = "keep"
    FAST_FORWARD = "fast_forward"
    CREATE_FROM = "create_from"
    REFUSE = "refuse"
    WARN = "warn"


@dataclass(frozen=True)
class ReviewLaneAction:
    """Review-prep decision for one lane; the caller owns checkout cleanliness, locks and the actual move."""

    kind: ReviewLaneKind
    verdict: FreshnessVerdict
    remote_sha: str | None = None
    remote_ref: str | None = None
    code: str | None = None
    message: str | None = None


def plan_review_lane(repo_root: Path, lane_branch: str, setting: OriginCheckSetting | None = None) -> ReviewLaneAction:
    """Map a lane's freshness verdict to a review-prep action (plan policy table, review row).

    *setting* defaults to the environment-resolved one (``review`` has no flag); in
    ``warn`` mode a diverged lane is kept as it is with a warning instead of refused.
    In ``off`` mode nothing is contacted: the lane is kept with the not-checked warning.
    """
    setting = setting or resolve_origin_check_mode(None)
    if setting.mode is OriginCheckMode.OFF:
        not_checked = FreshnessVerdict(lane_branch, None, FreshnessState.NOT_CHECKED)
        return ReviewLaneAction(ReviewLaneKind.WARN, not_checked, message=origin_not_checked_warning(setting))
    verdict = _only_verdict(check_branches(repo_root, [lane_branch]))
    ref = tracking_ref(verdict.remote, lane_branch) if verdict.remote else None
    if verdict.state is FreshnessState.BEHIND:
        return ReviewLaneAction(ReviewLaneKind.FAST_FORWARD, verdict, remote_sha=verdict.remote_sha, remote_ref=ref)
    if verdict.state is FreshnessState.LOCAL_MISSING:
        return ReviewLaneAction(ReviewLaneKind.CREATE_FROM, verdict, remote_sha=verdict.remote_sha, remote_ref=ref)
    if verdict.state is FreshnessState.DIVERGED:
        headline = _headline(ORIGIN_LANE_DIVERGED, verdict)
        if setting.mode is OriginCheckMode.WARN:
            return ReviewLaneAction(ReviewLaneKind.WARN, verdict, code=ORIGIN_LANE_DIVERGED, message=review_warning_text(headline, setting))
        message = lane_diverged_text(headline, verdict.remote, lane_branch)
        return ReviewLaneAction(ReviewLaneKind.REFUSE, verdict, remote_ref=ref, code=ORIGIN_LANE_DIVERGED, message=message)
    if verdict.state is FreshnessState.UNREACHABLE:
        return ReviewLaneAction(ReviewLaneKind.WARN, verdict, code=ORIGIN_UNREACHABLE, message=_headline(ORIGIN_UNREACHABLE, verdict))
    if verdict.state is FreshnessState.REMOTE_AMBIGUOUS:
        return ReviewLaneAction(ReviewLaneKind.WARN, verdict, code=ORIGIN_REMOTE_AMBIGUOUS, message=_headline(ORIGIN_REMOTE_AMBIGUOUS, verdict))
    if verdict.state is FreshnessState.COMPARE_FAILED:
        return ReviewLaneAction(ReviewLaneKind.WARN, verdict, code=ORIGIN_COMPARE_FAILED, message=_headline(ORIGIN_COMPARE_FAILED, verdict))
    if verdict.state is FreshnessState.REMOTE_MISSING and verdict.detail:
        return ReviewLaneAction(ReviewLaneKind.WARN, verdict, message=verdict.detail)
    return ReviewLaneAction(ReviewLaneKind.KEEP, verdict)


def _only_verdict(verdicts: list[FreshnessVerdict]) -> FreshnessVerdict:
    (verdict,) = verdicts
    return verdict
