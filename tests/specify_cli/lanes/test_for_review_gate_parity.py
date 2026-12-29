"""Both-direction verdicts of the shared, topology-aware ``for_review`` gate (#3547).

FR-011 / contract C-7. The ``for_review`` commit gate is hoisted to a
surface-neutral ``lanes``-side leaf (:func:`evaluate_for_review_gate`) returning a
:class:`GateDecision` (never raising a surface's own error). This test proves
the ONE gate yields the right verdict across ``{primary, worktree, clone}``
checkouts, in BOTH directions:

* satisfied commits -> PASS (leaf ``passed`` True)
* unsatisfied commits -> FAIL (leaf ``passed`` False)

The S2 tests below drive the CLI surfaces that delegate to the leaf
(``agent status emit`` and ``move-task``'s shared verdict). The second surface
this matrix once compared against, the orchestrator API's ``transition``, was
retired with that interface (#8569).
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests._support.mission_definition import record_mission_type
from typer.testing import CliRunner

from specify_cli.lanes.for_review_gate import GateDecision, evaluate_for_review_gate
from specify_cli.lanes.models import ExecutionLane, LanesManifest
from specify_cli.lanes.persistence import read_lanes_json, write_lanes_json
from specify_cli.lanes.worktree_allocator import allocate_lane_worktree
from specify_cli.status import claim_policy_metadata, start_implementation_status
from specify_cli.status.models import Lane, StatusEvent

pytestmark = [pytest.mark.unit, pytest.mark.git_repo]

runner = CliRunner()

MISSION_SLUG = "gate-parity"
MID8 = "01KGATE00"
MISSION_ID = "01KGATE00000000000000000000"
MISSION_DIRNAME = f"{MISSION_SLUG}-{MID8}"
COORD_BRANCH = f"kitty/mission-{MISSION_DIRNAME}"

_WP_FILE = "---\nwork_package_id: WP01\ntitle: Test WP01\ndependencies: []\nsubtasks: []\nowned_files:\n- src/**\n---\n\n# WP01\n"


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep status emits off the network / dossier sync."""
    import specify_cli.status.emit as status_emit

    monkeypatch.setattr(status_emit, "_status_fan_out", lambda *a, **k: None)


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True)


def _manifest() -> LanesManifest:
    return LanesManifest(
        version=1,
        mission_slug=MISSION_DIRNAME,
        mission_id=MISSION_ID,
        mission_branch=COORD_BRANCH,
        target_branch="main",
        lanes=[
            ExecutionLane(
                lane_id="lane-a",
                wp_ids=("WP01",),
                write_scope=("src/**",),
                predicted_surfaces=(),
                depends_on_lanes=(),
                parallel_group=0,
            ),
        ],
        computed_at="2026-06-20T00:00:00+00:00",
        computed_from="test",
    )


def _seed_planned_on_coord(repo: Path) -> None:
    from specify_cli.coordination.status_service import (
        EventLogWriteContract,
        append_event_stream_log,
    )

    seed = StatusEvent(
        event_id="01SEEDGENESIS0000000000001",
        mission_slug=MISSION_SLUG,
        mission_id=MISSION_ID,
        wp_id="WP01",
        from_lane=Lane.GENESIS,
        to_lane=Lane.PLANNED,
        at="2026-06-19T00:00:00+00:00",
        actor="seed",
        force=False,
        reason="seed",
        execution_mode="worktree",
    )
    worktree = repo / ".worktrees" / "seed-coord"
    _git(repo, "worktree", "add", "-q", str(worktree), COORD_BRANCH)
    append_event_stream_log(
        EventLogWriteContract.coordination_transaction_append(worktree / "kitty-specs" / MISSION_DIRNAME),
        [seed],
    )
    _git(worktree, "add", "-A")
    _git(worktree, "commit", "-q", "-m", "seed genesis->planned")
    _git(repo, "worktree", "remove", "-f", str(worktree))


def _build_mission(repo: Path) -> Path:
    """Materialize a coord-topology mission with a lanes manifest at ``repo``."""
    repo.mkdir(parents=True)
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "t@example.invalid")
    _git(repo, "config", "user.name", "Test")
    _git(repo, "config", "commit.gpgsign", "false")

    feature_dir = repo / "kitty-specs" / MISSION_DIRNAME
    (feature_dir / "tasks").mkdir(parents=True)
    (feature_dir / "meta.json").write_text(
        json.dumps(
            {
                "mission_slug": MISSION_SLUG,
                "mission_id": MISSION_ID,
                "mid8": MID8,
                "mission_type": "software-dev",
                "coordination_branch": COORD_BRANCH,
                "target_branch": "main",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    record_mission_type(feature_dir)
    (feature_dir / "tasks" / "WP01.md").write_text(_WP_FILE, encoding="utf-8")
    (feature_dir / "tasks.md").write_text(
        "# Tasks\n\n## WP01 Test WP01\n\n- [x] T001 subtask for WP01\n- [x] T002 subtask for WP01\n",
        encoding="utf-8",
    )
    write_lanes_json(feature_dir, _manifest())
    _git(repo, "add", "kitty-specs")
    _git(repo, "commit", "-q", "-m", "seed mission")
    _git(repo, "branch", COORD_BRANCH)
    _seed_planned_on_coord(repo)
    return repo


def _start_implementation(repo: Path) -> Path:
    """Allocate the lane worktree and claim WP01 (planned->in_progress) as host ``implement`` does; return its path.

    Uses the two production steps native ``agent action implement`` runs: the lane allocator
    (``allocate_lane_worktree``) and the claim emit (``start_implementation_status``) with the
    host claim sidecar. The fixture is a hand-built Mission, so the CLI's own planning gates
    (recorded analysis, complete ``meta.json``) are not part of what this setup exercises.
    """
    feature_dir = repo / "kitty-specs" / MISSION_DIRNAME
    manifest = read_lanes_json(feature_dir)
    assert manifest is not None
    allocated, _branch = allocate_lane_worktree(repo, MISSION_DIRNAME, "WP01", manifest)
    workspace: Path = allocated
    start_implementation_status(
        feature_dir=feature_dir,
        mission_slug=MISSION_DIRNAME,
        wp_id="WP01",
        actor="claude",
        workspace_context=f"worktree:{workspace}",
        execution_mode="worktree",
        repo_root=repo,
        policy_metadata=claim_policy_metadata(None, "claude"),
    )
    return workspace


def _resolve_gate_root(topology: str, repo: Path, lane_worktree: Path) -> Path:
    """The ``main_repo_root`` the gate resolves for a given invocation topology.

    * ``primary``  -- invoked from the primary checkout: root is the repo itself.
    * ``worktree`` -- invoked from a linked lane worktree: the canonical resolver
      re-anchors to the primary, so the gate still sees the primary root.
    * ``clone``    -- an independent full checkout of the mission: its own root.
    """
    if topology == "worktree":
        from specify_cli.core.paths import get_main_repo_root

        return get_main_repo_root(lane_worktree)
    return repo


@pytest.mark.parametrize("topology", ["primary", "worktree", "clone"])
@pytest.mark.parametrize("satisfied", [True, False])
def test_for_review_gate_verdict_both_directions(tmp_path: Path, topology: str, satisfied: bool) -> None:
    """One gate, one verdict per topology & direction."""
    repo = _build_mission(tmp_path / topology)
    lane_worktree = _start_implementation(repo)

    if satisfied:
        (lane_worktree / "src").mkdir(exist_ok=True)
        (lane_worktree / "src" / "impl.py").write_text("x = 1\n", encoding="utf-8")
        _git(lane_worktree, "add", "-A")
        _git(lane_worktree, "commit", "-q", "-m", "feat(WP01): implement")

    gate_root = _resolve_gate_root(topology, repo, lane_worktree)

    # The hoisted, surface-neutral leaf: returns a decision, no raise.
    decision = evaluate_for_review_gate(gate_root, MISSION_DIRNAME, "WP01", force=False)
    assert isinstance(decision, GateDecision)
    assert decision.passed is satisfied, decision.reason
    if not satisfied:
        # Fail-closed decision must name the lane for the caller to render.
        assert decision.lane_id == "lane-a"
        assert decision.reason  # non-empty guidance


@pytest.mark.parametrize("checkout_present", [True, False])
def test_a_code_lane_with_no_commit_passes_when_the_wp_declares_it_owes_none(tmp_path: Path, checkout_present: bool) -> None:
    """``owned_files: []`` is the author's declaration (#8630): there is nothing to commit, so nothing to refuse."""
    repo = _build_mission(tmp_path / "r")
    lane_worktree = _start_implementation(repo)
    task_file = repo / "kitty-specs" / MISSION_DIRNAME / "tasks" / "WP01.md"
    frontmatter = yaml.safe_load(task_file.read_text(encoding="utf-8").split("---")[1])
    task_file.write_text("---\n" + yaml.safe_dump({**frontmatter, "owned_files": []}) + "---\n# WP01\n", encoding="utf-8")
    if not checkout_present:
        _remove_checkout(repo, lane_worktree)

    assert evaluate_for_review_gate(repo, MISSION_DIRNAME, "WP01").passed


def test_for_review_gate_force_bypasses_without_lanes(tmp_path: Path) -> None:
    """Surface-neutral no-ops: ``force`` and a missing manifest both PASS."""
    assert evaluate_for_review_gate(tmp_path, "any-mission", "WP01", force=True).passed
    assert evaluate_for_review_gate(tmp_path, "any-mission", "WP01", force=False).passed


# --------------------------------------------------------------------------- #
# S2 (#7278): the gate reads refs/heads/<lane> from the repository root.      #
# A lane checkout is never required (FR-010 to FR-014, SC-003).               #
# --------------------------------------------------------------------------- #

LANE_BRANCH = f"kitty/mission-{MISSION_DIRNAME}-lane-a"


def _commit_in_checkout(lane_worktree: Path) -> None:
    (lane_worktree / "src").mkdir(exist_ok=True)
    (lane_worktree / "src" / "impl.py").write_text("x = 1\n", encoding="utf-8")
    _git(lane_worktree, "add", "-A")
    _git(lane_worktree, "commit", "-q", "-m", "feat(WP01): implement")


def _remove_checkout(repo: Path, lane_worktree: Path) -> None:
    _git(repo, "worktree", "remove", "-f", str(lane_worktree))
    assert not lane_worktree.exists()


def _delete_lane_branch(repo: Path) -> None:
    _git(repo, "branch", "-D", LANE_BRANCH)


def _status_emit_for_review(repo: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    from specify_cli.cli.commands.agent.status import app as status_app

    monkeypatch.chdir(repo)
    return runner.invoke(
        status_app,
        ["emit", "WP01", "--to", "for_review", "--actor", "claude", "--mission", MISSION_DIRNAME, "--json"],
    )


def _move_task_verdict(repo: Path) -> tuple[bool, list[str]]:
    from specify_cli.cli.commands.agent.tasks_shared import _validate_ready_for_review

    return _validate_ready_for_review(repo, MISSION_DIRNAME, "WP01", False)


def test_gate_passes_with_checkout_removed(tmp_path: Path) -> None:
    repo = _build_mission(tmp_path / "r")
    lane_worktree = _start_implementation(repo)
    _commit_in_checkout(lane_worktree)
    _remove_checkout(repo, lane_worktree)

    decision = evaluate_for_review_gate(repo, MISSION_DIRNAME, "WP01")
    assert decision.passed, decision.reason


def test_status_emit_passes_with_checkout_removed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = _build_mission(tmp_path / "r")
    lane_worktree = _start_implementation(repo)
    _commit_in_checkout(lane_worktree)
    _remove_checkout(repo, lane_worktree)

    result = _status_emit_for_review(repo, monkeypatch)
    assert result.exit_code == 0, result.output


def test_move_task_parity_checkout_absent(tmp_path: Path) -> None:
    repo = _build_mission(tmp_path / "r")
    lane_worktree = _start_implementation(repo)
    _commit_in_checkout(lane_worktree)
    _remove_checkout(repo, lane_worktree)
    assert _move_task_verdict(repo) == (True, [])

    # No commit beyond base and no checkout: the same shared verdict refuses.
    other = _build_mission(tmp_path / "r2")
    other_worktree = _start_implementation(other)
    _remove_checkout(other, other_worktree)
    ok, guidance = _move_task_verdict(other)
    assert ok is False
    assert LANE_BRANCH in "\n".join(guidance)


def test_no_commit_refusal_names_branch_not_worktree(tmp_path: Path) -> None:
    repo = _build_mission(tmp_path / "r")
    _start_implementation(repo)

    decision = evaluate_for_review_gate(repo, MISSION_DIRNAME, "WP01")
    assert decision.passed is False
    assert LANE_BRANCH in decision.reason
    assert COORD_BRANCH in decision.reason
    assert "worktree" not in decision.reason.lower()
    assert "commit in" not in decision.reason.lower()
    assert decision.reason_code == "LANE_NO_COMMIT_BEYOND_BASE"


def test_missing_lane_branch_refuses_distinct_reason(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = _build_mission(tmp_path / "r")
    lane_worktree = _start_implementation(repo)
    _remove_checkout(repo, lane_worktree)
    _delete_lane_branch(repo)

    decision = evaluate_for_review_gate(repo, MISSION_DIRNAME, "WP01")
    assert decision.passed is False
    assert decision.reason_code == "LANE_BRANCH_MISSING"
    assert LANE_BRANCH in decision.reason
    assert "does not exist" in decision.reason

    emit = _status_emit_for_review(repo, monkeypatch)
    assert emit.exit_code != 0
    assert "does not exist" in emit.output

    ok, guidance = _move_task_verdict(repo)
    assert ok is False
    assert "does not exist" in "\n".join(guidance)


def test_reads_ref_not_lagging_checkout_head(tmp_path: Path) -> None:
    repo = _build_mission(tmp_path / "r")
    lane_worktree = _start_implementation(repo)
    _commit_in_checkout(lane_worktree)
    # The checkout's HEAD lags at the base while the branch ref carries the commit.
    _git(lane_worktree, "checkout", "-q", "--detach", COORD_BRANCH)

    decision = evaluate_for_review_gate(repo, MISSION_DIRNAME, "WP01")
    assert decision.passed, decision.reason
