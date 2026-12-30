"""``consolidate`` records ``done`` only for a landing its reconciliation gate passed.

A recorded move commits nothing and is never rolled back, so a ``done`` written before the gate would outlive
a landing the gate undid. And a landing whose ``done`` could not be recorded stays: ``--resume`` records it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import typer

from specify_cli.consolidation import executor, phase_bookkeeping
from specify_cli.consolidation.reconciliation import Divergence, MergeOutcomeVerifier, VerifyResult
from tests._support.status_seed import recorded_facts, status_rows
from tests.terminus.conftest import CoordMission
from tests.terminus.foreign_commit_injection import branch_tip
from tests.terminus.post_approval_support import build_post_approval_mission

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]


def _consolidate(mission: CoordMission, monkeypatch: pytest.MonkeyPatch, **flags: Any) -> None:
    monkeypatch.setenv("HOME", str(mission.home))
    monkeypatch.chdir(mission.repo)
    executor._run_lane_based_consolidation(mission.repo, mission.slug, push=False, delete_branch=None, remove_worktree=None, assume_yes=True, **flags)


def _done(mission: CoordMission) -> list[str]:
    return [str(row["wp_id"]) for row in status_rows(mission.feature_dir) if row.get("to_lane") == "done"]


def test_a_failed_gate_records_no_done(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    mission = build_post_approval_mission(tmp_path, "lanes")
    before = branch_tip(mission.repo, mission.target_branch)
    failed = VerifyResult.failed(Divergence(missing_approved=(("WP01", "a" * 40),)))
    monkeypatch.setattr(MergeOutcomeVerifier, "verify", lambda self, target_ref, claim: failed)

    with pytest.raises(typer.Exit) as excinfo:
        _consolidate(mission, monkeypatch)

    assert excinfo.value.exit_code == 1
    assert branch_tip(mission.repo, mission.target_branch) == before, "the refused landing is rolled back"
    assert _done(mission) == []
    assert recorded_facts(mission.feature_dir, "landing") == [], "content that was rolled back never landed"


def test_resume_records_the_done_a_verified_landing_lacks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    mission = build_post_approval_mission(tmp_path, "lanes")
    before = branch_tip(mission.repo, mission.target_branch)

    def refused(**_kwargs: Any) -> None:
        raise typer.Exit(1)

    with monkeypatch.context() as patch:
        patch.setattr(phase_bookkeeping, "_record_merged_wps_done_for_merge", refused)
        with pytest.raises(typer.Exit):
            _consolidate(mission, patch)
    landed = branch_tip(mission.repo, mission.target_branch)
    assert landed != before and _done(mission) == [], "the verified landing stays, without its done"
    said = " ".join(capsys.readouterr().out.split())
    assert f"stays on {mission.target_branch}" in said and f"spec-kitty consolidate --mission {mission.slug} --resume" in said, said

    _consolidate(mission, monkeypatch)

    assert sorted(_done(mission)) == ["WP01", "WP02"]
    landings = recorded_facts(mission.feature_dir, "landing")
    assert sorted(fact["wp_id"] for fact in landings) == ["WP01", "WP02"]
    assert {fact["content_revision"] for fact in landings} == {landed}, "the landing the gate verified, not the resume's own tip"
