"""The consolidated 4.0.0 migration removes only proven generated copies (FR-006, FR-011; Operator: "Remove proven, keep rest").

Mission core-consumes-only-01MA3P9W, WP10 (T039). On the released rc9 fixture of
``test_retirement_upgrade.py`` (25 projected ``.claude/agents/*.md`` profile copies
recorded in ``.kittify/agent_profiles_manifest.json``), overlaid with the charter
command skill a released rc9 rendered for Codex (``fixtures/rc9_codex_charter/``: its
bytes and its ``command-skills-manifest.json`` entry, copied from an rc9 ``init``):

* ``upgrade`` selects ``4.0.0_remove_pack_rendered_commands`` and leaves no generated
  copy of a surface Core no longer generates;
* an edited copy, and a file no manifest records (a user-authored profile and skill
  beside them), are kept byte-identical and reported; an edited profile stays ignored
  by git, so no generated file shows as untracked (WP09 review finding);
* incumbent governance paths and ``.kittify/config.yaml`` are not written by the
  migration (the #4893 surface-repair fingerprint window stays closed to it);
* ``apply()`` is idempotent.
"""

from __future__ import annotations

import json
import tarfile
from pathlib import Path

import pytest

from specify_cli.upgrade.migrations.m_4_0_0_remove_pack_rendered_commands import RemovePackRenderedCopiesMigration, removable_copies
from tests.upgrade._legacy_upgrade_fixture import git, prepare_home, run_upgrade, upgrade_env

pytestmark = [pytest.mark.git_repo]

_HERE = Path(__file__).resolve().parent
_RC9 = _HERE / "fixtures" / "retirement" / "project-4.0.0rc9.tgz"
_CHARTER_FIXTURE = _HERE / "fixtures" / "rc9_codex_charter"
_CHARTER_SKILL = ".agents/skills/spec-kitty-charter/SKILL.md"
_PROFILE = ".claude/agents/python-pedro.md"
_USER_PROFILE = ".claude/agents/team-reviewer.md"
_USER_SKILL = ".agents/skills/team-checklist/SKILL.md"
_MIGRATION = "4.0.0_remove_pack_rendered_commands"
_GOVERNANCE = (".kittify/charter", ".kittify/charter-packs", ".kittify/glossaries", ".kittify/config.yaml")


def _rc9_project(tmp_path: Path) -> tuple[Path, dict[str, str]]:
    prepare_home(tmp_path, "cold")
    env = upgrade_env(tmp_path)
    project = tmp_path / "project"
    project.mkdir()
    with tarfile.open(_RC9) as archive:
        archive.extractall(project, filter="data")
    skill = project / _CHARTER_SKILL
    skill.parent.mkdir(parents=True)
    skill.write_bytes((_CHARTER_FIXTURE / "SKILL.md").read_bytes())
    entry = json.loads((_CHARTER_FIXTURE / "manifest-entry.json").read_text(encoding="utf-8"))
    (project / ".kittify" / "command-skills-manifest.json").write_text(json.dumps({"schema_version": 1, "entries": [entry]}, indent=2), encoding="utf-8")
    for relative in (_USER_PROFILE, _USER_SKILL):
        (project / relative).parent.mkdir(parents=True, exist_ok=True)
        (project / relative).write_text("written by the team\n", encoding="utf-8")
    git(project, env, "init", "-q", "-b", "main")
    git(project, env, "config", "user.email", "fixture@example.com")
    git(project, env, "config", "user.name", "Fixture")
    git(project, env, "add", "-A")
    git(project, env, "commit", "-q", "-m", "project as rc9 left it")
    return project, env


def _recorded_profiles(project: Path) -> list[str]:
    manifest = json.loads((project / ".kittify" / "agent_profiles_manifest.json").read_text(encoding="utf-8"))
    return sorted(entry["output_path"] for entry in manifest["entries"])


def _bytes(project: Path, roots: tuple[str, ...]) -> dict[str, bytes]:
    found: dict[str, bytes] = {}
    for root in roots:
        target = project / root
        paths = [target] if target.is_file() else sorted(p for p in target.rglob("*") if p.is_file())
        found.update({p.relative_to(project).as_posix(): p.read_bytes() for p in paths})
    return found


def _untracked(project: Path, env: dict[str, str]) -> list[str]:
    out = git(project, env, "status", "--porcelain", "--untracked-files=all").stdout
    return [line[3:] for line in out.splitlines() if line.startswith("??")]


def test_the_fixture_holds_generated_copies_of_removed_surfaces(tmp_path: Path) -> None:
    """Non-vacuity: the rc9 project carries recorded, unchanged copies the migration must remove."""
    project, _env = _rc9_project(tmp_path)
    profiles = _recorded_profiles(project)
    assert len(profiles) >= 20 and all((project / path).is_file() for path in profiles)
    assert {copy.path for copy in removable_copies(project)} == {*profiles, _CHARTER_SKILL}


def test_upgrade_removes_proven_copies_and_keeps_the_rest(tmp_path: Path) -> None:
    project, env = _rc9_project(tmp_path)
    profiles = _recorded_profiles(project)
    edited = project / _PROFILE
    edited.write_text(edited.read_text(encoding="utf-8") + "\nA line the team added.\n", encoding="utf-8")
    kept_bytes = {relative: (project / relative).read_bytes() for relative in (_PROFILE, _USER_PROFILE, _USER_SKILL)}
    governance = _bytes(project, _GOVERNANCE)

    result = run_upgrade(project, env)

    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert not (project / _CHARTER_SKILL).exists() and not (project / _CHARTER_SKILL).parent.exists()
    manifest = json.loads((project / ".kittify" / "command-skills-manifest.json").read_text(encoding="utf-8"))
    assert _CHARTER_SKILL not in {entry["path"] for entry in manifest["entries"]}
    assert [path for path in profiles if (project / path).exists()] == [_PROFILE], "only the edited profile copy stays"
    for relative, content in kept_bytes.items():
        assert (project / relative).read_bytes() == content, f"{relative} was changed"
    assert f"Kept {_PROFILE}" in output, output
    assert _bytes(project, _GOVERNANCE) == governance
    untracked_profiles = [path for path in _untracked(project, env) if path.startswith(".claude/agents/")]
    assert untracked_profiles == [], "a generated profile copy shows as untracked"
    assert _PROFILE in (project / ".gitignore").read_text(encoding="utf-8"), "the kept generated copy lost its ignore line"
    ledger = (project / ".kittify" / "migrations" / "clone-local.jsonl").read_text(encoding="utf-8")
    records = [json.loads(line) for line in ledger.splitlines() if line.strip()]
    assert any(record["id"] == _MIGRATION and record["result"] == "success" for record in records), "the 4.0.0 migration was not selected"


def test_apply_is_idempotent_and_never_writes_config_or_governance(tmp_path: Path) -> None:
    project, _env = _rc9_project(tmp_path)
    migration = RemovePackRenderedCopiesMigration()
    watched = _bytes(project, _GOVERNANCE)
    assert migration.detect(project)

    preview = migration.apply(project, dry_run=True)
    assert preview.success and preview.changes_made and (project / _CHARTER_SKILL).exists(), "a dry run removed a file"
    first = migration.apply(project)
    second = migration.apply(project)

    assert first.success and len(first.changes_made) == len(preview.changes_made)
    assert second.success and second.changes_made == [] and not migration.detect(project)
    assert _bytes(project, _GOVERNANCE) == watched


def test_an_unreadable_command_manifest_proves_nothing(tmp_path: Path) -> None:
    project, _env = _rc9_project(tmp_path)
    (project / ".kittify" / "command-skills-manifest.json").write_text("{not json", encoding="utf-8")

    result = RemovePackRenderedCopiesMigration().apply(project)

    assert (project / _CHARTER_SKILL).is_file(), "an unproven copy was removed"
    assert any("unreadable" in warning for warning in result.warnings), result.warnings
    assert any(f"Kept {_CHARTER_SKILL}" in warning for warning in result.warnings), result.warnings
