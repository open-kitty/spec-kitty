"""``spec-kitty init`` on a project a released 3.2.7 set up converges its git files.

The fixture is the project released ``spec-kitty-cli==3.2.7`` wrote
(``tests/upgrade/fixtures/retirement/project-3.2.7.tgz``; its
``generate.sh`` records how), never one the code under test produced. That
release ignored every agent folder whole (``.claude/``, ``.agents/skills/`` ...)
and knew seven merge drivers. Re-running ``init`` there must, with no upgrade:

* add the merge-driver ``.gitattributes`` line of every driver registered since,
  so the union drivers apply to this project's files;
* stop hiding the team's own files in agent folders (``.claude/settings.json``),
  while Spec Kitty's generated files stay ignored;
* leave every line it cannot recognise as its own where it is, in both files;
* remove the agent-profile copies that release generated from the pack it bundled,
  where the manifest proves them unchanged, and keep and name an edited one;
* record this CLI's version in ``.kittify/metadata.yaml``;
* bring the generated skills and agent files to what ``spec-kitty upgrade`` leaves,
  keep and name a skill file the team edited, and stage no plugin bundle;
* change nothing on a second run.

Three further states are written by hand in the shape an earlier stable release left
them (the constants below say which release, and why the fixture cannot hold them):
a retired merge-driver line, generated project-local command files, a Codex home.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tarfile
import threading
from collections.abc import Callable, Mapping
from pathlib import Path

import pytest
import yaml

from specify_cli.lanes.consolidation import merge_driver_attribute_lines
from specify_cli.skills.manifest_store import fingerprint_file
from specify_cli.version_utils import get_version
from tests.upgrade._legacy_upgrade_fixture import MARKED_COMMAND_FILE, git, prepare_home, upgrade_env

pytestmark = [pytest.mark.integration, pytest.mark.git_repo, pytest.mark.non_sandbox]

_FIXTURE = Path(__file__).resolve().parents[1] / "upgrade" / "fixtures" / "retirement" / "project-3.2.7.tgz"

#: Lines the team wrote, placed above Spec Kitty's marker: not Spec Kitty's to remove.
_TEAM_IGNORE_LINES = ("node_modules/", ".kiro/")
_TEAM_ATTRIBUTE_LINE = "*.png binary"
#: A file the team shares, which the 3.2.7 whole-folder line hid.
_TEAM_FILE = ".claude/settings.json"
#: A file Spec Kitty generates for the configured agent; it stays ignored.
_GENERATED_FILE = ".claude/skills/spec-kitty-status/SKILL.md"
#: A profile copy the team edited after 3.2.7 generated it: no longer provably Spec Kitty's.
_EDITED_PROFILE = ".claude/agents/python-pedro.md"
#: The line stable 3.2.6 and 3.2.7 ``upgrade`` wrote into a project created before 3.2.6
#: (a fresh 3.2.7 ``init``, which made the fixture, does not write it). The driver merges
#: ``issue-matrix.json`` only, and the merge attribute guard refuses the stale mapping.
_RETIRED_ATTRIBUTE_LINE = "kitty-specs/**/issue-matrix.md merge=spec-kitty-issue-matrix"
#: What 3.2.7 wrote for the status and decision logs; the driver it names is gone.
_RETIRED_EVENT_LOG_MAPPING = " merge=spec-kitty-event-log"
#: What 3.2.7 wrote for the log whose rows now live in the Mission's ledger.
_RETIRED_MISSION_LOG_LINE = "kitty-specs/**/mission-events.jsonl linguist-generated=true"
#: Command files as releases before 3.1.2 wrote them into the project. The agent folder
#: was git-ignored, so a clone that did not run the 3.1.2 step itself still holds them.
_GENERATED_COMMAND = ".claude/commands/spec-kitty.implement.md"
#: The marker says Spec Kitty created the file, not that nobody changed it since; 3.2.7
#: git-ignored ``.claude/``, so this edit exists nowhere else.
_EDITED_GENERATED_COMMAND = MARKED_COMMAND_FILE + "\nOur team's own step.\n"
_COMMAND_ARCHIVE = ".kittify/backups/project-command-files"
_OWN_COMMAND = ".claude/commands/spec-kitty.team-notes.md"
#: The agent file that carries Spec Kitty's block between two marker lines, in the fixture.
_ORIENTATION_FILE = ".claude/CLAUDE.md"
_ORIENTATION_OPEN = "<!-- spec-kitty:orientation -->"
_ORIENTATION_CLOSE = "<!-- /spec-kitty:orientation -->"
_SKILLS_MANIFEST = ".kittify/skills-manifest.json"


def _released_project(tmp_path: Path) -> tuple[Path, dict[str, str]]:
    """The 3.2.7 fixture as a committed git project, with the team's own lines in both files."""
    prepare_home(tmp_path, "cold")
    env = upgrade_env(tmp_path)
    project = tmp_path / "project"
    project.mkdir()
    with tarfile.open(_FIXTURE) as archive:
        archive.extractall(project, filter="data")
    gitignore = project / ".gitignore"
    gitignore.write_text("\n".join(_TEAM_IGNORE_LINES) + "\n\n" + gitignore.read_text(encoding="utf-8"), encoding="utf-8")
    attributes = project / ".gitattributes"
    attributes.write_text(_TEAM_ATTRIBUTE_LINE + "\n" + attributes.read_text(encoding="utf-8") + _RETIRED_ATTRIBUTE_LINE + "\n", encoding="utf-8")
    with (project / _EDITED_PROFILE).open("a", encoding="utf-8") as profile:
        profile.write("\nOur team's own addition.\n")
    (project / _GENERATED_COMMAND).parent.mkdir()
    (project / _GENERATED_COMMAND).write_text(_EDITED_GENERATED_COMMAND, encoding="utf-8")
    (project / _OWN_COMMAND).write_text("# Notes the team keeps beside the commands\n", encoding="utf-8")
    git(project, env, "init", "-q", "-b", "main")
    git(project, env, "config", "user.email", "fixture@example.com")
    git(project, env, "config", "user.name", "Fixture")
    git(project, env, "add", "-A")
    git(project, env, "commit", "-q", "-m", "project as 3.2.7 left it")
    return project, env


def _cli(project: Path, env: Mapping[str, str], *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "specify_cli", *args],
        cwd=project,
        env=dict(env),
        text=True,
        capture_output=True,
        timeout=300,
        check=False,
    )


def _init(project: Path, env: Mapping[str, str], *, ai: str | None = "claude") -> subprocess.CompletedProcess[str]:
    """Re-run ``init``; ``ai=None`` is the plain re-run, which acts on every configured agent."""
    selection = () if ai is None else ("--ai", ai)
    return _cli(project, env, "init", ".", *selection, "--non-interactive")


#: Command skills as 3.2.7 named them for Codex (``spec-kitty.<command>``): one this release
#: still renders, under the name ``spec-kitty-<command>``, and one it retired.
_CODEX_SKILL_3_2_7 = ".agents/skills/spec-kitty.plan/SKILL.md"
_CODEX_RETIRED_SKILL_3_2_7 = ".agents/skills/spec-kitty.charter/SKILL.md"
_CODEX_SKILL_NOW = ".agents/skills/spec-kitty-plan/SKILL.md"


def _add_codex_as_3_2_7_left_it(project: Path, env: Mapping[str, str]) -> None:
    """Configure Codex on the fixture (made with ``--ai claude``) the way 3.2.7 ``init --ai claude,codex`` does.

    Written by hand from a project released 3.2.7 set up with both agents: ``codex`` in
    ``agents.available``, the command skills under their dotted names, and each recorded in
    ``.kittify/command-skills-manifest.json`` (schema 1, a bare sha256). Two skills stand
    for the fifteen; none exists under today's hyphenated name.
    """
    config_path = project / ".kittify" / "config.yaml"
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    config["agents"]["available"].append("codex")
    config_path.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    entries = []
    for rel in (_CODEX_RETIRED_SKILL_3_2_7, _CODEX_SKILL_3_2_7):
        name = rel.split("/")[2]
        body = f"---\nname: {name}\ndescription: As 3.2.7 rendered it\nuser-invocable: true\n---\n3.2.7 text\n".encode()
        (project / rel).parent.mkdir(parents=True)
        (project / rel).write_bytes(body)
        entries.append(
            {
                "agents": ["codex"],
                "content_hash": fingerprint_file(project / rel),
                "installed_at": "2026-12-29T07:05:23+00:00",
                "path": rel,
                "spec_kitty_version": "3.2.7",
            }
        )
    manifest = {"entries": entries, "schema_version": 1}
    (project / ".kittify" / "command-skills-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    git(project, env, "add", "-A")
    git(project, env, "commit", "-q", "-m", "Codex as 3.2.7 configured it")


def _ignored(project: Path, env: Mapping[str, str], path: str) -> bool:
    return git(project, env, "check-ignore", "-q", "--no-index", path, check=False).returncode == 0


def _lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines()


def _recorded_version(project: Path) -> str:
    return str(yaml.safe_load((project / ".kittify" / "metadata.yaml").read_text(encoding="utf-8"))["spec_kitty"]["version"])


def _profile_copies(project: Path) -> set[str]:
    return {path.relative_to(project).as_posix() for path in (project / ".claude" / "agents").glob("*")}


def test_init_converges_a_released_3_2_7_project_and_a_second_run_changes_nothing(tmp_path: Path) -> None:
    project, env = _released_project(tmp_path)
    _add_codex_as_3_2_7_left_it(project, env)
    attributes_before = _lines(project / ".gitattributes")
    ignore_before = _lines(project / ".gitignore")
    newer_driver_lines = [line for line in merge_driver_attribute_lines() if line not in attributes_before]
    # What the fixture must hold for the checks below to mean anything.
    assert newer_driver_lines, "the 3.2.7 fixture already maps every registered merge driver"
    assert ".claude/" in ignore_before
    assert _ignored(project, env, _TEAM_FILE)
    assert len(_profile_copies(project)) > 1, "the 3.2.7 fixture holds no generated profile copies"
    assert _recorded_version(project) == "3.2.7"
    edited_profile = (project / _EDITED_PROFILE).read_bytes()
    # The team rewrote a line inside Spec Kitty's block of the agent file.
    agent_file = project / _ORIENTATION_FILE
    block = agent_file.read_text(encoding="utf-8")
    assert block.startswith(_ORIENTATION_OPEN + "\n")
    agent_file.write_text(block.replace(_ORIENTATION_OPEN + "\n", _ORIENTATION_OPEN + "\nOur team's own orientation line.\n", 1), encoding="utf-8")
    edited_agent_file = agent_file.read_bytes()

    # The plain re-run, on both configured agents: Codex's command skills exist only under
    # their 3.2.7 names, and the re-run installs today's before it judges them.
    assert not (project / _CODEX_SKILL_NOW).exists()
    first = _init(project, env, ai=None)
    assert first.returncode == 0, first.stdout + first.stderr
    assert (project / _CODEX_SKILL_NOW).stat().st_size > 0
    assert not (project / _CODEX_SKILL_3_2_7).exists()
    assert not (project / _CODEX_RETIRED_SKILL_3_2_7).exists()

    attributes_after = _lines(project / ".gitattributes")
    # Every line that was there is kept, in order, except the retired mappings; the newer
    # driver lines are added once each.
    retired = [line for line in attributes_before if line in (_RETIRED_ATTRIBUTE_LINE, _RETIRED_MISSION_LOG_LINE) or line.endswith(_RETIRED_EVENT_LOG_MAPPING)]
    assert _RETIRED_MISSION_LOG_LINE in retired
    assert len(retired) > 1, "the 3.2.7 fixture maps no log to the retired event-log driver"
    kept_before = [line for line in attributes_before if line not in retired]
    assert attributes_after[: len(kept_before)] == kept_before
    assert sorted(attributes_after[len(kept_before) :]) == sorted(newer_driver_lines)

    ignore_after = _lines(project / ".gitignore")
    assert ".claude/" not in ignore_after
    assert ".agents/skills/" not in ignore_after
    assert not _ignored(project, env, _TEAM_FILE), "the team's own agent file is still hidden"
    assert _ignored(project, env, _GENERATED_FILE), "a file Spec Kitty generates became visible"
    assert _ignored(project, env, ".kittify/runtime/x"), "runtime state became visible"
    # The team's own lines are not Spec Kitty's: kept, and the kept whole-folder rule is named.
    assert ignore_after[: len(_TEAM_IGNORE_LINES)] == list(_TEAM_IGNORE_LINES)
    assert _ignored(project, env, ".kiro/steering/team.md")
    output = " ".join(first.stdout.split())
    assert "Kept the ignore rule '.kiro/'" in output
    assert _TEAM_FILE in output, "the files git now shows are not listed"

    # Generated copies of what Spec Kitty no longer generates: the unchanged ones are gone,
    # the edited one and the team's own command file are untouched and named.
    assert _profile_copies(project) == {_EDITED_PROFILE}
    assert (project / _EDITED_PROFILE).read_bytes() == edited_profile
    assert f"Kept {_EDITED_PROFILE}" in output
    # The edited block is not replaced, and the output says so instead of claiming the file is current.
    assert agent_file.read_bytes() == edited_agent_file
    assert f"Kept {_ORIENTATION_FILE} as you edited it" in output
    # The generated command file no longer sits where the agent reads it, and its text,
    # the team's edit included, is kept in the archive the output names.
    assert not (project / _GENERATED_COMMAND).exists()
    copies = list((project / _COMMAND_ARCHIVE).rglob(Path(_GENERATED_COMMAND).name))
    assert [copy.read_text(encoding="utf-8") for copy in copies] == [_EDITED_GENERATED_COMMAND]
    assert f"Moved {_GENERATED_COMMAND} to {copies[0].relative_to(project).as_posix()}" in output
    assert (project / _OWN_COMMAND).is_file()
    assert f"Kept {_OWN_COMMAND}" in output
    assert _recorded_version(project) == get_version()

    snapshot = {name: (project / name).read_bytes() for name in (".gitignore", ".gitattributes", ".kittify/metadata.yaml")}
    status = git(project, env, "status", "--porcelain", "--untracked-files=all").stdout
    second = _init(project, env, ai=None)
    assert second.returncode == 0, second.stdout + second.stderr
    assert {name: (project / name).read_bytes() for name in snapshot} == snapshot
    assert git(project, env, "status", "--porcelain", "--untracked-files=all").stdout == status
    second_output = " ".join(second.stdout.split())
    assert "Removed" not in second_output
    assert "Recorded Spec Kitty" not in second_output
    assert _profile_copies(project) == {_EDITED_PROFILE}

    # A command skill is the one generated file an edit does not protect (#6155): the
    # re-run writes this release's text back, and says which file it did that to.
    generated = (project / _CODEX_SKILL_NOW).read_bytes()
    with (project / _CODEX_SKILL_NOW).open("ab") as skill:
        skill.write(b"\nOur team's own line.\n")
    third = _init(project, env, ai=None)
    assert third.returncode == 0, third.stdout + third.stderr
    assert (project / _CODEX_SKILL_NOW).read_bytes() == generated
    third_output = " ".join(third.stdout.split())
    assert f"Regenerated a generated command skill that differed from the current version: {_CODEX_SKILL_NOW}" in third_output
    assert "exception is a command skill" in third_output


#: The operator's own settings file of one checkout (``bootstrap.env_file``).
_LOCAL_SETTINGS = ".kittify/.kitty.env"


def test_init_drops_the_machine_fingerprint_and_ignores_the_local_settings(tmp_path: Path) -> None:
    """#7907: 3.2.7 committed a hash of host and account name; the local settings file is one person's own."""
    project, env = _released_project(tmp_path)
    config = project / ".kittify" / "config.yaml"
    # The team's own comment and setting right after the two lines, where a YAML rewrite would lose the comment.
    config.write_text(
        re.sub(r"(?m)^(  build_id: .*\n)", r"\1# Our own note\n  path_conventions:\n    workspace: app\n", config.read_text(encoding="utf-8")), encoding="utf-8"
    )
    metadata = project / ".kittify" / "metadata.yaml"
    assert "platform_version:" in metadata.read_text(encoding="utf-8")
    before = _lines(config)
    retired = [line for line in before if line.startswith(("  node_id:", "  build_id:"))]
    assert len(retired) == 2
    assert not _ignored(project, env, _LOCAL_SETTINGS)

    first = _init(project, env)

    assert first.returncode == 0, first.stdout + first.stderr
    assert _lines(config) == [line for line in before if line not in retired]
    assert "Removed project.node_id, project.build_id from .kittify/config.yaml" in " ".join(first.stdout.split())
    assert "environment" not in yaml.safe_load(metadata.read_text(encoding="utf-8"))
    assert "from .kittify/metadata.yaml" in " ".join(first.stdout.split())
    assert _ignored(project, env, _LOCAL_SETTINGS)
    after = config.read_bytes()
    second = _init(project, env)
    assert second.returncode == 0, second.stdout + second.stderr
    assert config.read_bytes() == after
    assert "project.node_id" not in second.stdout
    assert "from .kittify/metadata.yaml" not in " ".join(second.stdout.split())

    # A project that already records this release still loses the details, and keeps the rest of the record.
    record = metadata.read_text(encoding="utf-8")
    metadata.write_text("# ours\n" + record + "environment:\n  platform: linux\n", encoding="utf-8")
    third = _init(project, env)
    assert third.returncode == 0, third.stdout + third.stderr
    assert metadata.read_text(encoding="utf-8") == "# ours\n" + record

    # What cannot be taken out line by line is kept and named: another key uses the values here.
    shared = "# ours\n" + record + "environment: &e\n  platform: linux\nours: *e\n"
    metadata.write_text(shared, encoding="utf-8")
    fourth = _init(project, env)
    assert fourth.returncode == 0, fourth.stdout + fourth.stderr
    assert metadata.read_text(encoding="utf-8") == shared
    assert "Kept the Python version and platform" in " ".join((fourth.stdout + fourth.stderr).split())


@pytest.mark.parametrize("lost", ["deleted", "deleted, and the committed one is damaged", "dangling link"])
def test_init_never_gives_a_project_a_second_identifier(tmp_path: Path, lost: str) -> None:
    """#7907: ``project.uuid`` is the repository's external identifier; a file missing from one checkout is no new project."""
    project, env = _released_project(tmp_path)
    config = project / ".kittify" / "config.yaml"
    if "damaged" in lost:  # it may hold the identifier, so it is not read as a project without one
        config.write_text("<<<<<<< HEAD\n" + config.read_text(encoding="utf-8"), encoding="utf-8")
        git(project, env, "commit", "-qam", "a bad merge")
    config.unlink()
    if lost == "dangling link":
        config.symlink_to(tmp_path / "not-mounted.yaml")
    before = git(project, env, "status", "--porcelain").stdout

    result = _init(project, env)

    assert result.returncode == 1, result.stdout + result.stderr
    assert "Nothing was changed" in result.stdout
    assert git(project, env, "status", "--porcelain").stdout == before


def test_init_does_not_drop_the_fingerprint_through_a_linked_project_folder(tmp_path: Path) -> None:
    """#7907: the values behind a linked ``.kittify`` stay and are named; the file may lie outside the project."""
    project, env = _released_project(tmp_path)
    shared = tmp_path / "shared-kittify"
    (project / ".kittify").rename(shared)
    (project / ".kittify").symlink_to(shared, target_is_directory=True)
    config = shared / "config.yaml"
    settings = yaml.safe_load(config.read_text(encoding="utf-8"))
    settings["agents"]["available"] = []
    config.write_text(yaml.safe_dump(settings, sort_keys=False), encoding="utf-8")

    result = _init(project, env, ai=None)

    said = " ".join((result.stdout + result.stderr).split())
    assert "Kept project.node_id, project.build_id in .kittify/config.yaml, which is behind a link" in said
    assert yaml.safe_load(config.read_text(encoding="utf-8"))["project"]["node_id"] == settings["project"]["node_id"]


def test_init_changes_nothing_through_a_linked_agent_folder(tmp_path: Path) -> None:
    """An agent folder that is a link to a shared folder is not the project's: nothing behind it is touched."""
    project, env = _released_project(tmp_path)
    shared = tmp_path / "shared-windsurf"
    (shared / "workflows").mkdir(parents=True)
    (shared / "workflows" / "spec-kitty.plan.md").write_text(MARKED_COMMAND_FILE, encoding="utf-8")
    (shared / "workflows" / "ours.md").write_text("# Our own workflow\n", encoding="utf-8")
    (project / ".windsurf").symlink_to(shared, target_is_directory=True)
    config_path = project / ".kittify" / "config.yaml"
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    config["agents"]["available"].append("windsurf")
    config_path.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    before = {path.relative_to(shared).as_posix(): path.read_bytes() for path in shared.rglob("*") if path.is_file()}

    result = _init(project, env, ai=None)

    # Whatever else the run decides about a linked agent folder, the shared folder is as it was
    # and no copy of its files was taken into the project.
    assert {path.relative_to(shared).as_posix(): path.read_bytes() for path in shared.rglob("*") if path.is_file()} == before
    assert (project / ".windsurf").is_symlink()
    assert not list((project / _COMMAND_ARCHIVE).rglob("spec-kitty.plan.md"))
    assert "Left .windsurf/workflows/ alone: .windsurf is a link" in " ".join((result.stdout + result.stderr).split())


def _drop_orientation_end_marker(project: Path) -> None:
    path = project / _ORIENTATION_FILE
    path.write_text(path.read_text(encoding="utf-8").replace(_ORIENTATION_CLOSE + "\n", ""), encoding="utf-8")


def _make_orientation_file_non_utf8(project: Path) -> None:
    with (project / _ORIENTATION_FILE).open("ab") as agent_file:
        agent_file.write(b"\xff\xfe\n")


def _corrupt_skills_manifest(project: Path) -> None:
    (project / _SKILLS_MANIFEST).write_text("{not json", encoding="utf-8")


@pytest.mark.parametrize(
    ("damage", "damaged", "action"),
    [
        (_drop_orientation_end_marker, _ORIENTATION_FILE, "restore the missing line, or delete both lines and the text between them"),
        (_make_orientation_file_non_utf8, _ORIENTATION_FILE, "Save it as UTF-8"),
        (_corrupt_skills_manifest, _SKILLS_MANIFEST, "Repair the file, or delete it"),
    ],
    ids=["no-end-marker", "not-utf-8", "corrupt-skills-manifest"],
)
def test_init_refusal_over_a_damaged_file_names_it_and_what_to_do(tmp_path: Path, damage: Callable[[Path], None], damaged: str, action: str) -> None:
    """A file ``init`` cannot safely rewrite stops it: the file is left as it is, named, and the way on is stated."""
    project, env = _released_project(tmp_path)
    damage(project)
    before = (project / damaged).read_bytes()

    result = _init(project, env)

    assert result.returncode == 1
    assert (project / damaged).read_bytes() == before
    assert _recorded_version(project) == "3.2.7"
    refusal = " ".join(result.stdout.split()).partition("Initialization incomplete:")[2]
    assert damaged in refusal
    assert action in refusal


def test_init_does_not_write_through_a_linked_gitattributes(tmp_path: Path) -> None:
    """A ``.gitattributes`` that is a link is refused by name; the file it points at is not rewritten."""
    project, env = _released_project(tmp_path)
    outside = tmp_path / "shared.gitattributes"
    (project / ".gitattributes").rename(outside)
    (project / ".gitattributes").symlink_to(outside)
    before = outside.read_bytes()

    result = _init(project, env)

    assert result.returncode == 1
    assert outside.read_bytes() == before
    assert ".gitattributes is a link" in " ".join(result.stdout.split())
    assert _recorded_version(project) == "3.2.7"


@pytest.mark.parametrize("name", [".gitattributes", ".gitignore"])
def test_a_first_init_refuses_a_linked_git_file_before_it_writes_anything(tmp_path: Path, name: str) -> None:
    _released, env = _released_project(tmp_path)
    project, outside = tmp_path / "new", tmp_path / "shared"
    project.mkdir()
    outside.write_text("mine\n", encoding="utf-8")
    (project / name).symlink_to(outside)

    result = _init(project, env)

    assert result.returncode == 1
    assert f"{name} is a link" in " ".join(result.stdout.split())
    assert outside.read_text(encoding="utf-8") == "mine\n"
    assert [path.name for path in project.iterdir()] == [name]


def test_init_refuses_a_project_a_later_release_brought_forward(tmp_path: Path) -> None:
    """The refusal ``upgrade`` gives; recording this release would hide that the project is newer."""
    project, env = _released_project(tmp_path)
    metadata = project / ".kittify" / "metadata.yaml"
    metadata.write_text(metadata.read_text(encoding="utf-8").replace("3.2.7", "99.0.0"), encoding="utf-8")

    result = _init(project, env)

    assert result.returncode == 1
    assert "Refusing to downgrade project metadata from 99.0.0" in " ".join(result.stdout.split())
    assert _recorded_version(project) == "99.0.0"


#: A skill this release still ships and one it retired, both present in the 3.2.7 fixture.
#: The team edits one file of each: neither is provably Spec Kitty's any more.
_EDITED_SKILL = ".claude/skills/spk-start-here/SKILL.md"
_EDITED_RETIRED_SKILL = ".claude/skills/spk-team-sync/SKILL.md"
#: What an agent reads: the generated skills and the two files that carry Spec Kitty's block.
_AGENT_FILES = ("AGENTS.md", ".claude/CLAUDE.md")
_TEAM_EDIT = b"\nOur team's own note.\n"


def _agent_surface(project: Path) -> dict[str, bytes]:
    """Every generated skill file and agent file of *project*, by relative path."""
    files = [path for path in (project / ".claude" / "skills").rglob("*") if path.is_file()]
    files += [project / name for name in _AGENT_FILES if (project / name).is_file()]
    return {path.relative_to(project).as_posix(): path.read_bytes() for path in files}


def _skill_names(surface: Mapping[str, bytes]) -> set[str]:
    return {name.split("/")[2] for name in surface if name.startswith(".claude/skills/")}


def test_init_leaves_the_skills_and_agent_files_that_upgrade_leaves(tmp_path: Path) -> None:
    """The generated agent files after one ``init`` are the ones ``spec-kitty upgrade`` produces.

    ``upgrade`` on a second copy of the same project is the reference, so the check holds
    whatever this release ships. Both copies carry the same two team edits.
    """
    arms: dict[str, tuple[Path, dict[str, str]]] = {}
    for arm in ("init", "upgrade"):
        (tmp_path / arm).mkdir()
        project, env = _released_project(tmp_path / arm)
        for name in (_EDITED_SKILL, _EDITED_RETIRED_SKILL):
            with (project / name).open("ab") as skill:
                skill.write(_TEAM_EDIT)
        arms[arm] = (project, env)
    project, env = arms["init"]
    before = _agent_surface(project)

    first = _init(project, env)
    assert first.returncode == 0, first.stdout + first.stderr
    reference_project, reference_env = arms["upgrade"]
    # `upgrade` runs this same step; keeping an edited file is not a failure there either.
    upgraded = _cli(reference_project, reference_env, "upgrade", "--yes")
    assert upgraded.returncode == 0, upgraded.stdout + upgraded.stderr
    assert _recorded_version(reference_project) == get_version()

    after = _agent_surface(project)
    reference = _agent_surface(reference_project)
    assert sorted(after) == sorted(reference)
    assert {name for name in after if after[name] != reference[name]} == set()
    # The comparison means something: skills were retired, added and rewritten since 3.2.7.
    assert _skill_names(before) - _skill_names(after), "no retired skill was removed"
    assert _skill_names(after) - _skill_names(before), "no new skill was added"
    assert any(after[name] != before[name] for name in after.keys() & before.keys() if name != _EDITED_SKILL), "no skill text was updated"

    # The team's edits survive in both files and each is named.
    output = " ".join(first.stdout.split())
    for name in (_EDITED_SKILL, _EDITED_RETIRED_SKILL):
        assert after[name] == before[name]
        assert after[name].endswith(_TEAM_EDIT)
        assert name in output, f"{name} was kept without being named"
    # Optional plugin bundles are staged only on request, never by this step.
    assert not (project / "dist").exists()

    status = git(project, env, "status", "--porcelain", "--untracked-files=all").stdout
    second = _init(project, env)
    assert second.returncode == 0, second.stdout + second.stderr
    assert _agent_surface(project) == after
    assert git(project, env, "status", "--porcelain", "--untracked-files=all").stdout == status
    assert not (project / "dist").exists()
    second_output = " ".join(second.stdout.split())
    assert "Brought this project's generated skills" not in second_output
    assert _EDITED_SKILL in second_output


#: Files Codex writes into its home; ``config.toml`` is the one the committed ignore block cannot cover.
_CODEX_HOME_FILES = (".codex/auth.json", ".codex/config.toml")


def test_init_keeps_a_project_local_codex_home_out_of_git(tmp_path: Path) -> None:
    """#7729: removing the whole-folder ``.codex/`` line must not show a Codex home's personal files.

    Spec Kitty once advised ``CODEX_HOME=<project>/.codex``; 3.2.7 hid that folder whole.
    """
    project, env = _released_project(tmp_path)
    for name in _CODEX_HOME_FILES:
        (project / name).parent.mkdir(exist_ok=True)
        (project / name).write_text("personal\n", encoding="utf-8")
    assert all(_ignored(project, env, name) for name in _CODEX_HOME_FILES)

    result = _init(project, env)
    assert result.returncode == 0, result.stdout + result.stderr

    assert ".codex/" not in _lines(project / ".gitignore")
    shown = git(project, env, "status", "--porcelain", "--untracked-files=all").stdout
    assert ".codex/" not in shown, shown
    # Per clone, never committed: the tracked ignore file does not carry the decision.
    assert "/.codex/" in _lines(project / ".git" / "info" / "exclude")
    assert "Codex home" in " ".join(result.stdout.split())


_EARLIER_MISSIONS = ("demo-open-01MABMDP", "demo-delivered-01MABMDQ")


def _add_earlier_release_missions(project: Path, env: Mapping[str, str]) -> dict[str, bytes]:
    """Two Missions as an earlier release left them (no ``mission-type/`` record); returns their files."""
    for slug in _EARLIER_MISSIONS:
        mission_dir = project / "kitty-specs" / slug
        mission_dir.mkdir(parents=True)
        meta = {"mission_slug": slug, "mission_type": "software-dev", "target_branch": "main"}
        (mission_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
        (mission_dir / "spec.md").write_text("# Spec\n", encoding="utf-8")
        # Not a readable status log: the notice must not depend on reading one.
        (mission_dir / "status.events.jsonl").write_text("{ not a status row\n", encoding="utf-8")
    git(project, env, "add", "-A")
    git(project, env, "commit", "-q", "-m", "two Missions from an earlier release")
    return {path.relative_to(project).as_posix(): path.read_bytes() for path in (project / "kitty-specs").rglob("*") if path.is_file()}


def test_init_says_once_how_many_missions_come_from_an_earlier_release_and_changes_nothing_in_them(tmp_path: Path) -> None:
    """One notice with the count, no Mission named, no claim about which are finished; not repeated once the release is recorded."""
    project, env = _released_project(tmp_path)
    before = _add_earlier_release_missions(project, env)

    result = _init(project, env)

    assert result.returncode == 0, result.stdout + result.stderr
    output = " ".join(result.stdout.split())
    assert "2 Missions come from an earlier Spec Kitty release" in output
    assert "keeps them as an archive" in output and "Spec Kitty 3.2.7" in output
    assert not any(slug in output for slug in _EARLIER_MISSIONS)
    assert {path.relative_to(project).as_posix(): path.read_bytes() for path in (project / "kitty-specs").rglob("*") if path.is_file()} == before
    assert _recorded_version(project) == get_version()

    again = _init(project, env)
    assert again.returncode == 0, again.stdout + again.stderr
    assert "from an earlier Spec Kitty release" not in " ".join(again.stdout.split())


_DASHBOARD_META = ".kittify/.dashboard"
_DASHBOARD_BANNER = ".kittify/preflight-warning.json"


def _sleeper(*marker: str) -> subprocess.Popen[bytes]:
    """A process that only waits; *marker* is appended to its command line."""
    return subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)", *marker])


def _leave_dashboard_state(project: Path, pid: int) -> None:
    """The two files the 3.2.7 dashboard writes: URL, port, token and PID; and its preflight banner."""
    (project / _DASHBOARD_META).write_text(f"http://127.0.0.1:9237\n9237\ntoken\n{pid}\n", encoding="utf-8")
    (project / _DASHBOARD_BANNER).write_text('{"blocked_reason": "project charter is not initialized"}', encoding="utf-8")


def test_init_stops_the_dashboard_3_2_7_left_running_and_removes_its_two_files(tmp_path: Path) -> None:
    """The dashboard is gone from this release: its server would run on, and git shows its banner file."""
    project, env = _released_project(tmp_path)
    server = _sleeper("specify_cli.dashboard._server_main", str(project.resolve()), "9237", "token")
    # The real server is a daemon nobody waits for. This one is the test's child, so it is
    # reaped here as soon as it ends; unreaped, its PID would still read as a live process.
    reaper = threading.Thread(target=server.wait, daemon=True)
    reaper.start()
    try:
        _leave_dashboard_state(project, server.pid)

        result = _init(project, env)

        assert result.returncode == 0, result.stdout + result.stderr
        reaper.join(timeout=10)
        assert server.returncode not in (None, 0), "the recorded dashboard server was stopped"
    finally:
        server.kill()
    assert not (project / _DASHBOARD_META).exists()
    assert not (project / _DASHBOARD_BANNER).exists()
    output = " ".join(result.stdout.split())
    assert f"Stopped the running dashboard server (PID {server.pid})" in output
    assert _DASHBOARD_BANNER in output

    again = _init(project, env)
    assert again.returncode == 0, again.stdout + again.stderr
    assert "dashboard" not in again.stdout


@pytest.mark.parametrize(
    "marker",
    [(), ("specify_cli.dashboard._server_main", "/the/original/project", "9237", "token")],
    ids=["another program", "the dashboard of the project this one was copied from"],
)
def test_init_never_stops_a_process_that_is_not_this_projects_dashboard(tmp_path: Path, marker: tuple[str, ...]) -> None:
    """A PID is reused after a reboot, and a copied project carries the original's record."""
    project, env = _released_project(tmp_path)
    bystander = _sleeper(*marker)
    try:
        _leave_dashboard_state(project, bystander.pid)

        result = _init(project, env)

        assert result.returncode == 0, result.stdout + result.stderr
        assert bystander.poll() is None, "a process that is not this project's dashboard keeps running"
    finally:
        bystander.kill()
    assert not (project / _DASHBOARD_META).exists()
    assert "Stopped the running dashboard server" not in result.stdout


def test_init_leaves_a_linked_dashboard_file_and_its_target_alone(tmp_path: Path) -> None:
    """A link is never followed: neither the link nor the file it names outside the project is removed."""
    project, env = _released_project(tmp_path)
    outside = tmp_path / "outside.json"
    outside.write_text("{}", encoding="utf-8")
    (project / _DASHBOARD_BANNER).symlink_to(outside)

    result = _init(project, env)

    assert result.returncode == 0, result.stdout + result.stderr
    assert (project / _DASHBOARD_BANNER).is_symlink()
    assert outside.read_text(encoding="utf-8") == "{}"
