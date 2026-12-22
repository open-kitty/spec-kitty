#!/usr/bin/env python3
"""Integration tests for research mission workflows."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytestmark = [pytest.mark.git_repo, pytest.mark.non_sandbox]  # non_sandbox: run_cli subprocess fixture


def test_full_research_workflow_via_cli(tmp_path: Path, run_cli) -> None:
    """Full research workflow using CLI commands end-to-end."""
    import subprocess

    # Initialize research project via CLI
    result = run_cli(tmp_path, "init", "research-test", "--ai", "claude")

    project_dir = tmp_path / "research-test"
    assert result.returncode == 0, f"CLI init failed: {result.stderr}"
    assert project_dir.exists(), "spec-kitty init did not create project directory"

    # Init git for testing
    subprocess.run(["git", "init"], cwd=project_dir, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@test.com"], cwd=project_dir, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=project_dir, check=True, capture_output=True)
    subprocess.run(["git", "add", "."], cwd=project_dir, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "Init"], cwd=project_dir, check=True, capture_output=True)

    # Create a feature so mission current has explicit feature context.
    mission_slug = "001-research-test"
    feature_dir = project_dir / "kitty-specs" / mission_slug
    feature_dir.mkdir(parents=True)
    (feature_dir / "meta.json").write_text(
        json.dumps(
            {
                "feature_number": "001",
                "slug": mission_slug,
                "mission_slug": mission_slug,
                "friendly_name": "Research Test",
                "mission": "research",
                "target_branch": "main",
                "created_at": "2026-03-20T00:00:00+00:00",
            }
        ),
        encoding="utf-8",
    )
    # FR-003: a Mission runs only from the definition recorded at its creation;
    # a hand-written meta.json records it the way create would.
    from tests._support.mission_definition import record_mission_type

    record_mission_type(feature_dir, "research")

    # Verify research mission active for the explicit feature.
    result = run_cli(project_dir, "mission", "current", "--mission", mission_slug)
    assert result.returncode == 0
    assert "research" in result.stdout.lower()

def test_deliverables_path_in_meta_json(tmp_path: Path) -> None:
    """meta.json should correctly store and retrieve deliverables_path."""
    import json

    from specify_cli.mission import get_deliverables_path

    # Create feature structure
    feature_dir = tmp_path / "kitty-specs" / "001-market-research"
    feature_dir.mkdir(parents=True)

    # Write meta.json with deliverables_path
    meta_file = feature_dir / "meta.json"
    meta_file.write_text(
        json.dumps(
            {"mission": "research", "slug": "001-market-research", "deliverables_path": "docs/research/market-study/"}
        )
    )

    # Verify retrieval
    result = get_deliverables_path(feature_dir)
    assert result == "docs/research/market-study/"

def test_deliverables_path_not_in_kitty_specs(tmp_path: Path) -> None:
    """deliverables_path must NOT be inside kitty-specs/."""
    from specify_cli.mission import validate_deliverables_path

    # Should reject kitty-specs paths
    is_valid, error = validate_deliverables_path("kitty-specs/001-test/research/")
    assert not is_valid
    assert "kitty-specs" in error.lower()

    # Should accept proper paths
    is_valid, error = validate_deliverables_path("docs/research/001-test/")
    assert is_valid

def test_research_deliverables_separate_from_planning(tmp_path: Path) -> None:
    """Research deliverables should be separate from planning artifacts."""
    import json

    from specify_cli.mission import get_deliverables_path, get_mission_type

    # Create feature structure
    feature_dir = tmp_path / "kitty-specs" / "001-research"
    feature_dir.mkdir(parents=True)

    # Create research planning artifacts (in kitty-specs)
    research_planning = feature_dir / "research"
    research_planning.mkdir()
    (research_planning / "evidence-log.csv").write_text("timestamp,source_type,citation\n")
    (research_planning / "source-register.csv").write_text("source_id,citation,url\n")

    # Create meta.json with deliverables path
    meta_file = feature_dir / "meta.json"
    meta_file.write_text(
        json.dumps({"mission_type": "research", "deliverables_path": "docs/research/001-research/"})
    )

    # Verify separation
    assert get_mission_type(feature_dir) == "research"
    deliverables = get_deliverables_path(feature_dir)
    assert deliverables == "docs/research/001-research/"

    # Planning artifacts exist in kitty-specs
    assert (research_planning / "evidence-log.csv").exists()
    assert (research_planning / "source-register.csv").exists()

    # Deliverables path is NOT in kitty-specs
    assert not deliverables.startswith("kitty-specs")

def test_default_deliverables_path_generation(tmp_path: Path) -> None:
    """Should generate default deliverables path when not specified."""
    import json

    from specify_cli.mission import get_deliverables_path

    # Create feature with research mission but NO deliverables_path
    feature_dir = tmp_path / "kitty-specs" / "002-literature-review"
    feature_dir.mkdir(parents=True)

    meta_file = feature_dir / "meta.json"
    meta_file.write_text(
        json.dumps(
            {
                "mission_type": "research",
                "slug": "002-literature-review",
                # Note: no deliverables_path
            }
        )
    )

    # Should return default path
    result = get_deliverables_path(feature_dir)
    assert result == "docs/research/002-literature-review/"
