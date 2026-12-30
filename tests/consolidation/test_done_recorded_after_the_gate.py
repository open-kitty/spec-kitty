"""``consolidate`` records ``done`` only for a landing its reconciliation gate passed.

A recorded move commits nothing and is never rolled back, so a ``done`` written before the gate would outlive
a landing the gate undid. And a landing whose ``done`` could not be recorded stays: ``--resume`` records it.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import typer

from specify_cli.consolidation import executor, phase_bookkeeping
from specify_cli.consolidation.reconciliation import Divergence, MergeOutcomeVerifier, VerifyResult
from tests._support.status_seed import recorded_facts, status_rows
from tests.terminus.conftest import CoordMission, _git
from tests.terminus.foreign_commit_injection import branch_tip
from tests.terminus.mixed_lane_support import transition
from tests.terminus.post_approval_support import WP01_PATH, build_post_approval_mission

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


@pytest.mark.parametrize("topology", ["lanes", "coord"])
@pytest.mark.parametrize("withdrawn_to", ["canceled", "planned"])
def test_work_withdrawn_while_consolidate_runs_does_not_land(topology: Any, withdrawn_to: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The claim is read before the first mutation; a cancellation or a rejection after it still stops the landing."""
    mission = build_post_approval_mission(tmp_path, topology)
    before = branch_tip(mission.repo, mission.target_branch)
    verify = MergeOutcomeVerifier.verify

    def withdraw_then_verify(self: MergeOutcomeVerifier, target_ref: str, claim: Any) -> VerifyResult:
        transition(mission, "WP02", withdrawn_to, actor="operator", force=True, reason="withdrawn while consolidate ran")
        return verify(self, target_ref, claim)

    with monkeypatch.context() as patch:
        patch.setattr(MergeOutcomeVerifier, "verify", withdraw_then_verify)
        with pytest.raises(typer.Exit) as excinfo:
            _consolidate(mission, patch)

    assert excinfo.value.exit_code == 1
    assert branch_tip(mission.repo, mission.target_branch) == before, "the withdrawn work is rolled back"
    assert _done(mission) == []


def _commit_ledger(mission: CoordMission, *also: str) -> None:
    """Commit the ledger as it stands now under ``kitty-events/``; a test's services store it outside the repository."""
    ledger = mission.repo / "kitty-events" / mission.mission_id / "status.events.jsonl"
    ledger.parent.mkdir(parents=True, exist_ok=True)
    ledger.write_text("".join(json.dumps(row) + "\n" for row in status_rows(mission.feature_dir)), encoding="utf-8")
    _git(mission.repo, "add", "kitty-events", *also)
    _git(mission.repo, "commit", "-qm", "the Mission's ledger")


def _landed_without_its_push(mission: CoordMission, monkeypatch: pytest.MonkeyPatch) -> str:
    """Consolidate up to a failure right after ``done`` was recorded, as a rejected push is; the ledger folder is in git."""
    _commit_ledger(mission)

    def rejected(_run: Any) -> None:
        raise typer.Exit(1)

    with monkeypatch.context() as patch:
        patch.setattr(executor, "_phase_push", rejected)
        with pytest.raises(typer.Exit):
            _consolidate(mission, patch)
    assert sorted(_done(mission)) == ["WP01", "WP02"]
    return branch_tip(mission.repo, mission.target_branch)


@pytest.mark.parametrize("topology", ["lanes", "coord"])
def test_resume_finishes_a_verified_landing_after_its_ledger_and_unrelated_work_are_committed(
    topology: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Recording ``done`` changes the committed ledger, so the target moves before every such resume."""
    mission = build_post_approval_mission(tmp_path, topology)
    landed = _landed_without_its_push(mission, monkeypatch)
    (mission.repo / "unrelated.md").write_text("other work\n", encoding="utf-8")
    _commit_ledger(mission, "unrelated.md")

    _consolidate(mission, monkeypatch)

    assert _git(mission.repo, "merge-base", "--is-ancestor", landed, mission.target_branch).returncode == 0
    assert (mission.repo / WP01_PATH).is_file() and (mission.repo / "unrelated.md").is_file()
    assert not (mission.repo / ".worktrees").exists() or not any((mission.repo / ".worktrees").glob("*-lane-*")), "the cleanup finished"


def test_a_landing_reverted_after_its_gate_is_not_taken_as_verified(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from specify_cli.consolidation.run_state import landing_verified_for_resume
    from specify_cli.consolidation.state import load_state

    mission = build_post_approval_mission(tmp_path, "lanes")
    _landed_without_its_push(mission, monkeypatch)
    _commit_ledger(mission)
    state = load_state(mission.repo, mission.mission_id)
    assert state is not None and landing_verified_for_resume(mission.repo, state), "control: the ledger alone leaves the landing verified"
    _git(mission.repo, "rm", "-q", WP01_PATH)
    _git(mission.repo, "commit", "-qm", "take WP01 back out")

    assert not landing_verified_for_resume(mission.repo, state)
