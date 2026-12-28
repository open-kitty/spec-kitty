"""The default ledger fails loudly in a CLI child process (WP15; S1b-α's watch-point).

A test that spawns the CLI and writes a ledger without requesting ``stubbed_events`` reaches the dead
address the root conftest sets: the child refuses ``EVENTS_SERVICE_ADDRESS_UNREACHABLE`` by name. It
never launches the real services and never passes silently.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from tests._support.default_ledger import DEAD_EVENTS_URL
from tests._support.mission_definition import record_mission_type

pytestmark = [pytest.mark.git_repo]

_SRC = Path(__file__).resolve().parents[2] / "src"
_MISSION_ID = "01J6XW9KQT7M0YB3N4R5CQZ2EX"
_SLUG = "demo-mission-01J6XW9K"


def _merged_mission(root: Path) -> None:
    subprocess.run(["git", "init", "-q", "-b", "main", str(root)], check=True)
    (root / ".kittify").mkdir()
    mission_dir = root / "kitty-specs" / _SLUG
    mission_dir.mkdir(parents=True)
    meta = {"mission_id": _MISSION_ID, "mission_slug": _SLUG, "slug": _SLUG, "mission_type": "software-dev", "merged_at": "2026-12-27T10:00:00+00:00"}
    (mission_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    record_mission_type(mission_dir)


def test_a_cli_child_write_on_the_default_ledger_refuses_by_name(tmp_path: Path) -> None:
    assert os.environ["SPEC_KITTY_EVENTS_WRITE_URL"] == DEAD_EVENTS_URL
    _merged_mission(tmp_path)

    result = subprocess.run(
        [sys.executable, "-m", "specify_cli", "mission", "reopen", _SLUG, "--reason", "follow-up fix", "--json"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": str(_SRC)},
        timeout=120,
    )

    assert result.returncode == 1, result.stdout + result.stderr
    assert "EVENTS_SERVICE_ADDRESS_UNREACHABLE" in result.stdout + result.stderr
    assert "merged_at" in (tmp_path / "kitty-specs" / _SLUG / "meta.json").read_text(encoding="utf-8"), "nothing was cleared"
