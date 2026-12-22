"""Red-first reproduction of OPEN P0 #5756: the commit guard is silently not installed where git reads hooks.

A project that sets ``policy.commit_guard.mode: block`` asks Spec Kitty to refuse a
lane commit outside the work package's ``owned_files``. ``implement`` installs that
guard as a ``pre-commit`` hook, but it writes it to the literal
``<repo_root>/.git/hooks`` (``policy/hook_installer.py::install``), not to the
hooks directory git actually reads (``git rev-parse --git-path hooks``). Two
ordinary layouts make the guard inert with no message, and ``implement`` exits 0:

* ``.git`` is a file (``git init --separate-git-dir``, a submodule): creating
  ``.git/hooks`` fails, ``install_commit_guard`` swallows the ``OSError`` and
  returns ``None``, and ``implement`` prints nothing about it.
* a repository-local ``core.hooksPath`` outside the working tree: the hook is
  written to ``.git/hooks``, which git never consults.

The lane-tip recorder installed in the same run already resolves the real hooks
directory, so the two installers disagree.

Each scenario drives the real CLI: ``init``, ``mode: block``, a ``lanes`` Mission
whose WP01 owns ``src/a/**``, ``implement WP01``, then a real ``git commit`` in the
lane of a file under ``src/b/``. The oracle is the outcome, not a mechanism: the
out-of-scope commit must be refused, or ``implement`` must say the commit guard
could not be installed. In a plain repository the same commit is refused (the
control, verified when this reproduction was written).

The ``core.hooksPath`` case uses a directory outside the working tree on purpose:
whether a guard may be written into a tracked in-tree hooks directory (husky's
``.husky``) is a design question for the fix (#7420 was reverted over it), not
part of this reproduction.

Marked ``p0_repro`` (ADR 2026-07-17-1): held out of every per-PR lane and run only
in the nightly ``p0-repro`` job. Run it locally with
``SPEC_KITTY_RUN_P0_REPRO=1 uv run --frozen pytest tests/integration/test_p0_repro_5756_commit_guard_hooks_dir.py -q``.
The fix PR removes the marker.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from tests._support.mission_definition import supply_mission_types

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

RunCli = Callable[..., subprocess.CompletedProcess[str]]

_TARGET = "qa-target"


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True)


def _ok(proc: subprocess.CompletedProcess[str], what: str) -> subprocess.CompletedProcess[str]:
    assert proc.returncode == 0, f"setup step failed: {what} (rc={proc.returncode})\nstdout:\n{proc.stdout[-2000:]}\nstderr:\n{proc.stderr[-2000:]}"
    return proc


def _configure_identity(repo: Path) -> None:
    for key, value in (("user.name", "qa"), ("user.email", "qa@example.com"), ("commit.gpgsign", "false")):
        _git(repo, "config", key, value)


def _make_project(project: Path, run_cli: RunCli) -> None:
    """``spec-kitty init`` a fresh project (already ``git init``-ed) and commit a baseline."""
    _configure_identity(project)
    _ok(run_cli(project, "init", "--ai", "claude", "--non-interactive"), "init")
    supply_mission_types(project)
    for rel in ("src/a/a.py", "src/b/b.py"):
        (project / rel).parent.mkdir(parents=True, exist_ok=True)
        (project / rel).write_text("X = 1\n", encoding="utf-8")
    _git(project, "add", "-A")
    _git(project, "commit", "-q", "-m", "init")


def _build_layout(layout: str, tmp_path: Path, run_cli: RunCli) -> Path:
    """Return the project root for ``layout``, initialised and committed on ``main``."""
    if layout == "separate_git_dir":
        project = tmp_path / "repo"
        project.mkdir()
        _git(project, "init", "-q", "-b", "main", "--separate-git-dir", str(tmp_path / "repo.gitdir"))
        _make_project(project, run_cli)
    elif layout == "submodule":
        source = tmp_path / "subsrc"
        source.mkdir()
        _git(source, "init", "-q", "-b", "main")
        _make_project(source, run_cli)
        superproject = tmp_path / "super"
        superproject.mkdir()
        _git(superproject, "init", "-q", "-b", "main")
        _configure_identity(superproject)
        (superproject / "s.txt").write_text("s\n", encoding="utf-8")
        _git(superproject, "add", "-A")
        _git(superproject, "commit", "-q", "-m", "super")
        _git(superproject, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(source), "proj")
        _git(superproject, "commit", "-q", "-m", "add proj")
        project = superproject / "proj"
        _git(project, "checkout", "-q", "main")
        _configure_identity(project)
    elif layout == "local_hooks_path_outside_tree":
        project = tmp_path / "repo"
        project.mkdir()
        _git(project, "init", "-q", "-b", "main")
        hooks = tmp_path / "shared-hooks"
        hooks.mkdir()
        _git(project, "config", "--local", "core.hooksPath", str(hooks))
        _make_project(project, run_cli)
    else:  # pragma: no cover - parametrization guard
        raise ValueError(layout)
    assert (project / ".git").exists(), f"fixture: {layout} project has no .git"
    return project


def _enable_block_mode(project: Path) -> None:
    config = project / ".kittify" / "config.yaml"
    with config.open("a", encoding="utf-8") as handle:
        handle.write("policy:\n  commit_guard:\n    mode: block\n")
    _git(project, "commit", "-q", "-am", "policy: commit guard block mode")
    # A lanes Mission needs an unprotected target (LANES_PROTECTED_TARGET_REFUSED on ``main``).
    _git(project, "checkout", "-q", "-b", _TARGET)


def _create_and_implement(project: Path, run_cli: RunCli) -> tuple[str, Path, subprocess.CompletedProcess[str]]:
    created = _ok(
        run_cli(
            project,
            "agent", "mission", "create", "guard",
            "--mission-type", "software-dev",
            "--topology", "lanes",
            "--branch-strategy", "already-confirmed",
            "--target-branch", _TARGET,
            "--friendly-name", "guard",
            "--purpose-tldr", "guard",
            "--purpose-context", "P0 #5756 reproduction.",
            "--json",
        ),
        "mission create",
    )  # fmt: skip
    slug = str(json.loads(created.stdout)["mission_slug"])
    fd = project / "kitty-specs" / slug
    (fd / "spec.md").write_text("# Spec\n\n## Requirements\n\n- **FR-001**: things work.\n", encoding="utf-8")
    (fd / "plan.md").write_text("# Plan\n\nx\n", encoding="utf-8")
    (fd / "tasks").mkdir(exist_ok=True)
    (fd / "tasks.md").write_text(
        "# Tasks\n\n## Work Package WP01: a\n\n**Dependencies**: None\n\nRequirement refs: FR-001\n\n- [ ] T001 do a\n",
        encoding="utf-8",
    )
    (fd / "tasks" / "WP01-a.md").write_text(
        "---\nwork_package_id: WP01\ntitle: WP01 a\ndependencies: []\nrequirement_refs: [FR-001]\n"
        "authoritative_surface: src/a/\nowned_files:\n  - src/a/**\nsubtasks:\n  - T001\n---\n# WP01\n\n- [ ] T001 do a\n",
        encoding="utf-8",
    )
    _git(project, "add", "-A")
    _git(project, "commit", "-q", "-m", "planning")
    _ok(run_cli(project, "agent", "mission", "finalize-tasks", "--mission", slug, "--json"), "finalize-tasks")
    analysis = project.parent / "analysis.md"
    analysis.write_text("# Analysis\n\nNo blocking findings.\n", encoding="utf-8")
    _ok(run_cli(project, "agent", "mission", "record-analysis", "--mission", slug, "--input-file", str(analysis)), "record-analysis")
    implemented = _ok(run_cli(project, "implement", "WP01", "--mission", slug), "implement WP01")
    listing = _git(project, "worktree", "list", "--porcelain").stdout.splitlines()
    lane = next(Path(line[len("worktree ") :]) for line in listing if line.startswith("worktree ") and "-lane-" in line)
    return slug, lane, implemented


@pytest.mark.p0_repro(issue=5756)
@pytest.mark.parametrize("layout", ["separate_git_dir", "submodule", "local_hooks_path_outside_tree"])
def test_block_mode_commit_guard_refuses_out_of_scope_lane_commit(layout: str, tmp_path: Path, run_cli: RunCli) -> None:
    project = _build_layout(layout, tmp_path, run_cli)
    _enable_block_mode(project)
    _slug, lane, implemented = _create_and_implement(project, run_cli)

    (lane / "src" / "b" / "b.py").write_text("B = 9\n", encoding="utf-8")
    _git(lane, "add", "src/b/b.py")
    committed = subprocess.run(["git", "commit", "-q", "-m", "WP01 stray edit"], cwd=lane, capture_output=True, text=True)
    if committed.returncode != 0:
        return  # the guard refused the out-of-scope commit: it is installed where git reads it.

    hooks_dir = _git(project, "rev-parse", "--path-format=absolute", "--git-path", "hooks").stdout.strip()
    implement_output = (implemented.stdout + implemented.stderr).lower()
    assert "commit guard" in implement_output, (
        f"[{layout}] P0 #5756: with policy.commit_guard.mode block, a lane commit outside WP01's owned_files "
        f"(src/b/b.py) was accepted (rc=0, lane HEAD {_git(lane, 'log', '--oneline', '-1').stdout.strip()!r}). "
        f"git reads hooks from {hooks_dir}, which holds pre-commit: {(Path(hooks_dir) / 'pre-commit').exists()}; "
        "implement exited 0 and said nothing about the commit guard. The guard must be installed where git reads "
        "hooks, or implement must say it could not be."
    )
