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
* change nothing on a second run.
"""

from __future__ import annotations

import subprocess
import sys
import tarfile
from collections.abc import Mapping
from pathlib import Path

import pytest

from specify_cli.lanes.consolidation import merge_driver_attribute_lines
from tests.upgrade._legacy_upgrade_fixture import git, prepare_home, upgrade_env

pytestmark = [pytest.mark.integration, pytest.mark.git_repo, pytest.mark.non_sandbox]

_FIXTURE = Path(__file__).resolve().parents[1] / "specify_cli" / "upgrade" / "fixtures" / "retirement" / "project-3.2.7.tgz"

#: Lines the team wrote, placed above Spec Kitty's marker: not Spec Kitty's to remove.
_TEAM_IGNORE_LINES = ("node_modules/", ".kiro/")
_TEAM_ATTRIBUTE_LINE = "*.png binary"
#: A file the team shares, which the 3.2.7 whole-folder line hid.
_TEAM_FILE = ".claude/settings.json"
#: A file Spec Kitty generates for the configured agent; it stays ignored.
_GENERATED_FILE = ".claude/skills/spec-kitty-status/SKILL.md"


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
    attributes.write_text(_TEAM_ATTRIBUTE_LINE + "\n" + attributes.read_text(encoding="utf-8"), encoding="utf-8")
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


def test_init_converges_a_released_3_2_7_project_and_a_second_run_changes_nothing(tmp_path: Path) -> None:
    project, env = _released_project(tmp_path)
    attributes_before = _lines(project / ".gitattributes")
    ignore_before = _lines(project / ".gitignore")
    newer_driver_lines = [line for line in merge_driver_attribute_lines() if line not in attributes_before]
    # What the fixture must hold for the checks below to mean anything.
    assert newer_driver_lines, "the 3.2.7 fixture already maps every registered merge driver"
    assert ".claude/" in ignore_before
    assert _ignored(project, env, _TEAM_FILE)

    first = _init(project, env)
    assert first.returncode == 0, first.stdout + first.stderr

    attributes_after = _lines(project / ".gitattributes")
    # Every line that was there is kept, in order; the newer driver lines are added once each.
    assert attributes_after[: len(attributes_before)] == attributes_before
    assert sorted(attributes_after[len(attributes_before) :]) == sorted(newer_driver_lines)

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

    snapshot = {name: (project / name).read_bytes() for name in (".gitignore", ".gitattributes")}
    status = git(project, env, "status", "--porcelain", "--untracked-files=all").stdout
    second = _init(project, env)
    assert second.returncode == 0, second.stdout + second.stderr
    assert {name: (project / name).read_bytes() for name in snapshot} == snapshot
    assert git(project, env, "status", "--porcelain", "--untracked-files=all").stdout == status
    assert "Removed the whole-folder agent ignore lines" not in " ".join(second.stdout.split())
