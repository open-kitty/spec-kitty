"""Worktree and Mission branch status for ``verify-setup`` and diagnostics.

The per-Mission-Type file manifest that once lived here read the pre-4.0
``.kittify/missions/<type>/`` catalogue, which nothing writes now; it was retired
with Operation Afterimage R3.
"""

from specify_cli.core.constants import KITTY_SPECS_DIR
from specify_cli.missions._read_path_resolver import candidate_feature_dir_for_mission
from pathlib import Path
from typing import Any
import subprocess


class WorktreeStatus:
    """Manages worktree and feature branch status."""

    def __init__(self, repo_root: Path):
        self.repo_root = repo_root

    def _get_features_from_branches(self) -> set[str]:
        """Return feature names discovered from local git branches."""
        try:
            result = subprocess.run(
                ["git", "branch", "-a"],
                cwd=self.repo_root,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=True,
            )
        except subprocess.CalledProcessError:
            return set()
        from specify_cli.lanes.branch_naming import parse_mission_slug_from_branch

        features = set()
        for line in result.stdout.split("\n"):
            stripped = line.strip().replace("* ", "")
            if not stripped or stripped.startswith("remotes/"):
                continue
            # Canonical mission/lane branches (``kitty/mission-…``) carry the
            # slug in either legacy ``NNN-slug`` or mid8-era ``<slug>-<mid8>``
            # form. Route through the dual-era parser so mid8 missions are
            # discovered too — the old ``branch[0].isdigit()`` test silently
            # excluded every mid8 branch (#1860 class).
            parsed = parse_mission_slug_from_branch(stripped)
            if parsed is not None:
                features.add(parsed.slug)
                continue
            # Legacy bare feature branch (``NNN-slug``, no ``kitty/mission-``).
            branch = stripped.split("/")[-1]
            if branch and branch[0].isdigit() and "-" in branch:
                features.add(branch)
        return features

    def get_all_features(self) -> list[str]:
        """Get all feature branches and directories."""
        features = self._get_features_from_branches()

        # Get features from kitty-specs
        mission_specs = self.repo_root / KITTY_SPECS_DIR
        if mission_specs.exists():
            for feature_dir in mission_specs.iterdir():
                if feature_dir.is_dir() and feature_dir.name[0].isdigit() and "-" in feature_dir.name:
                    features.add(feature_dir.name)

        return sorted(list(features))

    def _check_branch_exists(self, feature: str) -> bool:
        """Return True if the local branch ref exists."""
        try:
            result = subprocess.run(
                ["git", "show-ref", f"refs/heads/{feature}"],
                cwd=self.repo_root,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            return result.returncode == 0
        except subprocess.CalledProcessError:
            return False

    def _check_branch_merged(self, feature: str) -> bool:
        """Return True if the branch has been merged into the primary branch."""
        try:
            from specify_cli.core.git_ops import resolve_primary_branch

            primary = resolve_primary_branch(self.repo_root)
            result = subprocess.run(
                ["git", "branch", "--merged", primary],
                cwd=self.repo_root,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=True,
            )
            return feature in result.stdout
        except subprocess.CalledProcessError:
            return False

    @staticmethod
    def _determine_feature_state(status: dict) -> str:
        """Derive the lifecycle state label from collected status flags."""
        if not status["branch_exists"] and not status["artifacts_in_main"]:
            return "not_started"
        if status["branch_merged"] and status["artifacts_in_main"]:
            return "merged"
        if status["worktree_exists"] or status["artifacts_in_worktree"]:
            return "in_development"
        if status["branch_exists"] and not status["worktree_exists"]:
            return "ready_to_merge"
        if not status["branch_exists"] and status["artifacts_in_main"]:
            return "merged"  # branch deleted after merge
        return "unknown"

    def get_feature_status(self, feature: str) -> dict[str, Any]:
        """Get comprehensive status for a feature."""
        status: dict[str, Any] = {
            "name": feature,
            "branch_exists": self._check_branch_exists(feature),
            "branch_merged": False,
            "worktree_exists": False,
            "worktree_path": None,
            "artifacts_in_main": [],
            "artifacts_in_worktree": [],
            "last_activity": None,
            "state": "unknown",
        }

        if status["branch_exists"]:
            status["branch_merged"] = self._check_branch_merged(feature)

        worktree_path = self.repo_root / ".worktrees" / feature
        if worktree_path.exists():
            status["worktree_exists"] = True
            status["worktree_path"] = str(worktree_path)

        # WP09/FR-001 (kind-correct): lists top-level ``*.md`` files (spec/
        # plan/tasks/research/data-model) — all PRIMARY-partition kinds that
        # co-resolve to the same dir. Route through the seam on
        # ``PRIMARY_METADATA`` rather than the kind-blind resolver (NFR-001).
        from mission_runtime import MissionArtifactKind, placement_seam

        main_artifacts_path = placement_seam(self.repo_root, feature).read_dir(MissionArtifactKind.PRIMARY_METADATA)
        if main_artifacts_path.exists():
            status["artifacts_in_main"] = [a.name for a in main_artifacts_path.glob("*.md")]

        if status["worktree_exists"]:
            wt_artifacts = candidate_feature_dir_for_mission(worktree_path, feature)
            if wt_artifacts.exists():
                status["artifacts_in_worktree"] = [a.name for a in wt_artifacts.glob("*.md")]

        status["state"] = self._determine_feature_state(status)
        return status

    def get_worktree_summary(self) -> dict[str, int]:
        """Get summary counts of worktree states."""
        features = self.get_all_features()
        summary = {"total_features": len(features), "active_worktrees": 0, "merged_features": 0, "in_development": 0, "not_started": 0}

        for feature in features:
            status = self.get_feature_status(feature)
            if status["worktree_exists"]:
                summary["active_worktrees"] += 1
            if status["state"] == "merged":
                summary["merged_features"] += 1
            elif status["state"] == "in_development":
                summary["in_development"] += 1
            elif status["state"] == "not_started":
                summary["not_started"] += 1

        return summary
