#!/usr/bin/env python3
"""Unit tests for the per-Mission metadata reader ``get_mission_type``."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from specify_cli.mission import get_mission_type


pytestmark = [pytest.mark.unit, pytest.mark.fast]



# =============================================================================
# Per-Feature Mission Tests (T004, T005)
# =============================================================================


@pytest.fixture
def feature_with_mission(tmp_path: Path) -> Path:
    """Create a feature directory with the canonical mission_type in meta.json."""
    feature_dir = tmp_path / "kitty-specs" / "001-test-feature"
    feature_dir.mkdir(parents=True)
    meta = {
        "feature_number": "001",
        "slug": "001-test-feature",
        "friendly_name": "Test Feature",
        # Canonical mission_type field (the legacy `mission` field was retired in
        # rc3 M5 / #3598 — readers no longer resolve it).
        "mission_type": "software-dev",
    }
    (feature_dir / "meta.json").write_text(json.dumps(meta))
    return feature_dir


@pytest.fixture
def legacy_feature(tmp_path: Path) -> Path:
    """Create a feature directory WITHOUT mission field (legacy)."""
    feature_dir = tmp_path / "kitty-specs" / "000-legacy"
    feature_dir.mkdir(parents=True)
    meta = {
        "feature_number": "000",
        "slug": "000-legacy",
        "friendly_name": "Legacy Feature",
        # NO mission field - simulates pre-v0.8.0 feature
    }
    (feature_dir / "meta.json").write_text(json.dumps(meta))
    return feature_dir


class TestGetFeatureMissionKey:
    """Tests for get_mission_type() helper function."""

    def test_returns_mission_from_meta_json(self, feature_with_mission: Path) -> None:
        """Should extract mission key from meta.json."""
        assert get_mission_type(feature_with_mission) == "software-dev"

    def test_degrades_neutrally_when_no_mission_field(self, legacy_feature: Path) -> None:
        """FR-003a: a typeless meta.json degrades to neutral, never software-dev."""
        result = get_mission_type(legacy_feature)
        assert result == ""
        assert result != "software-dev"

    def test_degrades_neutrally_when_no_meta_json(self, tmp_path: Path) -> None:
        """FR-003a: an absent meta.json degrades to neutral, never software-dev."""
        empty_feature = tmp_path / "kitty-specs" / "empty"
        empty_feature.mkdir(parents=True)
        result = get_mission_type(empty_feature)
        assert result == ""
        assert result != "software-dev"

    def test_degrades_neutrally_on_invalid_json(self, tmp_path: Path) -> None:
        """FR-003a: an unreadable meta.json degrades to neutral, never software-dev."""
        feature_dir = tmp_path / "kitty-specs" / "bad-json"
        feature_dir.mkdir(parents=True)
        (feature_dir / "meta.json").write_text("{ invalid json }")
        result = get_mission_type(feature_dir)
        assert result == ""
        assert result != "software-dev"
