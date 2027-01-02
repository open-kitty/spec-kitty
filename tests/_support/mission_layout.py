"""The two places a default Mission's branch can be checked out before it lands (#7909).

* **Worktree layout**: the Mission branch is checked out in the Mission's own worktree
  (``.worktrees/<slug>-coord``) and the repository root checkout stays on the user's branch.
* **Root layout**: the repository root checkout holds the Mission branch. Releases up to 4.0.0
  created every default Mission this way, so Missions under way keep it.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True).stdout.strip()


def worktree_of(root: Path, slug: str) -> Path:
    """The Mission's own worktree."""
    return root / ".worktrees" / f"{slug}-coord"


def checkout_of(root: Path, slug: str) -> Path:
    """The checkout that holds the Mission's files: *root* when it has them (also after the landing), else the Mission's own worktree."""
    held = worktree_of(root, slug)
    in_root = (root / "kitty-specs" / slug / "meta.json").is_file()
    return held if not in_root and (held / "kitty-specs" / slug).is_dir() else root


def mission_dir_of(root: Path, slug: str) -> Path:
    """The Mission's directory in the checkout that holds it."""
    return checkout_of(root, slug) / "kitty-specs" / slug


def move_to_root(root: Path, slug: str) -> Path:
    """Put a Mission that ``mission create`` gave its own worktree in the root layout; return its directory there.

    The result is what a release up to 4.0.0 wrote: no worktree, the Mission branch checked out in
    the repository root checkout, and the branch to go back to recorded.
    """
    held = worktree_of(root, slug)
    branch, return_branch = _git(held, "branch", "--show-current"), _git(root, "branch", "--show-current")
    uncommitted = {path.relative_to(held): path.read_bytes() for path in _uncommitted(held)}
    _git(root, "worktree", "remove", "--force", str(held))
    _git(root, "checkout", "-q", branch)
    meta_path = root / "kitty-specs" / slug / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["create_return_branch"] = return_branch
    meta_path.write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    _git(root, "add", str(meta_path.relative_to(root)))
    _git(root, "commit", "-qm", "root layout")
    for relative, content in uncommitted.items():
        (root / relative).parent.mkdir(parents=True, exist_ok=True)
        (root / relative).write_bytes(content)
    return root / "kitty-specs" / slug


def _uncommitted(held: Path) -> list[Path]:
    """The files create leaves for the author to commit, such as the ``spec.md`` scaffold."""
    return [held / name for name in _git(held, "ls-files", "--others", "--exclude-standard").splitlines()]
