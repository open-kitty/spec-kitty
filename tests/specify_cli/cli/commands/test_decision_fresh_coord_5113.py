"""#5113: ``decision`` verbs work on a coordination Mission whose worktree was never created.

Before the rows moved to the Events services, ``decision open`` on a real fresh ``COORD`` Mission (branch created by
``create_mission_core``, worktree never materialized) crashed and left a half-recorded decision, and the fix was to
materialize the worktree first. The rows are now sent to the Mission's ledger and the index is a PRIMARY-partition
file, so no verb needs that worktree and none creates it.

This module reuses the real ``create_mission_core`` fixture helpers from
``tests/integration/test_placement_partition_golden_path.py``.
"""

from __future__ import annotations

import contextlib
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from mission_runtime import MissionTopology
from specify_cli.cli.commands.agent import app as agent_app
from specify_cli.coordination.workspace import CoordinationWorkspace
from tests.integration.test_placement_partition_golden_path import (
    _create_mission,
    _init_git_repo,
)

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

runner = CliRunner()

_SLUG_BASE = "decision-fresh-coord-5113"


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True)


def _fresh_coord_mission(tmp_path: Path):  # -> tuple[Path, MissionCreationResult]
    """Real fresh ``COORD`` topology mission: branch present, worktree absent."""
    _init_git_repo(tmp_path)
    result = _create_mission(tmp_path, _SLUG_BASE, MissionTopology.COORD)
    # #5440: create now seeds the coordination worktree; remove it (keeping the
    # branch) so every arm below starts from the absent-worktree state it guards.
    coord_worktree = CoordinationWorkspace.worktree_path(tmp_path, result.mission_slug, str(result.meta["mid8"]))
    _git(tmp_path, "worktree", "remove", "--force", str(coord_worktree))
    assert not coord_worktree.exists()
    return tmp_path, result


def _invoke(args: list[str], cwd: Path):
    with contextlib.chdir(cwd):
        return runner.invoke(agent_app, args, catch_exceptions=True)


def _assert_no_raw_traceback(result) -> None:
    exc = result.exception
    assert exc is None or isinstance(exc, SystemExit), f"uncaught resolver traceback (the #5113 symptom): {exc!r}"


def _parse_json_lines(output: str) -> list[dict]:  # type: ignore[type-arg]
    return [json.loads(line) for line in output.splitlines() if line.strip()]


def _open_args(slug: str, *, dry_run: bool = False) -> list[str]:
    args = [
        "decision",
        "open",
        "--mission",
        slug,
        "--flow",
        "plan",
        "--input-key",
        "approach",
        "--question",
        "Which approach?",
        "--options",
        '["a","b"]',
        "--step-id",
        "step-1",
        "--json",
    ]
    if dry_run:
        args.append("--dry-run")
    return args


def _resolve_args(slug: str, decision_id: str) -> list[str]:
    return [
        "decision",
        "resolve",
        decision_id,
        "--mission",
        slug,
        "--final-answer",
        "a",
        "--json",
    ]


def _defer_args(slug: str, decision_id: str) -> list[str]:
    return [
        "decision",
        "defer",
        decision_id,
        "--mission",
        slug,
        "--rationale",
        "not yet decidable",
        "--json",
    ]


def _cancel_args(slug: str, decision_id: str) -> list[str]:
    return [
        "decision",
        "cancel",
        decision_id,
        "--mission",
        slug,
        "--rationale",
        "no longer relevant",
        "--json",
    ]


def _list_args(slug: str) -> list[str]:
    return ["decision", "list", "--mission", slug, "--json"]


def _verify_args(slug: str) -> list[str]:
    return ["decision", "verify", "--mission", slug, "--json"]


def _snapshot_mission_dir(repo: Path, slug: str) -> tuple[dict[str, bytes], list[str]]:
    """Byte-for-byte snapshot of every file under ``kitty-specs/<slug>/``."""
    mission_root = repo / "kitty-specs" / slug
    if not mission_root.exists():
        return {}, []
    files = sorted(str(p.relative_to(mission_root)) for p in mission_root.rglob("*") if p.is_file())
    contents = {f: (mission_root / f).read_bytes() for f in files}
    return contents, files


def _rev_parse(repo: Path, ref: str) -> str | None:
    result = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "--verify", "--quiet", ref],
        capture_output=True,
        text=True,
        check=False,
    )
    return result.stdout.strip() if result.returncode == 0 else None


def _worktree_list(repo: Path) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), "worktree", "list", "--porcelain"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout


def _plant_worktrees_file_obstacle(repo: Path) -> None:
    """Make ``.worktrees`` a regular file so ``mkdir(parents=True)`` raises
    ``FileExistsError`` — a REAL obstacle, not a mock (per Test Strategy)."""
    worktrees_path = repo / ".worktrees"
    if worktrees_path.is_dir():
        shutil.rmtree(worktrees_path)
    worktrees_path.write_text("obstacle", encoding="utf-8")


# ---------------------------------------------------------------------------
# 1. open and resolve need no coordination worktree
# ---------------------------------------------------------------------------


def test_open_and_resolve_record_without_a_coordination_worktree(tmp_path: Path) -> None:
    repo, result = _fresh_coord_mission(tmp_path)
    slug = result.mission_slug
    coord_worktree = CoordinationWorkspace.worktree_path(repo, slug, str(result.meta["mid8"]))

    opened = _invoke(_open_args(slug), cwd=repo)
    _assert_no_raw_traceback(opened)
    assert opened.exit_code == 0, f"open failed: {opened.output!r}"
    decision_id = _parse_json_lines(opened.output)[-1]["decision_id"]

    resolved = _invoke(_resolve_args(slug, decision_id), cwd=repo)
    _assert_no_raw_traceback(resolved)
    assert resolved.exit_code == 0, f"resolve failed: {resolved.output!r}"

    assert not coord_worktree.exists()
    listed = _parse_json_lines(_invoke(_list_args(slug), cwd=repo).output)[-1]["decisions"]
    assert {d["decision_id"]: d["status"] for d in listed} == {decision_id: "resolved"}


# ---------------------------------------------------------------------------
# 2. list / verify never materialize (D2 read-path guard)
# ---------------------------------------------------------------------------


def test_list_and_verify_never_materialize(tmp_path: Path) -> None:
    repo, result = _fresh_coord_mission(tmp_path)
    slug = result.mission_slug
    mid8 = str(result.meta["mid8"])
    coord_worktree = CoordinationWorkspace.worktree_path(repo, slug, mid8)
    assert not coord_worktree.exists()

    list_res = _invoke(_list_args(slug), cwd=repo)
    verify_res = _invoke(_verify_args(slug), cwd=repo)

    assert list_res.exit_code == 0, list_res.output
    assert verify_res.exit_code == 0, verify_res.output
    assert not coord_worktree.exists()


# ---------------------------------------------------------------------------
# 3. dry-run never materializes
# ---------------------------------------------------------------------------


def test_dry_run_never_materializes(tmp_path: Path) -> None:
    repo, result = _fresh_coord_mission(tmp_path)
    slug = result.mission_slug
    mid8 = str(result.meta["mid8"])
    coord_worktree = CoordinationWorkspace.worktree_path(repo, slug, mid8)
    assert not coord_worktree.exists()

    res = _invoke(_open_args(slug, dry_run=True), cwd=repo)

    assert res.exit_code == 0, res.output
    assert not coord_worktree.exists()
