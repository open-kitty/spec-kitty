"""Red-first reproduction of OPEN P0 #5465: the acceptance-matrix merge driver keeps an old verdict for a changed command.

A negative-invariant row's ``result`` and ``evidence`` belong to the
``verification_command`` that produced them. When two clones edit the same row
concurrently -- clone A runs NI-001 as registered (``confirmed_absent``) while
clone B rewrites its ``verification_command`` to the real pattern (``pending``)
-- the merge of the two must not pair B's new command with A's verdict for the
old one. Either the merged row goes back to ``pending`` or the merge stops with
a conflict, as the driver already does when one verdict field diverges (#4880).

On ``main`` the registered ``merge-driver-acceptance-matrix`` merges the row one
field at a time (``consolidation/drivers.py``): the command changed only on B so
B wins, the result and evidence changed only on A so A wins. ``git pull`` exits 0
and the committed matrix records ``confirmed_absent`` / ``grep found zero
matches`` for ``TODO_HACK``, a pattern that is in ``src/``. Because accept keeps
a stored result (#5464), that row then passes acceptance; fixing #5464 alone
would still leave the blended row in history.

The test drives the real CLI for every edit (``spec-kitty init`` registers the
driver; ``agent mission acceptance-verdict`` writes and commits each row) and a
real ``git pull`` between two clones. The registered driver command is repointed
to this source tree's CLI so an older installed ``spec-kitty`` on ``PATH`` cannot
stand in for it.

Marked ``p0_repro`` (ADR 2026-07-17-1): held out of every per-PR lane and run only
in the nightly ``p0-repro`` job. Run it locally with
``SPEC_KITTY_RUN_P0_REPRO=1 uv run --frozen pytest tests/integration/test_p0_repro_5465_matrix_driver_stale_verdict.py -q``.
The fix PR removes the marker.
"""

from __future__ import annotations

import json
import shlex
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from tests._support.mission_definition import supply_mission_types
from tests.test_isolation_helpers import get_venv_python

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

RunCli = Callable[..., subprocess.CompletedProcess[str]]

_TARGET = "qa-target"
_PLACEHOLDER = "XYZZY_PLACEHOLDER"
_REAL_PATTERN = "TODO_HACK"
_DRIVER_KEY = "merge.spec-kitty-acceptance-matrix.driver"
_REGISTERED_DRIVER = "spec-kitty merge-driver-acceptance-matrix %O %A %B"


def _git(repo: Path, *args: str, env: dict[str, str] | None = None, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=check, env=env)


def _ok(proc: subprocess.CompletedProcess[str], what: str) -> subprocess.CompletedProcess[str]:
    assert proc.returncode == 0, f"setup step failed: {what} (rc={proc.returncode})\nstdout:\n{proc.stdout[-2000:]}\nstderr:\n{proc.stderr[-2000:]}"
    return proc


def _create_mission(repo: Path, run_cli: RunCli) -> str:
    """A ``lanes`` Mission on ``qa-target``; ``src/legacy.py`` carries ``TODO_HACK``."""
    repo.mkdir(parents=True)
    _git(repo, "init", "-q", "-b", "main")
    for key, value in (("user.name", "qa"), ("user.email", "qa@example.com"), ("commit.gpgsign", "false")):
        _git(repo, "config", key, value)
    _ok(run_cli(repo, "init", "--ai", "claude", "--non-interactive"), "init")
    supply_mission_types(repo)
    for rel, text in {
        "README.md": "x\n",
        "src/legacy.py": f'def f():\n    return "{_REAL_PATTERN}"  # present in src on every branch\n',
    }.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "init")
    _git(repo, "checkout", "-q", "-b", _TARGET)
    created = _ok(
        run_cli(
            repo,
            "agent",
            "mission",
            "create",
            "ni-blend",
            "--mission-type",
            "software-dev",
            "--topology",
            "lanes",
            "--branch-strategy",
            "already-confirmed",
            "--target-branch",
            _TARGET,
            "--friendly-name",
            "NI blend",
            "--purpose-tldr",
            "NI blend",
            "--purpose-context",
            "P0 #5465 reproduction.",
            "--json",
        ),
        "mission create",
    )
    slug = str(json.loads(created.stdout)["mission_slug"])
    fd = repo / "kitty-specs" / slug
    (fd / "spec.md").write_text("# Spec\n\n## Requirements\n\n- **FR-001**: requirement 1.\n", encoding="utf-8")
    (fd / "plan.md").write_text("# Plan\n\nsrc/a.\n", encoding="utf-8")
    (fd / "tasks").mkdir(exist_ok=True)
    (fd / "tasks.md").write_text(
        "# Tasks\n\n## Work Package WP01: part 1\n\n**Dependencies**: None\n\nRequirement refs: FR-001\n\n- [ ] T011 do part 1\n",
        encoding="utf-8",
    )
    (fd / "tasks" / "WP01-part1.md").write_text(
        "---\nwork_package_id: WP01\ntitle: part 1\ndependencies: []\nrequirement_refs: [FR-001]\n"
        "authoritative_surface: src/a/\nowned_files:\n  - src/a/**\nsubtasks:\n  - T011\n---\n# WP01\n\n- [ ] T011 do part 1\n",
        encoding="utf-8",
    )
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "planning")
    _ok(run_cli(repo, "agent", "mission", "finalize-tasks", "--mission", slug, "--json"), "finalize-tasks")
    return slug


def _register_invariant(run_cli: RunCli, checkout: Path, slug: str, command: str, *extra: str) -> str:
    proc = _ok(
        run_cli(
            checkout,
            "agent",
            "mission",
            "acceptance-verdict",
            "--mission",
            slug,
            "--negative-invariant",
            "NI-001",
            "--description",
            "no hack markers under src/",
            "--verification-method",
            "grep_absence",
            "--verification-command",
            command,
            "--scope",
            "src",
            *extra,
            "--json",
        ),
        f"acceptance-verdict NI-001 {command} {' '.join(extra)}",
    )
    payload = json.loads(proc.stdout)
    assert payload.get("write_status") == "committed", f"fixture: the verdict must be committed: {payload}"
    return str(payload["result"])


def _pin_driver_to_source_cli(repo: Path, env: dict[str, str]) -> None:
    """Keep the registered driver, but run it from this source tree's CLI."""
    registered = _git(repo, "config", "--local", "--get", _DRIVER_KEY).stdout.strip()
    assert registered == _REGISTERED_DRIVER, f"fixture: spec-kitty init registers the acceptance-matrix driver, got {registered!r}"
    source_cli = f"{shlex.quote(str(get_venv_python()))} -m specify_cli.__init__"
    _git(repo, "config", "--local", _DRIVER_KEY, registered.replace("spec-kitty", source_cli, 1), env=env)


@pytest.mark.p0_repro(issue=5465)
def test_merged_invariant_row_never_pairs_a_new_command_with_an_old_verdict(
    tmp_path: Path, run_cli: RunCli, isolated_env: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # Clone B's checkout is the clone's default branch, which the status-write guard protects;
    # the documented operator hatch lets each clone commit its own verdict (as in the issue's repro).
    monkeypatch.setitem(isolated_env, "SPEC_KITTY_ALLOW_PROTECTED_BRANCH_COMMITS", "1")
    clone_a = tmp_path / "repo"
    slug = _create_mission(clone_a, run_cli)
    _pin_driver_to_source_cli(clone_a, isolated_env)
    assert _register_invariant(run_cli, clone_a, slug, _PLACEHOLDER, "--no-execute") == "pending"

    clone_b = tmp_path / "cloneB"
    _git(tmp_path, "clone", "-q", str(clone_a), str(clone_b))
    _git(clone_b, "config", "user.name", "qb")
    _git(clone_b, "config", "user.email", "qb@example.com")

    # Concurrently: A runs NI-001 as registered; B tightens it to the real pattern.
    assert _register_invariant(run_cli, clone_a, slug, _PLACEHOLDER) == "confirmed_absent"
    assert _register_invariant(run_cli, clone_b, slug, _REAL_PATTERN, "--no-execute") == "pending"

    pull = _git(clone_a, "pull", "--no-rebase", "--no-edit", str(clone_b), _TARGET, env=isolated_env, check=False)
    if pull.returncode != 0:
        return  # the merge stopped instead of blending the row: the driver held.

    matrix = json.loads((clone_a / "kitty-specs" / slug / "acceptance-matrix.json").read_text(encoding="utf-8"))
    row = next(r for r in matrix["negative_invariants"] if r["invariant_id"] == "NI-001")
    present = _git(clone_a, "grep", "-n", _REAL_PATTERN, "HEAD", "--", "src", check=False).stdout.strip()
    assert present, f"fixture: {_REAL_PATTERN} is under src/"
    assert not (row.get("verification_command") == _REAL_PATTERN and row.get("result") == "confirmed_absent"), (
        f"P0 #5465: git pull exited 0 and the acceptance-matrix driver merged NI-001 into "
        f"verification_command={row.get('verification_command')!r} with result={row.get('result')!r} "
        f"(evidence {row.get('evidence')!r}), a verdict recorded for {_PLACEHOLDER!r}, although {_REAL_PATTERN} "
        f"is under src/ ({present}). A verdict must not survive a change of the command it judged."
    )
