"""A default Mission's own worktree, made before its first file is written (#7909).

Operator ruling 2026-12-21 (ADR 2026-11-06-3, Amendment 2027-01-02): ``mission create`` without
``--topology`` mints the Mission branch without moving the user's checkout. The branch is checked
out at ``.worktrees/<slug>-<mid8>-coord`` from the start, and the Mission's files are written and
committed there only.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from specify_cli.core.mission_creation_errors import MissionCreationError
from specify_cli.core.mission_creation_decisions import ProtectedMintFacts, Refuse, decide_protected_mint
from specify_cli.core.mission_creation_rollback import CreateRollbackJournal, _CoordCreateRollbackContext


@dataclass(frozen=True, slots=True)
class OwnWorktree:
    """The worktree a create made for its Mission, and the branch checked out in it."""

    path: Path
    branch: str
    #: The commit of the target the branch was cut from.
    base_sha: str


def open_own_worktree(
    repository_root: Path, write_root: Path, mission_dir_name: str, *, mission_id: str, mid8: str, target_branch: str, journal: CreateRollbackJournal | None
) -> OwnWorktree:
    """Cut the Mission branch at *target_branch*'s tip and check it out in a worktree of its own.

    Every refusal comes before the first git write. *journal* learns of the branch before the
    worktree is made, so a failure from there on removes both. The user's checkout is not read for
    uncommitted work: nothing is written there.
    """
    from specify_cli.coordination.workspace import CoordinationWorkspace
    from specify_cli.core import mission_creation as _mc
    from specify_cli.core.git_ops import exclude_from_git_index
    from specify_cli.lanes.branch_naming import mission_branch_name

    branch = mission_branch_name(mission_dir_name, mission_id=mission_id)
    facts = ProtectedMintFacts(
        target_branch=target_branch,
        write_root_display=str(write_root),
        mint_applies=True,
        target_has_commit=_mc._target_has_commit(write_root, target_branch),
        dirty_outside_scaffold=(),
        branch_name=branch,
    )
    refusal = decide_protected_mint(facts)
    if isinstance(refusal, Refuse):
        _mc._raise_refusal(refusal)
    _mc._decide_mint_switch(write_root, facts)
    path: Path = CoordinationWorkspace.worktree_path(repository_root, mission_dir_name, mid8)
    if path.exists():
        raise MissionCreationError(f"Cannot create the Mission's worktree: {path} already exists. Move or remove it, then retry.")
    base_sha = _mc._rev_parse_or_none(write_root, f"{target_branch}^{{commit}}")
    if base_sha is None:
        raise MissionCreationError(f"Cannot create the Mission branch: {target_branch!r} could not be read as a commit.")
    _cut_branch(write_root, branch, base_sha)
    if journal is not None:
        journal.record_coord(
            _CoordCreateRollbackContext(
                repo_root=repository_root,
                mission_slug_formatted=mission_dir_name,
                mid8=mid8,
                coordination_branch=branch,
                coordination_branch_created=True,
                creation_base=base_sha,
            )
        )
    exclude_from_git_index(repository_root, [".worktrees/"])
    return OwnWorktree(path=CoordinationWorkspace.resolve(repository_root, mission_dir_name, mid8), branch=branch, base_sha=base_sha)


def _cut_branch(write_root: Path, branch: str, base_sha: str) -> None:
    cut = subprocess.run(["git", "-C", str(write_root), "branch", "--no-track", branch, base_sha], capture_output=True, text=True, check=False)
    if cut.returncode != 0:
        raise MissionCreationError(f"Cannot create the Mission branch {branch!r}: {cut.stderr.strip()}")
