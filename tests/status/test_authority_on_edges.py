"""A lifecycle edge's ``authority`` decides the move across it (FR-017, FR-018, SC-006; Charter ADR-0097).

Driven through the public entry points ``agent tasks move-task`` and ``agent status emit`` (the
#4899 harness: a real git repository, one WP standing in ``in_progress``), and the batch doors
for an all-or-nothing batch. The Mission records the foundation software-dev whose
``* -> blocked`` transition (a ``from`` list) declares ``authority: operator``; every other
edge declares none.

Core ships no resolver, so the cases where a source answers use a test-registered one. The
Operator's rulings applied (26 Dec 2026): authority never blocks for now ("Never block for
now"), so an unavailable source or provider admits the move as asserted with a notice; a
resolver's "does not hold" refuses (``AUTHORITY_NOT_HELD``), and ``force`` does not bypass it.
Until Events 13.0.0 (WP05) the authority is shown in the move's output, not on its row.
"""

from __future__ import annotations

import contextlib
import json
import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import urllib3
import yaml
from typer.testing import CliRunner

from runtime.next.mission_definition import freeze_definition, supplied_definition, supply_definitions
from specify_cli.cli.commands.agent import status as status_cli
from specify_cli.cli.commands.agent import tasks
from specify_cli.core import authority
from specify_cli.core import charter_provider as cp
from specify_cli.core.execution_grants import supply_record
from specify_cli.status import StatusEvent, TransitionError, TransitionRequest
from specify_cli.status.models import Lane
from specify_cli.status.store import read_events
from tests._support.mission_definition import record_mission_type
from tests._support.status_seed import seed_status_event
from tests.core.test_charter_provider import _install, _Service
from tests.specify_cli.cli.commands.agent.test_tasks_move_task_cli_4899 import _PARITY_MISSION_SLUG, _build_in_review_repo

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

_FOUNDATION = Path(__file__).resolve().parents[1] / "next" / "fixtures" / "lifecycles" / "foundation"
_SCHEME = "test-deciders"
_SOURCE = f"{_SCHEME}:operators"


class _Resolver:
    """A resolver for :data:`_SCHEME` that answers as told and records what it was asked."""

    def __init__(self, answer: authority.Holding) -> None:
        self.answer = answer
        self.asked: list[tuple[str, Any, str]] = []

    def holds(self, kind: str, actor: authority.Actor, source: authority.AuthoritySource) -> authority.Holding:
        self.asked.append((kind, actor, source.uri))
        return self.answer


def _authority_definition(root: Path, edge: tuple[str, str] | None = None) -> Path:
    """The foundation software-dev with ``authority: operator`` on the transition that gives ``edge`` (default: ``[...] -> blocked``)."""
    definition = root / "supply" / "software-dev"
    shutil.copytree(_FOUNDATION / "missions" / "software-dev", definition)
    shutil.copytree(_FOUNDATION / "lifecycles", definition / "lifecycles")
    shutil.copytree(_FOUNDATION / "guards", definition / "guards")
    lifecycle = definition / "lifecycles" / "work-package.lifecycle.yaml"
    data = yaml.safe_load(lifecycle.read_text(encoding="utf-8"))
    source, target = edge if edge is not None else (None, "blocked")
    transition = next(
        item
        for item in data["transitions"]
        if item["to"] == target and (source is None or source in ([item["from"]] if isinstance(item["from"], str) else item["from"]))
    )
    transition["authority"] = "operator"
    lifecycle.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return definition


@pytest.fixture
def mission(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[Path, Path]]:
    """The #4899 repository, its WP in ``in_progress``, its Mission recording the authority definition; cwd is the repo."""
    repo, feature_dir, _sub = _build_in_review_repo(tmp_path)
    seed_status_event(
        feature_dir,
        StatusEvent(
            event_id="01SENTBACK0000000000000001",
            mission_slug=_PARITY_MISSION_SLUG,
            wp_id="WP01",
            from_lane=Lane.IN_REVIEW,
            to_lane=Lane.IN_PROGRESS,
            at="2026-09-27T12:01:00Z",
            actor="claude",
            force=True,
            reason="changes requested",
            review_ref="review-cycle://WP01/1",
            execution_mode="worktree",
        ),
    )
    supply_definitions(repo, [_authority_definition(tmp_path)], record=supply_record(trust_assets=False, actor="qa"))
    supplied = supplied_definition(repo, "software-dev")
    assert supplied is not None
    freeze_definition(supplied, feature_dir, {"source": "project", "location": ".kittify/mission-types/software-dev"})
    subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "record the definition"], cwd=repo, check=True, capture_output=True)
    monkeypatch.chdir(repo)
    yield repo, feature_dir


def _govern(repo: Path, monkeypatch: pytest.MonkeyPatch, source: str | None | Exception, *, on_unavailable: str = "refuse") -> None:
    """Make the project governed through a (fake) Charter whose activation names ``source``."""
    pointer = repo / ".kittify" / "charter" / "charter-service.json"
    pointer.parent.mkdir(parents=True, exist_ok=True)
    pointer.write_text(json.dumps({"activation_id": "proj", "revision": "r1", "on_unavailable": on_unavailable}), encoding="utf-8")
    monkeypatch.setenv(cp.URL_ENV, "http://127.0.0.1:18080")
    _install(monkeypatch, _Service(authority_source=source))


def _move(to: str, *, force: bool = False) -> Any:
    args = ["move-task", "WP01", "--to", to, "--mission", _PARITY_MISSION_SLUG, "--agent", "claude", "--no-auto-commit", "--json"]
    if force:
        args += ["--force", "--note", "forced for the test"]
    return CliRunner().invoke(tasks.app, args)


def _emit(to: str, *, force: bool = False) -> Any:
    args = ["emit", "WP01", "--to", to, "--actor", "claude", "--mission", _PARITY_MISSION_SLUG, "--json"]
    if force:
        args += ["--force", "--reason", "forced for the test"]
    return CliRunner().invoke(status_cli.app, args)


def _payload(result: Any) -> dict[str, Any]:
    payload: dict[str, Any] = json.loads(result.stdout[result.stdout.index("{") :])
    return payload


def _last_edge(feature_dir: Path) -> tuple[Lane, Lane]:
    last = read_events(feature_dir)[-1]
    return last.from_lane, last.to_lane


def test_with_no_source_named_the_move_is_admitted_as_asserted(mission: tuple[Path, Path]) -> None:
    _repo, feature_dir = mission

    result = _move("blocked")

    assert result.exit_code == 0, result.stdout
    assert _last_edge(feature_dir) == (Lane.IN_PROGRESS, Lane.BLOCKED)
    assert _payload(result)["authority"] == [{"kind": "operator", "basis": "asserted", "required_by": "the edge in_progress -> blocked"}]


def test_a_source_that_says_the_actor_holds_the_kind_admits_the_move_verified(mission: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    repo, feature_dir = mission
    _govern(repo, monkeypatch, _SOURCE)
    resolver = _Resolver(authority.Holding.HOLDS)

    with authority.resolver_registered(_SCHEME, resolver):
        result = _move("blocked")

    assert result.exit_code == 0, result.stdout
    assert _last_edge(feature_dir) == (Lane.IN_PROGRESS, Lane.BLOCKED)
    assert _payload(result)["authority"] == [{"kind": "operator", "basis": "verified", "source": _SOURCE, "required_by": "the edge in_progress -> blocked"}]
    # The resolver is asked about the kind the edge declares, for the actor as stated, against the activation's source.
    assert [(kind, uri) for kind, _actor, uri in resolver.asked] == [("operator", _SOURCE)]


@pytest.mark.parametrize("force", [False, True], ids=["unforced", "forced"])
def test_a_source_that_says_the_actor_does_not_hold_the_kind_refuses_and_writes_nothing(
    mission: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch, force: bool
) -> None:
    """Force bridges guards, not authority (ADR-0097 decision 5; Operator ruling, 26 Dec 2026)."""
    repo, feature_dir = mission
    _govern(repo, monkeypatch, _SOURCE)
    before = read_events(feature_dir)

    with authority.resolver_registered(_SCHEME, _Resolver(authority.Holding.DOES_NOT_HOLD)):
        moved = _move("blocked", force=force)
        emitted = _emit("blocked", force=force)

    assert moved.exit_code != 0
    payload = _payload(moved)
    assert payload["code"] == "invalid_transition" and payload["codes"] == [authority.AUTHORITY_NOT_HELD]
    for text in (payload["error"], _payload(emitted)["error"]):
        assert text.startswith(f"[{authority.AUTHORITY_NOT_HELD}]")
        assert "'operator'" in text and "in_progress -> blocked" in text and "claude" in text and _SOURCE in text
    assert emitted.exit_code != 0
    assert read_events(feature_dir) == before


@pytest.mark.parametrize(
    ("source", "resolver"),
    [("ldap://directory.example/ou=deciders", None), (_SOURCE, _Resolver(authority.Holding.NO_ANSWER))],
    ids=["no-resolver-for-its-scheme", "resolver-gives-no-answer"],
)
def test_a_source_that_cannot_be_queried_admits_the_move_as_asserted_with_the_notice(
    mission: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch, source: str, resolver: _Resolver | None
) -> None:
    """Never block for now (Decision Moment 01MARP9T6N420K2ANDKEMJ41ED); an edge with no authority gets no notice."""
    repo, feature_dir = mission
    _govern(repo, monkeypatch, source)

    with authority.resolver_registered(_SCHEME, resolver) if resolver is not None else contextlib.nullcontext():
        blocked = _move("blocked")
        resumed = _move("in_progress")

    assert blocked.exit_code == 0, blocked.stdout
    (decision,) = _payload(blocked)["authority"]
    assert (decision["kind"], decision["basis"], decision["notice"]["code"]) == ("operator", "asserted", authority.AUTHORITY_SOURCE_UNAVAILABLE)
    assert "source" not in decision, "the source is recorded only when it verified the decision"
    assert source in decision["notice"]["message"]
    assert resumed.exit_code == 0, resumed.stdout
    assert "authority" not in _payload(resumed), "blocked -> in_progress declares no authority"
    assert [(e.from_lane, e.to_lane) for e in read_events(feature_dir)[-2:]] == [(Lane.IN_PROGRESS, Lane.BLOCKED), (Lane.BLOCKED, Lane.IN_PROGRESS)]


def test_an_unavailable_provider_admits_the_move_as_asserted_with_its_gap_stated(mission: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    """The provider being down is not a named source being down: its own code is stated, and Core adds no refusal."""
    repo, feature_dir = mission
    _govern(repo, monkeypatch, urllib3.exceptions.ProtocolError("connection refused"), on_unavailable="refuse")

    result = _emit("blocked")

    assert result.exit_code == 0, result.stdout
    assert _last_edge(feature_dir) == (Lane.IN_PROGRESS, Lane.BLOCKED)
    (decision,) = _payload(result)["authority"]
    assert (decision["basis"], decision["notice"]["code"]) == ("asserted", "CHARTER_NO_ANSWER")


def test_a_batch_with_one_refused_edge_writes_nothing_at_the_flat_door(mission: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    """``in_progress -> planned`` declares no authority; ``planned -> blocked`` is refused, so neither is written.

    The #4899 Mission has no coordination topology, so this is the flat batch door; the
    transactional doors are driven by the coordination-topology tests below.
    """
    from specify_cli.status.emit import emit_status_transition_batch

    repo, feature_dir = mission
    _govern(repo, monkeypatch, _SOURCE)
    before = read_events(feature_dir)
    requests = [
        TransitionRequest(feature_dir=feature_dir, mission_slug=_PARITY_MISSION_SLUG, wp_id="WP01", to_lane=lane, actor="claude", repo_root=repo, reason="batch")
        for lane in ("planned", "blocked")
    ]

    with authority.resolver_registered(_SCHEME, _Resolver(authority.Holding.DOES_NOT_HOLD)), pytest.raises(TransitionError) as refused:
        emit_status_transition_batch(requests)

    assert str(refused.value).startswith(f"[{authority.AUTHORITY_NOT_HELD}]") and "planned -> blocked" in str(refused.value)
    assert read_events(feature_dir) == before


# -- the transactional doors: a Mission whose status surface is its coordination branch ----

_COORD_SLUG = "authority-coord"
_COORD_MID8 = "01KT1357"
_COORD_DIRNAME = f"{_COORD_SLUG}-{_COORD_MID8}"
_COORD_BRANCH = f"kitty/mission-{_COORD_DIRNAME}"


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout


@pytest.fixture
def coord_mission(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A Mission with a coordination branch (its status surface), recording the foundation software-dev whose
    ``claimed -> in_progress`` edge declares ``authority: operator``; WP01 stands in ``planned`` on the coordination branch.
    """
    from specify_cli.coordination.status_service import EventLogWriteContract, append_event_stream_log

    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    for key, value in (("user.email", "t@example.invalid"), ("user.name", "Test"), ("commit.gpgsign", "false")):
        _git(repo, "config", key, value)
    (repo / ".kittify").mkdir()
    feature_dir = repo / "kitty-specs" / _COORD_DIRNAME
    feature_dir.mkdir(parents=True)
    meta = {"mission_slug": _COORD_SLUG, "mission_id": f"{_COORD_MID8}000000000000000000", "mid8": _COORD_MID8, "coordination_branch": _COORD_BRANCH}
    (feature_dir / "meta.json").write_text(json.dumps(meta) + "\n", encoding="utf-8")
    definition = _authority_definition(tmp_path, edge=("claimed", "in_progress"))
    supply_definitions(repo, [definition], record=supply_record(trust_assets=False, actor="qa"))
    supplied = supplied_definition(repo, "software-dev")
    assert supplied is not None
    freeze_definition(supplied, feature_dir, {"source": "project", "location": ".kittify/mission-types/software-dev"})
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "seed mission")
    _git(repo, "branch", _COORD_BRANCH)
    seed = StatusEvent(
        event_id="01SEEDGENESIS0000000000017",
        mission_slug=_COORD_SLUG,
        mission_id=meta["mission_id"],
        wp_id="WP01",
        from_lane=Lane.GENESIS,
        to_lane=Lane.PLANNED,
        at="2026-05-31T00:00:00+00:00",
        actor="seed",
        force=False,
        reason="seed",
        execution_mode="worktree",
    )
    worktree = repo / ".worktrees" / "seed-genesis"
    _git(repo, "worktree", "add", "-q", str(worktree), _COORD_BRANCH)
    append_event_stream_log(EventLogWriteContract.coordination_transaction_append(worktree / "kitty-specs" / _COORD_DIRNAME), [seed])
    _git(worktree, "add", "kitty-specs")
    _git(worktree, "commit", "-q", "-m", "seed genesis->planned")
    _git(repo, "worktree", "remove", "-f", str(worktree))
    _govern(repo, monkeypatch, _SOURCE)
    return repo


def _coord_request(repo: Path, to_lane: str) -> TransitionRequest:
    return TransitionRequest(
        feature_dir=repo / "kitty-specs" / _COORD_DIRNAME, mission_slug=_COORD_SLUG, wp_id="WP01", to_lane=to_lane, actor="claude", repo_root=repo
    )


def _coord_log(repo: Path) -> str:
    """The status log the coordination branch holds (the status surface of this Mission)."""
    return _git(repo, "show", f"{_COORD_BRANCH}:kitty-specs/{_COORD_DIRNAME}/status.events.jsonl")


def _route_to_flat_door(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail loudly if a transactional door falls back to the flat shell: these tests are about the doors themselves."""
    from specify_cli.coordination import status_transition as st

    def refuse(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("the move fell back to the flat door")

    monkeypatch.setattr(st, "_fallback_emit_single", refuse)
    monkeypatch.setattr(st, "_fallback_emit_batch", refuse)


def test_the_transactional_single_door_refuses_an_edge_whose_authority_the_actor_does_not_hold(coord_mission: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from specify_cli.coordination.status_transition import emit_status_transition_transactional

    repo = coord_mission
    _route_to_flat_door(monkeypatch)
    claimed = emit_status_transition_transactional(_coord_request(repo, "claimed"))  # planned -> claimed declares none
    assert claimed.to_lane == Lane.CLAIMED
    before = _coord_log(repo)

    with authority.resolver_registered(_SCHEME, _Resolver(authority.Holding.DOES_NOT_HOLD)), pytest.raises(TransitionError) as refused:
        emit_status_transition_transactional(_coord_request(repo, "in_progress"))

    assert str(refused.value).startswith(f"[{authority.AUTHORITY_NOT_HELD}]") and "claimed -> in_progress" in str(refused.value)
    assert _coord_log(repo) == before


def test_the_transactional_batch_door_refuses_a_batch_with_one_refused_edge_and_writes_nothing(coord_mission: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from specify_cli.coordination.status_transition import emit_status_transition_batch_transactional

    repo = coord_mission
    _route_to_flat_door(monkeypatch)
    before = _coord_log(repo)

    with authority.resolver_registered(_SCHEME, _Resolver(authority.Holding.DOES_NOT_HOLD)), pytest.raises(TransitionError) as refused:
        emit_status_transition_batch_transactional([_coord_request(repo, "claimed"), _coord_request(repo, "in_progress")])

    assert str(refused.value).startswith(f"[{authority.AUTHORITY_NOT_HELD}]") and "claimed -> in_progress" in str(refused.value)
    assert _coord_log(repo) == before


def test_the_transactional_batch_door_admits_a_held_authority_and_writes_both_edges(coord_mission: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from specify_cli.coordination.status_transition import emit_status_transition_batch_transactional

    repo = coord_mission
    _route_to_flat_door(monkeypatch)

    with authority.resolver_registered(_SCHEME, _Resolver(authority.Holding.HOLDS)), authority.collect_decisions() as decided:
        events = emit_status_transition_batch_transactional([_coord_request(repo, "claimed"), _coord_request(repo, "in_progress")])

    assert [event.to_lane for event in events] == [Lane.CLAIMED, Lane.IN_PROGRESS]
    assert [decision.record for decision in decided] == [{"kind": "operator", "basis": "verified", "source": _SOURCE}]


def _hand_in(repo: Path, feature_dir: Path) -> None:
    """Move the in-progress WP to ``for_review`` (seeded), committed, so ``agent action review`` can claim it."""
    seed_status_event(
        feature_dir,
        StatusEvent(
            event_id="01HANDEDIN0000000000000001",
            mission_slug=_PARITY_MISSION_SLUG,
            wp_id="WP01",
            from_lane=Lane.IN_PROGRESS,
            to_lane=Lane.FOR_REVIEW,
            at="2026-09-27T12:02:00Z",
            actor="claude",
            force=True,
            reason="handed in",
            execution_mode="worktree",
        ),
    )
    subprocess.run(["git", "commit", "-qam", "hand in"], cwd=repo, check=True, capture_output=True)


def _review(agent: str = "codex") -> Any:
    from specify_cli.cli.commands.agent import workflow

    return CliRunner().invoke(workflow.app, ["review", "WP01", "--agent", agent, "--mission", _PARITY_MISSION_SLUG])


def test_agent_action_review_decides_the_review_steps_role_with_its_claim(mission: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    """``agent action review`` makes the move the ``review`` step declares, so that step's ``role`` (reviewer) decides it."""
    repo, feature_dir = mission
    _hand_in(repo, feature_dir)
    _govern(repo, monkeypatch, _SOURCE, on_unavailable="report")
    resolver = _Resolver(authority.Holding.DOES_NOT_HOLD)
    before = read_events(feature_dir)

    with authority.resolver_registered(_SCHEME, resolver):
        refused = _review()

    assert refused.exit_code == 1, refused.stdout
    output = " ".join(refused.stdout.split())
    assert f"[{authority.AUTHORITY_NOT_HELD}]" in output and "step 'review'" in output and "'reviewer'" in output
    # The role is asked about once, for the claim's actor as stated (the reviewing tool), before the edge.
    assert [(kind, uri) for kind, _actor, uri in resolver.asked] == [("reviewer", _SOURCE)]
    assert dict(resolver.asked[0][1])["tool"] == "codex"
    assert read_events(feature_dir) == before, "the review claim was refused, nothing written"


def _with_a_step_before_review(root: Path, source: str, to: str) -> Path:
    """The authority definition with a step ``reopen`` ahead of ``review``: it moves work from ``source`` to ``to`` and answers to the same verb."""
    definition = _authority_definition(root / "two-review-steps")
    path = definition / "software-dev.mission-type.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    at = next(index for index, step in enumerate(data["steps"]) if step["id"] == "review")
    review = data["steps"][at]
    data["steps"].insert(
        at, {**review, "id": "reopen", "title": "Reopen", "role": "coordinator", "work_package_moves": [{"transition": {"from": source, "to": to}}]}
    )
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return definition


@pytest.mark.parametrize(("source", "to"), [("approved", "planned"), ("for_review", "blocked")])
def test_agent_action_review_decides_the_role_of_the_step_the_work_is_at(source: str, to: str, mission: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    """Two steps answer to ``review``, also when both move work out of ``for_review``: the claim is the ``review`` step's move, so its role decides."""
    repo, feature_dir = mission
    record_mission_type(feature_dir, source=_with_a_step_before_review(repo.parent, source, to))
    _hand_in(repo, feature_dir)
    _govern(repo, monkeypatch, _SOURCE, on_unavailable="report")
    resolver = _Resolver(authority.Holding.DOES_NOT_HOLD)

    with authority.resolver_registered(_SCHEME, resolver):
        refused = _review()

    assert refused.exit_code == 1, refused.stdout
    assert "step 'review'" in " ".join(refused.stdout.split())
    assert [kind for kind, _actor, _uri in resolver.asked] == ["reviewer"]


def test_a_resume_that_makes_no_move_decides_no_step_role(mission: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    """A step's role is decided by the step's move; re-entering a review the agent already holds moves nothing, so nothing is decided."""
    repo, feature_dir = mission
    _hand_in(repo, feature_dir)
    seed_status_event(
        feature_dir,
        StatusEvent(
            event_id="01HCLAIMED0000000000000001",
            mission_slug=_PARITY_MISSION_SLUG,
            wp_id="WP01",
            from_lane=Lane.FOR_REVIEW,
            to_lane=Lane.IN_REVIEW,
            at="2026-09-27T12:03:00Z",
            actor="codex",
            force=False,
            execution_mode="worktree",
        ),
    )
    subprocess.run(["git", "commit", "-qam", "review claimed"], cwd=repo, check=True, capture_output=True)
    _govern(repo, monkeypatch, _SOURCE, on_unavailable="report")
    # The #4899 repository works on ``main``: the re-entry commits its claim annotation there.
    monkeypatch.setenv("SPEC_KITTY_ALLOW_PROTECTED_BRANCH_COMMITS", "1")
    before = read_events(feature_dir)
    resolver = _Resolver(authority.Holding.DOES_NOT_HOLD)

    with authority.resolver_registered(_SCHEME, resolver):
        resumed = _review()

    assert resumed.exit_code == 0, resumed.stdout
    assert authority.AUTHORITY_NOT_HELD not in resumed.stdout and "Authority 'reviewer'" not in resumed.stdout, resumed.stdout
    assert resolver.asked == [], "no move was made, so no authority was decided"
    assert read_events(feature_dir) == before


def test_a_step_role_decided_for_a_move_that_is_not_written_stays_pending(mission: tuple[Path, Path]) -> None:
    """The step's role is decided with its first move only once that move is written: a refused move leaves it pending."""
    from specify_cli.status.emit import emit_status_transition

    repo, feature_dir = mission
    role = authority.AuthorityRequirement("implementer", "step", "implement")

    def request(to_lane: str) -> TransitionRequest:
        return TransitionRequest(
            feature_dir=feature_dir, mission_slug=_PARITY_MISSION_SLUG, wp_id="WP01", to_lane=to_lane, actor="claude", repo_root=repo, reason="test"
        )

    with authority.acting_for_step(role) as acting:
        with pytest.raises(TransitionError):
            emit_status_transition(request("done"))  # decided, then refused by the lifecycle: nothing written
        assert acting.decision is None
        assert authority.pending_step_requirement() == role

        emit_status_transition(request("blocked"))

        assert acting.decision is not None and acting.decision.requirement == role
        assert authority.pending_step_requirement() is None


def test_a_refused_move_reports_no_decision_and_its_retry_reports_each_once(mission: tuple[Path, Path]) -> None:
    """Only a written move's decisions are reported: the refused move adds none, so its retry is not reported twice."""
    from specify_cli.status.emit import emit_status_transition

    repo, feature_dir = mission
    role = authority.AuthorityRequirement("implementer", "step", "implement")

    def request(to_lane: str) -> TransitionRequest:
        return TransitionRequest(
            feature_dir=feature_dir, mission_slug=_PARITY_MISSION_SLUG, wp_id="WP01", to_lane=to_lane, actor="claude", repo_root=repo, reason="test"
        )

    with authority.collect_decisions() as decided, authority.acting_for_step(role):
        with pytest.raises(TransitionError):
            emit_status_transition(request("done"))  # the role is decided, then the lifecycle refuses the move: nothing written
        assert decided == [], "a move that was not written reports no decision"

        emit_status_transition(request("blocked"))  # written: the step's role, then the edge's own authority

    assert [decision.requirement.kind for decision in decided] == ["implementer", "operator"]


def test_the_transactional_door_leaves_the_step_role_pending_after_a_refused_move(coord_mission: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """At the transactional door too, the role is settled only once its move is committed: a refused move leaves it pending."""
    from specify_cli.coordination.status_transition import emit_status_transition_transactional

    repo = coord_mission
    _route_to_flat_door(monkeypatch)
    role = authority.AuthorityRequirement("implementer", "step", "implement")
    before = _coord_log(repo)

    with (
        authority.resolver_registered(_SCHEME, _Resolver(authority.Holding.HOLDS)),
        authority.collect_decisions() as decided,
        authority.acting_for_step(role) as acting,
    ):
        with pytest.raises(TransitionError):
            emit_status_transition_transactional(_coord_request(repo, "done"))  # decided, then refused by the lifecycle
        assert _coord_log(repo) == before
        assert acting.decision is None and authority.pending_step_requirement() == role
        assert decided == []

        emit_status_transition_transactional(_coord_request(repo, "claimed"))

        assert acting.decision is not None and acting.decision.requirement == role
        assert authority.pending_step_requirement() is None

    assert [decision.requirement.kind for decision in decided] == ["implementer"]
