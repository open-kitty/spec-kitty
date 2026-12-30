"""Core's custody of the ledgers in git: commit them locally, and publish them where the project says to.

The Events services own the operational facts and record them durably, on disk, before they answer. This module
adds git's copy of those files and nothing else: it never reads a row, and no status is ever decided from it.

* A command that recorded something commits the ledger worktree once, as it ends (:func:`settle_recorded`).
  Every such command does, whatever ``auto_commit`` says: that setting is about the user's own branches.
* Publication is opt-in. ``.kittify/config.yaml`` names the remote::

      ledger:
        publish_to: origin

  It is read from the repository root checkout; a repository without one (a bare repository with worktrees, a
  separate git directory, a submodule) uses the checkout the command works in.
  A remote that merely exists is no permission to publish. The push never forces, and Core never fetches or
  merges ledgers: performers who need each other's current status share one Events environment.

Nothing here can undo or refuse what was recorded, so a commit or a push that fails is reported on standard
error and the command's outcome stands. The next command that records something tries again, with everything
outstanding, and ``spec-kitty service status`` shows what is (:func:`custody_state`).
"""

from __future__ import annotations

import contextlib
import os
import re
import sys
import tempfile
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError

from kernel.git import GitPath, unstaged_paths
from kernel.git.remote import RemoteUnreachable, configured_remotes, no_prompt_env, remote_heads, tracking_ref
from kernel.git.runner import GitCommandError
from kernel.git_topology import GitTopologyError, git_toplevel
from kernel.locks import LockAcquireTimeout
from specify_cli.git.commit_signing import CommitSigningUnavailableError, commit_tree_signing_args
from specify_cli.git.ref_advance import RefAdvanceError, advance_branch_ref_for_commit
from specify_cli.services.launch_protocol import STORAGE_DIRECTORY
from specify_cli.services.launcher import service_layout
from specify_cli.services.ledger_worktree import LEDGER_BRANCH, commit_exists, ledger_git, ledger_git_env, ledger_git_text, ledger_lock
from specify_cli.services.policies import ServiceLayout

__all__ = ["CustodyState", "custody_state", "note_recorded", "settle_recorded"]

CONFIG_SOURCE = ".kittify/config.yaml"
PUBLISH_KEY = "ledger.publish_to"
_MESSAGE = "Record operational history"
_LEDGER_REF = f"refs/heads/{LEDGER_BRANCH}"
#: A remote that does not answer may not hold a command for long.
_PUSH_TIMEOUT_S = 30.0
#: Credentials written into a remote's URL, which git may repeat in an error.
_URL_CREDENTIALS = re.compile(r"(?<=://)[^/@\s]+@")

_recorded: dict[Path, ServiceLayout] = {}


class _CustodyError(Exception):
    """Why the ledgers were not committed or published; the text finishes a warning."""


def note_recorded(repo_root: Path, storage_dir: str) -> None:
    """Remember that a service writing to *storage_dir* recorded a row for *repo_root*, for :func:`settle_recorded`.

    Only the repository's own ledger worktree is Core's to commit. A service an operator addressed keeps its
    ledgers where the operator put them; its endpoint names no directory.
    """
    location = Path(repo_root)
    if not storage_dir or location in _recorded:
        return
    layout = service_layout(location)
    if layout.storage_dir.resolve().as_posix() == storage_dir:
        _recorded[location] = layout


def _warn_stderr(message: str) -> None:
    print(message, file=sys.stderr)


def settle_recorded(warn: Callable[[str], None] = _warn_stderr) -> None:
    """Commit, and publish where configured, the ledgers this process wrote to; *warn* gets each failure. Never raises for one."""
    written = {layout.ledger_worktree: (layout, location) for location, layout in _recorded.items()}
    _recorded.clear()
    for layout, location in written.values():
        try:
            _commit(layout)
        except (_CustodyError, GitCommandError, RefAdvanceError, CommitSigningUnavailableError, LockAcquireTimeout, OSError) as exc:
            warn(
                f"Warning: what this command recorded is saved in {layout.storage_dir} but not committed: {_plain(exc)}. "
                "Once that is solved, the next command that records something commits it."
            )
            continue
        try:
            _publish(layout, _project_checkout(layout, location))
        except (_CustodyError, GitCommandError, OSError) as exc:
            warn(
                f"Warning: what this command recorded is committed on {LEDGER_BRANCH} but not published: {_plain(exc)}. "
                "Once that is solved, the next command that records something publishes it; `spec-kitty service status` shows what is outstanding."
            )


def _plain(exc: Exception) -> str:
    """One line for *exc*, without credentials."""
    if isinstance(exc, GitCommandError) and exc.timed_out:
        return "git did not finish in time"
    text = exc.stderr if isinstance(exc, GitCommandError) and exc.stderr.strip() else str(exc)
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    named = [line for line in lines if line.startswith(("fatal:", "error:", "remote:", "!"))]
    return _URL_CREDENTIALS.sub("", " ".join((named or lines[:1])[:3])).rstrip(".")


def _project_checkout(layout: ServiceLayout, location: Path) -> Path:
    """The checkout whose project settings count: the main one, else, where git's main entry is no checkout, that of *location*."""
    checkout: Path = layout.root
    if not (checkout / ".git").exists():
        with contextlib.suppress(GitTopologyError):
            checkout = git_toplevel(location)
    return checkout


# -- commit --------------------------------------------------------------------------------------------


def _commit(layout: ServiceLayout) -> None:
    """Commit every change of the storage directory on the ledger branch; no commit when there is none.

    The commit is made with plumbing, so the project's commit hooks, written for its source tree, do not run
    on the ledger branch. The user's signing setting is honoured, as for every commit Core makes for them.
    """
    worktree = layout.ledger_worktree
    env = ledger_git_env()
    with ledger_lock(layout.git_common_dir):
        _refuse_unusual_checkout(worktree)
        _stage(worktree, _changed_paths(worktree))
        tree = ledger_git_text(worktree, "write-tree")
        head = ledger_git_text(worktree, "rev-parse", "HEAD")
        if tree == ledger_git_text(worktree, "rev-parse", "HEAD^{tree}"):
            return
        commit = ledger_git_text(worktree, "commit-tree", *commit_tree_signing_args(worktree, env=env), tree, "-p", head, "-m", _MESSAGE)
        advance_branch_ref_for_commit(layout.root, worktree, LEDGER_BRANCH, commit, expected_old_sha=head, env=env, message=f"commit: {_MESSAGE}")


def _changed_paths(worktree: Path) -> tuple[GitPath, ...]:
    """The files of the storage directory that are new, changed or gone.

    Only the ignore file the write service keeps in that directory counts. A rule of the user's or of this
    clone (``*.jsonl`` in a global ignore file or in ``info/exclude``) is not about these files, and following
    it would leave history out of git without a word.
    """
    changed: tuple[GitPath, ...] = unstaged_paths(worktree, ignore_file_name=".gitignore", pathspecs=(STORAGE_DIRECTORY,), env=ledger_git_env())
    return changed


def _stage(worktree: Path, paths: tuple[GitPath, ...]) -> None:
    if not paths:
        return
    with tempfile.TemporaryDirectory(prefix="spec-kitty-ledgers-") as scratch:
        listing = Path(scratch) / "paths"
        listing.write_bytes(b"".join(os.fsencode(path.as_posix()) + b"\0" for path in paths))
        # --force: the ignore rules were already judged by _changed_paths.
        ledger_git(worktree, "--literal-pathspecs", "add", "--force", f"--pathspec-from-file={listing}", "--pathspec-file-nul")


def _refuse_unusual_checkout(worktree: Path) -> None:
    """Leave a worktree alone that somebody switched, or is merging in: staging there would commit their half-done work."""
    branch = ledger_git(worktree, "symbolic-ref", "--quiet", "HEAD", check=False).stdout.decode("utf-8", "replace").strip()
    if branch != _LEDGER_REF:
        raise _CustodyError(f"the ledger worktree {worktree} is not on its branch {LEDGER_BRANCH}")
    for pending in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD"):
        if commit_exists(worktree, pending):
            raise _CustodyError(f"a merge is in progress in the ledger worktree {worktree}; finish it there")


# -- publication ---------------------------------------------------------------------------------------


def _publish_to(root: Path) -> str | None:
    """The remote ``ledger.publish_to`` names; ``None`` when the project publishes no ledgers."""
    path = root / CONFIG_SOURCE
    if not path.is_file():
        return None
    try:
        data: Any = YAML(typ="safe").load(path)
    except (YAMLError, UnicodeDecodeError) as exc:
        raise _CustodyError(f"{CONFIG_SOURCE} cannot be read ({type(exc).__name__}), so {PUBLISH_KEY} is unknown") from exc
    section = data.get("ledger") if isinstance(data, Mapping) else None
    remote = section.get("publish_to") if isinstance(section, Mapping) else None
    if remote is None:
        return None
    # A name, never an address: a committed setting must not send history somewhere this clone does not know.
    if not isinstance(remote, str) or remote not in configured_remotes(root):
        raise _CustodyError(f"{PUBLISH_KEY} in {CONFIG_SOURCE} is {remote!r}, which is not a remote of this repository")
    return remote


def _publish(layout: ServiceLayout, checkout: Path) -> None:
    remote = _publish_to(checkout)
    if remote is None:
        return
    tip = ledger_git_text(layout.ledger_worktree, "rev-parse", _LEDGER_REF)
    # From the checkout: git resolves a remote's relative path against the directory it runs in.
    # The project's pre-push hook is about its source tree, as its commit hooks are.
    # The fetch refspec makes git note what it pushed, also in a clone that fetches one branch only.
    pushed = ledger_git(
        checkout,
        "-c",
        f"remote.{remote}.fetch=+{_LEDGER_REF}:{tracking_ref(remote, LEDGER_BRANCH)}",
        "push",
        "--quiet",
        "--no-verify",
        "--no-follow-tags",
        "--recurse-submodules=no",
        remote,
        f"{tip}:{_LEDGER_REF}",
        env=no_prompt_env(ledger_git_env(), cwd=checkout),
        timeout=_PUSH_TIMEOUT_S,
        check=False,
    )
    if pushed.returncode != 0:
        _explain_rejection(layout, checkout, remote, pushed.stderr.decode("utf-8", "replace"))


def _explain_rejection(layout: ServiceLayout, root: Path, remote: str, stderr: str) -> None:
    """Raise why the push failed; return when the remote already has everything (a concurrent command pushed it)."""
    try:
        theirs = remote_heads(root, remote, [LEDGER_BRANCH]).get(LEDGER_BRANCH)
    except RemoteUnreachable as exc:
        raise _CustodyError(_plain(exc)) from exc
    if theirs is not None:
        if _is_ancestor(root, _LEDGER_REF, theirs):
            return
        if not _is_ancestor(root, theirs, _LEDGER_REF):
            published = tracking_ref(remote, LEDGER_BRANCH)
            raise _CustodyError(
                f"{remote} has ledger commits this clone does not, and Core overwrites neither side. To combine them, stop the services, "
                f"then run `git -C {root} fetch {remote} {LEDGER_BRANCH}:{published}` and `git -C {layout.ledger_worktree} merge {published}`"
            )
    raise _CustodyError(_plain(GitCommandError(argv=("push", remote), cwd=root, returncode=1, stderr=stderr)))


def _is_ancestor(worktree: Path, older: str, newer: str) -> bool:
    """Whether *newer* contains *older*; ``False`` too when this clone does not have one of them."""
    return ledger_git(worktree, "merge-base", "--is-ancestor", older, newer, check=False).returncode == 0


# -- what is outstanding -------------------------------------------------------------------------------


@dataclass(frozen=True)
class CustodyState:
    """The ledger worktree as ``spec-kitty service status`` shows it; reading it contacts no remote."""

    worktree: str
    branch: str
    uncommitted: bool
    publish_to: str | None
    #: Commits not known to be on the remote; ``None`` when the project publishes no ledgers.
    unpublished: int | None
    problem: str | None = None

    def to_dict(self) -> dict[str, object]:
        return dict(vars(self))


def custody_state(repo_root: Path) -> CustodyState | None:
    """What of the ledgers of the repository of *repo_root* is not committed or not published; ``None`` when it has none."""
    layout = service_layout(repo_root)
    worktree = layout.ledger_worktree
    if not (worktree / ".git").exists():
        return None
    staged = ledger_git(worktree, "diff-index", "--cached", "--quiet", "HEAD", "--", STORAGE_DIRECTORY, check=False).returncode != 0
    uncommitted = staged or bool(_changed_paths(worktree))
    try:
        remote = _publish_to(_project_checkout(layout, Path(repo_root)))
    except _CustodyError as exc:
        return CustodyState(str(worktree), LEDGER_BRANCH, uncommitted, None, None, str(exc))
    unpublished = None
    if remote is not None:
        published = tracking_ref(remote, LEDGER_BRANCH)
        known = commit_exists(worktree, published)
        unpublished = int(ledger_git_text(worktree, "rev-list", "--count", _LEDGER_REF, *([f"^{published}"] if known else [])))
    return CustodyState(str(worktree), LEDGER_BRANCH, uncommitted, remote, unpublished)
