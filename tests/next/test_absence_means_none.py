"""Absence means none (FR-005, SC-005): a definition without a work-package lifecycle has no Work Packages.

Driven through Spec Kitty's own commands in an isolated HOME. The Mission Type has the
step ids Core once read as its incumbent work-package steps (``implement``, ``review``),
as Open Packs' ``cave-dev`` and ``qa`` do, and declares no ``work_package_lifecycle``. No
step id selects a lifecycle any more, so:

* ``next`` runs it on its own step transitions to its end, handing out no Work Package;
* every command that acts on a Work Package refuses it ``MISSION_HAS_NO_WORK_PACKAGES``, and
  writes nothing; a Mission whose record is absent or altered refuses by that error's own code;
* a definition that declares Work Package moves without a lifecycle is insufficient and
  ``mission-type add`` refuses it ``WORK_PACKAGE_LIFECYCLE_MISSING``, naming the steps and
  what to author; the same definition with its lifecycle is supplied (positive control);
* Core's incumbent lifecycle is gone: its symbols no longer import.
"""

from __future__ import annotations

import importlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

from specify_cli.status.models import Lane, StatusEvent
from tests._support.mission_definition import PINNED_DEFINITIONS
from tests._support.status_seed import seed_status_events

pytestmark = [pytest.mark.integration, pytest.mark.git_repo, pytest.mark.slow, pytest.mark.timeout(600)]

_CLI = [sys.executable, "-m", "specify_cli"]
_TYPE = "incumbent-shaped"
_STEPS = ("specify", "implement", "review", "accept")
_DEFINITION = f"""\
schema_version: '1.0'
id: {_TYPE}
title: Incumbent-shaped
description: Steps named as Core's old work-package steps, and no work-package lifecycle.
steps:
""" + "".join(f"- id: {step}\n  title: {step.title()}\n  prompt_path: steps/{step}.prompt.md\n" for step in _STEPS)


def _env(base: Path) -> dict[str, str]:
    env = dict(os.environ)
    for key in ("home", "xc", "xcache", "xd"):
        (base / key).mkdir(parents=True, exist_ok=True)
    env.update(
        HOME=str(base / "home"),
        XDG_CONFIG_HOME=str(base / "xc"),
        XDG_CACHE_HOME=str(base / "xcache"),
        XDG_DATA_HOME=str(base / "xd"),
        SPEC_KITTY_NO_UPGRADE_CHECK="1",
        SPEC_KITTY_NON_INTERACTIVE="1",
        COLUMNS="500",
        NO_COLOR="1",
    )
    return env


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True)


def _run(repo: Path, env: dict[str, str], *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([*_CLI, *args], cwd=repo, env=env, capture_output=True, text=True, check=False)


def _json(text: str) -> dict[str, Any]:
    loaded: dict[str, Any] = json.JSONDecoder().raw_decode(text[text.index("{") :])[0]
    return loaded


def _project(tmp_path: Path) -> tuple[Path, dict[str, str]]:
    repo = tmp_path / "repo"
    repo.mkdir()
    env = _env(tmp_path)
    for args in (
        ("init", "-q", "-b", "trunk"),
        ("config", "user.name", "QA"),
        ("config", "user.email", "qa@example.invalid"),
        ("config", "commit.gpgsign", "false"),
        ("commit", "-q", "--allow-empty", "-m", "root"),
    ):
        _git(repo, *args)
    (repo / ".kittify").mkdir()
    (repo / ".gitignore").write_text(".kittify/runtime/\n", encoding="utf-8")
    return repo, env


def _write_type(directory: Path, definition: str) -> Path:
    (directory / "steps").mkdir(parents=True)
    type_id = yaml.safe_load(definition)["id"]
    (directory / f"{type_id}.mission-type.yaml").write_text(definition, encoding="utf-8")
    for step in yaml.safe_load(definition)["steps"]:
        (directory / step["prompt_path"]).write_text(f"# {step['id']}\n\nDo this step.\n", encoding="utf-8")
    return directory


@pytest.fixture
def mission(tmp_path: Path) -> tuple[Path, dict[str, str], str]:
    repo, env = _project(tmp_path)
    _write_type(repo / ".kittify" / "mission-types" / _TYPE, _DEFINITION)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "supply")
    proc = _run(repo, env, "agent", "mission", "create", "plain", "--mission-type", _TYPE, "--json")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    slug = str(_json(proc.stdout)["mission_slug"])
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "--allow-empty", "-m", "create")
    return repo, env, slug


@pytest.mark.parametrize("with_files", [False, True], ids=["no-files", "work-package-files-on-disk"])
def test_a_mission_without_work_packages_runs_its_steps_to_end(mission: tuple[Path, dict[str, str], str], with_files: bool) -> None:
    repo, env, slug = mission
    if with_files:
        _author_work_package_files(repo, slug)
        _git(repo, "add", "-A")
        _git(repo, "commit", "-qm", "files")
    issued = []
    for _ in range(len(_STEPS) + 1):
        proc = _run(repo, env, "next", "--agent", "claude", "--mission", slug, "--json", "--result", "success")
        assert proc.returncode == 0, proc.stdout + proc.stderr
        decision = _json(proc.stdout)
        if decision["kind"] == "terminal":
            break
        assert decision["kind"] == "step", decision
        assert not decision.get("wp_id"), decision  # no Work Package is ever handed out
        issued.append(decision["step_id"])
    assert issued == list(_STEPS)
    assert decision["kind"] == "terminal", decision


#: Every command that acts on a Work Package, by what follows ``spec-kitty`` (the Mission is appended).
_WORK_PACKAGE_COMMANDS = {
    "move-task": ("agent", "tasks", "move-task", "WP01", "--to", "claimed", "--agent", "claude", "--json"),
    "mark-status": ("agent", "tasks", "mark-status", "T001", "--status", "done", "--json"),
    "add-history": ("agent", "tasks", "add-history", "WP01", "--note", "n", "--json"),
    "tasks-finalize": ("agent", "tasks", "finalize-tasks", "--json"),
    "mission-finalize": ("agent", "mission", "finalize-tasks", "--json"),
    "map-requirements": ("agent", "tasks", "map-requirements", "--wp", "WP01", "--refs", "FR-001", "--json"),
    "status-emit": ("agent", "status", "emit", "WP01", "--to", "claimed", "--actor", "claude", "--json"),
    "action-implement": ("agent", "action", "implement", "WP01", "--agent", "claude"),
    "action-review": ("agent", "action", "review", "WP01", "--agent", "claude"),
    "implement": ("implement", "WP01"),
}
_WP_FILE = """\
---
work_package_id: WP01
title: One
dependencies: []
requirement_refs: []
owned_files: [src/a.py]
authoritative_surface: src/
execution_mode: code_change
subtasks: [T001]
---
# WP01

- [ ] T001 do it
"""


def _state(repo: Path) -> tuple[str, str]:
    """The checkout's HEAD and its uncommitted paths."""

    def out(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True).stdout

    return out("rev-parse", "HEAD"), out("status", "--porcelain")


def _refusals(repo: Path, env: dict[str, str], slug: str, code: str) -> None:
    """Every Work Package command refuses with ``code`` and leaves the checkout as it was."""
    before = _state(repo)
    wrong: dict[str, str] = {}
    for name, args in _WORK_PACKAGE_COMMANDS.items():
        proc = _run(repo, env, *args, "--mission", slug)
        if proc.returncode == 0 or code not in proc.stdout + proc.stderr:
            wrong[name] = proc.stdout + proc.stderr
        if _state(repo) != before:
            wrong[name] = f"wrote: {_state(repo)}"
    assert not wrong, wrong


def _author_work_package_files(repo: Path, slug: str) -> Path:
    """Work Package files on disk, which give a Mission no Work Packages; returns the Mission directory."""
    mission_dir = repo / "kitty-specs" / slug
    (mission_dir / "tasks").mkdir(exist_ok=True)
    (mission_dir / "tasks" / "WP01-one.md").write_text(_WP_FILE, encoding="utf-8")
    (mission_dir / "tasks.md").write_text("# Tasks\n\n## WP01 One\n\n- [ ] T001 do it\n", encoding="utf-8")
    (mission_dir / "spec.md").write_text("# Spec\n", encoding="utf-8")
    (repo / "src").mkdir(exist_ok=True)
    (repo / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
    return mission_dir


def test_work_package_commands_refuse_a_mission_without_work_packages(mission: tuple[Path, dict[str, str], str]) -> None:
    repo, env, slug = mission
    _author_work_package_files(repo, slug)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "files")

    _refusals(repo, env, slug, "MISSION_HAS_NO_WORK_PACKAGES")


@pytest.mark.parametrize("record", ["absent", "altered"])
def test_work_package_commands_refuse_a_record_they_cannot_read_by_its_own_code(mission: tuple[Path, dict[str, str], str], record: str) -> None:
    """The unavailable-input case is kept apart from a Mission without Work Packages (FR-005)."""
    repo, env, slug = mission
    recorded = _author_work_package_files(repo, slug) / "mission-type"
    if record == "absent":
        shutil.rmtree(recorded)
    else:
        path = recorded / f"{_TYPE}.mission-type.yaml"
        path.write_text(path.read_text(encoding="utf-8").replace("title: Implement", "title: Changed"), encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", record)

    _refusals(repo, env, slug, "MISSION_DEFINITION_NOT_FOUND" if record == "absent" else "MISSION_DEFINITION_ALTERED")


def test_status_validate_finds_no_illegal_transition_in_a_mission_without_work_packages(mission: tuple[Path, dict[str, str], str]) -> None:
    repo, env, slug = mission
    _run(repo, env, "agent", "status", "materialize", "--mission", slug, "--json")
    proc = _run(repo, env, "agent", "status", "validate", "--mission", slug, "--json")
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_status_validate_warns_about_history_it_has_no_lifecycle_to_check_by(tmp_path: Path) -> None:
    """A Mission landed before definitions were recorded keeps sound history: validation says it was not checked, and passes."""
    repo, env = _project(tmp_path)
    mission_dir = repo / "kitty-specs" / "old-mission"
    mission_dir.mkdir(parents=True)
    (mission_dir / "meta.json").write_text(json.dumps({"mission_slug": "old-mission", "mission_type": "software-dev"}), encoding="utf-8")
    event = StatusEvent(
        event_id="01HXYZ0000000000000000000A",
        mission_slug="old-mission",
        wp_id="WP01",
        from_lane=Lane.PLANNED,
        to_lane=Lane.CLAIMED,
        at="2026-02-08T12:00:00+00:00",
        actor="claude",
        force=False,
        execution_mode="worktree",
    )
    seed_status_events(mission_dir, [event], record_definition=False)
    _run(repo, env, "agent", "status", "materialize", "--mission", "old-mission", "--json")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "old")

    proc = _run(repo, env, "agent", "status", "validate", "--mission", "old-mission", "--json")

    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "MISSION_DEFINITION_NOT_FOUND" in str(_json(proc.stdout)["warnings"]), proc.stdout


def _add(repo: Path, env: dict[str, str], source: Path) -> subprocess.CompletedProcess[str]:
    return _run(repo, env, "mission-type", "add", str(source), "--json")


def test_a_definition_with_moves_and_no_lifecycle_is_refused_at_supply(tmp_path: Path) -> None:
    repo, env = _project(tmp_path)
    lifecycle_free = tmp_path / "staging" / "software-dev"
    shutil.copytree(PINNED_DEFINITIONS / "software-dev", lifecycle_free)
    path = lifecycle_free / "software-dev.mission-type.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    del data["work_package_lifecycle"]
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    declaring = [step["id"] for step in data["steps"] if step.get("work_package_moves") or step.get("completes_when")]
    assert declaring, "the pinned software-dev declares Work Package moves"

    refused = _add(repo, env, lifecycle_free)
    assert refused.returncode != 0
    payload = _json(refused.stdout)
    assert payload["error"]["code"] == "WORK_PACKAGE_LIFECYCLE_MISSING", payload
    message = payload["error"]["message"]
    assert all(repr(step) in message for step in declaring), message
    assert "work_package_lifecycle" in message
    assert "foundation" not in message and "::" not in message  # names no pack
    assert not (repo / ".kittify" / "mission-types" / "software-dev").exists()

    supplied = _add(repo, env, PINNED_DEFINITIONS / "software-dev")
    assert supplied.returncode == 0, supplied.stdout + supplied.stderr
    assert (repo / ".kittify" / "mission-types" / "software-dev" / "software-dev.mission-type.yaml").is_file()


@pytest.mark.parametrize("name", ["LegacyLifecycle", "legacy_interpretation", "legacy_step_work", "INCUMBENT_STEP_IDS", "_incumbent_lifecycle"])
def test_core_holds_no_incumbent_lifecycle(name: str) -> None:
    importlib.import_module("runtime.next.lifecycle_definition")  # the module itself still imports
    with pytest.raises(ImportError):
        exec(f"from runtime.next.lifecycle_definition import {name}", {})
