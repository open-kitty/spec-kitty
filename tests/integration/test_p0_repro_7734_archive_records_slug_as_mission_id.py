"""Regression guard for P0 #7734 (fixed): ``archive create`` recorded the slug as ``mission_id``.

``spec-kitty archive create`` appends a record to
``.kittify/archive/archived-missions.jsonl`` keyed by ``mission_id``;
``spec-kitty archive reclaim`` (and every other "is this Mission archived?"
reader) looks the Mission up by the ULID ``mission_id`` in its ``meta.json``.

On ``main`` a ``coord`` Mission's read directory is its coordination worktree,
whose Mission directory carries the status log but no ``meta.json``. The archive
step reads its identity there, finds no ``mission_id``, and silently records the
Mission slug in its place. ``archive create`` exits 0 and even prints
``spec-kitty archive reclaim <slug>`` as the next step; ``reclaim`` then refuses
``RECLAIM_NOT_ARCHIVED`` and tells the operator to run ``archive create`` again.
The record is unusable and nothing says so.

This drives the real CLI: a ``coord`` Mission whose only WP is canceled is
archived, then reclaimed. The oracle is the contract between the two commands:
the record ``archive create`` writes carries the Mission's own ``mission_id``,
and ``reclaim`` does not answer that a just-archived Mission is not archived.
Whatever ``reclaim`` decides next (landing, coordination tip) is out of scope.

The fix reads the identity from the Mission's PRIMARY-partition ``meta.json``, through the
placement seam ``archive reclaim`` uses, and refuses (``MISSION_ID_UNRECORDED``) rather than
record any other key. The red-first reproduction carried ``p0_repro(issue=7734)``
(ADR 2026-07-17-1); the fix removed the marker, so it now runs per PR as an ordinary guard.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from tests._support.events_stub import StubbedEvents
from tests._support.mission_definition import supply_mission_types
from tests._support.served_rows import serve_mission_created_to_cli

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

RunCli = Callable[..., subprocess.CompletedProcess[str]]


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True)


def _ok(proc: subprocess.CompletedProcess[str], what: str) -> subprocess.CompletedProcess[str]:
    assert proc.returncode == 0, f"setup step failed: {what} (rc={proc.returncode})\nstdout:\n{proc.stdout[-2000:]}\nstderr:\n{proc.stderr[-2000:]}"
    return proc


def _json_document(stdout: str) -> dict[str, object]:
    """The JSON object a ``--json`` command printed (first ``{`` to the end)."""
    payload = json.loads(stdout[stdout.index("{") :])
    assert isinstance(payload, dict)
    return payload


def _archivable_coord_mission(tmp_path: Path, run_cli: RunCli) -> tuple[Path, str, str]:
    """A ``coord`` Mission targeting ``qa-target`` whose only WP is canceled: ``(repo, slug, mission_id)``."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    for key, value in (("user.name", "qa"), ("user.email", "qa@example.com"), ("commit.gpgsign", "false")):
        _git(repo, "config", key, value)
    _ok(run_cli(repo, "init", "--ai", "claude", "--non-interactive"), "init")
    supply_mission_types(repo)
    (repo / "README.md").write_text("x\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "init")
    # An unprotected target, so planning commits need no protected-branch override.
    _git(repo, "checkout", "-q", "-b", "qa-target")

    created = _ok(
        run_cli(
            repo,
            "agent",
            "mission",
            "create",
            "arch",
            "--mission-type",
            "software-dev",
            "--topology",
            "coord",
            "--target-branch",
            "qa-target",
            "--branch-strategy",
            "already-confirmed",
            "--friendly-name",
            "Arch",
            "--purpose-tldr",
            "t",
            "--purpose-context",
            "P0 #7734 reproduction.",
            "--json",
        ),
        "mission create",
    )
    slug = str(_json_document(created.stdout)["mission_slug"])
    feature_dir = repo / "kitty-specs" / slug
    mission_id = json.loads((feature_dir / "meta.json").read_text(encoding="utf-8"))["mission_id"]
    assert isinstance(mission_id, str) and len(mission_id) == 26, f"fixture: meta.json carries a ULID mission_id, got {mission_id!r}"

    (feature_dir / "spec.md").write_text("# Spec\n\n## Requirements\n\n- **FR-001**: x.\n", encoding="utf-8")
    (feature_dir / "plan.md").write_text("# Plan\n\nx\n", encoding="utf-8")
    (feature_dir / "tasks.md").write_text(
        "# Tasks\n\n## Work Package WP01: one\n\n**Dependencies**: None\n\nRequirement refs: FR-001\n\n- [ ] T001 do\n",
        encoding="utf-8",
    )
    (feature_dir / "tasks").mkdir(exist_ok=True)
    (feature_dir / "tasks" / "WP01-one.md").write_text(
        "---\nwork_package_id: WP01\ntitle: one\ndependencies: []\nrequirement_refs: [FR-001]\n"
        "authoritative_surface: src/one/\nowned_files:\n  - src/one/**\nsubtasks:\n  - T001\n---\n# WP01\n\n- [ ] T001 do\n",
        encoding="utf-8",
    )
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "planning")
    _ok(run_cli(repo, "agent", "mission", "finalize-tasks", "--mission", slug, "--json"), "finalize-tasks")
    _ok(run_cli(repo, "agent", "tasks", "move-task", "WP01", "--to", "canceled", "--mission", slug, "--agent", "claude", "--note", "not needed"), "cancel WP01")
    return repo, slug, mission_id


def test_archive_create_records_the_id_reclaim_looks_up(tmp_path: Path, run_cli: RunCli) -> None:
    repo, slug, mission_id = _archivable_coord_mission(tmp_path, run_cli)

    archived = _ok(run_cli(repo, "archive", "create", slug, "--by", "qa", "--reason", "abandoned", "--json"), "archive create")
    record = _json_document(archived.stdout)["record"]
    assert isinstance(record, dict)

    reclaim = run_cli(repo, "archive", "reclaim", slug, "--json")
    reclaim_output = reclaim.stdout + reclaim.stderr

    assert record.get("mission_id") == mission_id and "RECLAIM_NOT_ARCHIVED" not in reclaim_output, (
        f"P0 #7734: archive create exited 0 and recorded mission_id {record.get('mission_id')!r} for Mission {slug!r}, "
        f"whose meta.json mission_id is {mission_id!r}; archive reclaim then answered:\n{reclaim_output[-800:]}\n"
        "The archive record must carry the identifier reclaim looks up, so a just-archived Mission is found."
    )


def test_archive_create_without_meta_in_the_root_checkout_names_where_it_is(tmp_path: Path, run_cli: RunCli, stubbed_events: StubbedEvents) -> None:
    """Review of #8440: with the root checkout on another branch, ``meta.json`` is absent, not id-less.

    The refusal must not send the operator to ``migrate backfill-identity`` (which changes
    nothing here); it carries the placement guard's diagnosis, which names where the Mission is
    recorded. Nothing is appended to the registry.
    """
    repo, slug, _mission_id = _archivable_coord_mission(tmp_path, run_cli)
    serve_mission_created_to_cli(stubbed_events.read, json.loads((repo / "kitty-specs" / slug / "meta.json").read_text(encoding="utf-8")))
    _git(repo, "checkout", "-q", "main")
    assert not (repo / "kitty-specs" / slug / "meta.json").exists(), "fixture: the root checkout no longer holds meta.json"

    refused = run_cli(repo, "archive", "create", slug, "--by", "qa", "--reason", "abandoned", "--json")
    text = " ".join((refused.stdout + refused.stderr).split())

    assert refused.returncode != 0, text
    assert "MISSION_ID_UNRECORDED" not in text and "backfill-identity" not in text, text
    assert "qa-target" in text, f"the refusal names the branch that holds the Mission's meta.json:\n{text}"
    assert not (repo / ".kittify" / "archive" / "archived-missions.jsonl").exists()
