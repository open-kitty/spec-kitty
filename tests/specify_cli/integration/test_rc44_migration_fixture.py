"""rc44-era migration acceptance fixture (T041, FR-041).

Certification gate for the whole mission: a project frozen in the state that
existed just before this mission's changes — ``claude`` + ``codex`` configured,
a stale (short) command-skill manifest, and **no** native agent-profile
directories — must, after ``spec-kitty upgrade --yes``, satisfy ALL of:

  * the command-skill manifest is repaired to the canonical entry count
  * the upgrade exits 0

(The native agent-profile checks went with profile projection, which the cut
removed: Core projects no agent profiles.)

The fixture deliberately drives the **real** CLI (``spec-kitty init`` then
``spec-kitty upgrade``) rather than calling ``run_surface_repair`` directly:
calling it would bypass the init/upgrade wiring and pass even if the commands
were never connected to the repair service (FR-001/FR-002).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from specify_cli.skills.command_installer import CANONICAL_COMMANDS

from ..tool_surface.integration._compat_support import run_spec_kitty

pytestmark = [pytest.mark.integration, pytest.mark.non_sandbox]

_HEALTHY_AGENT_STATES = {"present", "not_applicable"}


@pytest.fixture
def rc44_project(tmp_path: Path) -> Path:
    """Return a project frozen in rc44 state (claude+codex, short command-skill manifest).

    Built by first running a real ``init`` (so the project owns canonical
    templates and a self-consistent manifest), then degrading it to the rc44
    shape the upgrade path must heal.
    """
    init_result = run_spec_kitty(
        "init", "--ai", "claude,codex", "--non-interactive", cwd=tmp_path
    )
    assert init_result.returncode == 0, (
        f"init failed:\nstdout: {init_result.stdout}\nstderr: {init_result.stderr}"
    )

    # Degrade — truncate the manifest to a single entry (rc44 had fewer
    # commands than the current canonical set).
    manifest_path = tmp_path / ".kittify" / "command-skills-manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["entries"] = manifest["entries"][:1]
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    return tmp_path


def test_upgrade_heals_rc44_project(rc44_project: Path) -> None:
    """Full upgrade from rc44 state heals all surfaces and repairs the manifest."""
    result = run_spec_kitty("upgrade", "--yes", cwd=rc44_project)
    assert result.returncode == 0, (
        f"upgrade --yes failed:\nstdout: {result.stdout}\nstderr: {result.stderr}"
    )

    # Manifest repaired to the canonical entry count.
    manifest = json.loads(
        (rc44_project / ".kittify" / "command-skills-manifest.json").read_text(
            encoding="utf-8"
        )
    )
    assert manifest.get("schema_version") == 1
    assert "entries" in manifest, "repaired manifest must use the 'entries' key"
    assert len(manifest["entries"]) == len(CANONICAL_COMMANDS), (
        f"manifest has {len(manifest['entries'])} entries, "
        f"expected {len(CANONICAL_COMMANDS)}"
    )


def test_rc44_upgrade_is_idempotent(rc44_project: Path) -> None:
    """A second upgrade after healing changes nothing (NFR-006)."""
    first = run_spec_kitty("upgrade", "--yes", cwd=rc44_project)
    assert first.returncode == 0, first.stderr

    before = {
        path.relative_to(rc44_project): path.read_bytes()
        for path in rc44_project.rglob("*")
        if path.is_file()
    }
    second = run_spec_kitty("upgrade", "--yes", cwd=rc44_project)
    assert second.returncode == 0, second.stderr
    after = {
        path.relative_to(rc44_project): path.read_bytes()
        for path in rc44_project.rglob("*")
        if path.is_file()
    }
    assert after == before, "second rc44 upgrade must not change any file bytes"
