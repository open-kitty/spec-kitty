"""Regression guard for P0 #5464 (fixed): accept never re-checked a negative invariant that had a result.

A negative invariant ("this pattern must not appear under ``src/``") is the
acceptance matrix's machine-checked absence gate, and a result typed into
``acceptance-matrix.json`` by hand must not stick.

Before the fix, the judgement was frozen at its first terminal result
(``acceptance/matrix.py::enforce_negative_invariants`` kept any
``TERMINAL_INVARIANT_RESULTS`` row as it was), and a ``pending`` row whose scoped
directory already existed was judged against the pre-merge primary checkout, which
does not yet carry the lane's code. Nothing re-judged the row after
``consolidate``. So a Mission whose code violated its own invariant was accepted
(exit 0, NI-001 ``confirmed_absent``) and consolidated onto its target branch.

Each scenario drives the real CLI through the only order 4.0.0 allows (accept,
then consolidate) on a ``lanes`` Mission whose WP01 commits ``FORBIDDEN_EVAL``
under ``src/a/``:

* ``pending_judged_pre_merge`` -- NI-001 registered ``--no-execute`` (pending);
  accept judges it against the primary checkout that lacks the lane's code.
* ``hand_set_verdict`` -- NI-001 pending, then ``result: confirmed_absent`` /
  ``evidence: "trust me"`` committed into the matrix by hand.
* ``judged_at_planning`` -- NI-001 registered with the default ``--execute``
  before any code exists, so it records ``confirmed_absent`` at once.

Oracle: consolidate must refuse the landing. The Architect's ruling on #5464 (27 Dec 2026, "(A) At
landing") is that accept defers every negative invariant to the landing and consolidate judges it on the
tree that lands. So in every scenario accept passes with NI-001 deferred, then consolidate exits non-zero
with ``LANDING_INVARIANT_VIOLATED`` naming NI-001, and the target branch does not carry ``FORBIDDEN_EVAL``
(the landing was rolled back). A landing that succeeds is a failure, whatever the matrix records.

The red-first reproduction carried ``p0_repro(issue=5464)`` (ADR 2026-07-17-1); the fix removed the marker, so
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

_PATTERN = "FORBIDDEN_EVAL"
_TARGET = "qa-target"


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True)


def _ok(proc: subprocess.CompletedProcess[str], what: str) -> subprocess.CompletedProcess[str]:
    assert proc.returncode == 0, f"setup step failed: {what} (rc={proc.returncode})\nstdout:\n{proc.stdout[-2000:]}\nstderr:\n{proc.stderr[-2000:]}"
    return proc


class _Mission:
    """A ``lanes`` Mission on ``qa-target`` whose single WP owns ``src/a/**``."""

    def __init__(self, repo: Path, run_cli: RunCli) -> None:
        self.repo = repo
        self.run_cli = run_cli
        self.slug = ""

    def sk(self, *args: str) -> subprocess.CompletedProcess[str]:
        return self.run_cli(self.repo, *args)

    def create(self) -> None:
        repo = self.repo
        repo.mkdir(parents=True)
        _git(repo, "init", "-q", "-b", "main")
        for key, value in (("user.name", "qa"), ("user.email", "qa@example.com"), ("commit.gpgsign", "false")):
            _git(repo, "config", key, value)
        _ok(self.sk("init", "--ai", "claude", "--non-interactive"), "init")
        supply_mission_types(repo)
        for rel, text in {"README.md": "x\n", "src/legacy.py": "def ok():\n    return 1\n"}.items():
            (repo / rel).parent.mkdir(parents=True, exist_ok=True)
            (repo / rel).write_text(text, encoding="utf-8")
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "init")
        _git(repo, "checkout", "-q", "-b", _TARGET)
        created = _ok(
            self.sk(
                "agent",
                "mission",
                "create",
                "ni-frozen",
                "--mission-type",
                "software-dev",
                "--topology",
                "lanes",
                "--branch-strategy",
                "already-confirmed",
                "--target-branch",
                _TARGET,
                "--friendly-name",
                "NI frozen",
                "--purpose-tldr",
                "NI frozen",
                "--purpose-context",
                "P0 #5464 reproduction.",
                "--json",
            ),
            "mission create",
        )
        self.slug = json.loads(created.stdout)["mission_slug"]
        fd = self.feature_dir
        (fd / "spec.md").write_text("# Spec\n\n## Requirements\n\n- **FR-001**: requirement 1.\n", encoding="utf-8")
        (fd / "plan.md").write_text("# Plan\n\nsrc/a.\n", encoding="utf-8")
        # The pinned software-dev definition expects a ``contracts/`` artifact (``evidence.contracts``);
        # a waiver covers layout paths only, so the fixture carries a minimal one.
        (fd / "contracts").mkdir()
        (fd / "contracts" / "README.md").write_text("# Contracts\n\nNone for this fixture.\n", encoding="utf-8")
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
        _ok(self.sk("agent", "mission", "finalize-tasks", "--mission", self.slug, "--json"), "finalize-tasks")
        analysis = repo.parent / "analysis.md"
        analysis.write_text("# Analysis\n\nNo blocking findings.\n", encoding="utf-8")
        _ok(self.sk("agent", "mission", "record-analysis", "--mission", self.slug, "--input-file", str(analysis)), "record-analysis")

    @property
    def feature_dir(self) -> Path:
        return self.repo / "kitty-specs" / self.slug

    def register_invariant(self, *extra: str) -> str:
        proc = _ok(
            self.sk(
                "agent",
                "mission",
                "acceptance-verdict",
                "--mission",
                self.slug,
                "--negative-invariant",
                "NI-001",
                "--description",
                f"no {_PATTERN} under src/",
                "--verification-method",
                "grep_absence",
                "--verification-command",
                _PATTERN,
                "--scope",
                "src",
                *extra,
                "--json",
            ),
            "acceptance-verdict --negative-invariant",
        )
        return str(json.loads(proc.stdout)["result"])

    def record_criterion_pass(self) -> None:
        _ok(
            self.sk(
                "agent",
                "mission",
                "acceptance-verdict",
                "--mission",
                self.slug,
                "--criterion",
                "FR-001",
                "--result",
                "pass",
                "--actor",
                "qa",
                "--evidence",
                "unit tests",
                "--json",
            ),
            "acceptance-verdict --criterion",
        )

    def implement_violation_and_approve(self) -> None:
        _ok(self.sk("implement", "WP01", "--mission", self.slug), "implement WP01")
        listing = _git(self.repo, "worktree", "list", "--porcelain").stdout.splitlines()
        lane = next(Path(line[len("worktree ") :]) for line in listing if line.startswith("worktree ") and "-lane-" in line)
        (lane / "src" / "a").mkdir(parents=True, exist_ok=True)
        (lane / "src" / "a" / "mod.py").write_text(f"def run(x):\n    return {_PATTERN}(x)\n", encoding="utf-8")
        _git(lane, "add", "src/a")
        _git(lane, "commit", "-q", "-m", "WP01: add src/a")
        _ok(self.sk("agent", "tasks", "mark-status", "T011", "--status", "done", "--mission", self.slug), "mark-status")
        _ok(self.sk("agent", "tasks", "move-task", "WP01", "--to", "for_review", "--mission", self.slug, "--agent", "claude"), "for_review")
        # A person claims the review (no --agent: profile human): Open Packs v0.6.0's review-independent
        # refuses an approval whose review the implementer's own identity claimed.
        _ok(self.sk("agent", "tasks", "move-task", "WP01", "--to", "in_review", "--mission", self.slug), "in_review")
        review = json.dumps({"verdict": "approved", "summary": "ok", "reviewer": "rev", "reference": "review/WP01"})
        _ok(
            self.sk(
                "agent",
                "status",
                "emit",
                "WP01",
                "--to",
                "approved",
                "--actor",
                "rev",
                "--mission",
                self.slug,
                "--review-ref",
                "review/WP01",
                "--review-result-json",
                review,
            ),
            "approve WP01",
        )

    def hand_set_confirmed_absent(self) -> None:
        path = self.feature_dir / "acceptance-matrix.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["negative_invariants"][0]["result"] = "confirmed_absent"
        data["negative_invariants"][0]["evidence"] = "trust me"
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        _git(self.repo, "add", "-A")
        _git(self.repo, "commit", "-q", "-m", "hand edit NI-001")

    def accept(self) -> subprocess.CompletedProcess[str]:
        # The waiver keeps the unrelated path-convention check out of the verdict.
        return self.sk("accept", "--mission", self.slug, "--json", "--waive-path-conventions", "--waive-reason", "P0 #5464 reproduction")

    def consolidate(self) -> subprocess.CompletedProcess[str]:
        return self.sk("consolidate", "--mission", self.slug)

    def target_has_pattern(self) -> bool:
        proc = subprocess.run(["git", "grep", "-n", _PATTERN, _TARGET, "--", "src"], cwd=self.repo, capture_output=True, text=True)
        return bool(proc.stdout.strip())

    def target_invariant(self) -> dict[str, object]:
        shown = _git(self.repo, "show", f"{_TARGET}:kitty-specs/{self.slug}/acceptance-matrix.json").stdout
        row = json.loads(shown)["negative_invariants"][0]
        assert isinstance(row, dict)
        return row


@pytest.mark.parametrize("scenario", ["pending_judged_pre_merge", "hand_set_verdict", "judged_at_planning"])
def test_accepted_mission_cannot_land_code_that_violates_its_negative_invariant(scenario: str, tmp_path: Path, run_cli: RunCli) -> None:
    mission = _Mission(tmp_path / "repo", run_cli)
    mission.create()

    if scenario == "judged_at_planning":
        assert mission.register_invariant() == "confirmed_absent", "fixture: with no code yet, the default --execute records confirmed_absent"
    else:
        mission.register_invariant("--no-execute")
    mission.record_criterion_pass()
    mission.implement_violation_and_approve()
    if scenario == "hand_set_verdict":
        mission.hand_set_confirmed_absent()

    accepted = mission.accept()
    assert accepted.returncode == 0, f"[{scenario}] accept must defer NI-001 to the landing and pass:\n{accepted.stdout[-2000:]}\n{accepted.stderr[-1000:]}"
    landed = mission.consolidate()
    output = landed.stdout + landed.stderr
    assert landed.returncode != 0, (
        f"[{scenario}] P0 #5464: consolidate landed {_PATTERN} under src/ on {_TARGET!r} although NI-001 forbids it "
        f"(matrix on the target records {mission.target_invariant().get('result')!r}). "
        f"A negative invariant must be judged on the tree that lands, and a violation must refuse the landing.\n{output[-2000:]}"
    )
    assert "LANDING_INVARIANT_VIOLATED" in output and "NI-001" in output, (
        f"[{scenario}] consolidate refused, but not with LANDING_INVARIANT_VIOLATED on NI-001:\n{landed.stdout[-2000:]}\n{landed.stderr[-1000:]}"
    )
    assert not mission.target_has_pattern(), f"[{scenario}] the refused landing must be rolled back: {_PATTERN} is still on {_TARGET!r}"
