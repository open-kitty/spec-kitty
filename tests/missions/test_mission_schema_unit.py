#!/usr/bin/env python3
"""Unit tests for mission schema validation and per-feature mission functions."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml

from specify_cli.mission import (
    Mission,
    MissionError,
    get_mission_type,
)


pytestmark = [pytest.mark.unit, pytest.mark.fast]



def build_valid_config(**overrides: Any) -> dict[str, Any]:
    """Return a baseline valid mission configuration for testing."""
    config: dict[str, Any] = {
        "name": "Test Mission",
        "description": "Mission used for schema validation tests",
        "version": "1.0.0",
        "domain": "software",
        "workflow": {"phases": [{"name": "implement", "description": "Do the work"}]},
        "artifacts": {"required": ["spec.md"], "optional": ["plan.md"]},
        "paths": {"workspace": "src/"},
        "validation": {"checks": ["git_clean"], "custom_validators": False},
    }
    config.update(overrides)
    return config


def _write_mission(tmp_path: Path, config: dict[str, Any]) -> Path:
    """Write YAML config to temp mission directory."""
    mission_dir = tmp_path / "mission"
    mission_dir.mkdir()
    (mission_dir / "mission.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
    return mission_dir

def test_missing_required_field_raises_error(tmp_path: Path) -> None:
    """Missing required fields should raise MissionError with helpful message."""
    config = build_valid_config()
    config.pop("name", None)
    mission_dir = _write_mission(tmp_path, config)

    with pytest.raises(MissionError) as excinfo:
        Mission(mission_dir)

    message = str(excinfo.value)
    assert "name" in message
    assert "Field required" in message


def test_typo_field_reports_extra_input(tmp_path: Path) -> None:
    """Typos such as 'validaton' should produce extra field errors."""
    config = build_valid_config()
    config["validaton"] = {"checks": ["git_clean"]}
    mission_dir = _write_mission(tmp_path, config)

    with pytest.raises(MissionError) as excinfo:
        Mission(mission_dir)

    message = str(excinfo.value)
    assert "validaton" in message
    assert "valid root fields" in message


def test_invalid_version_type_is_reported(tmp_path: Path) -> None:
    """Wrong types (int version) should be rejected."""
    config = build_valid_config(version=1)
    mission_dir = _write_mission(tmp_path, config)

    with pytest.raises(MissionError) as excinfo:
        Mission(mission_dir)

    message = str(excinfo.value)
    assert "version" in message
    assert "valid string" in message


def test_hybrid_config_ignores_v1_compatibility_fields(tmp_path: Path) -> None:
    """Hybrid mission configs should ignore known v1 compatibility root keys."""
    config = build_valid_config()
    config.update(
        {
            "mission": "software-dev",
            "initial": "draft",
            "states": {},
            "transitions": [],
            "guards": {},
            "inputs": [],
            "outputs": [],
        }
    )
    mission_dir = _write_mission(tmp_path, config)

    mission = Mission(mission_dir)
    assert mission.name == "Test Mission"
    assert mission.domain == "software"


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
