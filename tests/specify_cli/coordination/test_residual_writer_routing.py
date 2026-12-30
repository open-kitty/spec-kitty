"""WP03 (coord-write-placement-closure-01KYCF83) — residual writer routing.

FR-003 / FR-006 / SC-006: ``bookkeeping_projection`` and ``bookkeeping_commit``
must derive their commit/target destinations through the
placement port (``kind_for_mission_file`` -> ``resolve_placement_only`` /
``placement_seam``) instead of an ambient ``feature_dir``/``branch``/HEAD
value. The squad's CAUTION: two of these writers were ALREADY seam-adopted in
*shape* (``target=CommitTarget(...)`` / an injected ``target``) before this
WP (the decision-log wrap was the other; it writes nothing since the runtime
decision-input mechanism was retired for 4.0.0) — the real delta is that the ambient value feeding that shape is now
REPLACED by a classifier-derived one. Each test below is red-for-the-right-
reason against the PRE-WP03 code: it asserts on the CLASSIFIED destination
while feeding a deliberately WRONG ambient value, so a writer that still
trusts the ambient value (the pre-fix behaviour) fails the assertion.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from mission_runtime import CommitTarget
from specify_cli.git.bookkeeping_commit import commit_merge_bookkeeping

pytestmark = [pytest.mark.unit, pytest.mark.fast]

# Production-shaped identifiers (DIRECTIVE_041): a real ULID mission_id and a
# realistic mission slug, never a placeholder like "m"/"foo".
_MISSION_ID = "01KTDVHZKGCHCW6HQ4V577PNES"
_MID8 = _MISSION_ID[:8]
_SLUG = "coord-residual-writer-routing-01KTDVHZ"
_COORD_BRANCH = f"kitty/mission-{_SLUG}-{_MID8}"
_TARGET_BRANCH = "release/3.2.6"


def _write_meta(repo_root: Path, *, coordination_branch: str | None, target_branch: str) -> Path:
    """Write a coord-topology ``meta.json`` for ``_SLUG`` under ``repo_root``."""
    mission_dir = repo_root / "kitty-specs" / _SLUG
    mission_dir.mkdir(parents=True, exist_ok=True)
    meta: dict[str, object] = {
        "mission_id": _MISSION_ID,
        "mission_slug": _SLUG,
        "target_branch": target_branch,
    }
    if coordination_branch is not None:
        meta["coordination_branch"] = coordination_branch
    (mission_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    return mission_dir


# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# T011 — bookkeeping_commit.py: the commit target is classifier-derived,
# ignoring a wrong ambient ``branch``.
# ---------------------------------------------------------------------------


class TestBookkeepingCommitRoutesThroughPlacementPort:
    def test_target_is_classifier_derived_not_ambient_branch(self, tmp_path: Path) -> None:
        _write_meta(tmp_path, coordination_branch=None, target_branch=_TARGET_BRANCH)

        # Deliberately WRONG ambient value the pre-fix code trusted verbatim
        # (``target=CommitTarget(ref=branch)`` — the CAUTION's "real delta").
        wrong_ambient_branch = "wrong-ambient-branch-not-target"

        captured: dict[str, object] = {}

        def _fake_safe_commit(**kwargs: object) -> None:
            captured.update(kwargs)

        with patch("specify_cli.git.bookkeeping_commit.safe_commit", side_effect=_fake_safe_commit):
            commit_merge_bookkeeping(
                repo_root=tmp_path,
                worktree_root=tmp_path,
                mission_slug=_SLUG,
                branch=wrong_ambient_branch,
                message="chore: bookkeeping",
                paths=(tmp_path / "kitty-specs" / _SLUG / "status.events.jsonl",),
            )

        target = captured["target"]
        assert isinstance(target, CommitTarget)
        assert target.ref == _TARGET_BRANCH, (
            "commit_merge_bookkeeping must derive its target through the "
            f"placement port ({_TARGET_BRANCH!r}), not the ambient branch "
            f"argument ({wrong_ambient_branch!r}) — got {target.ref!r}"
        )

    def test_unresolvable_mission_degrades_to_ambient_branch(self, tmp_path: Path) -> None:
        """No meta.json (bootstrap window) -> degrades to the caller-supplied
        ``branch`` fallback rather than raising."""
        ambient_branch = "kitty/mission-bootstrap-window"
        captured: dict[str, object] = {}

        def _fake_safe_commit(**kwargs: object) -> None:
            captured.update(kwargs)

        with patch("specify_cli.git.bookkeeping_commit.safe_commit", side_effect=_fake_safe_commit):
            commit_merge_bookkeeping(
                repo_root=tmp_path,
                worktree_root=tmp_path,
                mission_slug=_SLUG,
                branch=ambient_branch,
                message="chore: bookkeeping",
                paths=(tmp_path / "kitty-specs" / _SLUG / "status.events.jsonl",),
            )

        target = captured["target"]
        assert isinstance(target, CommitTarget)
        assert target.ref == ambient_branch

    def test_unresolvable_mission_with_no_branch_fallback_raises(self, tmp_path: Path) -> None:
        """No meta.json AND no ``branch`` degrade path -> the resolution error
        propagates instead of silently landing nowhere."""
        from mission_runtime import ActionContextError

        with pytest.raises(ActionContextError):
            commit_merge_bookkeeping(
                repo_root=tmp_path,
                worktree_root=tmp_path,
                mission_slug=_SLUG,
                message="chore: bookkeeping",
                paths=(tmp_path / "kitty-specs" / _SLUG / "status.events.jsonl",),
            )
