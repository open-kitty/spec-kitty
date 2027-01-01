"""Record a Mission's documents through the custody service instead of ``git commit``.

The division of work: Core decides **where** a document belongs and whether this command may write there
(placement, branch protection, which checkout holds the branch: the commit router and
:func:`~specify_cli.git.commit_helpers.preflight_commit`). The custody service does the **custody** part:
it checks the revision Core read, makes the commit, moves the branch by compare-and-swap and brings the
checkouts that hold the branch along.

Opt-in with :data:`~specify_cli.services.custody.WRITES_ENV`. When it is on there is no second way: a
document the service does not record is not recorded, and the command says why. Nothing here falls back to
``git commit``.

The service runs no git hook, signs nothing and applies no clean filter. Where the repository relies on one
of those for this document, recording it through the service would silently drop something the user asked
for, so :func:`record_documents` refuses before it asks the service.
"""

from __future__ import annotations

import os
import re
import shlex
import stat
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from kernel.git.runner import GitCommandError, run_git
from specify_cli.core.errors import StructuredError
from specify_cli.services.custody import STOP_COMMAND, WRITES_ENV, CustodyError, DocumentChange, RevisionAuthor, RevisionDraft, connect

if TYPE_CHECKING:
    from mission_runtime import CommitTarget, OwnedCheckout

__all__ = ["CustodyRecordRefused", "RecordedDocuments", "files_outside_missions", "mission_records_among", "record_documents"]

#: The service takes a message of one line, up to this many characters (RevisionRequest).
_MESSAGE_LIMIT = 200
_COMMIT_HOOKS = ("pre-commit", "prepare-commit-msg", "commit-msg")
#: ``git var GIT_AUTHOR_IDENT``: ``Name <email> <epoch> <zone>``.
_IDENT = re.compile(r"(?P<name>.+) <(?P<email>[^<>]+)> \d+ [+-]\d{4}")
_NOTHING_TO_RECORD = "nothing_to_record"
_DRAFT_CONFLICT = "draft_conflict"
_NOT_UPDATED = "not_updated"
_USE_GIT = f"unset {WRITES_ENV} to commit this document with git"


class CustodyRecordRefused(StructuredError):
    """The documents were not recorded (or, for ``CUSTODY_OUTCOME_UNKNOWN``, may not have been); ``error_code`` says why."""

    #: The repository relies on something the service does not do: signing, a commit hook, a clean filter.
    UNSUPPORTED = "CUSTODY_WRITE_UNSUPPORTED"
    #: The service stopped answering after the request was sent.
    OUTCOME_UNKNOWN = "CUSTODY_OUTCOME_UNKNOWN"

    #: The branch holds the document, and the checkout's index still holds the previous revision.
    CHECKOUT_BEHIND = "CUSTODY_CHECKOUT_BEHIND"

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{message} (error code: {code})")
        self.error_code = code


@dataclass(frozen=True)
class RecordedDocuments:
    """The commit the service made, and what the user must know about a checkout it could not bring along."""

    sha: str
    diagnostic: str | None = None


def _unsupported(what: str) -> CustodyRecordRefused:
    return CustodyRecordRefused(CustodyRecordRefused.UNSUPPORTED, f"The custody service cannot record this document: {what}; {_USE_GIT}.")


def _refuse_signing(worktree: Path) -> None:
    answer = run_git(worktree, "config", "--bool", "--get", "commit.gpgsign", check=False)
    if answer.returncode == 1:
        return
    if answer.returncode != 0 or answer.stdout.strip() != b"false":
        raise _unsupported("this repository signs its commits (commit.gpgsign) and the service signs nothing")


def _refuse_commit_hooks(worktree: Path) -> None:
    """A user's own commit hook would not run; Spec Kitty's guard is replaced by the preflight of this commit."""
    from specify_cli.policy.hook_installer import is_spec_kitty_hook
    from specify_cli.policy.hooks_dir import resolve_hooks_dir

    hooks = resolve_hooks_dir(worktree)
    for name in _COMMIT_HOOKS:
        hook = hooks / name
        if hook.is_file() and os.access(hook, os.X_OK) and not is_spec_kitty_hook(hook):
            raise _unsupported(f"this repository has a {name} hook ({hook}) and the service runs no hooks")


def _refuse_excepted_branch(repository: Path, branch: str) -> None:
    """A protected branch the preflight let through (``commit_to_target``, or the operator's override): the service knows no exception."""
    from specify_cli.git.protection_policy import ProtectionPolicy

    if branch in ProtectionPolicy.resolve(repository).protected_branches:
        raise _unsupported(f"{branch} is a protected branch, and the exception that lets this command write to it is not one the service can be told")


def _records_executable(worktree: Path, path: Path) -> bool:
    """Whether git would record the file as executable; the service records every document as a plain file."""
    if not path.stat().st_mode & stat.S_IXUSR:
        return False
    return run_git(worktree, "config", "--bool", "--get", "core.fileMode", check=False).stdout.strip() != b"false"


def _text_of(worktree: Path, relative: str) -> str:
    """The document's text as git would record it; refused when git would record other bytes than the file holds."""
    path = worktree / relative
    if path.is_symlink() or not path.is_file():
        raise _unsupported(f"{relative} is not a regular file")
    if _records_executable(worktree, path):
        raise _unsupported(f"{relative} is executable and the service records it without that (`chmod -x` it if that is not meant)")
    raw = run_git(worktree, "hash-object", "--no-filters", "--", relative).stdout
    if run_git(worktree, "hash-object", "--", relative).stdout != raw:
        raise _unsupported(f"git converts {relative} when it records it (line endings or a clean filter) and the service does not")
    try:
        return path.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        raise _unsupported(f"{relative} is not UTF-8 text") from None


def _author(worktree: Path) -> RevisionAuthor:
    """Who git would record as the author here (``user.name`` / ``user.email`` or ``GIT_AUTHOR_*``)."""
    said = run_git(worktree, "var", "GIT_AUTHOR_IDENT").stdout.decode("utf-8", "replace").strip()
    match = _IDENT.fullmatch(said)
    if match is None:
        raise _unsupported("git names no usable author; set user.name and user.email")
    return RevisionAuthor(name=match["name"], email=match["email"])


def _mission_documents(relatives: Sequence[str]) -> tuple[str, tuple[str, ...]]:
    """The one Mission directory the paths are in, and each path within it."""
    from specify_cli.core.constants import KITTY_SPECS_DIR

    split = [Path(relative).as_posix().split("/", 2) for relative in relatives]
    directories = {parts[1] for parts in split if len(parts) == 3 and parts[0] == KITTY_SPECS_DIR}
    if len(directories) != 1 or any(len(parts) != 3 for parts in split):
        raise _unsupported("the files are not documents of one Mission")
    return directories.pop(), tuple(parts[2] for parts in split)


def _within_mission(file: Path) -> tuple[str, ...] | None:
    """The path of *file* inside its Mission's directory; ``None`` for a file that is in none."""
    from specify_cli.core.constants import KITTY_SPECS_DIR

    parts = file.parts
    if KITTY_SPECS_DIR not in parts:
        return None
    return parts[len(parts) - parts[::-1].index(KITTY_SPECS_DIR) + 1 :] or None


def files_outside_missions(files: Sequence[Path]) -> tuple[str, ...]:
    """The names of those *files* that are in no Mission's directory: ordinary files, which custody does not keep."""
    return tuple(file.name for file in files if _within_mission(file) is None)


def mission_records_among(files: Sequence[Path]) -> tuple[str, ...]:
    """Those of *files* that are Core's own records of a Mission, by their path in its directory; the rest are documents.

    What Core itself writes in a Mission's directory to run it. The service refuses to write these: they are
    records of the undertaking, not documents its performers author (MissionLayout.notWritable). Which
    *documents* a Mission has is its Mission Type's business, so nothing here names one.
    """
    from runtime.next.mission_definition import FROZEN_DEFINITION_DIRNAME
    from specify_cli.lanes.persistence import LANES_FILENAME
    from specify_cli.mission_metadata import META_FILENAME

    inside = [within for file in files if (within := _within_mission(file)) is not None]
    return tuple("/".join(within) for within in inside if within in ((META_FILENAME,), (LANES_FILENAME,)) or within[0] == FROZEN_DEFINITION_DIRNAME)


def _undertaking_id(mission_dir: Path, branch: str) -> str:
    from specify_cli.core.paths import load_meta_fail_closed

    meta = load_meta_fail_closed(mission_dir)
    if meta is None:  # a separate coordination branch: the service knows a Mission by the record on the branch itself
        raise _unsupported(f"{branch} does not hold the record (meta.json) of {mission_dir.name}, so the service does not know the Mission there")
    mission_id = meta.get("mission_id")
    if not isinstance(mission_id, str) or not mission_id:
        raise _unsupported(f"{mission_dir.name} has no mission_id (`spec-kitty migrate backfill-identity` adds one)")
    return mission_id


def _tip(worktree: Path) -> str:
    return run_git(worktree, "rev-parse", "--verify", "HEAD").stdout.decode("ascii").strip()


def _unstage(worktree: Path, relatives: Sequence[str]) -> str:
    """How to bring the index to the revision (LAUNCH.md, "After a crash"); the working files are left as they are."""
    command = shlex.join(["git", "-C", str(worktree), "restore", "--staged", "--", *relatives])
    return (
        f"run `{command}` (when git reports an index.lock, it may be the custody service's: first stop that service, `{STOP_COMMAND}` or the one you addressed,"
        " and remove the file only if it is still there and no git runs)"
    )


def _checkout_behind(worktree: Path, relatives: Sequence[str]) -> bool:
    """Whether the index holds something else than the tip for these paths, so that the next commit would undo what is recorded."""
    return run_git(worktree, "diff", "--cached", "--quiet", "--", *relatives, check=False).returncode == 1


def _after_lost_answer(worktree: Path, before: str, relatives: Sequence[str], error: CustodyError) -> CustodyRecordRefused:
    """The request was sent and no answer came: say what the branch shows, and what to do before anything else is committed."""
    now = _tip(worktree)
    shows = "the branch has not moved" if now == before else f"the branch moved from {before[:12]} to {now[:12]}"
    if now != before and _checkout_behind(worktree, relatives):
        shows += f", and this checkout still has the previous revision staged: before you commit anything here, {_unstage(worktree, relatives)}"
    return CustodyRecordRefused(
        CustodyRecordRefused.OUTCOME_UNKNOWN,
        f"Whether the document was recorded is not known: {error.args[0]}; {shows}. Run the command again: a document that was recorded is not recorded twice.",
    )


def _refuse_checkout_behind(worktree: Path, relatives: Sequence[str], branch: str) -> None:
    """Nothing to record, but the next ordinary commit here would undo it (a service killed after it moved the branch)."""
    if _checkout_behind(worktree, relatives):
        raise CustodyRecordRefused(
            CustodyRecordRefused.CHECKOUT_BEHIND,
            f"{branch} already holds {', '.join(relatives)} as the file is, but something else is staged here, and the next `git commit` would record that"
            f" over it. To keep what is recorded, {_unstage(worktree, relatives)}, then run this command again.",
        )


def _staged_otherwise(worktree: Path, relatives: Sequence[str], branch: str) -> CustodyRecordRefused:
    """The service's own advice names options Core does not offer, so Core says what a user can do."""
    command = shlex.join(["git", "-C", str(worktree), "add", "--", *relatives])
    return CustodyRecordRefused(
        _DRAFT_CONFLICT,
        f"The custody service recorded nothing on {branch}: another version of {', '.join(relatives)} is staged, or open in another checkout of the branch."
        f" To record the file as it is now, stage it (`{command}`) and run this command again. If that gives the same answer, the other version is in"
        " another checkout of the branch (`git worktree list`): record or undo it there first.",
    )


def _refused(error: CustodyError, branch: str) -> CustodyRecordRefused:
    remedy = f" To fix it: {error.remedy}." if error.remedy else ""
    return CustodyRecordRefused(error.error_code, f"The custody service recorded nothing on {branch}: {error.args[0]}.{remedy}")


def record_documents(
    *,
    repo_root: Path,
    worktree_root: Path,
    target: CommitTarget,
    message: str,
    paths: tuple[Path, ...],
    owned: OwnedCheckout | None = None,
) -> RecordedDocuments | None:
    """Record *paths*, documents of one Mission in the checkout *worktree_root*, on *target*'s branch.

    ``None`` when the branch already holds them as they are. Raises :class:`CustodyRecordRefused`, or what
    :func:`~specify_cli.git.commit_helpers.preflight_commit` refuses with: the same placement, protection and
    checked-out-branch rules ``safe_commit`` applies, asked first and unchanged.
    """
    from specify_cli.git.commit_helpers import preflight_commit

    relatives = preflight_commit(repo_root=repo_root, worktree_root=worktree_root, target=target, message=message, paths=paths, owned=owned)
    try:
        directory, documents = _mission_documents(relatives)
        if len(message.splitlines()) != 1 or len(message) > _MESSAGE_LIMIT:
            raise _unsupported(f"the service takes a commit message of one line and at most {_MESSAGE_LIMIT} characters")
        _refuse_excepted_branch(owned.repository_root if owned is not None else repo_root, target.ref)
        _refuse_signing(worktree_root)
        _refuse_commit_hooks(worktree_root)
        expected = _tip(worktree_root)  # before the files are read: a branch that moves from here on is a conflict
        draft = RevisionDraft(
            ref=f"refs/heads/{target.ref}",
            expected_revision=expected,
            message=message,
            author=_author(worktree_root),
            changes=tuple(DocumentChange(document, _text_of(worktree_root, relative)) for document, relative in zip(documents, relatives, strict=True)),
        )
        undertaking = _undertaking_id(worktree_root / Path(relatives[0]).parts[0] / directory, target.ref)
    except GitCommandError as exc:
        raise _unsupported(f"git could not be asked about this repository ({exc})") from exc
    try:
        receipt = connect(repo_root).record_revision(undertaking, draft)
    except CustodyError as exc:
        if exc.error_code == _NOTHING_TO_RECORD:
            _refuse_checkout_behind(worktree_root, relatives, target.ref)
            return None
        if exc.error_code == _DRAFT_CONFLICT:
            raise _staged_otherwise(worktree_root, relatives, target.ref) from exc
        if exc.sent:
            raise _after_lost_answer(worktree_root, expected, relatives, exc) from exc
        raise _refused(exc, target.ref) from exc
    return RecordedDocuments(sha=receipt.revision, diagnostic=_left_behind(receipt.outcomes))


def _left_behind(outcomes: Sequence[tuple[str, str]]) -> str | None:
    behind = sorted({artefact for artefact, outcome in outcomes if outcome == _NOT_UPDATED})
    if not behind:
        return None
    return (
        f"Recorded, but a checkout of the branch could not be brought along for {', '.join(behind)}: to git it still holds the previous revision. "
        f"Before you commit there, run `{shlex.join(['git', 'restore', '--staged', '--', *behind])}` in the Mission's directory of that checkout"
        " (`git worktree list` shows the checkouts), or you undo what was recorded. Your files are left as they are; `git status` then shows which still"
        " hold the previous text."
    )
