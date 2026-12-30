"""The recorded definition carries its work-package lifecycle and guards (FR-001, FR-002, NFR-001).

What is verified is the loader's contract at its public entry points
(``load_mission_definition``, ``supply_definitions``, ``frozen_definition``): a
definition that references a lifecycle in its own ``lifecycles/`` and ``guards/``
becomes a :class:`RecordedLifecycle` with expanded edges and resolved guards, and
everything this Core cannot record or run is refused by its code, naming the
field, edge or guard, with nothing supplied. Each planted refusal is an edit of the
Open Packs foundation software-dev copy, which loads unedited (the positive control).
"""

from __future__ import annotations

import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml

from runtime.next.lifecycle_definition import MissionWork, StepWork, work_package_lifecycle
from runtime.next.mission_definition import (
    SUPPLIED_DEFINITIONS_DIR,
    MissionDefinitionAlteredError,
    MissionDefinitionError,
    freeze_definition,
    frozen_definition,
    load_mission_definition,
    supply_definitions,
)
from tests._support.mission_definition import PINNED_DEFINITIONS, foundation_lifecycle, strip_lifecycle

pytestmark = pytest.mark.unit

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "lifecycles"
FOUNDATION = FIXTURES / "foundation"
RESEARCH = FIXTURES / "research-inquiry"
_LIFECYCLE = "lifecycles/work-package.lifecycle.yaml"
_DEFINITION = "software-dev.mission-type.yaml"


def _self_contained(tmp_path: Path, pack: Path = FOUNDATION, mission_type: str = "software-dev") -> Path:
    """``pack``'s ``mission_type`` as one directory that carries its lifecycle and guards."""
    directory = tmp_path / "supply" / mission_type
    shutil.copytree(pack / "missions" / mission_type, directory)
    shutil.copytree(pack / "lifecycles", directory / "lifecycles")
    shutil.copytree(pack / "guards", directory / "guards")
    return directory


def _edit(path: Path, change: Callable[[dict[str, Any]], object]) -> None:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def _step(data: dict[str, Any], step_id: str) -> dict[str, Any]:
    return next(step for step in data["steps"] if step["id"] == step_id)


def _transition(data: dict[str, Any], to: str, source: str | list[str]) -> dict[str, Any]:
    return next(item for item in data["transitions"] if item["to"] == to and item["from"] == source)


# -- the positive control ------------------------------------------------------


def test_the_foundation_software_dev_loads_with_its_lifecycle(tmp_path: Path) -> None:
    definition = load_mission_definition(_self_contained(tmp_path))
    lifecycle = definition.lifecycle

    assert lifecycle is not None
    assert (lifecycle.id, lifecycle.initial) == ("work-package", "planned")
    assert lifecycle.terminal_states == {"done", "canceled"}
    # A ``from`` list is expanded into one edge per source, each with the transition's event and guards.
    assert lifecycle.edges[("in_progress", "approved")] == lifecycle.edges[("in_review", "approved")]
    assert lifecycle.edges[("in_review", "approved")].event == "approve"
    assert [entry.ref for entry in lifecycle.edges[("in_progress", "for_review")].guards] == ["implementation-ready", "spec-kitty-pre-review"]
    assert lifecycle.edges[("in_progress", "for_review")].event is None  # authored without an event: `next`
    assert {source for source, target in lifecycle.edges if target == "canceled"} == {
        "planned",
        "claimed",
        "in_progress",
        "for_review",
        "in_review",
        "approved",
        "blocked",
    }
    assert definition.guards["spec-kitty-pre-review"].on_indeterminate == "pass"
    assert definition.guards["review-approved"].builtin == "review-approved"
    implement = definition.step("implement")
    assert implement is not None and implement.work_package_moves[0] == ("planned", "claimed")
    assert implement.completes_when == ("for_review", "in_review", "approved", "done", "canceled")
    accept = definition.step("accept")
    assert accept is not None and accept.work_package_moves == () and accept.completes_when == ("approved", "done", "canceled")
    assert definition.code_producing() is True


def test_the_recorded_copy_carries_and_fingerprints_the_lifecycle_and_guards(tmp_path: Path) -> None:
    """FR-001: the record is self-contained, and its fingerprint covers what it names beyond the definition file."""
    definition = load_mission_definition(_self_contained(tmp_path))
    feature_dir = tmp_path / "kitty-specs" / "demo"
    freeze_definition(definition, feature_dir, {"source": "supplied"})

    recorded = frozen_definition(feature_dir)

    assert recorded is not None and recorded.lifecycle == definition.lifecycle and recorded.guards == definition.guards
    lifecycle_file = feature_dir / "mission-type" / _LIFECYCLE
    lifecycle_file.write_text(lifecycle_file.read_text(encoding="utf-8").replace("event: approve", "event: accept"), encoding="utf-8")
    with pytest.raises(MissionDefinitionAlteredError):
        frozen_definition(feature_dir)


def test_a_step_renamed_definition_reads_the_same_lifecycle_and_moves(tmp_path: Path) -> None:
    """US2: no step id carries meaning; ``build`` and ``inspect`` declare what ``implement`` and ``review`` did."""
    renamed = load_mission_definition(_self_contained(tmp_path / "r", mission_type="renamed-dev"))
    original = load_mission_definition(_self_contained(tmp_path / "o"))

    assert renamed.lifecycle == original.lifecycle
    assert [step.id for step in renamed.steps if step.work_package_moves] == ["build", "inspect"]
    assert [step.work_package_moves for step in renamed.steps if step.work_package_moves] == [
        step.work_package_moves for step in original.steps if step.work_package_moves
    ]
    assert renamed.code_producing() is True


def test_a_star_source_expands_to_every_non_terminal_state_but_the_target(tmp_path: Path) -> None:
    directory = _self_contained(tmp_path)
    listed = load_mission_definition(directory).lifecycle

    _edit(directory / _LIFECYCLE, lambda data: next(item for item in data["transitions"] if item["to"] == "canceled").update({"from": "*"}))

    starred = load_mission_definition(directory).lifecycle
    assert listed is not None and starred is not None
    assert starred.edges == listed.edges


def test_added_guards_are_appended_to_the_lifecycles_own(tmp_path: Path) -> None:
    directory = _self_contained(tmp_path)
    added = {"transition": {"from": "planned", "to": "claimed"}, "guard": [{"ref": "review-ref", "blocking": False}]}
    _edit(directory / _DEFINITION, lambda data: data["work_package_lifecycle"].update(add_guards=[added]))

    lifecycle = load_mission_definition(directory).lifecycle

    assert lifecycle is not None
    assert [(entry.ref, entry.blocking) for entry in lifecycle.edges[("planned", "claimed")].guards] == [("dependency-ready", True), ("review-ref", False)]


def test_an_edge_authority_is_carried_onto_every_edge_its_transition_gives(tmp_path: Path) -> None:
    directory = _self_contained(tmp_path)
    _edit(directory / _LIFECYCLE, lambda data: _transition(data, "canceled", _CANCEL_SOURCES).update({"from": "*", "authority": "operator"}))

    lifecycle = load_mission_definition(directory).lifecycle

    assert lifecycle is not None
    required = {edge for edge, declared in lifecycle.edges.items() if declared.authority == "operator"}
    assert required == {(state.id, "canceled") for state in lifecycle.states if not state.terminal}
    assert all(declared.authority is None for edge, declared in lifecycle.edges.items() if edge not in required)


def test_added_guards_keep_the_edges_actions_and_authority(tmp_path: Path) -> None:
    """``add_guards`` appends guards only: what else the edge declares stays on it."""
    directory = _self_contained(tmp_path)
    _edit(
        directory / _LIFECYCLE,
        lambda data: _transition(data, "claimed", "planned").update(
            authority="implementer", on_transition=[{"emit": {"namespace": "com.acme", "type": "claimed.v1"}}]
        ),
    )
    added = {"transition": {"from": "planned", "to": "claimed"}, "guard": [{"ref": "review-ref", "blocking": False}]}
    _edit(directory / _DEFINITION, lambda data: data["work_package_lifecycle"].update(add_guards=[added]))

    lifecycle = load_mission_definition(directory).lifecycle

    assert lifecycle is not None
    edge = lifecycle.edges[("planned", "claimed")]
    assert [entry.ref for entry in edge.guards] == ["dependency-ready", "review-ref"]
    assert edge.authority == "implementer"
    assert [(action.kind, action.operand) for action in edge.actions] == [("emit", "com.acme.claimed.v1")]


@pytest.mark.parametrize("token", ["operator", "release-manager", "a1", "generic-steward", "generic", "Operator", "re--viewer", "-x", "x" * 65])
def test_the_authority_the_reader_accepts_is_the_role_token_the_packs_contract_accepts(tmp_path: Path, token: str) -> None:
    """The reader and packs rc.7's ``lifecycle.schema.json`` (vendored, ``RoleToken``) agree on every token."""
    import json

    import jsonschema

    schema_path = Path(__file__).resolve().parents[1] / "_support" / "fixtures" / "charter_contract_packs" / "lifecycle.schema.json"
    role_token = json.loads(schema_path.read_text(encoding="utf-8"))["$defs"]["RoleToken"]
    contract_accepts = jsonschema.Draft202012Validator(role_token).is_valid(token)
    directory = _self_contained(tmp_path)
    _edit(directory / _LIFECYCLE, lambda data: _transition(data, "canceled", _CANCEL_SOURCES).update(authority=token))

    refusal: str | None = None
    try:
        load_mission_definition(directory)
    except MissionDefinitionError as refused:
        refusal = refused.error_code

    assert (refusal is None) is contract_accepts
    assert refusal in (None, "MISSION_DEFINITION_MALFORMED")


def test_a_qualified_reference_resolves_to_the_bare_id_file(tmp_path: Path) -> None:
    """``<pack>::lifecycle:<id>`` and ``<pack>::guard:<id>`` are accepted when the bare-id file exists."""
    directory = _self_contained(tmp_path)
    _edit(directory / _DEFINITION, lambda data: data["work_package_lifecycle"].update(lifecycle="foundation::lifecycle:work-package"))
    # Every use of the id is qualified alike: a bare id beside a qualified one could name two packs (see the planted refusals).
    for to, source in (("claimed", "planned"), ("in_progress", "claimed")):
        _edit(directory / _LIFECYCLE, lambda data, to=to, source=source: _transition(data, to, source)["guard"][0].update(ref="foundation::guard:dependency-ready"))

    lifecycle = load_mission_definition(directory).lifecycle

    assert lifecycle is not None and lifecycle.id == "work-package"
    assert [entry.ref for entry in lifecycle.edges[("planned", "claimed")].guards] == ["dependency-ready"]


def test_a_guard_config_is_checked_against_its_schema(tmp_path: Path) -> None:
    directory = _self_contained(tmp_path)
    schema = {"type": "object", "additionalProperties": False, "properties": {"min": {"type": "integer", "minimum": 1}}}
    _edit(directory / "guards/review-ref.guard.yaml", lambda data: data.update(config_schema=schema))
    _edit(directory / _LIFECYCLE, lambda data: _transition(data, "planned", "approved")["guard"][0].update(config={"min": 2}))

    lifecycle = load_mission_definition(directory).lifecycle

    assert lifecycle is not None and lifecycle.edges[("approved", "planned")].guards[0].config == {"min": 2}


# -- planted refusals (NFR-001) ------------------------------------------------

Plant = Callable[[Path], None]


def _in_lifecycle(change: Callable[[dict[str, Any]], object]) -> Plant:
    return lambda directory: _edit(directory / _LIFECYCLE, change)


def _in_definition(change: Callable[[dict[str, Any]], object]) -> Plant:
    return lambda directory: _edit(directory / _DEFINITION, change)


def _in_guard(guard: str, change: Callable[[dict[str, Any]], object]) -> Plant:
    return lambda directory: _edit(directory / "guards" / f"{guard}.guard.yaml", change)


def _with_asset(guard: str, implemented_by: str, executable: dict[str, Any]) -> Plant:
    """``guard`` implemented by the asset ``review-ref-check``, carried in ``assets/`` with ``executable``."""

    def plant(directory: Path) -> None:
        _edit(directory / "guards" / f"{guard}.guard.yaml", lambda data: data.update(implemented_by=implemented_by))
        assets = directory / "assets"
        assets.mkdir(exist_ok=True)
        entry = str(executable["entry"])
        (assets / entry).write_text("print('{}')\n", encoding="utf-8")
        sidecar = {"id": "review-ref-check", "path": entry, "executable": executable}
        (assets / f"{entry}.asset.yaml").write_text(yaml.safe_dump(sidecar), encoding="utf-8")

    return plant


def _both(*plants: Plant) -> Plant:
    def plant(directory: Path) -> None:
        for each in plants:
            each(directory)

    return plant


def _add_transition(item: dict[str, Any]) -> Callable[[dict[str, Any]], object]:
    return lambda data: data["transitions"].append(item)


def _rename_state(old: str, new: str) -> Callable[[dict[str, Any]], object]:
    def change(data: dict[str, Any]) -> None:
        text = yaml.safe_dump(data, sort_keys=False).replace(f": {old}\n", f": {new}\n").replace(f"- {old}\n", f"- {new}\n")
        data.clear()
        data.update(yaml.safe_load(text))

    return change


#: Open Packs v0.6.0's foundation config of ``review-independent`` on its approving edges.
_INDEPENDENCE_CONFIG: dict[str, Any] = {
    "separation": [["role"], ["profile", "tool"]],
    "reviewer_events": ["start_review", "approve"],
    "implementer_events": ["claim", "start", "next"],
    "since_events": ["reset"],
}


def _with_review_independent(config: dict[str, Any] | None, **guard: Any) -> Plant:
    """Carry a ``builtin:review-independent`` guard and name it on ``in_review -> approved`` with *config*."""

    def plant(directory: Path) -> None:
        body = {"schema_version": "1.0", "id": "review-independent", "interface": "guard/1", "implemented_by": "builtin:review-independent", **guard}
        (directory / "guards" / "review-independent.guard.yaml").write_text(yaml.safe_dump(body), encoding="utf-8")
        entry: dict[str, Any] = {"ref": "review-independent"} if config is None else {"ref": "review-independent", "config": config}
        _edit(directory / _LIFECYCLE, lambda data: _transition(data, "approved", ["in_progress", "in_review"]).setdefault("guard", []).append(entry))

    return plant


_STEP_GUARD = [{"to": "plan", "guard": [{"ref": "dependency-ready"}]}]
_CANCEL_SOURCES = ["planned", "claimed", "in_progress", "for_review", "in_review", "approved", "blocked"]
_REVIEW_REF_SCHEMA = {"type": "object", "properties": {"note": {"type": "string", "pattern": "^(?=x)"}}}
_PLANTED: dict[str, tuple[Plant, str, str]] = {
    "state outside Events 12": (
        _both(_in_lifecycle(_rename_state("blocked", "parked")), _in_definition(_rename_state("blocked", "parked"))),
        "LIFECYCLE_NOT_RECORDABLE",
        "'parked'",
    ),
    "incorporation other than excluded": (
        _in_lifecycle(lambda data: next(state for state in data["states"] if state["id"] == "canceled").update(incorporation="included")),
        "MISSION_DEFINITION_MALFORMED",
        "'incorporation' must be 'excluded'",
    ),
    "a landing edge into a state that excludes its work": (
        _in_lifecycle(
            lambda data: (
                next(state for state in data["states"] if state["id"] == "done").update(incorporation="excluded"),
                _transition(data, "done", ["in_review", "approved"]).update(on_transition=[{"executor_action": "land"}]),
            )
        ),
        "MISSION_DEFINITION_MALFORMED",
        "in_review -> done lands",
    ),
    "initial other than planned": (_in_lifecycle(lambda data: data.update(initial="claimed")), "LIFECYCLE_NOT_RECORDABLE", "'claimed'"),
    # An edge Events 12 cannot record unforced is refused at the move, not at supply (Operator
    # ruling, 25 Dec 2026): tests/status/test_recorded_lifecycle_legality.py.
    "unknown builtin": (_in_guard("review-ref", lambda data: data.update(implemented_by="builtin:coffee-ready")), "GUARD_BUILTIN_UNKNOWN", "builtin:coffee-ready"),
    # An asset guard loads (FR-006); one whose carried asset cannot run as declared is refused by name.
    "asset guard whose runtime this Core does not run": (
        _with_asset("review-ref", "asset:review-ref-check", {"runtime": "node", "min_version": "20", "entry": "check.js"}),
        "GUARD_ASSET_MALFORMED",
        "'node'",
    ),
    "asset guard of another pack whose min_version is not a version": (
        _with_asset("review-ref", "other::asset:review-ref-check", {"runtime": "python", "min_version": "latest", "entry": "check.py"}),
        "GUARD_ASSET_MALFORMED",
        "'latest'",
    ),
    "lifecycle file absent": (lambda directory: shutil.rmtree(directory / "lifecycles"), "LIFECYCLE_REFERENCE_UNRESOLVED", "'work-package'"),
    "guard file absent": (lambda directory: (directory / "guards/review-ref.guard.yaml").unlink(), "LIFECYCLE_REFERENCE_UNRESOLVED", "'review-ref'"),
    "one guard id from two packs": (
        _in_lifecycle(
            lambda data: (
                _transition(data, "claimed", "planned")["guard"][0].update(ref="a::guard:dependency-ready"),
                _transition(data, "in_progress", "claimed")["guard"][0].update(ref="b::guard:dependency-ready"),
            )
        ),
        "LIFECYCLE_REFERENCE_UNRESOLVED",
        "'dependency-ready'",
    ),
    "one guard id bare and qualified": (
        _in_lifecycle(lambda data: _transition(data, "claimed", "planned")["guard"][0].update(ref="a::guard:dependency-ready")),
        "LIFECYCLE_REFERENCE_UNRESOLVED",
        "'dependency-ready'",
    ),
    "moves with no lifecycle": (_in_definition(lambda data: data.pop("work_package_lifecycle")), "WORK_PACKAGE_LIFECYCLE_MISSING", "work_package_moves"),
    "initial not a state": (_in_lifecycle(lambda data: data.update(initial="nowhere")), "LIFECYCLE_INITIAL_NOT_A_STATE", "'nowhere'"),
    "transition to an undeclared state": (_in_lifecycle(_add_transition({"from": "planned", "to": "nowhere"})), "LIFECYCLE_STATE_UNKNOWN", "'nowhere'"),
    "completes_when names an undeclared state": (
        _in_definition(lambda data: _step(data, "review")["completes_when"]["work_packages_in"].append("merged")),
        "LIFECYCLE_STATE_UNKNOWN",
        "'merged'",
    ),
    "a terminal state with an exit": (_in_lifecycle(_add_transition({"from": "done", "to": "planned"})), "LIFECYCLE_TERMINAL_HAS_EXIT", "done -> planned"),
    "two transitions on one edge": (
        _in_lifecycle(_add_transition({"from": "planned", "to": "claimed", "event": "grab"})),
        "LIFECYCLE_EDGE_AMBIGUOUS",
        "planned -> claimed",
    ),
    "a move whose edge was removed": (
        _in_lifecycle(lambda data: data["transitions"].remove(_transition(data, "planned", "in_review"))),
        "LIFECYCLE_EDGE_UNKNOWN",
        "in_review -> planned",
    ),
    "added guards on a non-edge": (
        _in_definition(
            lambda data: data["work_package_lifecycle"].update(add_guards=[{"transition": {"from": "planned", "to": "done"}, "guard": [{"ref": "review-ref"}]}])
        ),
        "LIFECYCLE_EDGE_UNKNOWN",
        "planned -> done",
    ),
    "config the schema rejects": (
        _both(
            _in_guard("review-ref", lambda data: data.update(config_schema={"type": "object", "properties": {"min": {"type": "integer"}}})),
            _in_lifecycle(lambda data: _transition(data, "planned", "approved")["guard"][0].update(config={"min": "two"})),
        ),
        "GUARD_CONFIG_INVALID",
        "'review-ref'",
    ),
    "config for a guard with no schema": (
        _in_lifecycle(lambda data: _transition(data, "planned", "approved")["guard"][0].update(config={"min": 1})),
        "GUARD_CONFIG_INVALID",
        "declares no config_schema",
    ),
    # packs contract 0.1.0-rc.8: builtin:review-independent's config schema is the contract's, never the guard file's.
    "review-independent guard that declares a config_schema": (
        _with_review_independent(_INDEPENDENCE_CONFIG, config_schema={"type": "object"}),
        "GUARD_CONFIG_INVALID",
        "declares no 'config_schema'",
    ),
    "review-independent entry that states no config": (_with_review_independent(None), "GUARD_CONFIG_INVALID", "'separation' is a required property"),
    "review-independent separation over an unknown dimension": (
        _with_review_independent({**_INDEPENDENCE_CONFIG, "separation": [["role"], ["model"]]}),
        "GUARD_CONFIG_INVALID",
        "'model'",
    ),
    "review-independent naming an event no transition is taken on": (
        _with_review_independent({**_INDEPENDENCE_CONFIG, "implementer_events": ["claim", "strat", "next"]}),
        "GUARD_CONFIG_INVALID",
        "'strat'",
    ),
    "config schema with a reference": (_in_guard("review-ref", lambda data: data.update(config_schema={"$ref": "#/x"})), "GUARD_CONFIG_INVALID", "'$ref'"),
    "config schema pattern RE2 refuses": (_in_guard("review-ref", lambda data: data.update(config_schema=_REVIEW_REF_SCHEMA)), "GUARD_CONFIG_INVALID", "RE2"),
    "step transition guarded by a work-package guard": (
        _in_definition(lambda data: _step(data, "specify").update(transitions=_STEP_GUARD)),
        "GUARD_NOT_APPLICABLE_TO_STEP",
        "'dependency-ready'",
    ),
    # An edge's authority is a role token of packs rc.7's lifecycle.schema.json (ADR-0097 decision 2).
    "authority the reserved generic role": (
        _in_lifecycle(lambda data: _transition(data, "canceled", _CANCEL_SOURCES).update(authority="generic")),
        "MISSION_DEFINITION_MALFORMED",
        "'generic'",
    ),
    "authority not a role token": (
        _in_lifecycle(lambda data: _transition(data, "canceled", _CANCEL_SOURCES).update(authority="Operator")),
        "MISSION_DEFINITION_MALFORMED",
        "'Operator'",
    ),
    "unknown key in the lifecycle file": (_in_lifecycle(lambda data: data.update(on_enter="x")), "MISSION_DEFINITION_UNSUPPORTED_FIELD", "'on_enter'"),
    "unknown key in work_package_lifecycle": (
        _in_definition(lambda data: data["work_package_lifecycle"].update(moves=[])),
        "MISSION_DEFINITION_UNSUPPORTED_FIELD",
        "'moves'",
    ),
}


@pytest.mark.parametrize("planted", sorted(_PLANTED))
def test_what_core_cannot_execute_is_refused_by_name_and_nothing_is_supplied(tmp_path: Path, planted: str) -> None:
    plant, code, named = _PLANTED[planted]
    directory = _self_contained(tmp_path)
    plant(directory)
    project = tmp_path / "project"
    (project / ".kittify").mkdir(parents=True)

    with pytest.raises(MissionDefinitionError) as loaded:
        load_mission_definition(directory)
    with pytest.raises(MissionDefinitionError) as supplied:
        supply_definitions(project, [directory])

    assert loaded.value.error_code == code, str(loaded.value)
    assert named in str(loaded.value)
    assert supplied.value.error_code == code
    assert not any((project / SUPPLIED_DEFINITIONS_DIR).glob("*")), "a refused supply placed nothing"


def test_a_review_independent_entry_loads_with_the_contracts_config(tmp_path: Path) -> None:
    """The guard declares no config_schema; its entry's config, ``next`` included, is checked against the contract's."""
    directory = _self_contained(tmp_path)
    _with_review_independent(_INDEPENDENCE_CONFIG)(directory)

    definition = load_mission_definition(directory)

    assert definition.lifecycle is not None
    entries = definition.lifecycle.edges[("in_review", "approved")].guards
    assert [entry.config for entry in entries if entry.ref == "review-independent"] == [_INDEPENDENCE_CONFIG]
    assert definition.guards["review-independent"].config_schema is None


def _without_descriptions(node: object) -> object:
    if isinstance(node, dict):
        return {key: _without_descriptions(value) for key, value in node.items() if key not in {"description", "title", "$id"}}
    if isinstance(node, list):
        return [_without_descriptions(item) for item in node]
    return node


def test_cores_review_independent_config_schema_is_the_packs_contracts() -> None:
    """Core checks entries against its copy of the contract's schema; the copy must equal the vendored rc.8 file."""
    import json

    from runtime.next.lifecycle_definition import REVIEW_INDEPENDENT_CONFIG_SCHEMA

    vendored = Path(__file__).resolve().parents[1] / "_support" / "fixtures" / "charter_contract_packs" / "builtin-review-independent.config.schema.json"

    assert _without_descriptions(json.loads(vendored.read_text(encoding="utf-8"))) == json.loads(json.dumps(REVIEW_INDEPENDENT_CONFIG_SCHEMA))


def test_the_research_inquiry_specimen_is_not_recordable(tmp_path: Path) -> None:
    """C-005: its states are not ones Events 12 records, so it is refused before its asset guards are judged."""
    directory = _self_contained(tmp_path, RESEARCH, "architectural-research")

    with pytest.raises(MissionDefinitionError) as refused:
        load_mission_definition(directory)

    assert refused.value.error_code == "LIFECYCLE_NOT_RECORDABLE"
    assert "'proposed'" in str(refused.value)


# -- absence means none (FR-005) -------------------------------------------------


def test_the_pinned_software_dev_runs_under_its_recorded_lifecycle() -> None:
    """The released software-dev authors the foundation ``work-package`` lifecycle, and that decides its moves."""
    definition = load_mission_definition(PINNED_DEFINITIONS / "software-dev")

    assert definition.lifecycle is not None
    assert definition.lifecycle.id == "work-package"
    assert work_package_lifecycle(definition) is definition.lifecycle
    assert definition.code_producing()


@pytest.mark.parametrize("mission_type", ["software-dev", "research", "plan", "documentation"])
def test_a_definition_without_a_lifecycle_has_no_work_packages(mission_type: str, tmp_path: Path) -> None:
    """No step id selects a lifecycle: with the declaration removed, even software-dev's ``implement`` has none."""
    directory = strip_lifecycle(Path(shutil.copytree(PINNED_DEFINITIONS / mission_type, tmp_path / mission_type)), mission_type)
    definition = load_mission_definition(directory)

    assert work_package_lifecycle(definition) is None
    assert not definition.code_producing()


_TWO_REVIEW_STEPS = MissionWork(
    lifecycle=foundation_lifecycle(),
    steps=(
        StepWork(id="implement", moves=(("planned", "claimed"), ("claimed", "in_progress"), ("in_progress", "for_review"))),
        StepWork(id="reopen", moves=(("approved", "in_progress"),)),
        StepWork(id="review", moves=(("for_review", "in_review"), ("in_review", "approved")), completes_when=("approved",)),
    ),
)


@pytest.mark.parametrize(
    ("verb", "state", "step"),
    [
        ("implement", "planned", "implement"),
        ("implement", "for_review", "implement"),
        ("review", "for_review", "review"),
        ("review", "in_review", "review"),
        ("review", "approved", "reopen"),
        ("review", "blocked", "reopen"),
        ("review", None, "reopen"),
    ],
)
def test_a_verb_performs_the_step_the_work_package_stands_at(verb: str, state: str | None, step: str) -> None:
    """Of the steps that answer to one verb, the standing decides; one that no step touches, or that is unknown, names the first."""
    performed = _TWO_REVIEW_STEPS.step_performed(verb, state)

    assert performed is not None and performed.id == step


def test_no_step_answers_to_a_verb_without_moves() -> None:
    assert MissionWork(lifecycle=None, steps=(StepWork(id="write"),)).step_performed("review", None) is None
