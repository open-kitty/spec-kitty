"""Transactional status-transition integration tests for issue #1356."""

from __future__ import annotations

import json
import subprocess
from dataclasses import replace
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest

from specify_cli.coordination.status_transition import (
    emit_inner_state_changed_transactional,
    emit_status_transition_batch_transactional,
    emit_status_transition_transactional,
    read_current_wp_state_transactional,
    read_event_stream_transactional,
    read_events_transactional,
)
from specify_cli.coordination.status_service import EventLogReadContract, StatusContractError, read_event_log
from specify_cli.coordination.surface_resolver import CoordinationBranchDeleted
from specify_cli.coordination.types import DESTINATION_REF_NOT_FOUND, Refused
from specify_cli.coordination.transaction import BookkeepingCommitFailed
from specify_cli.coordination.workspace import CoordinationWorkspace
from tests._owned_fixtures import mint_test_fact
from specify_cli.core.paths import MissionMetaReadError
from mission_runtime import OwnedCheckout
from mission_runtime.context import MissionTopology
from specify_cli.status.models import (
    InnerStateChanged,
    Lane,
    ReviewOverride,
    Status,
    StatusEvent,
    TransitionRequest,
    WPInnerStateDelta,
)
from tests._support.mission_definition import ensure_recorded_lifecycle
from specify_cli.status.mission_rows import MissionRowRefused
from specify_cli.status.store import read_event_stream, read_events
from specify_cli.status.write_client import CoreWriteCode, EventsWriteClient, StatusWriteRefused
from tests._support.status_seed import seed_status_events, start_ledger

pytest_plugins = ("tests.conftest_fanout_sink",)

pytestmark = [pytest.mark.unit, pytest.mark.git_repo]

MISSION_SLUG = "status-transaction"
MID8 = "01KT1356"
MISSION_ID = "01KT1356000000000000000000"
#: The flat twin of the same Mission: its own Mission, so its own ledger.
FLAT_MISSION_ID = "01KT1357000000000000000000"
MISSION_DIRNAME = f"{MISSION_SLUG}-{MID8}"
COORD_BRANCH = f"kitty/mission-{MISSION_DIRNAME}"


def _git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        check=check,
        capture_output=True,
        text=True,
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "repo"
    r.mkdir()
    _git(r, "init", "-q", "-b", "main")
    _git(r, "config", "user.email", "t@example.invalid")
    _git(r, "config", "user.name", "Test")
    _git(r, "config", "commit.gpgsign", "false")
    feature_dir = r / "kitty-specs" / MISSION_DIRNAME
    feature_dir.mkdir(parents=True)
    ensure_recorded_lifecycle(feature_dir)
    (feature_dir / "meta.json").write_text(
        json.dumps(
            {
                "mission_slug": MISSION_SLUG,
                "mission_id": MISSION_ID,
                "mid8": MID8,
                "coordination_branch": COORD_BRANCH,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    _git(r, "add", "kitty-specs")
    _git(r, "commit", "-q", "-m", "seed mission")
    _git(r, "branch", COORD_BRANCH)
    return r


def _request(repo: Path) -> TransitionRequest:
    return TransitionRequest(
        feature_dir=repo / "kitty-specs" / MISSION_DIRNAME,
        mission_slug=MISSION_SLUG,
        wp_id="WP01",
        to_lane="claimed",
        actor="issue-1356-test",
        repo_root=repo,
    )


def _seed_planned(repo: Path) -> None:
    """Record WP01 as ``planned``, as finalize-tasks does, so the move under test starts there."""
    seed_status_events(repo / "kitty-specs" / MISSION_DIRNAME, [_seed_planned_event()])


def _recorded(repo: Path) -> list[Lane]:
    return [event.to_lane for event in read_events(repo / "kitty-specs" / MISSION_DIRNAME)]


def _capture_write_requests(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """Record how many transitions each request to the write service carries; the requests still go through."""
    sent: list[int] = []
    real_unit, real_batch = EventsWriteClient.record_transition_unit, EventsWriteClient.record_transition_batch

    def _unit(self: EventsWriteClient, *args: Any, **kwargs: Any) -> Any:
        sent.append(1)
        return real_unit(self, *args, **kwargs)

    def _batch(self: EventsWriteClient, mission_id: str, batch: Any, **kwargs: Any) -> Any:
        sent.append(len(batch.units))
        return real_batch(self, mission_id, batch, **kwargs)

    monkeypatch.setattr(EventsWriteClient, "record_transition_unit", _unit)
    monkeypatch.setattr(EventsWriteClient, "record_transition_batch", _batch)
    return sent


def test_transactional_emit_fans_out_the_recorded_event(
    repo: Path,
    mock_fanout_sink: Any,
) -> None:
    _seed_planned(repo)
    event = emit_status_transition_transactional(_request(repo))

    assert mock_fanout_sink.call_count == 1
    assert mock_fanout_sink.last_kwargs["metadata"].causation_id == event.event_id

    assert event.event_id == read_events(repo / "kitty-specs" / MISSION_DIRNAME)[-1].event_id


def test_transactional_claim_and_binding_are_one_write(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A claim and its resolved binding reach the write service in one request, so one is never recorded alone."""
    _seed_planned(repo)
    request = _request(repo)
    request.annotation_delta = WPInnerStateDelta(
        role="implementer",
        agent_profile="python-pedro",
        model="claude-opus-4-6",
    )
    sent = _capture_write_requests(monkeypatch)

    emit_status_transition_transactional(request)

    assert sent == [1]
    stream = read_event_stream(repo / "kitty-specs" / MISSION_DIRNAME)
    assert [event.to_lane for event in stream.transitions] == [Lane.PLANNED, Lane.CLAIMED]
    assert [annotation.delta.agent_profile for annotation in stream.annotations] == ["python-pedro"]


def test_production_implement_lifecycle_persists_two_hops_and_binding_atomically(
    repo: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The real planned implementation start is one write: two moves and the binding, all or none."""
    from specify_cli.status import start_implementation_status

    _seed_planned(repo)
    sent = _capture_write_requests(monkeypatch)

    start_implementation_status(
        feature_dir=repo / "kitty-specs" / MISSION_DIRNAME,
        mission_slug=MISSION_SLUG,
        wp_id="WP01",
        actor={
            "role": "implementer",
            "profile": "python-pedro",
            "tool": "claude",
            "model": "claude-opus-4-6",
        },
        workspace_context="worktree:/var/empty/wp01",
        execution_mode="worktree",
        repo_root=repo,
        annotation_delta=WPInnerStateDelta(
            role="implementer",
            agent_profile="python-pedro",
            model="claude-opus-4-6",
        ),
    )

    assert sent == [2]
    stream = read_event_stream(repo / "kitty-specs" / MISSION_DIRNAME)
    assert [event.to_lane for event in stream.transitions] == [Lane.PLANNED, Lane.CLAIMED, Lane.IN_PROGRESS]
    assert [annotation.delta.agent_profile for annotation in stream.annotations] == ["python-pedro"]


def test_transactional_reads_serve_the_recorded_moves_and_binding(repo: Path) -> None:
    _seed_planned(repo)
    request = _request(repo)
    request.annotation_delta = WPInnerStateDelta(
        agent="claude",
        assignee="implementer",
    )
    event = emit_status_transition_transactional(request)

    events = read_events_transactional(
        feature_dir=repo / "kitty-specs" / MISSION_DIRNAME,
        mission_slug=MISSION_SLUG,
        repo_root=repo,
    )

    assert [e.to_lane for e in events] == [Lane.PLANNED, Lane.CLAIMED]
    assert events[-1].event_id == event.event_id
    stream = read_event_stream_transactional(
        feature_dir=repo / "kitty-specs" / MISSION_DIRNAME,
        mission_slug=MISSION_SLUG,
        repo_root=repo,
    )
    assert [item.event_id for item in stream.transitions] == [item.event_id for item in events]
    assert len(stream.annotations) == 1
    assert stream.annotations[0].delta.agent == "claude"
    assert not list(repo.rglob("status.events.jsonl")), "no checkout holds a copy of the status"


def test_review_gate_reads_subtask_annotations_of_an_unmaterialized_coord_mission(
    repo: Path,
) -> None:
    """The review gate judges the recorded subtask state, though no checkout of the coordination branch exists.

    WP06 (``fsm-write-path-integrity-01M1TZV6``): the aggregate does not infer the review gates itself; the
    status-owned pipeline infers them inside the transaction. A gate that read an authored file would report
    every roster id incomplete and refuse the hand-off.
    """
    feature_dir = repo / "kitty-specs" / MISSION_DIRNAME
    tasks_dir = feature_dir / "tasks"
    tasks_dir.mkdir()
    (tasks_dir / "WP01-test.md").write_text(
        "---\nwork_package_id: WP01\ndependencies: []\nsubtasks: [T001]\n---\n# WP01\n",
        encoding="utf-8",
    )
    _git(repo, "add", "kitty-specs")
    _git(repo, "commit", "-q", "-m", "add authored subtask roster")

    _seed_planned(repo)
    request = _request(repo)
    request.annotation_delta = WPInnerStateDelta(subtasks={"T001": Status.DONE})
    emit_status_transition_transactional(request)
    start = _request(repo)
    start.to_lane = "in_progress"
    emit_status_transition_transactional(start)

    from specify_cli.status import TransitionRequest
    from specify_cli.status.aggregate import MissionStatus

    aggregate = MissionStatus(
        mission_slug=MISSION_SLUG,
        mission_id=MISSION_ID,
        mid8=MID8,
        topology="coordination",
        read_dir=feature_dir,
        repo_root=repo,
        coordination_branch=COORD_BRANCH,
    )
    event = aggregate.transition(
        TransitionRequest(
            feature_dir=feature_dir,
            mission_slug=MISSION_SLUG,
            wp_id="WP01",
            to_lane=Lane.FOR_REVIEW,
            actor="review-gate",
            repo_root=repo,
        )
    )

    assert event.to_lane == Lane.FOR_REVIEW
    assert _recorded(repo)[-1] == Lane.FOR_REVIEW


def test_merge_done_evidence_of_an_unmaterialized_coord_mission(
    repo: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Merge evidence and runtime agent come from the recorded status, though no coordination worktree exists."""
    feature_dir = repo / "kitty-specs" / MISSION_DIRNAME
    tasks_dir = feature_dir / "tasks"
    tasks_dir.mkdir()
    (tasks_dir / "WP01-test.md").write_text(
        "---\nwork_package_id: WP01\ndependencies: []\nsubtasks: []\n---\n# WP01\n",
        encoding="utf-8",
    )
    _git(repo, "add", "kitty-specs")
    _git(repo, "commit", "-q", "-m", "add merge planning artifact")

    _seed_planned(repo)
    review = ReviewOverride(
        at="2026-07-21T00:00:00+00:00",
        actor="reviewer-renata",
        wp_id="WP01",
        reason="approved",
    )
    approved = StatusEvent(
        event_id="01MERGEAPPROVED00000000000",
        mission_slug=MISSION_SLUG,
        mission_id=MISSION_ID,
        wp_id="WP01",
        from_lane=Lane.PLANNED,
        to_lane=Lane.APPROVED,
        at=review.at,
        actor="reviewer-renata",
        force=True,
        execution_mode="worktree",
    )
    annotation = InnerStateChanged(
        event_id="01H22222222222222222222222",
        wp_id="WP01",
        at=review.at,
        actor="reviewer-renata",
        delta=WPInnerStateDelta(agent="claude", review=review),
    )
    seed_status_events(feature_dir, [approved, annotation])

    emit_mock = Mock()
    monkeypatch.setattr(
        "specify_cli.coordination.status_transition.emit_status_transition_transactional",
        emit_mock,
    )
    from specify_cli.consolidation.done_bookkeeping import _mark_wp_merged_done

    _mark_wp_merged_done(repo, MISSION_SLUG, "WP01", "main")

    emit_mock.assert_called_once()
    done_request = emit_mock.call_args.args[0]
    assert done_request.to_lane == Lane.DONE
    assert done_request.evidence["review"]["reviewer"] == "reviewer-renata"
    assert not (repo / ".worktrees").exists()


def test_every_read_contract_serves_the_same_ledger(repo: Path) -> None:
    """The contract says which checkout asks; the status is the Mission's one ledger from each of them."""
    _seed_planned(repo)
    feature_dir = repo / "kitty-specs" / MISSION_DIRNAME
    contracts = [
        EventLogReadContract.primary_checkout(feature_dir),
        EventLogReadContract.coordination_branch_ref(
            repo_root=repo,
            destination_ref=COORD_BRANCH,
            feature_dir=repo / ".worktrees" / "coord" / "kitty-specs" / MISSION_DIRNAME,
            parser_feature_dir=feature_dir,
        ),
    ]

    served = [[event.event_id for event in read_event_log(contract)] for contract in contracts]

    assert served[0] == served[1] == [event.event_id for event in read_events(feature_dir)] != []


def test_wrong_read_source_fails_loudly(repo: Path) -> None:
    primary_feature_dir = repo / "kitty-specs" / MISSION_DIRNAME
    coordination_feature_dir = repo / ".worktrees" / "coord" / "kitty-specs" / MISSION_DIRNAME

    with pytest.raises(StatusContractError, match="primary_checkout"):
        read_event_log(EventLogReadContract.primary_checkout(coordination_feature_dir))

    with pytest.raises(StatusContractError, match="coordination_worktree"):
        read_event_log(EventLogReadContract.coordination_worktree(primary_feature_dir))


def test_transactional_read_does_not_create_coordination_worktree(repo: Path) -> None:
    start_ledger(repo / "kitty-specs" / MISSION_DIRNAME)
    assert not (repo / ".worktrees").exists()

    events = read_events_transactional(
        feature_dir=repo / "kitty-specs" / MISSION_DIRNAME,
        mission_slug=MISSION_SLUG,
        repo_root=repo,
    )

    assert events == []
    assert not (repo / ".worktrees").exists()
    assert _git(repo, "status", "--short").stdout == ""


def test_transactional_emit_skips_fanout_when_the_move_is_not_recorded(repo: Path, mock_fanout_sink: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    _seed_planned(repo)

    def _refuse(*_args: Any, **_kwargs: Any) -> Any:
        raise StatusWriteRefused(CoreWriteCode.SERVICE_UNAVAILABLE, "the write service is down")

    with monkeypatch.context() as down:
        down.setattr(EventsWriteClient, "record_transition_unit", _refuse)
        with pytest.raises(StatusWriteRefused):
            emit_status_transition_transactional(_request(repo))

    assert mock_fanout_sink.call_count == 0
    assert _recorded(repo) == [Lane.PLANNED]


def test_transactional_emit_is_recorded_although_the_repository_refuses_commits(repo: Path, mock_fanout_sink: Any) -> None:
    """A status move commits nothing, so a rejecting commit hook cannot stop or undo it."""
    _seed_planned(repo)
    hooks_dir = repo / ".git" / "hooks-reject"
    hooks_dir.mkdir()
    hook = hooks_dir / "pre-commit"
    hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    hook.chmod(0o755)
    _git(repo, "config", "core.hooksPath", str(hooks_dir))
    heads = _git(repo, "for-each-ref", "refs/heads").stdout

    emit_status_transition_transactional(_request(repo))

    assert _recorded(repo) == [Lane.PLANNED, Lane.CLAIMED]
    assert mock_fanout_sink.call_count == 1
    assert _git(repo, "for-each-ref", "refs/heads").stdout == heads


def test_transactional_emit_fails_closed_when_coordination_branch_missing(
    repo: Path,
    mock_fanout_sink: Any,
) -> None:
    """WP07 re-pin: the coordination arm now resolves through the single
    write-location accessor (``placement_seam(...).write_dir``), whose own
    typed refusal for a declared-but-deleted coordination branch is
    ``CoordinationBranchDeleted`` (``COORDINATION_BRANCH_DELETED``) -- a
    ``StatusReadPathNotFound`` subclass, not ``ActionContextError`` -- rather
    than the generic ``BookkeepingWorktreeMissing`` the old bare
    ``CoordinationWorkspace.resolve`` call always raised for every
    unresolvable-worktree shape alike. The write is still refused loudly
    before anything is written (fail-closed, #1848 / SC-001 unchanged).
    """
    _seed_planned(repo)
    _git(repo, "branch", "-D", COORD_BRANCH)

    with pytest.raises(CoordinationBranchDeleted):
        emit_status_transition_transactional(_request(repo))

    assert mock_fanout_sink.call_count == 0
    assert _recorded(repo) == [Lane.PLANNED]


def test_transactional_batch_fails_closed_when_coordination_branch_missing(
    repo: Path,
    mock_fanout_sink: Any,
) -> None:
    """C-007: the batch door keeps the single door's fail-closed policy.

    An unresolvable coord worktree propagates ``CoordinationBranchDeleted``
    (WP07 re-pin, see the single-door sibling test above) from the batch door
    exactly as from the single door (#1848 / SC-001); the #3460 degrade is
    the inner-state door's alone.
    """
    _seed_planned(repo)
    _git(repo, "branch", "-D", COORD_BRANCH)

    with pytest.raises(CoordinationBranchDeleted):
        emit_status_transition_batch_transactional([_request(repo)])

    assert mock_fanout_sink.call_count == 0
    assert _recorded(repo) == [Lane.PLANNED]


def test_transactional_emit_worktree_missing_message_has_no_doubled_identity(
    tmp_path: Path,
    mock_fanout_sink: Any,
) -> None:
    """#4507 finding 2 regression: the fail-closed refusal message
    must compose the mission identity through the idempotent
    ``coord_mission_dir_name`` seam, not a raw ``f"{slug}-{mid8}"``.

    The bare-slug fixture above (``MISSION_SLUG = "status-transaction"``)
    does not exercise the doubling defect because the slug does not already
    embed the mid8. Here ``mission_slug`` is itself ``"<slug>-<mid8>"`` (as a
    mission created with the mid8 already baked into its slug would carry in
    meta.json), so a naive ``f"{slug}-{mid8}"`` composition would double the
    mid8 suffix (``...-01KT1356-01KT1356``); the seam is a no-op instead.

    WP07 re-pin: the coordination branch here was never created at all,
    which ``probe_coord_state`` classifies identically to a deleted one
    (no such git ref either way) -- the single write-location accessor
    raises ``CoordinationBranchDeleted``, not ``BookkeepingWorktreeMissing``
    (see the sibling fail-closed tests above). ``CoordinationBranchDeleted``
    composes its own message from the SAME ``mission_slug`` this call passes
    through unchanged, so the no-doubling assertion below still pins the
    original #4507 defect.
    """
    embedded_mid8 = "01KT1356"
    embedded_slug = f"status-transaction-{embedded_mid8}"
    coord_branch = f"kitty/mission-{embedded_slug}"

    r = tmp_path / "repo"
    r.mkdir()
    _git(r, "init", "-q", "-b", "main")
    _git(r, "config", "user.email", "t@example.invalid")
    _git(r, "config", "user.name", "Test")
    _git(r, "config", "commit.gpgsign", "false")
    feature_dir = r / "kitty-specs" / embedded_slug
    feature_dir.mkdir(parents=True)
    ensure_recorded_lifecycle(feature_dir)
    (feature_dir / "meta.json").write_text(
        json.dumps(
            {
                "mission_slug": embedded_slug,
                "mission_id": MISSION_ID,
                "mid8": embedded_mid8,
                "coordination_branch": coord_branch,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    _git(r, "add", "kitty-specs")
    _git(r, "commit", "-q", "-m", "seed mission")
    start_ledger(feature_dir)
    # Deliberately do NOT create the coordination branch: worktree
    # resolution must fail and raise BookkeepingWorktreeMissing.

    request = TransitionRequest(
        feature_dir=feature_dir,
        mission_slug=embedded_slug,
        wp_id="WP01",
        to_lane="claimed",
        actor="issue-4507-test",
        repo_root=r,
    )

    with pytest.raises(CoordinationBranchDeleted) as excinfo:
        emit_status_transition_transactional(request)

    message = str(excinfo.value)
    assert embedded_slug in message
    assert f"{embedded_slug}-{embedded_mid8}" not in message


def test_inner_state_annotation_degrades_when_coordination_branch_missing(
    repo: Path,
    mock_fanout_sink: Any,
) -> None:
    """#3460: an off-axis annotation emit must NEVER hard-fail on an
    unresolvable coord worktree the way the authoritative lane-hop transition
    correctly does (see ``test_transactional_emit_fails_closed_when_
    coordination_branch_missing`` immediately above — same fixture setup,
    deliberately opposite outcome).

    Before the fix, ``emit_inner_state_changed_transactional`` routed straight
    into ``BookkeepingTransaction.acquire`` whenever meta *declared* a
    ``coordination_branch`` regardless of whether that branch still existed,
    so a mission whose coord branch was deleted (or never materialized) raised
    ``BookkeepingWorktreeMissing`` out of a best-effort
    annotation write -- the same defect class that made move-task's
    ``_mt_emit_runtime_state`` crash (#2939 WP03 regression). The fix catches
    ``BookkeepingWorktreeMissing`` and degrades to the plain
    ``emit_inner_state_changed`` write instead of propagating.
    """
    _git(repo, "branch", "-D", COORD_BRANCH)
    _seed_planned(repo)

    annotation = emit_inner_state_changed_transactional(
        repo / "kitty-specs" / MISSION_DIRNAME,
        "WP01",
        WPInnerStateDelta(note="degrade-on-missing-coord-branch"),
        actor="issue-3460-test",
        mission_slug=MISSION_SLUG,
        repo_root=repo,
    )

    assert isinstance(annotation, InnerStateChanged)
    assert mock_fanout_sink.call_count == 0
    stream = read_event_stream(repo / "kitty-specs" / MISSION_DIRNAME)
    assert [item.delta.note for item in stream.annotations] == ["degrade-on-missing-coord-branch"]


def _record_on_protected_main(repo: Path, topology: str) -> Path:
    """Make the Mission record on ``main``, the repository's primary (protected) branch, without coordination."""
    feature_dir = repo / "kitty-specs" / MISSION_DIRNAME
    meta = json.loads((feature_dir / "meta.json").read_text(encoding="utf-8"))
    meta.pop("coordination_branch")
    meta.update({"topology": topology, "target_branch": "main"})
    (feature_dir / "meta.json").write_text(json.dumps(meta) + "\n", encoding="utf-8")
    _git(repo, "commit", "-q", "-am", "record on the protected branch")
    _seed_planned(repo)
    return feature_dir


def _annotate_on_primary(repo: Path, feature_dir: Path) -> InnerStateChanged:
    return emit_inner_state_changed_transactional(
        feature_dir,
        "WP01",
        WPInnerStateDelta(note="recorded on a protected branch"),
        actor="issue-5655-test",
        mission_slug=MISSION_SLUG,
        repo_root=repo,
    )


@pytest.mark.parametrize("topology", [MissionTopology.SINGLE_BRANCH.value, MissionTopology.LANES.value])
def test_an_annotation_is_recorded_for_a_mission_on_a_protected_branch(repo: Path, topology: str) -> None:
    """#5655: the annotation of a Mission recorded on a protected branch is kept, and the branch does not move for it."""
    feature_dir = _record_on_protected_main(repo, topology)
    head = _git(repo, "rev-parse", "main").stdout

    _annotate_on_primary(repo, feature_dir)

    assert [item.delta.note for item in read_event_stream(feature_dir).annotations] == ["recorded on a protected branch"]
    assert _git(repo, "rev-parse", "main").stdout == head
    assert _git(repo, "status", "--short").stdout == ""


def test_an_annotation_does_not_degrade_a_policy_refusal(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A refused destination (a missing or malformed ref) is a real failure and is never swallowed."""
    from specify_cli.coordination.transaction import BookkeepingPolicyRefused, BookkeepingTransaction

    feature_dir = _record_on_protected_main(repo, MissionTopology.SINGLE_BRANCH.value)

    def _refuse(**_kwargs: Any) -> None:
        raise BookkeepingPolicyRefused(Refused(error_code=DESTINATION_REF_NOT_FOUND, message="scratch refusal", destination_ref="main", next_step="none"))

    monkeypatch.setattr(BookkeepingTransaction, "acquire", _refuse)

    with pytest.raises(BookkeepingPolicyRefused) as excinfo:
        _annotate_on_primary(repo, feature_dir)

    assert excinfo.value.verdict.error_code == DESTINATION_REF_NOT_FOUND
    assert read_event_stream(feature_dir).annotations == []


def test_transactional_emit_fails_closed_on_malformed_meta(
    repo: Path,
    mock_fanout_sink: Any,
) -> None:
    (repo / "kitty-specs" / MISSION_DIRNAME / "meta.json").write_text(
        "{bad json",
        encoding="utf-8",
    )

    with pytest.raises(MissionMetaReadError, match="Malformed JSON"):
        emit_status_transition_transactional(_request(repo))

    assert mock_fanout_sink.call_count == 0
    assert not (repo / "kitty-specs" / MISSION_DIRNAME / "status.events.jsonl").exists()


def _seed_coord_branch_without_meta(repo: Path) -> None:
    """The coordination branch as a real Mission has it: its Mission folder holds no ``meta.json``, and WP01 is ``planned``."""
    worktree = repo / ".worktrees" / "seed-coord-nometa"
    _git(repo, "worktree", "add", "-q", str(worktree), COORD_BRANCH)
    (worktree / "kitty-specs" / MISSION_DIRNAME / "meta.json").unlink()
    _git(worktree, "commit", "-q", "-a", "-m", "coord: Mission folder without meta")
    _git(repo, "worktree", "remove", "-f", str(worktree))
    _seed_planned(repo)


def test_transactional_batch_rejects_request_without_any_feature_dir(repo: Path) -> None:
    """A batch whose first request carries neither feature_dir nor mission_dir fails fast.

    The transactional batch needs a folder to anchor identity + the same-WP
    consistency check on. If the first request supplies neither ``feature_dir``
    nor ``mission_dir`` (both default to ``None``) it must raise ``TypeError``
    before touching git — alongside the existing missing-slug / missing-wp guard
    — rather than crashing deeper in identity resolution.
    """
    request = TransitionRequest(
        feature_dir=None,
        mission_dir=None,
        mission_slug=MISSION_SLUG,
        wp_id="WP01",
        to_lane="claimed",
        actor="no-feature-dir-test",
        repo_root=repo,
    )

    with pytest.raises(TypeError, match="requires feature_dir/mission_dir, mission_slug, and wp_id"):
        emit_status_transition_batch_transactional([request])


def test_transactional_batch_same_wp_under_coord_topology_does_not_misfire(
    repo: Path,
    mock_fanout_sink: Any,
) -> None:
    """Starting a work package on a coordination-mode mission used to crash here.

    Such a mission lives in two folders: the normal checkout and a separate
    coordination worktree. The batch that starts a work package points at the
    coordination folder, but the guard compared it against the normal-checkout
    folder and rejected the batch as "more than one work package" — crashing
    start-implementation. This builds that two-folder setup and checks the batch
    now succeeds.
    """
    _seed_coord_branch_without_meta(repo)

    # Register the coordination worktree (in real life it already exists by the
    # time work starts) and pass the full mission-folder name, the way the
    # orchestrator does. This makes the requests point at the coordination folder
    # while the mission's identity still resolves to the normal checkout — the
    # mismatch that used to trip the guard.
    coord_worktree = CoordinationWorkspace.worktree_path(repo, MISSION_DIRNAME, MID8)
    _git(repo, "worktree", "add", "-q", str(coord_worktree), COORD_BRANCH)
    coord_feature_dir = coord_worktree / "kitty-specs" / MISSION_DIRNAME

    def _coord_request(to_lane: str) -> TransitionRequest:
        return TransitionRequest(
            feature_dir=coord_feature_dir,
            mission_slug=MISSION_DIRNAME,
            wp_id="WP01",
            to_lane=to_lane,
            actor="coord-batch-test",
            repo_root=repo,
        )

    events = emit_status_transition_batch_transactional(
        [_coord_request("claimed"), _coord_request("in_progress")],
    )

    assert [e.to_lane for e in events] == [Lane.CLAIMED, Lane.IN_PROGRESS]
    assert events[0].from_lane == Lane.PLANNED


def test_transactional_read_survives_a_deleted_coord_branch(repo: Path) -> None:
    """A deleted coordination branch must not mis-read WPs as genesis (#1847).

    Post-merge cleanup deletes the coordination branch while meta.json still declares it. The read reports
    the recorded state: no branch carries it, so none has to exist.
    """
    _seed_planned(repo)
    _git(repo, "branch", "-D", COORD_BRANCH)

    _state = read_current_wp_state_transactional(
        feature_dir=repo / "kitty-specs" / MISSION_DIRNAME,
        mission_slug=MISSION_SLUG,
        wp_id="WP01",
        repo_root=repo,
    )
    lane, actor = _state.lane, _state.actor
    assert lane == Lane.PLANNED
    assert actor == "seed"

    events = read_events_transactional(
        feature_dir=repo / "kitty-specs" / MISSION_DIRNAME,
        mission_slug=MISSION_SLUG,
        repo_root=repo,
    )
    assert [e.to_lane for e in events] == [Lane.PLANNED]


# ---------------------------------------------------------------------------
# M6 error contract (PR #1850): the fail-closed surface refusal
# (StatusReadPathNotFound — coord worktree root materialized, mission dir
# absent) must never escape the transactional paths as a raw traceback. The
# transaction identity anchors on the canonical primary dir the structured
# refusal already carries; failures stay structured (Bookkeeping* errors).
# ---------------------------------------------------------------------------


def _materialize_coord_root_without_mission_dir(repo: Path) -> Path:
    """The fail-closed window: coord worktree root exists, mission dir absent. The Mission has a ledger and no moves."""
    start_ledger(repo / "kitty-specs" / MISSION_DIRNAME)
    coord_root = repo / ".worktrees" / f"{MISSION_DIRNAME}-coord"
    coord_root.mkdir(parents=True)
    return coord_root


def _canonical_slug_request(repo: Path) -> TransitionRequest:
    """Request carrying the canonical mission-dir name (what resolvers hand over)."""
    return TransitionRequest(
        feature_dir=repo / "kitty-specs" / MISSION_DIRNAME,
        mission_slug=MISSION_DIRNAME,
        wp_id="WP01",
        to_lane="planned",
        actor="m6-error-contract-test",
        repo_root=repo,
    )


def test_transactional_read_survives_fail_closed_surface_refusal(repo: Path) -> None:
    _materialize_coord_root_without_mission_dir(repo)

    events = read_events_transactional(
        feature_dir=repo / "kitty-specs" / MISSION_DIRNAME,
        mission_slug=MISSION_DIRNAME,
        repo_root=repo,
    )

    assert events == []


def test_transactional_wp_state_read_survives_fail_closed_surface_refusal(
    repo: Path,
) -> None:
    _materialize_coord_root_without_mission_dir(repo)

    _state = read_current_wp_state_transactional(
        feature_dir=repo / "kitty-specs" / MISSION_DIRNAME,
        mission_slug=MISSION_DIRNAME,
        wp_id="WP01",
        repo_root=repo,
    )
    lane, actor = _state.lane, _state.actor

    assert lane == Lane.GENESIS
    assert actor is None


def test_transactional_emit_fail_closed_surface_refusal_stays_structured(
    repo: Path,
) -> None:
    """The emit path refuses with a structured Bookkeeping error, not a raw leak.

    The mkdir'd coord root is not a valid git worktree, but IS an existing
    directory, so ``probe_coord_state`` -- consulted by the single
    write-location accessor (WP07) -- classifies it MATERIALIZED (the same
    dir-existence-based classification the old ``CoordinationWorkspace.resolve``
    call used) and resolution itself succeeds. The structured refusal now
    surfaces one step later, at ``safe_commit``'s own "is this a real git
    worktree" guard, as ``BookkeepingCommitFailed`` -- still this module's own
    structured Bookkeeping error, never a raw ``StatusReadPathNotFound`` /
    ``CalledProcessError`` leak (re-pinned: the defect this test guards
    against -- "a raw leak" -- is unchanged; only the specific Bookkeeping
    subtype and the point in the acquire→commit pipeline where it fires
    moved).
    """
    _materialize_coord_root_without_mission_dir(repo)

    with pytest.raises(BookkeepingCommitFailed):
        emit_status_transition_transactional(_canonical_slug_request(repo))


# ---------------------------------------------------------------------------
# #154 regression: the coordination-topology probe must not demand mission
# metadata a meta-less mission never had. ``resolve_transaction_mid8`` returns
# "" for exactly those missions — its documented bare-slug surface ("there is
# no coord target to mis-route") — so probing branch existence by COMPOSING a
# ``CoordinationWorkspace`` handle from that empty mid8 raised
# CoordinationWorkspaceIdentityUnresolved out of every transactional read and
# write whenever the feature dir sat inside a git work tree (e.g. any ambient
# ancestor checkout above basetemp on the host running the suite), instead of
# reporting "no coordination topology available".
# ---------------------------------------------------------------------------


def _meta_less_legacy_repo(tmp_path: Path) -> Path:
    """A real repo whose only mission dir carries no meta.json (legacy slug)."""
    r = tmp_path / "meta-less-repo"
    r.mkdir()
    _git(r, "init", "-q", "-b", "main")
    _git(r, "config", "user.email", "t@example.invalid")
    _git(r, "config", "user.name", "Test")
    _git(r, "config", "commit.gpgsign", "false")
    (r / "kitty-specs" / "099-lifecycle-test").mkdir(parents=True)
    ensure_recorded_lifecycle(r / "kitty-specs" / "099-lifecycle-test")
    return r


def test_topology_probe_reports_unavailable_for_meta_less_mission(
    tmp_path: Path,
) -> None:
    """Empty mid8 ⇒ topology NOT available; never a malformed-ref composition."""
    from specify_cli.coordination.status_transition import (
        _identity_for_request,
        _transaction_topology_available,
    )

    from mission_runtime import PlanningWriteRefUnavailable

    repo = _meta_less_legacy_repo(tmp_path)
    request = TransitionRequest(
        feature_dir=repo / "kitty-specs" / "099-lifecycle-test",
        mission_slug="099-lifecycle-test",
        wp_id="WP01",
        to_lane=Lane.PLANNED,
        actor="topology-probe",
        repo_root=repo,
    )
    # #8176: the write preamble refuses a Mission folder nothing records; the read one does not.
    with pytest.raises(PlanningWriteRefUnavailable, match="MISSION_METADATA_UNRECORDED"):
        _identity_for_request(request)
    identity = _identity_for_request(request, for_read=True)

    assert identity.mid8 == ""
    assert _transaction_topology_available(identity, "099-lifecycle-test") is False


def test_meta_less_mission_read_is_refused_by_name(tmp_path: Path) -> None:
    """A Mission folder without a ``mission_id`` has no ledger: the read says so, and never answers "no status"."""
    repo = _meta_less_legacy_repo(tmp_path)

    with pytest.raises(MissionRowRefused, match="MISSION_ROW_NO_MISSION_ID"):
        read_current_wp_state_transactional(
            feature_dir=repo / "kitty-specs" / "099-lifecycle-test",
            mission_slug="099-lifecycle-test",
            wp_id="WP01",
            repo_root=repo,
        )


# ---------------------------------------------------------------------------
# FR-007 / SC-003 (WP06 T032 -> T039): batch/single owned-mission parity.
# The two transactional doors share ONE identity/acquire preamble, so the
# owned-mission refusal and the owned-checkout acquisition can no longer
# diverge field by field (decision Q5: parity; data-model §5 S-2).
# ---------------------------------------------------------------------------


def _owned_identity(repo: Path, *, primary_root: Path, transaction_meta_exists: bool = True) -> Any:
    from specify_cli.coordination.status_transition import _TransactionIdentity

    fact = OwnedCheckout._mint(
        repository_root=primary_root,
        owned_root=repo,
        mission_dir=repo / "kitty-specs" / MISSION_SLUG,
        mission_slug=MISSION_SLUG,
        topology=MissionTopology.SINGLE_BRANCH,
        write_branch=COORD_BRANCH,
    )
    return _TransactionIdentity(
        repo_root=repo,
        feature_dir=repo / "kitty-specs" / MISSION_DIRNAME,
        mission_id=MISSION_ID,
        mid8=MID8,
        destination_ref=COORD_BRANCH,
        meta_exists=True,
        coordination_branch=COORD_BRANCH,
        transaction_meta_exists=transaction_meta_exists,
        owned=fact,
    )


def _owned_request(repo: Path, *, owned: OwnedCheckout) -> TransitionRequest:
    request = _request(repo)
    request.owned = owned
    return request


class _AcquireHalted(Exception):
    """Sentinel: the acquire shape was recorded; nothing beyond it runs."""


def test_batch_door_refuses_owned_mission_without_transaction_like_single(repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Both doors raise the same ``OWNED_TRANSACTION_UNAVAILABLE`` refusal.

    An owned-mission (``owned``) request must never degrade to the
    non-transactional fallback: the single door has refused it since #1737;
    the batch door used to fall back silently (the SC-003 divergence).
    """
    from mission_runtime import ActionContextError
    from specify_cli.coordination import status_transition as st

    owned_checkout = tmp_path / "owned"
    identity = _owned_identity(owned_checkout, primary_root=repo)
    monkeypatch.setattr(st, "_identity_for_request", lambda _r: identity)
    monkeypatch.setattr(st, "_transaction_topology_available", lambda *_a, **_k: False)
    request = _owned_request(repo, owned=identity.owned)

    with pytest.raises(ActionContextError) as single:
        emit_status_transition_transactional(request)
    with pytest.raises(ActionContextError) as batch:
        emit_status_transition_batch_transactional([request])

    assert single.value.code == "OWNED_TRANSACTION_UNAVAILABLE"
    assert batch.value.code == single.value.code
    assert not (repo / "kitty-specs" / MISSION_DIRNAME / "status.events.jsonl").exists()


def test_batch_door_acquires_transaction_with_the_single_door_shape(repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """``BookkeepingTransaction.acquire`` receives identical identity fields.

    For an owned mission the lock/worktree anchor is the fact's
    ``repository_root`` and ``owned`` carries the fact itself; for an
    ordinary mission both doors pass ``identity.repo_root`` and no ``owned``.
    The recorded kwargs must agree door-for-door (T033: rewritten from the
    legacy bare-root kwarg parity assertion to the fact carrier).
    """
    from specify_cli.coordination import status_transition as st
    from specify_cli.coordination.transaction import BookkeepingTransaction

    owned_checkout = tmp_path / "owned"
    owned_checkout.mkdir()
    identity = _owned_identity(owned_checkout, primary_root=repo)
    fact = identity.owned
    monkeypatch.setattr(st, "_identity_for_request", lambda _r: identity)
    monkeypatch.setattr(st, "_transaction_topology_available", lambda *_a, **_k: True)
    recorded: list[dict[str, Any]] = []

    def _record_acquire(**kwargs: Any) -> None:
        recorded.append(kwargs)
        raise _AcquireHalted

    monkeypatch.setattr(BookkeepingTransaction, "acquire", _record_acquire)
    request = _owned_request(repo, owned=fact)

    with pytest.raises(_AcquireHalted):
        emit_status_transition_transactional(request)
    with pytest.raises(_AcquireHalted):
        emit_status_transition_batch_transactional([request])

    single, batch = recorded
    assert single["owned"] is fact
    assert single["repo_root"] == fact.repository_root, "the transaction anchors on the primary root"
    for field in ("repo_root", "owned", "mission_id", "mission_slug", "mid8", "destination_ref", "capability"):
        assert batch[field] == single[field], field


# ---------------------------------------------------------------------------
# FR-006 / C-009 (WP06 T039): delegation equivalence across the three doors.
# The same TransitionRequest yields the same StatusEvent (modulo event_id/at)
# through the plain door, the single transactional door and the batch
# transactional door, and ``prepare_transition`` is the only validator any
# of them invokes.
# ---------------------------------------------------------------------------

_EVENT_IDENTITY_FIELDS = (
    "mission_slug",
    "wp_id",
    "from_lane",
    "to_lane",
    "actor",
    "force",
    "execution_mode",
    "reason",
    "reason_source",
    "review_ref",
    "evidence",
    "review_result",
    "policy_metadata",
)


def _event_identity(event: StatusEvent) -> dict[str, Any]:
    return {field: getattr(event, field) for field in _EVENT_IDENTITY_FIELDS}


def _flat_mission(tmp_path: Path) -> Path:
    """The same mission as ``repo`` but coord-less and outside git: the plain door's home."""
    feature_dir = tmp_path / "flat" / "kitty-specs" / MISSION_DIRNAME
    feature_dir.mkdir(parents=True)
    ensure_recorded_lifecycle(feature_dir)
    (feature_dir / "meta.json").write_text(
        json.dumps({"mission_slug": MISSION_SLUG, "mission_id": FLAT_MISSION_ID, "mid8": FLAT_MISSION_ID[:8]}) + "\n",
        encoding="utf-8",
    )
    seed_status_events(feature_dir, [replace(_seed_planned_event(), mission_id=FLAT_MISSION_ID)])
    return feature_dir


def _seed_planned_event() -> StatusEvent:
    return StatusEvent(
        event_id="01SEEDGENES1S0000000000001",
        mission_slug=MISSION_SLUG,
        mission_id=MISSION_ID,
        wp_id="WP01",
        from_lane=Lane.GENESIS,
        to_lane=Lane.PLANNED,
        at="2026-05-31T00:00:00+00:00",
        actor="seed",
        force=False,
        reason="seed",
        execution_mode="worktree",
    )


def _claim_with_policy(feature_dir: Path, repo_root: Path) -> TransitionRequest:
    return TransitionRequest(
        feature_dir=feature_dir,
        mission_slug=MISSION_SLUG,
        wp_id="WP01",
        to_lane="claimed",
        actor="equivalence-test",
        reason="delegation equivalence",
        reason_source="operator",
        repo_root=repo_root,
        policy_metadata={"claim": "policy"},
    )


def test_three_doors_build_the_same_event_and_validate_once_each(repo: Path, tmp_path: Path, mock_fanout_sink: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from specify_cli.coordination import status_transition as st
    from specify_cli.status import emit as status_emit
    from specify_cli.status import transition_pipeline

    calls: list[tuple[object, ...]] = []
    real = transition_pipeline.validate_transition

    def _counting(*args: object, **kwargs: object) -> object:
        calls.append(args)
        return real(*args, **kwargs)

    monkeypatch.setattr(transition_pipeline, "validate_transition", _counting)
    _seed_planned(repo)
    coord_feature_dir = repo / "kitty-specs" / MISSION_DIRNAME
    flat_feature_dir = _flat_mission(tmp_path)

    plain = status_emit.emit_status_transition(_claim_with_policy(flat_feature_dir, None))
    assert len(calls) == 1
    single = emit_status_transition_transactional(_claim_with_policy(coord_feature_dir, repo))
    assert len(calls) == 2
    # Send the WP back to planned so the batch door sees the same from_lane.
    seed_status_events(coord_feature_dir, [replace(_seed_planned_event(), from_lane=Lane.CLAIMED, force=True)])
    (batch,) = emit_status_transition_batch_transactional([_claim_with_policy(coord_feature_dir, repo)])
    assert len(calls) == 3

    assert _event_identity(plain) == _event_identity(single) == _event_identity(batch)
    assert {(args[0], args[1]) for args in calls} == {(Lane.PLANNED, Lane.CLAIMED)}
    assert not hasattr(st, "validate_transition"), "the transactional shell must not validate itself (P-2)"
    assert not hasattr(st, "_prepare_event"), "the pre-promotion duplicate is gone (FR-005/FR-006)"


# ---------------------------------------------------------------------------
# #3866 — threaded ``owned`` fact on TransitionRequest: the identity
# derivation reuses the caller's validated value object instead of re-running
# ``resolve_owned_mission`` (ownership claim + mission resolve + git branch
# probes) per event/phase. Fail-closed mismatch guard; no silent re-resolve.
# ---------------------------------------------------------------------------


def _threaded_owned(repo: Path, tmp_path: Path, *, root: Path | None = None, dirname: str = MISSION_SLUG) -> OwnedCheckout:
    # Owned root must be a distinct checkout from the repository root, and the
    # mission dir must live under root/kitty-specs/<dirname> with dirname ==
    # the checkout's mission_slug field (OwnedCheckout.__post_init__
    # invariant). Default dirname is the bare MISSION_SLUG (not
    # MISSION_DIRNAME's mid8-suffixed form): _identity_for_request's own
    # mismatch guard compares owned.slug against request.mission_slug, which
    # ``_request()`` sets to the bare slug too.
    owned_root = root if root is not None else tmp_path / "owned"
    return mint_test_fact(repository_root=repo, owned_root=owned_root, mission_dir=owned_root / "kitty-specs" / dirname, mission_slug=dirname, write_branch="main")


def test_identity_reuses_threaded_owned_mission_without_rederivation(repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A threaded ``owned`` fact short-circuits the per-event re-resolve.

    Neither ``resolve_owned_mission`` nor the ``_repo_root_for_feature`` git
    probe may run when the request already carries the validated value object
    — that re-derivation was the #3866 per-event cost.
    """
    from types import SimpleNamespace

    from specify_cli.coordination import status_transition as st

    def _must_not_run(*_a: object, **_k: object) -> object:
        raise AssertionError("a threaded owned fact must not re-derive ownership")

    monkeypatch.setattr("specify_cli.core.owned_mission.resolve_owned_mission", _must_not_run)
    monkeypatch.setattr(st, "_repo_root_for_feature", _must_not_run)
    monkeypatch.setattr(
        "mission_runtime.resolve_placement_only",
        lambda *_a, **_k: SimpleNamespace(ref="refs/heads/placement"),
    )

    owned = _threaded_owned(repo, tmp_path)
    request = _request(repo)
    request.owned = owned
    identity = st._identity_for_request(request)

    assert identity.feature_dir == owned.mission_dir
    assert identity.repo_root == owned.owned_root
    assert identity.owned is owned
    assert identity.owned.repository_root == owned.repository_root
    assert identity.destination_ref == "refs/heads/placement"


def test_identity_fails_closed_on_threaded_owned_mission_mismatch(repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A threaded object that does not describe the request is refused.

    The mismatch is never silently re-resolved — falling back would both hide
    the caller bug and re-pay the derivation the field exists to skip.
    """
    from mission_runtime import ActionContextError
    from specify_cli.coordination import status_transition as st

    def _must_not_run(*_a: object, **_k: object) -> object:
        raise AssertionError("a mismatched owned fact must not silently re-resolve")

    monkeypatch.setattr("specify_cli.core.owned_mission.resolve_owned_mission", _must_not_run)

    # Built as a fresh, independently-valid OwnedCheckout rather than
    # dataclasses.replace(...): OwnedCheckout.__post_init__ now enforces
    # owned_root != repository_root and mission_dir under
    # owned_root/kitty-specs/<mission_slug>, so an in-place field swap that
    # breaks either invariant raises ValueError before the mismatch-detection
    # code under test ever runs. The fact instead varies exactly the one
    # dimension the mismatch guard checks (mission identity) while staying
    # invariant-valid. (WP18 retired the "checkout root" variant together with
    # the bare ``effective_root`` it was compared against.)
    owned = _threaded_owned(repo, tmp_path, dirname="some-other-mission")
    request = _request(repo)
    request.owned = owned

    with pytest.raises(ActionContextError) as refused:
        st._identity_for_request(request)
    assert refused.value.code == "OWNED_MISSION_PATH_REFUSED"


def test_inner_state_door_threads_owned_mission_into_identity(repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """``emit_inner_state_changed_transactional`` carries the kwarg onto the request.

    The identity seam must see the caller's value object (#3866).
    """
    from specify_cli.coordination import status_transition as st
    from specify_cli.coordination.transaction import BookkeepingTransaction

    recorded: list[TransitionRequest] = []

    owned = _threaded_owned(repo, tmp_path)

    def _record_identity(request: TransitionRequest) -> object:
        recorded.append(request)
        return _owned_identity(repo, primary_root=tmp_path / "primary-placeholder")

    monkeypatch.setattr(st, "_identity_for_request", _record_identity)

    def _halt(**_kwargs: Any) -> None:
        raise _AcquireHalted

    monkeypatch.setattr(BookkeepingTransaction, "acquire", _halt)

    with pytest.raises(_AcquireHalted):
        emit_inner_state_changed_transactional(
            repo / "kitty-specs" / MISSION_DIRNAME,
            "WP01",
            WPInnerStateDelta(note="threaded"),
            actor="issue-3866-test",
            mission_slug=MISSION_SLUG,
            repo_root=repo,
            owned=owned,
        )

    assert recorded[0].owned is owned


# ---------------------------------------------------------------------------
# review cycle 1 MEDIUM-4: emit_inner_state_changed_transactional's three
# owned checks (OWNED_TRANSACTION_UNAVAILABLE refusal, the uncommitted-emit
# short-circuit, and the BookkeepingWorktreeMissing re-raise) all key on
# identity.owned, so an owned= caller gets the fail-closed behaviour on every
# one of them (WP18 retired the legacy bare-root shape they were once compared to).
# ---------------------------------------------------------------------------


def test_inner_state_owned_only_refuses_without_transaction_metadata(repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An ``owned=`` call still refuses
    OWNED_TRANSACTION_UNAVAILABLE when the identity lacks transaction
    metadata -- MEDIUM-4(a): the base build's ``fact = request.owned_fact()``
    ran BEFORE ``_identity_for_request``, so an owned=-only caller's fact was
    still visible there (this particular regression needed a legacy-only
    caller to surface, see the companion test below); this test pins the
    owned=-only shape directly."""
    from mission_runtime import ActionContextError

    owned_checkout = tmp_path / "owned"
    owned_checkout.mkdir()
    identity = _owned_identity(owned_checkout, primary_root=repo, transaction_meta_exists=False)
    monkeypatch.setattr(
        "specify_cli.coordination.status_transition._identity_for_request",
        lambda _r: identity,
    )

    with pytest.raises(ActionContextError) as refused:
        emit_inner_state_changed_transactional(
            repo / "kitty-specs" / MISSION_DIRNAME,
            "WP01",
            WPInnerStateDelta(note="owned-only-refusal"),
            actor="cycle1-medium4-test",
            mission_slug=MISSION_SLUG,
            owned=identity.owned,
        )
    assert refused.value.code == "OWNED_TRANSACTION_UNAVAILABLE"


def test_inner_state_owned_only_reraises_worktree_missing_never_degrades(repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """MEDIUM-4(b) fail-open regression guard: an ``owned=``-only caller whose
    transaction acquire raises ``BookkeepingWorktreeMissing`` must RE-RAISE,
    never silently degrade to the uncommitted primary write.

    Before the fix, the re-raise gate at the ``except BookkeepingWorktreeMissing``
    handler keyed on a bare-root keyword, so an owned= caller
    fell through to ``_uncommitted_emit()`` --
    a fail-OPEN degrade of an authoritative owned write, silently landing the
    annotation on the wrong (non-owned) surface.
    """
    from specify_cli.coordination import status_transition as st
    from specify_cli.coordination.transaction import BookkeepingTransaction, BookkeepingWorktreeMissing

    owned_checkout = tmp_path / "owned"
    owned_checkout.mkdir()
    identity = _owned_identity(owned_checkout, primary_root=repo, transaction_meta_exists=True)
    monkeypatch.setattr(st, "_identity_for_request", lambda _r: identity)

    def _raise_missing(**_kwargs: Any) -> None:
        raise BookkeepingWorktreeMissing("scratch: coordination worktree unavailable")

    monkeypatch.setattr(BookkeepingTransaction, "acquire", _raise_missing)

    def _must_not_run(*_a: object, **_k: object) -> object:
        raise AssertionError("an owned=-only caller must never degrade to the uncommitted primary write")

    monkeypatch.setattr(st._emit, "emit_inner_state_changed", _must_not_run)

    with pytest.raises(BookkeepingWorktreeMissing):
        emit_inner_state_changed_transactional(
            repo / "kitty-specs" / MISSION_DIRNAME,
            "WP01",
            WPInnerStateDelta(note="owned-only-fail-open-guard"),
            actor="cycle1-medium4-test",
            mission_slug=MISSION_SLUG,
            owned=identity.owned,
        )


# ---------------------------------------------------------------------------
# review cycle 1 MEDIUM-6: the batch door must not lose per-request
# owned-fact threading for requests[1:] (only requests[0] ever passed
# through _identity_for_request's mutation, before the fix removed the
# mutation and moved the bridging into transition_pipeline._infer_review_gates
# instead, keyed on EACH request's own fields).
# ---------------------------------------------------------------------------


def test_batch_door_threads_the_second_requests_own_owned_fact(repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """MEDIUM-6 regression guard, at the real batch door.

    Only ``requests[0]`` ever passed through the (now-removed)
    ``_identity_for_request`` mutation, so this test specifically exercises
    ``requests[1]``'s review-gate handoff (the second member, NOT the one
    the old mutation ever touched) to prove its OWN ``owned`` fact
    reaches the subtasks-gate resolver via ``_prepare_batch_in_transaction``
    -> ``prepare_transition`` -> ``_infer_review_gates``, the full real path
    (not just the ``prepare_transition`` call boundary, which never
    reproduced this bug -- the loss happened one layer deeper, inside
    ``_infer_review_gates``).
    """
    import contextlib

    from specify_cli.core.dependency_graph import DependencyReadiness
    from specify_cli.core.subtask_rows import SubtaskRosterResolutionError
    from tests._support.mission_definition import foundation_lifecycle
    from tests._support.standing import foundation_work_states
    from specify_cli.coordination.status_transition import _prepare_batch_in_transaction
    from specify_cli.status import transition_pipeline
    from specify_cli.status.emit import TransitionError

    resolver_calls: list[dict[str, Any]] = []
    real_resolver = transition_pipeline._default_resolve_subtasks_dir

    def _spy_resolver(*args: Any, **kwargs: Any) -> Path:
        resolver_calls.append(kwargs)
        return real_resolver(*args, **kwargs)

    monkeypatch.setattr(transition_pipeline, "_default_resolve_subtasks_dir", _spy_resolver)

    feature_dir = repo / "kitty-specs" / MISSION_DIRNAME
    fact_a = _threaded_owned(repo, tmp_path, root=tmp_path / "owned-a")
    fact_b = _threaded_owned(repo, tmp_path, root=tmp_path / "owned-b")
    request_a = _request(repo)
    request_a.owned = fact_a
    request_a.to_lane = "in_progress"  # claimed -> in_progress, no gate
    request_b = _request(repo)
    request_b.owned = fact_b
    request_b.to_lane = "for_review"  # in_progress -> for_review: triggers the gate
    requests = [request_a, request_b]
    readiness = DependencyReadiness(wp_id="WP01", dependencies=(), unsatisfied=())

    # The resolver runs (and is recorded) BEFORE any completeness refusal is
    # evaluated; whether the handoff itself is ultimately accepted or refused
    # (there is no real tasks/ dir in this fixture, so the completeness
    # inference itself errors downstream of the resolver call) is irrelevant
    # to this test -- only the resolver's own kwargs matter.
    with contextlib.suppress(TransitionError, SubtaskRosterResolutionError):
        _prepare_batch_in_transaction(
            requests,
            first_feature_dir_raw=feature_dir,
            feature_dir=feature_dir,
            mission_slug=MISSION_SLUG,
            mission_id=MISSION_ID,
            from_lane=Lane.CLAIMED,
            opening_states=foundation_work_states().opening,
            lifecycle=foundation_lifecycle(),
            readiness=readiness,
        )

    assert resolver_calls, "the second request's for_review handoff must invoke the subtasks-gate resolver"
    assert resolver_calls[0]["owned"] is fact_b
