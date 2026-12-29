"""``spec-kitty init`` on a project a released 3.2.7 set up converges its git files.

The fixture is the project released ``spec-kitty-cli==3.2.7`` wrote
(``tests/specify_cli/upgrade/fixtures/retirement/project-3.2.7.tgz``; its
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
* change nothing on a second run.

Three further states are written by hand in the shape an earlier stable release left
them (the constants below say which release, and why the fixture cannot hold them):
a retired merge-driver line, generated project-local command files, a Codex home.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tarfile
from collections.abc import Mapping
from pathlib import Path

import pytest
import yaml

from specify_cli.lanes.consolidation import merge_driver_attribute_lines
from specify_cli.status.models import Lane, StatusEvent
from specify_cli.version_utils import get_version
from tests._support.status_seed import seed_status_events
from tests.upgrade._legacy_upgrade_fixture import MARKED_COMMAND_FILE, git, prepare_home, upgrade_env

pytestmark = [pytest.mark.integration, pytest.mark.git_repo, pytest.mark.non_sandbox]

_FIXTURE = Path(__file__).resolve().parents[1] / "specify_cli" / "upgrade" / "fixtures" / "retirement" / "project-3.2.7.tgz"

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
#: Command files as releases before 3.1.2 wrote them into the project. The agent folder
#: was git-ignored, so a clone that did not run the 3.1.2 step itself still holds them.
_GENERATED_COMMAND = ".claude/commands/spec-kitty.implement.md"
_OWN_COMMAND = ".claude/commands/spec-kitty.team-notes.md"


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
    (project / _GENERATED_COMMAND).write_text(MARKED_COMMAND_FILE, encoding="utf-8")
    (project / _OWN_COMMAND).write_text("# Notes the team keeps beside the commands\n", encoding="utf-8")
    git(project, env, "init", "-q", "-b", "main")
    git(project, env, "config", "user.email", "fixture@example.com")
    git(project, env, "config", "user.name", "Fixture")
    git(project, env, "add", "-A")
    git(project, env, "commit", "-q", "-m", "project as 3.2.7 left it")
    return project, env


def _init(project: Path, env: Mapping[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "specify_cli", "init", ".", "--ai", "claude", "--non-interactive"],
        cwd=project,
        env=dict(env),
        text=True,
        capture_output=True,
        timeout=300,
        check=False,
    )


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

    first = _init(project, env)
    assert first.returncode == 0, first.stdout + first.stderr

    attributes_after = _lines(project / ".gitattributes")
    # Every line that was there is kept, in order, except the retired mapping; the newer
    # driver lines are added once each.
    kept_before = [line for line in attributes_before if line != _RETIRED_ATTRIBUTE_LINE]
    assert len(kept_before) == len(attributes_before) - 1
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
    assert "Kept your own ignore rule '.kiro/'" in output
    assert _TEAM_FILE in output, "the files git now shows are not listed"

    # Generated copies of what Spec Kitty no longer generates: the unchanged ones are gone,
    # the edited one and the team's own command file are untouched and named.
    assert _profile_copies(project) == {_EDITED_PROFILE}
    assert (project / _EDITED_PROFILE).read_bytes() == edited_profile
    assert f"Kept {_EDITED_PROFILE}" in output
    assert not (project / _GENERATED_COMMAND).exists()
    assert (project / _OWN_COMMAND).is_file()
    assert f"Kept {_OWN_COMMAND}" in output
    assert _recorded_version(project) == get_version()

    snapshot = {name: (project / name).read_bytes() for name in (".gitignore", ".gitattributes", ".kittify/metadata.yaml")}
    status = git(project, env, "status", "--porcelain", "--untracked-files=all").stdout
    second = _init(project, env)
    assert second.returncode == 0, second.stdout + second.stderr
    assert {name: (project / name).read_bytes() for name in snapshot} == snapshot
    assert git(project, env, "status", "--porcelain", "--untracked-files=all").stdout == status
    second_output = " ".join(second.stdout.split())
    assert "Removed" not in second_output
    assert "Recorded Spec Kitty" not in second_output
    assert _profile_copies(project) == {_EDITED_PROFILE}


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


_UNFINISHED_MISSION = "demo-unfinished-01MABMDP"


def test_init_names_an_unfinished_mission_it_cannot_continue_and_changes_nothing_in_it(tmp_path: Path) -> None:
    """A Mission an earlier release left unfinished records no Mission Type definition: warned about, never refused."""
    project, env = _released_project(tmp_path)
    mission_dir = project / "kitty-specs" / _UNFINISHED_MISSION
    mission_dir.mkdir(parents=True)
    meta = {"mission_id": "01MABMDP0FCY4MN0NFN6MF6NQA", "mission_slug": _UNFINISHED_MISSION, "mission_type": "software-dev", "target_branch": "main"}
    (mission_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    (mission_dir / "spec.md").write_text("# Spec\n", encoding="utf-8")
    seed_status_events(
        mission_dir,
        [
            StatusEvent(
                event_id="seed-WP01",
                mission_slug=_UNFINISHED_MISSION,
                wp_id="WP01",
                from_lane=Lane.PLANNED,
                to_lane=Lane.IN_PROGRESS,
                at="2026-01-01T00:00:00+00:00",
                actor="fixture",
                force=True,
                execution_mode="worktree",
            )
        ],
    )
    git(project, env, "add", "-A")
    git(project, env, "commit", "-q", "-m", "an unfinished Mission")
    before = {path.name: path.read_bytes() for path in mission_dir.iterdir() if path.is_file()}

    result = _init(project, env)

    assert result.returncode == 0, result.stdout + result.stderr
    output = " ".join(result.stdout.split())
    assert _UNFINISHED_MISSION in output
    assert "spec-kitty mission-type record" in output
    assert {path.name: path.read_bytes() for path in mission_dir.iterdir() if path.is_file()} == before
    assert _recorded_version(project) == get_version()
