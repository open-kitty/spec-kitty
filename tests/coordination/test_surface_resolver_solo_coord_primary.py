"""Solo PR-bound coord Mission (#2533): reads and writes name the same surface before the first write.

A solo (no-lanes) PR-bound ``--start-branch`` Mission runs on ``MissionTopology.COORD`` although no lane
worktree will ever write to its coordination branch. Its coordination worktree root exists, its Mission
directory in there does not yet. Reads name the coordination branch then and the coordination worktree as
soon as it holds the Mission directory, and the STATUS write target is the coordination branch throughout,
so a read never names a checkout the write does not.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from mission_runtime import MissionArtifactKind, placement_seam
from specify_cli.coordination.surface_resolver import (
    resolve_status_surface,
    resolve_status_surface_with_anchor,
)
from specify_cli.coordination.workspace import CoordinationWorkspace
from specify_cli.status.read_surface import StatusReadSource, resolve_status_read
from specify_cli.missions._create import coordination_branch_name

pytestmark = [pytest.mark.unit, pytest.mark.git_repo]

# Production-shaped identity (Mission Identity Model 083+): a real 26-char ULID.
_MISSION_ID = "01KTDVJ2N8VZ0A5C1XKJH0Q9RB"
_MID8 = _MISSION_ID[:8]
_SLUG = f"solo-pr-bound-coord-mission-{_MID8}"
_TARGET_BRANCH = "main"
# The canonical naming seam (FR-010, no hand-rolled grammar).
_COORD_BRANCH = coordination_branch_name(_SLUG, _MISSION_ID)


def _git(repo_root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo_root), *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "repo"
    r.mkdir()
    _git(r, "init", "-q", "-b", _TARGET_BRANCH)
    _git(r, "config", "user.email", "solo-coord@example.test")
    _git(r, "config", "user.name", "Solo Coord Primary")
    _git(r, "config", "commit.gpgsign", "false")
    (r / ".kittify").mkdir()
    (r / ".kittify" / "config.yaml").write_text("agents:\n  available:\n    - claude\n", encoding="utf-8")
    return r


def _build_solo_pr_bound_coord_mission(repo_root: Path) -> Path:
    """Mint a solo PR-bound COORD-topology mission with a legitimately empty
    coordination worktree: no lanes, no coord-branch write ever happened.

    Mirrors the REAL create-time sequence (``core/mission_creation.py``):
    ``coordination_branch`` is minted off ``target_branch`` (#2581's frozen
    ``pr_bound -> COORD`` derivation) BEFORE the coord worktree is ever
    materialized, and the primary checkout commits ``meta.json`` +
    ``kitty-specs/<slug>/`` on ``target_branch`` — the coordination branch
    never receives a corresponding write. Returns the PRIMARY mission dir.
    """
    primary_dir = repo_root / "kitty-specs" / _SLUG
    primary_dir.mkdir(parents=True)
    meta: dict[str, object] = {
        "mission_id": _MISSION_ID,
        "mission_slug": _SLUG,
        "mission_type": "software-dev",
        "target_branch": _TARGET_BRANCH,
        "friendly_name": "Solo PR-bound coord mission",
        "topology": "coord",
        "coordination_branch": _COORD_BRANCH,
        "pr_bound": True,
    }
    (primary_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    _git(repo_root, "add", ".")
    _git(repo_root, "commit", "-q", "-m", "fixture: solo PR-bound coord mission")

    # Mint the coordination branch off the CURRENT target_branch tip (the real
    # ensure_coordination_branch contract) — it shares target_branch's commit
    # until something actually writes to it.
    _git(repo_root, "branch", _COORD_BRANCH)

    # Materialize the coord worktree ROOT only (mirrors BookkeepingTransaction
    # .acquire()'s CoordinationWorkspace.resolve() before append_event() ever
    # runs, and the existing coord-empty-warning fixture pattern) — the
    # kitty-specs/<slug> mission dir inside it is deliberately absent.
    coord_root = CoordinationWorkspace.worktree_path(repo_root, _SLUG, _MID8)
    coord_root.mkdir(parents=True)

    return primary_dir


def _coord_mission_dir(repo_root: Path) -> Path:
    mission_dir: Path = CoordinationWorkspace.worktree_path(repo_root, _SLUG, _MID8) / "kitty-specs" / _SLUG
    return mission_dir


def test_read_surface_names_the_coordination_branch_the_write_targets(repo: Path) -> None:
    primary_dir = _build_solo_pr_bound_coord_mission(repo)

    resolved = resolve_status_surface_with_anchor(repo, _SLUG)

    assert resolved.read_dir.resolve() == _coord_mission_dir(repo).resolve(), "the root checkout is not where this Mission's coordination files live"
    assert resolved.primary_anchor.resolve() == primary_dir.resolve()
    assert resolve_status_surface(repo, _SLUG).resolve() == (_coord_mission_dir(repo) / "status.events.jsonl").resolve()


def test_write_target_is_the_coordination_branch_before_the_first_write(repo: Path) -> None:
    """The STATUS write target is the coordination branch, whatever the worktree holds."""
    _build_solo_pr_bound_coord_mission(repo)

    target = placement_seam(repo, _SLUG).write_target(MissionArtifactKind.STATUS_STATE)

    assert target.ref == _COORD_BRANCH, f"write placement must keep resolving the coordination branch for COORD topology; got {target.ref!r}"


def test_read_tracks_write_once_coord_worktree_is_populated(repo: Path) -> None:
    """The answer reflects the disk: once the Mission directory exists, the read names the worktree itself."""
    _build_solo_pr_bound_coord_mission(repo)
    assert resolve_status_read(repo, _SLUG).source is StatusReadSource.COORD_BRANCH_REF

    coord_mission_dir = _coord_mission_dir(repo)
    coord_mission_dir.mkdir(parents=True)
    (coord_mission_dir / "acceptance-matrix.json").write_text("{}\n", encoding="utf-8")

    post_write = resolve_status_surface_with_anchor(repo, _SLUG)

    assert resolve_status_read(repo, _SLUG).source is StatusReadSource.COORD_WORKTREE
    assert post_write.read_dir.resolve() == coord_mission_dir.resolve(), (
        f"once the coord worktree is populated, reads must track it immediately (CoordState.MATERIALIZED) — got {post_write.read_dir}"
    )
