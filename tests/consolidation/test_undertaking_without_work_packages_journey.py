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
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from specify_cli.status.mission_rows import MissionRowType, record_mission_events
from tests._support.mission_layout import checkout_of, mission_dir_of, worktree_of
from tests._support.in_process_cli import run_cli
from tests._support.events_services import new_mission_id
from tests._support.progression import progression_rows
from tests._support.status_seed import start_ledger

pytestmark = [pytest.mark.usefixtures("real_events"), pytest.mark.integration, pytest.mark.git_repo, pytest.mark.slow, pytest.mark.timeout(900)]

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
        return run_cli(self.repo, self.env, *args)

    def ok(self, *args: str) -> str:
        proc = self.sk(*args)
        assert proc.returncode == 0, f"{args}\nrc={proc.returncode}\n{proc.stdout[-3000:]}\n{proc.stderr[-3000:]}"
        return proc.stdout

    def advance(self, *event: str) -> dict[str, Any]:
        args = ["next", "--agent", "claude", "--mission", self.slug, "--json", "--result", "success", *(("--event", event[0]) if event else ())]
        return _json(self.ok(*args))

    def produce(self, name: str) -> None:
        (mission_dir_of(self.repo, self.slug) / name).write_text(f"# {name}\n", encoding="utf-8")

    def commit(self, message: str) -> None:
        for checkout in {self.repo, checkout_of(self.repo, self.slug)} if self.slug else {self.repo}:
            self.git("-C", str(checkout), "add", "-A")
            self.git("-C", str(checkout), "commit", "-q", "--allow-empty", "-m", message)

    def accepted_commit(self) -> str:
        meta = json.loads((mission_dir_of(self.repo, self.slug) / "meta.json").read_text(encoding="utf-8"))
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
    # Reaching end leaves nothing of the Mission to commit: the run is in the ledger and the
    # retrospective capture is committed, so accept (below) needs no manual commit.
    assert project.git("status", "--porcelain", "--", "kitty-specs") == ""
    project.refused("ACCEPTANCE_NOT_RECORDED", *land)
    project.ok(*accept)
    first_acceptance = project.accepted_commit()

    # Content changed on the Mission branch after acceptance: refused until accepted again.
    project.produce("report.md")
    (mission_dir_of(project.repo, project.slug) / "report.md").write_text("# report, revised after acceptance\n", encoding="utf-8")
    project.commit("revise the report after acceptance")
    project.refused("ACCEPTED_CONTENT_CHANGED", *land)
    project.ok(*accept)
    assert project.accepted_commit() != first_acceptance

    # A dirty checkout refuses the landing before anything moves.
    own = worktree_of(project.repo, project.slug)
    for checkout, code in ((own, "LANDING_CHECKOUT_DIRTY"), (project.repo, "LANDING_REFUSED")):
        (checkout / "notes.md").write_text("# Project notes\n\nan uncommitted edit\n", encoding="utf-8")
        project.refused(code, *land)
        # The dry run says every condition holds only when the landing itself would proceed.
        project.refused(code, *land, "--dry-run")
        project.git("-C", str(checkout), "checkout", "--", "notes.md")

    said = project.ok(*land)
    assert f"git worktree remove {own}" in " ".join(said.split()), said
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


def test_a_step_prompt_names_the_missions_own_checkout_as_the_place_for_the_work(project: _Project) -> None:
    """#7909: a step text may still send the work to the root checkout, which is on the user's branch."""
    own = worktree_of(project.repo, project.slug)
    prompt = Path(project.advance()["prompt_file"]).read_text(encoding="utf-8")
    assert f"Mission checkout: {own} (branch kitty/mission-{project.slug})" in prompt
    assert f"commands from {project.repo}, and leave that checkout" in prompt
    early = project.sk("retrospect", "create", "--mission", project.slug)
    assert early.returncode != 0 and f"has not landed: its files are in {own}" in " ".join((early.stdout + early.stderr).split())

    project.commit("run records")
    created = project.ok("agent", "mission", "create", "in-place", "--mission-type", _TYPE, "--topology", "single_branch", "--json")
    project.slug = _json(created)["mission_slug"]
    assert "Mission checkout:" not in Path(project.advance()["prompt_file"]).read_text(encoding="utf-8")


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


def _record_run_under_a_new_id(project: _Project, *payloads: tuple[MissionRowType, dict[str, Any]], ledger: bool = True) -> None:
    """Give the Mission an id whose ledger holds *payloads*: what a ledger put back, or joined from two clones, serves.

    With *ledger* false the id has no ledger at all."""
    mission_dir = mission_dir_of(project.repo, project.slug)
    meta = _meta(project)
    (mission_dir / "meta.json").write_text(json.dumps(meta | {"mission_id": new_mission_id()}, indent=2) + "\n", encoding="utf-8")
    index = project.repo / ".kittify" / "runtime" / "feature-runs.json"
    index.write_text(index.read_text(encoding="utf-8").replace(meta["mission_id"], _meta(project)["mission_id"]), encoding="utf-8")
    if ledger:
        start_ledger(mission_dir)
    if payloads:
        record_mission_events(mission_dir, project.repo, payloads, actor="fixture")
    project.commit("the Mission's ledger is another one")


def _second_run(project: _Project) -> None:
    """The Mission's ledger holds a second ``MissionRunStarted``, as two ledgers joined would."""
    started = next(payload for kind, payload in _rows(project) if kind == MissionRowType.MISSION_RUN_STARTED)
    second = (MissionRowType.MISSION_RUN_STARTED, started | {"run_id": "second-run-of-another-clone"})
    record_mission_events(mission_dir_of(project.repo, project.slug), project.repo, [second], actor="fixture")


def _rows(project: _Project) -> list[tuple[MissionRowType, dict[str, Any]]]:
    return [(MissionRowType(kind), payload) for kind, payload in progression_rows(project.repo, project.slug)]


def _meta(project: _Project, ref: str | None = None) -> dict[str, Any]:
    if ref is None:
        loaded: dict[str, Any] = json.loads((mission_dir_of(project.repo, project.slug) / "meta.json").read_text(encoding="utf-8"))
        return loaded
    shown: dict[str, Any] = json.loads(project.git("show", f"{ref}:kitty-specs/{project.slug}/meta.json"))
    return shown


def test_accept_judges_the_record_not_a_local_cache_that_departs_from_it(project: _Project) -> None:
    """accept reconciles a local run with the Mission's ledger by next's rule (#8500 landing).

    A cache holding rows the ledger lacks is refused (``PROGRESSION_HISTORY_DIVERGED``).
    """
    _run_to_end(project)
    rows = _rows(project)

    # The ledger lost its last progression rows, which this clone's cache still holds.
    _record_run_under_a_new_id(project, *rows[:-2])

    project.refused("PROGRESSION_HISTORY_DIVERGED", *_accept(project))
    assert not _meta(project).get("accepted_at")


@pytest.mark.parametrize(("ledger", "code"), [(True, "PROGRESSION_HISTORY_DIVERGED"), (False, "MISSION_LEDGER_NOT_FOUND")])
def test_a_local_run_never_stands_in_for_a_record_that_is_gone(project: _Project, ledger: bool, code: str) -> None:
    """The local cache reached the end, but the ledger holds no run, or there is no ledger: ``next`` and accept refuse."""
    _run_to_end(project)
    _record_run_under_a_new_id(project, ledger=ledger)

    project.refused(code, *_accept(project))
    project.refused(code, "next", "--mission", project.slug, "--agent", "claude", "--result", "success", "--json")
    assert not _meta(project).get("accepted_at")


def test_landing_names_a_missing_ledger_not_an_unfinished_undertaking(project: _Project) -> None:
    _run_to_end(project)
    project.ok(*_accept(project))
    _record_run_under_a_new_id(project, ledger=False)

    project.refused("MISSION_LEDGER_NOT_FOUND", "consolidate", "--mission", project.slug)


def test_accept_judges_by_a_record_that_moved_ahead_of_the_local_cache(project: _Project) -> None:
    """Another performer took the last decision: accept reads the ledger, not this checkout's stale cache."""
    assert project.advance()["step_id"] == "collect"
    project.produce("register.md")
    assert project.advance()["step_id"] == "assess"
    assert project.advance("sufficient")["step_id"] == "write-up"
    project.produce("report.md")
    assert project.advance()["step_id"] == "authorize"
    project.commit("work")
    runtime, stale = project.repo / ".kittify" / "runtime", project.repo.parent / "stale-runtime"
    shutil.copytree(runtime, stale)
    assert project.advance("approve")["kind"] == "terminal"
    shutil.rmtree(runtime)
    shutil.copytree(stale, runtime)

    project.ok(*_accept(project))
    assert _meta(project).get("accepted_at")


def test_two_recorded_runs_prove_nothing(project: _Project) -> None:
    """The ledger is the authority, also when this clone has a run of its own (#8500 review), at accept and at the landing."""
    _run_to_end(project)
    project.ok(*_accept(project))
    accepted = project.accepted_commit()
    _second_run(project)

    project.refused("PROGRESSION_HISTORY_MULTIPLE_RUNS", *_accept(project))
    project.refused("PROGRESSION_HISTORY_MULTIPLE_RUNS", "consolidate", "--mission", project.slug)
    assert project.accepted_commit() == accepted


def test_landing_refuses_each_condition_by_its_code(project: _Project) -> None:
    """The landing's refusals the journey does not reach, each alone (#8500 review)."""
    land = ("consolidate", "--mission", project.slug)
    _run_to_end(project)
    project.ok(*_accept(project))
    own = str(checkout_of(project.repo, project.slug))
    branch = project.git("-C", own, "branch", "--show-current").strip()
    accepted = project.git("-C", own, "rev-parse", "HEAD").strip()
    project.git("switch", "-q", "--detach")  # so the test can move the target
    main = project.git("rev-parse", "main").strip()
    meta_path = mission_dir_of(project.repo, project.slug) / "meta.json"

    def commit_meta(message: str, **changes: str) -> None:
        meta = _meta(project)
        meta.update(changes)
        meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
        project.commit(message)

    def restore() -> None:
        project.git("-C", own, "reset", "-q", "--hard", accepted)
        project.git("branch", "-f", "main", main)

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
    project.git("switch", "-q", "--detach")
    project.git("worktree", "add", "-q", str(target), "main")

    def git(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=target, check=True, capture_output=True, text=True).stdout

    return target, git


def test_landing_names_the_paths_of_a_conflict(project: _Project) -> None:
    land = ("consolidate", "--mission", project.slug)
    _run_to_end(project)
    project.ok(*_accept(project))
    target, git = _target_checkout(project)
    mission_dir = target / "kitty-specs" / project.slug

    # A conflict is named by its paths, not by merge-tree's stage lines.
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
