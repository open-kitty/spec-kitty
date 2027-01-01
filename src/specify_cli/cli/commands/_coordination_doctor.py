"""Coordination + git-health cluster for ``doctor`` (WP07, #2059).

Extracts Cluster K out of ``doctor.py``: the git-version (RR-01) check, the
tracked-``.worktrees/`` hygiene check, the coordination-worktree health check,
and the lane sparse-checkout drift check. The ``_check_lane_sparse_checkout_drift``
CC19 monolith is decomposed into <=15-CC sub-helpers (per-lane scan + finding
assembly).

H2 / I-6 — CRITICAL: ``merge.path_is_under_worktrees`` is imported FUNCTION-LOCAL
inside :func:`_check_tracked_worktrees_content`. Hoisting it to module scope
reintroduces the ``doctor <-> merge`` module-load cycle. It must stay local.

Import discipline (one-way, I-2): imports shared infra from
:mod:`._doctor_shared`; never imports the CLI ``doctor`` module at module scope.

WP06 (coord-commit-integrity-01KY5JS8, FR-008/FR-009, Gap-1): adds the
coord-BRANCH-vs-``target_branch`` staleness detector
(:func:`_coord_branch_stale_vs_target_finding`), the ``--check-staleness``
doctor mode, and the minimized ``--fix`` fast-forward
(:func:`_apply_coord_staleness_fixes`). This is distinct from the existing
``_coord_worktree_stale_finding`` (worktree HEAD vs its OWN coord branch) —
Gap-1 is the residual case where the coord branch itself falls behind the
branch it publishes onto. ``--fix`` stays MINIMIZED (C-003): it performs ONLY
this fast-forward, and FAILS LOUD (unified diff, zero mutation) on anything
short of strict-ancestor + a clean coord worktree (C-005 warn-first).
:func:`check_and_warn_coord_staleness` is the public one-liner hook consumed
by ``agent/tasks_finalize.py`` (DIRECTIVE_024 declared out-of-map call — that
module is outside this WP's ``owned_files``).
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

import typer
from rich.markup import escape

from kernel.git import GitCommandError, status_entries, tracked_paths
from specify_cli.core.constants import KITTY_SPECS_DIR
from specify_cli.core.paths import locate_project_root
from specify_cli.core.utils import safe_is_dir
from specify_cli.mission_metadata import load_meta

from . import _doctor_shared
from ._doctor_shared import console

if TYPE_CHECKING:
    from specify_cli.services.custody import CustodyClient, CustodyError, Holder, UndertakingSummary

# ``__all__`` lists this sibling's cross-module contract: the entrypoint +
# ``DoctorFinding`` + the health-check helpers ``doctor.py`` re-exports, plus
# the WP06 finalize-tasks hook. The remaining helpers (``_detect_git_version``,
# ``_check_tracked_worktrees_content``) are intra-module (used here + by this
# module's own unit tests) and are deliberately NOT exported — listing them
# would register orphan public symbols under the dead-symbol gate
# (tests/architectural/test_no_dead_symbols).
__all__ = [
    "DoctorFinding",
    "run_coordination_health",
    "check_and_warn_coord_staleness",
    "_check_git_version",
    "_check_coordination_worktree_health",
    "_check_lane_sparse_checkout_drift",
]


@dataclass
class DoctorFinding:
    """A single doctor finding emitted by a WP04 health check.

    Stable shape so that downstream tools (and tests) can rely on it.
    """

    severity: str  # "ok" | "warning" | "error"
    message: str
    next_step: str | None = None
    error_code: str | None = None
    extra: dict[str, object] = field(default_factory=dict)


_MIN_GIT_VERSION: tuple[int, int] = (2, 25)
_LANE_DRIFT_CODE = "LANE_SPARSE_CHECKOUT_DRIFT"

#: Recovery command for workspace / worktree issues (SC-005 / FR-007 / #1890).
#: The former worktree-repair subcommand was removed post-#2135; the real
#: recovery surface is ``doctor workspaces --fix``.
_WORKSPACE_RECOVERY_CMD = "spec-kitty doctor workspaces --fix"

#: Hint for the never-created coordination branch case (FR-003 / #2240).
#: The coord branch was never created (or was deleted). The correct recovery is
#: to flatten the mission by removing the `coordination_branch` key from meta.json.
_COORD_BRANCH_ABSENT_HINT = (
    "Flatten the mission: remove the `coordination_branch` key from meta.json "
    "(the coordination topology was never activated). Then run "
    "`spec-kitty migrate backfill-topology` to re-derive and persist the topology."
)

#: Belt-and-suspenders re-verify guard at the destructive flatten site itself
#: (FR-004 / #4979). The CHECK site (`_coord_branch_exists`) already stops
#: emitting `COORDINATION_WORKTREE_NEVER_CREATED` for a remote-only branch
#: after WP01 -- these hints cover the independent case where the FIX is
#: reached anyway (a future probe regression, a race). Fail-closed toward
#: "do not destroy": HIT and ERROR both skip the flatten.
_COORD_BRANCH_REMOTE_HIT_SKIP_LEAD = "still exists on a remote -- not flattened."
_COORD_BRANCH_REMOTE_ERROR_SKIP_HINT = (
    "could not be verified against the remote (network error or timeout); leaving meta.json unchanged until connectivity is restored -- not flattened"
)

#: #7552 (FR-001): ``--fix`` with no named scope refuses, mutating nothing. A repair
#: is destructive (a flatten), so its blast radius is never implicit.
_FIX_SCOPE_REQUIRED_CODE = "COORDINATION_FIX_SCOPE_REQUIRED"
_FIX_SCOPE_REQUIRED_MESSAGE = (
    "`doctor coordination --fix` repairs only the Missions you name. Pass "
    "`--mission <handle>` to repair one Mission, or `--all-missions` to repair every "
    "Mission in this repository. Nothing was changed."
)
#: #7552 (FR-004): ``--mission`` and ``--all-missions`` name conflicting scopes.
_FIX_SCOPE_CONFLICT_CODE = "COORDINATION_FIX_SCOPE_CONFLICT"
_FIX_SCOPE_CONFLICT_MESSAGE = "`--mission` and `--all-missions` cannot be combined: name one Mission, or all of them. Nothing was changed."
#: #7552 (FR-006): a Mission branch whose ``meta.json`` could not be read.
_BRANCH_META_UNREADABLE_CODE = "COORDINATION_BRANCH_META_UNREADABLE"
#: #8841: the Missions only a Mission branch holds are read through the custody service. With no
#: verified service the scan is not performed, and the run says so; nothing reads the branches instead.
_BRANCH_SCAN_NOT_PERFORMED_CODE = "COORDINATION_BRANCH_SCAN_NOT_PERFORMED"
#: #8841: the service could not read a local Mission branch in full; a Mission only it holds is not reported.
_BRANCH_SCAN_INCOMPLETE_CODE = "COORDINATION_BRANCH_SCAN_INCOMPLETE"
#: What to do about each cause that names no remedy of its own (:func:`_branch_scan_remedy`).
_ADDRESSED_SERVICE_REMEDY = "Correct SPEC_KITTY_CUSTODY_URL and SPEC_KITTY_CUSTODY_TOKEN_FILE, or unset them to use this repository's own service."
_NO_SERVICE_REMEDY = (
    "Stop a service that runs and no longer answers with `spec-kitty service stop --service custody-service`, so that the next run starts a new one."
)
_BAD_ANSWER_REMEDY = (
    "The custody service answered with an error or outside its contract: stop it with `spec-kitty service stop --service custody-service`, "
    "so that the next run starts a new one."
)
#: Core did not start an addressed service and cannot stop it.
_ADDRESSED_BAD_ANSWER_REMEDY = (
    "The service SPEC_KITTY_CUSTODY_URL names answered with an error or outside its contract: check or restart it where it was started, "
    "or unset SPEC_KITTY_CUSTODY_URL and SPEC_KITTY_CUSTODY_TOKEN_FILE to use this repository's own service."
)
_ADDRESS_ROUTE = " Or address a running custody service with SPEC_KITTY_CUSTODY_URL and SPEC_KITTY_CUSTODY_TOKEN_FILE."
_RUN_AGAIN = " Then run `spec-kitty doctor coordination` again."
_MANUAL_WORKTREE_ROUTE = (
    " To restore one Mission by hand, run from the repository root: `git worktree add .worktrees/<slug>-coord <branch>` "
    "(<slug> is the Mission's directory name, <branch> its Mission branch)."
)


def _detect_git_version() -> tuple[int, int] | None:
    """Return ``(major, minor)`` of the local git binary, or ``None`` on failure."""
    try:
        out = subprocess.check_output(
            ["git", "--version"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return None
    # Output shape: "git version 2.45.1.windows.1" — take the first two numbers.
    parts = out.split()
    if len(parts) < 3:
        return None
    nums = parts[2].split(".")
    try:
        return int(nums[0]), int(nums[1])
    except (ValueError, IndexError):
        return None


def _check_git_version(
    detected: tuple[int, int] | None = None,
) -> list[DoctorFinding]:
    """RR-01: refuse to operate on git older than ``_MIN_GIT_VERSION``.

    ``detected`` is injectable for tests; production callers pass
    ``None`` and the function detects from the live binary.
    """
    version = detected if detected is not None else _detect_git_version()
    if version is None:
        return [
            DoctorFinding(
                severity="error",
                message="Could not detect git version. spec-kitty requires git >= 2.25.",
                next_step="Install or upgrade git to >= 2.25.",
                error_code="GIT_VERSION_UNDETECTABLE",
            )
        ]
    if version < _MIN_GIT_VERSION:
        return [
            DoctorFinding(
                severity="error",
                message=(
                    f"git {version[0]}.{version[1]} is older than the required "
                    f"{_MIN_GIT_VERSION[0]}.{_MIN_GIT_VERSION[1]}. "
                    "Sparse-checkout exclusion of status files requires the "
                    "modern non-cone surface."
                ),
                next_step=("Upgrade git to >= 2.25 — see https://git-scm.com/downloads."),
                error_code="GIT_VERSION_TOO_OLD",
                extra={"detected": f"{version[0]}.{version[1]}"},
            )
        ]
    return [
        DoctorFinding(
            severity="ok",
            message=f"git {version[0]}.{version[1]} satisfies the >= 2.25 requirement.",
        )
    ]


def _check_tracked_worktrees_content(repo_root: Path) -> list[DoctorFinding]:
    """FR-035 (#1772 Bug 0): flag any TRACKED content under ``.worktrees/``.

    ``.worktrees/`` is execution scratch space and must never be committed.
    Tracked content there (e.g. ``.worktrees/<m>-coord/…`` junk) is the
    precondition for the #1772 merge-staging failures: finalize/recovery/merge
    flows could re-stage it, and post-merge validation could try to read it from
    a branch tree. This check uses ``git ls-files`` to surface such content with
    a remediation hint. It reuses the single ``.worktrees/`` predicate that the
    merge staging guards use (Randy Reducer: one predicate, no copies).
    """

    # H2 / I-6: keep this import FUNCTION-LOCAL — hoisting it to module scope
    # reintroduces the doctor <-> merge module-load cycle.
    from specify_cli.cli.commands.consolidate import path_is_under_worktrees
    from specify_cli.core.constants import WORKTREES_DIR

    try:
        listed = tracked_paths(repo_root, pathspecs=[WORKTREES_DIR])
    except GitCommandError:
        # Advisory doctor check: not a git repo / git error -- nothing to report here.
        return []

    tracked = [str(path) for path in listed if path_is_under_worktrees(Path(str(path)))]
    if not tracked:
        return [
            DoctorFinding(
                severity="ok",
                message=f"No tracked content under {WORKTREES_DIR}/.",
            )
        ]

    preview = tracked[:10]
    more = "" if len(tracked) <= 10 else f" (+{len(tracked) - 10} more)"
    return [
        DoctorFinding(
            severity="error",
            message=(
                f"{len(tracked)} tracked file(s) under {WORKTREES_DIR}/ — this is "
                "execution scratch space and must never be committed. Tracked "
                "content here drives the #1772 merge-staging failures."
            ),
            next_step=(f"Remove it from version control: `git rm -r --cached {WORKTREES_DIR}/` then commit, and ensure `{WORKTREES_DIR}/` is gitignored."),
            error_code="TRACKED_WORKTREES_CONTENT",
            extra={"tracked": preview, "tracked_count": len(tracked), "truncated": more != ""},
        )
    ]


def _coordination_identity(
    mission_meta: dict[str, object],
) -> tuple[str, str, str] | None:
    """Return ``(coord_branch, mission_slug, mission_id)`` or None for legacy/incomplete.

    Returns None when the mission is legacy (no coordination_branch). A tuple of
    empty strings is never returned; an incomplete-but-coordinated mission yields
    ``("", "", "")`` so callers can distinguish "skip" (None) from "warn".
    """
    coord_branch = mission_meta.get("coordination_branch")
    mission_slug = mission_meta.get("mission_slug") or mission_meta.get("slug")
    mission_id = mission_meta.get("mission_id")
    if not isinstance(coord_branch, str) or not coord_branch:
        return None
    if not isinstance(mission_slug, str) or not isinstance(mission_id, str):
        return ("", "", "")
    return (coord_branch, mission_slug, mission_id)


def _coord_worktree_actual_head(worktree: Path) -> str:
    """Return the coord worktree's checked-out ref, or ``"<detached>"``.

    Shared by :func:`_coord_worktree_head_finding` (the general health-check
    warning) and :func:`_coord_worktree_mismatch_fix_blocked_finding` (the
    dedicated ``--fix`` refusal, #4950 second-opinion follow-up) so both read
    the same single git call's shape.
    """
    try:
        return subprocess.check_output(
            ["git", "-C", str(worktree), "symbolic-ref", "HEAD"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except subprocess.CalledProcessError:
        return "<detached>"


def _coord_worktree_head_finding(worktree: Path, coord_branch: str) -> DoctorFinding | None:
    """Return a finding if the coord worktree HEAD is off the coord branch."""

    actual_head = _coord_worktree_actual_head(worktree)
    expected = f"refs/heads/{coord_branch}"
    if actual_head == expected or actual_head.removeprefix("refs/heads/") == coord_branch:
        return None
    return DoctorFinding(
        severity="warning",
        message=(f"Coordination worktree {worktree} is on {actual_head!r}, expected {coord_branch!r}."),
        next_step=(f"Inspect the worktree, then check out the coordination branch there: `git -C {worktree} checkout {coord_branch}`."),
        error_code="COORDINATION_WORKTREE_BRANCH_MISMATCH",
    )


def _coord_worktree_dirty_finding(worktree: Path) -> DoctorFinding | None:
    """Return a finding if the coord worktree has uncommitted changes."""

    try:
        dirty = status_entries(worktree, untracked=None)
    except GitCommandError:
        # Advisory doctor check: an unreadable worktree yields no dirty finding (other checks cover it).
        dirty = ()
    if not dirty:
        return None
    return DoctorFinding(
        severity="warning",
        message=f"Coordination worktree {worktree} has uncommitted changes.",
        next_step=("Commit or discard the changes inside the coord worktree before next implement/review."),
        error_code="COORDINATION_WORKTREE_DIRTY",
    )


def _rev_parse(cwd: Path, ref: str) -> str:
    """Return the SHA ``ref`` resolves to in ``cwd``, or ``""`` when unreadable.

    Shared by every stale/FF-candidate check in this module (worktree-vs-branch
    and, per WP06, branch-vs-target) so there is exactly one "resolve a git ref
    to a SHA, tolerate failure" seam.
    """
    try:
        return subprocess.check_output(
            ["git", "-C", str(cwd), "rev-parse", ref],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def _is_ff_candidate(repo_root: Path, ancestor_sha: str, descendant_sha: str) -> bool:
    """True iff ``ancestor_sha`` is a STRICT ancestor of ``descendant_sha``.

    Uses ``git merge-base --is-ancestor`` scoped at ``repo_root`` (readable
    regardless of which worktree/branch resolved either SHA). Equal SHAs,
    blank input, or a genuinely-diverged pair all return ``False`` — never
    raises.
    """
    if not ancestor_sha or not descendant_sha or ancestor_sha == descendant_sha:
        return False
    try:
        result = subprocess.run(
            ["git", "-C", str(repo_root), "merge-base", "--is-ancestor", ancestor_sha, descendant_sha],
            capture_output=True,
        )
    except OSError:
        return False
    return result.returncode == 0


def _fast_forward_finding(
    *,
    subject_sha: str,
    tip_sha: str,
    repo_root: Path,
    message: str,
    next_step: str,
    error_code: str,
) -> DoctorFinding | None:
    """Return a stale/FF-candidate finding, or ``None`` when in sync or diverged.

    Pure predicate — NEVER mutates (C-005 warn-first). ``subject_sha`` is the
    ref that may be behind; ``tip_sha`` is the ref it would fast-forward to.
    Returns ``None`` when the SHAs match (nothing to report) or ``subject_sha``
    is not a strict ancestor of ``tip_sha`` (diverged — the caller decides how,
    or whether, to surface that separately).
    """
    if not subject_sha or not tip_sha or subject_sha == tip_sha:
        return None
    if not _is_ff_candidate(repo_root, subject_sha, tip_sha):
        return None
    return DoctorFinding(
        severity="warning",
        message=message,
        next_step=next_step,
        error_code=error_code,
    )


def _coord_worktree_stale_finding(
    worktree: Path,
    repo_root: Path,
    coord_branch: str,
) -> DoctorFinding | None:
    """Return a finding if the coord worktree HEAD is behind the coord branch tip.

    Compares the worktree HEAD SHA with the coord branch tip via
    :func:`_fast_forward_finding` (merge-base --is-ancestor under the hood).
    Returns None when SHAs match, when the worktree has diverged (not a clean
    fast-forward candidate), or when git is unreadable.
    """
    worktree_head = _rev_parse(worktree, "HEAD")
    branch_tip = _rev_parse(repo_root, f"refs/heads/{coord_branch}")
    return _fast_forward_finding(
        subject_sha=worktree_head,
        tip_sha=branch_tip,
        repo_root=repo_root,
        message=(f"Coordination worktree {worktree} is behind the coord branch {coord_branch!r} tip (fast-forward available)."),
        next_step=(f"Run `{_WORKSPACE_RECOVERY_CMD}` to refresh it (fast-forwards stale coord worktrees)."),
        error_code="COORDINATION_WORKTREE_STALE",
    )


def _resolve_coord_short(mission_slug: str, mission_id: str) -> str:
    """Resolve the mid8 short-id used to derive coord worktree/branch paths.

    Routes through the authoritative :func:`~specify_cli.lanes.branch_naming.resolve_mid8`
    resolver (WP03 / FR-009), which never raises (it declines to ``""``). The
    ``or mission_id[:8]`` fallback consciously PRESERVES the prior short-id
    tolerance. Shared by every call site that needs to derive a coord
    worktree/branch path from mission identity (campsite: was duplicated in
    :func:`_check_coordination_worktree_health` and
    :func:`_check_lane_sparse_checkout_drift`).
    """
    from specify_cli.lanes.branch_naming import resolve_mid8

    return resolve_mid8(mission_slug, mission_id=mission_id) or mission_id[:8]


def _coord_worktree_missing_remote_only_steps(
    repo_root: Path,
    mission_slug: str,
    coord_branch: str,
) -> str:
    """#5113 / FR-014: the truthful ordered remedy
    for a coordination branch with neither a local head nor the owning
    remote's tracking ref in this clone (a single-branch / shallow / CI clone).

    ``spec-kitty doctor coordination --fix`` alone REFUSES this state
    (``materialize_coord_surface_for_write`` materializes from the tracking ref
    only, #5936) -- naming it as the LEADING remedy loops the operator
    back to a command that just refused. The single construction site
    (S1192): both the ``COORDINATION_WORKTREE_MISSING`` finding builder
    (:func:`_check_coordination_worktree_health`) and the ``--fix`` fixer's
    warning (:func:`_apply_missing_worktree_fix`) call this so the two
    truthful texts can never drift apart.

    #5287: the steps themselves are composed by
    :func:`mission_runtime.coord_remedy.remote_only_steps`, the one owner shared
    with the unmaterialized-coordination refusal and the coordination write
    refusal: they name the remote that owns the branch (never a hard-coded
    ``origin``) and skip the fetch when this clone already holds the tracking ref.
    """
    from mission_runtime import coordination_doctor_command, remote_only_branch, remote_only_steps

    return remote_only_steps(
        remote_only_branch(repo_root, coord_branch),
        repo_root,
        coordination_doctor_command(mission_slug),
    )


def _check_coordination_worktree_health(
    repo_root: Path,
    mission_meta: dict[str, object],
) -> list[DoctorFinding]:
    """Verify the coordination worktree exists and is healthy.

    Returns one finding per discovered problem (or one ``ok`` finding if
    everything is fine). Skips silently for legacy missions (no
    ``coordination_branch`` field) because the coordination worktree
    concept does not apply there.
    """
    from specify_cli.coordination import CoordinationWorkspace

    identity = _coordination_identity(mission_meta)
    if identity is None:
        return []
    coord_branch, mission_slug, mission_id = identity
    if not mission_slug or not mission_id:
        return [
            DoctorFinding(
                severity="warning",
                message=("meta.json carries coordination_branch but is missing mission_slug/mission_id; coord worktree health cannot be verified."),
                next_step="Run `spec-kitty doctor identity --json` for details.",
                error_code="COORDINATION_META_INCOMPLETE",
            )
        ]

    short = _resolve_coord_short(mission_slug, mission_id)
    worktree = CoordinationWorkspace.worktree_path(repo_root, mission_slug, short)

    if not worktree.exists():
        # Reuse the canonical branch-existence probe (WP02 seam: _coord_branch_exists
        # in surface_resolver) to distinguish never-created from merely missing.
        # Function-local import keeps the one-way I-2 discipline intact.
        from specify_cli.coordination.surface_resolver import (
            _coord_branch_exists,
            _coord_branch_is_local_head,
            coord_branch_tracking_ref,
        )

        if not _coord_branch_exists(repo_root, coord_branch):
            # Branch was never created or has been deleted.  Flatten is the
            # correct recovery, consistent with WP02 / CoordinationBranchDeleted.
            return [
                DoctorFinding(
                    severity="warning",
                    message=(
                        f"Coordination worktree {worktree} is missing for mission "
                        f"{mission_slug!r} and the declared coordination branch "
                        f"{coord_branch!r} does not exist in git "
                        "(never created or deleted)."
                    ),
                    next_step=_COORD_BRANCH_ABSENT_HINT,
                    error_code="COORDINATION_WORKTREE_NEVER_CREATED",
                )
            ]

        # Branch exists but the worktree has not been materialised yet.
        # #5113/FR-014: lead with the doctor `--fix` command, which actually
        # materializes the worktree (via `materialize_coord_surface_for_write`,
        # the canonical materializer) — not `doctor workspaces --fix`, which only
        # removes husks and cannot CREATE a worktree (#2240). The raw
        # `git worktree add` is kept as a manual fallback, and `recovery_args`
        # (still the raw git command) stays pinned for callers that shell out
        # to it directly -- it also works for the remote-only sub-case below
        # via git's own remote-tracking DWIM.
        _recovery_args = [
            "git",
            "-C",
            str(repo_root),
            "worktree",
            "add",
            str(worktree),
            coord_branch,
        ]
        # #5113: a branch this clone has no ref for at all (a single-branch /
        # shallow / CI clone that never fetched it) is never auto-materialized
        # by `--fix` (materialize_coord_surface_for_write refuses it) -- leading
        # with the bare `--fix` command there is a remedy that refuses and loops
        # the operator back to itself. Classify it here and lead with the
        # truthful ordered steps instead.
        # #5936: a branch this clone holds as a remote-tracking ref (a teammate's
        # clone / pull) IS materialized by `--fix`, which creates the local head
        # from that ref first, so it gets the same `--fix`-led remedy.
        is_local_head = _coord_branch_is_local_head(repo_root, coord_branch)
        if is_local_head or coord_branch_tracking_ref(repo_root, coord_branch) is not None:
            next_step = (
                f"Run: `spec-kitty doctor coordination --mission {mission_slug} --fix` "
                f"(or, manually: `git -C {shlex.quote(str(repo_root))} worktree add {shlex.quote(str(worktree))} {coord_branch}`)"
            )
        else:
            next_step = _coord_worktree_missing_remote_only_steps(
                repo_root,
                mission_slug,
                coord_branch,
            )
        return [
            DoctorFinding(
                severity="warning",
                message=(f"Coordination worktree {worktree} is missing for mission {mission_slug!r} (the branch {coord_branch!r} exists)."),
                next_step=next_step,
                error_code="COORDINATION_WORKTREE_MISSING",
                extra={
                    "recovery_args": _recovery_args,
                    "mission_slug": mission_slug,
                    "mid8": short,
                    "coord_branch": coord_branch,
                },
            )
        ]

    husk_finding = _coord_worktree_husk_finding(repo_root, worktree, coord_branch, mission_slug, short)
    if husk_finding is not None:
        return [husk_finding]

    findings: list[DoctorFinding] = []
    head_finding = _coord_worktree_head_finding(worktree, coord_branch)
    if head_finding is not None:
        findings.append(head_finding)
    dirty_finding = _coord_worktree_dirty_finding(worktree)
    if dirty_finding is not None:
        findings.append(dirty_finding)
    stale_finding = _coord_worktree_stale_finding(worktree, repo_root, coord_branch)
    if stale_finding is not None:
        findings.append(stale_finding)

    if not findings:
        findings.append(
            DoctorFinding(
                severity="ok",
                message=f"Coordination worktree {worktree} is healthy.",
            )
        )
    return findings


#: #5764: a plain, unregistered directory sits where the coordination worktree belongs (a "husk";
#: released 4.0.0rc5's ``mark-status`` left one when the worktree was not materialized). Commands
#: that read coordination files take it as the coordination surface.
_COORD_HUSK_CODE = "COORDINATION_WORKTREE_HUSK"


def _is_registered_checkout(repo_root: Path, worktree: Path) -> bool:
    """True when *worktree* has a ``.git`` entry and ``git worktree list`` registers it (#5764)."""
    from specify_cli.status import registered_worktree_paths

    if not (worktree / ".git").exists():
        return False
    registered = registered_worktree_paths(repo_root)
    return registered.error is None and worktree.resolve() in registered.paths


def _coord_worktree_husk_finding(repo_root: Path, worktree: Path, coord_branch: str, mission_slug: str, mid8: str) -> DoctorFinding | None:
    """#5764: report an unregistered directory without ``.git`` at the coordination worktree path.

    ``git -C <husk>`` walks up to the primary checkout, so the head check would misread its
    branch; it is a husk, not a worktree. A path ``git worktree list`` registers (a broken
    worktree) is left to the checks below and to ``git worktree repair``: ``--fix`` never moves
    a registered worktree. An unreadable registration is not judged a husk either. When the
    coordination branch no longer exists, nothing can be materialized there: the finding says
    so and ``--fix`` leaves the husk in place (``extra["fixable"]`` is ``False``).
    """
    from specify_cli.coordination.surface_resolver import _coord_branch_exists
    from specify_cli.status import registered_worktree_paths

    if (worktree / ".git").exists():
        return None
    registered = registered_worktree_paths(repo_root)
    if registered.error is not None or worktree.resolve() in registered.paths:
        return None
    fixable = _coord_branch_exists(repo_root, coord_branch)
    if fixable:
        next_step = (
            f"Run: `spec-kitty doctor coordination --mission {mission_slug} --fix` (it moves the husk aside, "
            "keeping it, and re-materializes the coordination worktree from its branch)."
        )
    else:
        next_step = (
            f"The coordination branch {coord_branch!r} does not exist, so `--fix` cannot materialize a worktree "
            f"and leaves the husk in place. Copy out what the husk holds ({worktree}), then follow the "
            "missing-branch recovery: " + _COORD_BRANCH_ABSENT_HINT
        )
    return DoctorFinding(
        severity="warning",
        message=(
            f"Coordination worktree path {worktree} for mission {mission_slug!r} is a plain directory "
            f"that is not a registered git worktree (a husk); commands that read coordination files take it as the "
            f"coordination surface instead of the branch {coord_branch!r}."
        ),
        next_step=next_step,
        error_code=_COORD_HUSK_CODE,
        extra={
            "mission_slug": mission_slug,
            "mid8": mid8,
            "coord_branch": coord_branch,
            "husk_path": str(worktree),
            "fixable": fixable,
        },
    )


def coordination_husk_findings(repo_root: Path) -> list[DoctorFinding]:
    """Every ``COORDINATION_WORKTREE_HUSK`` finding in *repo_root*: the doctor's own detection, for ``upgrade`` (#5764).

    Report only: it moves nothing. Discovery problems are left to ``doctor coordination``.
    """
    findings: list[DoctorFinding] = []
    for scanned in _scan_missions(repo_root, None).missions:
        findings.extend(f for f in _check_coordination_worktree_health(repo_root, scanned.meta) if f.error_code == _COORD_HUSK_CODE)
    return findings


# ---------------------------------------------------------------------------
# WP06 (coord-commit-integrity-01KY5JS8, FR-008/FR-009, Gap-1): coord BRANCH
# vs `target_branch` staleness. Distinct from `_coord_worktree_stale_finding`
# above (worktree HEAD vs its OWN coord branch) -- this is the residual case
# where the coord branch itself has fallen behind (or diverged from) the
# branch it publishes onto.
# ---------------------------------------------------------------------------

#: `--fix`-eligible: coord tip is a strict ancestor of target (clean FF).
_COORD_STALE_VS_TARGET_CODE = "COORDINATION_BRANCH_STALE_VS_TARGET"
#: NOT `--fix`-eligible: coord and target have diverged.
_COORD_DIVERGED_VS_TARGET_CODE = "COORDINATION_BRANCH_DIVERGED_VS_TARGET"
_COORD_DIVERGED_VS_TARGET_HINT = (
    "Inspect and reconcile manually; `spec-kitty doctor coordination --fix --mission <mission>` will refuse to mutate a diverged coordination branch."
)


def _coord_branch_stale_vs_target_finding(
    repo_root: Path,
    coord_branch: str,
    target_branch: str,
    *,
    mission_dir_name: str | None = None,
) -> DoctorFinding | None:
    """FR-008 (Gap-1): compare the coord branch TIP against ``target_branch``.

    * Strict ancestor (coord tip behind target, cleanly fast-forwardable) ->
      a non-blocking ``warning``, coded so ``--fix`` knows it may act
      (FR-009).
    * Ahead of target BY DESIGN (T034/D6, ``mission_dir_name`` supplied and
      :func:`~specify_cli.missions._create.is_expected_coordination_divergence`
      holds) -> ``None`` (FR-002b): a freshly seeded Mission's coordination
      branch is expected to carry COORD-only commits past target, and that is
      not the genuine divergence this finding exists to catch.
    * SHAs differ but are NOT a strict-ancestor pair (and not an expected
      divergence) -> diverged -> a distinct non-blocking ``warning`` that
      ``--fix`` refuses to touch (C-005 warn-first).
    * SHAs equal, or either ref is unreadable -> ``None`` (nothing to report).

    ``mission_dir_name`` is keyword-only with a default (brownfield scout,
    T035): existing callers that pass only the three positionals, or a test
    double that monkeypatches this function with ``lambda *a``, keep working
    unchanged -- they simply never see the FR-002b exemption (every genuine
    staleness/divergence finding they exercise is unaffected by it).
    """
    coord_sha = _rev_parse(repo_root, f"refs/heads/{coord_branch}")
    target_sha = _rev_parse(repo_root, f"refs/heads/{target_branch}")
    if not coord_sha or not target_sha or coord_sha == target_sha:
        return None
    if _is_ff_candidate(repo_root, target_sha, coord_sha):
        # Coord branch strictly AHEAD of target: it carries only its own
        # coordination commits (e.g. the status log a create seeds, #5440).
        return None
    stale = _fast_forward_finding(
        subject_sha=coord_sha,
        tip_sha=target_sha,
        repo_root=repo_root,
        message=(f"Coordination branch {coord_branch!r} is behind target branch {target_branch!r} (fast-forward available)."),
        next_step=f"Run `spec-kitty doctor coordination --fix --mission {mission_dir_name or '<mission>'}` to fast-forward it.",
        error_code=_COORD_STALE_VS_TARGET_CODE,
    )
    if stale is not None:
        return stale
    if mission_dir_name is not None:
        from specify_cli.missions._create import is_expected_coordination_divergence

        if is_expected_coordination_divergence(
            repo_root,
            coordination_branch=coord_branch,
            target_branch=target_branch,
            mission_dir_name=mission_dir_name,
        ):
            return None
    return DoctorFinding(
        severity="warning",
        message=(f"Coordination branch {coord_branch!r} has diverged from target branch {target_branch!r} and cannot be fast-forwarded automatically."),
        next_step=_COORD_DIVERGED_VS_TARGET_HINT,
        error_code=_COORD_DIVERGED_VS_TARGET_CODE,
    )


def _coord_vs_target_shas(
    repo_root: Path,
    mission_meta: dict[str, object],
) -> tuple[str, str, str, str] | None:
    """Resolve ``(coord_branch, target_branch, coord_sha, target_sha)`` for one mission.

    Shared identity + ``target_branch`` + SHA-resolution preamble (A-3,
    coord-commit-integrity squad) for every Gap-1 coord-vs-target call site
    (:func:`_check_coord_branch_staleness`, :func:`_fix_one_mission_coord_staleness`).
    Returns ``None`` when the mission is legacy/non-coordinated, its
    slug/mission_id/``target_branch`` identity is incomplete, or either ref is
    unreadable. Deliberately does NOT compare the two SHAs for equality --
    "already in sync" means something different to each caller (a
    non-finding vs. nothing-to-fix), so that decision stays with them.
    """
    identity = _coordination_identity(mission_meta)
    if identity is None:
        return None
    coord_branch, mission_slug, mission_id = identity
    if not mission_slug or not mission_id:
        return None
    target_branch = mission_meta.get("target_branch")
    if not isinstance(target_branch, str) or not target_branch:
        return None
    coord_sha = _rev_parse(repo_root, f"refs/heads/{coord_branch}")
    target_sha = _rev_parse(repo_root, f"refs/heads/{target_branch}")
    if not coord_sha or not target_sha:
        return None
    return coord_branch, target_branch, coord_sha, target_sha


def _check_coord_branch_staleness(
    repo_root: Path,
    mission_meta: dict[str, object],
) -> list[DoctorFinding]:
    """FR-008 entry: coord-branch-vs-target staleness for one mission (Gap-1).

    Skips silently for legacy (non-coordinated) missions, incomplete
    identity, a missing/blank ``target_branch``, or an unreadable ref.
    """
    shas = _coord_vs_target_shas(repo_root, mission_meta)
    if shas is None:
        return []
    coord_branch, target_branch, _coord_sha, _target_sha = shas
    mission_dir_name = mission_meta.get("mission_slug") or mission_meta.get("slug")
    finding = _coord_branch_stale_vs_target_finding(
        repo_root,
        coord_branch,
        target_branch,
        mission_dir_name=mission_dir_name if isinstance(mission_dir_name, str) and mission_dir_name else None,
    )
    return [finding] if finding is not None else []


def check_and_warn_coord_staleness(feature_dir: Path, repo_root: Path) -> None:
    """Non-blocking WARN hook for ``finalize-tasks`` (FR-008 declared one-liner).

    ``finalize_tasks`` (``agent/tasks.py`` / ``agent/tasks_finalize.py``,
    DIRECTIVE_024 declared out-of-map call -- those modules sit outside this
    WP's ``owned_files``) calls this immediately after resolving
    ``feature_dir``/``repo_root`` to surface Gap-1 coord-vs-target staleness.
    Purely advisory: swallows a missing/malformed ``meta.json`` or a
    non-coordinated mission by returning silently, and NEVER raises -- it
    must not block finalize-tasks.
    """
    meta = load_meta(feature_dir, on_malformed="none")
    if meta is None:
        return
    for finding in _check_coord_branch_staleness(repo_root, meta):
        colour = {"warning": "yellow", "error": "red"}.get(finding.severity, "white")
        console.print(f"[{colour}]{finding.severity}[/{colour}]: {finding.message}")
        if finding.next_step:
            console.print(f"  → {finding.next_step}")


def _lane_sparse_file(lane_dir: Path) -> Path | None:
    """Resolve the lane's ``info/sparse-checkout`` path, or None if unresolvable."""

    try:
        raw = subprocess.check_output(
            ["git", "-C", str(lane_dir), "rev-parse", "--git-path", "info/sparse-checkout"],
            text=True,
        ).strip()
    except subprocess.CalledProcessError:
        return None
    sparse_file = Path(raw)
    if not sparse_file.is_absolute():
        sparse_file = lane_dir / sparse_file
    return sparse_file


def _scan_lane_sparse_drift(lane_dir: Path, expected: set[str]) -> DoctorFinding | None:
    """Return a drift finding for one lane worktree, or None when it is healthy."""
    repair_hint = f"Run `{_WORKSPACE_RECOVERY_CMD}` to restore."
    sparse_file = _lane_sparse_file(lane_dir)
    if sparse_file is None:
        return DoctorFinding(
            severity="warning",
            message=f"Could not resolve sparse-checkout path for {lane_dir}.",
            next_step=f"Run `{_WORKSPACE_RECOVERY_CMD}`.",
            error_code=_LANE_DRIFT_CODE,
        )
    if not sparse_file.exists():
        return DoctorFinding(
            severity="warning",
            message=(f"Lane worktree {lane_dir} is missing the sparse-checkout policy that excludes status files."),
            next_step=repair_hint,
            error_code=_LANE_DRIFT_CODE,
        )
    present = {line.strip() for line in sparse_file.read_text().splitlines() if line.strip()}
    missing = expected - present
    if not missing:
        return None
    return DoctorFinding(
        severity="warning",
        message=(f"Lane worktree {lane_dir} sparse-checkout is missing {len(missing)} expected pattern(s): {sorted(missing)}."),
        next_step=repair_hint,
        error_code=_LANE_DRIFT_CODE,
        extra={"missing_patterns": sorted(missing)},
    )


def _check_lane_sparse_checkout_drift(
    repo_root: Path,
    mission_meta: dict[str, object],
) -> list[DoctorFinding]:
    """Verify every lane worktree carries the expected sparse-checkout patterns.

    Skips silently for legacy missions.
    """
    from specify_cli.coordination import lane_sparse_checkout_patterns
    from specify_cli.lanes.branch_naming import lane_id_for_worktree_dir

    identity = _coordination_identity(mission_meta)
    if identity is None:
        return []
    _coord_branch, mission_slug, mission_id = identity
    if not mission_slug or not mission_id:
        return []

    short = _resolve_coord_short(mission_slug, mission_id)
    expected = set(lane_sparse_checkout_patterns(mission_slug, short))

    worktrees_dir = repo_root / ".worktrees"
    if not worktrees_dir.exists():
        return []

    # Cache `git worktree list --porcelain` so we don't shell out per lane.
    try:
        wt_list = subprocess.check_output(
            ["git", "-C", str(repo_root), "worktree", "list", "--porcelain"],
            text=True,
        )
    except subprocess.CalledProcessError:
        wt_list = ""

    findings: list[DoctorFinding] = []
    for lane_dir in sorted(worktrees_dir.iterdir()):
        # Only inspect lane worktrees for THIS mission. Recognition is by
        # recomposition (WP11, PD-12), not by prefix: a ``startswith`` check
        # over-matches a same-prefix impostor (e.g. a ``057-foobar-lane-a``
        # dir is not ``057-foo``'s), so the worktree dir name is confirmed by
        # re-composing it from ``mission_slug`` via the naming seam instead.
        if lane_id_for_worktree_dir(lane_dir.name, mission_slug) is None:
            continue
        if str(lane_dir.resolve()) not in wt_list:
            # Not a registered git worktree; skip silently.
            continue
        finding = _scan_lane_sparse_drift(lane_dir, expected)
        if finding is not None:
            findings.append(finding)

    if not findings:
        findings.append(
            DoctorFinding(
                severity="ok",
                message="All lane worktrees carry the expected sparse-checkout policy.",
            )
        )
    return findings


def _resolve_mission_dirs(repo_root: Path, mission_filter: str | None) -> list[Path]:
    """Return the ``kitty-specs/`` mission directories to scan.

    Without a filter: every direct child of ``kitty-specs/`` (the existing
    whole-repo scan). With a ``mission_filter`` handle (FR-012): the single
    directory the shared mission resolver
    (:func:`specify_cli.context.mission_resolver.resolve_mission` — the SAME
    resolver ``doctor mission-state`` uses) maps the handle to.
    :class:`~specify_cli.context.mission_resolver.MissionNotFoundError` /
    :class:`~specify_cli.context.mission_resolver.AmbiguousHandleError` propagate
    to the caller for mission-state-parity error handling — there is no silent
    fallback.

    ``safe_is_dir`` is evaluated per candidate exactly as the previous inline
    loop did (``#3194``: an unstattable candidate RAISES rather than being
    silently dropped), then the shared read-side Mission rule (#6758) decides:
    a child that
    :func:`~specify_cli.context.mission_resolver.is_selectable_mission_dir`
    rejects is read-side residue, so no finding is reported for a folder that is
    not a Mission. One ``TrackedMissionPaths`` memo per call keeps the git probe
    to at most one.
    """
    specs_dir = repo_root / KITTY_SPECS_DIR
    if not safe_is_dir(specs_dir):
        return []
    if mission_filter is not None:
        from specify_cli.context.mission_resolver import resolve_mission

        return [resolve_mission(mission_filter, repo_root).feature_dir]
    from specify_cli.context.mission_resolver import TrackedMissionPaths, is_selectable_mission_dir

    tracked = TrackedMissionPaths(repo_root)
    return [
        mission_dir
        for mission_dir in sorted(specs_dir.iterdir())
        if safe_is_dir(mission_dir) and is_selectable_mission_dir(mission_dir, repo_root=repo_root, tracked=tracked)
    ]


@dataclass(frozen=True)
class _ScannedMission:
    """One Mission the per-Mission checks run over (#7552).

    ``mission_dir`` is set only for a Mission directory in the repository root
    checkout: it is the one copy the ``NEVER_CREATED`` flatten may edit. A Mission
    read from a coordination worktree or straight from its Mission branch carries
    ``None`` and is never flattened.
    """

    meta: dict[str, object]
    mission_dir: Path | None
    #: True for a Mission only its own Mission branch carries (no checkout holds it).
    branch_only: bool = False


@dataclass(frozen=True)
class _MissionScan:
    """The Missions a run covers, the warnings their discovery raised, and the scope."""

    missions: list[_ScannedMission]
    warnings: list[DoctorFinding]


#: #7552: marks a ``COORDINATION_WORKTREE_MISSING`` finding for a Mission only its
#: Mission branch carries. ``--fix`` materializes it only under ``--mission``:
#: an operator may have removed the worktree on purpose and kept the branch, so
#: ``--all-missions`` must not bring such worktrees back unasked.
_BRANCH_ONLY_EXTRA = "branch_only"
_META_UNREADABLE_CODE = "COORDINATION_META_UNREADABLE"
#: The skip notice an unscoped ``--fix`` emits for such a Mission (distinct from the
#: re-collected ``COORDINATION_WORKTREE_MISSING`` finding it explains).
_BRANCH_ONLY_NOT_RESTORED_CODE = "COORDINATION_WORKTREE_NOT_RESTORED"


def _read_scanned_meta(mission_dir: Path) -> dict[str, object] | None:
    """The scan's one ``meta.json`` reader: an unreadable or malformed file skips the Mission.

    Silent by contract, as the scan always was: a broken ``meta.json`` is reported by
    ``doctor identity`` / ``doctor mission-state``, not here.
    """
    meta = load_meta(mission_dir, on_malformed="none")
    return meta if isinstance(meta, dict) else None


def _branch_only_warning(branch: str, handle: str, error: str) -> DoctorFinding:
    """A Mission branch whose ``meta.json`` could not be read: reported, never repaired."""
    return DoctorFinding(
        severity="warning",
        message=f"Could not read the meta.json of Mission {handle!r} as its Mission branch {branch!r} holds it: {error}",
        next_step=f"Inspect it with `git show {branch}:kitty-specs/<mission directory>/meta.json`.",
        error_code=_BRANCH_META_UNREADABLE_CODE,
        extra={"branch": branch, "mission_slug": handle},
    )


def _as_sentence(remedy: str) -> str:
    return f"{remedy[:1].upper()}{remedy[1:].rstrip('.')}."


def _branch_scan_remedy(error: CustodyError) -> str:
    """What to do about a scan that was not performed, by what stopped it (#8841), then the route by hand."""
    from specify_cli.services.custody import CUSTODY_ADDRESS_ENV, CustodyError

    bad_answer = error.error_code != CustodyError.UNAVAILABLE
    if os.environ.get(CUSTODY_ADDRESS_ENV[0]):
        remedy = _ADDRESSED_BAD_ANSWER_REMEDY if bad_answer else _ADDRESSED_SERVICE_REMEDY
    elif bad_answer:
        remedy = _BAD_ANSWER_REMEDY
    else:
        remedy = _as_sentence(error.remedy or _NO_SERVICE_REMEDY) + _ADDRESS_ROUTE
    return remedy + _RUN_AGAIN + _MANUAL_WORKTREE_ROUTE


def _branch_scan_not_performed(error: CustodyError) -> DoctorFinding:
    """The custody service did not answer: the Missions only a Mission branch holds were not looked for."""
    return DoctorFinding(
        severity="warning",
        message=(
            "The scan for Missions that only a Mission branch holds was NOT performed: "
            f"{error.args[0]} ({error.error_code}). Such a Mission is not reported and not repaired by this run."
        ),
        next_step=_branch_scan_remedy(error),
        error_code=_BRANCH_SCAN_NOT_PERFORMED_CODE,
        extra={"custody_code": error.error_code},
    )


def _mission_branch_of(ref: str) -> str | None:
    """The local Mission or coordination branch *ref* names, or ``None`` (a lane, remote-tracking or other branch)."""
    from kernel.git import LOCAL_REFS_PREFIX
    from specify_cli.lanes.branch_naming import mission_dir_of_branch

    branch = ref.removeprefix(LOCAL_REFS_PREFIX)
    return branch if branch != ref and mission_dir_of_branch(branch) is not None else None


def _has_mission_branch(repo_root: Path) -> bool:
    """Whether any local Mission or coordination branch exists; ``True`` when git cannot say, so the service is asked."""
    from kernel.git import GitCommandError
    from kernel.git.listing import ref_names
    from specify_cli.lanes.branch_naming import mission_branch_ref_glob

    try:
        refs = ref_names(repo_root, mission_branch_ref_glob())
    except GitCommandError:
        return True
    return any(_mission_branch_of(ref) is not None for ref in refs)


def _incomplete_branches_warning(incomplete_refs: tuple[str, ...]) -> DoctorFinding | None:
    """The local Mission branches the custody service could not read in full, as one warning."""
    branches = sorted(branch for branch in map(_mission_branch_of, incomplete_refs) if branch is not None)
    if not branches:
        return None
    return DoctorFinding(
        severity="warning",
        message=(
            "The custody service could not read these Mission branches in full (a damaged ref, an unreadable tip, "
            f"or a meta.json it cannot understand): {', '.join(branches)}. A Mission only such a branch holds is not reported. "
            "One unreadable record that every branch inherited can be the cause."
        ),
        next_step=(
            "Inspect a branch with `git ls-tree -r <branch> -- kitty-specs`, and a record with `git show <branch>:kitty-specs/<mission directory>/meta.json`."
        ),
        error_code=_BRANCH_SCAN_INCOMPLETE_CODE,
        extra={"branches": branches},
    )


def _owned_branch_meta(client: CustodyClient, holder: Holder, branch: str) -> dict[str, object] | None:
    """The Mission's ``meta.json`` as *branch* holds it, when that record names *branch* as its own (FR-007).

    A Mission branch contributes only the Mission whose meta names it as ``mission_branch`` or
    ``coordination_branch``; a directory the branch merely inherited answers ``None``. An unreadable
    record raises (:class:`CustodyError`, ``MetaDecodeError``) so the caller can report it.
    """
    from kernel.meta_decode import decode_meta

    meta = decode_meta(client.record(holder))
    if meta is None or branch not in (meta.get("mission_branch"), meta.get("coordination_branch")):
        return None
    return dict(meta)


def _branch_only_mission(client: CustodyClient, summary: UndertakingSummary) -> tuple[_ScannedMission | None, list[DoctorFinding]]:
    """The Mission *summary* names, read from the first local Mission branch that owns it; ``None`` when none does."""
    from kernel.meta_decode import MetaDecodeError
    from specify_cli.services.custody import CustodyError

    warnings: list[DoctorFinding] = []
    for holder in client.undertaking(summary).holders:
        branch = _mission_branch_of(holder.ref)
        if branch is None:
            continue
        try:
            meta = _owned_branch_meta(client, holder, branch)
        except (CustodyError, MetaDecodeError) as exc:
            if isinstance(exc, CustodyError) and not exc.concerns_record:
                raise  # the service failed: the whole scan was not performed, this record is not at fault
            warnings.append(_branch_only_warning(branch, summary.handle, str(exc.args[0]) if exc.args else type(exc).__name__))
            continue
        if meta is not None:
            return _ScannedMission(meta=meta, mission_dir=None, branch_only=True), warnings
    return None, warnings


def _checkout_mission_ids(repo_root: Path, off_root: list[_ScannedMission]) -> frozenset[str]:
    """The ``mission_id`` of every Mission a checkout holds: the root checkout's directories and *off_root*'s."""
    from specify_cli.context.mission_resolver import iter_kitty_specs_children

    metas = [_read_scanned_meta(child) for child in iter_kitty_specs_children(repo_root)] + [dict(m.meta) for m in off_root]
    return frozenset(mission_id for meta in metas if meta is not None and isinstance(mission_id := meta.get("mission_id"), str))


def _branch_only_missions(repo_root: Path, held: list[_ScannedMission]) -> tuple[list[_ScannedMission], list[DoctorFinding]]:
    """Missions only their own local Mission branch holds, read through the custody service (#7552 FR-006, #8841).

    A default Mission settled to ``lanes_with_coord`` keeps its PRIMARY partition on its topic
    branch; once the coordination worktree is gone (a removed worktree, a fresh clone), no
    checkout carries its directory. The custody service answers which undertakings the refs hold
    and which refs hold each; this takes those whose ``mission_id`` no checkout holds (*held* are
    the coordination-worktree copies already scanned) and that a local ``kitty/mission-*`` branch
    (lane branches skipped) both holds and is named by.

    With no verified service, or when it stops answering, nothing is reported as branch-only and
    one warning says the scan was not performed. Core never reads the branches itself instead.
    In a repository without a local Mission branch there is nothing to ask, so no service is started
    and none is needed.
    """
    from specify_cli.services.custody import CustodyError, connect

    if not _has_mission_branch(repo_root):
        return [], []
    missions: list[_ScannedMission] = []
    warnings: list[DoctorFinding] = []
    try:
        client = connect(repo_root)
        listing = client.undertakings()
        known = _checkout_mission_ids(repo_root, held)
        for summary in listing.items:
            if summary.undertaking_id in known:
                continue
            found, unreadable = _branch_only_mission(client, summary)
            warnings.extend(unreadable)
            if found is not None:
                missions.append(found)
    except CustodyError as exc:
        return [], [_branch_scan_not_performed(exc)]
    incomplete = _incomplete_branches_warning(listing.incomplete_refs)
    missions.sort(key=lambda m: str(m.meta.get("mission_slug") or ""))
    return missions, warnings + ([incomplete] if incomplete is not None else [])


def _off_root_missions(repo_root: Path, root_names: frozenset[str]) -> tuple[list[_ScannedMission], list[DoctorFinding]]:
    """Missions no root-checkout directory carries: coordination-worktree copies, then branch-only ones.

    A settled default Mission's PRIMARY partition lives in its coordination worktree (FR-061; read
    through the placement seam, ``missions._read_path_resolver``), and once that worktree is gone
    only its Mission branch carries it (FR-006; read through the custody service).
    """
    from specify_cli.missions._read_path_resolver import (
        _coord_worktree_mission_dir,
        coord_worktree_mission_names,
    )

    missions: list[_ScannedMission] = []
    seen = set(root_names)
    for name in coord_worktree_mission_names(repo_root):
        held = None if name in seen else _coord_worktree_mission_dir(repo_root, name)
        meta = _read_scanned_meta(held) if held is not None else None
        if meta is not None:
            missions.append(_ScannedMission(meta=meta, mission_dir=None))
            seen.add(name)
    branch_only, warnings = _branch_only_missions(repo_root, missions)
    return missions + branch_only, warnings


def _matches_handle(meta: dict[str, object], handle: str) -> bool:
    """Exact ``mission_id`` / mid8 / ``mission_slug`` match (the canonical ladder's keys).

    The mid8 comes from the one sanctioned cascade
    (:func:`~specify_cli.coordination.surface_resolver.resolve_declared_mid8`), never a re-slice.
    """
    from specify_cli.coordination.surface_resolver import resolve_declared_mid8

    slug = meta.get("mission_slug")
    if handle in (meta.get("mission_id"), slug):
        return True
    return isinstance(slug, str) and bool(slug) and resolve_declared_mid8(meta, slug) == handle


_MID8_HANDLE = re.compile(r"[0-9A-Za-z]{8}")


def _scan_scoped(repo_root: Path, handle: str) -> _MissionScan:
    """The one Mission *handle* names: the canonical resolver first, then the off-root records.

    The off-root records are consulted only when the resolver finds nothing (a Mission
    no checkout carries); more than one match there is ambiguous. No fallback to "all".
    """
    from specify_cli.context.mission_resolver import MissionNotFoundError

    try:
        resolved = _resolve_mission_dirs(repo_root, handle)
    except MissionNotFoundError:
        resolved = []
    if not resolved:  # no root ``kitty-specs/`` at all also lands here
        return _scan_off_root_handle(repo_root, handle)
    branch_warnings = _refuse_mid8_shared_with_off_root(repo_root, handle)
    mission_dir = resolved[0]
    meta = _read_scanned_meta(mission_dir)
    if meta is None:
        # Named, but unreadable: say so rather than report a healthy Mission (exit 0).
        unreadable = DoctorFinding(
            severity="error",
            message=f"Mission {handle!r} resolved to {mission_dir}, but its meta.json could not be read; nothing was checked or repaired.",
            next_step=f"Run `spec-kitty doctor mission-state --mission {handle}` for details.",
            error_code=_META_UNREADABLE_CODE,
            extra={"mission_dir": str(mission_dir)},
        )
        return _MissionScan(missions=[], warnings=[unreadable])
    scanned = _ScannedMission(meta=meta, mission_dir=_root_dir_or_none(repo_root, mission_dir))
    return _MissionScan(
        missions=[scanned],
        warnings=branch_warnings,
    )


def _warnings_for_match(handle: str, warnings: list[DoctorFinding]) -> list[DoctorFinding]:
    """The scan warnings that still matter once a Mission matched *handle* (#8841).

    A branch that could not be read is said. That the scan was not performed matters only for a mid8,
    where it leaves a namesake on a Mission branch not ruled out; a full slug or id names one Mission.
    """
    if _MID8_HANDLE.fullmatch(handle):
        return warnings
    return [w for w in warnings if w.error_code != _BRANCH_SCAN_NOT_PERFORMED_CODE]


def _could_not_look(handle: str, warnings: list[DoctorFinding]) -> list[DoctorFinding]:
    """The error for a *handle* nothing matched while the Mission branches were not all looked at (#8841)."""
    nothing_done = "Nothing was checked or repaired."
    reason = next((w for w in warnings if w.error_code == _BRANCH_SCAN_NOT_PERFORMED_CODE), None)
    if reason is not None:
        return [
            DoctorFinding(
                severity="error",
                message=f"No checkout holds Mission {handle!r}, and it could not be looked for on the Mission branches. {reason.message} {nothing_done}",
                next_step=reason.next_step,
                error_code=_BRANCH_SCAN_NOT_PERFORMED_CODE,
                extra={**reason.extra, "handle": handle},
            )
        ]
    could_not_look = DoctorFinding(
        severity="error",
        message=f"No checkout holds Mission {handle!r}, and it could not be looked for on every Mission branch. {nothing_done}",
        next_step="Resolve the Mission branch warnings of this run, then run the command again.",
        error_code=_BRANCH_SCAN_INCOMPLETE_CODE,
        extra={"handle": handle},
    )
    return [could_not_look, *warnings]


def _refuse_mid8_shared_with_off_root(repo_root: Path, handle: str) -> list[DoctorFinding]:
    """A mid8 that names a root Mission *and* an off-root one is ambiguous, never the root one.

    Returns the warnings of the branch-only scan, when it did not cover every Mission branch: the root
    Mission is then checked with that said, because a branch-only namesake could not be ruled out.
    """
    from specify_cli.context.mission_resolver import AmbiguousHandleError, iter_kitty_specs_children

    if not _MID8_HANDLE.fullmatch(handle):
        return []
    root_names = frozenset(child.name for child in iter_kitty_specs_children(repo_root))
    off_root, warnings = _off_root_missions(repo_root, root_names)
    if any(_matches_handle(m.meta, handle) for m in off_root):
        raise AmbiguousHandleError(handle, [])
    return warnings


def _scan_off_root_handle(repo_root: Path, handle: str) -> _MissionScan:
    """*handle* among the Missions no root-checkout directory carries; none or several fail closed.

    When nothing matches and the branch-only scan did not cover every Mission branch, the Mission is not
    "not found": the run reports, as an error, that it could not look (#8841).
    """
    from specify_cli.context.mission_resolver import AmbiguousHandleError, MissionNotFoundError, iter_kitty_specs_children

    # The resolver already covered the root checkout's directories.
    root_names = frozenset(child.name for child in iter_kitty_specs_children(repo_root))
    off_root, warnings = _off_root_missions(repo_root, root_names)
    matches = [m for m in off_root if _matches_handle(m.meta, handle)]
    if len(matches) > 1:
        raise AmbiguousHandleError(handle, [])
    if not matches:
        if not warnings:
            raise MissionNotFoundError(handle)
        return _MissionScan(missions=[], warnings=_could_not_look(handle, warnings))
    return _MissionScan(
        missions=matches,
        warnings=_warnings_for_match(handle, warnings),
    )


def _root_dir_or_none(repo_root: Path, mission_dir: Path) -> Path | None:
    """*mission_dir* when it is the repository root checkout's own copy, else ``None``."""
    root_specs = (repo_root / KITTY_SPECS_DIR).resolve()
    return mission_dir if mission_dir.resolve().parent == root_specs else None


def _scan_missions(repo_root: Path, mission_filter: str | None) -> _MissionScan:
    """Every Mission a run covers (#7552): the root checkout's, then off-root ones; or the one named."""
    if mission_filter is not None:
        return _scan_scoped(repo_root, mission_filter)
    missions: list[_ScannedMission] = []
    root_names: set[str] = set()
    for mission_dir in _resolve_mission_dirs(repo_root, None):
        root_names.add(mission_dir.name)
        meta = _read_scanned_meta(mission_dir)
        if meta is not None:
            missions.append(_ScannedMission(meta=meta, mission_dir=mission_dir))
    off_root, warnings = _off_root_missions(repo_root, frozenset(root_names))
    return _MissionScan(missions=missions + off_root, warnings=warnings)


def _mission_findings(repo_root: Path, scanned: _ScannedMission, check_staleness: bool) -> list[DoctorFinding]:
    """The per-Mission checks for one scanned Mission."""
    meta = scanned.meta
    coord_findings = _check_coordination_worktree_health(repo_root, meta)
    for f in coord_findings:
        if f.error_code == "COORDINATION_WORKTREE_NEVER_CREATED" and scanned.mission_dir is not None:
            f.extra["meta_path"] = str(scanned.mission_dir / "meta.json")
        if f.error_code in ("COORDINATION_WORKTREE_MISSING", _COORD_HUSK_CODE) and scanned.branch_only:
            f.extra[_BRANCH_ONLY_EXTRA] = True
    findings = [*coord_findings, *_check_lane_sparse_checkout_drift(repo_root, meta)]
    if check_staleness:
        findings.extend(_check_coord_branch_staleness(repo_root, meta))
    return findings


def _collect_coordination_findings(
    repo_root: Path,
    check_staleness: bool = False,
    mission_filter: str | None = None,
) -> list[DoctorFinding]:
    """Run all coordination + git-health checks and return the aggregated findings.

    ``check_staleness`` (FR-008, ``--check-staleness``) additionally folds in
    the Gap-1 coord-branch-vs-``target_branch`` staleness finding for every
    coordinated mission. Off by default so the baseline ``doctor
    coordination`` output stays unchanged.

    ``mission_filter`` (FR-012, ``--mission``) scopes the per-Mission checks
    to the single Mission the handle names; the read-only repo-level checks (git version, tracked-worktrees
    hygiene) always run. Without a filter the scan covers the root checkout's
    Missions plus the Missions only a coordination worktree or a Mission branch
    carries (#7552, FR-005/FR-006). Unresolvable / ambiguous handles raise (see
    :func:`_scan_scoped`).
    """
    scan = _scan_missions(repo_root, mission_filter)
    findings: list[DoctorFinding] = []
    findings.extend(_check_git_version())
    # FR-035 (#1772 Bug 0): repo-level tracked-.worktrees/ hygiene check.
    findings.extend(_check_tracked_worktrees_content(repo_root))
    findings.extend(scan.warnings)
    for scanned in scan.missions:
        findings.extend(_mission_findings(repo_root, scanned, check_staleness))
    return findings


def _coord_branch_remote_skip_reason(repo_root: Path, coord_branch: str, mission_slug: str) -> str | None:
    """Re-verify *coord_branch* against the remote before a destructive flatten.

    Returns ``None`` when the flatten may proceed (the WP01 shared
    :func:`~specify_cli.git.remote_probes.remote_branch_lookup` primitive
    answered ``CLEAN_MISS`` -- a reachable remote genuinely does not have the
    branch -- or ``NO_REMOTE`` -- there is no remote authority to consult, so
    local-only authority is retained). Returns an actionable skip-reason
    string when the flatten must NOT proceed: ``HIT`` (the branch is still
    genuinely present on a remote) or ``ERROR`` (fail-closed -- an
    inconclusive network condition must never be read as "safe to destroy",
    NFR-002). C-001: consumes the ONE shared primitive, never a second
    hand-rolled remote check.
    """
    from specify_cli.git.remote_probes import RemoteLookup, remote_branch_lookup

    outcome = remote_branch_lookup(repo_root, coord_branch)
    if outcome is RemoteLookup.HIT:
        # #5287: the canonical remote-only steps, never a bare `git fetch` (which
        # creates no local branch).
        from mission_runtime import coordination_doctor_command, remote_only_branch, remote_only_steps

        steps = remote_only_steps(remote_only_branch(repo_root, coord_branch), repo_root, coordination_doctor_command(mission_slug))
        return f"{_COORD_BRANCH_REMOTE_HIT_SKIP_LEAD} {steps}"
    if outcome is RemoteLookup.ERROR:
        return _COORD_BRANCH_REMOTE_ERROR_SKIP_HINT
    return None


def _fix_never_created_branches(findings: list[DoctorFinding], repo_root: Path | None = None) -> list[str]:
    """Remove stale ``coordination_branch`` keys from meta.json.

    Targets only ``COORDINATION_WORKTREE_NEVER_CREATED`` findings that carry
    a ``meta_path`` in their ``extra`` dict (populated by
    :func:`_collect_coordination_findings`). After removal, call
    :func:`~specify_cli.migration.backfill_topology.backfill_topology_repo` with
    ``runtime_reading=True`` so topology is re-stamped with its RUNTIME reading
    (never a derived ``single_branch``) from the now-absent key.

    When *repo_root* is given (the real ``--fix`` dispatch path always passes
    it, via :func:`_apply_never_created_fix`), each finding's coordination
    branch is independently re-verified against the remote
    (:func:`_coord_branch_remote_skip_reason`, FR-004 / #4979) BEFORE the
    destructive flatten runs -- a last line of defence behind WP01's fix at
    the CHECK site, so a remote-present branch is never flattened even if a
    ``NEVER_CREATED`` finding is somehow reached. *repo_root* defaults to
    ``None`` so every pre-existing caller that predates this guard keeps its
    original unconditional-flatten behaviour unchanged.

    Returns a list of mission slugs that were modified.
    """
    from specify_cli.mission_metadata import flatten_coordination_metadata, load_meta_or_empty

    fixed: list[str] = []
    for f in findings:
        if f.error_code != "COORDINATION_WORKTREE_NEVER_CREATED":
            continue
        meta_path_str = f.extra.get("meta_path")
        if not meta_path_str:
            continue
        mission_dir = Path(str(meta_path_str)).parent
        meta = load_meta_or_empty(mission_dir)
        coord_branch = meta.get("coordination_branch")
        if not coord_branch:
            continue
        if repo_root is not None:
            skip_reason = _coord_branch_remote_skip_reason(repo_root, str(coord_branch), mission_dir.name)
            if skip_reason is not None:
                console.print(f"[yellow]Skipped:[/yellow] {mission_dir.name}/meta.json -- coordination branch {coord_branch!r} {skip_reason}")
                continue
        # Canonical three-mutation flatten (#3219 / FR-015 / D-PLAN-17), converged
        # onto the ONE shared primitive: clears `coordination_branch`, pops the
        # stale `topology` so the caller re-stamps it (backfill
        # never overwrites an existing topology, and every mission minted
        # post-#2069 stores `topology` at create time -- leaving it would keep
        # the mission routed through coordination, a false-green flatten), and
        # records the flatten via `flattened=True` (#2614 adversarial-squad
        # remediation).
        flatten_coordination_metadata(mission_dir)
        fixed.append(mission_dir.name)
    return fixed


def _apply_never_created_fix(findings: list[DoctorFinding], repo_root: Path) -> None:
    """Flatten missions with a stale ``coordination_branch`` key, then re-backfill topology.

    Passes *repo_root* through to :func:`_fix_never_created_branches` so every
    finding is re-verified against the remote before it is flattened (FR-004).
    """
    fixable = [f for f in findings if f.error_code == "COORDINATION_WORKTREE_NEVER_CREATED"]
    if not fixable:
        return
    fixed_slugs = _fix_never_created_branches(fixable, repo_root)
    for slug in fixed_slugs:
        console.print(f"[green]Flattened:[/green] removed coordination_branch from {slug}/meta.json")
    if fixed_slugs:
        from specify_cli.migration.backfill_topology import backfill_topology_repo

        # runtime_reading (#5100): an unattended --fix must never opt a
        # flattened mission into single_branch; a derived single_branch cell is
        # stamped as lanes, which is how the unstamped mission already ran.
        for slug in fixed_slugs:
            backfill_topology_repo(repo_root, mission_slug=slug, runtime_reading=True)
        console.print("[green]Topology backfilled.[/green] Run `spec-kitty doctor coordination` to verify.")


def _branch_only_skip_warning(mission_slug: str) -> DoctorFinding:
    """#7552: an unscoped ``--fix`` leaves a branch-only Mission's worktree alone, and says how to restore it."""
    return DoctorFinding(
        severity="warning",
        message=(
            f"Mission {mission_slug!r} exists only on its Mission branch; its coordination worktree was not "
            "restored, because `--all-missions` does not bring back worktrees that may have been removed on purpose."
        ),
        next_step=f"Run `spec-kitty doctor coordination --fix --mission {mission_slug}` to restore it.",
        error_code=_BRANCH_ONLY_NOT_RESTORED_CODE,
        extra={"mission_slug": mission_slug, _BRANCH_ONLY_EXTRA: True},
    )


def _branch_only_identity(f: DoctorFinding) -> dict[str, str]:
    """The finding's resolved coordination branch and mid8, for a branch-only Mission only.

    The materializer otherwise re-reads ``meta.json`` from a checkout, and a Mission only
    its branch carries has none there (a silent no-op). An on-disk Mission keeps the
    materializer's own derivation, so its worktree path is the one decision writes use.
    """
    branch, mid8 = f.extra.get("coord_branch"), f.extra.get("mid8")
    if f.extra.get(_BRANCH_ONLY_EXTRA) and isinstance(branch, str) and branch and isinstance(mid8, str) and mid8:
        return {"coordination_branch": branch, "mid8": mid8}
    return {}


def _apply_missing_worktree_fix(findings: list[DoctorFinding], repo_root: Path, *, scoped: bool = False) -> list[DoctorFinding]:
    """#5113 / FR-014: materialize a missing coordination worktree (branch present).

    Error-code-scoped and idempotent. Materializes through the canonical
    coordination-layer helper (never a raw ``git worktree add``), so stale
    registrations and remote-only refusal behave exactly as for a decision
    write.

    #5113: a remote-only branch refusal here must
    NOT relay :class:`CoordinationWorktreeUnmaterialized`'s generic
    ``next_step`` verbatim -- that text itself says "run `doctor coordination
    --fix`", which is exactly the command that just refused, looping the
    operator. Reclassify it here (the same local-head check the finding
    builder already applies) and emit the truthful ordered fetch/branch/fix
    steps via the ONE shared :func:`_coord_worktree_missing_remote_only_steps`
    builder instead.
    """
    from specify_cli.coordination.surface_resolver import (
        CoordinationWorktreeUnmaterialized,
        _coord_branch_is_local_head,
        materialize_coord_surface_for_write,
    )

    warnings: list[DoctorFinding] = []
    for f in findings:
        if f.error_code != "COORDINATION_WORKTREE_MISSING":
            continue
        mission_slug = f.extra.get("mission_slug")
        if not isinstance(mission_slug, str) or not mission_slug:
            # Defensive: a finding without the mission_slug extra (e.g. an older
            # producer) is skipped rather than crashing the whole `--fix` run.
            continue
        extra_branch = f.extra.get("coord_branch")
        if f.extra.get(_BRANCH_ONLY_EXTRA) and not scoped:
            warnings.append(_branch_only_skip_warning(mission_slug))
            continue
        try:
            materialize_coord_surface_for_write(repo_root, mission_slug, **_branch_only_identity(f))
        except CoordinationWorktreeUnmaterialized as exc:
            # #5258: classify on the branch the refusal itself names when the
            # finding carries no ``coord_branch`` extra -- relaying the
            # exception's remote-only text would name ``--fix`` again (the loop
            # #5113 exists to prevent) and omit the ``git branch`` step.
            coord_branch = extra_branch if isinstance(extra_branch, str) and extra_branch else exc.coordination_branch
            if coord_branch and not _coord_branch_is_local_head(repo_root, coord_branch):
                next_step = _coord_worktree_missing_remote_only_steps(
                    repo_root,
                    mission_slug,
                    coord_branch,
                )
                message = (
                    f"Could not materialize the coordination worktree for "
                    f"mission {mission_slug!r}: the coordination branch "
                    f"{coord_branch!r} has no local branch, and this clone holds "
                    f"no remote-tracking ref for it from its owning remote. "
                    f"{next_step}"
                )
            else:
                next_step = exc.next_step
                message = f"Could not materialize the coordination worktree for mission {mission_slug!r}: {exc.next_step}"
            warnings.append(
                DoctorFinding(
                    severity="warning",
                    message=message,
                    next_step=next_step,
                    error_code=f.error_code,
                    extra={"mission_slug": mission_slug},
                )
            )
            continue
        console.print(f"[green]Materialized:[/green] coordination worktree for mission {mission_slug!r}.")
    return warnings


def _apply_coordination_fixes(findings: list[DoctorFinding], repo_root: Path, *, scoped: bool = False) -> list[DoctorFinding]:
    """Run every registered ``--fix`` handler over the collected findings.

    Extracted so adding a fixer keeps the caller (:func:`run_coordination_health`)
    and this dispatch each well under the CC-15 ceiling. Each handler is
    error-code-scoped and idempotent, so the order is irrelevant. Returns any
    ``warning`` findings the fixers raised (e.g. a remote-only branch the missing-worktree fixer refused to
    auto-materialize) so the entrypoint surfaces them in the post-fix output.

    The WP06 Gap-1 fast-forward (:func:`_apply_coord_staleness_fixes`) is
    deliberately NOT dispatched from here: unlike every other fixer above, an
    unsafe per-mission precondition surfaces as its own ``error`` finding
    rather than folding into this function's return, so it runs as its own
    step in :func:`run_coordination_health` — AFTER these idempotent,
    order-irrelevant fixers have already applied.
    """
    _apply_never_created_fix(findings, repo_root)
    warnings = _apply_husk_fix(findings, repo_root, scoped=scoped)
    warnings += _apply_missing_worktree_fix(findings, repo_root, scoped=scoped)
    return warnings


def _husk_preserve_dir(repo_root: Path, husk: Path) -> Path | None:
    """A fresh, clone-local place to keep *husk*: under the git common dir, never tracked (#5764)."""
    from kernel.clock import now_utc_iso

    common = _resolved_git_rev_parse_path(repo_root, "--git-common-dir")
    if common is None:
        return None
    stamp = re.sub(r"[^0-9A-Za-z]", "", now_utc_iso())
    return common / "spec-kitty" / "coordination-husks" / f"{husk.name}-{stamp}"


def _husk_warning(mission_slug: str, message: str, next_step: str) -> DoctorFinding:
    return DoctorFinding(severity="warning", message=message, next_step=next_step, error_code=_COORD_HUSK_CODE, extra={"mission_slug": mission_slug})


def _put_husk_back(husk: Path, keep: Path) -> str | None:
    """Move the kept husk back to *husk*; ``None`` when it is back, else why it stays at *keep*.

    ``os.rename`` only: it moves the directory or fails, never copying and then deleting. A path
    something created at *husk* in the meantime (a refused ``git worktree add``) is never
    replaced.
    """
    if husk.exists():
        return f"{husk} exists again, so the husk was not moved back over it"
    try:
        os.rename(keep, husk)
    except OSError as exc:
        return f"moving it back failed: {exc}"
    return None


def _materialize_in_place_of_husk(repo_root: Path, f: DoctorFinding, mission_slug: str, husk: Path) -> str | None:
    """Materialize the worktree at *husk*'s path; ``None`` on success, else why it did not happen.

    Success is the postcondition, not the absence of an error: the materializer returns quietly
    for some states it cannot fix (a deleted branch), so the path must be a registered
    checkout afterwards.
    """
    from specify_cli.coordination.surface_resolver import CoordinationWorktreeUnmaterialized, materialize_coord_surface_for_write

    try:
        materialize_coord_surface_for_write(repo_root, mission_slug, **_branch_only_identity(f))
    except CoordinationWorktreeUnmaterialized as exc:
        return str(exc.next_step)
    if _is_registered_checkout(repo_root, husk):
        return None
    return f"no registered coordination worktree exists at {husk} afterwards"


def _fix_one_husk(repo_root: Path, f: DoctorFinding, mission_slug: str, husk: Path) -> DoctorFinding | None:
    """Move *husk* aside, materialize the worktree, and put the husk back on any failure (#5764)."""
    keep = _husk_preserve_dir(repo_root, husk)
    if keep is None:
        return _husk_warning(
            mission_slug, f"Could not locate the git common dir to keep the husk at {husk}; nothing was changed.", "Check the repository, then re-run."
        )
    try:
        keep.parent.mkdir(parents=True, exist_ok=True)
        os.rename(husk, keep)
    except OSError as exc:
        return _husk_warning(
            mission_slug, f"Could not move the husk at {husk} aside ({exc}); nothing was changed.", "Check the directory's permissions, then re-run."
        )
    console.print(f"[yellow]Husk moved aside:[/yellow] {husk} is kept at {keep} while the coordination worktree is materialized.")
    failure: str | None = "interrupted"
    try:
        failure = _materialize_in_place_of_husk(repo_root, f, mission_slug, husk)
    finally:
        if failure is not None:
            not_back = _put_husk_back(husk, keep)
            where = f"the husk was put back at {husk}" if not_back is None else f"the husk stays at {keep} ({not_back})"
            console.print(f"[yellow]Coordination worktree not materialized for mission {mission_slug!r}:[/yellow] {where}.")
    if failure is not None:
        return _husk_warning(mission_slug, f"Could not materialize the coordination worktree for mission {mission_slug!r}: {failure}", failure)
    console.print(f"[green]Materialized:[/green] coordination worktree for mission {mission_slug!r}; the husk is kept at {keep}.")
    return None


def _apply_husk_fix(findings: list[DoctorFinding], repo_root: Path, *, scoped: bool = False) -> list[DoctorFinding]:
    """#5764: move a coordination-worktree husk aside, then re-materialize the worktree from its branch.

    Nothing is deleted: the husk is moved with ``os.rename`` under the git common dir, and its
    kept path is printed before anything else can fail. The worktree must exist and be
    registered afterwards; if it does not, or anything raises (an interrupt included), the
    husk is moved back, and what happened is reported truthfully. A husk whose branch no
    longer exists is left in place, and a branch-only Mission's husk is fixed only under
    ``--mission``, as for ``COORDINATION_WORKTREE_MISSING``.
    """
    warnings: list[DoctorFinding] = []
    for f in findings:
        if f.error_code != _COORD_HUSK_CODE or not f.extra.get("fixable"):
            continue
        mission_slug, husk_value = f.extra.get("mission_slug"), f.extra.get("husk_path")
        if not isinstance(mission_slug, str) or not isinstance(husk_value, str):
            continue
        if f.extra.get(_BRANCH_ONLY_EXTRA) and not scoped:
            warnings.append(_branch_only_skip_warning(mission_slug))
            continue
        husk = Path(husk_value)
        if (husk / ".git").exists():
            continue
        warning = _fix_one_husk(repo_root, f, mission_slug, husk)
        if warning is not None:
            warnings.append(warning)
    return warnings


# ---------------------------------------------------------------------------
# WP06 (FR-009, Gap-1, C-003 MINIMIZED): the ONE `--fix` behaviour for coord-
# branch-vs-target staleness -- a fast-forward, and ONLY when unambiguously
# safe. Never grows into a general "repair arbitrary drifted content" command.
# ---------------------------------------------------------------------------


def _unified_diff(repo_root: Path, ref_a: str, ref_b: str) -> str:
    """Return ``git diff ref_a ref_b`` output, or ``""`` when git is unreadable.

    The refs come from ``meta.json``: ``--end-of-options`` stops one such as
    ``--output=<path>`` being read as an option, and the closing ``--`` stops
    git reading a branch name as a path.
    """
    try:
        result = subprocess.run(
            ["git", "-C", str(repo_root), "diff", "--end-of-options", ref_a, ref_b, "--"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return ""
    return result.stdout


#: Blocked Gap-1 fix: a surfaced ``error`` finding rather than an abort
#: (renata LOW). Shared by every "nothing was mutated" refusal --
#: :func:`_coord_staleness_fix_blocked_finding` (diverged coord branch, or a
#: dirty coord worktree), :func:`_coord_worktree_foreign_repo_finding` (coord
#: worktree does not belong to this repository), and
#: :func:`_coord_staleness_fix_merge_failed_finding` (the ``--ff-only`` merge
#: itself failed). :func:`_coord_worktree_mismatch_fix_blocked_finding` (coord
#: worktree on the wrong branch) also reuses this code, even though its
#: dedicated diff-free message differs from the others.
_COORD_STALE_FIX_BLOCKED_CODE = "COORDINATION_BRANCH_STALE_FIX_BLOCKED"


def _coord_staleness_fix_blocked_finding(
    repo_root: Path,
    coord_branch: str,
    target_branch: str,
    *,
    reason: str,
) -> DoctorFinding:
    """FR-009: an unsafe Gap-1 fast-forward precondition, as a surfaced ``error``.

    Renata LOW (coord-commit-integrity squad): a per-mission unsafe
    precondition (diverged coord branch, or a dirty coord worktree) must not
    raise and abort the entire ``--fix`` run -- doing so let one mission's
    Gap-1 problem block the flatten-cleanup fix for every OTHER mission
    processed in the same run. Returning an ``error`` finding instead keeps
    C-005 warn-first (the caller never attempts the merge -- mutates
    NOTHING) and FR-009's fail-loud-with-diff contract (the diff is embedded
    in the message, exactly as it was previously printed to the console),
    while letting :func:`_apply_coord_staleness_fixes` continue to the next
    mission. ``reason`` shapes the message (e.g. ``"diverged from"`` /
    ``"not cleanly fast-forwardable vs"``); the diff itself is always
    ``coord_branch..target_branch``. The wrong-branch/detached-HEAD case has
    its own dedicated, diff-free finding -- see
    :func:`_coord_worktree_mismatch_fix_blocked_finding`.
    """
    diff_text = _unified_diff(repo_root, coord_branch, target_branch)
    message = f"Refusing to fast-forward: coordination branch {coord_branch!r} is {reason} target branch {target_branch!r} — `--fix` mutates nothing."
    if diff_text:
        message = f"{message}\n{diff_text}"
    return DoctorFinding(
        severity="error",
        message=message,
        next_step=("Inspect the diff above and reconcile manually; `--fix` will not mutate a diverged, dirty, or mismatched coordination worktree."),
        error_code=_COORD_STALE_FIX_BLOCKED_CODE,
    )


def _git_rev_parse_query(cwd: Path, *args: str) -> str:
    """Return stripped stdout of ``git -C cwd rev-parse *args``, or ``""``.

    Distinct from :func:`_rev_parse` (which resolves exactly one ``ref`` to
    a SHA): this passes arbitrary ``rev-parse`` flags (``--git-common-dir``,
    ``--show-toplevel``) used by :func:`_coord_worktree_foreign_repo_finding`.
    """
    try:
        return subprocess.check_output(
            ["git", "-C", str(cwd), "rev-parse", *args],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def _resolved_git_rev_parse_path(cwd: Path, *args: str) -> Path | None:
    """Run :func:`_git_rev_parse_query` and resolve its output against ``cwd``.

    Deliberately does NOT pass ``--path-format=absolute`` -- that flag needs
    git >= 2.31, newer than this module's declared ``_MIN_GIT_VERSION`` (2,
    25). On an older git the flag is echoed back as a literal (unrecognised)
    argument rather than rejected, and ``--git-common-dir``/``--show-toplevel``
    come back relative to ``cwd`` (e.g. ``.git`` in the main checkout) instead
    of absolute -- comparing that against an absolute worktree-side path would
    always mismatch, refusing every legitimate ``--fix``. ``Path(cwd) / out``
    is a no-op when ``out`` is already absolute (git returns an absolute path
    for a linked worktree's common dir), so this single join+resolve handles
    both an old-git relative result and a normal absolute one. Returns
    ``None`` when the underlying git call failed.
    """
    out = _git_rev_parse_query(cwd, *args)
    if not out:
        return None
    return (cwd / out).resolve()


def _coord_worktree_foreign_repo_finding(
    repo_root: Path,
    worktree: Path,
    coord_branch: str,
) -> DoctorFinding | None:
    """FR-009 (#4950 second-opinion follow-up): refuse a coord worktree that
    does not belong to THIS repository.

    Branch-NAME equality alone (:func:`_coord_worktree_head_finding`) passes
    for a foreign clone -- or a plain directory under ``.worktrees/`` that
    ``git -C`` silently walks up from to the main checkout -- that happens
    to have a branch named the same as the coord branch (see the
    postcondition repro this closes: a recorded worktree that is a separate
    ``git clone`` genuinely fast-forwards *inside the clone* while the
    declared branch in ``repo_root`` never moves). Before any mutation,
    additionally require the worktree's git-common-dir to match
    ``repo_root``'s (same repository) AND its toplevel to resolve to the
    worktree path itself (a genuine linked worktree, not a subdirectory git
    walked up from). Both sides are resolved via
    :func:`_resolved_git_rev_parse_path` (no ``--path-format=absolute`` --
    see its docstring) and compared as ``Path`` objects rather than raw
    strings. A kept-as-a-separate-helper check (complexity ceiling).
    """
    repo_common_dir = _resolved_git_rev_parse_path(repo_root, "--git-common-dir")
    wt_common_dir = _resolved_git_rev_parse_path(worktree, "--git-common-dir")
    wt_toplevel = _resolved_git_rev_parse_path(worktree, "--show-toplevel")
    same_repo = repo_common_dir is not None and wt_common_dir == repo_common_dir
    is_worktree_root = wt_toplevel is not None and wt_toplevel == worktree.resolve()
    if same_repo and is_worktree_root:
        return None
    return DoctorFinding(
        severity="error",
        message=(
            f"Refusing to fast-forward coordination branch {coord_branch!r}: "
            f"coordination worktree {worktree} does not belong to this "
            "repository (git-common-dir/toplevel mismatch). `--fix` mutates "
            "nothing."
        ),
        next_step=(f"Inspect the worktree manually; then run `{_WORKSPACE_RECOVERY_CMD}` to restore."),
        error_code=_COORD_STALE_FIX_BLOCKED_CODE,
    )


def _coord_worktree_mismatch_fix_blocked_finding(
    worktree: Path,
    coord_branch: str,
    head_finding: DoctorFinding,
) -> DoctorFinding:
    """FR-009: a dedicated refusal for a coord worktree off the coord branch.

    #4950 second-opinion follow-up: the mismatch path used to feed
    :func:`_coord_staleness_fix_blocked_finding`, whose message embeds a
    ``coord_branch..target_branch`` diff and "inspect the diff above"
    guidance -- both irrelevant here, since the problem is which branch (or
    no branch, if detached) is checked out in the worktree, not branch
    content. Reuses ``head_finding.next_step`` (the workspaces recovery
    command) so the general health-check warning
    (:func:`_coord_worktree_head_finding`) and this fix-blocked error point
    to the same recovery action.
    """
    actual = _coord_worktree_actual_head(worktree).removeprefix("refs/heads/")
    return DoctorFinding(
        severity="error",
        message=(
            f"Refusing to fast-forward coordination branch {coord_branch!r}: "
            f"coordination worktree {worktree} is on {actual!r}, not "
            f"{coord_branch!r}. `--fix` mutates nothing."
        ),
        next_step=head_finding.next_step,
        error_code=_COORD_STALE_FIX_BLOCKED_CODE,
    )


def _coord_staleness_fix_merge_failed_finding(
    coord_branch: str,
    target_branch: str,
    stderr: str,
) -> DoctorFinding:
    """FR-009: a failed ``--ff-only`` merge, as a surfaced ``error`` finding.

    #4950 second-opinion follow-up: every precondition above (divergence,
    dirty worktree, branch mismatch) is checked before the merge runs, so in
    principle the merge itself should never fail -- but ``check=True``
    turning a real-world failure into an uncaught ``CalledProcessError``
    would crash ``run_coordination_health`` (no JSON, no exit code, and
    every OTHER mission's fix in the same run aborted) instead of reporting
    it. A failed ``--ff-only`` mutates nothing, so this reuses
    ``_COORD_STALE_FIX_BLOCKED_CODE`` -- same "nothing was mutated"
    invariant as the other blocked-fix findings.
    """
    message = f"Refusing to fast-forward: coordination branch {coord_branch!r} failed to fast-forward to target branch {target_branch!r} — `--fix` mutates nothing."
    if stderr:
        message = f"{message}\n{stderr.strip()}"
    return DoctorFinding(
        severity="error",
        message=message,
        next_step=("Inspect the coordination worktree and git's error above; `--fix` did not attempt anything further."),
        error_code=_COORD_STALE_FIX_BLOCKED_CODE,
    )


#: Postcondition failure (#4950 second-opinion follow-up): distinct from
#: ``_COORD_STALE_FIX_BLOCKED_CODE``, whose documented meaning is "nothing
#: was mutated." That is FALSE here -- a fast-forward genuinely ran inside
#: the coord worktree; only the declared ref this run reads back from
#: ``repo_root`` failed to reflect it. The original motivating example (the
#: recorded worktree path is a separate repository/clone, so the merge
#: landed there instead of on the branch `--fix` reports against) is now
#: refused earlier, before any mutation, by
#: :func:`_coord_worktree_foreign_repo_finding`'s git-common-dir/toplevel
#: check -- so this postcondition is defence in depth against whatever can
#: still move the declared ref between the merge and this readback (e.g. a
#: concurrent process advancing/deleting the coord branch), not the primary
#: guard against a foreign repository.
_COORD_STALE_FIX_POSTCONDITION_CODE = "COORDINATION_BRANCH_STALE_FIX_POSTCONDITION_FAILED"


def _coord_staleness_fix_postcondition_finding(
    worktree: Path,
    coord_branch: str,
    target_branch: str,
    expected_sha: str,
    actual_sha: str,
) -> DoctorFinding:
    """Return a fail-loud finding when repair did not update the declared ref."""

    actual = actual_sha[:8] if actual_sha else "unreadable"
    return DoctorFinding(
        severity="error",
        message=(
            "Coordination repair failed its postcondition: a fast-forward "
            f"ran in {worktree} but declared branch {coord_branch!r} is at "
            f"{actual}, expected {expected_sha[:8]} to match target "
            f"{target_branch!r}."
        ),
        next_step=("Inspect the recorded coordination worktree and declared branch; `--fix` did not report success."),
        error_code=_COORD_STALE_FIX_POSTCONDITION_CODE,
    )


def _fix_one_mission_coord_staleness(
    repo_root: Path,
    mission_meta: dict[str, object],
) -> DoctorFinding | None:
    """Attempt the Gap-1 fast-forward for a single mission.

    Skips silently (nothing to fix, returns ``None``) when the mission is not
    coordinated, its identity/``target_branch`` is incomplete, either ref is
    unreadable, the SHAs already match, or the coord worktree does not exist
    (the existing ``COORDINATION_WORKTREE_MISSING``/``NEVER_CREATED`` findings
    already cover that case). Otherwise every precondition must hold before
    any mutation: strict-ancestor, the coord worktree genuinely belongs to
    this repository (:func:`_coord_worktree_foreign_repo_finding`), the
    worktree is on the coord branch (:func:`_coord_worktree_head_finding`),
    and the worktree is clean. Only then does the fast-forward run (``git
    merge --ff-only``, itself belt-and-braces safe), followed by a postcondition
    re-read (:func:`_coord_staleness_fix_postcondition_finding`). A refused
    or failed precondition/postcondition returns an ``error`` finding instead
    of raising, mutating nothing -- most route through
    :func:`_coord_staleness_fix_blocked_finding`, but the foreign-repo,
    branch-mismatch, merge-failure, and postcondition guards each return
    their own dedicated finding instead (renata LOW: a single mission's
    unsafe precondition must not abort ``--fix`` for every OTHER mission in
    the same run).
    """
    shas = _coord_vs_target_shas(repo_root, mission_meta)
    if shas is None:
        return None
    coord_branch, target_branch, coord_sha, target_sha = shas
    if coord_sha == target_sha:
        return None  # nothing to fix: already in sync
    if _is_ff_candidate(repo_root, target_sha, coord_sha):
        return None  # coord strictly ahead: only its own coordination commits (#5440)

    if not _is_ff_candidate(repo_root, coord_sha, target_sha):
        return _coord_staleness_fix_blocked_finding(
            repo_root,
            coord_branch,
            target_branch,
            reason="diverged from",
        )

    # `shas` only proves coordination_branch/target_branch/slug/id are all
    # present and non-blank (see _coord_vs_target_shas); re-resolving here is
    # cheap (dict lookups, no I/O) and keeps this function's own inputs
    # explicit rather than threading slug/id back out of the shared helper.
    identity = _coordination_identity(mission_meta)
    if identity is None:
        return None  # unreachable in practice -- defensive, not an assert
    _coord_branch_unused, mission_slug, mission_id = identity

    from specify_cli.coordination import CoordinationWorkspace

    short = _resolve_coord_short(mission_slug, mission_id)
    worktree = CoordinationWorkspace.worktree_path(repo_root, mission_slug, short)
    if not worktree.exists():
        return None  # no coord worktree to fast-forward into; worktree-health check covers this

    foreign_repo_finding = _coord_worktree_foreign_repo_finding(repo_root, worktree, coord_branch)
    if foreign_repo_finding is not None:
        return foreign_repo_finding

    head_finding = _coord_worktree_head_finding(worktree, coord_branch)
    if head_finding is not None:
        return _coord_worktree_mismatch_fix_blocked_finding(worktree, coord_branch, head_finding)

    if _coord_worktree_dirty_finding(worktree) is not None:
        return _coord_staleness_fix_blocked_finding(
            repo_root,
            coord_branch,
            target_branch,
            reason="not cleanly fast-forwardable vs",
        )

    # Merge the SHA the postcondition below checks against (not the branch
    # name) so the move and the check refer to the exact same commit --
    # `target_branch` can advance between resolving `target_sha` above and
    # running this merge (#4950 second-opinion follow-up).
    #
    # `check=False`: a failed `--ff-only` must surface as a finding, not
    # raise `CalledProcessError` out of `run_coordination_health` (which
    # would abort every OTHER mission's fix in the same run, and skip the
    # JSON emission entirely) -- see `_coord_staleness_fix_merge_failed_finding`.
    merge_result = subprocess.run(
        ["git", "-C", str(worktree), "merge", "--ff-only", target_sha],
        check=False,
        capture_output=True,
        text=True,
    )
    if merge_result.returncode != 0:
        return _coord_staleness_fix_merge_failed_finding(
            coord_branch,
            target_branch,
            merge_result.stderr,
        )
    repaired_coord_sha = _rev_parse(repo_root, f"refs/heads/{coord_branch}")
    if repaired_coord_sha != target_sha:
        return _coord_staleness_fix_postcondition_finding(
            worktree,
            coord_branch,
            target_branch,
            target_sha,
            repaired_coord_sha,
        )
    console.print(f"[green]Fast-forwarded:[/green] coordination branch {coord_branch!r} ({coord_sha[:8]} -> {target_sha[:8]}) to match target {target_branch!r}.")
    return None


def _apply_coord_staleness_fixes(repo_root: Path, mission_filter: str | None = None) -> list[DoctorFinding]:
    """FR-009 (Gap-1, C-003 minimized): fast-forward every coordinated mission's
    coord branch to ``target_branch`` -- and ONLY when that is unambiguously safe.

    Iterates every mission under ``kitty-specs/`` (or the single ``mission_filter``
    handle, FR-012) and delegates to :func:`_fix_one_mission_coord_staleness`.
    Stays the ONLY ``--fix`` behaviour for Gap-1 (C-003): it never attempts a
    general repair of arbitrary drifted coordination content. Returns the
    blocked-fix ``error`` findings for any mission whose Gap-1 precondition was
    unsafe (renata LOW) so the caller can fold them into the post-fix findings --
    one such mission no longer aborts fixing every OTHER mission in the same run.
    """
    blocked: list[DoctorFinding] = []
    for scanned in _scan_missions(repo_root, mission_filter).missions:
        finding = _fix_one_mission_coord_staleness(repo_root, scanned.meta)
        if finding is not None:
            blocked.append(finding)
    return blocked


def _emit_coordination_findings(findings: list[DoctorFinding], json_output: bool) -> None:
    """Render coordination findings as JSON or coloured human output."""
    if json_output:
        payload = [
            {
                "severity": f.severity,
                "message": f.message,
                "next_step": f.next_step,
                "error_code": f.error_code,
                "extra": f.extra,
            }
            for f in findings
        ]
        console.print_json(json.dumps(payload, indent=2))
        return
    for f in findings:
        colour = {
            "ok": "green",
            "warning": "yellow",
            "error": "red",
        }.get(f.severity, "white")
        # Messages carry text Core did not write (the custody service, Mission records): never markup.
        console.print(f"[{colour}]{f.severity}[/{colour}]: {escape(f.message)}")
        if f.next_step:
            console.print(f"  → {escape(f.next_step)}")


def _emit_mission_resolver_error(error_code: str, handle: str | None, json_output: bool) -> None:
    """Emit the canonical error with its stable code and mission handle context."""
    label = "Mission not found" if error_code == "MISSION_NOT_FOUND" else "Ambiguous handle"
    message = f"{label}: {handle!r}"
    if json_output:
        payload = _doctor_shared._json_error(error_code, message)
        payload["handle"] = handle
        console.emit_json(payload)
    else:
        console.print(f"[red]Error:[/red] {escape(message)}")


def _refuse_unscoped_fix(fix: bool, mission: str | None, all_missions: bool, json_output: bool) -> None:
    """#7552 (FR-001 / FR-004): refuse before any check runs when the repair scope is missing or ambiguous."""
    if mission is not None and all_missions:
        code, message = _FIX_SCOPE_CONFLICT_CODE, _FIX_SCOPE_CONFLICT_MESSAGE
    elif fix and mission is None and not all_missions:
        code, message = _FIX_SCOPE_REQUIRED_CODE, _FIX_SCOPE_REQUIRED_MESSAGE
    else:
        if all_missions and not fix and not json_output:
            console.print("Note: --all-missions only applies with --fix; reporting read-only.")
        return
    if json_output:
        console.emit_json(_doctor_shared._json_error(code, message))
    else:
        console.print(f"[red]{code}:[/red] {message}")
    raise typer.Exit(1)


def run_coordination_health(
    json_output: bool,
    fix: bool = False,
    check_staleness: bool = False,
    mission: str | None = None,
    all_missions: bool = False,
) -> None:
    """Entry point for ``doctor coordination`` (exit 1 iff any ``error`` finding).

    When *fix* is ``True``, automatically materializes a missing coordination
    worktree for any ``COORDINATION_WORKTREE_MISSING`` finding (branch exists,
    worktree absent — #5113 / FR-014) via :func:`_apply_missing_worktree_fix`,
    which routes through the canonical
    :func:`~specify_cli.coordination.surface_resolver.materialize_coord_surface_for_write`
    materializer (idempotent; refuses with a ``warning`` finding, never a crash,
    when the clone holds neither a local head nor the owning remote's tracking
    ref for the branch, #5936). It also removes stale ``coordination_branch``
    keys from ``meta.json`` for any ``COORDINATION_WORKTREE_NEVER_CREATED``
    findings, re-runs :func:`~specify_cli.migration.backfill_topology.backfill_topology_repo`
    with ``runtime_reading=True`` (never a derived ``single_branch``), then attempts the WP06
    Gap-1 coord-vs-target fast-forward (:func:`_apply_coord_staleness_fixes`)
    for every coordinated mission. A per-mission unsafe precondition -- a
    diverged coord branch, a dirty coord worktree, a coord worktree that does
    not belong to this repository (:func:`_coord_worktree_foreign_repo_finding`),
    or one checked out on the wrong branch
    (:func:`_coord_worktree_mismatch_fix_blocked_finding`) -- surfaces as an
    ``error`` finding rather than raising (renata LOW, coord-commit-integrity
    squad) -- the command still exits 1 overall for that mission, but no
    longer aborts fixing every OTHER mission in the same run. FR-009/C-005
    hold for every one of those *blocked* preconditions: nothing is mutated
    for that mission. The one exception is the postcondition re-read
    (:func:`_coord_staleness_fix_postcondition_finding`): by the time it can
    fire, the fast-forward has already genuinely run in the coord worktree --
    only the declared ref this run reads back from ``repo_root`` failed to
    reflect it -- so that specific ``error`` reports a real (if incomplete)
    mutation, not a refusal.

    ``check_staleness`` (FR-008, ``--check-staleness``) additionally reports
    Gap-1 coord-branch-vs-``target_branch`` staleness findings; it is purely a
    reporting toggle -- the Gap-1 ``--fix`` fast-forward above always runs
    when *fix* is set, independent of this flag.

    ``mission`` (FR-012, ``--mission``) scopes every per-mission check (and the
    ``--fix`` Gap-1 fast-forward) to the single mission the shared resolver maps
    the handle to — the SAME resolver ``doctor mission-state`` uses. An
    unresolvable or ambiguous handle fails closed with exit 1 and a
    mission-state-parity error (no silent fallback).

    ``all_missions`` (#7552): ``--fix`` needs a named scope -- ``mission`` or
    ``all_missions`` -- and refuses (``COORDINATION_FIX_SCOPE_REQUIRED``, exit 1,
    nothing changed) without one; naming both refuses as
    ``COORDINATION_FIX_SCOPE_CONFLICT``. The read-only report needs no scope.
    """
    _refuse_unscoped_fix(fix, mission, all_missions, json_output)
    repo_root = _doctor_shared.resolve_project_root_or_exit(locate_project_root, json_output)

    from specify_cli.context.mission_resolver import (
        AmbiguousHandleError,
        MissionNotFoundError,
    )

    try:
        findings = _collect_coordination_findings(repo_root, check_staleness=check_staleness, mission_filter=mission)

        if fix:
            fix_warnings = _apply_coordination_fixes(findings, repo_root, scoped=mission is not None)
            # FR-009 Gap-1: a per-mission unsafe precondition (diverged / dirty)
            # now returns a blocked-fix `error` finding (renata LOW) instead of
            # raising, so one mission's Gap-1 problem no longer aborts fixing
            # every OTHER mission processed in this run.
            staleness_blocked = _apply_coord_staleness_fixes(repo_root, mission_filter=mission)
            # Re-collect findings after fix so the exit code reflects the new state,
            # then fold in any warnings/blocked-fix findings the fixers raised for
            # issues they could not heal (pruned worktree / unparseable /
            # unresolvable / unsafe Gap-1 precondition) — these must not be
            # silently dropped by the re-collect.
            findings = _collect_coordination_findings(repo_root, check_staleness=check_staleness, mission_filter=mission)
            findings.extend(fix_warnings)
            findings.extend(staleness_blocked)
    except MissionNotFoundError as exc:
        _emit_mission_resolver_error("MISSION_NOT_FOUND", mission, json_output)
        raise typer.Exit(1) from exc
    except AmbiguousHandleError as exc:
        _emit_mission_resolver_error("AMBIGUOUS_HANDLE", mission, json_output)
        raise typer.Exit(1) from exc

    _emit_coordination_findings(findings, json_output)
    raise typer.Exit(1 if any(f.severity == "error" for f in findings) else 0)
