"""The status emit pipeline writes no lane to WP frontmatter (event log is sole authority)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from specify_cli.status.emit import emit_status_transition
from specify_cli.status.models import TransitionRequest

pytestmark = pytest.mark.fast

_SLUG = "034-test-feature"


@pytest.fixture
def feature_dir(tmp_path: Path) -> Path:
    """Create a minimal feature directory with tasks/."""
    fd = tmp_path / "kitty-specs" / _SLUG
    (fd / "tasks").mkdir(parents=True)
    return fd


class TestEmitHasNoLegacyBridge:
    """Verify emit.py pipeline has no dual-write after WP05."""

    def test_emit_does_not_write_frontmatter(self, feature_dir: Path, tmp_path: Path, seed_to_planned: Callable) -> None:
        """emit_status_transition must not write lane to WP frontmatter.

        The event log is the sole authority. Frontmatter writes were
        removed in WP05.
        """
        # Create a WP file with no lane field
        wp_file = feature_dir / "tasks" / "WP01.md"
        wp_file.write_text(
            "---\nwork_package_id: WP01\ntitle: Test WP\n---\n\n## Content\n",
            encoding="utf-8",
        )

        seed_to_planned(feature_dir, "WP01", slug=_SLUG)
        emit_status_transition(
            TransitionRequest(
                feature_dir=feature_dir,
                mission_slug=_SLUG,
                wp_id="WP01",
                to_lane="claimed",
                actor="agent-1",
            )
        )

        # WP file must NOT have lane field written
        content = wp_file.read_text(encoding="utf-8")
        assert "lane:" not in content, "emit_status_transition must not write lane: to WP frontmatter"
