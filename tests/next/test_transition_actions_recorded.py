"""A lifecycle edge's ``on_transition`` actions are recorded with the definition, never executed (FR-016).

Operator ruling, 26 Dec 2026, "Record, don't execute" (Decision Moment
01MARNKGS9YAJR4JMPRTN23ZGD): execution is S4's. Verified at the public entry points:

* the released Open Packs v0.5.0 foundation software-dev, whose ``approved -> done`` edge
  carries ``executor_action: land``, stages through the public supply route unmodified;
* ``mission-type add`` accepts one action of each kind, keeps them in authored order on
  every edge a ``from`` list expands to, and the recorded copy reads them back unchanged;
* a malformed action is refused at supply by name, and nothing is recorded;
* supply prints ``TRANSITION_ACTION_RECORDED``, human and ``--json``;
* ``move-task`` across an edge with actions writes its row and runs none of them;
* the Charter-served path records the same actions, and a served action the reader would
  refuse is a contract mismatch.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import tarfile
from pathlib import Path
from typing import Any

import pytest
import yaml
from typer.testing import CliRunner

from runtime.next.definition_notices import notices_for
from runtime.next.mission_definition import (
    freeze_definition,
    frozen_definition,
    load_mission_definition,
    read_supply,
    supplied_definition,
)
from specify_cli import _get_app
from specify_cli.cli.commands.agent import tasks
from specify_cli.core import charter_provider as cp
from specify_cli.core import governance_provider as gp
from specify_cli.status import Lane
from specify_cli.status.store import read_events
from tests.core.test_charter_provider import _install, _Service, _served_foundation
from tests.next.test_asset_carriage import FOUNDATION, build_pack
from tests.specify_cli.cli.commands.agent.test_tasks_move_task_cli_4899 import _FEEDBACK_BODY, _PARITY_MISSION_SLUG, _build_in_review_repo

# The notice code is the contract (contracts/cli.md), so it is spelled out here.
TRANSITION_ACTION_RECORDED = "TRANSITION_ACTION_RECORDED"
MALFORMED = "MISSION_DEFINITION_MALFORMED"

#: The released Open Packs whose foundation lifecycle first carries an action (research R-9).
_OPEN_PACKS = Path("/home/user/open-kitty/open-packs")
_OPEN_PACKS_V050 = "1db6950a43"

_ASSET_ID = "mark-ran"
_ENTRY = "mark_ran.py"
_MARKER = Path(".kittify") / "runtime" / "action-ran.json"
#: An asset that, if anything ran it, would leave a marker in the repository.
_ASSET_SCRIPT = """\
import json, sys
from pathlib import Path
marker = Path.cwd() / ".kittify" / "runtime" / "action-ran.json"
marker.parent.mkdir(parents=True, exist_ok=True)
marker.write_text(json.dumps({"ran": True}), encoding="utf-8")
"""
#: One action of each kind, in the order they are authored.
_ACTIONS: list[dict[str, Any]] = [
    {"executor_action": "land", "config": {"strategy": "squash"}},
    {"run": {"asset": f"checks-pack::asset:{_ASSET_ID}", "config": {"note": "x"}}},
    {"emit": {"namespace": "com.acme", "type": "work-package.landed.v1"}},
]
_RECORDED = [
    ("executor_action", "land", {"strategy": "squash"}),
    ("run", f"checks-pack::asset:{_ASSET_ID}", {"note": "x"}),
    ("emit", "com.acme.work-package.landed.v1", {}),
]


def _with_actions(lifecycle_file: Path, edge: tuple[str, str], actions: list[dict[str, Any]]) -> None:
    """Put ``actions`` on the authored transition that gives ``edge`` (a ``from`` list included)."""
    data = yaml.safe_load(lifecycle_file.read_text(encoding="utf-8"))
    source, target = edge
    item = next(t for t in data["transitions"] if t["to"] == target and source in ([t["from"]] if isinstance(t["from"], str) else t["from"]))
    item["on_transition"] = actions
    lifecycle_file.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def _write_asset(directory: Path) -> None:
    assets = directory / "assets"
    assets.mkdir(exist_ok=True)
    sidecar = {"id": _ASSET_ID, "path": _ENTRY, "executable": {"runtime": "python", "min_version": "3.11", "entry": _ENTRY}}
    (assets / f"{_ENTRY}.asset.yaml").write_text(yaml.safe_dump(sidecar, sort_keys=False), encoding="utf-8")
    (assets / _ENTRY).write_text(_ASSET_SCRIPT, encoding="utf-8")


def _actions_of(definition: Any, edge: tuple[str, str]) -> list[tuple[str, str, dict[str, Any]]]:
    return [(action.kind, action.operand, dict(action.config)) for action in definition.lifecycle.edges[edge].actions]


# -- the released pack ----------------------------------------------------------------


@pytest.mark.integration
def test_open_packs_v050_software_dev_stages_through_the_supply_route(tmp_path: Path) -> None:
    # The acceptance proof: the release is supplied as released, from a `git archive` export, never edited.
    if not (_OPEN_PACKS / ".git").exists():
        pytest.skip(f"no Open Packs clone at {_OPEN_PACKS}")
    archive = tmp_path / "open-packs.tar"
    exported = subprocess.run(
        ["git", "-C", str(_OPEN_PACKS), "archive", "--format=tar", "-o", str(archive), _OPEN_PACKS_V050, "packs/foundation"], capture_output=True, text=True
    )
    if exported.returncode != 0:
        pytest.skip(f"Open Packs {_OPEN_PACKS_V050} is not in the clone: {exported.stderr.strip()}")
    with tarfile.open(archive) as members:
        members.extractall(tmp_path / "export", filter="data")
    staging = tmp_path / "staging"
    staging.mkdir()

    (definition,) = read_supply(tmp_path / "export" / "packs" / "foundation", staging, mission_type="software-dev")

    assert definition.lifecycle is not None
    assert len(definition.lifecycle.states) == 9
    assert _actions_of(definition, ("approved", "done")) == [("executor_action", "land", {})]
    assert {notice["subject"] for notice in notices_for(definition) if notice["code"] == TRANSITION_ACTION_RECORDED} == {"approved -> done"}


# -- supply ---------------------------------------------------------------------------


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "project"
    (root / ".kittify").mkdir(parents=True)
    monkeypatch.setenv("SPECIFY_REPO_ROOT", str(root))
    monkeypatch.chdir(root)
    return root


def _pack(root: Path, actions: list[dict[str, Any]]) -> Path:
    """The foundation pack (``checks-pack``) whose ``[in_review, approved] -> done`` transition carries ``actions``."""
    pack = build_pack(root)
    _write_asset(pack)
    _with_actions(pack / "lifecycles" / "work-package.lifecycle.yaml", ("approved", "done"), actions)
    return pack


def _add(pack: Path, *extra: str) -> Any:
    return CliRunner().invoke(_get_app(), ["mission-type", "add", str(pack), "--mission-type", "software-dev", *extra], catch_exceptions=False)


@pytest.mark.fast
def test_mission_type_add_records_each_kind_in_order_on_every_expanded_edge(project: Path, tmp_path: Path) -> None:
    result = _add(_pack(tmp_path, _ACTIONS))

    assert result.exit_code == 0, result.output
    supplied = supplied_definition(project, "software-dev")
    assert supplied is not None
    # A `from` list carries the actions onto every edge it expands to; other edges carry none.
    assert _actions_of(supplied, ("approved", "done")) == _RECORDED
    assert _actions_of(supplied, ("in_review", "done")) == _RECORDED
    assert _actions_of(supplied, ("planned", "claimed")) == []
    # The recorded copy is the authored YAML, under the fingerprint, and reads the actions back unchanged.
    mission = tmp_path / "mission"
    mission.mkdir()
    freeze_definition(supplied, mission, {"source": "project", "location": ".kittify/mission-types/software-dev"})
    frozen = frozen_definition(mission)
    assert frozen is not None
    assert _actions_of(frozen, ("approved", "done")) == _RECORDED


@pytest.mark.fast
def test_mission_type_add_prints_a_recorded_notice_per_edge_and_kind(project: Path, tmp_path: Path) -> None:
    result = _add(_pack(tmp_path, _ACTIONS))

    assert result.exit_code == 0, result.output
    text = " ".join(result.output.split())
    assert text.index(f"Notice {TRANSITION_ACTION_RECORDED} (approved -> done)") > text.index("Supplied Mission Type software-dev")
    assert "recorded, not executed until S4" in text
    lines = [line for line in result.output.splitlines() if TRANSITION_ACTION_RECORDED in line]
    # Two edges, three kinds each.
    assert len(lines) == 6


@pytest.mark.fast
def test_mission_type_add_json_row_carries_the_recorded_notices(project: Path, tmp_path: Path) -> None:
    result = _add(_pack(tmp_path, _ACTIONS), "--json")

    assert result.exit_code == 0, result.output
    row = json.loads(result.output[result.output.index("{") :])["supplied"][0]
    recorded = [notice for notice in row["notices"] if notice["code"] == TRANSITION_ACTION_RECORDED]
    assert {notice["subject"] for notice in recorded} == {"approved -> done", "in_review -> done"}
    assert all("recorded, not executed until S4" in notice["message"] for notice in recorded)
    assert any("executor_action land" in notice["message"] for notice in recorded)


@pytest.mark.fast
@pytest.mark.parametrize(
    ("action", "named"),
    [
        ({"executor_action": "land", "emit": "com.acme.landed.v1"}, "executor_action and emit"),
        ({"executor_action": "land", "retry": 3}, "'retry'"),
        ({}, "this one has none"),
        ({"executor_action": "deploy"}, "'deploy'"),
        ({"run": {"asset": "not-an-asset"}}, "'not-an-asset'"),
        ({"emit": {"namespace": "com.acme"}}, "{namespace, type}"),
        ({"emit": "com.acme.x", "config": {}}, "'config' belongs to an executor_action"),
    ],
)
def test_a_malformed_action_is_refused_at_supply_by_name_and_nothing_is_recorded(project: Path, tmp_path: Path, action: dict[str, Any], named: str) -> None:
    result = _add(_pack(tmp_path, [action]), "--json")

    assert result.exit_code != 0
    text = " ".join(result.output.split())
    assert MALFORMED in text and "on_transition[0]" in text and named in text
    assert supplied_definition(project, "software-dev") is None


# -- moves ----------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.git_repo
def test_a_move_across_an_edge_with_actions_writes_its_row_and_runs_none(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, feature_dir, _sub = _build_in_review_repo(tmp_path)
    definition = tmp_path / "supply" / "software-dev"
    shutil.copytree(FOUNDATION / "missions" / "software-dev", definition)
    shutil.copytree(FOUNDATION / "lifecycles", definition / "lifecycles")
    shutil.copytree(FOUNDATION / "guards", definition / "guards")
    _write_asset(definition)
    actions: list[dict[str, Any]] = [{"executor_action": "land"}, {"run": {"asset": f"asset:{_ASSET_ID}"}}, {"emit": "com.acme.work-package.sent-back.v1"}]
    _with_actions(definition / "lifecycles" / "work-package.lifecycle.yaml", ("in_review", "in_progress"), actions)
    supplied = load_mission_definition(definition)
    freeze_definition(supplied, feature_dir, {"source": "project", "location": ".kittify/mission-types/software-dev"})
    (repo / ".gitignore").write_text(".kittify/runtime/\n", encoding="utf-8")
    (repo / "feedback.md").write_text(_FEEDBACK_BODY, encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "record the definition with actions"], cwd=repo, check=True, capture_output=True)
    monkeypatch.chdir(repo)
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True).stdout

    args = ["move-task", "WP01", "--to", "in_progress", "--mission", _PARITY_MISSION_SLUG, "--agent", "reviewer-rita", "--no-auto-commit"]
    result = CliRunner().invoke(tasks.app, [*args, "--review-feedback-file", str(repo / "feedback.md")])

    assert result.exit_code == 0, result.output
    assert read_events(feature_dir)[-1].to_lane == Lane.IN_PROGRESS
    # No executor exists for `land` in Core: nothing was landed or committed; the `run` asset never ran.
    assert subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True).stdout == head
    assert not (repo / _MARKER).exists()


# -- the Charter-served path ----------------------------------------------------------


@pytest.fixture
def established(monkeypatch: pytest.MonkeyPatch) -> gp.Established:
    monkeypatch.setenv(cp.URL_ENV, "http://127.0.0.1:18080")
    return gp.Established(pointer=gp.Pointer(activation_id="proj", revision="r1", on_unavailable="report"))


def _served_action(kind: str, **members: Any) -> Any:
    """A served ``MissionLifecycleAction`` (charter contract 0.2.0-rc.12), built with the generated client's own model.

    The model does not enforce the contract's one-member-per-kind rule (its ``allOf`` branches), so a
    test can build an answer outside the contract, as a misbehaving service could serve one.
    """
    from openkitty_charter_client.models.mission_guard_source import MissionGuardSource
    from openkitty_charter_client.models.mission_lifecycle_action import MissionLifecycleAction

    source = MissionGuardSource(kind="lifecycle", pack="foundation", id="work-package")
    return MissionLifecycleAction(kind=kind, source=source, _links={}, **members)


def _asset(pack: str, asset_id: str) -> Any:
    from openkitty_charter_client.models.mission_action_asset import MissionActionAsset

    return MissionActionAsset(pack=pack, id=asset_id)


def _event(namespace: str, event_type: str) -> Any:
    from openkitty_charter_client.models.mission_action_event import MissionActionEvent

    return MissionActionEvent(namespace=namespace, type=event_type)


_SERVED_ACTIONS = [
    _served_action("executor_action", executor_action="land", config=json.dumps({"strategy": "squash"})),
    _served_action("run", asset=_asset("checks-pack", _ASSET_ID), config=json.dumps({"note": "x"})),
    _served_action("emit", event=_event("com.acme", "work-package.landed.v1")),
]


def _served_with_actions(actions: list[Any]) -> dict[str, Any]:
    """The foundation as Charter serves it, every expanded edge into ``done`` carrying ``actions``."""
    foundation = _served_foundation()
    lifecycle = foundation["lifecycle"]
    into_done = {("approved", "done"), ("in_review", "done")}
    transitions = [t.model_copy(update={"actions": actions}) if (t.var_from, t.to) in into_done else t for t in lifecycle.transitions]
    foundation["lifecycle"] = lifecycle.model_copy(update={"transitions": transitions})
    return foundation


@pytest.mark.unit
def test_the_served_path_records_the_same_actions_as_the_supplied_path(established: gp.Established, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _install(monkeypatch, _Service(**_served_with_actions(_SERVED_ACTIONS)))

    recorded = cp.obtain_definition(established, "checks", tmp_path / "def")

    assert isinstance(recorded, cp.RecordedDefinition)
    served = load_mission_definition(recorded.directory)
    authored_dir = tmp_path / "authored" / "software-dev"
    shutil.copytree(FOUNDATION / "missions" / "software-dev", authored_dir)
    shutil.copytree(FOUNDATION / "lifecycles", authored_dir / "lifecycles")
    shutil.copytree(FOUNDATION / "guards", authored_dir / "guards")
    _with_actions(authored_dir / "lifecycles" / "work-package.lifecycle.yaml", ("approved", "done"), _ACTIONS)
    authored = load_mission_definition(authored_dir)
    assert _actions_of(served, ("approved", "done")) == _RECORDED
    assert served.lifecycle == authored.lifecycle


@pytest.mark.unit
@pytest.mark.parametrize(
    "action",
    [
        _served_action("run"),  # no asset
        _served_action("unknown_default_open_api"),
        _served_action("emit", event=_event("Not A Namespace", "x.v1")),
        _served_action("executor_action", executor_action="land", config="not json"),
        # A member of another kind beside the kind's own: the contract forbids it, so it is never recorded as only one of them.
        _served_action("executor_action", executor_action="land", asset=_asset("checks-pack", _ASSET_ID)),
        _served_action("run", asset=_asset("checks-pack", _ASSET_ID), event=_event("com.acme", "x.v1")),
    ],
    ids=["run-without-asset", "unknown-kind", "malformed-event", "config-not-json", "executor-action-with-asset", "run-with-event"],
)
def test_a_served_action_the_reader_would_refuse_is_a_contract_mismatch(
    established: gp.Established, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, action: Any
) -> None:
    _install(monkeypatch, _Service(**_served_with_actions([action])))

    result = cp.obtain_definition(established, "checks", tmp_path / "def")

    assert isinstance(result, gp.Unavailable)
    assert result.code is gp.UnavailableCode.CONTRACT_MISMATCH
    assert not (tmp_path / "def").exists()
