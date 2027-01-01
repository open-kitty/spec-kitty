"""Composed journeys: ``setup-plan`` records ``plan.md`` through the real custody service.

The stubbed tests (``tests/coordination/test_custody_recorder.py``) assure what Core sends and how it takes
each answer; the service's own tests assure how a revision is written. These check the whole: the CLI, as a
user runs it, starts a service that may write, the plan is one commit on the Mission's branch, the checkout
is clean, and a write that must not happen leaves everything as it was.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest

from specify_cli.services.custody import CUSTODY_ADDRESS_ENV, CUSTODY_SERVICE, WRITES_ENV, CustodyError, DocumentChange, RevisionAuthor, RevisionDraft, connect
from specify_cli.services.launcher import ServiceLauncher
from specify_cli.services.resolution import ResolvedBinary
from tests._support.custody_jar import custody_jar, custody_java
from tests._support.events_stub import StubbedEvents
from tests.integration.cli_mission_fixture_7545 import dirty, flat, git, json_of, mission_with_written_plan, run_sk

pytestmark = [
    pytest.mark.usefixtures("real_events"),
    pytest.mark.integration,
    pytest.mark.e2e,
    pytest.mark.git_repo,
    pytest.mark.custody_jar,
    pytest.mark.timeout(900),
]

Mission = tuple[Path, dict[str, str], str]


@pytest.fixture
def mission(tmp_path: Path, stubbed_events: StubbedEvents) -> Iterator[Mission]:
    """A Mission with a written, uncommitted plan, in an environment where Core may write through a real service."""
    jar, java = custody_jar(), Path(custody_java()).resolve()
    repo, env, slug = mission_with_written_plan(tmp_path)
    for variable in CUSTODY_ADDRESS_ENV:
        env.pop(variable, None)
    env.update(
        {
            WRITES_ENV: "1",
            "SPEC_KITTY_CUSTODY_SERVICE_BINARY": str(jar),
            "SPEC_KITTY_SERVICE_UNPINNED": "1",
            "SPEC_KITTY_SERVICE_START_TIMEOUT": "60",
            "JAVA_HOME": str(java.parent.parent),
        }
    )
    try:
        yield repo, env, slug
    finally:
        ServiceLauncher().stop(CUSTODY_SERVICE.service, repo)


def _plan_path(slug: str) -> str:
    return f"kitty-specs/{slug}/plan.md"


def test_the_plan_is_one_commit_on_the_mission_branch_and_the_checkout_is_clean(mission: Mission) -> None:
    repo, env, slug = mission
    before = git(repo, "rev-parse", "HEAD")

    proc = run_sk(repo, env, "agent", "mission", "setup-plan", "--mission", slug, "--json")

    assert proc.returncode == 0, flat(proc)[-2000:]
    payload = json_of(proc)
    assert (payload["commit_created"], payload["commit_hash"]) == (True, git(repo, "rev-parse", "HEAD"))
    assert git(repo, "rev-parse", "HEAD^") == before
    assert git(repo, "show", "--name-only", "--format=", "HEAD").splitlines() == [_plan_path(slug)]
    assert git(repo, "show", "-s", "--format=%an <%ae>", "HEAD") == "QA <qa@example.invalid>"
    assert "Recorded-By: undertaking-custody-api" in git(repo, "show", "-s", "--format=%B", "HEAD")  # the service wrote it, not git
    assert git(repo, "show", f"HEAD:{_plan_path(slug)}") == (repo / _plan_path(slug)).read_text(encoding="utf-8").strip()
    assert dirty(repo) == []

    again = run_sk(repo, env, "agent", "mission", "setup-plan", "--mission", slug, "--json")
    assert again.returncode == 0, flat(again)[-2000:]
    assert git(repo, "rev-parse", "HEAD") == payload["commit_hash"]  # nothing changed: no second commit


def test_a_service_that_runs_read_only_is_not_restarted_and_nothing_is_written(mission: Mission) -> None:
    """Writing is decided when a service starts. Core says so; it neither restarts it nor commits with git instead."""
    repo, env, slug = mission
    before = git(repo, "rev-parse", "HEAD")
    jar = env["SPEC_KITTY_CUSTODY_SERVICE_BINARY"]
    launcher = ServiceLauncher(resolve=lambda service: _unpinned(jar, env["JAVA_HOME"]), start_timeout=60)
    running = launcher.ensure(CUSTODY_SERVICE.service, repo)

    proc = run_sk(repo, env, "agent", "mission", "setup-plan", "--mission", slug, "--json")

    assert proc.returncode != 0
    assert json_of(proc)["error_code"] == "CUSTODY_NOT_WRITABLE"
    assert "spec-kitty service stop --service custody-service" in flat(proc)
    assert git(repo, "rev-parse", "HEAD") == before
    assert dirty(repo) == [_plan_path(slug)]
    assert launcher.ensure(CUSTODY_SERVICE.service, repo).instance_id == running.instance_id


def test_what_the_service_refuses_leaves_the_branch_and_the_file_alone(mission: Mission) -> None:
    """Another git process holds the checkout's index: the service, not Core, refuses. Released, the same command records."""
    repo, env, slug = mission
    before = git(repo, "rev-parse", "HEAD")
    plan = (repo / _plan_path(slug)).read_bytes()
    lock = repo / ".git" / "index.lock"
    lock.touch()
    try:
        proc = run_sk(repo, env, "agent", "mission", "setup-plan", "--mission", slug, "--json")
    finally:
        lock.unlink()

    assert proc.returncode != 0
    assert json_of(proc)["error_code"] == "working_place_busy"
    assert (git(repo, "rev-parse", "HEAD"), (repo / _plan_path(slug)).read_bytes()) == (before, plan)

    retried = run_sk(repo, env, "agent", "mission", "setup-plan", "--mission", slug, "--json")
    assert retried.returncode == 0, flat(retried)[-2000:]
    assert git(repo, "rev-parse", "HEAD^") == before


def test_an_older_staged_version_is_refused_and_the_printed_command_helps(mission: Mission) -> None:
    repo, env, slug = mission
    plan = repo / _plan_path(slug)
    git(repo, "add", _plan_path(slug))
    plan.write_text(plan.read_text(encoding="utf-8") + "\nOne more line.\n", encoding="utf-8")

    refused = run_sk(repo, env, "agent", "mission", "setup-plan", "--mission", slug, "--json")
    payload = json_of(refused)
    assert (refused.returncode != 0, payload["error_code"]) == (True, "draft_conflict")

    subprocess.run(payload["error"].split("`")[1], shell=True, check=True, capture_output=True)
    again = run_sk(repo, env, "agent", "mission", "setup-plan", "--mission", slug, "--json")
    assert again.returncode == 0, flat(again)[-2000:]
    assert git(repo, "show", f"HEAD:{_plan_path(slug)}").endswith("One more line.")
    assert dirty(repo) == []


def test_a_branch_that_moved_since_core_read_it_is_not_overwritten(mission: Mission, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, env, slug = mission
    for variable in (WRITES_ENV, "SPEC_KITTY_CUSTODY_SERVICE_BINARY", "SPEC_KITTY_SERVICE_UNPINNED", "SPEC_KITTY_SERVICE_START_TIMEOUT", "JAVA_HOME"):
        monkeypatch.setenv(variable, env[variable])
    read_at = git(repo, "rev-parse", "HEAD")
    (repo / "other.txt").write_text("someone else's work\n", encoding="utf-8")
    git(repo, "add", "other.txt")
    git(repo, "commit", "-qm", "moved", "other.txt")
    moved = git(repo, "rev-parse", "HEAD")
    draft = RevisionDraft(
        ref=f"refs/heads/{git(repo, 'branch', '--show-current')}",
        expected_revision=read_at,
        message="stale",
        author=RevisionAuthor("QA", "qa@example.invalid"),
        changes=(DocumentChange("plan.md", "# Stale\n"),),
    )
    mission_id = json.loads((repo / "kitty-specs" / slug / "meta.json").read_text(encoding="utf-8"))["mission_id"]

    with pytest.raises(CustodyError) as refused:
        connect(repo, {WRITES_ENV: "1"}).record_revision(mission_id, draft)

    assert (refused.value.error_code, refused.value.sent) == ("revision_conflict", False)
    assert git(repo, "rev-parse", "HEAD") == moved
    assert dirty(repo) == [_plan_path(slug)]


def test_a_branch_core_protects_is_refused_before_the_service_is_asked(mission: Mission) -> None:
    repo, env, slug = mission
    branch = git(repo, "branch", "--show-current")  # the Mission's own branch: the plan goes there
    config = repo / ".kittify" / "config.yaml"
    config.write_text(config.read_text(encoding="utf-8") + f"\nprotection:\n  protected_branches: [{branch}]\n", encoding="utf-8")
    git(repo, "commit", "-qm", "protect the branch", str(config.relative_to(repo)))
    protected = git(repo, "rev-parse", "HEAD")

    proc = run_sk(repo, env, "agent", "mission", "setup-plan", "--mission", slug, "--json")

    payload = json_of(proc)
    assert (payload["commit_created"], payload["surfaces"][0]["refused"][0]["reason"]) == (False, "PROTECTED_BRANCH_REFUSED")
    assert "UNPINNED custody-service" not in proc.stderr  # no service was started for it
    assert git(repo, "rev-parse", "HEAD") == protected
    assert dirty(repo) == [_plan_path(slug)]


def test_without_java_the_plan_is_not_recorded_and_the_command_fails(mission: Mission, tmp_path: Path) -> None:
    repo, env, slug = mission
    before = git(repo, "rev-parse", "HEAD")
    tools = tmp_path / "bin"
    tools.mkdir()
    (tools / "git").symlink_to("/usr/bin/git")
    without_java = {**env, "PATH": str(tools), "JAVA_HOME": ""}

    proc = run_sk(repo, without_java, "agent", "mission", "setup-plan", "--mission", slug, "--json")

    assert proc.returncode != 0
    assert "no Java 25+ runtime was found" in flat(proc)
    assert git(repo, "rev-parse", "HEAD") == before
    assert dirty(repo) == [_plan_path(slug)]


def _unpinned(jar: str, java_home: str) -> ResolvedBinary:
    return ResolvedBinary(argv_prefix=(f"{java_home}/bin/java", "-jar", jar), path=Path(jar), source="unpinned", sha256="", pinned=False)
