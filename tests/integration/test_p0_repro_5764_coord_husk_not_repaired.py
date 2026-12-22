"""Regression guard for P0 #5764 (fixed): a coordination "husk" wedged a Mission and nothing repaired it.

Released 4.0.0rc5's ``agent tasks mark-status`` wrote a fresh one-row status log
into a plain ``.worktrees/<m>-coord/`` directory when the coordination worktree
was not materialized: no ``.git``, not a registered worktree. Every status
reader then takes that husk as the coordination surface. The writer was fixed
on ``main`` (5b5699e50): ``mark-status`` now re-materializes the coordination
worktree, and this file does not re-test it. What the issue says remains is the
repair side: a husk an rc5 run left behind still wedges the Mission on ``main``,
and none of the documented recovery commands bring it back.

This drives the real CLI on a ``lanes_with_coord`` Mission (three WPs,
finalized; WP02 implemented). It puts the coordination worktree into the
rc5-left shape (the registered worktree removed, an unregistered plain directory
in its place holding a one-row status log), then runs the documented repairs:
``spec-kitty upgrade --yes`` followed by ``spec-kitty doctor coordination
--mission <m> --fix``.

Oracle: ``upgrade`` names the doctor repair for the husk (it reports and never repairs), and
after the repair the board reads the coordination branch's lanes again.
WP01 and WP03 are ``planned`` there, so they must not read ``genesis``. The test
does not prescribe how the repair folds or reports the husk's row.

The fix: ``doctor coordination`` reports the husk (``COORDINATION_WORKTREE_HUSK``) and
``--fix`` moves it aside under the git common dir, keeping it, then re-materializes the
worktree from its branch (``tests/specify_cli/cli/commands/test_coordination_husk_5764.py``
pins the keep-and-restore guarantees). The red-first reproduction carried
``p0_repro(issue=5764)`` (ADR 2026-07-17-1); the fix removed the marker, so it now runs per
PR as an ordinary guard.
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


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True)


def _ok(proc: subprocess.CompletedProcess[str], what: str) -> subprocess.CompletedProcess[str]:
    assert proc.returncode == 0, f"setup step failed: {what} (rc={proc.returncode})\nstdout:\n{proc.stdout[-2000:]}\nstderr:\n{proc.stderr[-2000:]}"
    return proc


def _board(run_cli: RunCli, repo: Path, slug: str) -> dict[str, str]:
    proc = run_cli(repo, "agent", "tasks", "status", "--mission", slug, "--json")
    text = proc.stdout
    assert "{" in text, f"agent tasks status printed no JSON (rc={proc.returncode})\nstdout:\n{text[-1500:]}\nstderr:\n{proc.stderr[-1500:]}"
    payload = json.loads(text[text.index("{") :])
    return {str(wp["id"]): str(wp["lane"]) for wp in payload["work_packages"]}


def _create_coord_mission(repo: Path, run_cli: RunCli) -> str:
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    for key, value in (("user.name", "qa"), ("user.email", "qa@example.com"), ("commit.gpgsign", "false")):
        _git(repo, "config", key, value)
    _ok(run_cli(repo, "init", "--ai", "claude", "--non-interactive"), "init")
    supply_mission_types(repo)
    (repo / "src").mkdir()
    (repo / "src" / "shared.py").write_text("A = 1\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "init")
    _git(repo, "checkout", "-q", "-b", "qa-target")
    created = _ok(
        run_cli(
            repo,
            "agent",
            "mission",
            "create",
            "nqa",
            "--mission-type",
            "software-dev",
            "--topology",
            "lanes_with_coord",
            "--branch-strategy",
            "already-confirmed",
            "--target-branch",
            "qa-target",
            "--friendly-name",
            "N QA",
            "--purpose-tldr",
            "n qa",
            "--purpose-context",
            "P0 #5764 reproduction.",
            "--json",
        ),
        "mission create",
    )
    slug = str(json.loads(created.stdout)["mission_slug"])
    feature_dir = repo / "kitty-specs" / slug
    (feature_dir / "spec.md").write_text("# Spec\n\n## Requirements\n\n" + "".join(f"- **FR-00{n}**: thing {n} works.\n" for n in (1, 2, 3)), encoding="utf-8")
    (feature_dir / "plan.md").write_text("# Plan\n\nThree modules.\n", encoding="utf-8")
    (feature_dir / "tasks").mkdir(exist_ok=True)
    tasks_md = "# Tasks\n\n"
    for n in (1, 2, 3):
        tasks_md += f"## Work Package WP0{n}: m{n}\n\n**Dependencies**: None\n\nRequirement refs: FR-00{n}\n\n- [ ] T00{n} m{n}\n\n"
        (feature_dir / "tasks" / f"WP0{n}-m{n}.md").write_text(
            f"---\nwork_package_id: WP0{n}\ntitle: m{n}\ndependencies: []\nrequirement_refs: [FR-00{n}]\n"
            f"authoritative_surface: src/m{n}/\nowned_files:\n  - src/m{n}/**\nsubtasks:\n  - T00{n}\n---\n# WP0{n} m{n}\n\n- [ ] T00{n} m{n}\n",
            encoding="utf-8",
        )
    (feature_dir / "tasks.md").write_text(tasks_md, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "planning artifacts")
    _ok(run_cli(repo, "agent", "mission", "finalize-tasks", "--mission", slug, "--json"), "finalize-tasks")
    _ok(run_cli(repo, "implement", "WP02", "--mission", slug), "implement WP02")
    return slug


def _coordination_worktree(repo: Path) -> Path:
    listing = _git(repo, "worktree", "list", "--porcelain").stdout.splitlines()
    paths = [Path(line[len("worktree ") :]) for line in listing if line.startswith("worktree ")]
    coord = next((path for path in paths if path.name.endswith("-coord")), None)
    assert coord is not None, f"fixture: a lanes_with_coord Mission has a registered coordination worktree; got {paths}"
    return coord


def _leave_rc5_husk(repo: Path, coord: Path, slug: str) -> None:
    """Put the coordination worktree into the shape rc5's ``mark-status`` left: a plain, unregistered husk."""
    _git(repo, "worktree", "remove", "--force", str(coord))
    husk_log = coord / "kitty-specs" / slug / "status.events.jsonl"
    husk_log.parent.mkdir(parents=True)
    row = {
        "actor": "claude",
        "at": "2026-10-05T10:00:00+00:00",
        "event_id": "01K9HUSK00000000000000T002",
        "evidence": None,
        "execution_mode": "worktree",
        "mission_slug": slug,
        "force": False,
        "from_lane": "in_progress",
        "reason": "subtask T002 done",
        "review_ref": None,
        "to_lane": "in_progress",
        "wp_id": "WP02",
    }
    husk_log.write_text(json.dumps(row) + "\n", encoding="utf-8")
    assert not (coord / ".git").exists(), "fixture: the husk has no .git"


def test_rc5_coordination_husk_is_repaired_by_the_documented_recovery(tmp_path: Path, run_cli: RunCli) -> None:
    repo = tmp_path / "repo"
    slug = _create_coord_mission(repo, run_cli)
    coord = _coordination_worktree(repo)
    healthy = _board(run_cli, repo, slug)
    assert healthy.get("WP01") == "planned" and healthy.get("WP03") == "planned", f"fixture: the coordination branch has WP01/WP03 planned; got {healthy}"

    _leave_rc5_husk(repo, coord, slug)
    wedged = _board(run_cli, repo, slug)

    upgrade = run_cli(repo, "upgrade", "--yes")
    upgrade_text = " ".join((upgrade.stdout + upgrade.stderr).split())
    assert f"spec-kitty doctor coordination --mission {slug} --fix" in upgrade_text, (
        f"`upgrade --yes` (rc={upgrade.returncode}) must name the doctor repair for the husk it cannot repair itself:\n{upgrade_text[-1500:]}"
    )
    doctor = run_cli(repo, "doctor", "coordination", "--mission", slug, "--fix")
    repaired = _board(run_cli, repo, slug)

    assert repaired.get("WP01") == "planned" and repaired.get("WP03") == "planned", (
        "P0 #5764: an unregistered .worktrees/<m>-coord husk (as rc5's mark-status left it) still shadows the "
        f"coordination branch after the documented recovery. Board with the husk: {wedged}; after "
        f"`upgrade --yes` (rc={upgrade.returncode}) and `doctor coordination --fix` (rc={doctor.returncode}): {repaired}; "
        f"husk registered as a worktree: {(coord / '.git').exists()}.\n"
        f"doctor output (tail):\n{(doctor.stdout + doctor.stderr)[-1200:]}"
    )
