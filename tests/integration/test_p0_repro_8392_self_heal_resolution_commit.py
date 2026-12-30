"""Regression guard for P0 #8392 (fixed): consolidate refused the resolution commit ``implement`` asked for.

When ``implement``'s dependency self-heal cannot merge a dependency lane into a new dependent lane, it refuses
and says to "merge <dependency> into lane <lane> manually, resolve the conflicts, commit, then re-run the
implement command" (``DEPENDENCY_LANE_MERGE_CONFLICT``, ``lanes/worktree_allocator.py``). When the merged tree
needs more than the conflict hunk (in the issue: re-measured caps, a fixture fix), the operator commits that
content as an ordinary commit before re-running the claim. The claim then succeeds, and the work package is
implemented, reviewed and approved independently. ``consolidate`` then refuses that ordinary commit with
``LANE_MOVED_AFTER_APPROVAL``, as "committed before WP03's review window opened". The only recovery it prints
is to take the commit off the branch, which also removes the resolution the claim needed, so the tool's own
instruction ends in a refusal with no in-tool recovery.

This drives the real CLI on a ``lanes_with_coord`` Mission (unprotected target ``qa-target``). WP01 (``lane-a``)
and WP02 (``lane-b``) each add a row to the shared ``docs/budget.md`` (the issue's shared size-budget table) and
are approved by an independent reviewer. WP03 (``lane-c``) depends on both:

1. ``agent action implement WP03`` refuses with the self-heal's manual-merge instruction.
2. In ``lane-c``'s checkout the operator merges both dependency lanes, resolves the table and commits the merge,
   then commits the extra content the merged tree needs (an ordinary commit).
3. The same ``implement`` runs again and succeeds. WP03's own work is committed, handed to review and approved
   by an independent reviewer. The criteria are recorded and ``accept`` passes.
4. ``consolidate --dry-run`` runs (the issue's command; it moves nothing).

Oracle: the run must not refuse that resolution commit with ``LANE_MOVED_AFTER_APPROVAL``, and the forecast
must pass (no other axis may refuse the reviewed resolution instead). The Operator's ruling on the issue
(21 Dec 2026) is to open the claiming work package's review window at the pre-resolution base, so its review
covers the commit; the fix records that base when the self-heal refuses (``status.pre_resolution_base_ref``). The test
asserts only the outcome.

The red-first reproduction carried ``p0_repro(issue=8392)`` (ADR 2026-07-17-1); the fix removed the marker, so
it now runs per PR as an ordinary guard.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from tests._support.mission_definition import supply_mission_types

pytestmark = [pytest.mark.usefixtures("real_events"), pytest.mark.integration, pytest.mark.git_repo]

RunCli = Callable[..., subprocess.CompletedProcess[str]]

_IMPLEMENTER = "claude:opus:implementer-ivan"
_REVIEWER = "claude:sonnet:reviewer-renata"
_TARGET = "qa-target"
_BUDGET = "docs/budget.md"
_BUDGET_HEAD = "| module | cap |\n|---|---|\n| core | 1 |\n"
_ROWS = {1: "| a | 2 |\n", 2: "| b | 3 |\n"}
_DEPENDENCIES = {1: (), 2: (), 3: ("WP01", "WP02")}
_LANE_MOVED_AFTER_APPROVAL = "LANE_MOVED_AFTER_APPROVAL"
_SELF_HEAL_INSTRUCTION = "manually, resolve the conflicts, commit, then re-run the implement command"


@pytest.fixture(autouse=True)
def _unset_harness_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ("SPEC_KITTY_NO_NAG", "SPEC_KITTY_NON_INTERACTIVE"):
        monkeypatch.delenv(key, raising=False)


def _git(cwd: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=check)


def _out(proc: subprocess.CompletedProcess[str]) -> str:
    return (proc.stdout or "") + (proc.stderr or "")


def _ok(proc: subprocess.CompletedProcess[str], what: str) -> subprocess.CompletedProcess[str]:
    assert proc.returncode == 0, f"setup step failed: {what} (rc={proc.returncode})\n{_out(proc)[-2500:]}"
    return proc


def _commit_all(cwd: Path, message: str) -> str:
    _git(cwd, "add", "-A")
    _git(cwd, "commit", "-q", "-m", message)
    return _git(cwd, "rev-parse", "HEAD").stdout.strip()


def _create_mission(repo: Path, run_cli: RunCli) -> str:
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    for key, value in (("user.name", "qa"), ("user.email", "qa@example.com"), ("commit.gpgsign", "false")):
        _git(repo, "config", key, value)
    _ok(run_cli(repo, "init", "--ai", "claude", "--non-interactive"), "init")
    supply_mission_types(repo)
    (repo / "docs").mkdir()
    (repo / _BUDGET).write_text(_BUDGET_HEAD, encoding="utf-8")
    _commit_all(repo, "init")
    _git(repo, "checkout", "-q", "-b", _TARGET)
    created = _ok(
        run_cli(
            repo,
            "agent",
            "mission",
            "create",
            "heal",
            "--mission-type",
            "software-dev",
            "--topology",
            "lanes_with_coord",
            "--branch-strategy",
            "already-confirmed",
            "--target-branch",
            _TARGET,
            "--friendly-name",
            "Self-heal resolution",
            "--purpose-tldr",
            "self-heal",
            "--purpose-context",
            "P0 #8392 reproduction.",
            "--json",
        ),
        "mission create",
    )
    slug = str(json.loads(created.stdout)["mission_slug"])
    feature_dir = repo / "kitty-specs" / slug
    # The released software-dev declares the ``contracts/`` deliverable (open-kitty/open-packs#436); this Mission defines none.
    meta = json.loads((feature_dir / "meta.json").read_text(encoding="utf-8"))
    meta.update(contracts="none", contracts_rationale="The reproduction's modules expose no interface.")
    (feature_dir / "meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    (feature_dir / "spec.md").write_text("# Spec\n\n## Requirements\n\n" + "".join(f"- **FR-00{n}**: module {n} works.\n" for n in (1, 2, 3)), encoding="utf-8")
    (feature_dir / "plan.md").write_text("# Plan\n\nThree modules.\n", encoding="utf-8")
    (feature_dir / "tasks").mkdir(exist_ok=True)
    tasks_md = "# Tasks\n\n"
    for n, deps in _DEPENDENCIES.items():
        listed = ", ".join(deps)
        tasks_md += f"## Work Package WP0{n}: m{n}\n\n**Dependencies**: {listed or 'None'}\n\nRequirement refs: FR-00{n}\n\n- [ ] T00{n} m{n}\n\n"
        (feature_dir / "tasks" / f"WP0{n}-m{n}.md").write_text(
            f"---\nwork_package_id: WP0{n}\ntitle: m{n}\ndependencies: [{listed}]\nrequirement_refs: [FR-00{n}]\n"
            f"authoritative_surface: src/m{n}/\nowned_files:\n  - src/m{n}/**\nsubtasks:\n  - T00{n}\n---\n# WP0{n}\n\n- [ ] T00{n} m{n}\n",
            encoding="utf-8",
        )
    (feature_dir / "tasks.md").write_text(tasks_md, encoding="utf-8")
    _commit_all(repo, "planning")
    _ok(run_cli(repo, "agent", "mission", "finalize-tasks", "--mission", slug, "--json"), "finalize-tasks")
    analysis = repo.parent / "analysis.md"
    analysis.write_text("# Analysis\n\nNo blocking findings.\n", encoding="utf-8")
    _ok(run_cli(repo, "agent", "mission", "record-analysis", "--mission", slug, "--input-file", str(analysis)), "record-analysis")
    return slug


def _lane_checkout(repo: Path, lane_id: str) -> Path:
    listing = _git(repo, "worktree", "list", "--porcelain").stdout.splitlines()
    found = [Path(line[len("worktree ") :]) for line in listing if line.startswith("worktree ") and line.endswith(f"-{lane_id}")]
    assert found, f"fixture: {lane_id} has a checkout: {listing}"
    return found[0]


def _lane_branch(repo: Path, lane_id: str) -> str:
    branches = _git(repo, "branch", "--format=%(refname:short)").stdout.split()
    return next(branch for branch in branches if branch.endswith(f"-{lane_id}"))


def _hand_in_and_approve(run_cli: RunCli, repo: Path, slug: str, n: int) -> None:
    _ok(run_cli(repo, "agent", "tasks", "mark-status", f"T00{n}", "--status", "done", "--mission", slug), f"mark-status T00{n}")
    _ok(run_cli(repo, "agent", "tasks", "move-task", f"WP0{n}", "--to", "for_review", "--mission", slug, "--agent", _IMPLEMENTER), f"WP0{n} for_review")
    _ok(run_cli(repo, "agent", "action", "review", f"WP0{n}", "--agent", _REVIEWER, "--mission", slug), f"WP0{n} review")
    _ok(run_cli(repo, "agent", "tasks", "move-task", f"WP0{n}", "--to", "approved", "--agent", _REVIEWER, "--mission", slug), f"WP0{n} approved")


def _implement(run_cli: RunCli, repo: Path, slug: str, wp_id: str) -> subprocess.CompletedProcess[str]:
    return run_cli(repo, "agent", "action", "implement", wp_id, "--mission", slug, "--agent", _IMPLEMENTER)


def _follow_the_self_heal_instruction(repo: Path, checkout: Path) -> str:
    """Merge both dependency lanes by hand, resolve the table, commit, then commit the extra content; return that commit."""
    for lane_id in ("lane-a", "lane-b"):
        branch = _lane_branch(repo, lane_id)
        if _git(checkout, "merge-base", "--is-ancestor", branch, "HEAD", check=False).returncode == 0:
            continue
        if _git(checkout, "merge", "--no-ff", "--no-commit", branch, check=False).returncode != 0:
            (checkout / _BUDGET).write_text(_BUDGET_HEAD + _ROWS[1] + _ROWS[2], encoding="utf-8")
            _git(checkout, "add", _BUDGET)
        _git(checkout, "commit", "-q", "--no-edit")
    assert (checkout / _BUDGET).read_text(encoding="utf-8") == _BUDGET_HEAD + _ROWS[1] + _ROWS[2], "fixture: both lanes' rows are merged"
    (checkout / "docs" / "caps.md").write_text("Caps re-measured on the merged dependency tree.\n", encoding="utf-8")
    return _commit_all(checkout, "fix(WP03): re-measure caps on the merged dependency tree")


def test_resolution_commit_the_self_heal_asked_for_is_not_refused_at_consolidate(tmp_path: Path, run_cli: RunCli) -> None:
    repo = tmp_path / "repo"
    slug = _create_mission(repo, run_cli)

    for n, lane_id in ((1, "lane-a"), (2, "lane-b")):
        _ok(_implement(run_cli, repo, slug, f"WP0{n}"), f"implement WP0{n}")
        checkout = _lane_checkout(repo, lane_id)
        (checkout / "src" / f"m{n}").mkdir(parents=True)
        (checkout / "src" / f"m{n}" / "x.py").write_text(f"X = {n}\n", encoding="utf-8")
        (checkout / _BUDGET).write_text(_BUDGET_HEAD + _ROWS[n], encoding="utf-8")
        _commit_all(checkout, f"feat(WP0{n}): module {n} and its budget row")
        _hand_in_and_approve(run_cli, repo, slug, n)

    refused = _implement(run_cli, repo, slug, "WP03")
    assert refused.returncode != 0 and _SELF_HEAL_INSTRUCTION in _out(refused), (
        f"fixture: the first claim of WP03 asks for a manual resolution\n{_out(refused)[-2000:]}"
    )
    checkout = _lane_checkout(repo, "lane-c")
    resolution = _follow_the_self_heal_instruction(repo, checkout)

    _ok(_implement(run_cli, repo, slug, "WP03"), "re-run implement WP03 after the manual resolution")
    (checkout / "src" / "m3").mkdir(parents=True)
    (checkout / "src" / "m3" / "x.py").write_text("X = 3\n", encoding="utf-8")
    _commit_all(checkout, "feat(WP03): module 3")
    _hand_in_and_approve(run_cli, repo, slug, 3)
    for n in (1, 2, 3):
        _ok(
            run_cli(
                repo,
                "agent",
                "mission",
                "acceptance-verdict",
                "--mission",
                slug,
                "--criterion",
                f"FR-00{n}",
                "--result",
                "pass",
                "--actor",
                "qa",
                "--evidence",
                "tests",
                "--json",
            ),
            f"acceptance-verdict FR-00{n}",
        )
    # The minimal fixture carries no ``contracts/`` or ``tests/`` deliverable; the waiver keeps that unrelated check out.
    _ok(run_cli(repo, "accept", "--mission", slug, "--json", "--waive-path-conventions", "--waive-reason", "P0 #8392 reproduction"), "accept")

    forecast = run_cli(repo, "consolidate", "--mission", slug, "--dry-run")
    text = " ".join(_out(forecast).split())
    assert not (_LANE_MOVED_AFTER_APPROVAL in text and resolution[:7] in text), (
        f"P0 #8392: WP03's first claim asked for a manual resolution commit; after following it ({resolution[:7]}), "
        f"re-running the claim, an independent review, an approval and accept, consolidate refuses that commit with "
        f"{_LANE_MOVED_AFTER_APPROVAL} and offers no recovery that keeps it.\nconsolidate --dry-run (rc={forecast.returncode}):\n{text[-2500:]}"
    )
    assert forecast.returncode == 0, (
        f"P0 #8392: the reviewed resolution commit ({resolution[:7]}) must land, but the consolidate forecast refused.\n"
        f"consolidate --dry-run (rc={forecast.returncode}):\n{text[-2500:]}"
    )
