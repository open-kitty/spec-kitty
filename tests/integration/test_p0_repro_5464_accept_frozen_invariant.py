"""Red-first reproduction of OPEN P0 #5464: accept never re-checks a negative invariant that has a result.

A negative invariant ("this pattern must not appear under ``src/``") is the
acceptance matrix's machine-checked absence gate. ``spec-kitty accept`` is
expected to judge it against the tree that will land (or, when that tree is not
available yet, to defer it to the post-consolidation check), and a result typed
into ``acceptance-matrix.json`` by hand must not stick
(``docs/guides/how-to/missions/accept-and-merge.md``).

On ``main`` the judgement is frozen at its first terminal result
(``acceptance/matrix.py::enforce_negative_invariants`` keeps any
``TERMINAL_INVARIANT_RESULTS`` row as it is), and a ``pending`` row whose scoped
directory already exists is judged against the pre-merge primary checkout, which
does not yet carry the lane's code. Nothing re-judges the row after
``consolidate``. So a Mission whose code violates its own invariant is accepted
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

The oracle is the outcome, not a mechanism: once the violating code is on the
target, the Mission must not stand accepted with NI-001 ``confirmed_absent``.
Either accept refuses, or the invariant is deferred and the landing judges it
``still_present``; the test does not prescribe which.

Marked ``p0_repro`` (ADR 2026-07-17-1): held out of every per-PR lane and run only
in the nightly ``p0-repro`` job. Run it locally with
``SPEC_KITTY_RUN_P0_REPRO=1 uv run --frozen pytest tests/integration/test_p0_repro_5464_accept_frozen_invariant.py -q``.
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
        _ok(self.sk("agent", "tasks", "move-task", "WP01", "--to", "in_review", "--mission", self.slug, "--agent", "claude"), "in_review")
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
        # The minimal fixture carries no ``contracts/`` deliverable; the waiver keeps
        # the unrelated path-convention check out of the verdict.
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


@pytest.mark.p0_repro(issue=5464)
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
    if accepted.returncode != 0:
        # The gate held only if it held on the invariant, not on an unrelated setup gap.
        assert "NI-001" in accepted.stdout + accepted.stderr, (
            f"[{scenario}] accept refused, but not on NI-001:\n{accepted.stdout[-2000:]}\n{accepted.stderr[-1000:]}"
        )
        return
    landed = mission.consolidate()
    if landed.returncode != 0:
        assert "NI-001" in landed.stdout + landed.stderr, f"[{scenario}] consolidate refused, but not on NI-001:\n{landed.stdout[-2000:]}\n{landed.stderr[-1000:]}"
        return
    assert mission.target_has_pattern(), f"fixture: a successful consolidate lands WP01's {_PATTERN} on {_TARGET!r}"

    row = mission.target_invariant()
    assert row.get("result") != "confirmed_absent", (
        f"[{scenario}] P0 #5464: accept exited 0 and consolidate landed {_PATTERN} under src/ on {_TARGET!r}, "
        f"yet the Mission's acceptance matrix records NI-001 as {row.get('result')!r} "
        f"(evidence {row.get('evidence')!r}, surface {row.get('verified_surface_kind')!r}). "
        "A negative invariant must be judged against the tree that lands, not frozen at an earlier or hand-set result."
    )
