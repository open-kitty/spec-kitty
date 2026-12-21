"""FR-015: dispatch and the Op trail work without the governance engine.

``spec-kitty dispatch`` then ``spec-kitty profile-invocation complete`` run as
real CLI processes in which the deleted governance package (``charter``) cannot
be imported: an import hook refuses it and logs every attempt. A ``--profile``
the caller states is recorded as stated, marked ``profile_verified: false``, and
no governance is loaded for the Op.

Evidence on the base revision (37ebc756): run this file with ``PYTHONPATH``
pointing at that revision's ``src``; the CLI does not start once ``charter`` is
refused (``dispatch`` resolves the profile and loads governance through it), so
no Op record is written. The run is recorded in the WP03 history.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = [pytest.mark.integration]

#: Launches the CLI with ``charter`` unimportable; each attempt is appended to
#: the file named by ``FR015_BLOCK_LOG`` so the test can tell "never asked for"
#: from "asked for and refused".
_BLOCKED_LAUNCHER = """
import os, sys
from importlib.abc import MetaPathFinder

class _RefuseGovernancePackage(MetaPathFinder):
    def find_spec(self, name, path=None, target=None):
        if name == "charter" or name.startswith("charter."):
            with open(os.environ["FR015_BLOCK_LOG"], "a", encoding="utf-8") as log:
                log.write(name + "\\n")
            raise ModuleNotFoundError(f"No module named {name!r} (blocked by the FR-015 test)")
        return None

sys.meta_path.insert(0, _RefuseGovernancePackage())
sys.argv = ["spec-kitty", *sys.argv[1:]]
from specify_cli import main
main()
"""


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True)


@pytest.fixture
def project(tmp_path: Path) -> Path:
    repo = tmp_path / "project"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "init")
    (repo / ".kittify").mkdir()
    return repo


def _run_blocked(repo: Path, block_log: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "FR015_BLOCK_LOG": str(block_log), "SPEC_KITTY_NON_INTERACTIVE": "1"}
    return subprocess.run(
        [sys.executable, "-c", _BLOCKED_LAUNCHER, *args],
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )


def _record_events(repo: Path, invocation_id: str) -> list[dict[str, object]]:
    path = repo / "kitty-ops" / f"{invocation_id}.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _dispatch_and_complete(repo: Path, block_log: Path, *dispatch_args: str) -> list[dict[str, object]]:
    opened = _run_blocked(repo, block_log, "dispatch", "tidy the release notes", "--json", *dispatch_args)
    assert opened.returncode == 0, opened.stderr + opened.stdout
    payload = json.loads(opened.stdout)
    assert payload["status"] == "open"
    assert payload["governance_context_available"] is False

    closed = _run_blocked(repo, block_log, "profile-invocation", "complete", "--invocation-id", payload["invocation_id"], "--outcome", "done")
    assert closed.returncode == 0, closed.stderr + closed.stdout
    return _record_events(repo, payload["invocation_id"])


def test_stated_profile_is_recorded_unverified_without_the_engine(project: Path, tmp_path: Path) -> None:
    block_log = tmp_path / "blocked-imports.log"

    events = _dispatch_and_complete(project, block_log, "--profile", "python-pedro")

    started, completed = events[0], events[-1]
    assert started["event"] == "started"
    assert started["profile_id"] == "python-pedro"
    assert started["profile_verified"] is False
    assert started["governance_context_available"] is False
    assert "governance_context_hash" not in started  # no governance text was loaded, so none is fingerprinted
    assert completed == {**completed, "event": "completed", "outcome": "done", "closed_by": "agent"}
    # The hook was live, and nothing on either path asked for the governance package.
    assert not block_log.exists() or block_log.read_text(encoding="utf-8") == ""


def test_no_profile_stated_records_none_and_claims_no_verification(project: Path, tmp_path: Path) -> None:
    """Control: without --profile nothing is resolved in its place (no routing)."""
    block_log = tmp_path / "blocked-imports.log"

    events = _dispatch_and_complete(project, block_log)

    started = events[0]
    assert "profile_id" not in started
    assert "profile_verified" not in started
    assert started["action"] == "dispatch"


def test_the_import_hook_refuses_the_governance_package(project: Path, tmp_path: Path) -> None:
    """Non-vacuity: the launcher really makes ``charter`` unimportable."""
    block_log = tmp_path / "blocked-imports.log"
    probe = subprocess.run(
        [sys.executable, "-c", _BLOCKED_LAUNCHER.replace("from specify_cli import main\nmain()", "import charter")],
        cwd=project,
        env={**os.environ, "FR015_BLOCK_LOG": str(block_log)},
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert probe.returncode != 0
    assert "blocked by the FR-015 test" in probe.stderr
    assert block_log.read_text(encoding="utf-8").splitlines() == ["charter"]
