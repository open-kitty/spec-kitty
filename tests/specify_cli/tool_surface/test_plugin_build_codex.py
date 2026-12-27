"""Tests for the CodexBundleProjector plugin build command (WP06).

Covers:
    - T024: --target codex path exists; .codex-plugin/plugin.json generated
    - T025: "hooks" and "agents" keys absent; all required interface fields present
    - T026: skills/ populated with >= MIN_SKILL_COUNT canonical command skills
    - T027: marketplace.json generated with correct schema
    - _validate_manifest raises BuildError on forbidden keys and missing fields
    - Build is idempotent (second run produces identical output)
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path

import pytest
from ruamel.yaml import YAML

from specify_cli.skills.command_installer import RENDERED_COMMANDS
from specify_cli.skills.skill_frontmatter import _validate_skill_frontmatter
from specify_cli.tool_surface.bundles._builder import MIN_SKILL_COUNT, BuildError
from specify_cli.tool_surface.bundles.codex import CodexBundleProjector

pytestmark = [pytest.mark.unit, pytest.mark.fast]


@pytest.mark.parametrize("target", ["codex", "claude"])
def test_explicit_build_assessment_exact_full_delta(tmp_path: Path, target: str) -> None:
    from specify_cli.tool_surface.bundles.claude import ClaudeBundleProjector
    from specify_cli.tool_surface.bundles.projection import apply_staging
    from specify_cli.tool_surface.operations import ApplyConsent
    from tests.upgrade.preview_support.snapshot import assert_unchanged, net_delta, snapshot

    projector = CodexBundleProjector(tmp_path / "dist") if target == "codex" else ClaudeBundleProjector(tmp_path / "dist")
    before = snapshot({"staging": tmp_path, "home": Path.home()})
    assessment = projector.prepare(ApplyConsent(automatic=True))
    assert assessment.complete and assessment.effects, assessment.diagnostics
    assert_unchanged(before, snapshot({"staging": tmp_path, "home": Path.home()}))
    result = apply_staging(assessment, assessment.consent)
    assert result.outcome == "applied", result
    actual = net_delta(before, snapshot({"staging": tmp_path, "home": Path.home()}))
    assert {(e.root.root_id, e.path, e.action, e.after.kind, e.after.sha256, e.after.mode) for e in assessment.effects} == {
        (e.root, e.path, e.action, e.after.kind, e.after.sha256, e.after.mode) for e in actual
    }
    assert any(e.path.endswith("marketplace.json") for e in assessment.effects)
    if target == "claude":
        assert any(e.path.endswith("bin/spec-kitty-wrapper") and e.after.mode == 0o700 for e in assessment.effects)
        assert any(e.path == "dist/marketplace.json" for e in assessment.effects)
    settled = snapshot({"staging": tmp_path, "home": Path.home()})
    repeated = projector.prepare(ApplyConsent(automatic=True))
    assert repeated.complete and not repeated.effects, repeated.diagnostics
    assert apply_staging(repeated, repeated.consent).outcome == "applied"
    assert_unchanged(settled, snapshot({"staging": tmp_path, "home": Path.home()}))


def test_full_codex_build_preserves_all_node_mtimes(tmp_path: Path) -> None:
    from tests.upgrade.preview_support.snapshot import assert_unchanged, snapshot

    projector = CodexBundleProjector(tmp_path / "dist")
    projector.build(skip_validate=True)
    before = snapshot({"stage": tmp_path})
    projector.build(skip_validate=True)
    assert_unchanged(before, snapshot({"stage": tmp_path}))


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _valid_manifest() -> dict[str, object]:
    """A complete, limit-respecting Codex manifest for validation tests."""
    return {
        "name": "spec-kitty",
        "version": "3.2.0",
        "description": "Spec-Driven Development toolkit.",
        "author": {"name": "Spec Kitty"},
        "homepage": "https://open-kitty.github.io/spec-kitty/",
        "repository": "https://github.com/open-kitty/spec-kitty",
        "license": "EUPL-1.2+",
        "requires_local_executor": True,
        "interface": {
            "displayName": "Spec Kitty",
            "shortDescription": "Spec-Driven Development",
            "longDescription": "Spec Kitty turns agreed intent into a verified result.",
            "developerName": "Open Kitty Community",
            "category": "Developer Tools",
            "capabilities": ["Specification-first mission workflow"],
            "websiteURL": "https://open-kitty.github.io/spec-kitty/",
            "supportURL": "https://github.com/open-kitty/spec-kitty/issues",
            "privacyPolicyURL": "https://open-kitty.github.io/spec-kitty/api/privacy/",
            "defaultPrompt": ["Turn this idea into a spec, plan and tasks with Spec Kitty."],
            "logo": "./assets/logo.png",
            "composerIcon": "./assets/logo.png",
        },
        "skills": "./skills/",
    }


def _run_build(tmp_path: Path, *, skip_validate: bool = True) -> Path:
    """Build a Codex bundle and return the bundle directory."""
    result = CodexBundleProjector(tmp_path / "dist").build(skip_validate=skip_validate)
    return Path(result)


def _read_manifest(bundle_dir: Path) -> dict[str, object]:
    manifest_path = bundle_dir / ".codex-plugin" / "plugin.json"
    return json.loads(manifest_path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# T024 — .codex-plugin/plugin.json generated with correct schema
# ---------------------------------------------------------------------------


class TestPluginJson:
    def test_manifest_dir_exists(self, tmp_path: Path) -> None:
        bundle_dir = _run_build(tmp_path)
        assert (bundle_dir / ".codex-plugin").is_dir()

    def test_plugin_json_exists(self, tmp_path: Path) -> None:
        bundle_dir = _run_build(tmp_path)
        assert (bundle_dir / ".codex-plugin" / "plugin.json").is_file(), "plugin.json must exist under .codex-plugin/"

    def test_plugin_json_has_real_version(self, tmp_path: Path) -> None:
        bundle_dir = _run_build(tmp_path)
        payload = _read_manifest(bundle_dir)
        version = payload["version"]
        assert version != "0.0.0", "plugin.json version must come from importlib.metadata, not the placeholder"
        assert re.match(r"\d+\.\d+", str(version)), f"version {version!r} does not look like a version string"

    def test_plugin_json_name(self, tmp_path: Path) -> None:
        bundle_dir = _run_build(tmp_path)
        payload = _read_manifest(bundle_dir)
        assert payload["name"] == "spec-kitty"

    def test_plugin_json_skills_pointer(self, tmp_path: Path) -> None:
        bundle_dir = _run_build(tmp_path)
        payload = _read_manifest(bundle_dir)
        # Host-relative component paths carry the ``./`` prefix (#6479).
        assert payload["skills"] == "./skills/"

    def test_plugin_json_description_present(self, tmp_path: Path) -> None:
        bundle_dir = _run_build(tmp_path)
        payload = _read_manifest(bundle_dir)
        assert payload.get("description"), "description must be a non-empty string"

    def test_plugin_json_author_name(self, tmp_path: Path) -> None:
        bundle_dir = _run_build(tmp_path)
        payload = _read_manifest(bundle_dir)
        author = payload.get("author")
        assert isinstance(author, dict), "author must be a dict"
        assert author.get("name") == "Spec Kitty"

    def test_plugin_json_interface_display_name(self, tmp_path: Path) -> None:
        bundle_dir = _run_build(tmp_path)
        payload = _read_manifest(bundle_dir)
        iface = payload.get("interface")
        assert isinstance(iface, dict), "interface must be a dict"
        assert iface.get("displayName") == "Spec Kitty"

    def test_plugin_json_interface_short_description(self, tmp_path: Path) -> None:
        bundle_dir = _run_build(tmp_path)
        payload = _read_manifest(bundle_dir)
        iface = payload.get("interface", {})
        assert isinstance(iface, dict)
        short_desc = iface.get("shortDescription", "")
        assert isinstance(short_desc, str) and short_desc, "interface.shortDescription must be a non-empty string"
        assert len(short_desc) <= 120, f"interface.shortDescription must be <= 120 chars, got {len(short_desc)}"


# ---------------------------------------------------------------------------
# T025 — "hooks" and "agents" keys absent from manifest
# ---------------------------------------------------------------------------


class TestForbiddenKeys:
    def test_hooks_key_absent(self, tmp_path: Path) -> None:
        """'hooks' MUST NOT appear at the top level of Codex plugin.json."""
        bundle_dir = _run_build(tmp_path)
        payload = _read_manifest(bundle_dir)
        assert "hooks" not in payload, "Codex plugin.json must NOT contain a 'hooks' key (hooks are discovered by filesystem presence only)"

    def test_agents_key_absent(self, tmp_path: Path) -> None:
        """'agents' MUST NOT appear at the top level of Codex plugin.json."""
        bundle_dir = _run_build(tmp_path)
        payload = _read_manifest(bundle_dir)
        assert "agents" not in payload, "Codex plugin.json must NOT contain an 'agents' key"

    def test_validate_manifest_raises_on_hooks_key(self, tmp_path: Path) -> None:
        projector = CodexBundleProjector(tmp_path / "dist")
        bad_manifest: dict[str, object] = {
            "name": "spec-kitty",
            "version": "1.0.0",
            "description": "test",
            "author": {"name": "Spec Kitty"},
            "interface": {
                "displayName": "Spec Kitty",
                "shortDescription": "short",
            },
            "hooks": "hooks/",  # forbidden
        }
        with pytest.raises(BuildError, match="hooks"):
            projector._validate_manifest(bad_manifest)

    def test_validate_manifest_raises_on_agents_key(self, tmp_path: Path) -> None:
        projector = CodexBundleProjector(tmp_path / "dist")
        bad_manifest: dict[str, object] = {
            "name": "spec-kitty",
            "version": "1.0.0",
            "description": "test",
            "author": {"name": "Spec Kitty"},
            "interface": {
                "displayName": "Spec Kitty",
                "shortDescription": "short",
            },
            "agents": "agents/",  # forbidden
        }
        with pytest.raises(BuildError, match="agents"):
            projector._validate_manifest(bad_manifest)

    def test_validate_manifest_raises_on_missing_name(self, tmp_path: Path) -> None:
        projector = CodexBundleProjector(tmp_path / "dist")
        bad_manifest: dict[str, object] = {
            "version": "1.0.0",
            "description": "test",
            "author": {"name": "Spec Kitty"},
            "interface": {
                "displayName": "Spec Kitty",
                "shortDescription": "short",
            },
        }
        with pytest.raises(BuildError, match="'name'"):
            projector._validate_manifest(bad_manifest)

    def test_validate_manifest_raises_on_missing_author_name(self, tmp_path: Path) -> None:
        projector = CodexBundleProjector(tmp_path / "dist")
        bad_manifest: dict[str, object] = {
            "name": "spec-kitty",
            "version": "1.0.0",
            "description": "test",
            "author": {},  # missing "name"
            "interface": {
                "displayName": "Spec Kitty",
                "shortDescription": "short",
            },
        }
        with pytest.raises(BuildError, match="author.name"):
            projector._validate_manifest(bad_manifest)

    def test_validate_manifest_raises_on_missing_interface_display_name(self, tmp_path: Path) -> None:
        projector = CodexBundleProjector(tmp_path / "dist")
        bad_manifest: dict[str, object] = {
            "name": "spec-kitty",
            "version": "1.0.0",
            "description": "test",
            "author": {"name": "Spec Kitty"},
            "interface": {
                "shortDescription": "short",
                # "displayName" missing
            },
        }
        with pytest.raises(BuildError, match="interface.displayName"):
            projector._validate_manifest(bad_manifest)

    def test_validate_manifest_raises_on_missing_interface_short_description(self, tmp_path: Path) -> None:
        projector = CodexBundleProjector(tmp_path / "dist")
        bad_manifest: dict[str, object] = {
            "name": "spec-kitty",
            "version": "1.0.0",
            "description": "test",
            "author": {"name": "Spec Kitty"},
            "interface": {
                "displayName": "Spec Kitty",
                # "shortDescription" missing
            },
        }
        with pytest.raises(BuildError, match="interface.shortDescription"):
            projector._validate_manifest(bad_manifest)

    def test_validate_manifest_raises_on_short_description_too_long(self, tmp_path: Path) -> None:
        """The pinned limit is 30 characters, not the old internal 120."""
        projector = CodexBundleProjector(tmp_path / "dist")
        bad_manifest = _valid_manifest()
        bad_manifest["interface"] = {
            **bad_manifest["interface"],  # type: ignore[dict-item]
            "shortDescription": "x" * 31,
        }
        with pytest.raises(BuildError, match="shortDescription"):
            projector._validate_manifest(bad_manifest)

    @pytest.mark.parametrize(
        ("mutate", "expected"),
        [
            (lambda m: m.pop("author"), "author.name"),
            (lambda m: m["author"].pop("name"), "author.name"),
            (lambda m: m.pop("interface"), "'interface'"),
            (lambda m: m["interface"].pop("longDescription"), "interface.longDescription"),
            (lambda m: m["interface"].update(longDescription="x" * 4001), "interface.longDescription"),
            (lambda m: m["interface"].update(developerName="x" * 81), "interface.developerName"),
            (lambda m: m["interface"].update(displayName="x" * 31), "interface.displayName"),
            (lambda m: m["interface"].update(capabilities="none"), "capabilities"),
            (lambda m: m["interface"].update(capabilities=[f"c{i}" for i in range(21)]), "capabilities"),
            (lambda m: m["interface"].update(capabilities=["x" * 121]), "capabilities"),
            (lambda m: m["interface"].update(defaultPrompt=[]), "defaultPrompt"),
            (lambda m: m["interface"].update(defaultPrompt=["p"] * 4), "defaultPrompt"),
            (lambda m: m["interface"].update(defaultPrompt=["x" * 129]), "defaultPrompt"),
            (lambda m: m.update(skills="skills/"), "skills"),
            (lambda m: m.update(mcpServers=".mcp.json"), "mcpServers"),
        ],
    )
    def test_validate_manifest_refuses_each_pinned_violation(self, tmp_path: Path, mutate: Callable[[dict], None], expected: str) -> None:
        """Every pinned limit and required field has a refusal that names it."""
        projector = CodexBundleProjector(tmp_path / "dist")
        manifest = _valid_manifest()
        mutate(manifest)
        with pytest.raises(BuildError, match=expected):
            projector._validate_manifest(manifest)

    def test_validate_manifest_accepts_the_pinned_component_pointer_form(self, tmp_path: Path) -> None:
        """``./``-prefixed pointers pass, so the refusal above is not vacuous."""
        projector = CodexBundleProjector(tmp_path / "dist")
        manifest = _valid_manifest()
        manifest["mcpServers"] = "./.mcp.json"
        projector._validate_manifest(manifest)

    def test_validate_manifest_accepts_a_30_character_short_description(self, tmp_path: Path) -> None:
        """Boundary positive control: exactly at the limit is accepted."""
        projector = CodexBundleProjector(tmp_path / "dist")
        at_limit = _valid_manifest()
        at_limit["interface"] = {
            **at_limit["interface"],  # type: ignore[dict-item]
            "shortDescription": "x" * 30,
        }
        projector._validate_manifest(at_limit)

    def test_validate_manifest_passes_on_valid_manifest(self, tmp_path: Path) -> None:
        projector = CodexBundleProjector(tmp_path / "dist")
        valid_manifest = _valid_manifest()
        # Must not raise.
        projector._validate_manifest(valid_manifest)


# ---------------------------------------------------------------------------
# T026 — skills/ populated from canonical command-skill set
# ---------------------------------------------------------------------------


class TestSkillsCopy:
    def test_skills_dir_populated(self, tmp_path: Path) -> None:
        bundle_dir = _run_build(tmp_path)
        skills_dir = bundle_dir / "skills"
        assert skills_dir.is_dir(), "skills/ directory must be created"
        skill_files = list(skills_dir.glob("*/SKILL.md"))
        assert len(skill_files) >= MIN_SKILL_COUNT, f"Expected at least {MIN_SKILL_COUNT} skills, found {len(skill_files)}"

    def test_all_canonical_commands_present(self, tmp_path: Path) -> None:
        bundle_dir = _run_build(tmp_path)
        for command in RENDERED_COMMANDS:
            skill_file = bundle_dir / "skills" / f"spec-kitty-{command}" / "SKILL.md"
            assert skill_file.is_file(), f"Missing SKILL.md for rendered command: {command}"

    def test_skill_files_have_frontmatter(self, tmp_path: Path) -> None:
        """Each SKILL.md must start with YAML frontmatter."""
        bundle_dir = _run_build(tmp_path)
        for skill_md in sorted((bundle_dir / "skills").glob("*/SKILL.md")):
            content = skill_md.read_text(encoding="utf-8")
            assert content.startswith("---"), f"{skill_md.name} does not start with YAML frontmatter"

    def test_command_skills_carry_spec_only_frontmatter(self, tmp_path: Path) -> None:
        """The Codex bundle keeps the shared-root projection: spec fields only (FR-012, A-M4)."""
        bundle_dir = _run_build(tmp_path)
        for command in RENDERED_COMMANDS:
            skill_dir = bundle_dir / "skills" / f"spec-kitty-{command}"
            frontmatter = YAML(typ="safe").load((skill_dir / "SKILL.md").read_text(encoding="utf-8").split("---\n", 2)[1])
            assert list(frontmatter) == ["name", "description", "metadata"], skill_dir
            assert frontmatter["metadata"] == {"user-invocable": "true"}
            assert _validate_skill_frontmatter(skill_dir) == []

    def test_skills_dir_uses_spec_kitty_prefix(self, tmp_path: Path) -> None:
        """All skill subdirectories must follow the spec-kitty-<cmd> naming (#6475)."""
        bundle_dir = _run_build(tmp_path)
        for skill_dir in (bundle_dir / "skills").iterdir():
            if skill_dir.is_dir():
                assert skill_dir.name.startswith("spec-kitty-"), f"Skill directory {skill_dir.name!r} must start with 'spec-kitty-'"


# ---------------------------------------------------------------------------
# T027 — marketplace.json generated
# ---------------------------------------------------------------------------


class TestMarketplaceJson:
    def test_marketplace_json_exists(self, tmp_path: Path) -> None:
        bundle_dir = _run_build(tmp_path)
        assert (bundle_dir / "marketplace.json").is_file()

    def test_marketplace_json_schema(self, tmp_path: Path) -> None:
        bundle_dir = _run_build(tmp_path)
        payload = json.loads((bundle_dir / "marketplace.json").read_text(encoding="utf-8"))
        assert payload.get("name") == "spec-kitty-plugins"
        assert isinstance(payload.get("plugins"), list)
        assert len(payload["plugins"]) >= 1

    def test_marketplace_plugin_entry(self, tmp_path: Path) -> None:
        bundle_dir = _run_build(tmp_path)
        payload = json.loads((bundle_dir / "marketplace.json").read_text(encoding="utf-8"))
        plugin_entry = payload["plugins"][0]
        assert plugin_entry.get("name") == "spec-kitty"
        source = plugin_entry.get("source", {})
        assert source.get("source") == "local"
        assert "path" in source

    def test_marketplace_json_not_written_to_agents_dir(self, tmp_path: Path) -> None:
        """marketplace.json must NOT be written outside output_dir (C-006)."""
        _run_build(tmp_path)
        # Should not pollute .agents/plugins/ in the project tree.
        assert not (tmp_path / ".agents" / "plugins" / "marketplace.json").exists()

    def test_marketplace_json_interface_display_name(self, tmp_path: Path) -> None:
        bundle_dir = _run_build(tmp_path)
        payload = json.loads((bundle_dir / "marketplace.json").read_text(encoding="utf-8"))
        iface = payload.get("interface", {})
        assert isinstance(iface, dict)
        assert iface.get("displayName")


# ---------------------------------------------------------------------------
# FR-027 — .mcp.json companion projected "when applicable"
# ---------------------------------------------------------------------------


class TestMcpCompanion:
    """The Codex bundle carries ``.mcp.json`` + ``mcpServers`` pointer only when
    a canonical MCP source exists ("when applicable", FR-027 /
    plugin-manifest-codex-01)."""

    def test_no_mcp_json_when_no_source(self, tmp_path: Path) -> None:
        """Absent MCP source: no companion file and no manifest pointer.

        This is the current canonical behavior (no MCP source ships in
        doctrine today) and must stay a guarded no-op, not a silent gap.
        """
        bundle_dir = _run_build(tmp_path)
        assert not (bundle_dir / ".mcp.json").exists(), ".mcp.json must NOT be written when no MCP source is present"
        payload = _read_manifest(bundle_dir)
        assert "mcpServers" not in payload, "mcpServers pointer must be absent when there is no .mcp.json"


# ---------------------------------------------------------------------------
# Idempotency
# ---------------------------------------------------------------------------


class TestIdempotency:
    def test_second_build_produces_same_output(self, tmp_path: Path) -> None:
        """Running build twice must produce byte-identical output."""
        projector = CodexBundleProjector(tmp_path / "dist")
        bundle_dir_1 = projector.build(skip_validate=True)

        snapshot_1: dict[str, bytes] = {}
        for f in sorted(bundle_dir_1.rglob("*")):
            if f.is_file():
                snapshot_1[str(f.relative_to(bundle_dir_1))] = f.read_bytes()

        bundle_dir_2 = projector.build(skip_validate=True)
        assert bundle_dir_1 == bundle_dir_2

        snapshot_2: dict[str, bytes] = {}
        for f in sorted(bundle_dir_2.rglob("*")):
            if f.is_file():
                snapshot_2[str(f.relative_to(bundle_dir_2))] = f.read_bytes()

        assert snapshot_1 == snapshot_2, "Build is not idempotent: second run produced different files"


# ---------------------------------------------------------------------------
# CLI dispatch integration
# ---------------------------------------------------------------------------


class TestCliDispatch:
    def test_plugin_build_codex_via_cli(self, tmp_path: Path) -> None:
        """spec-kitty plugin build --target codex must complete without error.

        The CliRunner is invoked against ``plugin_app`` directly; typer
        maps ``plugin_app`` to its single registered sub-command (``build``)
        when invoked without a sub-command name prefix.
        """
        from typer.testing import CliRunner

        from specify_cli.cli.commands.plugin import plugin_app

        runner = CliRunner()
        result = runner.invoke(
            plugin_app,
            ["--target", "codex", "--output-dir", str(tmp_path / "dist")],
        )
        assert result.exit_code == 0, f"CLI exited with {result.exit_code}:\n{result.output}"
        assert (tmp_path / "dist" / "codex" / ".codex-plugin" / "plugin.json").is_file()

    def test_plugin_build_unknown_target_via_cli(self, tmp_path: Path) -> None:
        """Unknown --target must produce a non-zero exit."""
        from typer.testing import CliRunner

        from specify_cli.cli.commands.plugin import plugin_app

        runner = CliRunner()
        result = runner.invoke(
            plugin_app,
            ["--target", "unknown-target"],
        )
        assert result.exit_code != 0
