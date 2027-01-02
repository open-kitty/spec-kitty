"""Drive a default-topology Mission through the real CLI, with nothing mocked.

Each command is a child process, unless the journey is ``in_process``: then the coverage gate counts it.

``start_default_mission`` runs ``init``, ``agent mission create`` (no ``--topology``), commits a
spec, a plan and one code work package per entry of *owned*, then runs ``finalize-tasks`` and
``record-analysis``. The Mission's files live in its own worktree from create on, and the repository
root checkout stays on ``main``; three or more code work packages settle it ``lanes_with_coord``. No ``--force`` and no protected-branch override is used anywhere.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from tests._support.default_ledger import use_real_services
from tests._support.in_process_cli import run_cli
from tests._support.mission_definition import supply_mission_types
from tests._support.mission_layout import move_to_root, worktree_of

__all__ = ["Journey", "git", "start_default_mission", "start_project"]

#: The child inherits the run's ``PYTHONPATH``, which lists this checkout's ``src`` first
#: (``tests/_support/checkout_pythonpath.py``): it never imports a stale install.
_CLI = [sys.executable, "-m", "specify_cli"]
#: Overrides a developer or CI shell may export; a journey that honoured them would prove less.
_OVERRIDES = ("SPEC_KITTY_ALLOW_PROTECTED_BRANCH_COMMITS", "SPEC_KITTY_SKIP_PRE_REVIEW_GATE", "SPEC_KITTY_ORIGIN_CHECK")


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def _isolated_env(home: Path) -> dict[str, str]:
    env = dict(os.environ)
    for name in _OVERRIDES:
        env.pop(name, None)
    env.update(
        HOME=str(home / "home"),
        XDG_CONFIG_HOME=str(home / "xc"),
        XDG_CACHE_HOME=str(home / "xcache"),
        XDG_DATA_HOME=str(home / "xd"),
        SPEC_KITTY_NO_UPGRADE_CHECK="1",
        SPEC_KITTY_NON_INTERACTIVE="1",
        SPEC_KITTY_WORKTREE_REMOVAL_DELAY="0",
        # Wide enough that a path or a command in the output is never wrapped mid-token.
        COLUMNS="400",
    )
    for key in ("home", "xc", "xcache", "xd"):
        (home / key).mkdir(parents=True, exist_ok=True)
    return env


@dataclass(frozen=True)
class Journey:
    repo: Path
    env: dict[str, str]
    slug: str
    in_process: bool = False

    @property
    def mission_dir(self) -> Path:
        """The Mission's directory in the coordination worktree (where a settled default Mission keeps it)."""
        return self.repo / ".worktrees" / f"{self.slug}-coord" / "kitty-specs" / self.slug

    def sk(self, *args: str, cwd: Path | None = None, check: bool = False) -> subprocess.CompletedProcess[str]:
        """Run ``spec-kitty <args>`` from *cwd* (default: the repository root checkout)."""
        where = cwd or self.repo
        if self.in_process:
            proc = run_cli(where, self.env, *args)
        else:
            proc = subprocess.run([*_CLI, *args], cwd=where, env=self.env, capture_output=True, text=True, timeout=400)
        if check and proc.returncode != 0:
            raise AssertionError(f"journey step failed: spec-kitty {' '.join(args)}\nrc={proc.returncode}\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}")
        return proc

    def lane_id(self, wp: str) -> str:
        manifest = json.loads((self.mission_dir / "lanes.json").read_text(encoding="utf-8"))
        return next(str(lane["lane_id"]) for lane in manifest["lanes"] if wp in lane["wp_ids"])

    def lane_checkout(self, wp: str) -> Path:
        return self.repo / ".worktrees" / f"{self.slug}-{self.lane_id(wp)}"

    def lane_branch(self, wp: str) -> str:
        return git(self.lane_checkout(wp), "branch", "--show-current")

    def implement(self, wp: str, *, agent: str) -> Path:
        """Claim *wp* and return its lane checkout."""
        self.sk("agent", "action", "implement", wp, "--agent", agent, "--mission", self.slug, check=True)
        checkout = self.lane_checkout(wp)
        assert checkout.is_dir(), f"implement did not create the lane checkout {checkout}"
        return checkout

    def move(self, wp: str, lane: str, *, agent: str, cwd: Path | None = None, json_output: bool = False) -> subprocess.CompletedProcess[str]:
        """``agent tasks move-task``, never forced."""
        extra = ("--json",) if json_output else ()
        return self.sk("agent", "tasks", "move-task", wp, "--to", lane, "--agent", agent, "--note", f"{lane} by {agent}", "--mission", self.slug, *extra, cwd=cwd)

    def lanes(self) -> dict[str, str]:
        status = self.sk("agent", "tasks", "status", "--mission", self.slug, "--json", check=True)
        return {str(wp["id"]): str(wp["lane"]) for wp in json.loads(status.stdout)["work_packages"]}

    def tree(self, ref: str) -> set[str]:
        """Every path committed on *ref*."""
        return set(git(self.repo, "ls-tree", "-r", "--name-only", ref).splitlines())


def _wp_file(wp: str, subtask: str, owned: str) -> str:
    return (
        f"---\nwork_package_id: {wp}\ntitle: {wp}\ndependencies: []\nrequirement_refs: [FR-001]\n"
        f"authoritative_surface: {owned.split('*')[0]}\nowned_files:\n  - {owned}\nsubtasks:\n  - {subtask}\n---\n# {wp}\n\n- [ ] {subtask} do\n"
    )


def start_project(tmp_path: Path, *, base_files: Mapping[str, str] | None = None) -> Journey:
    """An initialized repository on ``main`` with no Mission in it; ``slug`` is empty."""
    use_real_services()
    env = _isolated_env(tmp_path)
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "user.name", "QA")
    git(repo, "config", "user.email", "qa@example.invalid")
    git(repo, "config", "commit.gpgsign", "false")
    bootstrap = Journey(repo, env, "")
    bootstrap.sk("init", "--ai", "claude", "--non-interactive", check=True)
    supply_mission_types(repo)  # FR-003: the project supplies its definitions
    (repo / "src").mkdir(exist_ok=True)
    (repo / "src" / "shared.py").write_text("A = 1\n", encoding="utf-8")
    for rel, text in (base_files or {}).items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "init")
    return bootstrap


def start_default_mission(tmp_path: Path, owned: Mapping[str, str], *, base_files: Mapping[str, str] | None = None, root_layout: bool = False) -> Journey:
    """A finalized default Mission with one code work package per ``{wp_id: owned glob}`` entry.

    Work package ``WPnn`` carries the single subtask ``Tn``. The repository holds one tracked
    file no work package owns, ``src/shared.py``, plus *base_files* (``{path: text}``), all
    committed on ``main`` before the Mission is created. The CLI children read back the status they
    record, so the test runs on the real Events services. *root_layout* makes it the Mission a release
    up to 4.0.0 created, with its branch checked out in the repository root checkout (#7909).
    """
    bootstrap = start_project(tmp_path, base_files=base_files)
    repo, env = bootstrap.repo, bootstrap.env
    created = bootstrap.sk(
        *("agent", "mission", "create", "fx", "--mission-type", "software-dev", "--branch-strategy", "already-confirmed"),
        *("--target-branch", "main", "--friendly-name", "fx", "--purpose-tldr", "fx", "--purpose-context", "QA fixture.", "--json"),
        check=True,
    )
    slug = str(json.loads(created.stdout)["mission_slug"])
    journey = Journey(repo, env, slug)
    planning = move_to_root(repo, slug) if root_layout else worktree_of(repo, slug) / "kitty-specs" / slug
    (planning / "spec.md").write_text("# Spec\n\n## Requirements\n\n- **FR-001**: things work.\n", encoding="utf-8")
    (planning / "plan.md").write_text("# Plan\n\nModules.\n", encoding="utf-8")
    (planning / "tasks").mkdir(exist_ok=True)
    sections = "".join(f"## Work Package {wp}: {wp}\n\n**Dependencies**: None\n\nRequirement refs: FR-001\n\n- [ ] T{int(wp[2:])} do\n\n" for wp in owned)
    (planning / "tasks.md").write_text(f"# Tasks\n\n{sections}", encoding="utf-8")
    for wp, glob in owned.items():
        (planning / "tasks" / f"{wp}-work.md").write_text(_wp_file(wp, f"T{int(wp[2:])}", glob), encoding="utf-8")
    git(planning, "add", "-A")
    git(planning, "commit", "-qm", "planning")
    journey.sk("agent", "mission", "finalize-tasks", "--mission", slug, "--json", check=True)
    analysis = tmp_path / "analysis.md"
    analysis.write_text("# Analysis\n\nNo blocking findings.\n", encoding="utf-8")
    journey.sk("agent", "mission", "record-analysis", "--mission", slug, "--input-file", str(analysis), check=True)
    return journey
