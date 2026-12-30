"""Pre-review gating is decided by the PRIMARY metadata home, independently of status.

The pre-review gate is bound only for a code-producing Mission, which its recorded
definition (``kitty-specs/<mission>/mission-type/``) declares (FR-003, FR-016). That
definition is read from the PRIMARY metadata home the placement seam names; a status
surface (a coordination worktree) carrying another definition never selects the gate.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from mission_runtime import MissionArtifactKind, placement_seam
from runtime.next.mission_definition import FROZEN_DEFINITION_DIRNAME, MissionDefinitionNotFoundError
from specify_cli.cli.commands.agent.tasks_move_task import (
    _MoveTaskState,
    _mt_resolve_active_gate_bindings,
)
from specify_cli.missions._read_path_resolver import coord_feature_dir
from specify_cli.review.gate_bindings import GateCoverage, resolve_gate_bindings_for_transition
from specify_cli.status import Lane
from specify_cli.status.models import StatusEvent
from tests._factories import provision_test_charter
from tests._owned_fixtures import mint_test_fact
from tests._support.mission_definition import record_mission_type
from tests._support.status_seed import seed_status_event, status_rows
from tests.lane_test_utils import write_mission_meta
from tests._support.mission_definition import foundation_lifecycle

pytestmark = [pytest.mark.git_repo]
_MISSION = "pre-review-identity"
_EDGE = "in_progress->for_review"


def _mission(root: Path, *, coord: bool, mission_type: str = "software-dev", mission_id: str | None = None) -> tuple[Path, Path]:
    root.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", "topic"], cwd=root, check=True)
    subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-qm", "base", "--allow-empty"],
        cwd=root,
        check=True,
    )
    primary = root / "kitty-specs" / _MISSION
    primary.mkdir(parents=True)
    meta_path = write_mission_meta(primary, mission_type=mission_type)
    meta = json.loads(meta_path.read_text())
    meta.update(topology="coord" if coord else "single_branch", target_branch="topic")
    if mission_id is not None:  # a second tree is a second Mission with its own ledger
        meta["mission_id"] = mission_id
    status = primary
    if coord:
        meta["coordination_branch"] = "kitty/mission-pre-review-identity"
        status = coord_feature_dir(root, _MISSION, meta["mid8"])
        subprocess.run(
            ["git", "worktree", "add", "-q", "-b", meta["coordination_branch"], str(status.parents[1])],
            cwd=root,
            check=True,
        )
        status.mkdir(parents=True)
    meta_path.write_text(json.dumps(meta), encoding="utf-8")
    seed_status_event(
        primary,
        StatusEvent(
            event_id="test-WP01-in-progress",
            mission_slug=_MISSION,
            wp_id="WP01",
            from_lane=Lane.PLANNED,
            to_lane=Lane.IN_PROGRESS,
            at="2026-01-01T00:00:00+00:00",
            actor="test",
            force=True,
            execution_mode="worktree",
        ),
    )
    provision_test_charter(root)
    record_mission_type(primary, mission_type)
    return primary, status


def _state(root: Path, status: Path) -> _MoveTaskState:
    return _MoveTaskState(
        task_id="WP01",
        to="for_review",
        mission=_MISSION,
        agent="testbot",
        assignee=None,
        shell_pid=None,
        note=None,
        review_feedback_file=None,
        approval_ref=None,
        reviewer=None,
        self_review_fallback=False,
        intended_reviewer=None,
        reviewer_failure_reason=None,
        done_override_reason=None,
        force=False,
        skip_review_artifact_check=False,
        auto_commit=False,
        json_output=True,
        main_repo_root=root,
        repo_root=root,
        mission_slug=_MISSION,
        feature_dir=status,
        mt_feature_dir=status,
        old_lane=Lane.IN_PROGRESS,
        target_lane=Lane.FOR_REVIEW,
        lifecycle=foundation_lifecycle(),
    )


@pytest.mark.parametrize("coord", [True, False], ids=["coord", "flat"])
def test_identity_selects_actual_active_gate_without_moving_status(tmp_path: Path, coord: bool) -> None:
    root = tmp_path / "repo"
    primary, status = _mission(root, coord=coord)
    st = _state(root, status)
    before = status_rows(primary)
    assert not hasattr(st, "mission_type")
    assert placement_seam(root, _MISSION).read_dir(MissionArtifactKind.PRIMARY_METADATA) == primary
    assert placement_seam(root, _MISSION).read_dir(MissionArtifactKind.STATUS_STATE) == status
    assert (status / "meta.json").exists() is (not coord)
    expected = resolve_gate_bindings_for_transition(primary, _EDGE)
    assert expected.coverage is GateCoverage.ACTIVE, expected.reason

    result = _mt_resolve_active_gate_bindings(st)

    assert result == expected, result.reason
    assert [binding.handler for binding in result.active] == ["spec-kitty-pre-review"]
    assert st.feature_dir == st.mt_feature_dir == status
    assert status_rows(primary) == before
    assert (status / "meta.json").exists() is (not coord)


@pytest.mark.parametrize(
    ("primary_type", "decoy_type", "coverage"),
    [("software-dev", "research", GateCoverage.ACTIVE), ("research", "software-dev", GateCoverage.NO_BINDING)],
    ids=["code-primary", "non-code-primary"],
)
def test_coord_decoy_cannot_select_the_definition(tmp_path: Path, primary_type: str, decoy_type: str, coverage: GateCoverage) -> None:
    root = tmp_path / "repo"
    primary, status = _mission(root, coord=True, mission_type=primary_type)
    write_mission_meta(status, mission_type=decoy_type)
    record_mission_type(status, decoy_type)

    result = _mt_resolve_active_gate_bindings(_state(root, status))

    assert result == resolve_gate_bindings_for_transition(primary, _EDGE), result.reason
    assert result.coverage is coverage, result.reason


@pytest.mark.parametrize("primary_state", ["missing-meta", "corrupt-meta"])
def test_invalid_primary_never_uses_valid_coord_decoy(tmp_path: Path, primary_state: str) -> None:
    """The decoy records a code-producing definition; the PRIMARY home records a non-code one.

    Only the PRIMARY home's recorded definition is read: its ``meta.json`` (absent or
    unreadable) is not consulted for gating, and the decoy never selects the gate.
    """
    root = tmp_path / "repo"
    primary, status = _mission(root, coord=True, mission_type="research")
    write_mission_meta(status)
    record_mission_type(status)
    meta_path = primary / "meta.json"
    if primary_state == "missing-meta":
        meta_path.unlink()
    else:
        meta_path.write_text("{broken", encoding="utf-8")

    result = _mt_resolve_active_gate_bindings(_state(root, status))

    assert result.coverage is GateCoverage.NO_BINDING, result.reason
    assert result.active == ()


def test_unrecorded_primary_is_refused_never_gated_by_the_coord_decoy(tmp_path: Path) -> None:
    """The PRIMARY home records no definition; the decoy records a code-producing one.

    The Mission is refused ``MISSION_DEFINITION_NOT_FOUND`` (Operator ruling, round 5):
    the decoy neither selects the gate nor stands in for the missing definition.
    """
    root = tmp_path / "repo"
    primary, status = _mission(root, coord=True, mission_type="research")
    write_mission_meta(status)
    record_mission_type(status)
    shutil.rmtree(primary / FROZEN_DEFINITION_DIRNAME)

    with pytest.raises(MissionDefinitionNotFoundError):
        _mt_resolve_active_gate_bindings(_state(root, status))


@pytest.mark.parametrize("owned_state", ["active", "missing", "corrupt"])
def test_owned_identity_stays_on_selected_root(tmp_path: Path, owned_state: str) -> None:
    root = tmp_path / "primary"
    _mission(root, coord=False, mission_type="research")
    owned_root = tmp_path / "owned"
    primary, status = _mission(owned_root, coord=False, mission_id="01KABCDEFGHJKMNPQRSTVWXYZ0")
    st = _state(root, status)
    st.owned = mint_test_fact(repository_root=root, owned_root=owned_root, mission_dir=primary, mission_slug=_MISSION, write_branch="topic")
    before = status_rows(primary)
    recorded_meta = (primary / "meta.json").read_bytes()
    if owned_state == "missing":
        (primary / "meta.json").unlink()
    elif owned_state == "corrupt":
        (primary / "meta.json").write_text("{broken", encoding="utf-8")

    result = _mt_resolve_active_gate_bindings(st)
    # The owned checkout's recorded definition (code-producing) decides, never the ambient root's (research).
    assert result == resolve_gate_bindings_for_transition(primary, _EDGE), result.reason
    assert result.coverage is GateCoverage.ACTIVE, result.reason
    assert st.feature_dir == st.mt_feature_dir == status
    (primary / "meta.json").write_bytes(recorded_meta)  # a Mission's rows are addressed by the id its metadata names
    assert status_rows(primary) == before
