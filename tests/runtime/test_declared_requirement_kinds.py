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
    # A well-formed ID of a kind the type does not declare gets its own failing reason.
    assert grammar.classify(undeclared, {undeclared}, prefixes=kinds.prefixes).reason == grammar.UNDECLARED_KIND
    assert grammar.UNDECLARED_KIND in grammar.FAILING_REASONS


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


def test_the_spec_substance_check_needs_a_row_of_each_gated_kind(tmp_path: Path) -> None:
    """ADR-0092 decision 7: the unfamiliar type (RISK gated, OBS reported) needs a RISK row; OBS alone is not enough."""
    mission_dir = _mission(tmp_path, unfamiliar_definition(tmp_path / "definition" / UNFAMILIAR_MISSION_TYPE), UNFAMILIAR_MISSION_TYPE)
    spec = mission_dir / "spec.md"
    spec.write_text("# Survey Brief\n\n- **OBS-001**: Record the water level at each site.\n", encoding="utf-8")
    assert not is_substantive(spec, "spec", mission_type=UNFAMILIAR_MISSION_TYPE)
    # Same shape, a prefix this type does not declare: no requirement row either.
    spec.write_text("# Survey Brief\n\n- **FR-001**: Flooded sites are identified.\n", encoding="utf-8")
    assert not is_substantive(spec, "spec", mission_type=UNFAMILIAR_MISSION_TYPE)
    spec.write_text("# Survey Brief\n\n- **RISK-001**: Flooded sites are identified before fieldwork.\n", encoding="utf-8")
    assert is_substantive(spec, "spec", mission_type=UNFAMILIAR_MISSION_TYPE)


def test_a_software_dev_spec_needs_an_fr_row_not_only_nfr(tmp_path: Path) -> None:
    mission_dir = _mission(tmp_path, None, "software-dev")
    record_mission_type(mission_dir, "software-dev")
    spec = mission_dir / "spec.md"
    spec.write_text("# Spec\n\n| NFR-001 | Latency | p95 under 300ms. |\n", encoding="utf-8")
    assert not is_substantive(spec, "spec")
    spec.write_text("# Spec\n\n| FR-001 | Export | Operators can export the ledger as CSV. |\n", encoding="utf-8")
    assert is_substantive(spec, "spec")


def test_a_type_with_no_gated_kind_needs_no_requirement_row(tmp_path: Path) -> None:
    """plan declares no kind, documentation gates none, and a Mission with no definition has none: no row needed."""
    body = "# Spec\n\nA plan for the quarter.\n"
    plan = _mission(tmp_path, None, "plan")
    record_mission_type(plan, "plan")
    documentation = _mission(tmp_path, None, "documentation")
    record_mission_type(documentation, "documentation")
    unrecorded = _mission(tmp_path, None, "unrecorded")
    for mission_dir in (plan, documentation, unrecorded):
        (mission_dir / "spec.md").write_text(body, encoding="utf-8")
        assert is_substantive(mission_dir / "spec.md", "spec")


def test_the_no_kinds_notice_says_whether_a_definition_was_recorded(tmp_path: Path) -> None:
    from specify_cli.requirement_mapping import NO_RECORDED_DEFINITION_NOTICE, NO_REQUIREMENT_KINDS_NOTICE

    none_declared = _mission(tmp_path, write_definition(tmp_path / "definition" / "bare", "bare", ["specify"]), "bare")
    unrecorded = _mission(tmp_path, None, "unrecorded")
    assert RequirementKinds.for_mission(none_declared).notice == NO_REQUIREMENT_KINDS_NOTICE
    assert RequirementKinds.for_mission(unrecorded).notice == NO_RECORDED_DEFINITION_NOTICE
    assert "recorded no Mission Type definition" in NO_RECORDED_DEFINITION_NOTICE
    assert SOFTWARE_DEV_KINDS.notice is None
    assert RequirementKinds.for_mission(unrecorded).with_notice(["x"]) == [NO_RECORDED_DEFINITION_NOTICE, "x"]


@pytest.mark.parametrize(("mention", "blocks"), [("SC-009", False), ("FR-009", True)])
def test_a_bare_prose_mention_blocks_for_gated_and_untracked_kinds_only(mention: str, blocks: bool) -> None:
    """software-dev: SC is reported, so its prose mention is no lost requirement; FR is gated, so it is."""
    from specify_cli.requirement_mapping import find_bare_prose_requirement_ids

    spec = f"# Spec\n\n## Functional Requirements\n\n- **FR-001**: Export.\n{mention} must also hold.\n"
    flagged = [token for candidate in find_bare_prose_requirement_ids(spec, kinds=SOFTWARE_DEV_KINDS) for token in candidate.ids]
    assert (mention in flagged) is blocks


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
        ("research", RESEARCH_KINDS, "DR, AR and QR"),
        (UNFAMILIAR_MISSION_TYPE, UNFAMILIAR_KINDS, "(RISK)"),
        ("software-dev", SOFTWARE_DEV_KINDS, "(FR)"),
    ],
)
def test_setup_plan_spec_gate_message_names_the_gated_kinds(mission_type: str, kinds: RequirementKinds, named: str) -> None:
    from specify_cli.cli.commands.agent.mission_setup_plan import _spec_gate_blocked_reason

    reason = _spec_gate_blocked_reason(mission_type, kinds)
    assert named in reason
    assert "re-supply" not in reason and "mission-type/" not in reason


def test_setup_plan_spec_gate_message_asks_only_for_the_commit_where_no_kind_is_gated() -> None:
    """No hand-edit or re-supply advice: a type that gates no kind needs no requirement row."""
    from specify_cli.cli.commands.agent.mission_setup_plan import _spec_gate_blocked_reason

    reason = _spec_gate_blocked_reason("plan", RequirementKinds())
    assert reason.endswith("Commit spec.md, then re-run setup-plan.")
    assert "requirement_kinds" not in reason and "Open Packs" not in reason


@pytest.mark.parametrize(
    ("source", "spec_body", "blocked"),
    [
        ("software-dev", "# Spec\n\n| NFR-001 | Latency | p95 under 300ms. |\n", True),
        ("software-dev", "# Spec\n\n| FR-001 | Export | Operators can export the ledger as CSV. |\n", False),
        ("plan", "# Spec\n\nA plan for the quarter.\n", False),
        (UNFAMILIAR_MISSION_TYPE, "# Survey Brief\n\nNo rows yet.\n", False),
    ],
    ids=["software-dev-nfr-only", "software-dev-fr", "plan", "unfamiliar-not-requiring-a-substantive-spec"],
)
def test_setup_plan_judges_substance_as_check_prerequisites_does(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, source: str, spec_body: str, blocked: bool
) -> None:
    """setup-plan asks for substance only where the definition declares ``requires_substantive_spec``, and then
    for a row of each gated kind (ADR-0092 decision 7) -- the same predicate check-prerequisites applies."""
    from specify_cli.cli.commands.agent import mission_setup_plan as seam

    definition = unfamiliar_definition(tmp_path / "definition" / UNFAMILIAR_MISSION_TYPE) if source == UNFAMILIAR_MISSION_TYPE else None
    mission_dir = _mission(tmp_path, definition, source)
    if definition is None:
        record_mission_type(mission_dir, source)
    (mission_dir / "meta.json").write_text(f'{{"mission_type": "{source}"}}', encoding="utf-8")
    spec = mission_dir / "spec.md"
    spec.write_text(spec_body, encoding="utf-8")
    monkeypatch.setattr("specify_cli.missions._substantive.is_committed", lambda *a, **k: True)
    monkeypatch.setattr(seam, "_evaluate_requirement_id_gate", lambda *a: (None, None))

    outcome, _ = seam._evaluate_spec_gate(spec, mission_dir, source, tmp_path, target_branch="main", current_branch="main")
    assert (outcome is not None) is blocked
    if blocked:
        assert outcome is not None
        assert "(FR)" in str(outcome.payload["blocked_reason"])


def test_research_rows_count_only_under_the_research_requirements_heading(tmp_path: Path) -> None:
    """The research section rule (main's): its gated rows are list items under "Research Requirements"."""
    mission_dir = _mission(tmp_path, None, "research")
    record_mission_type(mission_dir, "research")
    scope = (
        "# Research\n\n## Research Question & Scope\n\n**Primary Research Question**: How do teams assess evidence?\n\n"
        "**Scope**:\n- **In Scope**: Evidence assessment across three teams\n\n"
    )
    rows = "- **DR-001**: Interview ten teams.\n- **AR-001**: Synthesize interview patterns.\n- **QR-001**: Cite every claim.\n"
    spec = mission_dir / "spec.md"
    spec.write_text(scope + "## Research Requirements\n\n" + rows, encoding="utf-8")
    assert is_substantive(spec, "spec", mission_type="research")
    spec.write_text(scope + "## Notes\n\n" + rows, encoding="utf-8")
    assert not is_substantive(spec, "spec", mission_type="research")
    spec.write_text(scope + "## Research Requirements\n\n" + rows.replace("Cite every claim.", "Cite [the evidence]."), encoding="utf-8")
    assert not is_substantive(spec, "spec", mission_type="research")
