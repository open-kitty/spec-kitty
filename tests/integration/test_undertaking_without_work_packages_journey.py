"""An unfamiliar Mission Type without work packages, end to end through Spec Kitty commands.

Crossroads Undertaking II: a real consumer supplies a type Core has never seen
(``evidence-review``: no work packages, no ``implement``, no ``review`` step),
creates a Mission of it, runs it with ``next`` through two decisions held by
different roles, a declared back-edge and the definition's ``end``, accepts it,
lands it, closes it and archives it. Each gate refuses with a named code while its
condition is absent, and the same command passes once it holds:

* ``accept`` before the definition's end;
* ``consolidate`` before acceptance (``ACCEPTANCE_NOT_RECORDED``) and before the end
  (``UNDERTAKING_NOT_FULFILLED``);
* ``consolidate`` after content changed on the Mission branch since acceptance
  (``ACCEPTED_CONTENT_CHANGED``), until the Mission is accepted again
  (Architect ruling C of 23 Dec 2026: what lands is what was accepted).

The definition is the shape of Open Packs' decision-based research draft
(``kitty-ops/research/c2-representative-definitions``) under its own step ids.

What this does NOT show: that the ``authorize`` decision was taken with the authority
its ``role: operator`` declares. Whoever runs ``next`` answers it; the record names that
answerer (``--agent``), not a verified holder of the role. Who may exercise a declared
authority is the governance arrangement's to establish (Charter #864); ruling C's
"authorised" decision is recorded here, not verified.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

pytestmark = [pytest.mark.integration, pytest.mark.git_repo, pytest.mark.slow, pytest.mark.timeout(900), pytest.mark.usefixtures("stubbed_events")]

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


class _Project:
    def __init__(self, base: Path) -> None:
        self.repo = base / "repo"
        self.repo.mkdir()
        self.env = dict(os.environ)
        for key in ("home", "xc", "xcache", "xd"):
            (base / key).mkdir(parents=True, exist_ok=True)
        self.env.update(
            HOME=str(base / "home"),
            XDG_CONFIG_HOME=str(base / "xc"),
            XDG_CACHE_HOME=str(base / "xcache"),
            XDG_DATA_HOME=str(base / "xd"),
            SPEC_KITTY_NO_UPGRADE_CHECK="1",
            SPEC_KITTY_NON_INTERACTIVE="1",
            COLUMNS="500",
            NO_COLOR="1",
        )
        self.slug = ""

    def git(self, *args: str) -> str:
        return subprocess.run(["git", *args], cwd=self.repo, check=True, capture_output=True, text=True).stdout

    def sk(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([*_CLI, *args], cwd=self.repo, env=self.env, capture_output=True, text=True, check=False)

    def ok(self, *args: str) -> str:
        proc = self.sk(*args)
        assert proc.returncode == 0, f"{args}\nrc={proc.returncode}\n{proc.stdout[-3000:]}\n{proc.stderr[-3000:]}"
        return proc.stdout

    def advance(self, *event: str) -> dict[str, Any]:
        args = ["next", "--agent", "claude", "--mission", self.slug, "--json", "--result", "success", *(("--event", event[0]) if event else ())]
        return _json(self.ok(*args))

    def produce(self, name: str) -> None:
        (self.repo / "kitty-specs" / self.slug / name).write_text(f"# {name}\n", encoding="utf-8")

    def commit(self, message: str) -> None:
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)

    def accepted_commit(self) -> str:
        meta = json.loads((self.repo / "kitty-specs" / self.slug / "meta.json").read_text(encoding="utf-8"))
        assert meta.get("accepted_at"), meta
        return str(meta["accept_commit"])

    def refused(self, code: str, *args: str) -> None:
        proc = self.sk(*args)
        assert proc.returncode != 0, f"{args} was not refused:\n{proc.stdout[-2000:]}"
        assert code in proc.stdout + proc.stderr, f"{args} refused without {code}:\n{proc.stdout[-2000:]}\n{proc.stderr[-2000:]}"


def _json(text: str) -> dict[str, Any]:
    loaded: dict[str, Any] = json.JSONDecoder().raw_decode(text[text.index("{") :])[0]
    return loaded


@pytest.fixture
def project(tmp_path: Path) -> _Project:
    project = _Project(tmp_path)
    for args in (
        ("init", "-q", "-b", "main"),
        ("config", "user.name", "QA"),
        ("config", "user.email", "qa@example.invalid"),
        ("config", "commit.gpgsign", "false"),
        ("commit", "-q", "--allow-empty", "-m", "root"),
    ):
        project.git(*args)
    project.ok("init", "--ai", "claude", "--non-interactive")
    supplied = tmp_path / "supply" / _TYPE
    (supplied / "steps").mkdir(parents=True)
    (supplied / f"{_TYPE}.mission-type.yaml").write_text(_DEFINITION, encoding="utf-8")
    for step in ("collect", "assess", "write-up", "authorize"):
        (supplied / "steps" / f"{step}.prompt.md").write_text(f"# {step}\n\nDo the {step} step.\n", encoding="utf-8")
    project.ok("mission-type", "add", str(supplied))
    (project.repo / "notes.md").write_text("# Project notes\n", encoding="utf-8")
    project.commit("supply")
    project.slug = _json(project.ok("agent", "mission", "create", "evidence", "--mission-type", _TYPE, "--json"))["mission_slug"]
    project.commit("create")
    return project


def test_an_unfamiliar_type_without_work_packages_runs_is_accepted_lands_and_ends(project: _Project) -> None:
    accept = ("accept", "--mission", project.slug, "--mode", "local", "--json")
    land = ("consolidate", "--mission", project.slug)

    assert project.advance()["step_id"] == "collect"
    project.produce("register.md")
    assert project.advance()["step_id"] == "assess"
    assert project.advance("gather_more")["step_id"] == "collect"
    assert project.advance()["step_id"] == "assess"
    assert project.advance("sufficient")["step_id"] == "write-up"
    project.produce("report.md")
    assert project.advance()["step_id"] == "authorize"
    project.commit("work")

    # Not at the definition's end yet: neither acceptance nor landing.
    project.refused("acceptance refused", *accept)
    project.refused("UNDERTAKING_NOT_FULFILLED", *land)

    assert project.advance("approve")["kind"] == "terminal"
    # Reaching end leaves nothing of the Mission to commit: the record and the retrospective
    # capture are committed with the last advance, so accept (below) needs no manual commit.
    assert project.git("status", "--porcelain", "--", "kitty-specs") == ""
    # A record that does not parse proves nothing: the landing refuses it with its code.
    log = project.repo / "kitty-specs" / project.slug / "mission-events.jsonl"
    log.write_text(log.read_text(encoding="utf-8") + "<<<<<<< ours\n", encoding="utf-8")
    project.commit("a merge left conflict markers in the record")
    project.refused("PROGRESSION_RECORD_MALFORMED", *land)
    project.git("revert", "--no-edit", "HEAD")
    project.refused("ACCEPTANCE_NOT_RECORDED", *land)
    project.ok(*accept)
    first_acceptance = project.accepted_commit()

    # Content changed on the Mission branch after acceptance: refused until accepted again.
    project.produce("report.md")
    (project.repo / "kitty-specs" / project.slug / "report.md").write_text("# report, revised after acceptance\n", encoding="utf-8")
    project.commit("revise the report after acceptance")
    project.refused("ACCEPTED_CONTENT_CHANGED", *land)
    project.ok(*accept)
    assert project.accepted_commit() != first_acceptance

    # A dirty checkout refuses the landing before anything moves.
    (project.repo / "notes.md").write_text("# Project notes\n\nan uncommitted edit\n", encoding="utf-8")
    project.refused("LANDING_CHECKOUT_DIRTY", *land)
    # The dry run says every condition holds only when the landing itself would proceed.
    project.refused("LANDING_CHECKOUT_DIRTY", *land, "--dry-run")
    assert project.git("branch", "--show-current").strip() != "main"
    project.git("checkout", "--", "notes.md")

    project.ok(*land)
    assert project.git("branch", "--show-current").strip() == "main"
    # A Mission lands once.
    project.refused("ALREADY_LANDED", *land)
    landed = project.git("show", "-s", "--format=%P", "HEAD~1").split()
    meta = json.loads(project.git("show", f"main:kitty-specs/{project.slug}/meta.json"))
    assert meta["merged_commit"] == project.git("rev-parse", "HEAD~1").strip()
    assert landed[1] == project.git("rev-parse", meta.get("mission_branch") or f"kitty/mission-{project.slug}").strip()
    assert project.git("show", f"main:kitty-specs/{project.slug}/report.md") == "# report, revised after acceptance\n"

    done = _json(project.ok("next", "--mission", project.slug, "--json"))
    assert done["mission_state"] == "done"
    # Answered from the run's own end, not by a work-package verdict the Mission never had.
    assert "work package" not in str(done.get("reason") or "")
    assert _json(project.ok("agent", "status", "lifecycle", "--mission", project.slug, "--json"))["state"] == "recently_completed"
    assert _json(project.ok("mission", "close", "--mission", project.slug, "--json"))["result"] == "closed"
    project.ok("archive", "create", project.slug, "--by", "qa", "--reason", "published", "--json")


_ACCEPT = ("accept", "--mission", "{slug}", "--mode", "local", "--json")


def _accept(project: _Project) -> tuple[str, ...]:
    return tuple(arg.format(slug=project.slug) for arg in _ACCEPT)


def _run_to_end(project: _Project) -> None:
    """Run the Mission to its definition's end the short way (no back-edge), committing the work."""
    assert project.advance()["step_id"] == "collect"
    project.produce("register.md")
    assert project.advance()["step_id"] == "assess"
    assert project.advance("sufficient")["step_id"] == "write-up"
    project.produce("report.md")
    assert project.advance()["step_id"] == "authorize"
    project.commit("work")
    assert project.advance("approve")["kind"] == "terminal"


def _record(project: _Project) -> Path:
    return project.repo / "kitty-specs" / project.slug / "mission-events.jsonl"


def _commit_conflict_markers(project: _Project) -> None:
    log = _record(project)
    log.write_text(log.read_text(encoding="utf-8") + "<<<<<<< ours\n", encoding="utf-8")
    project.commit("a merge left conflict markers in the record")


def _commit_second_run(project: _Project) -> None:
    """Append a second ``MissionRunStarted`` of the Mission, as two clones' records unioned by the merge driver leave it."""
    log = _record(project)
    lines = log.read_text(encoding="utf-8").splitlines()
    started = json.loads(next(line for line in lines if '"MissionRunStarted"' in line))
    started["payload"]["run_id"] = "second-run-of-another-clone"
    log.write_text("\n".join([*lines, json.dumps(started, sort_keys=True)]) + "\n", encoding="utf-8")
    project.commit("two clones' records unioned")


def _meta(project: _Project, ref: str | None = None) -> dict[str, Any]:
    if ref is None:
        loaded: dict[str, Any] = json.loads((project.repo / "kitty-specs" / project.slug / "meta.json").read_text(encoding="utf-8"))
        return loaded
    shown: dict[str, Any] = json.loads(project.git("show", f"{ref}:kitty-specs/{project.slug}/meta.json"))
    return shown


def _progression_lines(project: _Project) -> tuple[list[str], list[int]]:
    """The record's lines, and the indexes of its progression rows (those the run replays)."""
    from spec_kitty_events.mission_next import MISSION_NEXT_EVENT_TYPES

    lines = _record(project).read_text(encoding="utf-8").splitlines()
    return lines, [index for index, line in enumerate(lines) if json.loads(line).get("type") in MISSION_NEXT_EVENT_TYPES]


def test_accept_judges_the_record_not_a_local_cache_that_departs_from_it(project: _Project) -> None:
    """accept reconciles a local run with the committed record by next's rule (#8500 landing).

    A cache holding rows the record lacks, or rows that differ from it, is refused
    (``PROGRESSION_HISTORY_DIVERGED``); a cache the record has moved ahead of (another
    clone advanced and its record was pulled) is judged by the record, as ``next``
    answers a query from it.
    """
    _run_to_end(project)
    ended = project.git("rev-parse", "HEAD").strip()
    lines, progression = _progression_lines(project)

    # The record lost its last progression rows, which this clone's cache still holds.
    kept = [line for index, line in enumerate(lines) if index not in progression[-2:]]
    _record(project).write_text("\n".join(kept) + "\n", encoding="utf-8")
    project.commit("the record lost rows")
    project.refused("PROGRESSION_HISTORY_DIVERGED", *_accept(project))
    assert not _meta(project).get("accepted_at")
    project.git("reset", "-q", "--hard", ended)

    # A recorded row differs from the cache's: the record says the last decision was another answer.
    answered = next(index for index in reversed(progression) if json.loads(lines[index])["payload"].get("answer") == "approve")
    row = json.loads(lines[answered])
    row["payload"]["answer"] = "revise"
    _record(project).write_text("\n".join([*lines[:answered], json.dumps(row, sort_keys=True), *lines[answered + 1 :]]) + "\n", encoding="utf-8")
    project.commit("a recorded row was rewritten")
    project.refused("PROGRESSION_HISTORY_DIVERGED", *_accept(project))
    assert not _meta(project).get("accepted_at")
    project.git("reset", "-q", "--hard", ended)


def test_accept_judges_by_a_record_that_moved_ahead_of_the_local_cache(project: _Project) -> None:
    """Another clone took the last decision and its record was pulled: accept reads the record, not the stale cache."""
    assert project.advance()["step_id"] == "collect"
    project.produce("register.md")
    assert project.advance()["step_id"] == "assess"
    assert project.advance("sufficient")["step_id"] == "write-up"
    project.produce("report.md")
    assert project.advance()["step_id"] == "authorize"
    project.commit("work")
    branch = project.git("branch", "--show-current").strip()

    clone = _Project.__new__(_Project)
    clone.repo, clone.env, clone.slug = project.repo.parent / "clone", project.env, project.slug
    subprocess.run(["git", "clone", "-q", str(project.repo), str(clone.repo)], check=True, capture_output=True)
    for key, value in (("user.name", "QA"), ("user.email", "qa@example.invalid"), ("commit.gpgsign", "false")):
        clone.git("config", key, value)
    assert clone.advance("approve")["kind"] == "terminal"
    project.git("pull", "-q", "--ff-only", str(clone.repo), branch)

    project.ok(*_accept(project))
    assert _meta(project).get("accepted_at")


def test_accept_refuses_a_record_that_does_not_read_beside_a_local_run(project: _Project) -> None:
    """The committed record is the authority, also when this clone has a run of its own (#8500 review)."""
    _run_to_end(project)
    assert (project.repo / ".kittify" / "runtime").is_dir(), "this clone holds a local run"
    ended = project.git("rev-parse", "HEAD").strip()

    for corrupt, code in ((_commit_conflict_markers, "PROGRESSION_RECORD_MALFORMED"), (_commit_second_run, "PROGRESSION_HISTORY_MULTIPLE_RUNS")):
        corrupt(project)
        project.refused(code, *_accept(project))
        # Nothing was recorded: no acceptance, nothing left to commit.
        assert not _meta(project).get("accepted_at")
        assert project.git("status", "--porcelain", "--", "kitty-specs") == ""
        project.git("reset", "-q", "--hard", ended)

    project.ok(*_accept(project))


def test_landing_refuses_each_condition_by_its_code(project: _Project) -> None:
    """The landing's refusals the journey does not reach, each alone (#8500 review)."""
    land = ("consolidate", "--mission", project.slug)
    _run_to_end(project)
    project.ok(*_accept(project))
    branch = project.git("branch", "--show-current").strip()
    accepted = project.git("rev-parse", "HEAD").strip()
    main = project.git("rev-parse", "main").strip()
    meta_path = project.repo / "kitty-specs" / project.slug / "meta.json"

    def commit_meta(message: str, **changes: str) -> None:
        meta = _meta(project)
        meta.update(changes)
        meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
        project.commit(message)

    def restore() -> None:
        project.git("reset", "-q", "--hard", accepted)
        project.git("branch", "-f", "main", main)

    # A record holding two runs proves nothing, also after the acceptance.
    _commit_second_run(project)
    project.refused("PROGRESSION_HISTORY_MULTIPLE_RUNS", *land)
    restore()

    # An accepted commit that is not on the Mission branch accepted nothing that lands.
    forged = project.git("commit-tree", f"{accepted}^{{tree}}", "-m", "a commit off the Mission branch").strip()
    commit_meta("forge the accepted commit", accept_commit=forged)
    project.refused("ACCEPTED_CONTENT_CHANGED", *land)
    restore()

    # meta.json may change after the acceptance only in what accepting records.
    commit_meta("rename the Mission after acceptance", friendly_name="TAMPERED")
    project.refused("ACCEPTED_CONTENT_CHANGED", *land, "--dry-run")
    restore()

    # Landing onto the Mission branch itself lands nothing.
    project.refused("LANDING_NOTHING_TO_LAND", *land, "--target", branch)

    # A Mission lands once: a recorded landing alone refuses ...
    commit_meta("record a landing", merged_at="2026-12-24T00:00:00+00:00")
    project.refused("ALREADY_LANDED", *land)
    restore()
    # ... and so does a target that already holds the Mission branch, with no landing recorded.
    project.git("branch", "-f", "main", accepted)
    project.refused("ALREADY_LANDED", *land)
    restore()

    project.ok(*land, "--dry-run")


def _target_checkout(project: _Project) -> tuple[Path, Any]:
    """A checkout of the target, ``main``, beside the repository, and a git runner for it."""
    target = project.repo.parent / "target"
    project.git("worktree", "add", "-q", str(target), "main")

    def git(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=target, check=True, capture_output=True, text=True).stdout

    return target, git


def test_landing_refuses_a_target_whose_record_of_the_run_diverges(project: _Project) -> None:
    """Another clone advanced the same run differently and landed its record: a coded refusal, not a raw conflict."""
    land = ("consolidate", "--mission", project.slug)
    _run_to_end(project)
    project.ok(*_accept(project))
    rows = _record(project).read_text(encoding="utf-8").splitlines()
    run_id = next(json.loads(line)["payload"]["run_id"] for line in rows if '"MissionRunStarted"' in line)
    # The target's record holds the run's start and then a step this branch never completed.
    started = next(index for index, line in enumerate(rows) if '"MissionRunStarted"' in line)
    diverging = json.loads(next(line for line in rows[started + 1 :] if '"NextStepIssued"' in line))
    diverging["payload"]["step_id"] = "write-up"
    target, git = _target_checkout(project)
    mission_dir = target / "kitty-specs" / project.slug
    mission_dir.mkdir(parents=True)
    (mission_dir / "mission-events.jsonl").write_text("\n".join([*rows[: started + 1], json.dumps(diverging, sort_keys=True)]) + "\n", encoding="utf-8")
    git("add", "-A")
    git("commit", "-q", "-m", "another clone landed its own advance of the run")
    main = project.git("rev-parse", "main").strip()

    proc = project.sk(*land)
    assert proc.returncode != 0, proc.stdout[-2000:]
    out = proc.stdout + proc.stderr
    assert "PROGRESSION_HISTORY_DIVERGED" in out, out[-2000:]
    assert run_id in out, out[-2000:]
    assert "LANDING_CONFLICT" not in out, out[-2000:]
    assert project.git("rev-parse", "main").strip() == main

    # A target that records another run of the Mission would union into two runs: refused alike.
    other = json.loads(rows[started])
    other["payload"]["run_id"] = "another-clones-run"
    (mission_dir / "mission-events.jsonl").write_text(json.dumps(other, sort_keys=True) + "\n", encoding="utf-8")
    git("commit", "-q", "-am", "another clone landed a run of its own")
    proc = project.sk(*land)
    out = proc.stdout + proc.stderr
    assert proc.returncode != 0 and "PROGRESSION_HISTORY_DIVERGED" in out and "another-clones-run" in out, out[-2000:]

    # Any other conflict is named by its paths, not by merge-tree's stage lines.
    git("reset", "-q", "--hard", "HEAD~2")
    mission_dir.mkdir(parents=True)
    (mission_dir / "report.md").write_text("# a report the target wrote\n", encoding="utf-8")
    git("add", "-A")
    git("commit", "-q", "-m", "the target wrote the Mission's report")
    proc = project.sk(*land)
    out = proc.stdout + proc.stderr
    assert proc.returncode != 0 and "LANDING_CONFLICT" in out, out[-2000:]
    assert f"kitty-specs/{project.slug}/report.md" in out and "100644" not in out, out[-2000:]


def test_landing_refuses_a_target_that_changed_the_missions_files(project: _Project) -> None:
    """What lands is what was accepted, in the merge result too (Operator ruling, 24 Dec 2026: "Refuse it").

    A target that cleanly changed the Mission's own files after the acceptance would
    merge in content nobody accepted; a target that changed only other files lands.
    """
    land = ("consolidate", "--mission", project.slug)
    _run_to_end(project)
    project.ok(*_accept(project))
    target, git = _target_checkout(project)
    main = project.git("rev-parse", "main").strip()

    addendum = target / "kitty-specs" / project.slug / "addendum.md"
    addendum.parent.mkdir(parents=True)
    addendum.write_text("# an addendum nobody accepted\n", encoding="utf-8")
    git("add", "-A")
    git("commit", "-q", "-m", "the target adds to the Mission")
    for args in (land, (*land, "--dry-run")):
        proc = project.sk(*args)
        out = proc.stdout + proc.stderr
        assert proc.returncode != 0 and "ACCEPTED_CONTENT_CHANGED" in out, out[-2000:]
        assert f"kitty-specs/{project.slug}/addendum.md" in out, out[-2000:]
    assert project.git("rev-parse", "main").strip() != main  # the target's own commit, nothing landed on it
    assert "Land " not in project.git("log", "-1", "--format=%s", "main")

    git("reset", "-q", "--hard", main)
    (target / "unrelated.md").write_text("# a change of the target's own\n", encoding="utf-8")
    git("add", "-A")
    git("commit", "-q", "-m", "the target moves on")
    project.ok(*land)
    assert project.git("show", "main:unrelated.md") == "# a change of the target's own\n"
    assert project.git("show", f"main:kitty-specs/{project.slug}/report.md") == "# report.md\n"
