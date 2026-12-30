"""Coverage-focused regression tests for CI mission 080 follow-ups."""

from __future__ import annotations

from pathlib import Path

import pytest

from specify_cli.consolidation.config import MergeStrategy, load_merge_config

pytestmark = pytest.mark.fast


def test_load_merge_config_parses_strategy_from_yaml(tmp_path: Path) -> None:
    """Exercise the ruamel import path used by load_merge_config()."""
    config_dir = tmp_path / ".kittify"
    config_dir.mkdir()
    (config_dir / "config.yaml").write_text("merge:\n  strategy: merge\n", encoding="utf-8")

    config = load_merge_config(tmp_path)

    assert config.strategy is MergeStrategy.MERGE
