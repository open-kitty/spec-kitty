"""A test run never acts on the repository git pointed its parent at (#8469).

In a linked worktree git exports ``GIT_DIR`` to the commands it runs (``git bisect
run``, ``git rebase --exec``). A test run started that way inherited it, and git
then skipped discovery: every fixture ``git init`` re-initialised the *enclosing*
repository (``core.bare = true`` in its shared config) and the fixture's branches
and commits landed in the developer's worktree.

The harness therefore drops the repository-location variables it inherited, once,
before anything spawns git. The pure limb is ``fast``; the nested pytest run that
proves the wiring end to end, started with ``GIT_DIR`` naming a linked worktree
of a real outer repository, carries ``integration``.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from kernel.git_anchor import GIT_REDIRECT_ENV
from tests._support.git_ceiling import GIT_CEILING_ENV, drop_inherited_git_redirects
from tests.utils import REPO_ROOT

pytestmark = [pytest.mark.unit, pytest.mark.fast]

_PROBE_ENV = "SPEC_KITTY_GIT_REDIRECT_PROBE"


def _git(cwd: Path, *args: str) -> str:
    done = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True)
    return done.stdout.strip()


def test_only_the_repository_location_variables_are_dropped() -> None:
    kept = {GIT_CEILING_ENV: "/somewhere", "GIT_CONFIG_COUNT": "0", "GIT_TERMINAL_PROMPT": "0", "PATH": "/usr/bin"}
    environ = {**kept, **dict.fromkeys(GIT_REDIRECT_ENV, "/elsewhere")}

    drop_inherited_git_redirects(environ)

    assert environ == kept


# ---------------------------------------------------------------------------
# End-to-end wiring: a real nested pytest run that inherits a linked worktree's GIT_DIR
# ---------------------------------------------------------------------------


def test_probe_git_init_makes_its_own_repository(tmp_path: Path) -> None:
    """Runs only as the probe spawned by the integration test below."""
    if not os.environ.get(_PROBE_ENV):
        pytest.skip("probe of test_a_run_that_inherits_git_dir_leaves_the_enclosing_repository_alone")
    project = tmp_path / "project"
    project.mkdir()
    _git(project, "init", "-q", "-b", "trunk")
    _git(project, "checkout", "-q", "-b", "dev")
    assert (project / ".git").is_dir()
    assert Path(_git(project, "rev-parse", "--show-toplevel")).resolve() == project.resolve()


@pytest.mark.integration
def test_a_run_that_inherits_git_dir_leaves_the_enclosing_repository_alone(tmp_path: Path) -> None:
    """The #8469 shape: pytest is the child of a git command run in a linked worktree."""
    if os.environ.get(_PROBE_ENV):
        pytest.skip("the probe must not recurse")
    enclosing = tmp_path / "enclosing"
    enclosing.mkdir()
    _git(enclosing, "init", "-q", "-b", "main")
    _git(enclosing, "-c", "user.email=t@example.invalid", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "base")
    linked = tmp_path / "linked"
    _git(enclosing, "worktree", "add", "-q", "-b", "work", str(linked))
    # What git exports to a `bisect run` / `rebase --exec` child in that worktree.
    inherited_git_dir = _git(linked, "rev-parse", "--absolute-git-dir")
    assert inherited_git_dir != str(enclosing / ".git"), inherited_git_dir

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            str(Path(__file__).resolve()),
            "-k",
            "probe",
            "-p",
            "no:cacheprovider",
            "-p",
            "no:randomly",
            "-n0",
            "--tb=short",
            "-q",
        ],
        cwd=REPO_ROOT,
        env={**os.environ, "GIT_DIR": inherited_git_dir, _PROBE_ENV: "1"},
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert "1 passed" in output, output

    # The enclosing repository is as it was: still a work tree, the linked worktree
    # still on its own branch, and the probe's branches never reached it.
    assert _git(enclosing, "config", "--file", str(enclosing / ".git" / "config"), "--default", "false", "--get", "core.bare") == "false"
    assert _git(linked, "symbolic-ref", "--short", "HEAD") == "work"
    assert _git(enclosing, "branch", "--list", "--format=%(refname:short)").split() == ["main", "work"]
