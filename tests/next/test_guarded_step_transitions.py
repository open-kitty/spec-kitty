"""A step's guarded transitions are chosen by their guards at ``next``, and the transition taken is recorded (FR-005, FR-006).

Drives the real ``spec-kitty next`` in an isolated HOME over a project-supplied
Mission Type whose ``decide`` step is left on the event ``settle`` by one of two
guarded transitions. The two guards a step transition may carry are used:
``transition-context-complete`` passes when ``next`` names an agent, and
``review-ref`` fails, since ``next`` carries no review reference. The failing
transition is authored first and its target listed first, so neither the first
declared transition nor the listed step order can be what is taken.

What is verified at the consumer's contract: the transition whose guards pass is
taken; none passing and more than one passing are refused by name, with nothing
written to the record or the run; the recorded row names the
transition taken (from step, to step, event), and a run rebuilt from it goes where
the record says without judging the guards again; an unguarded step, and an explicit
``next``, advance as they did before guards existed.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from tests._support.mission_layout import checkout_of
from tests._support.in_process_cli import run_cli
from tests._support.progression import progression_rows, refused_transitions

pytestmark = [pytest.mark.integration, pytest.mark.git_repo, pytest.mark.slow, pytest.mark.timeout(600), pytest.mark.usefixtures("real_events")]

_CLI = [sys.executable, "-m", "specify_cli"]
_TYPE = "settlement"

_PASSES = "transition-context-complete"
_FAILS = "review-ref"


def _definition(to_revisit: str, to_conclude: str) -> str:
    return f"""\
schema_version: '1.0'
id: {_TYPE}
title: Settlement
description: Frame a question, decide it, and conclude or revisit.
steps:
- id: frame
  title: Frame
  prompt_path: steps/frame.prompt.md
- id: decide
  title: Decide
  prompt_path: steps/decide.prompt.md
  transitions:
  - to: revisit
    event: settle
    guard:
    - ref: {to_revisit}
  - to: conclude
    event: settle
    guard:
    - ref: {to_conclude}
- id: revisit
  title: Revisit
  prompt_path: steps/revisit.prompt.md
  transitions:
  - to: decide
- id: conclude
  title: Conclude
  prompt_path: steps/conclude.prompt.md
"""


def _guard(builtin: str) -> str:
    return f"""\
schema_version: '1.0'
id: {builtin}
title: {builtin}
interface: guard/1
implemented_by: builtin:{builtin}
"""


def _env(base: Path) -> dict[str, str]:
    env = dict(os.environ)
    for key in ("home", "xc", "xcache", "xd"):
        (base / key).mkdir(parents=True, exist_ok=True)
    env.update(
        HOME=str(base / "home"),
        XDG_CONFIG_HOME=str(base / "xc"),
        XDG_CACHE_HOME=str(base / "xcache"),
        XDG_DATA_HOME=str(base / "xd"),
        SPEC_KITTY_NO_UPGRADE_CHECK="1",
        SPEC_KITTY_NON_INTERACTIVE="1",
        COLUMNS="500",
        NO_COLOR="1",
    )
    return env


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True)


def _run(repo: Path, env: dict[str, str], *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([*_CLI, *args], cwd=repo, env=env, capture_output=True, text=True, check=False)


def _json(text: str) -> dict[str, Any]:
    loaded: dict[str, Any] = json.JSONDecoder().raw_decode(text[text.index("{") :])[0]
    return loaded


class _Mission:
    def __init__(self, repo: Path, env: dict[str, str], slug: str) -> None:
        self.repo, self.env, self.slug = repo, env, slug

    def advance(self, *event: str, expect_rc: int = 0) -> dict[str, Any]:
        args = ["next", "--agent", "claude", "--mission", self.slug, "--json", "--result", "success"]
        if event:
            args += ["--event", event[0]]
        proc = run_cli(self.repo, self.env, *args)
        assert proc.returncode == expect_rc, f"{args}\nrc={proc.returncode}\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
        return _json(proc.stdout)

    def query(self) -> dict[str, Any]:
        proc = run_cli(self.repo, self.env, "next", "--mission", self.slug, "--json")
        assert proc.returncode == 0, proc.stdout + proc.stderr
        return _json(proc.stdout)

    def progression(self) -> list[tuple[str, dict[str, Any]]]:
        return progression_rows(self.repo, self.slug)

    def refusals(self) -> list[dict[str, Any]]:
        return refused_transitions(self.repo, self.slug)

    def journal(self) -> str:
        (run_dir,) = (self.repo / ".kittify" / "runtime" / "runs").iterdir()
        return (run_dir / "run.events.jsonl").read_text(encoding="utf-8")


def _create(tmp_path: Path, to_revisit: str, to_conclude: str) -> _Mission:
    repo = tmp_path / "repo"
    repo.mkdir()
    env = _env(tmp_path)
    for args in (
        ("init", "-q", "-b", "trunk"),
        ("config", "user.name", "QA"),
        ("config", "user.email", "qa@example.invalid"),
        ("config", "commit.gpgsign", "false"),
        ("commit", "-q", "--allow-empty", "-m", "root"),
    ):
        _git(repo, *args)
    directory = repo / ".kittify" / "mission-types" / _TYPE
    (directory / "steps").mkdir(parents=True)
    (directory / "guards").mkdir()
    (directory / f"{_TYPE}.mission-type.yaml").write_text(_definition(to_revisit, to_conclude), encoding="utf-8")
    for step in ("frame", "decide", "revisit", "conclude"):
        (directory / "steps" / f"{step}.prompt.md").write_text(f"# {step}\n\nDo this step.\n", encoding="utf-8")
    for builtin in {to_revisit, to_conclude}:
        (directory / "guards" / f"{builtin}.guard.yaml").write_text(_guard(builtin), encoding="utf-8")
    (repo / ".gitignore").write_text(".kittify/runtime/\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "supply")
    proc = _run(repo, env, "agent", "mission", "create", "settle", "--mission-type", _TYPE, "--json")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    slug = _json(proc.stdout)["mission_slug"]
    _git(checkout_of(repo, slug), "add", "-A")
    _git(checkout_of(repo, slug), "commit", "-q", "--allow-empty", "-m", "create")
    return _Mission(repo, env, slug)


def _at_decide(mission: _Mission) -> None:
    """Issue ``frame``, then leave it on an explicit ``next``: an unguarded step advances as before guards."""
    assert mission.advance()["step_id"] == "frame"
    assert mission.advance("next")["step_id"] == "decide"


def test_the_transition_whose_guards_pass_is_taken_and_recorded(tmp_path: Path) -> None:
    mission = _create(tmp_path, to_revisit=_FAILS, to_conclude=_PASSES)
    _at_decide(mission)

    assert mission.advance("settle")["step_id"] == "conclude"

    # The record names the transition taken: the event, the step left, the step gone to, and its guards' outcomes.
    rows = mission.progression()
    completed = next(i for i, (t, p) in enumerate(rows) if t == "NextStepAutoCompleted" and p["step_id"] == "decide")
    kind, taken = rows[completed + 1]
    assert (kind, taken["from_step"], taken["event"], taken["step_id"]) == ("NextStepIssued", "decide", "settle", "conclude")
    assert [(outcome["guard"], outcome["result"]) for outcome in taken["guard_outcomes"]] == [(_PASSES, "pass")]

    # A run rebuilt from the record goes where the record says; its guards are not judged again.
    shutil.rmtree(mission.repo / ".kittify" / "runtime")
    assert mission.query()["step_id"] == "conclude"


@pytest.mark.parametrize(
    ("to_revisit", "to_conclude", "code"),
    [
        pytest.param(_FAILS, _FAILS, "STEP_TRANSITION_NO_GUARD_PASSES", id="none-passes"),
        pytest.param(_PASSES, _PASSES, "STEP_TRANSITION_AMBIGUOUS", id="both-pass"),
    ],
)
def test_a_guarded_branch_that_does_not_choose_exactly_one_is_refused_and_moves_nothing(tmp_path: Path, to_revisit: str, to_conclude: str, code: str) -> None:
    mission = _create(tmp_path, to_revisit, to_conclude)
    _at_decide(mission)
    recorded, journal = mission.progression(), mission.journal()

    refused = mission.advance("settle", expect_rc=1)

    assert (refused["kind"], refused["error_code"]) == ("blocked", code), refused
    assert "'decide'" in refused["reason"] and "'revisit'" in refused["reason"] and "'conclude'" in refused["reason"]
    assert mission.journal() == journal, "the run did not advance"
    assert mission.progression() == recorded, "no progression row was recorded"
    assert mission.query()["step_id"] == "decide"

    # Guards that none passed are recorded with their outcomes, once; an ambiguous branch is a fault of the definition, not a verdict.
    refusals = mission.refusals()
    if code == "STEP_TRANSITION_AMBIGUOUS":
        assert refusals == []
        return
    (refusal,) = refusals
    assert (refusal["from_step"], refusal["event"], refusal["actor"]["actor_id"]) == ("decide", "settle", "claude")
    assert refusal["run_id"] == recorded[0][1]["run_id"]
    assert [(outcome["guard"], outcome["result"]) for outcome in refusal["guard_outcomes"]] == [(to_revisit, "fail"), (to_conclude, "fail")]
    # The row moved nothing: the run is still rebuilt from the ledger to the step it stands at.
    shutil.rmtree(mission.repo / ".kittify" / "runtime")
    assert mission.query()["step_id"] == "decide"
