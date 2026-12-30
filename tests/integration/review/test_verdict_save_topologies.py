"""Real-command verdict durability across all governed Mission topologies.

The command result is deliberately not the oracle.  Every cell reads the exact
event from the Mission's ledger; an automatic-save cell resolves REVIEW_CYCLE
placement independently and ``git show``-reads the evidence bytes
from the governed review ref.  Local-only cells prove that neither the verdict
queue nor the commit router is entered.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Iterator
from contextlib import chdir, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from click.testing import Result
from typer.testing import CliRunner

from mission_runtime import MissionArtifactKind, MissionTopology, placement_seam
from specify_cli.agent_tasks_ports import (
    MissionHandle,
    RealCoordCommitRouter,
    default_ports,
)
from specify_cli.cli.commands.agent import app as agent_app
from specify_cli.cli.commands.agent import tasks_move_task as move_task_module
from specify_cli.cli.commands.agent import tasks_verdict_persistence as persistence_module
from specify_cli.core.commit_guard import GuardCapability
from specify_cli.lanes import ExecutionLane, LanesManifest, write_lanes_json
from specify_cli.lanes.branch_naming import mission_branch_name
from specify_cli.lanes.worktree_allocator import allocate_lane_worktree
from specify_cli.review.verdict_commit_queue import (
    acquire_verdict_save_queue,
    verdict_save_queue_is_held,
)
from specify_cli.status import TransitionRequest
from specify_cli.status.actor import compose_status_actor
from specify_cli.status.store import read_events
from tests._factories import make_mission
from tests._support.status_seed import start_ledger

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

_WP_ID = "WP01"
_TARGET_BRANCH = "test/verdict-topology-target"
_TOPOLOGIES = tuple(MissionTopology)
_MODES = (True, False)


@dataclass(frozen=True)
class _Fixture:
    repo: Path
    mission: str
    mission_id: str
    topology: MissionTopology
    feature_dir: Path
    status_dir: Path
    target_branch: str
    lane_worktree: Path | None


@dataclass(frozen=True)
class _CommandResult:
    reviewer: str
    result: Result
    payload: dict[str, Any] | None
    seam_hits: tuple[str, ...] = ()


def _git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        check=check,
        capture_output=True,
        text=True,
    )


def _git_show(repo: Path, ref: str, relative_path: str) -> subprocess.CompletedProcess[str]:
    return _git(repo, "show", f"{ref}:{relative_path}", check=False)


def _git_show_bytes(repo: Path, ref: str, relative_path: str) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        ["git", "-C", str(repo), "show", f"{ref}:{relative_path}"],
        check=False,
        capture_output=True,
    )


def _assert_git_blob_exact(
    repo: Path,
    ref: str,
    relative_path: str,
    expected: bytes,
) -> bytes:
    shown = _git_show_bytes(repo, ref, relative_path)
    assert shown.returncode == 0, f"missing governed blob: ref={ref!r}, path={relative_path!r}, stderr={shown.stderr!r}"
    assert shown.stdout == expected, f"governed blob mismatch: ref={ref!r}, path={relative_path!r}, expected={expected!r}, actual={shown.stdout!r}"
    return shown.stdout


def _json_payload(output: str) -> dict[str, Any] | None:
    for line in reversed(output.splitlines()):
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value
    return None


def _init_repo(repo: Path) -> None:
    repo.mkdir(parents=True)
    _git(repo, "init", "-q", "-b", _TARGET_BRANCH)
    _git(repo, "config", "user.name", "Topology Contract")
    _git(repo, "config", "user.email", "topology-contract@spec-kitty.test")
    _git(repo, "config", "commit.gpgsign", "false")
    _git(repo, "commit", "-q", "--allow-empty", "-m", "init topology contract")


def _write_wp(feature_dir: Path) -> Path:
    tasks_dir = feature_dir / "tasks"
    tasks_dir.mkdir(parents=True, exist_ok=True)
    wp_path = tasks_dir / "WP01-topology-contract.md"
    wp_path.write_text(
        "---\n"
        "work_package_id: WP01\n"
        "title: Topology contract fixture\n"
        "execution_mode: code_change\n"
        "subtasks: []\n"
        "owned_files:\n"
        "  - src/topology-contract/**\n"
        "authoritative_surface: src/topology-contract/\n"
        "---\n\n"
        "# Topology contract fixture\n",
        encoding="utf-8",
    )
    return wp_path


def _write_lane_manifest(feature_dir: Path, mission: str, mission_id: str) -> LanesManifest:
    manifest = LanesManifest(
        version=1,
        mission_slug=mission,
        mission_id=mission_id,
        mission_branch=mission_branch_name(mission, mission_id=mission_id),
        target_branch=_TARGET_BRANCH,
        lanes=[
            ExecutionLane(
                lane_id="lane-a",
                wp_ids=(_WP_ID,),
                write_scope=("src/topology-contract/**",),
                predicted_surfaces=("tests",),
                depends_on_lanes=(),
                parallel_group=0,
            )
        ],
        computed_at="2026-08-24T00:00:00+00:00",
        computed_from="WP05 real-topology contract",
    )
    write_lanes_json(feature_dir, manifest)
    return manifest


def _move(fixture: _Fixture, to_lane: str, *, role: str) -> None:
    """One setup move of WP01 through the production commit door, recorded as the CLI records it (tool, role, profile)."""
    request = TransitionRequest(
        feature_dir=fixture.status_dir,
        mission_slug=fixture.mission,
        repo_root=fixture.repo,
        wp_id=_WP_ID,
        to_lane=to_lane,
        actor=compose_status_actor(role=role, tool=f"topology-{role}", binding=None, agent_profile=f"topology-{role}", agent_model=None),
        force=True,
        reason="seed real-command reviewer state",
        execution_mode="worktree",
    )
    result = default_ports().coord.commit_status(request, capability=GuardCapability.STANDARD)
    assert result.event is not None and result.event.to_lane.value == to_lane


def _deliver(lane_worktree: Path, name: str) -> None:
    """Commit a change to WP01's owned files on its lane."""
    delivery = lane_worktree / "src" / "topology-contract" / name
    delivery.parent.mkdir(parents=True, exist_ok=True)
    delivery.write_text("representative lane delivery\n", encoding="utf-8")
    _git(lane_worktree, "add", delivery.relative_to(lane_worktree).as_posix())
    _git(lane_worktree, "commit", "-m", f"test: representative lane delivery ({name})")


def _implement_and_claim_review(fixture: _Fixture, *, delivery: str) -> None:
    """Claim, implement (on a lane) and hand WP01 to a reviewer, the order the recorded lifecycle's guards read."""
    for lane in ("claimed", "in_progress"):
        _move(fixture, lane, role="implementer")
    if fixture.lane_worktree is not None:
        _deliver(fixture.lane_worktree, delivery)
    _move(fixture, "for_review", role="implementer")
    _move(fixture, "in_review", role="reviewer")


def _build_fixture(tmp_path: Path, topology: MissionTopology) -> _Fixture:
    repo = tmp_path / topology.value
    _init_repo(repo)
    created = make_mission(
        repo,
        f"verdict-{topology.value.replace('_', '-')}",
        topology=topology,
        target_branch=_TARGET_BRANCH,
    )
    _write_wp(created.feature_dir)
    mission_id = str(created.meta["mission_id"])
    manifest = None
    if topology in {MissionTopology.LANES, MissionTopology.LANES_WITH_COORD}:
        manifest = _write_lane_manifest(created.feature_dir, created.mission_slug, mission_id)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "seed topology work package")

    lane_worktree = None
    if manifest is not None:
        lane_worktree, lane_branch = allocate_lane_worktree(
            repo,
            created.mission_slug,
            _WP_ID,
            manifest,
        )
        assert lane_worktree.is_dir()
        assert _git(lane_worktree, "branch", "--show-current").stdout.strip() == lane_branch

    handle = MissionHandle(repo_root=repo, mission_slug=created.mission_slug)
    status_dir = RealCoordCommitRouter().feature_write_dir(handle)
    fixture = _Fixture(
        repo=repo,
        mission=created.mission_slug,
        mission_id=mission_id,
        topology=topology,
        feature_dir=created.feature_dir,
        status_dir=status_dir,
        target_branch=_TARGET_BRANCH,
        lane_worktree=lane_worktree,
    )
    start_ledger(created.feature_dir)
    _move(fixture, "planned", role="planner")
    _implement_and_claim_review(fixture, delivery="delivery.txt")
    return fixture


def _invoke_verdict(
    fixture: _Fixture,
    *,
    reviewer: str,
    auto_commit: bool,
    target_lane: str = "planned",
    body: str = "Changes requested by topology contract.\n",
) -> _CommandResult:
    feedback = fixture.repo.parent / f"{fixture.mission}-{reviewer}.md"
    feedback.write_text(body, encoding="utf-8")
    args = [
        "tasks",
        "move-task",
        _WP_ID,
        "--to",
        target_lane,
        "--mission",
        fixture.mission,
        "--agent",
        reviewer,
        "--reviewer",
        reviewer,
        "--json",
        "--auto-commit" if auto_commit else "--no-auto-commit",
    ]
    if target_lane == "planned":
        args.extend(["--review-feedback-file", str(feedback)])
    else:
        args.extend(
            [
                "--approval-ref",
                f"approval://{fixture.mission}/{reviewer}",
                "--note",
                f"{reviewer} approved the topology contract",
            ]
        )
    if target_lane == "done":
        args.extend(
            [
                "--force",
                "--done-override-reason",
                "real-command topology fixture has no merged delivery branch",
            ]
        )
    with chdir(fixture.repo):
        result = CliRunner().invoke(agent_app, args, catch_exceptions=True)
    return _CommandResult(reviewer, result, _json_payload(result.output))


def _relative_evidence_path(fixture: _Fixture, payload: dict[str, Any]) -> str:
    raw = payload.get("evidence_ref")
    assert isinstance(raw, str) and raw, payload
    path = Path(raw)
    if path.is_absolute():
        return path.relative_to(fixture.repo).as_posix()
    return raw


def _worktree_for_ref(repo: Path, ref: str) -> Path | None:
    current_path: Path | None = None
    for line in _git(repo, "worktree", "list", "--porcelain").stdout.splitlines():
        if line.startswith("worktree "):
            current_path = Path(line.removeprefix("worktree "))
        elif line == f"branch refs/heads/{ref}" and current_path is not None:
            return current_path
    return None


def _assert_event_correlation(fixture: _Fixture, payload: dict[str, Any], *, reviewer: str, expected_verdict: str) -> None:
    """The verdict the command names is one move in the Mission's ledger, with its reviewer, verdict and evidence pointer."""
    event_id = payload.get("event_id")
    pointer = payload.get("review_feedback")
    assert isinstance(event_id, str) and isinstance(pointer, str), payload
    (status_event,) = [event for event in read_events(fixture.feature_dir) if event.event_id == event_id]
    review = status_event.review_result
    assert status_event.mission_slug == fixture.mission
    assert status_event.mission_id == fixture.mission_id
    assert status_event.wp_id == _WP_ID
    assert review is not None
    assert review.reviewer == reviewer
    assert review.verdict == expected_verdict
    assert review.reference == pointer


@contextmanager
def _tracked_queue(hits: list[str], repository: Path, timeout_seconds: float = 10.0) -> Iterator[None]:
    hits.append("queue")
    with acquire_verdict_save_queue(repository, timeout_seconds=timeout_seconds):
        yield


@pytest.mark.parametrize("topology", _TOPOLOGIES, ids=lambda value: value.value)
@pytest.mark.parametrize("auto_commit", _MODES, ids=("automatic", "local-only"))
def test_real_command_matrix_uses_governed_refs_and_explicit_commit_modes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    topology: MissionTopology,
    auto_commit: bool,
) -> None:
    fixture = _build_fixture(tmp_path, topology)
    body = f"{topology.value} {'automatic' if auto_commit else 'local-only'} verdict.\n"
    queue_hits: list[str] = []
    commit_hits: list[str] = []

    if auto_commit:
        real_commit = RealCoordCommitRouter.commit_artifact

        def tracked_commit(router: RealCoordCommitRouter, *args: Any, **kwargs: Any) -> Any:
            commit_hits.append("evidence_commit")
            return real_commit(router, *args, **kwargs)

        monkeypatch.setattr(
            persistence_module,
            "acquire_verdict_save_queue",
            lambda repository, timeout_seconds=10.0: _tracked_queue(queue_hits, repository, timeout_seconds),
        )
        monkeypatch.setattr(RealCoordCommitRouter, "commit_artifact", tracked_commit)
    else:

        def forbidden_queue(*_args: Any, **_kwargs: Any) -> Any:
            raise AssertionError("local-only verdict entered the automatic queue")

        def forbidden_commit(*_args: Any, **_kwargs: Any) -> Any:
            raise AssertionError("local-only verdict entered the commit router")

        monkeypatch.setattr(persistence_module, "acquire_verdict_save_queue", forbidden_queue)
        monkeypatch.setattr(RealCoordCommitRouter, "commit_artifact", forbidden_commit)

    command = _invoke_verdict(
        fixture,
        reviewer="reviewer-matrix",
        auto_commit=auto_commit,
        body=body,
    )
    assert command.result.exit_code == 0, command.result.output
    payload = command.payload
    assert payload is not None and payload.get("result") == "success", command.result.output

    review_ref = placement_seam(fixture.repo, fixture.mission).write_target(MissionArtifactKind.REVIEW_CYCLE).ref
    relative = _relative_evidence_path(fixture, payload)
    # coord-artifact-single-home-01M3V4BE WP08 (re-pinned; file not owned by
    # WP08, deviation recorded in the WP08 final report): the review-cycle
    # artifact's physical write home is now the checkout holding
    # REVIEW_CYCLE's own governed ref (the coordination worktree for
    # COORD/LANES_WITH_COORD, the repository-root checkout otherwise) --
    # never assumed to be ``fixture.repo`` regardless of topology
    # (single-home, no PRIMARY staging copy under a coordination topology).
    local_checkout = _worktree_for_ref(fixture.repo, review_ref) or fixture.repo
    local_path = local_checkout / relative
    assert local_path.is_file()
    generated_evidence = local_path.read_bytes()
    if auto_commit:
        assert queue_hits == ["queue"]
        assert commit_hits == ["evidence_commit"]
        assert payload["durability_classification"] == "durable"
        assert payload["verdict_durably_persisted"] is True
        assert payload["durability_reason"] is None
        assert payload["destination_ref"] == review_ref
        evidence = _assert_git_blob_exact(fixture.repo, review_ref, relative, generated_evidence)
        assert b"reviewer_agent: reviewer-matrix" in evidence
        assert body.strip().encode() in evidence
        _assert_event_correlation(
            fixture,
            payload,
            reviewer="reviewer-matrix",
            expected_verdict="changes_requested",
        )
    else:
        assert queue_hits == [] and commit_hits == []
        assert payload["durability_classification"] == "local_only"
        assert payload["verdict_durably_persisted"] is False
        assert payload["durability_reason"] == "no_auto_commit"
        assert payload["destination_ref"] is None
        assert body.strip().encode() in generated_evidence
        assert _git_show(fixture.repo, review_ref, relative).returncode != 0
        _assert_event_correlation(
            fixture,
            payload,
            reviewer="reviewer-matrix",
            expected_verdict="changes_requested",
        )

    diagnostic = f"topology={topology.value}, mode={'automatic' if auto_commit else 'local-only'}, review_ref={review_ref}, payload={payload}"
    assert review_ref, diagnostic


def test_coordination_cell_rejects_a_deliberately_wrong_primary_ref(
    tmp_path: Path,
) -> None:
    fixture = _build_fixture(tmp_path, MissionTopology.COORD)
    body = "coordination destination must not be inferred from primary.\n"
    command = _invoke_verdict(
        fixture,
        reviewer="reviewer-wrong-ref",
        auto_commit=True,
        body=body,
    )
    assert command.result.exit_code == 0, command.result.output
    assert command.payload is not None
    relative = _relative_evidence_path(fixture, command.payload)
    governed_ref = placement_seam(fixture.repo, fixture.mission).write_target(MissionArtifactKind.REVIEW_CYCLE).ref
    assert governed_ref != fixture.target_branch
    # WP08 re-pin (see the matrix test above): the physical write now lives in
    # the coordination worktree for a COORD-topology Mission.
    local_checkout = _worktree_for_ref(fixture.repo, governed_ref) or fixture.repo
    generated_evidence = (local_checkout / relative).read_bytes()
    with pytest.raises(AssertionError, match="missing governed blob"):
        _assert_git_blob_exact(fixture.repo, fixture.target_branch, relative, generated_evidence)
    _assert_git_blob_exact(fixture.repo, governed_ref, relative, generated_evidence)


def test_exact_tuple_oracle_rejects_wrong_verdict_and_nonidentical_committed_bytes(
    tmp_path: Path,
) -> None:
    fixture = _build_fixture(tmp_path, MissionTopology.SINGLE_BRANCH)
    body = "exact tuple causal control marker.\n"
    command = _invoke_verdict(
        fixture,
        reviewer="reviewer-exact-control",
        auto_commit=True,
        body=body,
    )
    assert command.result.exit_code == 0, command.result.output
    payload = command.payload
    assert payload is not None
    with pytest.raises(AssertionError):
        _assert_event_correlation(
            fixture,
            payload,
            reviewer="reviewer-exact-control",
            expected_verdict="approved",
        )
    _assert_event_correlation(
        fixture,
        payload,
        reviewer="reviewer-exact-control",
        expected_verdict="changes_requested",
    )

    relative = _relative_evidence_path(fixture, payload)
    review_ref = placement_seam(fixture.repo, fixture.mission).write_target(MissionArtifactKind.REVIEW_CYCLE).ref
    generated_evidence = (fixture.repo / relative).read_bytes()
    _assert_git_blob_exact(fixture.repo, review_ref, relative, generated_evidence)
    markers = (body.strip().encode(), b"reviewer_agent: reviewer-exact-control")
    mutants = (
        generated_evidence + b"# altered committed tail\n",
        generated_evidence[:-1],
    )
    for mutant in mutants:
        assert all(marker in mutant for marker in markers)
        fake_readback = subprocess.CompletedProcess(
            args=["git", "show"],
            returncode=0,
            stdout=mutant,
            stderr=b"",
        )
        with (
            patch(f"{__name__}._git_show_bytes", return_value=fake_readback),
            pytest.raises(AssertionError, match="governed blob mismatch"),
        ):
            _assert_git_blob_exact(
                fixture.repo,
                review_ref,
                relative,
                generated_evidence,
            )


def test_a_verdict_straight_to_done_is_refused_and_records_nothing(tmp_path: Path) -> None:
    """The recorded lifecycle has no ``in_review -> done`` edge, forced or not, so no approval is written for it."""
    fixture = _build_fixture(tmp_path, MissionTopology.LANES)
    events_before = read_events(fixture.feature_dir)

    refused = _invoke_verdict(fixture, reviewer="reviewer-done", auto_commit=True, target_lane="done")

    assert refused.result.exit_code == 1, refused.result.output
    assert refused.payload is not None and "in_review -> done is not an edge" in refused.payload["error"]
    assert refused.payload["code"] == "invalid_transition"
    assert refused.payload["verdict_durably_persisted"] is False and refused.payload["evidence_ref"] is None
    assert read_events(fixture.feature_dir) == events_before


def test_real_command_records_approval_after_a_rejection(tmp_path: Path) -> None:
    fixture = _build_fixture(tmp_path, MissionTopology.LANES)
    reviewer = "reviewer-reject"
    rejected = _invoke_verdict(
        fixture,
        reviewer=reviewer,
        auto_commit=True,
        body="representative rejection before approval.\n",
    )
    assert rejected.result.exit_code == 0, rejected.result.output
    _implement_and_claim_review(fixture, delivery="rework.txt")

    approved = _invoke_verdict(
        fixture,
        reviewer=reviewer,
        auto_commit=True,
        target_lane="approved",
    )
    assert approved.result.exit_code == 0, approved.result.output
    payload = approved.payload
    assert payload is not None and payload["durability_classification"] == "durable"
    assert payload["verdict_durably_persisted"] is True
    _assert_event_correlation(
        fixture,
        payload,
        reviewer=reviewer,
        expected_verdict="approved",
    )
    relative = _relative_evidence_path(fixture, payload)
    review_ref = placement_seam(fixture.repo, fixture.mission).write_target(MissionArtifactKind.REVIEW_CYCLE).ref
    generated_evidence = (fixture.repo / relative).read_bytes()
    evidence = _assert_git_blob_exact(fixture.repo, review_ref, relative, generated_evidence)
    assert f"Approved by {reviewer}".encode() in evidence
    assert f"reviewer_agent: {reviewer}".encode() in evidence


def test_automatic_commit_failure_is_never_mislabeled_local_only(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = _build_fixture(tmp_path, MissionTopology.SINGLE_BRANCH)

    def failed_commit(*_args: Any, **_kwargs: Any) -> Any:
        from specify_cli.agent_tasks_ports import CommitArtifactResult

        return CommitArtifactResult(
            status="error",
            placement_ref=fixture.target_branch,
            diagnostic="injected automatic commit failure",
        )

    monkeypatch.setattr(RealCoordCommitRouter, "commit_artifact", failed_commit)
    command = _invoke_verdict(
        fixture,
        reviewer="reviewer-commit-failure",
        auto_commit=True,
    )
    assert command.result.exit_code != 0
    payload = command.payload
    assert payload is not None
    assert payload["durability_classification"] == "persistence_failed"
    assert payload["verdict_durably_persisted"] is False
    assert payload["durability_classification"] != "local_only"


@dataclass
class _CompensationObservation:
    evidence_verified_before_event: bool = False
    queue_held_during_compensation: bool = False
    deletion_target: str | None = None
    deletion_paths: tuple[str, ...] = ()


def _install_event_failure(
    monkeypatch: pytest.MonkeyPatch,
    fixture: _Fixture,
    observation: _CompensationObservation,
) -> None:
    def fail_after_evidence(st: Any, _ports: Any) -> None:
        signal = st.pending_verdict_write
        assert signal is not None and signal.durably_persisted
        target = placement_seam(fixture.repo, fixture.mission).write_target(MissionArtifactKind.REVIEW_CYCLE).ref
        # WP08 re-pin: the artifact now physically lives in the checkout
        # holding REVIEW_CYCLE's own governed ref (the coordination worktree
        # for a coord-routed topology) -- relativize against THAT, not
        # unconditionally against ``fixture.repo`` (which would keep the
        # ``.worktrees/<mission>-coord/`` prefix and never match the
        # governed ref's tree).
        checkout_root = _worktree_for_ref(fixture.repo, target) or fixture.repo
        relative = signal.artifact_path.relative_to(checkout_root).as_posix()
        observation.evidence_verified_before_event = _git_show(fixture.repo, target, relative).returncode == 0
        raise RuntimeError("injected status event failure after durable evidence")

    real_held = persistence_module._revert_committed_verdict_write_held

    def observe_held(st: Any, signal: Any) -> None:
        observation.queue_held_during_compensation = verdict_save_queue_is_held(fixture.repo)
        real_held(st, signal)

    monkeypatch.setattr(move_task_module, "_mt_execute", fail_after_evidence)
    monkeypatch.setattr(
        persistence_module,
        "_revert_committed_verdict_write_held",
        observe_held,
    )


def test_event_failure_reacquires_queue_and_removes_only_committed_evidence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = _build_fixture(tmp_path, MissionTopology.LANES_WITH_COORD)
    observation = _CompensationObservation()
    _install_event_failure(monkeypatch, fixture, observation)
    from specify_cli import git as git_module

    real_safe_commit = git_module.safe_commit

    def observe_delete(*args: Any, **kwargs: Any) -> Any:
        observation.deletion_target = kwargs["target"].ref
        observation.deletion_paths = tuple(str(path) for path in kwargs["paths"])
        return real_safe_commit(*args, **kwargs)

    monkeypatch.setattr(git_module, "safe_commit", observe_delete)
    command = _invoke_verdict(
        fixture,
        reviewer="reviewer-compensated",
        auto_commit=True,
    )
    assert command.result.exit_code != 0
    assert "injected status event failure" in command.result.output
    assert observation.evidence_verified_before_event
    assert observation.queue_held_during_compensation
    review_ref = placement_seam(fixture.repo, fixture.mission).write_target(MissionArtifactKind.REVIEW_CYCLE).ref
    assert observation.deletion_target == review_ref
    (deletion_path,) = observation.deletion_paths
    relative = Path(deletion_path).relative_to(Path(deletion_path).anchor).as_posix()
    relative = relative.split("/kitty-specs/", 1)[-1]
    relative = f"kitty-specs/{relative}"
    assert _git_show(fixture.repo, review_ref, relative).returncode != 0
    log = _git(fixture.repo, "log", review_ref, "--name-only", "--pretty=format:").stdout
    assert Path(relative).name in log
    assert not any(event.review_result is not None and event.review_result.reviewer == "reviewer-compensated" for event in read_events(fixture.status_dir))


def test_compensation_failure_is_loud_and_leaves_only_noncurrent_history(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = _build_fixture(tmp_path, MissionTopology.COORD)
    observation = _CompensationObservation()
    _install_event_failure(monkeypatch, fixture, observation)
    from specify_cli import git as git_module

    def fail_delete(*args: Any, **kwargs: Any) -> Any:
        observation.deletion_target = kwargs["target"].ref
        observation.deletion_paths = tuple(str(path) for path in kwargs["paths"])
        raise RuntimeError("injected compensation deletion failure")

    monkeypatch.setattr(git_module, "safe_commit", fail_delete)
    command = _invoke_verdict(
        fixture,
        reviewer="reviewer-compensation-failed",
        auto_commit=True,
    )
    assert command.result.exit_code != 0
    assert observation.evidence_verified_before_event
    assert observation.queue_held_during_compensation
    assert observation.deletion_target == placement_seam(fixture.repo, fixture.mission).write_target(MissionArtifactKind.REVIEW_CYCLE).ref
    assert "injected status event failure" in command.result.output
    assert "injected compensation deletion failure" in command.result.output
    assert "ALSO failed" in command.result.output
    relative_path = observation.deletion_paths[0].split("/kitty-specs/", 1)[-1]
    relative_path = f"kitty-specs/{relative_path}"
    review_ref = placement_seam(fixture.repo, fixture.mission).write_target(MissionArtifactKind.REVIEW_CYCLE).ref
    assert _git_show(fixture.repo, review_ref, relative_path).returncode == 0
    assert not any(event.review_result is not None and event.review_result.reviewer == "reviewer-compensation-failed" for event in read_events(fixture.status_dir))
