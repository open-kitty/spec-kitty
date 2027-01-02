"""Failure-atomic rollback of a failed create (git refs, coord surface, scaffolds).

Moved from ``mission_creation.py`` (#5634); reshaped by the decision-core and seam
cleanups. ``mission_creation`` re-exports every name defined here. A call to a name
tests patch on ``mission_creation``, or to a function another ``mission_creation*``
module owns, goes through a lazy in-function
``from specify_cli.core import mission_creation as _mc`` import (never at module scope).
"""

from __future__ import annotations

import contextlib
import shlex
import subprocess
from dataclasses import dataclass
from pathlib import Path

from specify_cli.core.constants import KITTY_SPECS_DIR
from specify_cli.core.mission_creation_decisions import (
    CasReset,
    Delete,
    Noop,
    coord_rollback_action,
    coord_rollback_needs_current_tip,
)
from kernel.git import GitCommandError, changed_paths, tracked_paths
from specify_cli.core.git_ops import get_current_branch
from specify_cli.core.mission_creation_errors import ProtectedMintRefusedError
from specify_cli.coordination.coherence import CheckoutRole, ResidueContext
from specify_cli.git.destructive_guard import guarded_branch_delete, guarded_tree_delete, guarded_worktree_prune, guarded_worktree_remove
from specify_cli.git.ref_advance import RefRestoreError, restore_branch_ref
from specify_cli.mission_metadata import load_meta_or_empty


#: Everything inside a tree that THIS create wrote (nothing pre-existed) is disposable.
_CREATE_OWNED = ResidueContext(role=CheckoutRole.TOOL_OWNED)

# WP12 (FR-011 / #3339): coordination branches are the only branch refs a
# mission-create mints, and their names are all ``kitty/mission-<slug>-<mid8>``.
# The glob lets the failure-atomic rollback diff pre- vs post-create refs so it
# deletes exactly the orphan branch an aborted create left behind.
_COORDINATION_BRANCH_GLOB = "kitty/mission-*"


# ---------------------------------------------------------------------------
# Failure-atomic git rollback (WP12 / FR-011 / #3339)
# ---------------------------------------------------------------------------


def _list_coordination_branches(repo_root: Path) -> frozenset[str]:
    """Return the local ``kitty/mission-*`` branch names in ``repo_root``.

    Used to diff the coordination branches present before vs after a
    mission-create so the rollback deletes exactly the ref an aborted create
    minted, never a pre-existing one. A non-git or failing ``git`` invocation
    yields an empty set (nothing to roll back).
    """
    result = subprocess.run(
        [
            "git",
            "-C",
            str(repo_root),
            "branch",
            "--list",
            _COORDINATION_BRANCH_GLOB,
            "--format=%(refname:short)",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        return frozenset()
    return frozenset(line.strip() for line in result.stdout.splitlines() if line.strip())


def _rev_parse_or_none(repo_root: Path, ref: str) -> str | None:
    """Return ``ref``'s commit SHA in ``repo_root``, or ``None`` on any failure."""
    result = subprocess.run(
        ["git", "-C", str(repo_root), "rev-parse", ref],
        capture_output=True,
        text=True,
        check=False,
    )
    return result.stdout.strip() if result.returncode == 0 else None


def _path_is_tracked_by_git(repo_root: Path, path: Path) -> bool:
    """True when git tracks any file under ``path``.

    Ordinary early refusals precede staging. A late refusal can follow the
    first scaffold commit, however, so preserve any indexed content. Refuse
    deletion whenever Git cannot establish that the path is disposable.
    """
    try:
        return bool(tracked_paths(repo_root, pathspecs=(str(path),)))
    except GitCommandError:
        # Refuse deletion whenever Git cannot establish that the path is disposable.
        return True


def _failure_is_disposable_create_refusal(exc: BaseException) -> bool:
    """Recognize commit preconditions whose recovery permits another create.

    Protection, checkout mismatch, and missing destination normally fail at
    preflight. Repeat checks at commit time can still refuse, so their new,
    untracked scaffold goes. Other failures are judged by what the rollback
    leaves (:func:`_scaffold_is_orphaned`). Both scaffold and origin commits wrap
    exceptions; inspect their causes rather than only the surface type.

    A protected-mint refusal (:class:`ProtectedMintRefusedError`, #5704) is
    disposable too: it fires after the scaffold write and before any commit,
    and its remedy (commit the stray work, give the target a commit, remove
    the stale branch) is a retry that an orphan scaffold would block.
    """
    from specify_cli.git.commit_helpers import (
        ProtectedBranchRefused,
        SafeCommitDestinationNotFound,
        SafeCommitHeadMismatch,
    )

    return _failure_chain_has(exc, (ProtectedBranchRefused, SafeCommitHeadMismatch, SafeCommitDestinationNotFound, ProtectedMintRefusedError))


def _failure_chain_has(exc: BaseException, types: tuple[type[BaseException], ...]) -> bool:
    """True when ``exc`` or any exception in its cause/context chain is one of ``types``."""
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        if isinstance(current, types):
            return True
        seen.add(id(current))
        current = current.__cause__ or current.__context__
    return False


#: The ``meta.json`` keys that name a branch the Mission cannot be resumed without.
_SCAFFOLD_BRANCH_KEYS = ("mission_branch", "coordination_branch", "target_branch")


def _branch_is_gone(cwd: Path, branch: str) -> bool:
    """True only when git answers that ``refs/heads/<branch>`` does not resolve."""
    result = subprocess.run(
        ["git", "-C", str(cwd), "show-ref", "--verify", "--quiet", f"refs/heads/{branch}"],
        capture_output=True,
        text=True,
        check=False,
    )
    return result.returncode == 1


def _scaffold_is_orphaned(scaffold_dir: Path) -> bool:
    """True when no later run can resume this scaffold (#8646, #7830).

    It has no ``meta.json``, or its ``meta.json`` names a branch that no longer
    exists. An unreadable ``meta.json`` proves neither, so the scaffold stays.
    """
    if not (scaffold_dir / "meta.json").exists():
        return True
    meta = load_meta_or_empty(scaffold_dir)
    return any(isinstance(branch, str) and branch and _branch_is_gone(scaffold_dir, branch) for branch in (meta.get(key) for key in _SCAFFOLD_BRANCH_KEYS))


def _remove_failed_create_scaffold(scaffold_dir: Path | None, *, disposable: bool = False) -> None:
    """Remove the scaffold a failed create made, if nothing can use it.

    Call it after ALL rollback, the CLI's ``--start-branch`` restore included:
    what the rollback left decides, both which branches it deleted and whether
    git still tracks the folder. A failure after the scaffold commit leaves it
    untracked again once that commit is taken back. ``disposable`` marks a
    failure whose untracked scaffold goes regardless: such a refusal, or no ledger. ``scaffold_dir`` is the
    journal's: new in this create. The guard still refuses a path outside a git
    checkout. Best-effort: it never masks the original failure.
    """
    if scaffold_dir is None:
        return
    with contextlib.suppress(Exception):
        if not scaffold_dir.is_dir() or _path_is_tracked_by_git(scaffold_dir, scaffold_dir):
            return
        if disposable or _scaffold_is_orphaned(scaffold_dir):
            guarded_tree_delete(scaffold_dir, context=_CREATE_OWNED)


@dataclass(frozen=True, slots=True)
class _CoordCreateRollbackContext:
    """Snapshot T032/FR-002a needs to undo a coordination surface a failed create produced.

    ``mission_slug_formatted`` and ``mid8`` are minted inside
    ``_create_mission_core_impl`` (brownfield scout, "Rollback (top risk)"),
    so the outer ``create_mission_core`` wrapper cannot name the coordination
    worktree any other way. The impl records this in the
    :class:`CreateRollbackJournal` the outer function passes in, as soon as the
    coordination branch name is known (right after ``_build_create_meta``
    returns) -- before the seed or the creation-events commit can fail.
    """

    #: The REPOSITORY root -- the coordination worktree always lives under it
    #: (``<repo_root>/.worktrees/...``), never under an owned checkout, so
    #: this is carried explicitly rather than reusing the caller's rollback
    #: root (which is the owned checkout for an owned create).
    repo_root: Path
    mission_slug_formatted: str
    mid8: str
    coordination_branch: str
    #: ``True`` when THIS create minted (or force-recreated) the branch --
    #: safe to delete on rollback. ``False`` means a pre-existing branch was
    #: silently reused (idempotent re-run); rollback must CAS-reset it to
    #: ``pre_seed_coord_tip`` instead of deleting another create's branch.
    coordination_branch_created: bool
    #: The tip of a branch THIS create minted, read right after it was cut and
    #: before any seed commit: the creation base the destructive guard needs to
    #: tell "no commits of its own" from "work that exists nowhere else" (FR-009).
    #: ``None`` when the branch was reused or its tip could not be read.
    creation_base: str | None = None
    #: The branch's tip immediately after ``ensure_coordination_branch``
    #: returned, before this create's own seed/creation-events commit could
    #: move it. ``None`` when the branch did not exist yet (always true when
    #: ``coordination_branch_created`` is ``True``).
    pre_seed_coord_tip: str | None = None


@dataclass(slots=True)
class CreateRollbackJournal:
    """What a create produced that its failure-atomic wrapper must undo.

    ``create_mission_core`` makes one journal per create and passes it to
    ``_create_mission_core_impl``, which records into it as effects happen; the
    wrapper's ``except`` path reads it. Replaces the one-element list holder.
    """

    #: The coordination surface this create materialized, or ``None``.
    coord: _CoordCreateRollbackContext | None = None
    #: The scaffold directory this create made and may remove, or ``None``.
    scaffold_dir: Path | None = None
    #: The files this create itself writes there.
    own_paths: tuple[Path, ...] = ()
    #: Whether the Mission's ledger was started; a scaffold without one cannot be resumed.
    ledger_started: bool = False
    #: Whether this create works in a worktree of its own (#7909). It touches nothing else, so its
    #: undo touches nothing else: what changed in the user's checkout or on other branches
    #: meanwhile is someone else's.
    in_own_worktree: bool = False

    def record_scaffold(self, scaffold_dir: Path, own_paths: tuple[Path, ...]) -> None:
        """Record the scaffold before it is written; a directory already there is not this create's."""
        if not scaffold_dir.exists():
            self.scaffold_dir = scaffold_dir
            self.own_paths = own_paths

    def release_scaffold_holding_others_files(self) -> None:
        """Give up the scaffold if git holds a file in it that this create did not write.

        Call it BEFORE any rollback: restoring the index forgets that someone
        (a hook, another actor) staged or committed the file. A failed probe
        gives the scaffold up too.
        """
        scaffold_dir = self.scaffold_dir
        if scaffold_dir is None or not scaffold_dir.is_dir():
            return
        own = {path.relative_to(scaffold_dir).as_posix() for path in self.own_paths}
        try:
            held = tracked_paths(scaffold_dir)
        except (GitCommandError, OSError):
            self.scaffold_dir = None
            return
        if any(path.as_posix().split(f"{scaffold_dir.name}/", 1)[-1] not in own for path in held):
            self.scaffold_dir = None

    def record_coord(self, ctx: _CoordCreateRollbackContext) -> None:
        """Record the coordination surface; the first record wins, as the list holder's ``[0]`` did."""
        if self.coord is None:
            self.coord = ctx


def _base_covering_own_seed(repo_root: Path, branch: str, creation_base: str | None, mission_dir_name: str | None) -> str | None:
    """The creation base advanced over this create's OWN seed commits.

    Rollback runs only inside the create that minted ``branch``, and the commits
    that create adds (the coordination seed, the creation events) touch nothing
    but the Mission's own ``kitty-specs/<name>/`` directory. When every change
    between ``creation_base`` and the branch tip is inside that directory the
    tip is returned, so the guard sees no foreign commit; any change elsewhere
    leaves ``creation_base`` and the guard refuses (FR-009).
    """
    if creation_base is None or mission_dir_name is None:
        return creation_base
    tip = _rev_parse_or_none(repo_root, branch)
    if tip is None:
        return creation_base
    try:
        changed = changed_paths(repo_root, creation_base, tip)
    except GitCommandError:
        return creation_base
    own_prefix = f"{KITTY_SPECS_DIR}/{mission_dir_name}/"
    paths = [path.as_posix() for path in changed]
    return tip if all(path.startswith(own_prefix) for path in paths) else creation_base


def _delete_created_branch(repo_root: Path, branch: str, creation_base: str | None) -> None:
    """Best-effort ``branch -D`` of a branch this create minted, refused while it holds commits that exist nowhere else.

    A branch with no commit beyond ``creation_base`` is deleted as before. One
    that gained commits (FR-009), or whose deletion git refuses, is left in
    place: rollback never raises and never discards work it cannot account for.
    """
    with contextlib.suppress(Exception):
        guarded_branch_delete(repo_root, branch, creation_base=creation_base)


def _remove_created_worktree(ctx: _CoordCreateRollbackContext) -> None:
    """Remove the worktree of a branch THIS create minted: no one else could have written to it.

    The context says so outright. Judging the worktree by the Mission's own record, as the shared
    teardown does, fails when the create stopped before its ledger existed (#7909).
    """
    from specify_cli.coordination.workspace import CoordinationWorkspace

    path = CoordinationWorkspace.worktree_path(ctx.repo_root, ctx.mission_slug_formatted, ctx.mid8)
    if path.exists():
        with contextlib.suppress(Exception):
            guarded_worktree_remove(path, retain=False, context=_CREATE_OWNED)


def _tear_down_reused_worktree(ctx: _CoordCreateRollbackContext) -> None:
    """Tear down the worktree of a branch that existed before this create, which may hold earlier work.

    Judged as a coordination worktree, where only spec-kitty's own bookkeeping is disposable (#5965);
    on refusal the Mission directory stays and the teardown refuses too.
    """
    from specify_cli.coordination.teardown import teardown_coordination_topology
    from specify_cli.missions._read_path_resolver import coord_feature_dir

    repo_root, slug = ctx.repo_root, ctx.mission_slug_formatted
    coord_mission_dir = coord_feature_dir(repo_root, slug, ctx.mid8)
    if coord_mission_dir.exists():
        with contextlib.suppress(Exception):
            guarded_tree_delete(coord_mission_dir, context=ResidueContext.for_mission(repo_root, slug, CheckoutRole.COORDINATION))
    with contextlib.suppress(Exception):
        # The single shared teardown seam; a half-created mission has no retrospective to persist,
        # and the surface being discarded is this create's own, so the ledger guard is skipped.
        teardown_coordination_topology(repo_root, slug, ctx.mid8, persist=False, check_ledger=False)


def _rollback_coordination_surface(ctx: _CoordCreateRollbackContext) -> None:
    """Best-effort: undo the coordination worktree/branch a failed create produced (T032/US1.5).

    Never raises — a failure here must not mask the original creation
    failure. The worktree is torn down BEFORE the branch is touched, because
    git refuses to delete (or reset, while checked out) a branch that is
    checked out in a worktree.

    Every byte this create wrote there (the Mission's files, the seed, the
    creation-events commit) is its own to discard (D6), not a destructive-guard
    bypass: the untracked content an interrupted create leaves behind would
    otherwise orphan the worktree forever.
    """
    repo_root = ctx.repo_root
    if ctx.coordination_branch_created:
        _remove_created_worktree(ctx)
    else:
        _tear_down_reused_worktree(ctx)
    with contextlib.suppress(Exception):
        guarded_worktree_prune(repo_root)
    current_tip = None
    if coord_rollback_needs_current_tip(created=ctx.coordination_branch_created, pre_seed_tip=ctx.pre_seed_coord_tip):
        current_tip = _rev_parse_or_none(repo_root, ctx.coordination_branch)
    action = coord_rollback_action(
        created=ctx.coordination_branch_created,
        pre_seed_tip=ctx.pre_seed_coord_tip,
        current_tip=current_tip,
    )
    match action:
        case Delete():
            base = _base_covering_own_seed(repo_root, ctx.coordination_branch, ctx.creation_base, ctx.mission_slug_formatted)
            _delete_created_branch(repo_root, ctx.coordination_branch, base)
        case CasReset(expected=expected, to=to):
            # A pre-existing coordination branch this create reused is CAS-reset
            # to its own pre-create tip, never deleted (it may belong to another
            # mission's history, e.g. a prior ``force_recreate`` run).
            with contextlib.suppress(RefRestoreError):
                restore_branch_ref(repo_root, ctx.coordination_branch, to, expected_current_sha=expected)
        case Noop():
            return


def _restore_git_state_after_failed_create(
    repo_root: Path,
    *,
    original_branch: str | None,
    original_commit: str | None,
    original_index_tree: str | None,
    pre_existing_coordination_branches: frozenset[str],
    coord_rollback: _CoordCreateRollbackContext | None = None,
) -> None:
    """Best-effort rollback of a failed mission-create's git side-effects.

    Restores the operator's original checkout and deletes any coordination
    branch this create-run minted (FR-011, #3339), so a failed create leaves
    the operator on their original branch with no orphan branch.
    ``coord_rollback`` (T032/FR-002a), when supplied, additionally tears down
    the coordination worktree this create materialized before any branch is
    touched — see :func:`_rollback_coordination_surface`.

    Rollback is best-effort and never raises — it must not mask the original
    creation failure. The checkout is restored *before* any branch delete
    because git refuses to delete a branch that is currently checked out.

    Not for a create in a worktree of its own: see :func:`undo_own_worktree_create`.

    Single-writer assumption: mission-create is an operator action, so the
    coordination-branch diff (present now minus present before) identifies
    exactly the ref this call minted.
    """

    # 1. Restore the operator's checkout first (a checked-out branch cannot be
    #    deleted).
    if original_branch is not None:
        current = get_current_branch(repo_root)
        if current is not None and current != original_branch:
            subprocess.run(
                ["git", "-C", str(repo_root), "checkout", original_branch],
                capture_output=True,
                text=True,
                check=False,
            )
        if original_commit is not None:
            current_tip_result = subprocess.run(
                ["git", "-C", str(repo_root), "rev-parse", "HEAD"],
                capture_output=True,
                text=True,
                check=False,
            )
            current_tip = current_tip_result.stdout.strip() if current_tip_result.returncode == 0 else None
            if current_tip and current_tip != original_commit:
                # A late failure can occur after the metadata commit. Restore
                # only this branch ref with compare-and-swap, leaving the worktree
                # files; :func:`_remove_failed_create_scaffold` judges them next.
                with contextlib.suppress(RefRestoreError):
                    restore_branch_ref(
                        repo_root,
                        original_branch,
                        original_commit,
                        expected_current_sha=current_tip,
                    )
            if original_index_tree is not None:
                # Restore the exact pre-invocation index, including unrelated
                # staged user changes, without touching worktree files.
                subprocess.run(
                    ["git", "-C", str(repo_root), "read-tree", original_index_tree],
                    capture_output=True,
                    text=True,
                    check=False,
                )
    # 1.5. Undo the coordination worktree (and, for a branch THIS create
    #      minted, the branch too) before the generic branch-diff sweep below
    #      -- git refuses to delete a branch still checked out in a worktree.
    if coord_rollback is not None:
        _rollback_coordination_surface(coord_rollback)
    # 2. Delete only the coordination branches that appeared during this create.
    orphaned = _list_coordination_branches(repo_root) - pre_existing_coordination_branches
    known_base = {coord_rollback.coordination_branch: coord_rollback.creation_base} if coord_rollback is not None else {}
    for branch in sorted(orphaned):
        _delete_created_branch(repo_root, branch, known_base.get(branch))


def undo_own_worktree_create(journal: CreateRollbackJournal, failure: BaseException) -> None:
    """Undo a failed create that worked in a worktree of its own (#7909): that worktree and its branch, nothing else.

    Another create, or the user, may have been at work meanwhile, so neither the user's checkout
    nor a branch this create did not make is looked at. A branch that holds more than this
    create wrote (a commit hook's file) is kept, and *failure* then names it.
    """
    from specify_cli.coordination.workspace import CoordinationWorkspace

    if journal.coord is None:
        return
    _rollback_coordination_surface(journal.coord)
    repo_root, branch = journal.coord.repo_root, journal.coord.coordination_branch
    if _rev_parse_or_none(repo_root, f"refs/heads/{branch}") is None:
        return
    worktree = CoordinationWorkspace.worktree_path(repo_root, journal.coord.mission_slug_formatted, journal.coord.mid8)
    if worktree.exists():
        kept = (
            f"The worktree {worktree} and its branch {branch} were kept, because git could not remove the worktree. "
            f"Remove them with `git worktree remove --force --force {shlex.quote(str(worktree))}` and then `git branch -D {branch}` when you do not need them."
        )
    else:
        kept = f"The branch {branch} was kept, because it holds a file this command did not write. Delete it with `git branch -D {branch}` when you do not need it."
    failure.args = (f"{failure}\n{kept}",) if failure.args else (kept,)
