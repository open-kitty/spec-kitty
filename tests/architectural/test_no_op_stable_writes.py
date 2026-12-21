"""Architectural ratchet — no-op-stable writes (umbrella #1914).

The #1914 ask: *"a 'run twice on an unchanged tree → git status clean'
architectural ratchet covering these surfaces."*

A *no-op-stable* surface is a governed/gate/tooling operation that re-renders a
tracked file on every run but MUST NOT dirty the working tree when nothing
substantive changed. Phase 1 (umbrella #1914) extracted a shared comparison
core (:func:`kernel.atomic.substantively_equal`) and added this ratchet so a
regression that reintroduces an unconditional write fails CI.

Each surface is exercised inside a real git repo:

    1. run the op once  → commit the result (clean baseline),
    2. run the op again on the unchanged inputs,
    3. assert ``git status --porcelain`` is empty.

Step 3 catches a second run that writes different bytes (volatile fields,
reordering). It does not catch a byte-identical rewrite: git re-hashes a file
whose stat changed and reports it clean. Checked 21 December 2026 by forcing
the status.json write unconditionally: the ratchet stayed green, so it guards
content churn, not the skip-write itself.

The covered surface is status.json materialize (#524 byte-equal skip). The
charter-synthesis surface (#1912) left with the charter package in 4.0.0
(mission core-consumes-only-01MA3P9W); its retirement is recorded in
tests/architectural/data/removed_tests.json.

**Not yet covered (left for later phases, NOT flaked here):**

* upgrade ``.kittify/metadata.yaml`` (#1872 dirty-flag) — needs a full upgrade
  runner harness; deterministic-in-CI setup is non-trivial.
* identity ``.kittify/config.yaml`` (#1916 complete?-guard / move-the-write) —
  blocked on #1916 (accept-gate risk; explicitly out of Phase-1 scope).

Add a surface here when (and only when) it can be driven deterministically in
CI — do not include a surface that would flake.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

pytestmark = [pytest.mark.architectural, pytest.mark.git_repo]

def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def _init_repo(repo: Path) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "ratchet@test.local")
    _git(repo, "config", "user.name", "ratchet")
    _git(repo, "config", "commit.gpgsign", "false")


def _commit_all(repo: Path, message: str) -> None:
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message)


def _porcelain(repo: Path) -> str:
    return _git(repo, "status", "--porcelain")


# ---------------------------------------------------------------------------
# Surface D — status.json materialize. Guard: #524 byte-equal skip-write.
# ---------------------------------------------------------------------------


def _materialize_status(feature_dir: Path) -> None:
    """Append one deterministic event and materialize status.json.

    The event timestamp is fixed, so the reduced snapshot is byte-stable across
    runs — a second materialize on the same event log must skip the write.
    """
    from specify_cli.status.models import Lane, StatusEvent
    from specify_cli.status.reducer import materialize
    from specify_cli.status.store import read_events
    from tests._support.status_seed import seed_status_event

    feature_dir.mkdir(parents=True, exist_ok=True)
    meta_path = feature_dir / "meta.json"
    if not meta_path.exists():
        meta_path.write_text(
            json.dumps(
                {
                    "created_at": "2026-04-01T10:00:00+00:00",
                    "friendly_name": feature_dir.name,
                    "mission_id": "01ARZ3NDEKTSV4RRFFQ69G5FAV",
                    "mission_number": 34,
                    "mission_slug": feature_dir.name,
                    "mission_type": "software-dev",
                    "slug": feature_dir.name,
                    "target_branch": "main",
                },
                indent=2,
                ensure_ascii=False,
                sort_keys=True,
            )
            + "\n",
            encoding="utf-8",
        )
    # Append the event only once (the event log is the genuine input; surface K
    # is append-only and out of the no-op class). Re-materializing the SAME log
    # is the no-op we ratchet.
    if not read_events(feature_dir):
        seed_status_event(
            feature_dir,
            StatusEvent(
                event_id="01TESTNOOPSTABLE0000000001",
                mission_slug=feature_dir.name,
                wp_id="WP01",
                from_lane=Lane("planned"),
                to_lane=Lane("in_progress"),
                at="2026-04-21T12:00:00+00:00",
                actor="ratchet",
                force=False,
                execution_mode="worktree",
                mission_id="01ARZ3NDEKTSV4RRFFQ69G5FAV",
            ),
        )
    materialize(feature_dir)


def test_status_json_materialize_is_no_op_stable(tmp_path: Path) -> None:
    """Re-materializing the same event log → status.json is not rewritten.

    Covers surface D (#524). The reduced snapshot carries no volatile fields, so
    a byte-equal skip keeps the tracked status.json untouched on the second run.
    """
    repo = tmp_path / "repo"
    _init_repo(repo)
    feature_dir = repo / "kitty-specs" / "034-no-op-stable"

    _materialize_status(feature_dir)
    _commit_all(repo, "baseline status materialize")
    assert _porcelain(repo) == "", "baseline commit left the tree dirty"

    # Second materialize on the unchanged event log — must skip the write.
    _materialize_status(feature_dir)

    dirty = _porcelain(repo)
    assert dirty == "", (
        "status.json re-materialize dirtied the tree (#524/#1914): "
        f"{dirty.splitlines()!r}. A byte-identical snapshot must skip the write."
    )
