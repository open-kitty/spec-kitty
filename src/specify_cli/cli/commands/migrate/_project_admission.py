"""Write admission after canonical migration project discovery."""

from pathlib import Path

from kernel.git_topology import git_toplevel_uncached
from kernel.resolution import resolve_rejecting_loops


def admit_migration_project_root(repo_root: Path) -> Path:
    """Validate the discovered scope before creating Git metadata.

    A Git metadata operation needs fresh repository authority: the discovered
    root must be a repository working-tree root, even when the operator
    supplied an override.
    """
    root = resolve_rejecting_loops(repo_root)
    observed = git_toplevel_uncached(root)
    if observed != root:
        raise RuntimeError(f"Cannot authorize migration: {root} is not a repository working-tree root.")
    return observed
