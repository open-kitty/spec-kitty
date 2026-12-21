"""Doctor coverage for command-skill manifest drift."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

import specify_cli.cli.commands.doctor as doctor_mod
from specify_cli.cli.commands import _command_surface_doctor as doctor_surface
from specify_cli.cli.commands.doctor import app
from specify_cli.skills import command_installer, manifest_store

pytestmark = [pytest.mark.unit, pytest.mark.fast]

runner = CliRunner()


def _write_config(repo_root: Path, *agents: str) -> None:
    kittify = repo_root / ".kittify"
    kittify.mkdir(parents=True, exist_ok=True)
    lines = ["agents:", "  available:"]
    lines.extend(f"    - {agent}" for agent in agents)
    (kittify / "config.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _invoke(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *args: str,
):
    monkeypatch.setattr(doctor_mod, "locate_project_root", lambda: tmp_path)
    return runner.invoke(app, ["skills", *args])


def _payload(output: str) -> dict[str, object]:
    return json.loads(output)


def test_skills_reports_missing_manifest_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write_config(tmp_path, "codex")
    command_installer.install(tmp_path, "codex")

    deleted = tmp_path / ".agents" / "skills" / "spec-kitty-status" / "SKILL.md"
    deleted.unlink()

    result = _invoke(tmp_path, monkeypatch, "--json")

    assert result.exit_code == 1
    data = _payload(result.output)
    assert data["ok"] is False
    assert data["gaps"] == [".agents/skills/spec-kitty-status/SKILL.md"]
    assert data["uninstalled_agents"] == []


def test_skills_fix_repairs_partial_codex_install(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write_config(tmp_path, "codex")
    command_installer.install(tmp_path, "codex")

    for command in command_installer.RENDERED_COMMANDS:
        if command == "consolidate":
            continue
        skill_md = tmp_path / ".agents" / "skills" / f"spec-kitty-{command}" / "SKILL.md"
        skill_md.unlink()

    result = _invoke(tmp_path, monkeypatch, "--fix", "--json")

    assert result.exit_code == 0
    data = _payload(result.output)
    assert data["ok"] is True
    assert data["gaps"] == []
    assert data["entries"] == len(command_installer.RENDERED_COMMANDS)
    manifest = manifest_store.load(tmp_path)
    assert len(manifest.entries) == len(command_installer.RENDERED_COMMANDS)
    for command in command_installer.RENDERED_COMMANDS:
        assert (tmp_path / ".agents" / "skills" / f"spec-kitty-{command}" / "SKILL.md").is_file()


def test_skills_fix_installs_configured_command_agent_without_manifest(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write_config(tmp_path, "codex")

    before = _invoke(tmp_path, monkeypatch, "--json")
    assert before.exit_code == 1
    assert _payload(before.output)["uninstalled_agents"] == ["codex"]

    fixed = _invoke(tmp_path, monkeypatch, "--fix", "--json")

    assert fixed.exit_code == 0
    data = _payload(fixed.output)
    assert data["ok"] is True
    assert data["manifest_agents"] == ["codex"]
    assert data["entries"] == len(command_installer.RENDERED_COMMANDS)


def test_skills_fix_skips_a_canonical_collision_and_installs_the_rest(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """FR-019 (#6475): the user's own file at a canonical path is reported and skipped, not a refusal."""
    _write_config(tmp_path, "codex")
    custom = tmp_path / ".agents" / "skills" / "spec-kitty-consolidate" / "SKILL.md"
    custom.parent.mkdir(parents=True, exist_ok=True)
    custom.write_text("CUSTOM LOCAL SKILL\n", encoding="utf-8")

    result = _invoke(tmp_path, monkeypatch, "--fix", "--json")

    assert result.exit_code == 1
    data = _payload(result.output)
    assert data["ok"] is False
    assert data["collisions"] == [".agents/skills/spec-kitty-consolidate/SKILL.md"]
    assert data["orphans"] == []
    assert data["repair_errors"] == []
    assert data["repaired_agents"] == ["codex"]
    assert custom.read_text(encoding="utf-8") == "CUSTOM LOCAL SKILL\n"
    assert (tmp_path / ".agents" / "skills" / "spec-kitty-status" / "SKILL.md").is_file()


def test_skills_human_output_names_collision_and_legacy_remedies(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write_config(tmp_path, "codex")
    command_installer.install(tmp_path, "codex")
    custom = tmp_path / ".agents" / "skills" / "spec-kitty-status" / "SKILL.md"
    custom.write_text("mine\n", encoding="utf-8")
    manifest = manifest_store.load(tmp_path)
    manifest.remove_path(".agents/skills/spec-kitty-status/SKILL.md")
    manifest_store.save(tmp_path, manifest)
    leftover = tmp_path / ".agents" / "skills" / "spec-kitty.tasks" / "SKILL.md"
    leftover.parent.mkdir(parents=True)
    leftover.write_text("my edited dotted skill\n", encoding="utf-8")

    result = _invoke(tmp_path, monkeypatch)

    assert result.exit_code == 1
    text = " ".join(result.output.split())
    assert "Legacy dotted command skills (no longer managed): .agents/skills/spec-kitty.tasks/SKILL.md" in text
    assert "Your own folder blocks command skill .agents/skills/spec-kitty-status/SKILL.md" in text


def test_skills_fix_retires_owned_legacy_skills_and_keeps_edited_one(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """FR-020: ``doctor skills --fix`` applies the installer's legacy rule before ``upgrade`` runs."""
    from specify_cli.skills.command_skill_names import legacy_command_skill_rel_path

    _write_config(tmp_path, "codex")
    entries = []
    for command in command_installer.RENDERED_COMMANDS:
        rel = legacy_command_skill_rel_path(command)
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"old {command}\n", encoding="utf-8")
        entries.append(manifest_store.ManifestEntry(rel, manifest_store.fingerprint_file(path), ("codex",), "2026-01-01T00:00:00+00:00", "3.2.0"))
    manifest_store.save(tmp_path, manifest_store.SkillsManifest(entries=entries))
    edited = tmp_path / legacy_command_skill_rel_path("status")
    edited.write_text("my edits\n", encoding="utf-8")

    result = _invoke(tmp_path, monkeypatch, "--fix", "--json")

    data = _payload(result.output)
    assert data["repair_errors"] == []
    assert data["repaired_agents"] == ["codex"]
    assert data["legacy"] == [legacy_command_skill_rel_path("status")]  # the kept one, read-only
    # A kept edited legacy skill is the user's choice: a warning, not a failure.
    assert data["ok"] is True
    assert result.exit_code == 0
    assert edited.read_text(encoding="utf-8") == "my edits\n"
    assert not (tmp_path / legacy_command_skill_rel_path("tasks")).exists()
    assert all(not command_installer.is_legacy_rel_path(e.path) for e in manifest_store.load(tmp_path).entries)


def test_skills_fix_refuses_when_managed_file_drifted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write_config(tmp_path, "codex")
    command_installer.install(tmp_path, "codex")
    drifted = tmp_path / ".agents" / "skills" / "spec-kitty-consolidate" / "SKILL.md"
    drifted.write_text(
        drifted.read_text(encoding="utf-8") + "\n# local edit\n",
        encoding="utf-8",
    )
    missing = tmp_path / ".agents" / "skills" / "spec-kitty-status" / "SKILL.md"
    missing.unlink()

    result = _invoke(tmp_path, monkeypatch, "--fix", "--json")

    assert result.exit_code == 1
    data = _payload(result.output)
    assert data["gaps"] == [".agents/skills/spec-kitty-status/SKILL.md"]
    assert data["drift"] == [".agents/skills/spec-kitty-consolidate/SKILL.md"]
    assert data["repaired_agents"] == []
    assert data["repair_errors"] == ["Refusing --fix while managed skill files have edited-file drift."]
    assert not missing.exists()


def test_skills_fix_repairs_stale_twelve_skill_manifest(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write_config(tmp_path, "codex")
    command_installer.install(tmp_path, "codex")
    for command in command_installer.RENDERED_COMMANDS:
        (tmp_path / ".agents" / "skills" / f"spec-kitty-{command}" / "SKILL.md").unlink()

    stale_package = "spec-kitty.legacy-opener"
    stale = tmp_path / ".agents" / "skills" / stale_package / "SKILL.md"
    stale.parent.mkdir(parents=True, exist_ok=True)
    stale.write_text("stale opener\n", encoding="utf-8")
    manifest = manifest_store.load(tmp_path)
    manifest.upsert(
        manifest_store.ManifestEntry(
            path=f".agents/skills/{stale_package}/SKILL.md",
            content_hash=manifest_store.fingerprint_file(stale),
            agents=("codex",),
            installed_at="2024-01-01T00:00:00+00:00",
            spec_kitty_version="3.2.0a4",
        )
    )
    manifest_store.save(tmp_path, manifest)

    result = _invoke(tmp_path, monkeypatch, "--fix", "--json")

    assert result.exit_code == 0
    data = _payload(result.output)
    assert data["ok"] is True
    assert data["entries"] == len(command_installer.RENDERED_COMMANDS)
    assert data["stale"] == []
    assert data["pruned"] == [f".agents/skills/{stale_package}/SKILL.md"]
    assert not stale.exists()


def test_skills_json_errors_are_machine_parseable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(doctor_mod, "locate_project_root", lambda: None)

    result = runner.invoke(app, ["skills", "--json"])

    assert result.exit_code == 2
    assert _payload(result.output)["error"]["code"] == "not_in_project"


def test_skills_json_config_errors_are_machine_parseable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    kittify = tmp_path / ".kittify"
    kittify.mkdir()
    (kittify / "config.yaml").write_text("agents: [\n", encoding="utf-8")

    result = _invoke(tmp_path, monkeypatch, "--json")

    assert result.exit_code == 2
    assert _payload(result.output)["error"]["code"] == "config_error"
    assert result.stderr == ""


def test_skills_json_manifest_errors_are_machine_parseable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write_config(tmp_path, "codex")
    manifest_path = tmp_path / ".kittify" / "command-skills-manifest.json"
    manifest_path.write_text("{", encoding="utf-8")

    result = _invoke(tmp_path, monkeypatch, "--json")

    assert result.exit_code == 2
    assert _payload(result.output)["error"]["code"] == "manifest_error"
    assert result.stderr == ""


def test_skills_json_suppresses_forward_compat_manifest_warnings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write_config(tmp_path, "codex")
    command_installer.install(tmp_path, "codex")
    manifest_path = tmp_path / ".kittify" / "command-skills-manifest.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    data["future"] = True
    manifest_path.write_text(json.dumps(data), encoding="utf-8")

    result = _invoke(tmp_path, monkeypatch, "--json")

    assert result.exit_code == 0
    assert _payload(result.output)["ok"] is True
    assert result.stderr == ""


def test_skills_reports_and_repairs_missing_vibe_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write_config(tmp_path, "vibe")
    command_installer.install(tmp_path, "vibe")

    before = _invoke(tmp_path, monkeypatch, "--json")
    assert before.exit_code == 1
    assert _payload(before.output)["vibe_config_missing"] is True

    fixed = _invoke(tmp_path, monkeypatch, "--fix", "--json")

    assert fixed.exit_code == 0
    data = _payload(fixed.output)
    assert data["ok"] is True
    assert data["vibe_config_missing"] is False
    assert data["repaired_vibe_config"] is True
    assert (tmp_path / ".vibe" / "config.toml").is_file()


def test_skills_fix_refuses_symlinked_skill_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write_config(tmp_path, "codex")
    outside = tmp_path.parent / f"{tmp_path.name}-outside-doctor-symlink"
    outside.mkdir()
    protected = outside / "SKILL.md"
    protected.write_text("DO_NOT_OVERWRITE\n", encoding="utf-8")
    skills_root = tmp_path / ".agents" / "skills"
    skills_root.mkdir(parents=True)
    (skills_root / "spec-kitty-status").symlink_to(outside, target_is_directory=True)

    result = _invoke(tmp_path, monkeypatch, "--fix", "--json")

    assert result.exit_code == 1
    data = _payload(result.output)
    assert data["repair_errors"]
    assert data["unsafe"] == [".agents/skills/spec-kitty-status/SKILL.md"]
    assert protected.read_text(encoding="utf-8") == "DO_NOT_OVERWRITE\n"


def test_doctor_skills_json_error_schema_stable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """#1965: ``doctor skills --json`` is deterministic regardless of ambient state.

    Determinism comes from the ``paths.py`` resolver fix (#1965), NOT from
    test-local ``monkeypatch`` of ``locate_project_root``. Before the fix, the
    Tier-1 ``SPECIFY_REPO_ROOT`` branch *silently ignored* an existing path that
    lacked ``.kittify/`` and fell through to a Tier-2 walk-up. From an arbitrary
    cwd that walk-up climbs into whatever checkout (or polluted ``/tmp``) lives
    above the test, leaking ambient ``~/.claude``/repo state into the result —
    the exact flakiness #1965 describes.

    After the fix, an existing-directory ``SPECIFY_REPO_ROOT`` is authoritative
    even without ``.kittify/``: the resolver returns it directly, the walk-up
    never runs, and ``doctor skills`` reports against that controlled empty
    root. The payload is therefore byte-stable no matter what ``~/.claude`` or
    cwd holds.

    This test touches only ``SPECIFY_REPO_ROOT`` and cwd — proving the resolver
    itself is deterministic. The asserted schema is the *frozen* full
    ``doctor skills --json`` envelope: it must stay byte-identical (every key AND
    value, exact-match — never loosened to ``in``, never with a dropped key).
    """
    # Existing directory with NO .kittify/ → the resolver fix must honour it
    # authoritatively (drops the old `.kittify`-present precondition).
    controlled_root = tmp_path / "controlled-empty-root"
    controlled_root.mkdir()
    (controlled_root / ".claude").mkdir()  # one configured tool folder keeps ``tool_folders`` empty
    monkeypatch.setenv("SPECIFY_REPO_ROOT", str(controlled_root))
    # Run from an unrelated cwd to prove resolution does NOT depend on it.
    monkeypatch.chdir(tmp_path)

    result = runner.invoke(app, ["skills", "--json"])

    assert result.exit_code == 0
    # FROZEN ENVELOPE — exact byte-identical match (do not loosen).
    # ``canonical_commands`` is the one derived value: the count of command
    # skills Core renders (``RENDERED_COMMANDS``; the 14-name census lives in
    # tests/specify_cli/skills/test_command_installer.py). The ``pack_skills`` key
    # left with pack skills (core-consumes-only WP03, a stated loss).
    assert _payload(result.output) == {
        "configured_agents": [],
        "manifest_agents": [],
        "entries": 0,
        "canonical_commands": len(command_installer.RENDERED_COMMANDS),
        "drift": [],
        "gaps": [],
        "orphans": [],
        "stale": [],
        "unsafe": [],
        # Additive (#6475): legacy dotted leftovers and canonical-path collisions.
        "legacy": [],
        "collisions": [],
        "uninstalled_agents": [],
        "vibe_config_missing": False,
        "repaired_agents": [],
        "repaired_paths": [],
        "pruned": [],
        "repaired_vibe_config": False,
        "repair_errors": [],
        # Additive (#5801): ``no_tool_folder`` finding; empty when any configured tool folder exists.
        "tool_folders": [],
        # Additive (#5281): manifest-matching command skills that are not today's render.
        "outdated": [],
        # Additive (#7723): proven copies under a moved agent root; report only, never flips ``ok``.
        "old_root_leftovers": [],
        "ok": True,
        "slash_commands": {
            "configured_agents": [],
            "gaps": [],
            "repaired": [],
            "errors": [],
            "ok": True,
        },
    }


def test_doctor_skills_not_in_project_envelope_frozen(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pin the byte-identical ``not_in_project`` error envelope (NFR-001).

    Complements the resolver-driven determinism test: this freezes the exact
    error-envelope contract emitted when no project root is found, so a later
    refactor cannot silently reshape it.
    """
    monkeypatch.setattr(doctor_mod, "locate_project_root", lambda: None)

    result = runner.invoke(app, ["skills", "--json"])

    assert result.exit_code == 2
    # FROZEN ERROR ENVELOPE — exact byte-identical match (do not loosen).
    assert _payload(result.output) == {
        "ok": False,
        "error": {
            "code": "not_in_project",
            "message": "Not in a spec-kitty project",
        },
    }


# --- tool folders ---------------------------------------------------------

_TOOL_CONFIG = "agents:\n  available:\n    - claude\n    - codex\n"


@pytest.fixture
def tool_folder_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    root = tmp_path / "project"
    (root / ".kittify").mkdir(parents=True)
    (root / ".kittify" / "config.yaml").write_text(_TOOL_CONFIG, encoding="utf-8")
    (root / ".claude").mkdir()  # one configured tool folder exists
    monkeypatch.setattr("specify_cli.cli.commands.doctor.locate_project_root", lambda: root)
    return root


def _doctor_skills_json(*args: str) -> tuple[int, dict[str, object]]:
    result = runner.invoke(app, ["skills", "--json", *args])
    return result.exit_code, json.loads(result.output[result.output.index("{") :])


@pytest.mark.integration
def test_doctor_reports_no_tool_folder_when_no_configured_agent_folder_exists(tool_folder_project: Path) -> None:
    (tool_folder_project / ".claude").rmdir()
    code, payload = _doctor_skills_json()
    assert code == 1
    folders = payload["tool_folders"]
    assert isinstance(folders, list) and folders[0]["kind"] == "no_tool_folder"
    assert sorted(folders[0]["configured_agents"]) == ["claude", "codex"]


@pytest.mark.integration
def test_doctor_reports_no_tool_folder_findings_as_empty_when_one_configured_folder_exists(tool_folder_project: Path) -> None:
    _, payload = _doctor_skills_json()
    assert payload["tool_folders"] == []
    assert "pack_skills" not in payload  # no pack skill is projected or checked any more


def test_skills_kept_legacy_skill_is_a_warning_with_exit_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Orchestrator decision (review cycle 1): an unmanaged legacy leftover warns, exit 0."""
    _write_config(tmp_path, "codex")
    command_installer.install(tmp_path, "codex")
    leftover = tmp_path / ".agents" / "skills" / "spec-kitty.tasks" / "SKILL.md"
    leftover.parent.mkdir(parents=True)
    leftover.write_text("my edited dotted skill\n", encoding="utf-8")

    result = _invoke(tmp_path, monkeypatch)

    assert result.exit_code == 0, result.output
    text = " ".join(result.output.split())
    assert "Legacy dotted command skills (no longer managed): .agents/skills/spec-kitty.tasks/SKILL.md" in text


def test_skills_still_managed_legacy_entries_need_fix(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A manifest that still records dotted entries is not migrated yet: exit 1 until --fix."""
    from specify_cli.skills.command_skill_names import legacy_command_skill_rel_path

    _write_config(tmp_path, "codex")
    rel = legacy_command_skill_rel_path("status")
    path = tmp_path / rel
    path.parent.mkdir(parents=True)
    path.write_text("old plan\n", encoding="utf-8")
    entry = manifest_store.ManifestEntry(rel, manifest_store.fingerprint_file(path), ("codex",), "2026-01-01T00:00:00+00:00", "3.2.0")
    manifest_store.save(tmp_path, manifest_store.SkillsManifest(entries=[entry]))

    result = _invoke(tmp_path, monkeypatch, "--json")

    assert result.exit_code == 1
    assert _payload(result.output)["legacy"] == [rel]


def test_skills_still_managed_legacy_entry_human_output_names_the_fix_remedy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """WP09 review cycle 1 item 1: a dotted skill the manifest still records is retired by ``--fix``,
    so the human output names that remedy, never the kept-edits wording."""
    from specify_cli.skills.command_skill_names import legacy_command_skill_rel_path

    _write_config(tmp_path, "codex")
    rel = legacy_command_skill_rel_path("status")
    path = tmp_path / rel
    path.parent.mkdir(parents=True)
    path.write_text("old plan\n", encoding="utf-8")
    entry = manifest_store.ManifestEntry(rel, manifest_store.fingerprint_file(path), ("codex",), "2026-01-01T00:00:00+00:00", "3.2.0")
    manifest_store.save(tmp_path, manifest_store.SkillsManifest(entries=[entry]))

    result = _invoke(tmp_path, monkeypatch)

    assert result.exit_code == 1
    text = " ".join(result.output.split())
    assert f"Legacy dotted command skill (still recorded by Spec Kitty): {rel} — run `spec-kitty doctor skills --fix` to retire it" in text
    assert "no longer need your edits" not in text
    assert "_legacy_recorded" not in _payload(_invoke(tmp_path, monkeypatch, "--json").output)


def test_skills_unrecorded_exact_legacy_render_needs_fix_and_fix_retires_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Operator ruling 2026-10-21: an unrecorded dotted skill with exactly the legacy bytes is Spec Kitty's,
    so doctor reports it as repairable (exit 1) and ``--fix`` retires it, like a recorded one."""
    _write_config(tmp_path, "codex")
    command_installer.install(tmp_path, "codex")
    today = (tmp_path / ".agents/skills/spec-kitty-status/SKILL.md").read_bytes()
    dotted = tmp_path / ".agents" / "skills" / "spec-kitty.status" / "SKILL.md"
    dotted.parent.mkdir(parents=True)
    dotted.write_bytes(command_installer.legacy_rendering(today, "status"))

    report = _invoke(tmp_path, monkeypatch)
    assert report.exit_code == 1
    text = " ".join(report.output.split())
    assert "Legacy dotted command skill (Spec Kitty's unmodified rendering): .agents/skills/spec-kitty.status/SKILL.md" in text
    assert "_legacy_owned" not in _payload(_invoke(tmp_path, monkeypatch, "--json").output)

    fixed = _invoke(tmp_path, monkeypatch, "--fix", "--json")

    assert fixed.exit_code == 0, fixed.output
    assert _payload(fixed.output)["legacy"] == []
    assert not dotted.parent.exists()


def test_tool_surface_human_output_names_a_shared_finding_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """WP09 review cycle 1 item 6: a kept dotted skill probed for every command-skill agent is one line."""
    import io
    from types import SimpleNamespace

    from rich.console import Console

    from specify_cli.tool_surface.findings import SurfaceFinding
    from specify_cli.tool_surface.service import ToolSurfaceOutcome

    message = command_installer.legacy_kept_warning(".agents/skills/spec-kitty.plan/SKILL.md")
    findings = tuple(SurfaceFinding("legacy_kept", "warning", message, tool_key=agent) for agent in ("codex", "pi", "vibe"))
    buffer = io.StringIO()
    monkeypatch.setattr(doctor_surface, "console", Console(file=buffer, width=400))

    doctor_surface._print_tool_surface_human(  # type: ignore[arg-type]  # a report stand-in: only ok/findings are read
        ToolSurfaceOutcome(report=SimpleNamespace(ok=False, findings=findings)),
        stated_agent_list=True,
    )

    assert buffer.getvalue().count("has your edits") == 1
