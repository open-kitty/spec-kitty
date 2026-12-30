"""Tests for T040 / FR-011 (F-10): tracker_refs field on WPMetadata.

Covers:
- Backward compatibility — WP frontmatter without ``tracker_refs`` still loads.
- Field present and populated round-trips correctly.
- Legacy scalar-string form is normalised to a list.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]


from specify_cli.frontmatter import write_frontmatter
from specify_cli.status.wp_metadata import WPMetadata, read_wp_frontmatter
from tests._support.status_seed import start_ledger


def _mission_tasks_dir(tmp_path: Path) -> Path:
    """The ``tasks/`` directory of a Mission with a ledger."""
    tasks_dir = tmp_path / "kitty-specs" / "refs" / "tasks"
    tasks_dir.mkdir(parents=True)
    (tasks_dir.parent / "meta.json").write_text('{"mission_id": "01K2REFS000000000000000001"}', encoding="utf-8")
    start_ledger(tasks_dir.parent)
    return tasks_dir


def _make_wp_file(path: Path, **extra: object) -> None:
    """Create a minimal WP frontmatter file under ``path``."""
    body = "## Activity Log\n"
    fm: dict[str, object] = {
        "work_package_id": "WP01",
        "title": "test wp",
        "dependencies": [],
        **extra,
    }
    write_frontmatter(path, fm, body)


# ---------------------------------------------------------------------------
# Backward compatibility
# ---------------------------------------------------------------------------


class TestBackwardCompatibility:
    def test_wp_without_tracker_refs_loads(self, tmp_path: Path) -> None:
        wp_file = _mission_tasks_dir(tmp_path) / "WP01.md"
        _make_wp_file(wp_file)

        meta, _ = read_wp_frontmatter(wp_file)

        assert meta.work_package_id == "WP01"
        # Default factory ⇒ empty list, NOT None.
        assert meta.tracker_refs == []

    def test_default_via_constructor(self) -> None:
        meta = WPMetadata(work_package_id="WP02")
        assert meta.tracker_refs == []


# ---------------------------------------------------------------------------
# Field accepted and persisted
# ---------------------------------------------------------------------------


class TestTrackerRefsField:
    def test_field_populated_loads(self, tmp_path: Path) -> None:
        wp_file = _mission_tasks_dir(tmp_path) / "WP01.md"
        _make_wp_file(wp_file, tracker_refs=["#1298", "JIRA-123"])

        meta, _ = read_wp_frontmatter(wp_file)

        assert meta.tracker_refs == ["#1298", "JIRA-123"]

    def test_legacy_scalar_string_normalised(self, tmp_path: Path) -> None:
        """Older WPs may have stored tracker_refs as a comma-separated string."""
        meta = WPMetadata.model_validate(
            {
                "work_package_id": "WP03",
                "tracker_refs": "#1298, JIRA-123",
            }
        )
        assert meta.tracker_refs == ["#1298", "JIRA-123"]

    def test_update_preserves_other_fields(self) -> None:
        meta = WPMetadata(
            work_package_id="WP04",
            requirement_refs=["FR-001"],
        )
        updated = meta.update(tracker_refs=["#42"])
        assert updated.tracker_refs == ["#42"]
        assert updated.requirement_refs == ["FR-001"]
        # original is immutable
        assert meta.tracker_refs == []
