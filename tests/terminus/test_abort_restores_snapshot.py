"""``consolidate --abort`` restores the pre-mutation snapshot before it clears the record.

Contract (FR-005/FR-007/FR-011, SC-005/SC-006, ``contracts/rollback-authority.md``):
``--abort`` restores every snapshotted branch through the single CAS rollback
authority FIRST, and clears the record only after a full restore. Without that,
the NEXT fresh run would capture the ADVANCED base as its own "pre-run" state.

Trigger: a hard kill. Every failure the process survives is rolled back in-process (#5385), so
crash residue (advanced target + advanced mission branch + a resumable ``state.json``) exists only
when the process dies after the squash. :func:`tests.terminus.rollback_harness.run_hard_killed`
models exactly that: it runs the REAL CLI in a subprocess that calls ``os._exit(137)`` where the
bookkeeping phase would start -- everything before it (git, the recorded tips) is real.

Cases that a real CLI run cannot produce say so in their docstring:

* the pre-fix record deletes the new keys from a REAL ``state.json`` (models a record
  written by the previous release -- there is no other way to obtain one);
* the FR-011 verified landing reuses ``test_repro_5021``'s real mid-teardown fixture and
  adds the real pre-run tips as ``pre_mutation_refs`` (that fixture predates the snapshot).

Provenance: #5318 (abort), #5338 (abort after a deleted lane branch).

One smoke per behaviour family (#5618 part 2): this file keeps the end-to-end proof
that ``--abort`` restores every snapshotted branch after a hard-killed run. The other
abort cases are pinned at the seam, each proven by a planted break that turns its guard
red: another actor's commit kept (CAS ``live != post``), a moved branch with no recorded
post tip, an operator's carrier-lane fix kept (``_restore_target``), a verified landing
kept, a pre-fix record's notice, a live foreign merge lock
(``test_abort_with_a_snapshot_refuses_while_a_live_foreign_merge_holds_the_lock``), the post-tip carry-forward
across a crashed resume, and a deleted lane branch. Guards:
``tests/consolidation/test_rollback_authority.py``,
``tests/specify_cli/cli/commands/test_consolidate_abort_rollback.py``,
``tests/consolidation/test_executor_rollback_wiring.py``.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from specify_cli.consolidation.state import (
    get_state_path,
)
from tests.terminus.conftest import (
    CoordMission,
    blob_present_at,
    run_terminus,
)
from tests.terminus.lanes_fixture import build_lanes_mission
from tests.terminus.rollback_harness import (
    flat,
    ref_shas,
    restored_pairs,
    run_hard_killed,
)

pytestmark = [pytest.mark.integration, pytest.mark.git_repo, pytest.mark.regression]


def _abort(mission: CoordMission) -> subprocess.CompletedProcess[str]:
    return run_terminus(mission, ["consolidate", "--abort", "--mission", mission.slug])


def _state_path(mission: CoordMission) -> Path:
    return get_state_path(mission.repo, mission.mission_id)


def _crashed_lanes_run(tmp_path: Path, mid8: str) -> tuple[CoordMission, dict[str, str]]:
    """LANES mission whose run is killed right after the squash: refs advanced, nothing rolled back."""
    mission = build_lanes_mission(tmp_path, wps=("WP01", "WP02"), mid8=mid8)
    before = ref_shas(mission)
    result = run_hard_killed(mission, ["consolidate", "--mission", mission.slug, "--yes"])
    output = flat(result)
    assert result.returncode == 137, f"fixture precondition: the run must be killed. output={output}"
    after = ref_shas(mission)
    assert after["target"] != before["target"], "fixture precondition: the squash must have advanced the target before the crash"
    assert after["coord"] != before["coord"], "fixture precondition: the mission branch must have advanced (lane merges + bake)"
    assert _state_path(mission).exists(), "fixture precondition: a crashed run leaves a resumable record"
    return mission, before


def test_abort_restores_every_snapshotted_branch(tmp_path: Path) -> None:
    mission, before = _crashed_lanes_run(tmp_path, "01M5318A")

    result = _abort(mission)
    output = flat(result)
    after = ref_shas(mission)

    assert result.returncode == 0, f"a fully restored abort exits 0. output={output}"
    assert after["target"] == before["target"], f"--abort left the target advanced ({before['target']} -> {after['target']}). output={output}"
    assert after["coord"] == before["coord"], f"--abort left the mission branch advanced. output={output}"
    assert {k: v for k, v in after.items() if k.startswith("lane:")} == {k: v for k, v in before.items() if k.startswith("lane:")}
    assert not blob_present_at(mission.repo, mission.target_branch, "src/pkg/wp01.py"), "the squashed content must be gone from the target"
    assert not _state_path(mission).exists(), "the record is cleared only after the restore"
    assert restored_pairs(output, mission.target_branch), f"the report must name the target restore. output={output}"
    assert restored_pairs(output, mission.coord_branch), f"the report must name the mission-branch restore. output={output}"
