"""EMPTY coordination worktree: the read names the coordination branch, and no warning is logged.

An empty coordination worktree is an ordinary state (#2533), not a split status: the Mission's status is one
ledger in the Events services, whichever checkout asks. The status read door therefore names the coordination
branch for it, and the path projection (``resolve_status_surface_with_anchor``) names the coordination Mission
directory, never the repository root checkout. The PRIMARY Mission directory stays the anchor.
"""

from __future__ import annotations

import json
import logging
import subprocess
from pathlib import Path

import pytest

from mission_runtime import MissionTopology
from specify_cli.coordination.surface_resolver import (
    resolve_status_surface_with_anchor,
)
from specify_cli.coordination.workspace import CoordinationWorkspace
from specify_cli.status.read_surface import StatusReadSource, resolve_status_read

from tests._factories.coord_mission import make_coord_mission

pytestmark = pytest.mark.git_repo

# Production-shaped identity (Mission Identity Model 083+): a real 26-char ULID.
MISSION_ID = "01KTDVHZKGCHCW6HQ4V577PNES"
MID8 = MISSION_ID[:8]
BARE_SLUG = "coord-empty-warning-mission"
SLUG_WITH_MID8 = f"{BARE_SLUG}-{MID8}"
COORD_BRANCH = f"kitty/mission-{SLUG_WITH_MID8}"

# A distinct solo-mission identity for the legitimate-empty case,
# so the two scenarios never share a fixture slug/branch.
SOLO_MISSION_ID = "01KTDVJ2N8VZ0A5C1XKJH0Q9RB"
SOLO_MID8 = SOLO_MISSION_ID[:8]
SOLO_SLUG = f"solo-pr-bound-coord-mission-{SOLO_MID8}"
SOLO_COORD_BRANCH = f"kitty/mission-{SOLO_SLUG}"

# The single named logger the resolver emits through (grep anchor for review).
_LOGGER_NAME = "specify_cli.coordination.surface_resolver"


def _git(repo_root: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo_root), *args],
        check=True,
        capture_output=True,
        text=True,
    )


def _init_repo(repo_root: Path) -> None:
    _git(repo_root, "init", "-q")
    _git(repo_root, "config", "user.email", "warn@example.test")
    _git(repo_root, "config", "user.name", "Coord Empty Warning")
    _git(repo_root, "commit", "--allow-empty", "-qm", "init")


def _write_meta(feature_dir: Path, **fields: object) -> None:
    feature_dir.mkdir(parents=True, exist_ok=True)
    (feature_dir / "meta.json").write_text(json.dumps(fields), encoding="utf-8")


def _materialise_coord_empty(
    repo_root: Path,
    slug: str,
    *,
    mission_id: str = MISSION_ID,
    coordination_branch: str = COORD_BRANCH,
    topology: str = "lanes_with_coord",
) -> Path:
    """Primary declares coord branch; coord worktree ROOT exists but is empty.

    ``topology`` defaults to the WITH-lanes shape (``lanes_with_coord`` — the
    true-positive warning scenario this module pins): the stored ``topology``
    field is written explicitly, matching the real post-083 production shape
    (``meta.json`` is authoritative — mirrors ``tests/mission_runtime/
    test_placement_seam.py``'s ``_build_mission``), rather than relying on the
    legacy no-stored-topology derivation path.

    Returns the PRIMARY Mission directory.
    """
    _init_repo(repo_root)
    primary_dir = repo_root / "kitty-specs" / slug
    _write_meta(
        primary_dir,
        mission_id=mission_id,
        coordination_branch=coordination_branch,
        topology=topology,
    )
    _git(repo_root, "branch", coordination_branch)
    mid8 = mission_id[:8]
    coord_root = CoordinationWorkspace.worktree_path(repo_root, slug, mid8)
    coord_root.mkdir(parents=True)  # materialised, NO mission dir inside
    return primary_dir


def _assert_names_the_coordination_branch(repo_root: Path, slug: str, *, branch: str, coord_dir: Path, primary_dir: Path, caplog: pytest.LogCaptureFixture) -> None:
    surface = resolve_status_read(repo_root, slug)
    with caplog.at_level(logging.WARNING, logger=_LOGGER_NAME):
        resolved = resolve_status_surface_with_anchor(repo_root, slug)

    assert surface.source is StatusReadSource.COORD_BRANCH_REF
    assert surface.ref == f"refs/heads/{branch}"
    assert surface.ledger_dir.resolve() == primary_dir.resolve(), "the ledger is named by the PRIMARY meta.json"
    assert resolved.read_dir.resolve() == coord_dir.resolve(), "an empty coordination worktree must not send readers to the repository root checkout"
    assert resolved.primary_anchor.resolve() == primary_dir.resolve()
    assert not [r for r in caplog.records if r.name == _LOGGER_NAME and r.levelno == logging.WARNING]


@pytest.mark.parametrize("slug", [BARE_SLUG, SLUG_WITH_MID8], ids=["bare", "slug-mid8"])
def test_coord_empty_with_lanes_names_the_coordination_branch(tmp_path: Path, slug: str, caplog: pytest.LogCaptureFixture) -> None:
    """A ``lanes_with_coord`` Mission with an empty coordination worktree, for both handle forms."""
    primary_dir = _materialise_coord_empty(tmp_path, slug, topology="lanes_with_coord")
    coord_dir = CoordinationWorkspace.worktree_path(tmp_path, slug, MID8) / "kitty-specs" / SLUG_WITH_MID8

    _assert_names_the_coordination_branch(tmp_path, slug, branch=COORD_BRANCH, coord_dir=coord_dir, primary_dir=primary_dir, caplog=caplog)


def test_coord_empty_solo_no_lanes_names_the_coordination_branch(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    """WP08 T031/T032: a solo (no-lanes) ``coord`` Mission takes the same quiet route."""
    primary_dir = _materialise_coord_empty(
        tmp_path,
        SOLO_SLUG,
        mission_id=SOLO_MISSION_ID,
        coordination_branch=SOLO_COORD_BRANCH,
        topology="coord",
    )
    coord_dir = CoordinationWorkspace.worktree_path(tmp_path, SOLO_SLUG, SOLO_MID8) / "kitty-specs" / SOLO_SLUG

    _assert_names_the_coordination_branch(tmp_path, SOLO_SLUG, branch=SOLO_COORD_BRANCH, coord_dir=coord_dir, primary_dir=primary_dir, caplog=caplog)


# ---------------------------------------------------------------------------
# T033/R6 (coord-artifact-single-home-01M3V4BE, #2533): a freshly created Mission.
# ---------------------------------------------------------------------------


def test_no_split_brain_warning_after_new_coord_create(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    """Create opens the coordination surface, so its reads name the coordination worktree and nothing warns."""
    coord = make_coord_mission(tmp_path, MissionTopology.LANES_WITH_COORD, via="core")
    CoordinationWorkspace.resolve(coord.repo_root, coord.mission_dir_name, coord.mid8)

    with caplog.at_level(logging.WARNING, logger=_LOGGER_NAME):
        resolved = resolve_status_surface_with_anchor(coord.repo_root, coord.mission_dir_name)

    warning_records = [r for r in caplog.records if r.name == _LOGGER_NAME and r.levelno == logging.WARNING]
    assert not warning_records, (
        "a freshly created coordination-routed mission must not trip the coord-empty "
        f"split-brain warning (#2533, R6). Records seen: {[(r.name, r.levelname, r.getMessage()) for r in warning_records]}"
    )
    assert resolved.read_dir.resolve() == coord.coord_mission_dir.resolve(), (
        f"a materialized coordination surface must resolve to the COORD dir, not fall back to PRIMARY. Got: {resolved.read_dir}"
    )
