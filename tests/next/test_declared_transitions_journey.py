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
terminal; and the Mission's ledger records which event each step was left on. The positive control for every refusal is the same call with the right
event, which advances.
"""

from __future__ import annotations

import http.client
import json
import os
import shutil
import subprocess
import sys
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pytest

from tests._support.mission_layout import checkout_of, mission_dir_of
from tests._support.in_process_cli import run_cli
from tests._support.mission_definition import write_definition
from tests._support.progression import events_taken, progression_rows

pytestmark = [pytest.mark.integration, pytest.mark.git_repo, pytest.mark.slow, pytest.mark.timeout(600), pytest.mark.usefixtures("real_events")]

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
    def __init__(self, repo: Path, env: dict[str, str], slug: str, run: Callable[..., subprocess.CompletedProcess[str]] = run_cli) -> None:
        self.repo, self.env, self.slug, self.run = repo, env, slug, run

    def advance(self, *event: str, expect_rc: int = 0) -> dict[str, Any]:
        return self.report("success", *event, expect_rc=expect_rc)

    def report(self, result: str, *event: str, expect_rc: int = 0) -> dict[str, Any]:
        args = ["next", "--agent", "claude", "--mission", self.slug, "--json", "--result", result]
        if event:
            args += ["--event", event[0]]
        proc = self.run(self.repo, self.env, *args)
        assert proc.returncode == expect_rc, f"{args}\nrc={proc.returncode}\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
        return _json(proc.stdout)

    def query(self) -> dict[str, Any]:
        proc = self.run(self.repo, self.env, "next", "--mission", self.slug, "--json")
        assert proc.returncode == 0, proc.stderr
        return _json(proc.stdout)

    def produce(self, name: str) -> None:
        (mission_dir_of(self.repo, self.slug) / name).write_text(f"# {name}\n\nWritten by the performer of the step.\n", encoding="utf-8")

    def journal(self) -> list[dict[str, Any]]:
        (run_dir,) = (self.repo / ".kittify" / "runtime" / "runs").iterdir()
        lines = (run_dir / "run.events.jsonl").read_text(encoding="utf-8").splitlines()
        return [json.loads(line) for line in lines]

    def record(self) -> list[tuple[str, dict[str, Any]]]:
        return progression_rows(self.repo, self.slug)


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
    _git(checkout_of(repo, slug), "add", "-A")
    _git(checkout_of(repo, slug), "commit", "-q", "--allow-empty", "-m", "create")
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

    rows = mission.record()
    assert events_taken(rows) == [("assess", "gather_more"), ("assess", "sufficient"), ("authorize", "revise"), ("authorize", "approve")]
    assert [kind for kind, _ in rows].count("MissionRunCompleted") == 1
    assert [row["event_type"] for row in mission.journal()] == [kind for kind, _ in rows], "the clone's journal is a copy of the record"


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
    (mission_dir_of(mission.repo, mission.slug) / "research").mkdir(exist_ok=True)
    mission.produce("research/source-register.csv")
    assert mission.advance()["step_id"] == "assess-sources"
    assert mission.advance("sufficient")["step_id"] == "output"
    assert mission.advance("approve", expect_rc=0)["step_id"] == "output"  # report.md not yet written
    mission.produce("report.md")
    assert mission.advance("approve")["kind"] == "terminal"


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


def _commit_all(repo: Path, message: str) -> None:
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", message)


def _clone(mission: _Mission, target: Path) -> _Mission:
    """A second checkout of the Mission on the same Events services, with no run of its own."""
    held = checkout_of(mission.repo, mission.slug)
    branch = subprocess.run(["git", "branch", "--show-current"], cwd=held, capture_output=True, text=True, check=True).stdout.strip()
    _git(mission.repo, "clone", "-q", "--branch", branch, str(mission.repo), str(target))
    for args in (("config", "user.name", "QA"), ("config", "user.email", "qa@example.invalid"), ("config", "commit.gpgsign", "false")):
        _git(target, *args)
    assert not (target / ".kittify" / "runtime").exists()
    return _Mission(target, mission.env, mission.slug, _run)  # a performer of its own, in its own process


def _at_assess(mission: _Mission) -> None:
    assert mission.advance()["step_id"] == "collect"
    mission.produce("register.md")
    _commit_all(checkout_of(mission.repo, mission.slug), "register")
    assert mission.advance()["step_id"] == "assess"


def test_a_fresh_checkout_on_the_same_service_continues_the_recorded_run(mission: _Mission, tmp_path: Path) -> None:
    """Architect ruling A (23 Dec 2026): the Mission's history is authoritative; the
    clone-local run is a cache rebuilt from it, not a new history."""
    _at_assess(mission)
    assert mission.advance("gather_more")["step_id"] == "collect"
    assert mission.advance()["step_id"] == "assess"
    recorded = mission.record()
    assert [kind for kind, _ in recorded][:2] == ["MissionRunStarted", "NextStepIssued"]
    assert events_taken(recorded) == [("assess", "gather_more")]
    tree = subprocess.run(["git", "ls-files", "--others", "--cached", "kitty-specs"], cwd=mission.repo, capture_output=True, text=True, check=True)
    assert "mission-events.jsonl" not in tree.stdout, "Core keeps no second ledger beside the Events one"

    fresh = _clone(mission, tmp_path / "clone")
    assert fresh.query()["step_id"] == "assess"
    assert fresh.advance("sufficient")["step_id"] == "write-up"
    (run_dir,) = (fresh.repo / ".kittify" / "runtime" / "runs").iterdir()
    assert run_dir.name == recorded[0][1]["run_id"], "the clone continues the recorded run, not a new one"
    rows = fresh.record()
    assert rows[: len(recorded)] == recorded
    assert [kind for kind, _ in rows].count("MissionRunStarted") == 1


def test_an_advance_that_cannot_be_recorded_is_refused_and_changes_nothing(mission: _Mission) -> None:
    """The write service cannot be reached: the run's journal and cursor stay as they were."""
    from specify_cli.services.addressed import ADDRESS_ENV

    assert mission.advance()["step_id"] == "collect"
    mission.produce("register.md")
    (run_dir,) = (mission.repo / ".kittify" / "runtime" / "runs").iterdir()
    cached = {name: (run_dir / name).read_bytes() for name in ("run.events.jsonl", "state.json")}
    recorded = mission.record()
    url = ADDRESS_ENV["write-service"][0]
    reachable = mission.env[url]
    mission.env[url] = "http://127.0.0.1:9"  # the discard port: nothing listens

    refused = mission.advance(expect_rc=1)
    assert refused["kind"] == "blocked" and refused["error_code"].startswith("EVENTS_SERVICE_"), refused
    assert "nothing was advanced" in refused["reason"]
    assert {name: (run_dir / name).read_bytes() for name in cached} == cached
    assert mission.record() == recorded

    mission.env[url] = reachable
    assert mission.advance()["step_id"] == "assess"


@contextmanager
def _write_proxy(mission: _Mission, *, before: Callable[[], None] = lambda: None, answer: bool = True, deliver: bool = True) -> Iterator[None]:
    """Put a proxy between *mission* and the write service: it runs *before* ahead of the first Mission-row
    write, forwards every request, and drops the answer to every such write when *answer* is false,
    or the write itself when *deliver* is false."""
    from specify_cli.services.addressed import ADDRESS_ENV

    url = ADDRESS_ENV["write-service"][0]
    upstream = urlsplit(mission.env[url])
    pending = [before]

    class Forward(BaseHTTPRequestHandler):
        def _forward(self) -> None:
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            write = self.path.endswith("/mission-rows")
            if write and pending:
                pending.pop()()
            if write and not deliver:
                self.close_connection = True
                return
            assert upstream.hostname is not None
            service = http.client.HTTPConnection(upstream.hostname, upstream.port, timeout=30)
            service.request(self.command, self.path, body, {k: v for k, v in self.headers.items() if k.lower() not in {"host", "connection"}})
            served = service.getresponse()
            content = served.read()
            if write and not answer:
                self.close_connection = True
                return
            self.send_response(served.status)
            for name in ("Content-Type", "Retry-After"):
                if served.headers.get(name):
                    self.send_header(name, served.headers[name])
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        do_GET = do_POST = _forward

        def log_message(self, *_args: Any) -> None:
            """Keep the test output quiet."""

    server = ThreadingHTTPServer(("127.0.0.1", 0), Forward)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    mission.env[url] = f"http://127.0.0.1:{server.server_port}"
    try:
        yield
    finally:
        mission.env[url] = upstream.geturl()
        server.shutdown()
        server.server_close()


@pytest.mark.parametrize("result", ["failed", "blocked", "success"])
def test_a_report_the_mission_has_moved_past_is_refused_and_leaves_the_record_sound(mission: _Mission, tmp_path: Path, result: str) -> None:
    """Two performers stand at ``collect``; the peer's advance lands while this report is on its way.

    The service checks the position only on a row that moves it, so without the expected last row a late
    ``failed`` would be recorded against the step the peer reached, and no later ``next`` could replay the run.
    """
    assert mission.advance()["step_id"] == "collect"
    mission.produce("register.md")
    _commit_all(checkout_of(mission.repo, mission.slug), "register")
    peer = _clone(mission, tmp_path / "peer")
    peer.env = dict(mission.env)  # the peer reaches the service directly
    reached: list[Any] = []

    with _write_proxy(mission, before=lambda: reached.append(peer.advance()["step_id"])):
        refused = mission.report(result, expect_rc=1)

    assert reached == ["assess"]
    assert (refused["kind"], refused["error_code"]) == ("blocked", "MISSION_STEP_MOVED"), refused
    assert "nothing was advanced" in refused["reason"]
    assert _completed(mission) == ["collect"], "only the peer's completion is recorded"
    assert mission.query()["step_id"] == "assess"
    assert mission.advance("sufficient")["step_id"] == "write-up"


def test_an_advance_whose_answer_is_lost_is_found_in_the_ledger_and_goes_on(mission: _Mission) -> None:
    """The service recorded the advance and its answer never arrived. The command reads the ledger back and
    hands out the step it reached, so the caller has nothing to repeat."""
    assert mission.advance()["step_id"] == "collect"
    mission.produce("register.md")

    with _write_proxy(mission, answer=False):
        assert mission.advance()["step_id"] == "assess"

    assert _completed(mission) == ["collect"], "recorded once"
    assert mission.query()["step_id"] == "assess"


def test_an_advance_nobody_can_confirm_is_reported_as_unknown(mission: _Mission) -> None:
    """The write went out, no answer came, and the ledger does not show it: it may still arrive. The
    refusal claims neither outcome and sends the caller to a query, never to repeat its result."""
    assert mission.advance()["step_id"] == "collect"
    mission.produce("register.md")

    with _write_proxy(mission, deliver=False):
        refused = mission.advance(expect_rc=1)

    assert (refused["kind"], refused["error_code"]) == ("blocked", "EVENTS_SERVICE_UNREACHABLE"), refused
    reason = refused["reason"]
    assert "is unknown" in reason and "without a result first" in reason, reason
    assert "nothing was advanced" not in reason and "The run was not advanced" not in reason, reason
    assert mission.query()["step_id"] == "collect"
    assert mission.advance()["step_id"] == "assess"


def test_a_checkout_whose_cache_is_behind_the_record_follows_the_record(mission: _Mission, tmp_path: Path) -> None:
    """A checkout answers and continues from what another performer recorded, never from its
    own stale cache. No branch is exchanged for it: both read the same service. A result it reports
    for the step it last handed out is refused, not taken for the step the Mission stands at."""
    assert mission.advance()["step_id"] == "collect"
    mission.produce("register.md")
    _commit_all(checkout_of(mission.repo, mission.slug), "register")
    peer = _clone(mission, tmp_path / "peer")
    assert peer.advance()["step_id"] == "assess"
    assert peer.advance("sufficient")["step_id"] == "write-up"

    # This checkout's cache still stands at collect. The report would satisfy write-up, which nobody here did.
    mission.produce("report.md")
    refused = mission.advance(expect_rc=1)
    assert (refused["kind"], refused["error_code"]) == ("blocked", "MISSION_STEP_MOVED"), refused
    assert _completed(mission) == ["collect", "assess"], "write-up is not recorded as done"
    assert mission.query()["step_id"] == "write-up"
    assert mission.advance()["step_id"] == "authorize"


def test_the_record_overrides_the_cached_cursor_and_a_crashed_advance_is_not_completed_twice(mission: _Mission) -> None:
    """``state.json`` is a cache of the record's cursor, never an authority over it.

    The crash window: an advance recorded its rows, then died before writing ``state.json``.
    Its caller never heard that ``collect`` was completed, so the repeated result is refused rather
    than taken for ``assess``. Then a hand-edited cursor (a later position than the record's) is overridden."""
    assert mission.advance()["step_id"] == "collect"
    (run_dir,) = (mission.repo / ".kittify" / "runtime" / "runs").iterdir()
    before = (run_dir / "state.json").read_text(encoding="utf-8")
    mission.produce("register.md")
    assert mission.advance()["step_id"] == "assess"
    (run_dir / "state.json").write_text(before, encoding="utf-8")
    assert mission.query()["step_id"] == "assess", "a query answers from the record, not the stale cursor"
    assert mission.advance(expect_rc=1)["error_code"] == "MISSION_STEP_MOVED"
    assert mission.advance("sufficient")["step_id"] == "write-up"
    assert _completed(mission) == ["collect", "assess"], "the crashed advance's step is completed once"

    state = json.loads((run_dir / "state.json").read_text(encoding="utf-8"))
    state.update(issued_step_id="authorize", position="authorize", completed_steps=[*state["completed_steps"], "write-up"])
    (run_dir / "state.json").write_text(json.dumps(state), encoding="utf-8")
    assert mission.query()["step_id"] == "write-up"
    mission.produce("report.md")
    assert mission.advance(expect_rc=1)["error_code"] == "MISSION_STEP_MOVED"
    assert mission.advance()["step_id"] == "authorize"
    assert _completed(mission) == ["collect", "assess", "write-up"]


def _completed(mission: _Mission) -> list[str]:
    return [payload["step_id"] for kind, payload in mission.record() if kind == "NextStepAutoCompleted"]


def test_a_cache_holding_rows_the_ledger_lacks_is_refused(mission: _Mission) -> None:
    """The checkout was given a ledger that lacks this run's last rows. The next advance is
    refused ``PROGRESSION_HISTORY_DIVERGED`` and names the remedy, instead of recording a
    history with rows missing."""
    _at_assess(mission)
    (run_dir,) = (mission.repo / ".kittify" / "runtime" / "runs").iterdir()
    journal = run_dir / "run.events.jsonl"
    rows = journal.read_text(encoding="utf-8").splitlines()
    extra = json.loads(rows[-1])
    extra["payload"].update(from_step="assess", event="sufficient", step_id="write-up")
    journal.write_text("\n".join([*rows, json.dumps(extra)]) + "\n", encoding="utf-8")
    recorded = mission.record()

    refused = mission.advance("sufficient", expect_rc=1)
    assert (refused["kind"], refused["error_code"]) == ("blocked", "PROGRESSION_HISTORY_DIVERGED"), refused
    assert ".kittify/runtime" in refused["reason"]
    assert mission.record() == recorded, "no progression is recorded past the gap"


def test_two_checkouts_starting_one_mission_share_the_run_the_first_recorded(mission: _Mission, tmp_path: Path) -> None:
    peer = _clone(mission, tmp_path / "peer")
    assert mission.advance()["step_id"] == "collect"
    peer.advance()
    assert [kind for kind, _ in mission.record()].count("MissionRunStarted") == 1
    runs = {next((m.repo / ".kittify" / "runtime" / "runs").iterdir()).name for m in (mission, peer)}
    assert len(runs) == 1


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
    assert mission.advance()["step_id"] == "assess"
    journal.write_text(behind, encoding="utf-8")

    assert mission.advance("sufficient")["step_id"] == "write-up"
    assert [row["event_type"] for row in mission.journal()] == [kind for kind, _ in mission.record()], "the journal holds the record"
    mission.produce("report.md")
    assert mission.advance()["step_id"] == "authorize"


_NEXT_SPELLED = _DEFINITION.replace("  - to: write-up\n    event: sufficient\n", "  - to: write-up\n    event: next\n", 1)


def test_the_next_event_spelled_out_is_the_transition_on_no_event_live_and_on_replay(tmp_path: Path) -> None:
    """Charter ADR-0050: an absent event counts as ``next``; the reader records ``event: next`` as no event (#8524).

    A performer may report the spelling (``--event next``): it is taken live and recorded as ``next``,
    and a fresh checkout replays it to the same step, as a plain success would be.
    """
    assert "event: next" in _NEXT_SPELLED
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    mission = _create(tmp_path / "a", definition=_NEXT_SPELLED)
    _at_assess(mission)
    assert mission.advance("next")["step_id"] == "write-up"
    kind, taken = mission.record()[-1]
    assert (kind, taken["from_step"], taken["event"], taken["step_id"]) == ("NextStepIssued", "assess", "next", "write-up")
    assert _clone(mission, tmp_path / "clone").query()["step_id"] == "write-up"

    plain = _create(tmp_path / "b", definition=_NEXT_SPELLED)
    _at_assess(plain)
    assert plain.advance()["step_id"] == "write-up"
