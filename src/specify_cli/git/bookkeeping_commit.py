"""The single sanctioned protected-flow bookkeeping-commit surface (#2280 / PR #2281).

Two flows land a post-completion bookkeeping commit on a (possibly protected)
branch:

* the **merge executor** (``merge/executor.py``) — the done-transition
  bookkeeping that persists status events before worktree teardown (INV-5); and
* the **retrospective terminus** (``post_merge/retrospective_terminus.py``) —
  which commits the auto-captured ``retrospective.yaml`` + its event-log append
  and runs from BOTH the ``spec-kitty consolidate`` path AND the ``mission close``
  path.

Both go through :func:`commit_merge_bookkeeping` (PRIMARY partition), so there is
a SINGLE ``GuardCapability.MERGE_BOOKKEEPING`` protected-flow commit surface, not
a second guard-capability call site outside this module (the #1850 guard-bypass
class the architectural ratchet in
``tests/architectural/test_guard_capability_call_sites.py`` defends against).

The seam is a thin, policy-free wrapper: it performs the guarded commit and
returns / raises exactly as :func:`safe_commit` does. Each caller keeps its own
failure policy — the merge executor restores snapshots and RE-RAISES (a
bookkeeping failure aborts the merge), while the retrospective terminus is
fail-open (it warns and never aborts merge/close).
"""

from __future__ import annotations

from pathlib import Path

from mission_runtime import (
    CommitTarget,
    MissionArtifactKind,
    resolve_write_target_or_degrade,
)

from specify_cli.core.commit_guard import GuardCapability
from specify_cli.git.commit_helpers import CommitResult, preflight_commit, safe_commit

# The DEFAULT partition selector: the PRIMARY done-transitions bookkeeping the
# merge executor and retrospective terminus land (status/meta/baseline
# artifacts, the captured retrospective) all resolve the PRIMARY ``target_branch``
# ref via :func:`resolve_placement_only` for every topology, because
# ``PRIMARY_METADATA`` is a primary-partition kind.
_BOOKKEEPING_COMMIT_KIND = MissionArtifactKind.PRIMARY_METADATA


def commit_merge_bookkeeping(
    *,
    repo_root: Path,
    worktree_root: Path,
    mission_slug: str,
    message: str,
    paths: tuple[Path, ...],
    branch: str | None = None,
    destination_ref_override: str | None = None,
) -> CommitResult:
    """Commit ``paths`` as an authorized merge-bookkeeping flow.

    The destination ref is resolved through the placement port
    (:func:`mission_runtime.resolve_placement_only`) for ``mission_slug`` —
    NOT an ambient caller-supplied branch string or the checkout's current
    HEAD (coord-write-placement-closure-01KYCF83 WP03 / FR-003: this closes
    the CWD-dependent ``get_current_branch`` fallback the retrospective
    terminus used to compute its destination with).

    Args:
        repo_root: Path to the primary git repository.
        worktree_root: Path to the worktree the commit lands in (may equal
            ``repo_root``).
        mission_slug: The mission slug the bookkeeping commit belongs to —
            resolves the destination via the placement port.
        message: The commit message.
        paths: The exact file paths to stage and commit.
        branch: Optional degrade-path destination used ONLY when the
            placement port cannot resolve ``mission_slug`` (no ``meta.json``
            yet, or an ad-hoc fixture outside a resolvable mission) —
            mirrors the established degrade-path idiom in
            ``coordination.status_transition._resolve_write_target``. When
            omitted and resolution fails, the resolution error propagates.
        destination_ref_override: The RESOLVED merge target, threaded by the
            merge executor (terminus-merge-integrity C-1 / #4985/#4991).
            The placement port resolves ``PRIMARY_METADATA`` from the mission's
            ``meta.json`` ``target_branch``, which is STALE for a merge whose
            resolved target differs (an explicit ``--target develop`` /
            persisted ``ConsolidationState.target_branch`` beating meta's ``main``). On a
            non-default-target merge the post-merge checkout HEAD is on the
            resolved target, so the meta-resolved destination triggers
            ``SafeCommitHeadMismatch`` and aborts the housekeeping commit before
            the work durably lands. When supplied, this AUTHORITATIVE resolved
            target is used as the ``destination_ref`` directly, bypassing the
            stale-meta placement resolution; the safe-commit HEAD-match guard
            still runs (and now matches). For a default-target merge it equals the
            meta target, so behavior is byte-identical. ``None`` (the retrospective
            terminus, ``mission close``) preserves placement-port resolution.

    Returns:
        The :class:`CommitResult` from :func:`safe_commit`.

    Raises:
        Whatever :func:`safe_commit` raises — callers own their fail-open /
        fail-closed policy. Also propagates the placement resolution error
        when ``mission_slug`` cannot be resolved and no ``branch`` degrade
        path was supplied.
    """
    if destination_ref_override is not None:
        target = CommitTarget(ref=destination_ref_override)
    else:
        target = _resolve_bookkeeping_commit_target(repo_root, mission_slug, branch)
    return safe_commit(
        repo_root=repo_root,
        worktree_root=worktree_root,
        target=target,
        message=message,
        paths=paths,
        capability=GuardCapability.MERGE_BOOKKEEPING,
    )


def preflight_merge_bookkeeping(
    *,
    repo_root: Path,
    worktree_root: Path,
    mission_slug: str,
    message: str,
    paths: tuple[Path, ...],
    branch: str | None = None,
) -> None:
    """Validate a :func:`commit_merge_bookkeeping` call without mutating anything.

    Resolves the destination exactly as :func:`commit_merge_bookkeeping` does (the
    placement port for ``PRIMARY_METADATA``, ``branch`` only as the degrade path) and
    runs :func:`preflight_commit` with the same ``MERGE_BOOKKEEPING`` capability, so a
    caller can refuse BEFORE its first mutation when the later commit would be refused
    (``spec-kitty archive reclaim``, #4041). Raises whatever the placement resolution or
    :func:`preflight_commit` raises.
    """
    target = _resolve_bookkeeping_commit_target(repo_root, mission_slug, branch)
    preflight_commit(
        repo_root=repo_root,
        worktree_root=worktree_root,
        target=target,
        message=message,
        paths=paths,
        capability=GuardCapability.MERGE_BOOKKEEPING,
    )


def _resolve_bookkeeping_commit_target(repo_root: Path, mission_slug: str, branch: str | None) -> CommitTarget:
    """Resolve this surface's commit target via the placement port (FR-003).

    Resolution is attempted first regardless of ``branch`` — a resolvable
    mission (``meta.json`` present) returns the placement-port target even
    when ``branch`` is ``None`` (e.g. the retrospective terminus, which never
    supplies a degrade-path ``branch``). ``branch`` is consulted only as a
    degrade path once resolution has genuinely failed: when supplied, it is
    the ``CommitTarget``; when ``None``, the shared helper raises
    ``ActionContextError`` (fail-closed — never silently degrades to a null
    ref).
    """
    return resolve_write_target_or_degrade(repo_root, mission_slug, kind=_BOOKKEEPING_COMMIT_KIND, degrade_ref=branch)
