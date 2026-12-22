"""The git hooks directory Spec Kitty may install into: one guarded resolver (#5756).

Both hook installers, the pre-commit commit guard
(:mod:`specify_cli.policy.hook_installer`) and the lane work-tip recorder
(:mod:`specify_cli.policy.lane_tip_recorder`), install through
:func:`installable_hooks_dir`. It asks git where hooks are read from
(``git rev-parse --git-path hooks``), so a ``.git`` file (a submodule,
``git init --separate-git-dir``), a linked worktree's shared common hooks
directory and a repository-local ``core.hooksPath`` are honored, and it
refuses the directories no installer may write to: a ``core.hooksPath`` set
at global, system or command scope (its hooks run in every repository the
user has), one that is not an existing directory (``/dev/null``, a typo), and
one inside a working tree (husky's tracked ``.husky``; writing there dirties
the checkout and spreads to collaborators, the open question behind #7420).
The rules moved here unchanged from the lane-tip recorder, which had them
first; before #5756 the commit guard wrote to the literal
``<repo_root>/.git/hooks`` and was silently inert in those layouts.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

__all__ = ["installable_hooks_dir", "is_repository_hooks_dir", "resolve_hooks_dir"]


def _git_out(repo_root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


def resolve_hooks_dir(repo_root: Path) -> Path:
    """Resolve the effective hooks dir via ``git rev-parse --git-path hooks``.

    Honors ``core.hooksPath`` (returned verbatim, relative to ``repo_root``,
    when set) and a linked worktree's shared common hooks dir (returned
    already absolute in that case). ``git rev-parse`` prints the path
    relative to the CURRENT directory otherwise, so a relative result is
    joined onto ``repo_root`` (the ``cwd`` this runs with) rather than the
    process's own unrelated working directory.
    """
    hooks_dir = Path(_git_out(repo_root, "rev-parse", "--git-path", "hooks"))
    if hooks_dir.is_absolute():
        return hooks_dir
    return repo_root / hooks_dir


#: ``git config --show-scope`` scopes at which a ``core.hooksPath`` is private to
#: THIS repository. Any other scope (``global``/``system``/``command``) names a
#: directory that every repository the user has would also run hooks from.
_REPO_PRIVATE_CONFIG_SCOPES = frozenset({"local", "worktree"})


def _hooks_path_scope(repo_root: Path) -> str | None:
    """The config scope that sets ``core.hooksPath``, or ``None`` when it is unset.

    ``git config --get core.hooksPath`` alone also returns a global/system
    value, indistinguishable from a repository-local one; ``--show-scope``
    prefixes the winning entry with its scope. An unparsable answer (a git
    older than 2.26 rejects the flag) reports ``"unknown"`` so the caller fails
    closed rather than assuming the path is repository-private.
    """
    result = subprocess.run(
        ["git", "config", "--show-scope", "--get", "core.hooksPath"],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode == 1:
        return None
    if result.returncode != 0:
        return "unknown"
    scope, _sep, value = result.stdout.partition("\t")
    return scope.strip() if value.strip() else None


def _working_tree_roots(repo_root: Path) -> list[Path]:
    """The working trees whose contents a hooks dir must not live in."""
    roots = [Path(_git_out(repo_root, "rev-parse", "--show-toplevel")).resolve()]
    common = Path(_git_out(repo_root, "rev-parse", "--git-common-dir"))
    if not common.is_absolute():
        common = repo_root / common
    roots.append(common.resolve().parent)
    return roots


def installable_hooks_dir(repo_root: Path) -> tuple[Path | None, str]:
    """Resolve the hooks dir to install into, or ``(None, reason)`` to skip.

    Installs only into a real hooks directory that is NOT inside a working
    tree: a user-owned tracked hooks dir (husky ``.husky``, ``.githooks``)
    must never be written to (it dirties the checkout and spreads to
    collaborators), a configured ``core.hooksPath`` that is not an
    existing directory (``/dev/null``, a typo) is never created, and a
    ``core.hooksPath`` set at global/system/command scope is never written
    (its hooks would then fire in every repository the user has).
    """
    hooks_dir = resolve_hooks_dir(repo_root)
    scope = _hooks_path_scope(repo_root)
    if scope is not None:
        if scope not in _REPO_PRIVATE_CONFIG_SCOPES:
            return None, (f"core.hooksPath ({hooks_dir}) is set at {scope} scope, so its hooks run in every repository, not just this one")
        if not hooks_dir.is_dir():
            return None, f"core.hooksPath resolves to {hooks_dir}, which is not a directory"
        resolved = hooks_dir.resolve()
        common_git_dir = Path(_git_out(repo_root, "rev-parse", "--git-common-dir"))
        if not common_git_dir.is_absolute():
            common_git_dir = repo_root / common_git_dir
        in_git_dir = resolved.is_relative_to(common_git_dir.resolve())
        if not in_git_dir and any(resolved.is_relative_to(root) for root in _working_tree_roots(repo_root)):
            return None, f"core.hooksPath resolves to {hooks_dir}, which is inside the working tree"
    return hooks_dir, ""


def is_repository_hooks_dir(repo_root: Path, hooks_dir: Path) -> bool:
    """True iff ``hooks_dir`` is the repository's own ``<git-common-dir>/hooks``.

    Any other hooks directory is one a ``core.hooksPath`` names, which other
    repositories may share: a hook found there may be another repository's, so
    an installer must not replace it (#8436 review). The repository's own
    directory holds only this repository's hooks.
    """
    common_dir = Path(_git_out(repo_root, "rev-parse", "--git-common-dir"))
    if not common_dir.is_absolute():
        common_dir = repo_root / common_dir
    return hooks_dir.resolve() == (common_dir / "hooks").resolve()
