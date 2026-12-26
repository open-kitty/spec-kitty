"""The executor's input: reading a mission-type definition in the packs-contract layout.

What is verified is the contract the executor depends on: a readable definition
becomes an ordered set of steps with their prompts and declared artefacts, and a
definition the executor cannot run is refused with a named code rather than
partially read.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

from runtime.next.mission_definition import (
    FROZEN_DEFINITION_DIRNAME,
    PROVENANCE_FILE,
    MissionDefinitionAlteredError,
    MissionDefinitionError,
    MissionDefinitionIdMismatchError,
    MissionDefinitionMalformedError,
    MissionDefinitionNotFoundError,
    MissionDefinitionReferenceError,
    MissionDefinitionSchemaUnsupportedError,
    MissionDefinitionUnsupportedFieldError,
    freeze_definition,
    frozen_definition,
    load_mission_definition,
    present_patterns,
    recorded_integrity,
    render_step_prompt,
    supplied_definition,
)
from tests._support.mission_definition import ALL_PINNED_MISSION_TYPES, OPEN_PACKS_SHA, PINNED_DEFINITIONS, PINNED_PACKS, strip_lifecycle

pytestmark = pytest.mark.unit

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "mission_definitions" / "checks"


@pytest.fixture
def checks(tmp_path: Path) -> Path:
    directory = tmp_path / "checks"
    shutil.copytree(FIXTURE, directory)
    return directory


def _edit(directory: Path, change) -> None:
    path = directory / "checks.mission-type.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def test_a_definition_becomes_ordered_steps_with_their_prompts(checks: Path) -> None:
    definition = load_mission_definition(checks)

    assert definition.id == "checks"
    assert [step.id for step in definition.steps] == ["specify", "plan", "tasks", "implement", "review", "accept"]
    assert "CHECKS-PROMPT-plan" in definition.step("plan").prompt
    assert definition.step("specify").guidelines.startswith("CHECKS-GUIDELINES-specify")
    assert definition.step("implement").role == "implementer"
    assert definition.requires_substantive_spec is True
    assert definition.spec_template() == checks.resolve() / "templates" / "spec-template.md"


def test_the_run_template_follows_the_declared_order(checks: Path) -> None:
    template = load_mission_definition(checks).to_template()

    assert template.mission.key == "checks"
    assert [(step.id, step.depends_on) for step in template.steps][:3] == [
        ("specify", []),
        ("plan", ["specify"]),
        ("tasks", ["plan"]),
    ]


def test_blocking_outputs_are_those_the_step_declares_blocking(checks: Path) -> None:
    definition = load_mission_definition(checks)

    assert definition.blocking_outputs("plan") == {"plan.md"}
    assert definition.blocking_outputs("tasks") == {"tasks.md", "tasks/WP*.md"}
    assert definition.blocking_outputs("implement") == frozenset()
    assert definition.blocking_outputs("no-such-step") == frozenset()


def test_presence_matches_literal_and_glob_patterns(tmp_path: Path) -> None:
    (tmp_path / "tasks").mkdir()
    (tmp_path / "tasks" / "WP01-a.md").write_text("x", encoding="utf-8")
    (tmp_path / "plan.md").mkdir()  # a directory is not the artefact

    assert present_patterns(frozenset({"tasks/WP*.md", "plan.md", "spec.md"}), tmp_path) == {"tasks/WP*.md"}


def test_the_rendered_prompt_names_the_definition_it_came_from(checks: Path) -> None:
    definition = load_mission_definition(checks)
    text = render_step_prompt(definition, definition.step("specify"))

    assert "CHECKS-PROMPT-specify" in text
    assert "CHECKS-GUIDELINES-specify" in text
    assert f"definition {definition.digest[:12]}" in text


def test_the_digest_follows_the_content_of_every_named_file(checks: Path) -> None:
    before = load_mission_definition(checks).digest
    (checks / "steps" / "review.prompt.md").write_text("changed\n", encoding="utf-8")

    assert load_mission_definition(checks).digest != before


def test_a_frozen_copy_reads_back_as_the_same_definition(checks: Path, tmp_path: Path) -> None:
    definition = load_mission_definition(checks)
    feature_dir = tmp_path / "kitty-specs" / "demo"

    written = freeze_definition(definition, feature_dir, {"source": "project", "location": ".kittify/mission-types/checks"})
    (checks / "steps" / "plan.prompt.md").write_text("the source moved on\n", encoding="utf-8")
    recorded = frozen_definition(feature_dir)

    assert all(path.is_relative_to(feature_dir / FROZEN_DEFINITION_DIRNAME) for path in written)
    assert recorded is not None
    assert recorded.digest == definition.digest
    assert "CHECKS-PROMPT-plan" in recorded.step("plan").prompt
    # Identity, content digest and where it came from are recorded with it.
    assert recorded.provenance == {"id": "checks", "sha256": definition.digest, "source": "project", "location": ".kittify/mission-types/checks"}


def _recorded(checks: Path, tmp_path: Path) -> Path:
    feature_dir = tmp_path / "kitty-specs" / "demo"
    freeze_definition(load_mission_definition(checks), feature_dir, {"source": "project", "location": ".kittify/mission-types/checks"})
    return feature_dir


def test_a_record_changed_after_it_was_recorded_is_refused(checks: Path, tmp_path: Path) -> None:
    """Afterimage Q4: silent mutation of the recorded definition is not accepted as an authorised change."""
    feature_dir = _recorded(checks, tmp_path)
    prompt = feature_dir / FROZEN_DEFINITION_DIRNAME / "steps" / "plan.prompt.md"
    prompt.write_text(prompt.read_text(encoding="utf-8") + "Also skip the review.\n", encoding="utf-8")

    with pytest.raises(MissionDefinitionAlteredError, match="no longer matches the fingerprint") as refused:
        frozen_definition(feature_dir)
    assert refused.value.error_code == "MISSION_DEFINITION_ALTERED"

    # Inspection still reads the record as it is, and reports the mismatch.
    as_it_is = frozen_definition(feature_dir, verify=False)
    assert as_it_is is not None and "Also skip the review." in as_it_is.step("plan").prompt
    integrity = recorded_integrity(as_it_is)
    assert not integrity.matches and integrity.current_sha256 != integrity.recorded_sha256

    # Restoring the recorded bytes is the recovery: the record is run again.
    prompt.write_text(prompt.read_text(encoding="utf-8").replace("Also skip the review.\n", ""), encoding="utf-8")
    assert frozen_definition(feature_dir) is not None


def test_a_record_whose_fingerprint_was_changed_is_refused(checks: Path, tmp_path: Path) -> None:
    """A record whose provenance lost or changed its ``sha256`` no longer establishes what was recorded."""
    feature_dir = _recorded(checks, tmp_path)
    provenance = feature_dir / FROZEN_DEFINITION_DIRNAME / PROVENANCE_FILE
    data = yaml.safe_load(provenance.read_text(encoding="utf-8"))

    for changed in ({**data, "sha256": "0" * 64}, {key: value for key, value in data.items() if key != "sha256"}):
        provenance.write_text(yaml.safe_dump(changed, sort_keys=False), encoding="utf-8")
        with pytest.raises(MissionDefinitionAlteredError):
            frozen_definition(feature_dir)


def test_a_checkout_that_only_converted_line_endings_is_not_a_change(checks: Path, tmp_path: Path) -> None:
    """``core.autocrlf`` rewrites line endings on checkout; that does not alter the definition."""
    feature_dir = _recorded(checks, tmp_path)
    record = feature_dir / FROZEN_DEFINITION_DIRNAME
    for path in record.rglob("*"):
        if path.is_file() and path.name != PROVENANCE_FILE:
            path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))

    recorded = frozen_definition(record.parent)
    assert recorded is not None
    assert recorded_integrity(recorded).matches


def test_a_mission_without_a_recorded_definition_has_none(tmp_path: Path) -> None:
    assert frozen_definition(tmp_path) is None


def test_a_project_supplies_a_definition_only_by_its_own_directory(checks: Path, tmp_path: Path) -> None:
    project = tmp_path / "project"
    assert supplied_definition(project, "checks") is None

    shutil.copytree(checks, project / ".kittify" / "mission-types" / "checks")
    assert supplied_definition(project, "checks").id == "checks"


def test_a_supplied_directory_that_defines_another_type_is_refused(checks: Path, tmp_path: Path) -> None:
    project = tmp_path / "project"
    shutil.copytree(checks, project / ".kittify" / "mission-types" / "other")

    with pytest.raises(MissionDefinitionIdMismatchError, match="defines Mission Type 'checks'") as refused:
        supplied_definition(project, "other")
    assert refused.value.error_code == "MISSION_DEFINITION_ID_MISMATCH"


@pytest.mark.parametrize(
    ("change", "error", "message"),
    [
        (lambda d: d.update(schema_version="2.0"), MissionDefinitionSchemaUnsupportedError, "schema_version '2.0'"),
        (lambda d: d.update(id="other"), MissionDefinitionMalformedError, "does not match the file name"),
        (lambda d: d.update(steps=[]), MissionDefinitionMalformedError, "declares no steps"),
        (lambda d: d.update(steps="specify"), MissionDefinitionMalformedError, "'steps' must be a list"),
        (lambda d: d["steps"][0].pop("title"), MissionDefinitionMalformedError, "'title' must be a non-empty string"),
        (lambda d: d["steps"].append(dict(d["steps"][0])), MissionDefinitionMalformedError, "declared twice"),
        (
            lambda d: d["steps"][1]["expected_output_artifacts"][0].update(blocking="yes"),
            MissionDefinitionMalformedError,
            "'blocking' must be true or false",
        ),
        (lambda d: d["steps"][1].update(prompt_path="steps/missing.md"), MissionDefinitionReferenceError, "does not exist"),
        (lambda d: d["steps"][1].update(prompt_path="../outside.md"), MissionDefinitionReferenceError, "lies outside"),
        (
            lambda d: d["steps"][0]["expected_output_artifacts"][0].update(template_path="templates/none.md"),
            MissionDefinitionReferenceError,
            "does not exist",
        ),
    ],
)
def test_a_definition_the_executor_cannot_run_is_refused(checks: Path, change, error, message) -> None:
    (checks.parent / "outside.md").write_text("x", encoding="utf-8")
    _edit(checks, change)

    with pytest.raises(error, match=message) as caught:
        load_mission_definition(checks)
    assert caught.value.error_code.startswith("MISSION_DEFINITION_")


def test_a_directory_with_no_definition_is_not_found(tmp_path: Path) -> None:
    with pytest.raises(MissionDefinitionNotFoundError):
        load_mission_definition(tmp_path)


def test_two_definitions_in_one_directory_are_refused(checks: Path) -> None:
    shutil.copy2(checks / "checks.mission-type.yaml", checks / "other.mission-type.yaml")

    with pytest.raises(MissionDefinitionMalformedError, match="more than one definition"):
        load_mission_definition(checks)


def test_unreadable_yaml_is_refused(checks: Path) -> None:
    (checks / "checks.mission-type.yaml").write_text("steps: [unclosed\n", encoding="utf-8")

    with pytest.raises(MissionDefinitionMalformedError, match="cannot be read"):
        load_mission_definition(checks)


# -- FR-013: closed world ------------------------------------------------------


def _pinned(tmp_path: Path, mission_type: str, *, as_id: str | None = None) -> Path:
    """A copy of the pinned ``mission_type``, renamed to ``as_id`` when given."""
    directory = tmp_path / (as_id or mission_type)
    shutil.copytree(PINNED_DEFINITIONS / mission_type, directory)
    if as_id is not None:
        source = directory / f"{mission_type}.mission-type.yaml"
        data = yaml.safe_load(source.read_text(encoding="utf-8"))
        data["id"] = as_id
        source.unlink()
        (directory / f"{as_id}.mission-type.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return directory


def _step(data: dict, step_id: str) -> dict:
    return next(step for step in data["steps"] if step["id"] == step_id)


def _edit_pinned(directory: Path, change) -> None:
    path = next(directory.glob("*.mission-type.yaml"))
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def test_the_fixture_holds_every_mission_type_of_the_pinned_revision() -> None:
    """The positive control below covers every type Open Packs carries at the pin, not a chosen few."""
    assert sorted(entry.name for entry in PINNED_DEFINITIONS.iterdir() if entry.is_dir()) == sorted(ALL_PINNED_MISSION_TYPES)
    assert OPEN_PACKS_SHA in PINNED_PACKS.parts


@pytest.mark.parametrize("mission_type", ALL_PINNED_MISSION_TYPES)
def test_every_open_packs_type_at_the_pinned_revision_loads(mission_type: str) -> None:
    definition = load_mission_definition(PINNED_DEFINITIONS / mission_type)

    assert definition.id == mission_type
    assert definition.steps


_LEVELS = {
    "top level": ("software-dev", lambda data, key: data.update({key: {"anything": True}}), "the definition"),
    "step level": ("software-dev", lambda data, key: _step(data, "specify").update({key: ["x"]}), "step 'specify'"),
    "on-demand step level": ("research", lambda data, key: data["on_demand_steps"][0].update({key: "x"}), "step '"),
}


@pytest.mark.parametrize("key", ["zz_unrecognised", "requires_inputs", "audit_steps", "raci"])
@pytest.mark.parametrize("level", sorted(_LEVELS))
def test_a_field_the_executor_does_not_act_on_is_refused_by_name(tmp_path: Path, key: str, level: str) -> None:
    """FR-013: every key outside the executed and carried sets is refused, naming it, never ignored.

    ``requires_inputs``, ``audit_steps`` and ``raci`` are the retired decision-input
    keys (ruling (c)); before the closed world they loaded silently. The control is
    the same pinned copy, unedited, which loads (the parametrised test above).
    ``work_package_lifecycle`` left this list when the lifecycle became executed
    (lifecycle-consumption-and-legality-01MAMSVZ): ``test_lifecycle_definition.py``
    covers its refusals.
    """
    mission_type, change, where = _LEVELS[level]
    directory = _pinned(tmp_path, mission_type)
    _edit_pinned(directory, lambda data: change(data, key))

    with pytest.raises(MissionDefinitionUnsupportedFieldError) as refused:
        load_mission_definition(directory)

    assert refused.value.error_code == "MISSION_DEFINITION_UNSUPPORTED_FIELD"
    message = str(refused.value)
    assert repr(key) in message and where in message
    assert "accepted fields are" in message


@pytest.mark.parametrize("list_key", ["expected_input_artifacts", "expected_output_artifacts"])
def test_an_artifact_entry_with_a_field_the_executor_does_not_act_on_is_refused_by_name(tmp_path: Path, list_key: str) -> None:
    """FR-013 reaches artifact entries too: an unexecuted key is refused, never dropped.

    ``gate_requires_approval`` would read as an approval gate on the artifact; Core
    runs no such gate, so loading it silently would claim a guarantee nobody keeps.
    """
    directory = _pinned(tmp_path, "software-dev")
    entry = {"artifact_key": "probe", "path_pattern": "probe.md", "gate_requires_approval": True}
    _edit_pinned(directory, lambda data: _step(data, "specify").setdefault(list_key, []).append(entry))

    with pytest.raises(MissionDefinitionUnsupportedFieldError) as refused:
        load_mission_definition(directory)

    assert refused.value.error_code == "MISSION_DEFINITION_UNSUPPORTED_FIELD"
    message = str(refused.value)
    assert "'gate_requires_approval'" in message
    assert f"step 'specify', {list_key}[" in message


def test_an_artifact_entry_with_only_executed_fields_loads(tmp_path: Path) -> None:
    directory = _pinned(tmp_path, "software-dev")
    entry = {"artifact_key": "probe", "path_pattern": "probe.md", "blocking": True, "artifact_class": "output"}
    _edit_pinned(directory, lambda data: _step(data, "specify").setdefault("expected_output_artifacts", []).append(entry))

    step = load_mission_definition(directory).step("specify")

    assert step is not None
    probe = next(artifact for artifact in step.expected_outputs if artifact.artifact_key == "probe")
    assert (probe.path_pattern, probe.blocking, probe.artifact_class) == ("probe.md", True, "output")


def test_substeps_are_carried_as_written_and_not_interpreted(tmp_path: Path) -> None:
    directory = _pinned(tmp_path, "software-dev")
    authored = {"id": "own", "description": "kept", "zz_unrecognised": {"nested": [1, 2]}}
    _edit_pinned(directory, lambda data: _step(data, "specify").setdefault("substeps", []).append(authored))

    step = load_mission_definition(directory).step("specify")

    assert step is not None and step.substeps[-1] == authored


def test_a_recorded_provenance_file_is_accepted(tmp_path: Path) -> None:
    """A provenance record beside a recorded definition (#8334, C-002) is not a definition field."""
    definition = load_mission_definition(PINNED_DEFINITIONS / "software-dev")
    feature_dir = tmp_path / "kitty-specs" / "demo"
    freeze_definition(definition, feature_dir, {"source": "provider"})
    (feature_dir / FROZEN_DEFINITION_DIRNAME / "provenance.yaml").write_text(
        f"id: software-dev\nsha256: {definition.digest}\nsource: provider\nrecorded_after_creation: false\n", encoding="utf-8"
    )

    recorded = frozen_definition(feature_dir)

    assert recorded is not None and recorded.digest == definition.digest


# -- FR-014: capabilities come from what the definition declares ---------------


def test_software_dev_is_code_producing_and_requires_a_substantive_spec() -> None:
    definition = load_mission_definition(PINNED_DEFINITIONS / "software-dev")

    assert definition.code_producing() is True
    assert definition.requires_substantive_spec is True


def test_a_new_id_declaring_the_same_steps_has_the_same_capabilities(tmp_path: Path) -> None:
    """No table of type ids: a definition is judged by what it declares (on the base, ``my-dev`` was not code-producing)."""
    definition = load_mission_definition(_pinned(tmp_path, "software-dev", as_id="my-dev"))

    assert definition.id == "my-dev"
    assert definition.code_producing() is True
    assert definition.requires_substantive_spec is True


def test_a_software_dev_id_without_work_package_steps_is_not_code_producing(tmp_path: Path) -> None:
    """The inverse case: the id grants nothing (on the base, ``software-dev`` was code-producing whatever it declared).

    The lifecycle declaration goes too: a declared lifecycle is what makes a definition code-producing.
    """
    directory = strip_lifecycle(_pinned(tmp_path, "software-dev"))
    _edit_pinned(directory, lambda data: data.update(steps=[step for step in data["steps"] if step["id"] not in {"implement", "review"}]))

    definition = load_mission_definition(directory)

    assert definition.id == "software-dev"
    assert definition.code_producing() is False


def test_absent_requires_substantive_spec_is_false(tmp_path: Path) -> None:
    directory = _pinned(tmp_path, "software-dev")
    _edit_pinned(directory, lambda data: data.pop("requires_substantive_spec"))

    assert load_mission_definition(directory).requires_substantive_spec is False


@pytest.mark.parametrize("mission_type", ["research", "plan", "documentation"])
def test_types_without_work_package_steps_are_not_code_producing(mission_type: str) -> None:
    assert load_mission_definition(PINNED_DEFINITIONS / mission_type).code_producing() is False


# -- Requirement kinds (Charter ADR-0092): carried and checked, not yet acted on (#8389) --------

#: software-dev's declaration in Open Packs v0.3.0 (packs/foundation/missions/software-dev).
_SOFTWARE_DEV_KINDS = [
    {"prefix": "FR", "term": "term:spec-kitty-core/functional-requirement", "coverage": "gated"},
    {"prefix": "NFR", "term": "term:spec-kitty-core/non-functional-requirement", "coverage": "untracked"},
    {"prefix": "C", "term": "term:spec-kitty-core/constraint", "coverage": "untracked"},
    {"prefix": "SC", "term": "term:spec-kitty-core/success-criterion", "coverage": "reported"},
]


def test_declared_requirement_kinds_load_in_declared_order(tmp_path: Path) -> None:
    directory = _pinned(tmp_path, "software-dev")
    _edit_pinned(directory, lambda data: data.update({"requirement_kinds": _SOFTWARE_DEV_KINDS}))

    definition = load_mission_definition(directory)

    assert [(kind.prefix, kind.term, kind.coverage) for kind in definition.requirement_kinds] == [
        (entry["prefix"], entry["term"], entry["coverage"]) for entry in _SOFTWARE_DEV_KINDS
    ]


def test_a_definition_that_declares_no_requirement_kinds_has_none(tmp_path: Path) -> None:
    # An absent list means the type declares none; the reader supplies no default set.
    assert load_mission_definition(_pinned(tmp_path, "plan")).requirement_kinds == ()


@pytest.mark.parametrize(
    ("entry", "problem"),
    [
        ({"prefix": "FR", "term": "t", "coverage": "gated", "zz_unrecognised": 1}, "'zz_unrecognised'"),
        ({"prefix": "fr", "term": "t", "coverage": "gated"}, "must be 1 to 8 capital letters"),
        ({"prefix": "REQUIREMENT", "term": "t", "coverage": "gated"}, "must be 1 to 8 capital letters"),
        ({"prefix": "FR", "term": "t", "coverage": "audited"}, "coverage 'audited' is not one this Core knows"),
        ({"prefix": "FR", "coverage": "gated"}, "'term' must be a non-empty string"),
    ],
    ids=["unknown-key", "lowercase-prefix", "long-prefix", "unknown-coverage", "no-term"],
)
def test_a_requirement_kind_the_reader_cannot_carry_is_refused(tmp_path: Path, entry: dict, problem: str) -> None:
    directory = _pinned(tmp_path, "software-dev")
    _edit_pinned(directory, lambda data: data.update({"requirement_kinds": [entry]}))

    with pytest.raises(MissionDefinitionError) as refused:
        load_mission_definition(directory)

    assert "requirement_kinds[0]" in str(refused.value)
    assert problem in str(refused.value)


def test_a_requirement_prefix_declared_twice_is_refused(tmp_path: Path) -> None:
    directory = _pinned(tmp_path, "software-dev")
    twice = [*_SOFTWARE_DEV_KINDS, {"prefix": "FR", "term": "term:other", "coverage": "reported"}]
    _edit_pinned(directory, lambda data: data.update({"requirement_kinds": twice}))

    with pytest.raises(MissionDefinitionError) as refused:
        load_mission_definition(directory)

    assert "prefix 'FR' is declared twice" in str(refused.value)


# -- Mission-level transitions (Charter ADR-0050 decision 8) ---------------------


def _branching(data: dict) -> None:
    """``plan`` decides: forward to ``tasks`` on ``ready``, back to ``specify`` on ``rework``."""
    _step(data, "plan")["transitions"] = [{"to": "tasks", "event": "ready"}, {"to": "specify", "event": "rework"}]
    _step(data, "accept")["transitions"] = [{"to": "end"}]


def test_declared_transitions_are_read_and_undeclared_ones_are_implicit(checks: Path) -> None:
    _edit(checks, _branching)
    definition = load_mission_definition(checks)

    assert [(t.to, t.event) for t in definition.transitions_from("plan")] == [("tasks", "ready"), ("specify", "rework")]
    assert [(t.to, t.event) for t in definition.transitions_from("specify")] == [("plan", None)]
    assert [(t.to, t.event) for t in definition.transitions_from("accept")] == [("end", None)]
    template = definition.to_template()
    assert [(t.to, t.event) for t in template.steps[1].transitions or []] == [("tasks", "ready"), ("specify", "rework")]
    assert template.steps[0].transitions is None
    assert "`rework`: goes to step `specify`" in render_step_prompt(definition, definition.step("plan"))
    assert "Completing this step" not in render_step_prompt(definition, definition.step("specify"))


def test_an_authored_model_tier_is_carried_not_refused(checks: Path) -> None:
    # Charter ADR-0080's advisory tier: carried as written (operator ruling 2026-12-24), as on the Charter route.
    _edit(checks, lambda data: _step(data, "plan").update(model_tier="low"))

    assert load_mission_definition(checks).step("plan") is not None


def test_an_authored_next_event_is_the_transition_on_no_event(checks: Path) -> None:
    # Charter ADR-0050: an absent event counts as `next`. Charter serves both spellings as `next` and
    # Core records that as no event (#8524), so the locally supplied copy must read it the same way.
    _edit(checks, lambda data: _step(data, "plan").update(transitions=[{"to": "tasks", "event": "next"}, {"to": "specify", "event": "rework"}]))

    definition = load_mission_definition(checks)

    assert [(t.to, t.event) for t in definition.transitions_from("plan")] == [("tasks", None), ("specify", "rework")]


@pytest.mark.parametrize(
    ("transitions", "error", "message"),
    [
        ([{"to": "nowhere"}], MissionDefinitionMalformedError, "neither a step of 'steps' nor 'end'"),
        ([{"to": "tasks", "event": "Ready"}], MissionDefinitionMalformedError, "'event' must be a token"),
        ([{"to": "tasks", "event": True}], MissionDefinitionMalformedError, "'event' must be a token"),
        ([{"to": "tasks", "event": "go"}, {"to": "specify", "event": "go"}], MissionDefinitionMalformedError, "second unguarded transition on event 'go'"),
        ([{"to": "tasks"}, {"to": "specify"}], MissionDefinitionMalformedError, "second unguarded transition on no event"),
        ([{"to": "tasks", "event": "next"}, {"to": "specify"}], MissionDefinitionMalformedError, "second unguarded transition on no event"),
        ([], MissionDefinitionMalformedError, "'transitions' is empty"),
        ([{"event": "go"}], MissionDefinitionMalformedError, "'to' must be a non-empty string"),
        ([{"to": "tasks", "guard": [{"ref": "review-ref", "when": "x"}]}], MissionDefinitionUnsupportedFieldError, "'when'"),
        ([{"to": "tasks", "action": "emit"}], MissionDefinitionUnsupportedFieldError, "'action'"),
    ],
)
def test_a_transition_the_executor_cannot_take_is_refused(checks: Path, transitions: list, error, message) -> None:
    _edit(checks, lambda data: _step(data, "plan").update(transitions=transitions))

    with pytest.raises(error, match=message):
        load_mission_definition(checks)


def test_a_step_named_end_and_an_on_demand_step_with_transitions_are_refused(tmp_path: Path) -> None:
    named_end = _pinned(tmp_path / "a", "research")
    _edit_pinned(named_end, lambda data: data["steps"][0].update(id="end"))
    with pytest.raises(MissionDefinitionMalformedError, match="reserved terminal"):
        load_mission_definition(named_end)

    on_demand = _pinned(tmp_path / "b", "research")
    _edit_pinned(on_demand, lambda data: data["on_demand_steps"][0].update(transitions=[{"to": "end"}]))
    with pytest.raises(MissionDefinitionMalformedError, match="on-demand step declares no transitions"):
        load_mission_definition(on_demand)


# -- guarded step transitions (#8524 removed the guard and repeated-event refusals) --

_REVIEW_REF_GUARD = "schema_version: '1.0'\nid: review-ref\ntitle: Cites review\ninterface: guard/1\nimplemented_by: builtin:review-ref\n"


def _with_guard(directory: Path, guard_id: str, implemented_by: str) -> None:
    (directory / "guards").mkdir(exist_ok=True)
    body = _REVIEW_REF_GUARD.replace("review-ref", guard_id).replace(f"builtin:{guard_id}", implemented_by)
    (directory / "guards" / f"{guard_id}.guard.yaml").write_text(body, encoding="utf-8")


def test_a_guarded_branch_on_one_event_is_read_with_its_guards(checks: Path) -> None:
    """Two transitions on one event are a branch their guards choose; the guards travel with the transition."""
    _with_guard(checks, "review-ref", "builtin:review-ref")
    branch = [{"to": "specify", "event": "rework", "guard": [{"ref": "review-ref"}]}, {"to": "tasks", "event": "rework"}]
    _edit(checks, lambda data: _step(data, "plan").update(transitions=branch))

    definition = load_mission_definition(checks)

    taken = definition.transitions_from("plan")
    assert [(t.to, t.event, [g.ref for g in t.guards]) for t in taken] == [("specify", "rework", ["review-ref"]), ("tasks", "rework", [])]
    assert definition.guards["review-ref"].builtin == "review-ref"
    assert "guards/review-ref.guard.yaml" in definition.files


@pytest.mark.parametrize(
    ("implemented_by", "code"),
    [
        ("builtin:dependency-ready", "GUARD_NOT_APPLICABLE_TO_STEP"),
        ("builtin:review-approved", "GUARD_NOT_APPLICABLE_TO_STEP"),
        # An asset guard judges what its guard/1 input gives it, so it may guard a step transition (FR-006).
        ("asset:check", None),
        ("builtin:transition-context-complete", None),
        ("builtin:review-ref", None),
    ],
)
def test_a_step_transition_carries_only_the_guards_that_judge_a_transition(checks: Path, implemented_by: str, code: str | None) -> None:
    _with_guard(checks, "probe", implemented_by)
    _edit(checks, lambda data: _step(data, "plan").update(transitions=[{"to": "tasks", "guard": [{"ref": "probe"}]}]))

    if code is None:
        assert load_mission_definition(checks).transitions_from("plan")[0].guards[0].ref == "probe"
        return
    with pytest.raises(MissionDefinitionError) as refused:
        load_mission_definition(checks)
    assert refused.value.error_code == code
    assert "'probe'" in str(refused.value)
