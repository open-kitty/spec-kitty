"""The worktree that holds this repository's ledgers: where it is, and how it is made.

The Events services require ``--storage-dir`` and recommend a worktree nobody switches (spec-kitty-events
``contracts/service-launch/LAUNCHER.md``, "The storage folder in git"). Core keeps one per repository:

* the worktree is ``<git common dir>/spec-kitty-ledgers``, so no branch switch, reset, stash or ``git clean``
  in a checkout anyone works in can reach it, and every checkout of the repository names the same one;
* its branch, :data:`LEDGER_BRANCH`, holds only ``kitty-events/``, the services' storage directory, and a
  ``.gitattributes`` that keeps git from rewriting line endings in it.

:func:`ensure_ledger_worktree` makes it before a service is started. A repository that already has the branch,
locally or as a remote-tracking ref, gets a checkout of that history. Otherwise the branch starts at one root
commit whose id is the same in every clone, so two clones never have unrelated ledger histories. A branch
that still holds nothing else moves to the remote's history once this clone has it.

What Core commits there is :mod:`specify_cli.services.ledger_custody`. The rows, their order and their
folding are the Events services' alone.
"""

from __future__ import annotations

import os
import tempfile
from collections.abc import Mapping
from contextlib import AbstractContextManager
from pathlib import Path

from kernel.atomic import atomic_write
from kernel.git import commit_tree
from kernel.git.remote import resolve_remote, tracking_ref
from kernel.git.runner import GitCommandError, GitResult, run_git
from kernel.git_anchor import GIT_REDIRECT_ENV
from kernel.locks import LockAcquireTimeout, anchored_lock_path, machine_file_lock
from specify_cli.git.ref_advance import RefAdvanceError, advance_branch_ref
from specify_cli.git.worktree_listing import worktree_entries
from specify_cli.services.errors import ServiceRefusal, ServiceRefusalCode, remedy_for
from specify_cli.services.launch_protocol import STORAGE_DIRECTORY

__all__ = ["LEDGER_BRANCH", "LEDGER_WORKTREE", "commit_exists", "ensure_ledger_worktree", "ledger_git", "ledger_git_env", "ledger_git_text", "ledger_lock"]

#: The branch that holds the ledgers and nothing else.
LEDGER_BRANCH = "kitty/ledgers"
#: The worktree's directory name, under the git common dir.
LEDGER_WORKTREE = "spec-kitty-ledgers"

_LOCK_TIMEOUT_S = 10.0
_ATTRIBUTES = b"kitty-events/** -text\n"
_ROOT_MESSAGE = "Start the ledger branch"
_ROOT_IDENTITY = {"NAME": "spec-kitty", "EMAIL": "spec-kitty@localhost", "DATE": "@0 +0000"}
#: A sparse checkout is a choice about the source tree. Applied here it would hide ledgers from the services.
_NOT_SPARSE = ("-c", "core.sparseCheckout=false")


def ledger_git_env(**extra: str) -> dict[str, str]:
    """The environment for git on the ledgers: without the variables a hook that runs Core inherits, which name another index or checkout."""
    return {name: value for name, value in os.environ.items() if name not in GIT_REDIRECT_ENV} | extra


def ledger_git(cwd: Path, *args: str, env: Mapping[str, str] | None = None, timeout: float | None = None, check: bool = True) -> GitResult:
    """Run ``git <args>`` in *cwd* for the ledgers: no inherited repository, and no sparse checkout."""
    return run_git(cwd, *_NOT_SPARSE, *args, env=ledger_git_env() if env is None else env, timeout=timeout, check=check)


def ledger_git_text(cwd: Path, *args: str, env: Mapping[str, str] | None = None) -> str:
    """The stripped output of :func:`ledger_git`."""
    return ledger_git(cwd, *args, env=env).stdout.decode("utf-8", "replace").strip()


def commit_exists(cwd: Path, name: str) -> bool:
    """Whether *name* is a commit this clone has."""
    return ledger_git(cwd, "rev-parse", "--verify", "--quiet", f"{name}^{{commit}}", check=False).returncode == 0


def _root_commit(root: Path) -> str:
    """The branch's first commit: fixed content, identity and date, so every clone makes the same one."""
    with tempfile.TemporaryDirectory(prefix="spec-kitty-ledgers-") as scratch:
        attributes = Path(scratch) / "attributes"
        attributes.write_bytes(_ATTRIBUTES)
        blob = ledger_git_text(root, "hash-object", "-w", "--no-filters", str(attributes))
        index = ledger_git_env(GIT_INDEX_FILE=str(Path(scratch) / "index"))
        ledger_git(root, "update-index", "--add", "--cacheinfo", f"100644,{blob},.gitattributes", env=index)
        tree = ledger_git_text(root, "write-tree", env=index)
    identity = {f"GIT_{role}_{field}": value for role in ("AUTHOR", "COMMITTER") for field, value in _ROOT_IDENTITY.items()}
    commit: str = commit_tree(root, tree, [], message=_ROOT_MESSAGE, env=ledger_git_env(**identity))
    return commit


def _start_point(root: Path) -> str:
    """Where a missing ledger branch starts: the remote's history when this clone has it, else the shared root commit."""
    remote = resolve_remote(root, LEDGER_BRANCH)
    if remote is not None and commit_exists(root, tracking_ref(remote, LEDGER_BRANCH)):
        return tracking_ref(remote, LEDGER_BRANCH)
    return _root_commit(root)


def _add(root: Path, worktree: Path) -> None:
    # -f only replaces git's record of a worktree at this very path whose directory is gone.
    registered = {entry.path.resolve() for entry in worktree_entries(root, env=ledger_git_env())}
    again = ("-f",) if worktree.resolve() in registered else ()
    if commit_exists(root, f"refs/heads/{LEDGER_BRANCH}"):
        ledger_git(root, "worktree", "add", "-q", *again, str(worktree), LEDGER_BRANCH)
        return
    ledger_git(root, "worktree", "add", "-q", *again, "--no-track", "-b", LEDGER_BRANCH, str(worktree), _start_point(root))


def _record_of(worktree: Path) -> Path:
    """Git's own directory for the worktree, as its ``.git`` file names it."""
    pointer = (worktree / ".git").read_text(encoding="utf-8")
    return worktree / pointer.removeprefix("gitdir:").strip()


def _is_complete(worktree: Path) -> bool:
    """Whether the worktree is checked out: git writes its index last, after every ledger is on disk."""
    return (_record_of(worktree) / "index").exists()


def _follow_a_move(root: Path, worktree: Path, git_common_dir: Path) -> None:
    """Point the worktree at this repository again after the repository was moved, renamed or copied.

    Git names a worktree by absolute path, both ways. In a copy the old path is still there, so git run in the
    copy's worktree would work on the original's index and branch.
    """
    record = git_common_dir / "worktrees" / _record_of(worktree).name
    if _record_of(worktree).resolve() == record.resolve():
        return
    if not record.is_dir():
        raise ServiceRefusal(
            ServiceRefusalCode.LEDGER_WORKTREE_UNAVAILABLE,
            f"git no longer knows the ledger worktree {worktree}: the repository was moved, and `git worktree prune` ran since",
            remedy_for(ServiceRefusalCode.LEDGER_WORKTREE_UNAVAILABLE, variant="forgotten", worktree=worktree, storage=worktree / STORAGE_DIRECTORY),
        )
    atomic_write(worktree / ".git", f"gitdir: {record}\n")
    ledger_git(root, "worktree", "repair", str(worktree))


class _NoLedgerYet:
    """What a ledger worktree without any ledger may lose: the ignore file the write service makes there as it starts."""

    def is_disposable(self, path: str) -> bool:
        return path == f"{STORAGE_DIRECTORY}/.gitignore"

    def for_checkout(self, repo_root: Path, worktree: Path) -> _NoLedgerYet:
        del repo_root, worktree  # the branch is checked out in the ledger worktree only
        return self


def _take_up_published_history(root: Path, worktree: Path) -> None:
    """Move a branch that holds no ledger yet to the remote's history, when this clone has fetched it since."""
    storage = worktree / STORAGE_DIRECTORY
    if storage.is_dir() and any(entry.is_dir() for entry in storage.iterdir()):
        return
    remote = resolve_remote(root, LEDGER_BRANCH)
    if remote is None:
        return
    published = tracking_ref(remote, LEDGER_BRANCH)
    if commit_exists(root, published) and ledger_git(worktree, "merge-base", "--is-ancestor", "HEAD", published, check=False).returncode == 0:
        advance_branch_ref(root, LEDGER_BRANCH, ledger_git_text(root, "rev-parse", published), env=ledger_git_env(), context=_NoLedgerYet())


def ledger_lock(git_common_dir: Path) -> AbstractContextManager[object]:
    """Held while the ledger worktree is made or committed: a service started on half a checkout would miss ledgers."""
    lock = anchored_lock_path(git_common_dir / LEDGER_WORKTREE, common_dir=git_common_dir, subdirectory="ledger-custody")
    return machine_file_lock(lock, blocking=True, timeout_s=_LOCK_TIMEOUT_S)


def ensure_ledger_worktree(root: Path, git_common_dir: Path) -> None:
    """Make the ledger worktree of the repository at *root* when it is missing; the ledgers of an existing one are left as they are.

    Raises:
        ServiceRefusal: ``LEDGER_WORKTREE_UNAVAILABLE`` when git cannot make it.
    """
    worktree = git_common_dir / LEDGER_WORKTREE
    try:
        with ledger_lock(git_common_dir):
            if not (worktree / ".git").exists():
                _add(root, worktree)
                return
            _follow_a_move(root, worktree, git_common_dir)
            if not _is_complete(worktree):
                # An earlier start was stopped halfway; no service has run on it yet, so nothing there is newer.
                ledger_git(worktree, "read-tree", "--reset", "-u", "HEAD")
            _take_up_published_history(root, worktree)
    except (GitCommandError, RefAdvanceError, LockAcquireTimeout, OSError) as exc:
        detail = exc.stderr.strip() if isinstance(exc, GitCommandError) else str(exc)
        raise ServiceRefusal(
            ServiceRefusalCode.LEDGER_WORKTREE_UNAVAILABLE,
            f"cannot make the ledger worktree {worktree} on the branch {LEDGER_BRANCH}: {detail}",
            remedy_for(ServiceRefusalCode.LEDGER_WORKTREE_UNAVAILABLE, worktree=worktree, branch=LEDGER_BRANCH),
        ) from exc
