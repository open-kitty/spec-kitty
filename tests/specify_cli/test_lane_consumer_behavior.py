"""Behavior tests for the Lane sentinel consumers touched by #2675 (WP06).

WP05 promoted ``Lane.UNINITIALIZED`` to a real ``Lane`` StrEnum member, so
``Lane("uninitialized")`` now *succeeds* where it used to raise
``ValueError``. Several consumers had an ``except ValueError`` (or an
equality comparison against the pre-WP05 raw string sentinel) that silently
relied on that failure to mean "unseeded WP" -- those branches go dead once
WP05 lands, and every consumer already ``str(...)``-coerces the lane before
comparing it, so ``mypy`` cannot see the resulting behavior change. Only a
behavior test can.

Primary target (this ACTUALLY FLIPS after WP05 if the consumer isn't
updated -- the red-first spine; see the class module docstrings below for
the live-repro proof each test encodes):

1. ``coordination.status_transition.read_current_wp_state_transactional``
   (~:557): the ``except (ValueError, ...)`` used to return
   ``(Lane.GENESIS, None)``; the ``try`` now succeeds and would return
   ``(Lane.UNINITIALIZED, None)`` instead.

Secondary characterization (already correct both before AND after WP05 --
NOT the red-first spine, included for completeness):

2. ``core.worktree_topology._read_canonical_lane_or_default`` maps an
   unseeded WP to ``"planned"`` (StrEnum equality already covered this).
3. ``consolidation.done_bookkeeping._assert_merged_wps_landed`` (site-2)
   still treats an unseeded WP as NOT done (``Lane.UNINITIALIZED !=
   Lane.DONE``).
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest
import typer

from specify_cli.core.worktree_topology import _read_canonical_lane_or_default
from specify_cli.consolidation import done_bookkeeping as db
from specify_cli.status import Lane
from tests._support.status_seed import start_ledger
from tests.lane_test_utils import derive_mission_id

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True)


@pytest.fixture
def unseeded_mission_repo(tmp_path: Path) -> tuple[Path, Path, str]:
    """A real git repo with a created Mission that was not finalized.

    Its ledger holds no work package, which is the shape ``get_wp_lane``
    documents as producing ``Lane.UNINITIALIZED`` -- a WP that was never
    seeded via ``finalize-tasks``, distinct from a mission with no ledger (that path raises ``CanonicalStatusNotFoundError`` instead and is
    a different, already-covered contract).
    """
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "t@example.invalid")
    _git(repo, "config", "user.name", "Test")
    _git(repo, "config", "commit.gpgsign", "false")

    mission_slug = "lane-consumer-behavior-01KXTEST"
    feature_dir = repo / "kitty-specs" / mission_slug
    feature_dir.mkdir(parents=True)
    (feature_dir / "meta.json").write_text(json.dumps({"mission_id": derive_mission_id(mission_slug), "mission_slug": mission_slug}), encoding="utf-8")
    start_ledger(feature_dir)
    _git(repo, "add", "kitty-specs")
    _git(repo, "commit", "-q", "-m", "seed mission (not finalized)")

    return repo, feature_dir, mission_slug


# ---------------------------------------------------------------------------
# Primary target: the transactional read of a work package that never moved.
# ---------------------------------------------------------------------------


def test_transactional_read_reports_an_unseeded_wp_at_genesis(
    unseeded_mission_repo: tuple[Path, Path, str],
) -> None:
    """A work package the ledger never moved reads as ``Lane.GENESIS``, with no actor."""
    repo, feature_dir, mission_slug = unseeded_mission_repo

    from specify_cli.coordination.status_transition import (
        read_current_wp_state_transactional,
    )

    _state = read_current_wp_state_transactional(
        feature_dir=feature_dir,
        mission_slug=mission_slug,
        wp_id="WP01",
        repo_root=repo,
    )
    lane, actor = _state.lane, _state.actor

    assert lane == Lane.GENESIS
    assert actor is None


# ---------------------------------------------------------------------------
# Secondary characterization 3: worktree_topology unseeded -> planned.
# ---------------------------------------------------------------------------


def test_worktree_topology_unseeded_wp_reads_as_planned(
    unseeded_mission_repo: tuple[Path, Path, str],
) -> None:
    """Secondary characterization (NOT the red-first spine): already correct
    both before and after WP05 -- ``Lane.UNINITIALIZED`` compares equal to
    the legacy string sentinel via StrEnum equality either way. Included so
    the consumer's explicit ``Lane.UNINITIALIZED`` comparison (T052) stays
    pinned against a real ledger rather than only a mocked return value.
    """
    _repo, feature_dir, _mission_slug = unseeded_mission_repo

    assert _read_canonical_lane_or_default(feature_dir, "WP01", "planned") == "planned"


# ---------------------------------------------------------------------------
# Secondary characterization 4: done_bookkeeping site-2 -- still not done.
# ---------------------------------------------------------------------------


def test_assert_merged_wps_reached_done_treats_unseeded_wp_as_not_done(
    unseeded_mission_repo: tuple[Path, Path, str],
) -> None:
    """Secondary characterization (NOT the red-first spine): already correct
    both before and after WP05 -- ``Lane.UNINITIALIZED != Lane.DONE`` holds
    either way the comparison arrives (via the now-dead ``except
    ValueError`` before WP06, or via the direct equality check after).

    No resolver stub: the check reads through the one status read door
    (``resolve_status_read``, ADR 2026-11-06-2, #7277), which resolves the
    fixture's Mission directory.
    """
    repo, _feature_dir, mission_slug = unseeded_mission_repo

    with (
        patch.object(db.console, "print") as printed,
        pytest.raises(typer.Exit) as exc_info,
    ):
        db._assert_merged_wps_landed(repo, mission_slug, ["WP01"])

    assert exc_info.value.exit_code == 1
    # The exit must be the not-done verdict, not a read failure on the way there.
    output = "\n".join(str(call.args[0]) for call in printed.call_args_list)
    assert "does not show these merged work packages landed" in " ".join(output.split())
    assert "Offending WPs: WP01=uninitialized" in output
