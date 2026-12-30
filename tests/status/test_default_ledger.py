"""The default ledger in a CLI child process (WP15; S1b-α's watch-point).

A test that spawns the CLI without requesting a ledger of its own reaches the worker's recording stub: a write to a
Mission nobody created is refused ``MISSION_LEDGER_NOT_FOUND`` by name, one to a Mission with a ledger is acknowledged,
and the real services are never launched.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from tests._support.mission_definition import record_mission_type
from tests._support.served_rows import state_created_ledger

pytestmark = [pytest.mark.git_repo]

_SRC = Path(__file__).resolve().parents[2] / "src"
_SLUG = "demo-mission-01J6XW9K"


def _merged_mission(root: Path, mission_id: str) -> None:
    subprocess.run(["git", "init", "-q", "-b", "main", str(root)], check=True)
    (root / ".kittify").mkdir()
    mission_dir = root / "kitty-specs" / _SLUG
    mission_dir.mkdir(parents=True)
    meta = {"mission_id": mission_id, "mission_slug": _SLUG, "slug": _SLUG, "mission_type": "software-dev", "merged_at": "2026-12-27T10:00:00+00:00"}
    (mission_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    record_mission_type(mission_dir)


def _reopen(root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "specify_cli", "mission", "reopen", _SLUG, "--reason", "follow-up fix", "--json"],
        cwd=root,
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": str(_SRC)},
        timeout=120,
    )


def _still_merged(root: Path) -> bool:
    return "merged_at" in (root / "kitty-specs" / _SLUG / "meta.json").read_text(encoding="utf-8")


def test_a_cli_child_write_to_a_mission_nobody_created_refuses_by_name(tmp_path: Path) -> None:
    _merged_mission(tmp_path, "01J6XW9KQT7M0YB3N4R5CQZ2EY")

    result = _reopen(tmp_path)

    assert result.returncode == 1, result.stdout + result.stderr
    assert "MISSION_LEDGER_NOT_FOUND" in result.stdout + result.stderr
    assert _still_merged(tmp_path), "nothing was cleared"
    assert not (tmp_path / ".git" / "spec-kitty-ledgers").exists(), "the real services were launched"


def test_a_ledger_stated_in_process_is_there_for_a_cli_child(tmp_path: Path) -> None:
    _merged_mission(tmp_path, "01J6XW9KQT7M0YB3N4R5CQZ2EZ")
    state_created_ledger("01J6XW9KQT7M0YB3N4R5CQZ2EZ")

    result = _reopen(tmp_path)

    assert result.returncode == 0, result.stdout + result.stderr
    assert not _still_merged(tmp_path)
    assert not (tmp_path / ".git" / "spec-kitty-ledgers").exists(), "the real services were launched"
