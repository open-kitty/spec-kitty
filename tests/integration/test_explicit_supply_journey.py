"""SC-002: an ungoverned project runs a Mission from a definition it supplied explicitly (US1, FR-004, FR-005).

The journey drives the real CLI (this checkout's ``src``) in a fresh repository:
``init --mission-type <pinned Open Packs software-dev>`` -> ``agent mission create``
-> ``next`` -> planning -> implement -> review -> accept -> ``consolidate``. No pack
is bundled or fetched: the only definition the project has is the one ``init`` was
given, a pinned copy of Open Packs ``packs/foundation/missions/software-dev``
(research R-07, :data:`tests._support.mission_definition.OPEN_PACKS_SHA`).

Controls on the same fixtures:

* the source definition is changed after ``init``; the step ``next`` issues does not
  carry the change (the project runs its supplied copy, the Mission its recorded one);
* a second supply of the same id refuses and leaves the first copy intact;
* ``init`` with no ``--mission-type`` says how to supply one, and ``create`` then
  refuses with ``MISSION_DEFINITION_NOT_FOUND`` naming the command and writes nothing.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests._support.mission_layout import checkout_of, mission_dir_of
from tests._support.git_env import remove_inherited_git_config_env
from tests._support.mission_definition import PINNED_DEFINITIONS

pytestmark = [pytest.mark.usefixtures("real_events"), pytest.mark.integration, pytest.mark.git_repo, pytest.mark.non_sandbox, pytest.mark.slow]

_SRC = str(Path(__file__).resolve().parents[2] / "src")
_TOPIC = "work"
_SENTINEL = "SOURCE-CHANGED-AFTER-SUPPLY-7f2c"

_SPEC = (
    "# demo\n\n## Functional Requirements\n\n"
    "| ID | Requirement | Acceptance Criteria | Status |\n| --- | --- | --- | --- |\n"
    "| FR-001 | The work package adds a greeting module. | The module exists and is committed. | proposed |\n"
)
_TASKS = "# Work Packages\n\n## Work Package WP01: wp01\n\n### Included Subtasks\n- [ ] T01 Create the wp01 module\n"
_WP01 = """---
work_package_id: "WP01"
title: "wp01"
dependencies: []
requirement_refs: [FR-001]
subtasks:
  - "T01"
owned_files:
  - "src/wp01/**"
authoritative_surface: "src/wp01/"
---

# Work Package Prompt: WP01 -- wp01

- [ ] T01 Create the wp01 module
"""


@pytest.fixture(autouse=True)
def _no_inherited_git_config_env(monkeypatch: pytest.MonkeyPatch) -> None:
    remove_inherited_git_config_env(monkeypatch)


class _Project:
    def __init__(self, tmp_path: Path) -> None:
        self.root = tmp_path / "project"
        self.root.mkdir()
        home = tmp_path / "home"
        home.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "SPECIFY_REPO_ROOT"))}
        self.env.update(
            PYTHONPATH=os.pathsep.join(p for p in (_SRC, os.environ.get("PYTHONPATH")) if p),
            NO_COLOR="1",
            COLUMNS="200",
            HOME=str(home),
            USERPROFILE=str(home),
            SPEC_KITTY_HOME=str(home),
            XDG_CONFIG_HOME=str(home / ".config"),
            XDG_STATE_HOME=str(home / ".local" / "state"),
            XDG_CACHE_HOME=str(home / ".cache"),
            XDG_DATA_HOME=str(home / ".local" / "share"),
            GIT_AUTHOR_NAME="t",
            GIT_AUTHOR_EMAIL="t@e",
            GIT_COMMITTER_NAME="t",
            GIT_COMMITTER_EMAIL="t@e",
            GIT_CONFIG_NOSYSTEM="1",
            SPEC_KITTY_NO_UPGRADE_CHECK="1",
            SPEC_KITTY_WORKTREE_REMOVAL_DELAY="0",
        )
        self.git("init", "-q", "-b", "main")
        self.git("commit", "-q", "--allow-empty", "-m", "root")

    def git(self, *args: str, cwd: Path | None = None) -> str:
        return subprocess.run(["git", *args], cwd=cwd or self.root, env=self.env, check=True, capture_output=True, text=True).stdout.strip()

    def cli(self, *args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "specify_cli", *args], cwd=cwd or self.root, env=self.env, capture_output=True, text=True, timeout=300, check=False
        )

    def ok(self, *args: str, cwd: Path | None = None) -> str:
        result = self.cli(*args, cwd=cwd)
        assert result.returncode == 0, f"spec-kitty {' '.join(args)} failed:\n{result.stdout}\n{result.stderr}"
        return result.stdout + result.stderr

    def commit_all(self, message: str, cwd: Path | None = None) -> None:
        self.git("add", "-A", cwd=cwd)
        self.git("commit", "-qm", message, cwd=cwd)

    def tree_listing(self) -> list[str]:
        """Every path under the project, ``.git`` excluded: what a refusal must leave unchanged."""
        return sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*") if ".git" not in p.relative_to(self.root).parts)


def _flat(text: str) -> str:
    return " ".join(text.split())


def _json(text: str) -> dict[str, object]:
    data = json.JSONDecoder().raw_decode(text[text.index("{") :])[0]
    assert isinstance(data, dict)
    return data


def _supplied_copy(tmp_path: Path) -> Path:
    source = tmp_path / "open-packs" / "software-dev"
    shutil.copytree(PINNED_DEFINITIONS / "software-dev", source)
    return source


def test_an_explicitly_supplied_software_dev_runs_from_init_to_consolidate(tmp_path: Path) -> None:
    project = _Project(tmp_path)
    source = _supplied_copy(tmp_path)

    init_out = project.ok("init", "--non-interactive", "--ai", "claude", "--mission-type", str(source))
    assert "Mission Types supplied: software-dev" in _flat(init_out)
    supplied = project.root / ".kittify" / "mission-types" / "software-dev"
    assert project.git("ls-files", "--", ".kittify/mission-types/software-dev/software-dev.mission-type.yaml"), "init commits the supplied definition"
    assert not project.git("status", "--porcelain")

    # Control: a second supply of the same id refuses and leaves the first copy intact.
    before = {p.relative_to(supplied).as_posix(): p.read_bytes() for p in supplied.rglob("*") if p.is_file()}
    duplicate = project.cli("mission-type", "add", str(source), "--json")
    assert duplicate.returncode == 1
    assert '"code": "MISSION_DEFINITION_DUPLICATE"' in duplicate.stdout
    assert {p.relative_to(supplied).as_posix(): p.read_bytes() for p in supplied.rglob("*") if p.is_file()} == before

    # Control: the source changes after supply; the project runs its own copy.
    for step_prompt in (source / "steps").glob("*.prompt.md"):
        step_prompt.write_text(step_prompt.read_text(encoding="utf-8") + f"\n{_SENTINEL}\n", encoding="utf-8")

    project.git("checkout", "-q", "-b", _TOPIC)
    created = _json(project.ok("agent", "mission", "create", "demo", "--mission-type", "software-dev", "--json"))
    slug = str(created["mission_slug"])
    folder = mission_dir_of(project.root, slug)
    assert (folder / "mission-type" / "software-dev.mission-type.yaml").is_file(), "create records the supplied definition"

    step = _json(project.ok("next", "--agent", "claude", "--mission", slug, "--result", "success", "--json"))
    assert step["kind"] == "step", step
    assert step["origin"] == {"mission_tier": "recorded", "mission_path": str(folder / "mission-type")}
    prompt = Path(str(step["prompt_file"])).read_text(encoding="utf-8")
    assert f"Step: {step['step_id']}" in prompt or f"({step['step_id']})" in prompt, prompt[:400]
    assert "(software-dev)" in prompt, prompt[:400]
    assert _SENTINEL not in prompt

    (folder / "spec.md").write_text(_SPEC, encoding="utf-8")
    project.commit_all("spec", checkout_of(project.root, slug))
    project.ok("agent", "mission", "setup-plan", "--mission", slug, "--json")
    (folder / "plan.md").write_text("# Implementation Plan\n\n## Technical Context\n\n", encoding="utf-8")
    (folder / "tasks.md").write_text(_TASKS, encoding="utf-8")
    (folder / "tasks").mkdir(exist_ok=True)
    (folder / "tasks" / "WP01-wp01.md").write_text(_WP01, encoding="utf-8")
    project.commit_all("plan and tasks", checkout_of(project.root, slug))
    project.ok("agent", "mission", "finalize-tasks", "--mission", slug, "--json")
    analysis = tmp_path / "analysis.md"
    analysis.write_text("# Analysis Report\n\nNo issues found. Every requirement maps to a work package.\n", encoding="utf-8")
    project.ok("agent", "mission", "record-analysis", "--mission", slug, "--input-file", str(analysis), "--agent", "claude")

    implemented = project.ok("agent", "action", "implement", "WP01", "--mission", slug, "--agent", "claude")
    lane = re.search(r"\(Lane [^:]+: ([^)]+)\)", implemented)
    workspace = project.root / lane.group(1).strip() if lane else checkout_of(project.root, slug)
    (workspace / "src" / "wp01").mkdir(parents=True)
    (workspace / "src" / "wp01" / "__init__.py").write_text('GREETING = "hello from WP01"\n', encoding="utf-8")
    project.git("add", "--", "src/wp01", cwd=workspace)
    project.git("commit", "-qm", "implement WP01", cwd=workspace)
    project.ok("agent", "tasks", "mark-status", "T01", "--status", "done", "--mission", slug)
    project.ok("agent", "tasks", "move-task", "WP01", "--to", "for_review", "--mission", slug, "--agent", "claude")
    project.ok("agent", "action", "review", "WP01", "--mission", slug, "--agent", "reviewer")
    project.ok("agent", "tasks", "move-task", "WP01", "--to", "approved", "--mission", slug, "--agent", "reviewer", "--note", "reviewed")
    project.ok("agent", "acceptance-verdict", "--mission", slug, "--criterion", "FR-001", "--result", "pass", "--actor", "operator", "--evidence", "test")
    project.ok("accept", "--mission", slug, "--json", "--lenient")
    project.ok("consolidate", "--mission", slug, "--yes")

    assert project.git("show", f"{_TOPIC}:src/wp01/__init__.py") == 'GREETING = "hello from WP01"'
    recorded = project.git("show", f"{_TOPIC}:kitty-specs/{slug}/mission-type/steps/discovery.prompt.md")
    assert _SENTINEL not in recorded


def test_without_a_supplied_definition_init_says_how_and_create_refuses_writing_nothing(tmp_path: Path) -> None:
    project = _Project(tmp_path)

    init_out = _flat(project.ok("init", "--non-interactive", "--ai", "claude"))
    assert "spec-kitty mission-type add <path>" in init_out
    assert not (project.root / ".kittify" / "mission-types").exists(), "no default definition is placed"
    if project.git("status", "--porcelain"):
        project.commit_all("init")
    project.git("checkout", "-q", "-b", _TOPIC)
    head, listing = project.git("rev-parse", "HEAD"), project.tree_listing()

    refused = project.cli("agent", "mission", "create", "demo", "--mission-type", "software-dev", "--json")

    assert refused.returncode != 0
    text = _flat(refused.stdout + refused.stderr)
    assert "MISSION_DEFINITION_NOT_FOUND" in text
    assert "spec-kitty mission-type add <path>" in text
    assert project.git("rev-parse", "HEAD") == head
    assert project.tree_listing() == listing
    assert not project.git("status", "--porcelain")

    # The control on the same project: supply it, and the same create succeeds.
    project.ok("mission-type", "add", str(_supplied_copy(tmp_path)))
    project.commit_all("supply software-dev")
    created = _json(project.ok("agent", "mission", "create", "demo", "--mission-type", "software-dev", "--json"))
    assert (mission_dir_of(project.root, str(created["mission_slug"])) / "mission-type").is_dir()


def test_init_refuses_an_invalid_supply_before_writing_anything(tmp_path: Path) -> None:
    project = _Project(tmp_path)
    misnamed = tmp_path / "my-copy"
    shutil.copytree(PINNED_DEFINITIONS / "software-dev", misnamed)
    listing = project.tree_listing()

    refused = project.cli("init", "--non-interactive", "--ai", "claude", "--mission-type", str(misnamed))

    assert refused.returncode == 1
    assert "MISSION_DEFINITION_ID_MISMATCH" in _flat(refused.stdout + refused.stderr)
    assert project.tree_listing() == listing
