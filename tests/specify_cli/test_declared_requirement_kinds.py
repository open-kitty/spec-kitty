"""A Mission's requirement kinds are the ones its Mission Type declares (#8389, Charter ADR-0092).

Qualification set: Open Packs v0.3.0's six Mission Types (software-dev and cave-dev:
FR gated, NFR and C untracked, SC reported; qa: FR gated; research: DR, AR and QR
gated; documentation: FR and SC untracked; plan: none) plus one definition Core has
never seen (RISK gated, OBS reported). Each case goes through a public entry point:
the spec parse, the grammar scan, the setup-plan lint and the spec substance check.
The finalize-tasks and map-requirements coverage cases live beside those commands'
own tests.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from specify_cli.missions._substantive import is_substantive
from specify_cli.requirement_mapping import RequirementKinds, grammar, parse_requirement_ids_from_spec_md
from specify_cli.requirement_mapping.lint import lint_spec_requirement_ids
from tests._support.mission_definition import UNFAMILIAR_MISSION_TYPE, record_mission_type, write_definition
from tests._support.requirement_kinds import QUALIFICATION_SET, RESEARCH_KINDS, SOFTWARE_DEV_KINDS, UNFAMILIAR_KINDS, unfamiliar_definition

pytestmark = [pytest.mark.unit, pytest.mark.fast]

#: One row of every prefix the qualification set declares, and one no type declares.
_SPEC = """# Spec

## Requirements

| ID | Requirement |
|----|-------------|
| FR-001 | A functional requirement. |
| NFR-001 | A non-functional requirement. |
| C-001 | A constraint. |
| SC-001 | A success criterion. |
| DR-001 | A data-collection requirement. |
| AR-001 | An analysis requirement. |
| QR-001 | A quality requirement. |
| RISK-001 | A risk to retire. |
| OBS-001 | An observation to record. |
| ZZ-001 | A prefix no Mission Type declares. |
"""

#: What each type's declaration makes of :data:`_SPEC`: (gated, reported, untracked).
_EXPECTED: dict[str, tuple[list[str], list[str], list[str]]] = {
    "software-dev": (["FR-001"], ["SC-001"], ["C-001", "NFR-001"]),
    "cave-dev": (["FR-001"], ["SC-001"], ["C-001", "NFR-001"]),
    "qa": (["FR-001"], [], []),
    "research": (["AR-001", "DR-001", "QR-001"], [], []),
    "documentation": ([], [], ["FR-001", "SC-001"]),
    "plan": ([], [], []),
    UNFAMILIAR_MISSION_TYPE: (["RISK-001"], ["OBS-001"], []),
}


@pytest.mark.parametrize("mission_type", sorted(_EXPECTED))
def test_declared_ids_are_grouped_by_the_coverage_each_kind_declares(mission_type: str) -> None:
    kinds = QUALIFICATION_SET[mission_type]
    declared = parse_requirement_ids_from_spec_md(_SPEC, kinds=kinds)
    gated, reported, untracked = _EXPECTED[mission_type]
    assert (declared["gated"], declared["reported"], declared["untracked"]) == (gated, reported, untracked)
    # Every declared id is of a declared kind, and nothing else is: ZZ-001 never is.
    assert sorted(declared["all"]) == sorted(gated + reported + untracked)
    assert list(declared["by_prefix"]) == [kind.prefix for kind in kinds.declared]


@pytest.mark.parametrize(
    ("kinds", "undeclared", "declared"),
    [(RESEARCH_KINDS, "FR-001", "DR-001"), (SOFTWARE_DEV_KINDS, "DR-001", "FR-001")],
    ids=["FR-in-research", "DR-in-software-dev"],
)
def test_an_undeclared_prefix_is_not_a_requirement_id(kinds: RequirementKinds, undeclared: str, declared: str) -> None:
    spec = f"- **{declared}**: Declared kind.\n- **{undeclared}**: Not a kind of this type.\n"
    assert parse_requirement_ids_from_spec_md(spec, kinds=kinds)["all"] == [declared]
    assert [str(rid) for rid in grammar.find_all(f"see {undeclared} and {declared}", spec_scan=False, prefixes=kinds.prefixes)] == [declared]
    assert grammar.classify(undeclared, {undeclared}, prefixes=kinds.prefixes).reason == grammar.MALFORMED


def test_a_type_that_declares_no_kinds_has_no_requirement_ids() -> None:
    kinds = QUALIFICATION_SET["plan"]
    assert kinds.is_empty
    assert parse_requirement_ids_from_spec_md(_SPEC, kinds=kinds)["all"] == []
    lint = lint_spec_requirement_ids(_SPEC + "\n| FR-0A1 | malformed under a type that declares FR |\n", kinds=kinds)
    assert (lint.errors, lint.warnings) == ((), ())


@pytest.mark.parametrize(
    ("kinds", "refused", "ignored"),
    [(UNFAMILIAR_KINDS, "RISK-0A1", "FR-0A1"), (SOFTWARE_DEV_KINDS, "FR-0A1", "RISK-0A1"), (RESEARCH_KINDS, "QR-0A1", "FR-0A1")],
    ids=["unfamiliar", "software-dev", "research"],
)
def test_setup_plan_lint_reads_the_declared_prefixes(kinds: RequirementKinds, refused: str, ignored: str) -> None:
    """A malformed lead of a declared kind refuses; the same shape over an undeclared prefix is plain text."""
    spec = f"# Spec\n\n| {refused} | malformed |\n| {ignored} | not a kind here |\n"
    result = lint_spec_requirement_ids(spec, kinds=kinds)
    assert [error.token for error in result.errors] == [refused]


def test_setup_plan_lint_warns_on_an_undeclared_prose_id_of_a_declared_kind_only() -> None:
    spec = "# Spec\n\n- **RISK-001**: Declared.\n\nProse cites RISK-002 and OBS-009 but also FR-003.\n"
    warned = [warning.token for warning in lint_spec_requirement_ids(spec, kinds=UNFAMILIAR_KINDS).warnings]
    assert warned == ["RISK-002", "OBS-009"]


def _mission(tmp_path: Path, source: Path | None, mission_type: str) -> Path:
    mission_dir = tmp_path / "kitty-specs" / mission_type
    mission_dir.mkdir(parents=True)
    if source is not None:
        record_mission_type(mission_dir, mission_type, source=source)
    return mission_dir


def test_the_spec_substance_check_accepts_a_row_of_any_declared_prefix(tmp_path: Path) -> None:
    mission_dir = _mission(tmp_path, unfamiliar_definition(tmp_path / "definition" / UNFAMILIAR_MISSION_TYPE), UNFAMILIAR_MISSION_TYPE)
    spec = mission_dir / "spec.md"
    spec.write_text("# Survey Brief\n\n- **OBS-001**: Record the water level at each site.\n", encoding="utf-8")
    assert is_substantive(spec, "spec", mission_type=UNFAMILIAR_MISSION_TYPE)
    # Same shape, a prefix this type does not declare: no requirement row.
    spec.write_text("# Survey Brief\n\n- **FR-001**: Record the water level at each site.\n", encoding="utf-8")
    assert not is_substantive(spec, "spec", mission_type=UNFAMILIAR_MISSION_TYPE)


def test_the_spec_substance_check_finds_no_row_where_no_kind_is_declared(tmp_path: Path) -> None:
    """No recorded definition, or one that declares no kinds: nothing in the spec is a requirement row."""
    body = "# Spec\n\n- **FR-001**: Operators can export the ledger as CSV.\n"
    none_declared = _mission(tmp_path, write_definition(tmp_path / "definition" / "bare", "bare", ["specify"]), "bare")
    unrecorded = _mission(tmp_path, None, "unrecorded")
    for mission_dir in (none_declared, unrecorded):
        (mission_dir / "spec.md").write_text(body, encoding="utf-8")
        assert RequirementKinds.for_mission(mission_dir).is_empty
        assert not is_substantive(mission_dir / "spec.md", "spec")


def test_setup_plan_requirement_id_refusal_names_the_declared_prefixes(tmp_path: Path) -> None:
    """The FR-013 refusal's remediation lists the Mission's declared prefixes, not a fixed kind list."""
    from specify_cli.cli.commands.agent.mission_setup_plan import _evaluate_requirement_id_gate

    mission_dir = _mission(tmp_path, unfamiliar_definition(tmp_path / "definition" / UNFAMILIAR_MISSION_TYPE), UNFAMILIAR_MISSION_TYPE)
    spec = mission_dir / "spec.md"
    spec.write_text("# Survey Brief\n\n| RISK-0A1 | malformed |\n", encoding="utf-8")
    outcome, _message = _evaluate_requirement_id_gate(spec, mission_dir, UNFAMILIAR_MISSION_TYPE)
    assert outcome is not None
    remediation = outcome.payload["remediation"]
    assert isinstance(remediation, list)
    assert remediation[0] == "Use one of the requirement-ID kinds this Mission Type declares: RISK or OBS."
    assert not any("FR, NFR" in line for line in remediation)


@pytest.mark.parametrize(
    ("mission_type", "kinds", "named"),
    [
        ("research", RESEARCH_KINDS, "DR, AR or QR"),
        (UNFAMILIAR_MISSION_TYPE, UNFAMILIAR_KINDS, "RISK or OBS"),
        ("software-dev", SOFTWARE_DEV_KINDS, "FR, NFR, C or SC"),
    ],
)
def test_setup_plan_spec_gate_message_names_the_declared_prefixes(mission_type: str, kinds: RequirementKinds, named: str) -> None:
    from specify_cli.cli.commands.agent.mission_setup_plan import _spec_gate_blocked_reason

    assert named in _spec_gate_blocked_reason(mission_type, kinds)


def test_setup_plan_spec_gate_message_says_when_no_kind_is_declared() -> None:
    from specify_cli.cli.commands.agent.mission_setup_plan import _spec_gate_blocked_reason

    assert "This Mission Type declares no requirement kinds" in _spec_gate_blocked_reason("plan", RequirementKinds())
