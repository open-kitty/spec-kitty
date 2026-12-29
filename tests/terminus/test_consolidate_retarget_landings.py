"""``consolidate --retarget`` shapes that are admitted and land (#7692, WP04 T020).

A protected recorded target (D2), a restated target (FR-012), a new target with its own commits,
and an attestation that follows the retarget (contract § Attestations). Scenario and fixtures:
``test_consolidate_retarget.py``.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from tests.terminus.conftest import _git as git
from tests.terminus.conftest import blob_present_at
from tests.terminus.lanes_fixture import build_lanes_mission
from tests.terminus.retarget_support import (
    CODE_FILE,
    NEW,
    OLD,
    RETARGET,
    assert_landed_on_new_target,
    log_subjects,
    meta_at,
    tip,
)
from tests.terminus.rollback_harness import flat
from tests.terminus.test_target_override_recorded_target_unwritable import _check_out_override, _consolidate, _lanes

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]


def test_a_retarget_away_from_a_protected_recorded_target_is_admitted(tmp_path: Path) -> None:
    """D2 / plan flag 1 (operator: no objection): a protected ``main`` does not stop a retarget to an unprotected ``develop``.

    The ``done`` bookkeeping goes to the NEW target, so the #5385 probe is re-pointed there and
    admits the run. This pins the consequence the operator was told about.
    """
    mission = build_lanes_mission(tmp_path, wps=("WP01", "WP02"), target_branch=OLD, mid8="01M7692D")
    _check_out_override(mission)
    pre_new, pre_old = tip(mission, NEW), tip(mission, OLD)

    result = _consolidate(mission, *RETARGET)

    assert_landed_on_new_target(mission, result, pre_new)
    assert tip(mission, OLD) == pre_old


def test_restating_the_recorded_target_is_not_a_retarget(tmp_path: Path) -> None:
    """FR-012: ``--target main --retarget`` runs like a plain run: it lands on ``main`` with no retarget commit."""
    mission = _lanes(tmp_path, "01M7692Q")
    pre_old = tip(mission, OLD)

    result = _consolidate(mission, "--target", OLD, "--retarget")

    output = flat(result)
    assert result.returncode == 0, output
    assert blob_present_at(mission.repo, OLD, CODE_FILE), output
    landed = log_subjects(mission, f"{pre_old}..{OLD}")
    assert landed and not any("retarget" in subject for subject in landed), landed
    assert "retarget_history" not in meta_at(mission, OLD)


def test_a_new_target_with_its_own_commits_keeps_them(tmp_path: Path) -> None:
    mission = _lanes(tmp_path, "01M7692G")
    _check_out_override(mission)
    (mission.repo / "docs").mkdir(exist_ok=True)
    (mission.repo / "docs" / "x.md").write_text("develop's own work\n", encoding="utf-8")
    git(mission.repo, "add", "docs/x.md")
    git(mission.repo, "commit", "-qm", "docs: develop's own commit")
    own = tip(mission, NEW)

    result = _consolidate(mission, *RETARGET)

    assert_landed_on_new_target(mission, result, own)
    assert subprocess.run(["git", "merge-base", "--is-ancestor", own, NEW], cwd=mission.repo, check=False).returncode == 0
    assert blob_present_at(mission.repo, NEW, "docs/x.md")
