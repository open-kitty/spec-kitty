"""Tests for migration/backfill_identity.py — Subtask T060.

Covers:
- T060-5: backfill_wp_ids assigns work_package_id, wp_code, mission_id
- T060-6: backfill_wp_ids is idempotent (existing work_package_id not overwritten)
- T060-7: IDs are valid ULIDs (26-char Crockford base32 uppercase)
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from specify_cli.migration.backfill_identity import backfill_wp_ids

# ULID pattern: 26 chars, Crockford base32 (0-9A-HJKMNP-TV-Z), case-insensitive at read

pytestmark = [pytest.mark.unit, pytest.mark.fast]

_ULID_RE = re.compile(r"^[0-9A-HJKMNP-TV-Z]{26}$", re.IGNORECASE)


def _is_ulid(value: str) -> bool:
    return bool(_ULID_RE.match(value))


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _make_feature(tmp_path: Path, slug: str, wps: list[str] | None = None) -> Path:
    """Create a feature directory with meta.json and optional WP files."""
    feature_dir = tmp_path / "kitty-specs" / slug
    tasks_dir = feature_dir / "tasks"
    tasks_dir.mkdir(parents=True)

    meta = {"mission_slug": slug, "title": f"Feature {slug}"}
    with open(feature_dir / "meta.json", "w") as fh:
        json.dump(meta, fh, indent=2)

    for wp_name in wps or []:
        wp_file = tasks_dir / f"{wp_name}.md"
        wp_file.write_text(f"---\ntitle: {wp_name} Title\ndependencies: []\n---\n\n# {wp_name} body\n")

    return feature_dir


# ---------------------------------------------------------------------------
# backfill_wp_ids
# ---------------------------------------------------------------------------


class TestBackfillWpIds:
    def test_assigns_wp_ids(self, tmp_path: Path) -> None:
        """T060-5: work_package_id, wp_code, mission_id are written to each WP."""
        feature_dir = _make_feature(tmp_path, "001-alpha", wps=["WP01-core", "WP02-extras"])
        mission_id = "01MISSION000000000000000000"

        mapping = backfill_wp_ids(feature_dir, mission_id)

        assert "WP01" in mapping
        assert "WP02" in mapping
        assert _is_ulid(mapping["WP01"]), f"Not a ULID: {mapping['WP01']}"
        assert _is_ulid(mapping["WP02"]), f"Not a ULID: {mapping['WP02']}"

    def test_wp_code_and_mission_id_written(self, tmp_path: Path) -> None:
        """T060-5: wp_code and mission_id appear in frontmatter."""
        feature_dir = _make_feature(tmp_path, "001-alpha", wps=["WP01-core"])
        mission_id = "01MISSION000000000000000000"
        backfill_wp_ids(feature_dir, mission_id)

        from specify_cli.frontmatter import FrontmatterManager

        fm = FrontmatterManager()
        frontmatter, _ = fm.read(feature_dir / "tasks" / "WP01-core.md")
        assert frontmatter["wp_code"] == "WP01"
        assert frontmatter["mission_id"] == mission_id
        assert _is_ulid(frontmatter["work_package_id"])

    def test_idempotent_work_package_id(self, tmp_path: Path) -> None:
        """T060-6: Existing work_package_id is not overwritten."""
        feature_dir = _make_feature(tmp_path, "001-alpha", wps=["WP01-core"])
        mission_id = "01MISSION000000000000000000"
        mapping1 = backfill_wp_ids(feature_dir, mission_id)
        mapping2 = backfill_wp_ids(feature_dir, mission_id)
        assert mapping1["WP01"] == mapping2["WP01"]

    def test_no_tasks_dir(self, tmp_path: Path) -> None:
        """Returns empty dict when tasks/ does not exist."""
        feature_dir = tmp_path / "kitty-specs" / "001-alpha"
        feature_dir.mkdir(parents=True)
        mapping = backfill_wp_ids(feature_dir, "01MISSION000000000000000000")
        assert mapping == {}

    def test_body_preserved(self, tmp_path: Path) -> None:
        """Body content after frontmatter is preserved byte-for-byte."""
        feature_dir = _make_feature(tmp_path, "001-alpha", wps=["WP01-core"])
        wp_file = feature_dir / "tasks" / "WP01-core.md"

        # Read original body
        original_content = wp_file.read_text()
        # The body is after the closing ---
        parts = original_content.split("---\n", 2)
        original_body = parts[2] if len(parts) == 3 else ""

        backfill_wp_ids(feature_dir, "01MISSION000000000000000000")

        # Read new content
        new_content = wp_file.read_text()
        new_parts = new_content.split("---\n", 2)
        new_body = new_parts[2] if len(new_parts) == 3 else ""

        assert new_body == original_body

    def test_ids_are_unique(self, tmp_path: Path) -> None:
        """T060-7: Each WP receives a distinct ULID."""
        feature_dir = _make_feature(tmp_path, "001-alpha", wps=["WP01", "WP02", "WP03"])
        mapping = backfill_wp_ids(feature_dir, "01MISSION000000000000000000")
        ids = list(mapping.values())
        assert len(set(ids)) == len(ids), "Duplicate ULIDs assigned"
