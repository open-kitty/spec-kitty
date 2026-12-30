"""#3933: ``setup-plan`` leaves the checkout clean, so the next gate never refuses on what it wrote.

Before the fix ``setup-plan`` committed ``plan.md`` alone and appended its lifecycle
rows to the Mission's ``status.events.jsonl``, leaving that log dirty. The rows now go
to the Events services, so the plan is all there is to commit.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests._support.events_stub import StubbedEvents
from tests.integration.cli_mission_fixture_7545 import dirty, flat, git, init_repo, json_of, run_sk

pytestmark = [pytest.mark.usefixtures("real_events"), pytest.mark.integration, pytest.mark.git_repo, pytest.mark.timeout(900)]

_PLAN = """# Implementation Plan

## Technical Context

**Language/Version**: Python 3.11
**Primary Dependencies**: none
**Storage**: N/A
**Testing**: pytest
**Target Platform**: Linux
**Project Type**: single
"""


def _mission_with_plan(tmp_path: Path) -> tuple[Path, dict[str, str], str]:
    """A Mission whose substantive plan is written but not committed."""
    repo, env = init_repo(tmp_path)
    created = run_sk(
        repo,
        env,
        *("agent", "mission", "create", "gamma", "--mission-type", "software-dev", "--topology", "single_branch"),
        *("--target-branch", "dev", "--friendly-name", "gamma", "--purpose-tldr", "g", "--purpose-context", "Fixture.", "--json"),
        check=True,
    )
    slug = str(json_of(created)["mission_slug"])
    feature_dir = repo / "kitty-specs" / slug
    (feature_dir / "spec.md").write_text(
        "# Spec\n\n## Requirements\n\n| ID | Title | User Story | Priority | Status |\n|---|---|---|---|---|\n"
        "| FR-001 | things work | As a user I want things so that ok. | High | Open |\n",
        encoding="utf-8",
    )
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "spec")
    run_sk(repo, env, "agent", "mission", "setup-plan", "--mission", slug, "--json", check=True)  # scaffold
    (feature_dir / "plan.md").write_text(_PLAN, encoding="utf-8")
    return repo, env, slug


def test_setup_plan_commits_the_plan_and_leaves_the_checkout_clean(tmp_path: Path, stubbed_events: StubbedEvents) -> None:
    repo, env, slug = _mission_with_plan(tmp_path)

    proc = run_sk(repo, env, "agent", "mission", "setup-plan", "--mission", slug, "--json")

    assert proc.returncode == 0, flat(proc)[-2000:]
    payload = json_of(proc)
    assert payload["commit_created"] is True, payload
    assert payload["commit_hash"] == git(repo, "rev-parse", "HEAD")
    committed = git(repo, "show", "--name-only", "--format=", "HEAD").splitlines()
    assert f"kitty-specs/{slug}/plan.md" in committed
    assert dirty(repo) == []
    recorded = [row["event_type"] for write in stubbed_events.write.writes("mission-rows") for row in write.body["rows"]]
    assert "PlanCompleted" in recorded


def test_setup_plan_names_the_rows_an_unreachable_service_did_not_record(tmp_path: Path, stubbed_events: StubbedEvents) -> None:
    """The plan is committed, so the command succeeds, and says what the ledger lacks and how to add it."""
    repo, env, slug = _mission_with_plan(tmp_path)

    proc = run_sk(repo, {**env, "SPEC_KITTY_EVENTS_WRITE_URL": "http://127.0.0.1:9"}, "agent", "mission", "setup-plan", "--mission", slug, "--json")

    assert proc.returncode == 0, flat(proc)[-2000:]
    payload = json_of(proc)
    assert payload["commit_created"] is True, payload
    unrecorded = payload["unrecorded_ledger_rows"]
    assert "PlanCompleted" in [row for entry in unrecorded for row in entry["rows"]]
    assert all(entry["error_code"] for entry in unrecorded)
    assert all(f"spec-kitty agent mission setup-plan --mission {slug}" in entry["next_step"] for entry in unrecorded)
