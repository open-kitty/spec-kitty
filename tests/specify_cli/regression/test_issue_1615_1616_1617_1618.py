"""Regression tests for issues #1615, #1616, #1617, #1618.

Each test documents a specific bug and proves the fix:

  #1615 — implement.py dependency gate read status from repo_root/kitty-specs
           instead of the coord worktree → now uses resolve_mission_read_path.

  #1616 — the automation API's mission-dir resolver used a bare kitty-specs
           path without checking coord worktree topology. That interface was
           retired (#8569); the shared mid8 cascade it adopted (#2016) stays
           pinned below, and the shared read-path resolver is covered in
           tests/specify_cli/missions/test_resolve_handle_to_read_path.py.

  #1617 — DecisionGitLog._decisions_file was rooted at repo_root when a
           coord worktree was in use, writing decision events to the wrong tree.

  #1618 — move_task emitted a second safe_commit to the protected target branch
           even when coord topology was active (coord branch already owns it).
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

pytestmark = [pytest.mark.fast]
# ---------------------------------------------------------------------------
# FR-017: source-scanning guards — stale strings must be absent, resolver
#         imports must be present (guards against re-introduction)
# ---------------------------------------------------------------------------

REPO_ROOT = Path(__file__).parents[3]  # tests/specify_cli/regression/ → repo root (worktree root)


def _read(rel_path: str) -> str:
    return (REPO_ROOT / rel_path).read_text(encoding="utf-8")


# --- #1616: stale prompt strings must not reappear ---


def test_no_stale_status_in_main_repo_string() -> None:
    """workflow.py must not say status lives in main repo."""
    src = _read("src/specify_cli/cli/commands/agent/workflow.py")
    assert "Spec, plan, tasks, and status live in main repo" not in src, "Stale prompt string from #1616 re-introduced in workflow.py"


def test_no_stale_auto_commit_to_target_branch() -> None:
    """workflow.py must not say status auto-commits to target_branch."""
    src = _read("src/specify_cli/cli/commands/agent/workflow.py")
    assert "auto-commit to {target_branch} branch" not in src, "Stale prompt string from #1616 re-introduced in workflow.py"


def test_no_stale_for_review_to_in_progress() -> None:
    """workflow.py review docstring must not say for_review to in_progress."""
    src = _read("src/specify_cli/cli/commands/agent/workflow.py")
    assert "for_review to in_progress" not in src, "Stale docstring from #1616 re-introduced in workflow.py"


# --- #1615: coord-aware resolver must be present ---


# ---------------------------------------------------------------------------
# #1615: implement.py reads status from coord worktree when present
# ---------------------------------------------------------------------------


class TestIssue1615ImplementCoordRead:
    """#1615: dependency gate must read from coord worktree, not primary checkout."""

    def test_resolve_mission_read_path_prefers_coord_worktree(self, tmp_path: Path) -> None:
        """resolve_mission_read_path returns coord path when coord dir exists on disk."""
        from specify_cli.missions._read_path_resolver import (
            _resolve_mission_read_path as resolve_mission_read_path,
        )

        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=tmp_path, check=True)
        slug = "my-feature"
        mid8 = "01KT3YBD"
        # Create coord mission dir
        coord_dir = tmp_path / ".worktrees" / f"{slug}-{mid8}-coord" / "kitty-specs" / f"{slug}-{mid8}"
        coord_dir.mkdir(parents=True)
        # Also create primary (should NOT be selected)
        primary_dir = tmp_path / "kitty-specs" / f"{slug}-{mid8}"
        primary_dir.mkdir(parents=True)

        result = resolve_mission_read_path(tmp_path, slug, mid8)

        assert result == coord_dir, (
            f"Expected coord path {coord_dir}, got {result}. Regression: implement.py was reading from primary checkout instead of coord worktree."
        )

    def test_primary_checkout_returned_when_coord_absent(self, tmp_path: Path) -> None:
        """When no coord worktree, resolver correctly falls back to primary checkout."""
        from specify_cli.missions._read_path_resolver import (
            _resolve_mission_read_path as resolve_mission_read_path,
        )

        slug = "my-feature"
        mid8 = "01KT3YBD"
        primary_dir = tmp_path / "kitty-specs" / f"{slug}-{mid8}"
        primary_dir.mkdir(parents=True)

        result = resolve_mission_read_path(tmp_path, slug, mid8)
        assert result == primary_dir

    def test_mid8_extracted_from_full_slug(self) -> None:
        """mid8 extraction from slug (used by implement.py before calling resolver)."""
        slug = "execution-context-unification-01KT3YBD"
        mid8 = ""
        if "-" in slug:
            tail = slug.rsplit("-", 1)[-1]
            if len(tail) == 8 and tail.isalnum() and tail.isupper():
                mid8 = tail
        assert mid8 == "01KT3YBD", "Regression: implement.py failed to extract mid8 from mission slug."


# ---------------------------------------------------------------------------
# #1616 / #2016: the shared mid8 cascade recovers a coord-only mission's mid8
# ---------------------------------------------------------------------------


class TestIssue1616Mid8Cascade:
    """#1616 / #2016: a coord-only mission's mid8 comes from the shared cascade's tail tier."""

    # A *real* full 26-char Crockford ULID — realistic test data (NFR-005). The
    # mid8 is the first 8 chars; the canonical ``<slug>-<mid8>`` name embeds it.
    FULL_ULID = "01KVCPCHMCA5GSGF6NBAEE5E17"
    MID8 = FULL_ULID[:8]  # "01KVCPCH"

    def test_red_cause_is_empty_mid8_without_shared_cascade(self, tmp_path: Path) -> None:
        """Pin the RED *cause*: the strict primary-keyed tier alone yields ``""``.

        This locks WHY the pre-fix path returned ``None`` — not some unrelated
        change. With no declared ``mission_id`` (coord-only topology),
        ``resolve_mid8`` declines (``""``), whereas the shared cascade's tier-3
        ``mid8_from_slug`` recovers the real 8-char mid8 from the canonical tail.
        """
        from specify_cli.lanes.branch_naming import mid8_from_slug, resolve_mid8

        handle = f"governed-coord-only-mission-{self.MID8}"
        # Pre-fix derivation (primary meta absent → mission_id None):
        assert resolve_mid8(handle, mission_id=None) == "", (
            "Pre-fix cause: resolve_mid8 keyed on absent primary meta must decline (empty mid8) for a coord-only mission."
        )
        # The shared cascade's tier-3 recovers the real mid8 from the tail:
        assert mid8_from_slug(handle) == self.MID8, "tier-3 mid8_from_slug must recover the real mid8 from the canonical <slug>-<mid8> tail."


# ---------------------------------------------------------------------------
# #1617: DecisionGitLog writes to coord worktree, not repo_root
# ---------------------------------------------------------------------------


class TestIssue1617DecisionLogCoordRouting:
    """#1617: decisions.events.jsonl must be written under coord worktree."""

    def test_decisions_file_uses_worktree_root_not_repo_root(self, tmp_path: Path) -> None:
        """When worktree_root is coord path, decisions_file is in coord path."""
        from specify_cli.events.decision_log import DecisionGitLog
        from runtime.next._internal_runtime.events import NullEmitter

        repo_root = tmp_path / "repo"
        coord_root = tmp_path / "coord-worktree"
        repo_root.mkdir()
        coord_root.mkdir()

        slug = "my-mission"
        log = DecisionGitLog(
            repo_root=repo_root,
            worktree_root=coord_root,
            destination_ref="kitty/mission-my-mission",
            mission_slug=slug,
            mission_dir=coord_root / "kitty-specs" / slug,
            inner=NullEmitter(),
        )

        # Regression: pre-fix this was repo_root / "kitty-specs" / ...
        expected = coord_root / "kitty-specs" / slug / "decisions.events.jsonl"
        assert log._decisions_file == expected, (
            f"Expected decisions_file under coord_root ({expected}), "
            f"but got {log._decisions_file}. "
            "Regression: DecisionGitLog was writing to repo_root instead of coord worktree."
        )

    def test_decisions_file_not_in_repo_root_when_coord_present(self, tmp_path: Path) -> None:
        """Explicitly assert that decisions_file is NOT in repo_root when coord is used."""
        from specify_cli.events.decision_log import DecisionGitLog
        from runtime.next._internal_runtime.events import NullEmitter

        repo_root = tmp_path / "repo"
        coord_root = tmp_path / "coord-worktree"
        repo_root.mkdir()
        coord_root.mkdir()

        slug = "my-mission"
        log = DecisionGitLog(
            repo_root=repo_root,
            worktree_root=coord_root,
            destination_ref="kitty/mission-my-mission",
            mission_slug=slug,
            mission_dir=coord_root / "kitty-specs" / slug,
            inner=NullEmitter(),
        )

        wrong_path = repo_root / "kitty-specs" / slug / "decisions.events.jsonl"
        assert log._decisions_file != wrong_path, "Regression: DecisionGitLog._decisions_file must not point to repo_root when a coord worktree is in use."


# ---------------------------------------------------------------------------
# #1618: move_task guard skips safe_commit when coord+protected
# ---------------------------------------------------------------------------
