"""Regression: mission-state repair anchors on the PRIMARY checkout (#2320).

``doctor mission-state --fix`` is a repo-level canonicalization. When it is
invoked from inside a worktree (a coordination or lane worktree), the raw
invocation root points at that worktree. Before the #2320 fold, ``repair_repo``
operated on whatever checkout it was handed: it repaired the worktree's copy,
left the PRIMARY checkout's copy as it was (so a follow-up ``--audit``, which
reads the primary, reported the same finding), and left uncommitted changes in
a coordination worktree that should never have been mutated.

The fix re-anchors ``repair_repo`` to the canonical primary main-checkout via
the single worktree-pointer parser, so repair always targets the primary
``kitty-specs/<slug>`` and never touches ``.worktrees/``.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from specify_cli.migration.mission_state import repair_repo

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

_MISSION_ID = "01KWNP7Q8R9TVWXY2Z3A4B5C00"
_SLUG = "decompose-merge-god-module"


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def _seed_mission(root: Path) -> Path:
    """Seed a Mission whose ``meta.json`` carries the legacy ``change_mode`` the repair removes."""
    mission = root / "kitty-specs" / _SLUG
    mission.mkdir(parents=True)
    (mission / "meta.json").write_text(
        json.dumps(
            {
                "mission_slug": _SLUG,
                "mission_id": _MISSION_ID,
                "mission_type": "software-dev",
                "target_branch": "main",
                "created_at": "2026-07-03T10:00:00+00:00",
                "change_mode": "regular",
            }
        ),
        encoding="utf-8",
    )
    return mission


def _make_primary_with_coord_worktree(tmp_path: Path) -> tuple[Path, Path]:
    """Return (primary_mission_dir, coord_worktree_root) for a repo whose Mission needs a repair."""
    primary = tmp_path / "primary"
    primary.mkdir()
    _git(primary, "init", "-q", "-b", "main")
    _git(primary, "config", "user.email", "repair-test@spec-kitty.test")
    _git(primary, "config", "user.name", "repair test")
    primary_mission = _seed_mission(primary)
    _git(primary, "add", ".")
    _git(primary, "commit", "-q", "-m", "baseline")

    coord = tmp_path / f"{_SLUG}-coord"
    _git(primary, "worktree", "add", "-q", "-b", f"kitty/mission-{_SLUG}-coord", str(coord))
    return primary_mission, coord


def test_repair_from_worktree_repairs_the_primary_checkout(tmp_path: Path) -> None:
    """M1: invoked from a worktree, --fix must repair the PRIMARY copy, not the worktree's."""
    primary_mission, coord = _make_primary_with_coord_worktree(tmp_path)

    # Invoke exactly as a CWD-inside-a-worktree run resolves the root.
    repair_repo(coord, allow_dirty=True)

    assert "change_mode" not in json.loads((primary_mission / "meta.json").read_text(encoding="utf-8"))


def test_repair_from_worktree_leaves_coord_worktree_clean(tmp_path: Path) -> None:
    """M2: --fix must not write into the coordination worktree it was invoked from."""
    _primary_mission, coord = _make_primary_with_coord_worktree(tmp_path)
    coord_mission = coord / "kitty-specs" / _SLUG
    coord_meta_before = (coord_mission / "meta.json").read_text(encoding="utf-8")

    repair_repo(coord, allow_dirty=True)

    porcelain = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=coord,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    assert porcelain.strip() == "", f"repair must not dirty the coord worktree; porcelain: {porcelain!r}"
    assert (coord_mission / "meta.json").read_text(encoding="utf-8") == coord_meta_before
    # Belt-and-suspenders: no quarantine/manifest artifacts leaked into the worktree.
    assert not (coord / ".kittify").exists()
