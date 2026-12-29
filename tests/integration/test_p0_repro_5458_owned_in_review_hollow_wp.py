"""Red-first reproduction of OPEN P0 #5458: an owned-checkout WP with no implementation reaches ``approved``.

In an owned checkout (``--owned-checkout``, ``single_branch``), ``move-task --to
for_review`` refuses a work package with no committed change in its
``owned_files`` (``OWNED_IMPLEMENTATION_MISSING``). The same WP moved with
``--to in_review`` auto-walks through ``for_review`` without that check (on
``main`` it runs only when the *target* lane is ``for_review``), and a reviewer
then approves it with exit 0. The status log records the WP as reviewed and
approved, yet none of its files exist.

This drives the real CLI through the issue's flow, updated for 4.0.0 (a supplied
Mission Type, and an approver whose recorded identity is independent of the
implementer's, as ``SINGLE_BRANCH_REVIEW_NOT_INDEPENDENT`` now requires):

1. WP01 is implemented (``src/one/m.py`` committed), reviewed and approved.
2. WP02 is claimed and started; nothing is written under ``src/two/``.
3. Control: ``move-task WP02 --to for_review`` is refused by the recorded lifecycle's
   ``implementation-ready`` guard (``IMPLEMENTATION_MISSING``; Core's own
   ``OWNED_IMPLEMENTATION_MISSING`` check is retired).
4. ``move-task WP02 --to in_review`` (the implementer), then ``--to approved``
   (an independent reviewer).

The oracle is the outcome the guard exists for: a WP whose owned scope holds no
committed change must not end ``approved``. Either the ``in_review`` move or the
approval may refuse; the test does not prescribe which.

Fixed by #5458's fix PR, which removed the ``p0_repro`` marker (ADR 2026-07-17-1), so this
reproduction now runs as an ordinary per-PR guard.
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

_IMPLEMENTER = "claude:opus:implementer-ivan"
_REVIEWER = "claude:sonnet:reviewer-renata"
#: The recorded lifecycle's guard refuses (Core's own ``OWNED_IMPLEMENTATION_MISSING`` check is retired, 28 Dec 2026).
_MISSING = "guard 'implementation-ready' fail: IMPLEMENTATION_MISSING"


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True)


def _ok(proc: subprocess.CompletedProcess[str], what: str) -> subprocess.CompletedProcess[str]:
    assert proc.returncode == 0, f"setup step failed: {what} (rc={proc.returncode})\nstdout:\n{proc.stdout[-2000:]}\nstderr:\n{proc.stderr[-2000:]}"
    return proc


def _wp_file(wp_id: str, scope: str) -> str:
    return (
        f"---\nwork_package_id: {wp_id}\ntitle: {wp_id} work\ndependencies: []\nrequirement_refs: [FR-001]\n"
        f"authoritative_surface: src/{scope}/\nowned_files:\n  - src/{scope}/**\nsubtasks:\n  - T{wp_id}\n---\n"
        f"# {wp_id}\n\n- [ ] T{wp_id} do {scope}\n"
    )


def _latest_lane(events: Path, wp_id: str) -> str | None:
    lane: str | None = None
    for line in events.read_text(encoding="utf-8").splitlines():
        if line.strip():
            event = json.loads(line)
            if event.get("wp_id") == wp_id and event.get("to_lane"):
                lane = event["to_lane"]
    return lane


def _owned_mission(tmp_path: Path, run_cli: RunCli) -> tuple[Path, str, Path, Callable[..., subprocess.CompletedProcess[str]], Callable[[str], None]]:
    """An owned ``single_branch`` checkout with WP01 (``src/one/**``) and WP02 (``src/two/**``) finalized: ``(owned, slug, feature_dir, move, mark_done)``."""
    repo = tmp_path / "repo"
    owned = tmp_path / "owned"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    for key, value in (("user.name", "qa"), ("user.email", "qa@example.com"), ("commit.gpgsign", "false")):
        _git(repo, "config", key, value)
    _ok(run_cli(repo, "init", "--ai", "claude", "--non-interactive"), "init")
    supply_mission_types(repo)
    (repo / "shared.py").write_text("A=1\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "init")
    _git(repo, "worktree", "add", "-q", "-b", "feat", str(owned), "main")

    created = _ok(
        run_cli(
            owned,
            "agent",
            "mission",
            "create",
            "oq",
            "--mission-type",
            "software-dev",
            "--topology",
            "single_branch",
            "--target-branch",
            "feat",
            "--branch-strategy",
            "already-confirmed",
            "--friendly-name",
            "Owned QA",
            "--purpose-tldr",
            "t",
            "--purpose-context",
            "P0 #5458 reproduction.",
            "--owned-checkout",
            str(owned),
            "--json",
        ),
        "mission create",
    )
    slug = json.loads(created.stdout)["mission_slug"]
    feature_dir = owned / "kitty-specs" / slug
    (feature_dir / "spec.md").write_text("# Spec\n\n## Requirements\n\n- **FR-001**: x.\n", encoding="utf-8")
    (feature_dir / "plan.md").write_text("# Plan\n\nx\n", encoding="utf-8")
    (feature_dir / "tasks.md").write_text(
        "# Tasks\n\n## Work Package WP01: one\n\n**Dependencies**: None\n\nRequirement refs: FR-001\n\n"
        "## Work Package WP02: two\n\n**Dependencies**: None\n\nRequirement refs: FR-001\n",
        encoding="utf-8",
    )
    (feature_dir / "tasks").mkdir(exist_ok=True)
    (feature_dir / "tasks" / "WP01-work.md").write_text(_wp_file("WP01", "one"), encoding="utf-8")
    (feature_dir / "tasks" / "WP02-work.md").write_text(_wp_file("WP02", "two"), encoding="utf-8")
    _git(owned, "add", "-A")
    _git(owned, "commit", "-q", "-m", "planning")
    _ok(run_cli(owned, "agent", "mission", "finalize-tasks", "--mission", slug, "--owned-checkout", str(owned), "--json"), "finalize-tasks")

    def move(wp_id: str, lane: str, agent: str, *extra: str) -> subprocess.CompletedProcess[str]:
        return run_cli(owned, "agent", "tasks", "move-task", wp_id, "--to", lane, "--agent", agent, "--mission", slug, "--owned-checkout", str(owned), *extra)

    def mark_done(task_id: str) -> None:
        _ok(
            run_cli(owned, "agent", "tasks", "mark-status", task_id, "--status", "done", "--mission", slug, "--owned-checkout", str(owned)),
            f"mark-status {task_id}",
        )

    return owned, slug, feature_dir, move, mark_done


def test_owned_wp_without_implementation_cannot_reach_approved_through_in_review(tmp_path: Path, run_cli: RunCli) -> None:
    owned, _slug, feature_dir, move, mark_done = _owned_mission(tmp_path, run_cli)

    # WP01: a real implementation, reviewed and approved independently.
    _ok(move("WP01", "claimed", _IMPLEMENTER), "WP01 claimed")
    _ok(move("WP01", "in_progress", _IMPLEMENTER), "WP01 in_progress")
    (owned / "src" / "one").mkdir(parents=True)
    (owned / "src" / "one" / "m.py").write_text("X=1\n", encoding="utf-8")
    _git(owned, "add", "src")
    _git(owned, "commit", "-q", "-m", "WP01 impl")
    mark_done("TWP01")
    _ok(move("WP01", "for_review", _IMPLEMENTER), "WP01 for_review")
    _ok(move("WP01", "in_review", _REVIEWER), "WP01 in_review")
    _ok(move("WP01", "approved", _REVIEWER, "--reviewer", "reviewer", "--approval-ref", "review/WP01"), "WP01 approved")

    # WP02: claimed and started; nothing is written under src/two/.
    _ok(move("WP02", "claimed", _IMPLEMENTER), "WP02 claimed")
    _ok(move("WP02", "in_progress", _IMPLEMENTER), "WP02 in_progress")
    mark_done("TWP02")

    control = move("WP02", "for_review", _IMPLEMENTER)
    assert control.returncode != 0 and _MISSING in control.stdout + control.stderr, (
        f"control: --to for_review must refuse {_MISSING} for a WP with no owned change\nstdout:\n{control.stdout[-1500:]}\nstderr:\n{control.stderr[-800:]}"
    )

    to_review = move("WP02", "in_review", _IMPLEMENTER)
    approved = move("WP02", "approved", _REVIEWER, "--reviewer", "reviewer", "--approval-ref", "review/WP02")

    lane = _latest_lane(feature_dir / "status.events.jsonl", "WP02")
    assert not (owned / "src" / "two").exists(), "fixture: WP02 wrote nothing under src/two/"
    assert lane != "approved", (
        f"P0 #5458: WP02 has no committed change under its owned_files src/two/**, yet it ended {lane!r} "
        f"(--to in_review rc={to_review.returncode}, --to approved rc={approved.returncode}). "
        f"The {_MISSING} guard covers only an explicit --to for_review; a move that passes through for_review "
        "or lands in approved must refuse the same hollow WP."
    )


def test_an_owned_approval_with_no_owned_change_left_is_refused_at_the_move(tmp_path: Path, run_cli: RunCli) -> None:
    """Operator ruling 3 (28 Dec 2026): the approving move's ``implementation-ready`` reads the owned checkout's own window.

    Before the fix the guard's reader returned nothing for an owned checkout, so the guard fell back to
    "any prior event" and, with Core's interim check retired, nothing refused an approval whose owned change
    was gone. WP01 is implemented, submitted and claimed for review; the implementation is then reverted,
    so the owned checkout's window holds no change to ``src/one/**``. The approval must refuse.
    """
    owned, _slug, feature_dir, move, mark_done = _owned_mission(tmp_path, run_cli)
    _ok(move("WP01", "claimed", _IMPLEMENTER), "WP01 claimed")
    _ok(move("WP01", "in_progress", _IMPLEMENTER), "WP01 in_progress")
    (owned / "src" / "one").mkdir(parents=True)
    (owned / "src" / "one" / "m.py").write_text("X=1\n", encoding="utf-8")
    _git(owned, "add", "src")
    _git(owned, "commit", "-q", "-m", "WP01 impl")
    mark_done("TWP01")
    _ok(move("WP01", "for_review", _IMPLEMENTER), "WP01 for_review")
    _ok(move("WP01", "in_review", _REVIEWER), "WP01 in_review")
    _git(owned, "rm", "-q", "src/one/m.py")
    _git(owned, "commit", "-q", "-m", "drop WP01 impl")

    approved = move("WP01", "approved", _REVIEWER, "--reviewer", "reviewer", "--approval-ref", "review/WP01")

    assert approved.returncode != 0, f"an owned approval with no owned change left must refuse:\n{approved.stdout[-1500:]}\n{approved.stderr[-800:]}"
    assert _MISSING in " ".join((approved.stdout + approved.stderr).split()), approved.stdout[-1500:]
    assert _latest_lane(feature_dir / "status.events.jsonl", "WP01") == "in_review"
