"""Non-vacuity for gates that walk a source root: compare the walk with git, not with a number.

A gate that scans ``src/**/*.py`` must prove its walk still reads the tree, or a
broken glob or a moved root passes on zero files. A count floor ("at least N
files scanned") proved that badly: it went red when files were legitimately
deleted, and it stayed green when the walk lost a whole subtree as long as the
total stayed above the number.

This module states the property directly: every git-tracked ``*.py`` file under
the gate's root is in the scanned set, except the files the gate declares it
excludes, and no declared exclusion is scanned. Files the walk sees that git
does not track (a local scratch file) are tolerated; a clean checkout has none.
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable, Iterable
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def tracked_files(root: Path, *, suffix: str, repo_root: Path = REPO_ROOT) -> frozenset[Path]:
    """Every *suffix* file git tracks under *root* that exists on disk, as resolved paths.

    A tracked file deleted in the working tree is left out, so it is not blamed on the walker.
    """
    rel = root.resolve().relative_to(repo_root.resolve()).as_posix()
    listed = subprocess.run(
        ["git", "-C", str(repo_root), "ls-files", "-z", "--", rel],
        check=True,
        capture_output=True,
    ).stdout
    paths = (repo_root / raw.decode("utf-8") for raw in listed.split(b"\0") if raw)
    return frozenset(path.resolve() for path in paths if path.suffix == suffix and path.is_file())


def tracked_python_files(root: Path, *, repo_root: Path = REPO_ROOT) -> frozenset[Path]:
    """Every ``*.py`` file git tracks under *root* that exists on disk, as resolved paths."""
    return tracked_files(root, suffix=".py", repo_root=repo_root)


def scan_coverage_gaps(
    scanned: Iterable[Path],
    tracked: Iterable[Path],
    *,
    excluded: Callable[[Path], bool] = lambda _path: False,
) -> tuple[list[Path], list[Path]]:
    """``(missed, wrongly_scanned)``: tracked files the walk skipped, and declared exclusions it read."""
    seen = {path.resolve() for path in scanned}
    tracked_set = set(tracked)
    missed = sorted(path for path in tracked_set - seen if not excluded(path))
    wrongly_scanned = sorted(path for path in seen & tracked_set if excluded(path))
    return missed, wrongly_scanned


def scan_coverage_shortfall(
    scanned: Iterable[Path],
    root: Path,
    *,
    excluded: Callable[[Path], bool] = lambda _path: False,
    repo_root: Path = REPO_ROOT,
) -> list[str]:
    """What *scanned* fails to cover under *root* (empty when it holds every tracked ``*.py`` but the exclusions)."""
    tracked = tracked_python_files(root, repo_root=repo_root)
    if not tracked:
        return [f"git tracks no *.py file under {root}; the gate's root is wrong"]
    missed, wrongly_scanned = scan_coverage_gaps(scanned, tracked, excluded=excluded)

    def rel(path: Path) -> str:
        return path.relative_to(repo_root.resolve()).as_posix()

    shortfall: list[str] = []
    if missed:
        shortfall.append(f"the walk under {rel(root.resolve())} skipped {len(missed)} tracked file(s), e.g.: " + ", ".join(rel(p) for p in missed[:10]))
    if wrongly_scanned:
        shortfall.append("the walk read file(s) the gate declares excluded: " + ", ".join(rel(p) for p in wrongly_scanned[:10]))
    return shortfall


def assert_scan_covers_tracked(
    scanned: Iterable[Path],
    root: Path,
    *,
    excluded: Callable[[Path], bool] = lambda _path: False,
    repo_root: Path = REPO_ROOT,
) -> None:
    """Fail unless *scanned* holds every tracked ``*.py`` under *root* except the declared exclusions."""
    shortfall = scan_coverage_shortfall(scanned, root, excluded=excluded, repo_root=repo_root)
    assert not shortfall, "; ".join(shortfall)
