"""The write-checkout switch core (#5676; S7 #7282).

One authority for moving the write checkout onto another branch: create's Mission
topic-branch mint (:mod:`specify_cli.core.mission_creation_protected_mint`) and
settlement's move back to ``create_return_branch`` both go through
:func:`switch_write_checkout`, which refuses ``WRITE_CHECKOUT_OCCUPIED`` and
``WRITE_CHECKOUT_DIRTY`` before any git write, and ``LEDGER_COMMITTED_ON_MISSION_BRANCH``
(:func:`refuse_ledger_loss`) when the switch would drop committed ledger rows.
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path

from kernel.git import GitPath, blob_at, status_entries, subtree_entries, tree_entry
from specify_cli.core.git_remedies import index_only_restore_recipe
from specify_cli.core.mission_creation_errors import (
    LedgerCommittedOnMissionBranchError,
    MissionCreationError,
    WriteCheckoutSwitchDirtyError,
    WriteCheckoutSwitchOccupiedError,
)
from specify_cli.services.launch_protocol import STORAGE_DIRECTORY

__all__ = ["dirty_paths_outside", "refuse_ledger_loss", "refuse_unswitchable_write_checkout", "switch_write_checkout"]


def _refuse_occupied_write_checkout(write_root: Path, repository_root: Path) -> None:
    """Raise :class:`WriteCheckoutSwitchOccupiedError` when a WP is ``in_progress`` in *write_root*."""
    from specify_cli.lanes.checkout_occupancy import in_progress_wps_in_write_checkout

    occupants = in_progress_wps_in_write_checkout(repository_root, write_root)
    if occupants:
        named = ", ".join(f"{slug}/{wp_id}" for slug, wp_id in occupants)
        raise WriteCheckoutSwitchOccupiedError(
            f"{WriteCheckoutSwitchOccupiedError.error_code}: cannot switch the write checkout at {write_root}: "
            f"{named} is in_progress there. Finish or move that work package first, then retry."
        )


def dirty_paths_outside(write_root: Path, owned_paths: tuple[str, ...]) -> tuple[str, ...]:
    """The write checkout's uncommitted paths that overlap none of *owned_paths*.

    The Events services' storage is never one of them: the write service appends the ledgers there while Core
    runs, and a ledger row is not a user edit. Git itself refuses a switch that would overwrite it.
    """
    owned = tuple(GitPath.parse(path) for path in (*owned_paths, STORAGE_DIRECTORY))
    return tuple(str(entry.path) for entry in status_entries(write_root, untracked=None) if not any(item.overlaps(entry.path) for item in owned))


def _ledger_files(write_root: Path, ref: str) -> dict[str, str]:
    """Each file of the Missions' ledger folders ``kitty-events/<mission_id>/`` in *ref*'s tree, with its blob id."""
    entries = subtree_entries(write_root, ref, STORAGE_DIRECTORY)
    return {str(entry.path): entry.oid for entry in entries if entry.type == "blob" and str(entry.path).count("/") > 1}


def _rows(data: bytes | None) -> set[bytes]:
    return set((data or b"").splitlines())


def refuse_ledger_loss(write_root: Path, destination: str) -> None:
    """``LEDGER_COMMITTED_ON_MISSION_BRANCH`` when moving *write_root* to *destination* would drop ledger rows, of any Mission.

    A ledger file ``HEAD`` commits is replaced by *destination*'s copy, or removed when it has none. Rows are
    only ever appended, so the switch loses rows exactly when ``HEAD``'s copy holds a line *destination*'s does
    not; a newer copy on *destination* is no loss. The printed commands change the index only: the checkout keeps
    every row, uncommitted, through the switch, whatever else is uncommitted.
    """
    kept = _ledger_files(write_root, destination)
    folders: dict[str, None] = {}
    behind: list[str] = []
    for path, oid in _ledger_files(write_root, "HEAD").items():
        if kept.get(path) == oid:
            continue
        theirs = _rows(blob_at(write_root, destination, path)) if path in kept else set()
        if _rows(blob_at(write_root, "HEAD", path)) <= theirs:
            continue
        folders["/".join(path.split("/")[:2])] = None
        on_disk = write_root / path
        if theirs - _rows(on_disk.read_bytes() if on_disk.is_file() else None):
            behind.append(path)
    if not folders:
        return
    named = ", ".join(folders)
    first = "".join(
        f"\n{destination} holds rows of {path} that this checkout lacks. First copy the missing lines of `git show {destination}:{path}` into {path}."
        for path in behind
    )
    # The service's ignore file keeps its lock files out of the user's commits; it is not a row, so alone it never refuses.
    ignore = f"{STORAGE_DIRECTORY}/.gitignore"
    only_here = tree_entry(write_root, "HEAD", ignore) is not None and tree_entry(write_root, destination, ignore) is None
    commands = (index_only_restore_recipe([*([ignore] if only_here else []), *folders], source=destination), "git commit -m 'Keep ledger rows off this branch'")
    listed = "\n".join(f"  {command}" for command in commands)
    raise LedgerCommittedOnMissionBranchError(
        f"{LedgerCommittedOnMissionBranchError.error_code}: this command moves the checkout {write_root} to {destination}, and the current "
        f"branch commits ledger rows that {destination} does not hold: {named}. The checkout would lose them. Nothing was changed.{first}"
        f"\nRun:\n{listed}\nThen run the command again. The commands keep every ledger file on disk; commit {STORAGE_DIRECTORY}/ on {destination} afterwards."
    )


def _git_switch(write_root: Path, branch_name: str, *, start_point: str | None) -> None:
    """Check *branch_name* out in *write_root*, creating it at *start_point* when one is given."""
    args = ["checkout", "-b", branch_name, start_point] if start_point is not None else ["checkout", branch_name]
    result = subprocess.run(["git", "-C", str(write_root), *args], capture_output=True, text=True, check=False)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        if start_point is not None:
            raise MissionCreationError(f"Failed to create and check out mission branch {branch_name!r} from {start_point!r}: {detail}")
        raise MissionCreationError(f"Failed to check out branch {branch_name!r} in {write_root}: {detail}")


def switch_write_checkout(
    write_root: Path,
    branch_name: str,
    *,
    start_point: str | None,
    repository_root: Path,
    owned_paths: tuple[str, ...],
    decide: Callable[[tuple[str, ...]], None] | None = None,
) -> None:
    """Switch the write checkout onto *branch_name*, refusing an occupied or dirty checkout.

    The one switch core: create's topic-branch mint and settlement's move back to
    ``create_return_branch`` (S7 #7282) both go through it. In order, before any git write:

    1. ``WRITE_CHECKOUT_OCCUPIED`` when a ``single_branch`` WP is ``in_progress`` in
       *write_root* (:func:`~specify_cli.lanes.checkout_occupancy.in_progress_wps_in_write_checkout`,
       the rule ``implement`` applies, #5550 included);
    2. *decide*, when given, with the uncommitted paths outside *owned_paths*: the
       caller's own refusals in its probe order (create's protected-mint decision
       words the dirty refusal and then refuses an existing mission branch);
    3. ``WRITE_CHECKOUT_DIRTY`` when *write_root* has uncommitted changes outside
       *owned_paths* (spec-kitty's own paths the caller names), whatever *decide* did;
    4. ``LEDGER_COMMITTED_ON_MISSION_BRANCH`` when the switch would drop ledger rows
       (:func:`refuse_ledger_loss`).

    With *start_point* the branch is created there; without it, an existing branch is
    checked out.
    """
    refuse_unswitchable_write_checkout(write_root, repository_root, owned_paths=owned_paths, decide=decide)
    refuse_ledger_loss(write_root, start_point if start_point is not None else branch_name)
    _git_switch(write_root, branch_name, start_point=start_point)


def refuse_unswitchable_write_checkout(
    write_root: Path,
    repository_root: Path,
    *,
    owned_paths: tuple[str, ...],
    decide: Callable[[tuple[str, ...]], None] | None = None,
) -> None:
    """Refuse a write-checkout switch before any git write, without switching (the checks of :func:`switch_write_checkout`).

    In order: ``WRITE_CHECKOUT_OCCUPIED``, then *decide* (when given) with the uncommitted
    paths outside *owned_paths*, then ``WRITE_CHECKOUT_DIRTY``. Public so a caller can run
    every refusal before it starts work that would need undoing (#7979: an explicit
    create's implied switch refuses before its rollback wrapper is entered).
    """
    _refuse_occupied_write_checkout(write_root, repository_root)
    dirty = dirty_paths_outside(write_root, owned_paths)
    if decide is not None:
        decide(dirty)
    if dirty:
        raise WriteCheckoutSwitchDirtyError(
            f"{WriteCheckoutSwitchDirtyError.error_code}: cannot switch the write checkout at {write_root}: "
            f"it has uncommitted changes: {', '.join(dirty)}. Commit or discard them, then retry."
        )
