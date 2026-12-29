"""The one eligibility verdict ``spec-kitty upgrade`` applies before it changes a project (#8143, #8152).

``upgrade_eligibility_refusal`` orders the refusals: a project too new for this CLI
first, then the upgrade floor. ``upgrade`` reads its exit code from the verdict's code,
so the order is decided here and nowhere else.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from specify_cli.compat.floor import PROJECT_TOO_NEW, UPGRADE_FLOOR_REFUSED, UPGRADE_FLOOR_VERSION, upgrade_eligibility_refusal
from specify_cli.migration.schema_version import MAX_SUPPORTED_SCHEMA

pytestmark = [pytest.mark.unit, pytest.mark.fast]


def _project(root: Path, *, version: str, schema: int = MAX_SUPPORTED_SCHEMA) -> Path:
    kittify = root / ".kittify"
    kittify.mkdir(parents=True)
    (kittify / "config.yaml").write_text("vcs:\n  type: git\n", encoding="utf-8")
    (kittify / "metadata.yaml").write_text(f'spec_kitty:\n  version: "{version}"\n  schema_version: {schema}\n', encoding="utf-8")
    return root


def _verdict_code(project: Path, version: str) -> str | None:
    refusal = upgrade_eligibility_refusal(project, version, "99.0.0")
    assert refusal is not None
    assert refusal.message.startswith(f"{refusal.code}: ")
    return refusal.code


def test_the_eligibility_verdict_refuses_too_new_before_the_floor(tmp_path: Path) -> None:
    """Too new, then the floor, then nothing."""
    too_new = _project(tmp_path / "too-new", version="3.2.6", schema=MAX_SUPPORTED_SCHEMA + 1)
    below = _project(tmp_path / "below", version="3.2.6")
    at_floor = _project(tmp_path / "at", version=UPGRADE_FLOOR_VERSION)

    assert _verdict_code(too_new, "3.2.6") == PROJECT_TOO_NEW
    assert _verdict_code(below, "3.2.6") == UPGRADE_FLOOR_REFUSED
    assert upgrade_eligibility_refusal(at_floor, UPGRADE_FLOOR_VERSION, "99.0.0") is None


def test_a_project_that_records_no_version_is_refused_and_told_what_to_do(tmp_path: Path) -> None:
    """No recorded version: refused whatever else the project holds, with commands that exist."""
    project = _project(tmp_path / "p", version="3.2.7")
    (project / ".kittify" / "metadata.yaml").write_text("spec_kitty:\n  schema_version: 3\n", encoding="utf-8")
    # A ledger a release candidate wrote is no longer evidence of the floor.
    (project / ".kittify" / "migration-ledger.jsonl").write_text('{"cli_version": "4.0.0rc9", "outcome": "success"}\n', encoding="utf-8")

    refusal = upgrade_eligibility_refusal(project, "unknown", "99.0.0")

    assert refusal is not None and refusal.code == UPGRADE_FLOOR_REFUSED
    assert "records no Spec Kitty version" in refusal.message
    for command in ("git log -- .kittify/metadata.yaml", "git checkout <commit> -- .kittify/metadata.yaml", "spec-kitty upgrade"):
        assert command in refusal.message
