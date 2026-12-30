"""A Mission runs the Mission-level transitions its recorded definition declares.

Drives the real ``spec-kitty next`` in an isolated HOME over a project-supplied
Mission Type that Core has never seen (``evidence-review``), with no work
packages, no ``implement`` step and no ``review`` step. Two of its steps are
decisions: ``assess`` is left on ``sufficient`` (forward) or ``gather_more``
(back to ``collect``), and ``authorize`` on ``approve`` (to the reserved
``end``) or ``revise`` (back to ``write-up``). The shape is that of Open Packs'
decision-based research draft (``kitty-ops/research/c2-representative-definitions``),
under neutral step ids, so no step-name check of Core's can be what moves it.

What is verified is the consumer's contract: the issued step names the events
that may complete it; a success that names none, or names one the step does not
declare, is refused with a named code and leaves the run where it was; a
declared event takes its transition, back-edges included; ``end`` is the
terminal; and the run's journal records which event each decision was answered
with. The positive control for every refusal is the same call with the right
event, which advances.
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

from tests._support.mission_definition import write_definition

pytestmark = [pytest.mark.integration, pytest.mark.git_repo, pytest.mark.slow, pytest.mark.timeout(600), pytest.mark.usefixtures("stubbed_events")]

_CLI = [sys.executable, "-m", "specify_cli"]
_TYPE = "evidence-review"

_DEFINITION = f"""\
schema_version: '1.0'
id: {_TYPE}
title: Evidence review
description: Collect evidence, judge whether it suffices, write it up, and authorise its publication.
steps:
- id: collect
  title: Collect evidence
  role: researcher
  prompt_path: steps/collect.prompt.md
  expected_output_artifacts:
  - artifact_key: evidence.register
    path_pattern: register.md
    blocking: true
- id: assess
  title: Assess sufficiency
  role: reviewer
  prompt_path: steps/assess.prompt.md
  transitions:
  - to: write-up
    event: sufficient
  - to: collect
    event: gather_more
- id: write-up
  title: Write up
  role: researcher
  prompt_path: steps/write-up.prompt.md
  expected_output_artifacts:
  - artifact_key: output.report
    path_pattern: report.md
    blocking: true
- id: authorize
  title: Authorise publication
  role: operator
  prompt_path: steps/authorize.prompt.md
  transitions:
  - to: end
    event: approve
  - to: write-up
    event: revise
"""


def _supply(repo: Path, type_id: str = _TYPE, definition: str = _DEFINITION) -> None:
    directory = repo / ".kittify" / "mission-types" / type_id
    (directory / "steps").mkdir(parents=True)
    (directory / f"{type_id}.mission-type.yaml").write_text(definition, encoding="utf-8")
    for line in definition.splitlines():
        if line.strip().startswith("prompt_path: steps/"):
            name = line.split("steps/", 1)[1].strip()
            (directory / "steps" / name).write_text(f"# {name}\n\nDo this step.\n", encoding="utf-8")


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
        proc = _run(self.repo, self.env, *args)
        assert proc.returncode == expect_rc, f"{args}\nrc={proc.returncode}\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
        return _json(proc.stdout)

    def query(self) -> dict[str, Any]:
        proc = _run(self.repo, self.env, "next", "--mission", self.slug, "--json")
        assert proc.returncode == 0, proc.stderr
        return _json(proc.stdout)

    def produce(self, name: str) -> None:
        (self.repo / "kitty-specs" / self.slug / name).write_text(f"# {name}\n\nWritten by the performer of the step.\n", encoding="utf-8")

    def journal(self) -> list[dict[str, Any]]:
        (run_dir,) = (self.repo / ".kittify" / "runtime" / "runs").iterdir()
        lines = (run_dir / "run.events.jsonl").read_text(encoding="utf-8").splitlines()
        return [json.loads(line) for line in lines]


def _create(tmp_path: Path, type_id: str = _TYPE, definition: str = _DEFINITION, *, source: Path | None = None) -> _Mission:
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
    if source is None:
        _supply(repo, type_id, definition)
    else:
        shutil.copytree(source, repo / ".kittify" / "mission-types" / type_id)
    # As ``spec-kitty init`` writes it: the run cache is clone-local, never committed.
    (repo / ".gitignore").write_text(".kittify/runtime/\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "supply")
    proc = _run(repo, env, "agent", "mission", "create", "evidence", "--mission-type", type_id, "--json")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    slug = _json(proc.stdout)["mission_slug"]
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "--allow-empty", "-m", "create")
    return _Mission(repo, env, slug)


@pytest.fixture
def mission(tmp_path: Path) -> _Mission:
    return _create(tmp_path)


def test_a_mission_follows_its_declared_transitions_to_end(mission: _Mission) -> None:
    assert mission.advance()["step_id"] == "collect"
    mission.produce("register.md")

    assess = mission.advance()
    assert assess["step_id"] == "assess"
    assert assess["events"] == [{"event": "sufficient", "to": "write-up"}, {"event": "gather_more", "to": "collect"}]
    prompt = Path(assess["prompt_file"]).read_text(encoding="utf-8")
    assert "--event <event>" in prompt and "`gather_more`: goes to step `collect`" in prompt

    # A success that names no event, or one the step does not declare, is refused and moves nothing.
    required = mission.advance(expect_rc=1)
    assert (required["kind"], required["error_code"]) == ("blocked", "NEXT_EVENT_REQUIRED")
    undeclared = mission.advance("approve", expect_rc=1)
    assert (undeclared["kind"], undeclared["error_code"]) == ("blocked", "NEXT_EVENT_NOT_DECLARED")
    assert "sufficient" in undeclared["reason"] and "gather_more" in undeclared["reason"]
    assert mission.query()["step_id"] == "assess"

    # A declared back-edge re-issues a step already completed.
    # Its output exists, but the step was completed before: it is to be done again, not confirmed.
    again = mission.advance("gather_more")
    assert (again["step_id"], again.get("existing_work")) == ("collect", None)
    assert mission.advance()["step_id"] == "assess"
    assert mission.advance("sufficient")["step_id"] == "write-up"

    # A step's blocking output still holds the step until it exists.
    held = mission.advance(expect_rc=0)
    assert held["step_id"] == "write-up" and held["guard_failures"], held
    mission.produce("report.md")
    assert mission.advance()["step_id"] == "authorize"
    assert mission.advance("revise")["step_id"] == "write-up"
    assert mission.advance()["step_id"] == "authorize"

    done = mission.advance("approve")
    assert done["kind"] == "terminal", done
    assert mission.advance()["kind"] == "terminal"

    rows = mission.journal()
    answers = [row["payload"]["answer"] for row in rows if row["event_type"] == "DecisionInputAnswered"]
    assert answers == ["gather_more", "sufficient", "revise", "approve"]
    asked = {row["payload"]["decision_id"]: row["payload"] for row in rows if row["event_type"] == "DecisionInputRequested"}
    answered = [row["payload"]["decision_id"] for row in rows if row["event_type"] == "DecisionInputAnswered"]
    assert all(decision_id in asked for decision_id in answered)
    assert [asked[d]["step_id"] for d in answered] == ["assess", "assess", "authorize", "authorize"]
    assert [row["event_type"] for row in rows].count("MissionRunCompleted") == 1


def test_an_event_needs_a_success_and_a_step_left_on_no_event_takes_none(mission: _Mission) -> None:
    proc = _run(mission.repo, mission.env, "next", "--mission", mission.slug, "--json", "--event", "approve")
    assert proc.returncode == 1 and _json(proc.stdout)["error_code"] == "NEXT_EVENT_RESULT_REQUIRED"
    proc = _run(mission.repo, mission.env, "next", "--mission", mission.slug, "--event", "approve")
    assert proc.returncode == 1 and "Error (NEXT_EVENT_RESULT_REQUIRED)" in proc.stderr

    assert mission.advance()["step_id"] == "collect"
    mission.produce("register.md")
    refused = mission.advance("sufficient", expect_rc=1)
    assert refused["error_code"] == "NEXT_EVENT_NOT_DECLARED"
    assert mission.advance()["step_id"] == "assess"


#: Open Packs' decision-based research draft keeps the step ids ``gathering`` and
#: ``output``; Core used to hold them for ``source_documented`` / ``gate_passed`` rows
#: no command writes (#8454 A1). Here they are judged only by what they declare.
_GATHERING_OUTPUT = """\
schema_version: '1.0'
id: inquiry
title: Inquiry
steps:
- id: gathering
  title: Source gathering
  prompt_path: steps/gathering.prompt.md
  expected_output_artifacts:
  - artifact_key: evidence.source-register
    path_pattern: research/source-register.csv
    blocking: true
- id: assess-sources
  title: Evidential sufficiency
  role: reviewer
  prompt_path: steps/assess-sources.prompt.md
  transitions:
  - to: output
    event: sufficient
  - to: gathering
    event: gather_more
- id: output
  title: Publication output
  prompt_path: steps/output.prompt.md
  expected_output_artifacts:
  - artifact_key: output.report.publication
    path_pattern: report.md
    blocking: true
  transitions:
  - to: end
    event: approve
"""


def test_steps_named_gathering_and_output_need_no_hand_written_events(tmp_path: Path) -> None:
    mission = _create(tmp_path, "inquiry", _GATHERING_OUTPUT)
    assert mission.advance()["step_id"] == "gathering"
    held = mission.advance()
    assert held["step_id"] == "gathering"
    assert held["guard_failures"] == ["Required artifact missing: research/source-register.csv"]
    (mission.repo / "kitty-specs" / mission.slug / "research").mkdir(exist_ok=True)
    mission.produce("research/source-register.csv")
    assert mission.advance()["step_id"] == "assess-sources"
    assert mission.advance("sufficient")["step_id"] == "output"
    assert mission.advance("approve", expect_rc=0)["step_id"] == "output"  # report.md not yet written
    mission.produce("report.md")
    assert mission.advance("approve")["kind"] == "terminal"
    assert not (mission.repo / "kitty-specs" / mission.slug / "mission-events.jsonl").exists() or all(
        json.loads(line).get("type") not in ("source_documented", "gate_passed")
        for line in (mission.repo / "kitty-specs" / mission.slug / "mission-events.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    )


def test_a_work_package_step_with_no_work_package_is_never_recorded_completed(tmp_path: Path) -> None:
    """#8454 A4: a step that declares Work Package moves and hands out no action stays where it is."""
    source = write_definition(tmp_path / "staging" / "framing", "framing", ("frame", "implement", "conclude"), work_packages=True)
    mission = _create(tmp_path, "framing", source=source)
    assert mission.advance()["step_id"] == "frame"
    first = mission.advance(expect_rc=1)
    assert first["kind"] == "blocked"
    again = mission.advance(expect_rc=1)
    assert again["kind"] == "blocked" and again.get("step_id") != "conclude", again
    completed = [row["payload"]["step_id"] for row in mission.journal() if row["event_type"] == "NextStepAutoCompleted"]
    assert completed == ["frame"]


def _progression(log: Path) -> list[tuple[str, dict[str, Any]]]:
    rows = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [(row["type"], row["payload"]) for row in rows]


def test_a_fresh_clone_continues_from_the_committed_progression_record(mission: _Mission, tmp_path: Path) -> None:
    """Architect ruling A (23 Dec 2026): the committed ``mission-events.jsonl`` is authoritative;
    the clone-local run is a cache rebuilt from it, not a new history."""
    assert mission.advance()["step_id"] == "collect"
    mission.produce("register.md")
    _git(mission.repo, "add", "-A")
    _git(mission.repo, "commit", "-qm", "register")
    assert mission.advance()["step_id"] == "assess"
    assert mission.advance("gather_more")["step_id"] == "collect"
    assert mission.advance()["step_id"] == "assess"
    log = mission.repo / "kitty-specs" / mission.slug / "mission-events.jsonl"
    status = subprocess.run(["git", "status", "--porcelain", "--", str(log)], cwd=mission.repo, capture_output=True, text=True, check=True)
    assert status.stdout == "", "every advance's record is committed"
    recorded = _progression(log)
    assert [event_type for event_type, _ in recorded][:2] == ["MissionRunStarted", "NextStepIssued"]
    assert {payload["mission_slug"] for _, payload in recorded} == {mission.slug}
    assert [p["answer"] for t, p in recorded if t == "DecisionInputAnswered"] == ["gather_more"]

    branch = subprocess.run(["git", "branch", "--show-current"], cwd=mission.repo, capture_output=True, text=True, check=True).stdout.strip()
    clone = tmp_path / "clone"
    _git(tmp_path, "clone", "-q", "--branch", branch, str(mission.repo), str(clone))
    for args in (("config", "user.name", "QA"), ("config", "user.email", "qa@example.invalid"), ("config", "commit.gpgsign", "false")):
        _git(clone, *args)
    assert not (clone / ".kittify" / "runtime").exists()
    fresh = _Mission(clone, mission.env, mission.slug)

    assert fresh.query()["step_id"] == "assess"
    assert fresh.advance("sufficient")["step_id"] == "write-up"
    (run_dir,) = (clone / ".kittify" / "runtime" / "runs").iterdir()
    assert run_dir.name == recorded[0][1]["run_id"], "the clone continues the recorded run, not a new one"
    clone_rows = _progression(clone / "kitty-specs" / mission.slug / "mission-events.jsonl")
    assert clone_rows[: len(recorded)] == recorded
    assert [t for t, _ in clone_rows].count("MissionRunStarted") == 1


def test_an_advance_whose_record_cannot_be_written_is_refused_and_changes_nothing(mission: _Mission) -> None:
    assert mission.advance()["step_id"] == "collect"
    mission.produce("register.md")
    log = mission.repo / "kitty-specs" / mission.slug / "mission-events.jsonl"
    log.unlink()
    log.mkdir()  # the record cannot be appended to

    refused = mission.advance(expect_rc=1)
    # The commit door is asked first, and it cannot commit a directory: nothing is written.
    assert (refused["kind"], refused["error_code"]) == ("blocked", "PROGRESSION_RECORD_UNCOMMITTABLE")
    journal = [row["event_type"] for row in mission.journal()]
    assert journal.count("NextStepAutoCompleted") == 0, "the cache did not advance either"

    log.rmdir()
    _git(mission.repo, "checkout", "--", str(log))
    assert mission.advance()["step_id"] == "assess"


def test_a_mission_recorded_on_protected_main_is_refused_before_anything_is_written(tmp_path: Path) -> None:
    """Operator ruling of 23 Dec 2026: an advance whose record the protected-branch policy would
    refuse to commit is not progression. The commit door's preflight refuses it, nothing is
    recorded or advanced, and the diagnostic names the routes that do work. The control is the
    same Mission marked ``commit_to_target``, which the policy admits."""
    from tests.runtime._next_mission_scaffold import direct_on_main_meta, scaffold_software_dev

    repo = tmp_path / "repo"
    slug = "042-on-main"
    scaffold_software_dev(repo, slug, with_spec=True)
    meta = repo / "kitty-specs" / slug / "meta.json"
    # The Mission keeps the identity its ledger is recorded under.
    mission_id = json.loads(meta.read_text(encoding="utf-8"))["mission_id"]
    meta.write_text(json.dumps({"mission_type": "software-dev", "mission_id": mission_id}), encoding="utf-8")
    _git(repo, "commit", "-qam", "a Mission recorded on main without commit_to_target")
    env = _env(tmp_path)
    mission = _Mission(repo, env, slug)

    refused = mission.advance(expect_rc=1)
    assert refused["error_code"] == "PROGRESSION_RECORD_UNCOMMITTABLE", refused
    assert "--commit-to-target" in refused["reason"]
    assert not (repo / "kitty-specs" / slug / "mission-events.jsonl").exists(), "nothing is written"

    meta.write_text(json.dumps({**direct_on_main_meta("software-dev"), "mission_id": mission_id}), encoding="utf-8")
    _git(repo, "commit", "-qam", "commit_to_target")
    assert mission.advance()["kind"] == "step"
    log = repo / "kitty-specs" / slug / "mission-events.jsonl"
    assert subprocess.run(["git", "status", "--porcelain", "--", str(log)], cwd=repo, capture_output=True, text=True, check=True).stdout == ""


def test_a_clone_whose_cache_is_behind_the_committed_record_follows_the_record(mission: _Mission, tmp_path: Path) -> None:
    """The record is the authority, the cache only a cache: a clone that pulls another clone's
    advances answers and continues from the record, never from its own stale cache, and
    the record stays replayable."""
    assert mission.advance()["step_id"] == "collect"
    mission.produce("register.md")
    _git(mission.repo, "add", "-A")
    _git(mission.repo, "commit", "-qm", "register")
    branch = subprocess.run(["git", "branch", "--show-current"], cwd=mission.repo, capture_output=True, text=True, check=True).stdout.strip()

    other = tmp_path / "other"
    _git(tmp_path, "clone", "-q", "--branch", branch, str(mission.repo), str(other))
    for args in (("config", "user.name", "QA"), ("config", "user.email", "qa@example.invalid"), ("config", "commit.gpgsign", "false")):
        _git(other, *args)
    peer = _Mission(other, mission.env, mission.slug)
    assert peer.advance()["step_id"] == "assess"
    assert peer.advance("sufficient")["step_id"] == "write-up"

    # The first clone's cache still stands at collect; it pulls the peer's record.
    _git(mission.repo, "pull", "-q", "--no-rebase", str(other), branch)
    assert mission.query()["step_id"] == "write-up"
    assert mission.advance()["step_id"] == "write-up"  # held by its blocking output, at the recorded position
    mission.produce("report.md")
    assert mission.advance()["step_id"] == "authorize"


def test_the_record_overrides_the_cached_cursor_and_a_crashed_advance_is_not_completed_twice(mission: _Mission, tmp_path: Path) -> None:
    """``state.json`` is a cache of the record's cursor, never an authority over it.

    The crash window: an advance appended its rows to the record and the journal, then died
    before writing ``state.json`` and before its commit. The next advance commits the
    pending rows and continues from the record; it does not complete ``collect`` again.
    Then a hand-edited cursor (a later position than the record's) is overridden. A fresh
    clone of the result still replays."""
    assert mission.advance()["step_id"] == "collect"
    (run_dir,) = (mission.repo / ".kittify" / "runtime" / "runs").iterdir()
    before = (run_dir / "state.json").read_text(encoding="utf-8")
    mission.produce("register.md")
    _git(mission.repo, "add", "-A")
    _git(mission.repo, "commit", "-qm", "register")
    assert mission.advance()["step_id"] == "assess"
    # The crash: the cursor never moved past ``collect`` and the record's commit never happened.
    (run_dir / "state.json").write_text(before, encoding="utf-8")
    _git(mission.repo, "reset", "-q", "HEAD~1")
    assert mission.query()["step_id"] == "assess", "a query answers from the record, not the stale cursor"
    assert mission.advance("sufficient")["step_id"] == "write-up"
    log = mission.repo / "kitty-specs" / mission.slug / "mission-events.jsonl"
    completed = [p["step_id"] for t, p in _progression(log) if t == "NextStepAutoCompleted"]
    assert completed == ["collect", "assess"], "the crashed advance's step is completed once"

    # A cursor edited to a later position than the record's is overridden by the record.
    state = json.loads((run_dir / "state.json").read_text(encoding="utf-8"))
    state.update(issued_step_id="authorize", position="authorize", completed_steps=[*state["completed_steps"], "write-up"])
    (run_dir / "state.json").write_text(json.dumps(state), encoding="utf-8")
    assert mission.query()["step_id"] == "write-up"
    mission.produce("report.md")
    assert mission.advance()["step_id"] == "authorize"
    assert [p["step_id"] for t, p in _progression(log) if t == "NextStepAutoCompleted"] == ["collect", "assess", "write-up"]

    branch = subprocess.run(["git", "branch", "--show-current"], cwd=mission.repo, capture_output=True, text=True, check=True).stdout.strip()
    clone = tmp_path / "clone"
    _git(tmp_path, "clone", "-q", "--branch", branch, str(mission.repo), str(clone))
    assert _Mission(clone, mission.env, mission.slug).query()["step_id"] == "authorize"


def _hook(repo: Path, *, fails: bool) -> None:
    hook = repo / ".git" / "hooks" / "pre-commit"
    if not fails:
        hook.unlink(missing_ok=True)
        return
    hook.write_text("#!/bin/sh\necho 'pre-commit: refused for the test' >&2\nexit 1\n", encoding="utf-8")
    hook.chmod(0o755)


def test_a_record_that_lost_rows_the_cache_holds_is_refused_not_committed_with_a_gap(mission: _Mission) -> None:
    """The record's commit fails, and the user discards its uncommitted rows. The cache now
    holds rows the record lacks: the next advance is refused ``PROGRESSION_HISTORY_DIVERGED``
    and names the remediation, instead of committing a record with rows missing."""
    assert mission.advance()["step_id"] == "collect"
    mission.produce("register.md")
    _git(mission.repo, "add", "-A")
    _git(mission.repo, "commit", "-qm", "register")
    log = mission.repo / "kitty-specs" / mission.slug / "mission-events.jsonl"
    _hook(mission.repo, fails=True)
    mission.advance(expect_rc=1)
    _hook(mission.repo, fails=False)
    _git(mission.repo, "checkout", "--", str(log))
    committed = _progression(log)

    refused = mission.advance("sufficient", expect_rc=1)
    assert (refused["kind"], refused["error_code"]) == ("blocked", "PROGRESSION_HISTORY_DIVERGED"), refused
    assert "mission-events.jsonl" in refused["reason"] and ".kittify/runtime" in refused["reason"]
    assert _progression(log) == committed, "no progression is recorded past the gap"


def test_an_uncommitted_record_is_committed_before_the_next_advance_and_each_row_once(mission: _Mission) -> None:
    """Operator ruling of 23 Dec 2026: an advance whose record could not be committed is
    committed by the next ``next`` before it advances, or that ``next`` is refused
    ``PROGRESSION_RECORD_UNCOMMITTED`` and advances nothing. Once the commit can succeed,
    the advance proceeds and every recorded row reaches git history exactly once."""
    assert mission.advance()["step_id"] == "collect"
    mission.produce("register.md")
    _git(mission.repo, "add", "-A")
    _git(mission.repo, "commit", "-qm", "register")
    log = mission.repo / "kitty-specs" / mission.slug / "mission-events.jsonl"
    _hook(mission.repo, fails=True)
    uncommitted = mission.advance(expect_rc=1)  # recorded in the working copy, not committed
    # The step is issued in the cache, and the JSON names why the advance is not durable.
    assert (uncommitted["kind"], uncommitted["step_id"], uncommitted["error_code"]) == ("step", "assess", "PROGRESSION_RECORD_UNCOMMITTED"), uncommitted
    pending = _progression(log)

    refused = mission.advance("sufficient", expect_rc=1)
    assert (refused["kind"], refused["error_code"]) == ("blocked", "PROGRESSION_RECORD_UNCOMMITTED"), refused
    assert _progression(log) == pending, "a refused advance records nothing"

    _hook(mission.repo, fails=False)
    assert mission.advance("sufficient")["step_id"] == "write-up"
    added = subprocess.run(
        ["git", "log", "-p", "--format=", "--", str(log.relative_to(mission.repo))], cwd=mission.repo, capture_output=True, text=True, check=True
    ).stdout.splitlines()
    progression = [line[1:] for line in added if line.startswith("+{")]
    assert len(progression) == len(set(progression)), "each progression row is committed once"
    completed = [json.loads(row)["payload"]["step_id"] for row in progression if '"NextStepAutoCompleted"' in row]
    assert completed == ["assess", "collect"], "git log lists newest first: collect, then assess, each once"
    status = subprocess.run(["git", "status", "--porcelain", "--", str(log)], cwd=mission.repo, capture_output=True, text=True, check=True)
    assert status.stdout == ""


def _clone(source: Path, target: Path, branch: str) -> None:
    _git(source.parent, "clone", "-q", "--branch", branch, str(source), str(target))
    for args in (("config", "user.name", "QA"), ("config", "user.email", "qa@example.invalid"), ("config", "commit.gpgsign", "false")):
        _git(target, *args)


def test_two_clones_records_union_through_the_merge_driver_and_two_runs_are_refused(mission: _Mission, tmp_path: Path) -> None:
    """Operator ruling of 23 Dec 2026 ("Add a merge driver"). Two clones each start the Mission.
    Merged without the driver, the log conflicts and its markers are refused
    ``PROGRESSION_RECORD_MALFORMED``, never skipped. Merged with it, both clones' rows are
    unioned and the reader refuses the two runs ``PROGRESSION_HISTORY_MULTIPLE_RUNS``:
    one run never silently wins."""
    (mission.repo / ".gitattributes").write_text("kitty-specs/**/mission-events.jsonl merge=spec-kitty-mission-events\n", encoding="utf-8")
    _git(mission.repo, "add", ".gitattributes")
    _git(mission.repo, "commit", "-qm", "attributes")
    branch = subprocess.run(["git", "branch", "--show-current"], cwd=mission.repo, capture_output=True, text=True, check=True).stdout.strip()
    first, second = tmp_path / "first", tmp_path / "second"
    _clone(mission.repo, first, branch)
    _clone(mission.repo, second, branch)
    ours, theirs = _Mission(first, mission.env, mission.slug), _Mission(second, mission.env, mission.slug)
    assert ours.advance()["step_id"] == "collect"
    assert theirs.advance()["step_id"] == "collect"
    log = first / "kitty-specs" / mission.slug / "mission-events.jsonl"
    theirs_log = second / "kitty-specs" / mission.slug / "mission-events.jsonl"
    ours_rows, theirs_rows = log.read_text(encoding="utf-8").splitlines(), theirs_log.read_text(encoding="utf-8").splitlines()

    # No driver configured: git's own merge conflicts and leaves its markers in the log.
    pulled = subprocess.run(["git", "pull", "-q", "--no-rebase", str(second), branch], cwd=first, capture_output=True, text=True, check=False)
    assert pulled.returncode != 0 and "<<<<<<<" in log.read_text(encoding="utf-8")
    proc = _run(first, mission.env, "next", "--mission", mission.slug, "--json")
    assert _json(proc.stdout)["error_code"] == "PROGRESSION_RECORD_MALFORMED", proc.stdout
    _git(first, "merge", "--abort")

    _git(first, "config", "merge.spec-kitty-mission-events.driver", f"{sys.executable} -m specify_cli merge-driver-mission-events %O %A %B")
    _git(first, "pull", "-q", "--no-rebase", str(second), branch)
    merged = log.read_text(encoding="utf-8").splitlines()
    assert set(merged) == set(ours_rows) | set(theirs_rows) and len(merged) == len(set(merged)), "both clones' rows, each once"
    assert [json.loads(row)["type"] for row in merged].count("MissionRunStarted") == 2

    proc = _run(first, mission.env, "next", "--mission", mission.slug, "--json")
    assert _json(proc.stdout)["error_code"] == "PROGRESSION_HISTORY_MULTIPLE_RUNS", proc.stdout
    refused = ours.advance(expect_rc=1)
    assert (refused["kind"], refused["error_code"]) == ("blocked", "PROGRESSION_HISTORY_MULTIPLE_RUNS"), refused


def test_an_advance_on_a_detached_head_is_refused_and_leaves_the_log_untouched(mission: _Mission) -> None:
    """The commit door refuses a detached HEAD: the advance is refused
    ``PROGRESSION_RECORD_UNCOMMITTABLE`` and, as the refusal says, nothing is written to the
    Mission's log. Back on the branch it advances."""
    assert mission.advance()["step_id"] == "collect"
    mission.produce("register.md")
    _git(mission.repo, "add", "-A")
    _git(mission.repo, "commit", "-qm", "register")
    branch = subprocess.run(["git", "branch", "--show-current"], cwd=mission.repo, capture_output=True, text=True, check=True).stdout.strip()
    _git(mission.repo, "checkout", "-q", "--detach")
    log = mission.repo / "kitty-specs" / mission.slug / "mission-events.jsonl"
    before = log.read_text(encoding="utf-8")

    refused = mission.advance(expect_rc=1)
    assert (refused["kind"], refused["error_code"]) == ("blocked", "PROGRESSION_RECORD_UNCOMMITTABLE"), refused
    assert "nothing was advanced" in refused["reason"] and ".." not in refused["reason"]
    assert log.read_text(encoding="utf-8") == before

    _git(mission.repo, "checkout", "-q", branch)
    assert mission.advance()["step_id"] == "assess"


def test_two_clones_advancing_one_run_are_refused_at_merge_whatever_the_clocks(mission: _Mission, tmp_path: Path) -> None:
    """Both clones stand at ``assess`` of one run. The first takes the back-edge (gather_more,
    collect, assess); the second, later by the clock, answers ``sufficient``. A union of the two
    could replay cleanly into a history neither clone made, so the merge driver refuses it in
    either direction: the merge stays conflicted, the driver names the run, and the log holds
    conflict markers that ``next`` refuses rather than reads past."""
    (mission.repo / ".gitattributes").write_text("kitty-specs/**/mission-events.jsonl merge=spec-kitty-mission-events\n", encoding="utf-8")
    _git(mission.repo, "add", ".gitattributes")
    _git(mission.repo, "commit", "-qm", "attributes")
    assert mission.advance()["step_id"] == "collect"
    mission.produce("register.md")
    _git(mission.repo, "add", "-A")
    _git(mission.repo, "commit", "-qm", "register")
    assert mission.advance()["step_id"] == "assess"
    branch = subprocess.run(["git", "branch", "--show-current"], cwd=mission.repo, capture_output=True, text=True, check=True).stdout.strip()
    run_id = _progression(mission.repo / "kitty-specs" / mission.slug / "mission-events.jsonl")[0][1]["run_id"]
    first, second = tmp_path / "first", tmp_path / "second"
    for clone in (first, second):
        _clone(mission.repo, clone, branch)
        _git(clone, "config", "merge.spec-kitty-mission-events.driver", f"{sys.executable} -m specify_cli merge-driver-mission-events %O %A %B")
    ahead, behind = _Mission(first, mission.env, mission.slug), _Mission(second, mission.env, mission.slug)
    assert ahead.advance("gather_more")["step_id"] == "collect"
    assert ahead.advance()["step_id"] == "assess"
    assert behind.advance("sufficient")["step_id"] == "write-up"

    for into, source in ((first, second), (second, first)):
        log = into / "kitty-specs" / mission.slug / "mission-events.jsonl"
        pulled = subprocess.run(["git", "pull", "--no-rebase", "--no-edit", str(source), branch], cwd=into, capture_output=True, text=True, check=False)
        assert pulled.returncode != 0, pulled.stdout + pulled.stderr
        assert run_id in pulled.stdout + pulled.stderr, "the refusal names the run both clones advanced"
        assert "<<<<<<<" in log.read_text(encoding="utf-8")
        proc = _run(into, mission.env, "next", "--mission", mission.slug, "--json")
        assert _json(proc.stdout)["error_code"] == "PROGRESSION_RECORD_MALFORMED", proc.stdout
        _git(into, "merge", "--abort")


def test_a_journal_behind_the_record_is_rebuilt_even_when_the_cursor_is_current(mission: _Mission) -> None:
    """The journal is a strict prefix of the record while ``state.json`` already holds the
    record's cursor (an advance crashed after recording and writing the cursor, before
    journaling, or the journal was restored from a backup). The cache is rebuilt from the record,
    so the journal is whole again and the next advances are not refused as diverged."""
    assert mission.advance()["step_id"] == "collect"
    (run_dir,) = (mission.repo / ".kittify" / "runtime" / "runs").iterdir()
    journal = run_dir / "run.events.jsonl"
    behind = journal.read_text(encoding="utf-8")
    mission.produce("register.md")
    _git(mission.repo, "add", "-A")
    _git(mission.repo, "commit", "-qm", "register")
    assert mission.advance()["step_id"] == "assess"
    journal.write_text(behind, encoding="utf-8")

    assert mission.advance("sufficient")["step_id"] == "write-up"
    log = mission.repo / "kitty-specs" / mission.slug / "mission-events.jsonl"
    assert [row["event_type"] for row in mission.journal()] == [t for t, _ in _progression(log)], "the journal holds the record"
    mission.produce("report.md")
    assert mission.advance()["step_id"] == "authorize"


_NEXT_SPELLED = _DEFINITION.replace("  - to: write-up\n    event: sufficient\n", "  - to: write-up\n    event: next\n", 1)


def test_the_next_event_spelled_out_is_the_transition_on_no_event_live_and_on_replay(tmp_path: Path) -> None:
    """Charter ADR-0050: an absent event counts as ``next``; the reader records ``event: next`` as no event (#8524).

    A performer may report the spelling (``--event next``): it is taken live, recorded as the answer
    ``next``, and a fresh clone replays that answer to the same step, as a plain success would be.
    """
    assert "event: next" in _NEXT_SPELLED
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    mission = _create(tmp_path / "a", definition=_NEXT_SPELLED)
    assert mission.advance()["step_id"] == "collect"
    mission.produce("register.md")
    _git(mission.repo, "add", "-A")
    _git(mission.repo, "commit", "-qm", "register")
    assert mission.advance()["step_id"] == "assess"

    assert mission.advance("next")["step_id"] == "write-up"
    recorded = _progression(mission.repo / "kitty-specs" / mission.slug / "mission-events.jsonl")
    assert [p["answer"] for t, p in recorded if t == "DecisionInputAnswered"] == ["next"]

    branch = subprocess.run(["git", "branch", "--show-current"], cwd=mission.repo, capture_output=True, text=True, check=True).stdout.strip()
    clone = tmp_path / "clone"
    _git(tmp_path, "clone", "-q", "--branch", branch, str(mission.repo), str(clone))
    assert _Mission(clone, mission.env, mission.slug).query()["step_id"] == "write-up"

    plain = _create(tmp_path / "b", definition=_NEXT_SPELLED)
    plain.advance()
    plain.produce("register.md")
    _git(plain.repo, "add", "-A")
    _git(plain.repo, "commit", "-qm", "register")
    plain.advance()
    assert plain.advance()["step_id"] == "write-up"
