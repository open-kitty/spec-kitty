"""The reconciliation gate's bookkeeping definition is anchored at the repository root (#5723).

Bookkeeping paths are exempt from the gate's content checks and from the approval-stamp bound,
so the definition decides what may land without review. It covers the Mission's own
repository-root ``kitty-specs/<slug>/`` directory and the ``.kittify/`` files spec-kitty itself
writes and no work package authors (a target-owned state surface, the tracked migration ledger
an upgrade commit carries, and what ``coordination.coherence.is_self_bookkeeping_churn`` names).
A look-alike source path, an operator-authored ``.kittify/`` file, and a file force-added under the
coordination worktree's nested checkout path are content. The end-to-end
outcome is pinned by ``tests/terminus/test_p0_repro_5723_bookkeeping_exemption.py``.
"""

from __future__ import annotations

import pytest

from specify_cli.consolidation.reconciliation_kernel import is_mission_bookkeeping_path

pytestmark = [pytest.mark.unit, pytest.mark.fast]

_SLUG = "demo-mission-01MAEPVP"
_COORD_PREFIX = f".worktrees/{_SLUG}-coord/kitty-specs/{_SLUG}"


@pytest.mark.parametrize(
    "path",
    [
        f"kitty-specs/{_SLUG}/status.events.jsonl",
        f"kitty-specs/{_SLUG}/meta.json",
        f"kitty-specs/{_SLUG}/tasks/WP01-work.md",
        ".kittify/encoding-provenance/global.jsonl",
        ".kittify/mission-state-audit/manifest.json",
        ".kittify/meta.json",
        ".kittify/metadata.yaml",
        ".kittify/migration-ledger.jsonl",
    ],
)
@pytest.mark.parametrize("planning_prefix", [None, f"kitty-specs/{_SLUG}", _COORD_PREFIX])
def test_the_missions_own_and_the_tools_own_files_are_bookkeeping(path: str, planning_prefix: str | None) -> None:
    assert is_mission_bookkeeping_path(path, _SLUG, planning_prefix)


@pytest.mark.parametrize(
    "path",
    [
        f"src/kitty-specs/{_SLUG}/evil.py",
        f"docs/kitty-specs/{_SLUG}/status.events.jsonl",
        ".kittify/charter/charter.md",
        ".kittify/config.yaml",
        "src/.kittify/encoding-provenance/global.jsonl",
        "kitty-specs/another-mission/status.events.jsonl",
        f"{_COORD_PREFIX}/evil.py",
        ".kittify/runtime/x.json",
    ],
)
@pytest.mark.parametrize("planning_prefix", [None, f"kitty-specs/{_SLUG}", _COORD_PREFIX])
def test_look_alike_and_operator_authored_paths_are_content(path: str, planning_prefix: str | None) -> None:
    assert not is_mission_bookkeeping_path(path, _SLUG, planning_prefix)
