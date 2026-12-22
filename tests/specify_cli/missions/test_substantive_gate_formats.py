"""Pinning tests for the substantive spec gate and the plan judgement over real templates.

The spec gate reads requirement rows (FR rows, or the research DR/AR/QR rows
the transitional research gate asks for). The plan judgement reads only what
the Mission's recorded definition declares about ``plan.md``
(``_substantive.describe_plan_gap``; Operator answer, 21 December 2026): the
per-Mission-Type field table that once judged plans by id is retired, with its
tests (``tests/architectural/data/removed_tests.json``).

``TestNonVacuityFixtureMatrix`` keeps the NFR-005 obligation over the pinned
Open Packs definitions: a real plan passes and the unfilled scaffold fails for
every Mission Type whose definition declares ``plan.md``.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from specify_cli.missions._substantive import GAP_NO_DEFINITION, is_substantive, requirement_kinds_gap, spec_meets_its_requirement
from specify_cli.requirement_mapping import parse_requirement_ids_from_spec_md
from tests._support.mission_definition import PINNED_DEFINITIONS, record_mission_type
from tests._support.requirement_kinds import SOFTWARE_DEV_KINDS

pytestmark = [pytest.mark.unit, pytest.mark.fast]


def _research_mission(tmp_path: Path, *, recorded: bool = True) -> Path:
    """A research Mission directory, with the pinned research definition recorded in it."""
    mission_dir = tmp_path / "kitty-specs" / "research-mission"
    mission_dir.mkdir(parents=True)
    if recorded:
        record_mission_type(mission_dir, "research")
    return mission_dir


def _research_without_spec_template(directory: Path) -> Path:
    """The pinned research definition with every ``spec.md`` output's template removed."""
    import shutil

    import yaml

    shutil.copytree(PINNED_DEFINITIONS / "research", directory)
    path = directory / "research.mission-type.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    for step in data["steps"]:
        for artifact in step.get("expected_output_artifacts", []):
            if artifact.get("path_pattern") == "spec.md":
                artifact.pop("template_path", None)
    for artifact in data.get("expected_output_artifacts", []):
        if artifact.get("path_pattern") == "spec.md":
            artifact.pop("template_path", None)
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return directory


def _question_and_scope_filled() -> str:
    template = (PINNED_DEFINITIONS / "research/templates/research-spec-template.md").read_text(encoding="utf-8")
    body = template.replace("[What specific question does this research aim to answer?]", "Which process is most reliable?")
    return body.replace("[What will be investigated]", "The process in three teams")


def test_research_template_with_only_question_and_scope_filled_is_not_substantive(tmp_path: Path) -> None:
    """Requirement rows left exactly as the recorded spec template wrote them are scaffold.

    The template is read from the Mission's recorded definition
    (``<mission>/mission-type/``), never from a pack (FR-003).
    """
    spec = _research_mission(tmp_path) / "spec.md"
    spec.write_text(_question_and_scope_filled(), encoding="utf-8")
    assert not is_substantive(spec, "spec", mission_type="research")


def test_research_spec_compares_against_the_recorded_template_only(tmp_path: Path) -> None:
    """The recorded template decides which rows are scaffold; no template means no comparison.

    Same spec text in both Missions: with the research definition recorded, its
    unedited unbracketed rows (DR-002, AR-002, QR-...) match the recorded
    template and do not count; in a Mission whose recorded definition declares
    the same requirement kinds but names no spec template there is nothing to
    compare against, so those rows count as written. A Mission that recorded no
    definition cannot have its spec judged at all: the shared readiness predicate
    refuses it (#8446, ``requirement_kinds_gap``), so setup-plan asks for a
    recorded definition first. Editing one row of each kind away from the recorded
    template makes the recorded Mission's spec substantive (the positive control).
    """
    body = _question_and_scope_filled()
    recorded = _research_mission(tmp_path / "recorded") / "spec.md"
    untemplated_dir = _research_mission(tmp_path / "untemplated", recorded=False)
    record_mission_type(untemplated_dir, "research", source=_research_without_spec_template(tmp_path / "definition"))
    untemplated = untemplated_dir / "spec.md"
    unrecorded = _research_mission(tmp_path / "unrecorded", recorded=False) / "spec.md"
    for spec in (recorded, untemplated, unrecorded):
        spec.write_text(body, encoding="utf-8")

    assert not is_substantive(recorded, "spec", mission_type="research")
    assert is_substantive(untemplated, "spec", mission_type="research")
    assert requirement_kinds_gap(unrecorded.parent) == GAP_NO_DEFINITION
    assert not spec_meets_its_requirement(unrecorded, mission_type="research")

    edited = body.replace(
        "All sources MUST be documented in `research/source-register.csv`",
        "All sources MUST be documented in the team's source register",
    ).replace(
        "Methodology MUST be clearly documented and reproducible",
        "Methodology MUST be documented so a second team can repeat it",
    )
    qr_rows = [line for line in edited.splitlines() if "**QR-" in line and "[" not in line]
    assert qr_rows, "fixture setup: the recorded template carries no unbracketed QR row"
    edited = edited.replace(qr_rows[0], qr_rows[0] + " for every claim")
    recorded.write_text(edited, encoding="utf-8")
    assert is_substantive(recorded, "spec", mission_type="research")


# Real plans, one per pinned Mission Type's plan template.
_BULLETED_REAL = """# Implementation Plan

## Technical Context
- **Language/Version**: Python 3.12
- **Primary Dependencies**: typer, rich, ruamel.yaml
- **Testing**: pytest

## Constitution Check
"""

_DOCUMENTATION_BUILD_COMMANDS_ONLY = """# Implementation Plan: Docs

## Technical Context

**Documentation Framework**: Sphinx
**Languages Detected**: [NEEDS CLARIFICATION]
**Output Format**: [NEEDS CLARIFICATION]
**Hosting Platform**: [NEEDS CLARIFICATION]
**Build Commands**:

- sphinx-build -b html docs/ docs/_build/html/
"""

_RESEARCH_REAL = """# Research Plan

## Research Context

**Research Question**: Does async I/O reduce p95 latency under load?
**Research Type**: Empirical Study

## Methodology

### Research Design

**Approach**: Experiment

### Data Sources

**Keywords**: async io benchmarking, latency
**Inclusion Criteria**: peer-reviewed within 5 years

### Analysis Framework

**Coding Scheme**: thematic
"""

_PLAN_REAL = """# Plan

## Problem Decomposition

| # | Sub-problem | Cluster / bounded context | Depends on |
|---|-------------|----------------------------|------------|
| SP-1 | Split the monolith into services | Core platform | none |

## Scope — MoSCoW

- **Must**: Ship the core split
- **Should**: Add observability
- **Could**: Add tracing
- **Won't (this cut)**: Rewrite the UI

## Sequencing & Prioritisation

| Order | Sub-problem | Importance | Urgency | Rationale |
|-------|-------------|------------|---------|-----------|
| 1 | SP-1 | High | High | Blocks everything else |

## Decisions

### Decision D-1: Use a strangler fig migration

- **Context**: The monolith cannot be rewritten in one pass
- **Decision**: Route new traffic through a facade
"""

_PLAN_PRIMARY_ONLY = """# Plan

## Problem Decomposition

| # | Sub-problem | Cluster / bounded context | Depends on |
|---|-------------|----------------------------|------------|
| SP-1 | Split the monolith into services | Core platform | none |

## Scope — MoSCoW

- **Must**: [Without this, the plan fails its purpose]
- **Should**: [Important, painful to omit, but not fatal if deferred]
- **Could**: [Desirable, included only if Must/Should leave room]
- **Won't (this cut)**: [Explicitly deferred — may return in a later cut]

## Sequencing & Prioritisation

| Order | Sub-problem | Importance | Urgency | Rationale |
|-------|-------------|------------|---------|-----------|
| 1 | [SP-#] | [High/Low] | [High/Low] | [Why it goes first] |

## Decisions

### Decision D-1: [Decision title]

- **Context**: [Problem, drivers, constraints forcing this decision now]
- **Decision**: [Chosen option, stated plainly]
- **Rationale**: [Why this option wins]
- **Alternatives considered**:
  - [Alternative A] — rejected because [reason]
- **Consequences**: [Accepted trade-offs, positive and negative]
"""


def _read_template(relative_path: str) -> str:
    """A template of the pinned Open Packs definitions (Core ships none)."""
    return (PINNED_DEFINITIONS / relative_path).read_text(encoding="utf-8")


def test_research_spec_requires_question_scope_and_native_requirements(tmp_path: Path) -> None:
    from specify_cli.missions._substantive import is_substantive

    template = _read_template("research/templates/research-spec-template.md")
    record_mission_type(tmp_path, "research")
    spec = tmp_path / "spec.md"
    spec.write_text(template, encoding="utf-8")
    assert not is_substantive(spec, "spec", mission_type="research")

    populated = template.replace("[What specific question does this research aim to answer?]", "How do teams assess evidence?")
    populated = populated.replace("[What will be investigated]", "Evidence assessment across three teams")
    populated = populated.replace("Research MUST collect data from [specific sources]", "Research MUST collect data from interviews")
    populated = populated.replace("Findings MUST be synthesized into [specific output]", "Findings MUST be synthesized into a report")
    populated = populated.replace("All claims MUST be supported by cited evidence", "All claims MUST be supported by cited interviews")
    spec.write_text(populated, encoding="utf-8")
    assert is_substantive(spec, "spec", mission_type="research")
    # The same rows in a Mission whose type declares FR, NFR, C and SC are not requirements (#8389).
    software_dev = tmp_path / "software-dev"
    software_dev.mkdir()
    record_mission_type(software_dev, "software-dev")
    (software_dev / "spec.md").write_text(populated, encoding="utf-8")
    assert not is_substantive(software_dev / "spec.md", "spec", mission_type="software-dev")

    spec.write_text(populated.replace("**Scope**:", "**Other**:"), encoding="utf-8")
    assert not is_substantive(spec, "spec", mission_type="research")


_PLAN_TEMPLATES = {
    "software-dev": "software-dev/templates/plan-template.md",
    "research": "research/templates/research-plan-template.md",
    "plan": "plan/templates/plan-plan-skeleton.md",
    "documentation": "documentation/templates/documentation-plan-template.md",
}


def _judged(tmp_path: Path, mission_type: str, body: str) -> bool:
    mission_dir = tmp_path / "kitty-specs" / mission_type
    mission_dir.mkdir(parents=True)
    record_mission_type(mission_dir, mission_type)
    plan = mission_dir / "plan.md"
    plan.write_text(body, encoding="utf-8")
    return is_substantive(plan, "plan", mission_dir=mission_dir)


class TestNonVacuityFixtureMatrix:
    """NFR-005: the plan judgement can PASS and FAIL for every pinned definition that declares plan.md."""

    @pytest.mark.parametrize(
        ("mission_type", "body"),
        [
            ("software-dev", _BULLETED_REAL),
            ("research", _RESEARCH_REAL),
            ("plan", _PLAN_REAL),
            ("documentation", _DOCUMENTATION_BUILD_COMMANDS_ONLY),
        ],
    )
    def test_a_real_plan_passes(self, tmp_path: Path, mission_type: str, body: str) -> None:
        assert _judged(tmp_path, mission_type, body) is True

    @pytest.mark.parametrize("mission_type", sorted(_PLAN_TEMPLATES))
    def test_the_unfilled_scaffold_fails(self, tmp_path: Path, mission_type: str) -> None:
        assert _judged(tmp_path, mission_type, _read_template(_PLAN_TEMPLATES[mission_type])) is False

    def test_a_plan_keeping_template_placeholders_fails(self, tmp_path: Path) -> None:
        """A real first table but the template's placeholder lines kept elsewhere is incomplete."""
        assert _judged(tmp_path, "plan", _PLAN_PRIMARY_ONLY) is False

    def test_a_plan_that_is_not_a_file_is_not_accepted(self, tmp_path: Path) -> None:
        """A required plan that cannot be read as a file is never silently accepted."""
        mission_dir = tmp_path / "kitty-specs" / "m"
        mission_dir.mkdir(parents=True)
        record_mission_type(mission_dir, "software-dev")
        (mission_dir / "plan.md").mkdir()
        assert is_substantive(mission_dir / "plan.md", "plan", mission_dir=mission_dir) is False


# ---------------------------------------------------------------------------
# The live software-dev spec template's trailing ``Delivery`` /
# ``No-op passable?`` columns (+ legend + filled example) must not let the
# unfilled scaffold pass the spec-commit substantive gate, and must not add
# a phantom declared requirement id via the legend's filled example row.
# ---------------------------------------------------------------------------

_SPEC_TEMPLATE_PATH = PINNED_DEFINITIONS / "software-dev" / "templates" / "spec-template.md"


class TestSpecTemplateDeliveryLabels:
    """Reads the LIVE built-in template directly off disk (repo-root relative).

    This repository carries no ``.kittify/overrides`` mission copy (removed by
    #5128), so the built-in template is the one its own missions resolve.
    """

    def _template_text(self) -> str:
        return _SPEC_TEMPLATE_PATH.read_text(encoding="utf-8")

    def test_unfilled_scaffold_is_not_substantive(self, tmp_path: Path) -> None:
        """(1) Ratchet -- the unfilled scaffold marks itself
        ``[ratchet] · no-op passable: yes``, controlled by (2) below on the
        SAME fixture."""
        record_mission_type(tmp_path, "software-dev")
        scaffold = tmp_path / "spec.md"
        scaffold.write_text(self._template_text(), encoding="utf-8")

        assert is_substantive(scaffold, "spec") is False

    def test_scaffold_with_title_and_user_story_filled_is_substantive(self, tmp_path: Path) -> None:
        """(2) Positive control (same fixture as (1)): fill only the first FR
        row's Title/User Story -- label placeholders stay untouched -- and the
        gate must flip to True. This is what proves (1) is a real, live
        assertion and not a vacuously-always-False detector."""
        text = self._template_text()
        filled = text.replace(
            "| FR-001 | [Short title] | As a [role], I want [goal] so that [benefit]. | High | Open",
            "| FR-001 | Real title | As a user, I want a real goal so that a real benefit. | High | Open",
            1,
        )
        assert filled != text, "fixture setup: the FR-001 row text to replace was not found in the live template"

        record_mission_type(tmp_path, "software-dev")
        scaffold = tmp_path / "spec.md"
        scaffold.write_text(filled, encoding="utf-8")

        assert is_substantive(scaffold, "spec") is True

    def test_declared_id_set_is_unchanged_by_the_new_columns(self) -> None:
        """(3) The template's declared id set equals the frozen pre-existing
        set (FR-001..003, NFR-001..003, C-001..003, plus SC-001..004 -- the
        grammar-rewire mission (requirement-id-grammar-01M3NRCA, FR-003)
        makes success criteria a declared kind, and the live template
        already declares SC-001..004 in its Success Criteria section) --
        the legend's filled example (``FR-EXAMPLE``) declares nothing extra.

        Positive control on the same fixture: the example line is genuinely
        present in the template text, so the exact-set equality below is a
        real id-parser result, not a vacuous pass over a template that never
        contained the example at all.
        """
        text = self._template_text()
        assert "| FR-EXAMPLE |" in text

        declared = parse_requirement_ids_from_spec_md(text, kinds=SOFTWARE_DEV_KINDS)
        assert set(declared["all"]) == {
            "FR-001",
            "FR-002",
            "FR-003",
            "NFR-001",
            "NFR-002",
            "NFR-003",
            "C-001",
            "C-002",
            "C-003",
            "SC-001",
            "SC-002",
            "SC-003",
            "SC-004",
        }


class TestSpecGateReadsTheRequirementIdGrammar:
    """#5387: the setup-plan spec gate reads requirement ids through the shared grammar.

    Before this fix the gate carried its own ``FR-\\d{3}`` row pattern, so a
    spec whose functional requirements were all letter-suffixed (``FR-006a``)
    or wider than three digits (``FR-1001``) -- both declared ids under the
    grammar, accepted by ``finalize-tasks`` and ``map-requirements`` -- was
    judged "not substantive" at ``setup-plan``. The gate now counts a row only
    when its lead is a local id of a kind the Mission Type declares (#8389);
    these Missions record the software-dev definition.
    """

    @staticmethod
    def _spec(tmp_path: Path, body: str) -> Path:
        record_mission_type(tmp_path, "software-dev")
        path = tmp_path / "spec.md"
        path.write_text(f"# Spec\n\n## Functional Requirements\n\n{body}\n", encoding="utf-8")
        return path

    @pytest.mark.parametrize(
        "body",
        [
            "| ID | Title | Description |\n|----|-------|-------------|\n| FR-006a | Export | Operators can export the ledger as CSV. |",
            "| ID | Title | Description |\n|----|-------|-------------|\n| FR-1001 | Export | Operators can export the ledger as CSV. |",
            "| **FR-006a** | Export | Operators can export the ledger as CSV. |",
            "- **FR-006a**: Operators can export the ledger as CSV.",
            "- FR-1001: Operators can export the ledger as CSV.",
            "1. **FR-006a**: Operators can export the ledger as CSV.",
        ],
        ids=["table-suffixed", "table-four-digit", "table-bold-suffixed", "bullet-bold-suffixed", "bullet-four-digit", "numbered-suffixed"],
    )
    def test_grammar_valid_functional_ids_are_substantive(self, tmp_path: Path, body: str) -> None:
        spec = self._spec(tmp_path, body)
        # Positive control: the grammar authority declares a gated id here.
        assert parse_requirement_ids_from_spec_md(spec.read_text(encoding="utf-8"), kinds=SOFTWARE_DEV_KINDS)["gated"]
        assert is_substantive(spec, "spec") is True

    @pytest.mark.parametrize(
        "body",
        ["| NFR-001 | Latency | p95 under 300ms. |", "| SC-001 | Adoption | Ten teams use it. |", "- **C-001**: Runs offline."],
        ids=["nfr-only", "sc-only", "constraint-only"],
    )
    def test_a_row_of_a_kind_that_is_not_gated_is_not_substantive(self, tmp_path: Path, body: str) -> None:
        """#8389, ADR-0092 decision 7: a software-dev spec needs a populated row of its gated kind, FR."""
        assert is_substantive(self._spec(tmp_path, body), "spec") is False

    @pytest.mark.parametrize(
        "body",
        [
            "| DR-001 | Interviews | Interview ten operators. |",
            "| other-mission#FR-001 | Export | Operators can export the ledger as CSV. |",
            "| FR-001.1 | Export | Operators can export the ledger as CSV. |",
            "| FR-006A | Export | Operators can export the ledger as CSV. |",
            "<!--\n| FR-001 | Export | Operators can export the ledger as CSV. |\n-->",
            "- **FR-001-mandated**: Operators can export the ledger as CSV.",
        ],
        ids=["undeclared-prefix", "foreign-qualified", "dotted-tail", "uppercase-suffix", "html-commented", "compound-tail"],
    )
    def test_rows_the_grammar_does_not_declare_as_local_ids_are_not_substantive(self, tmp_path: Path, body: str) -> None:
        spec = self._spec(tmp_path, body)
        assert parse_requirement_ids_from_spec_md(spec.read_text(encoding="utf-8"), kinds=SOFTWARE_DEV_KINDS)["all"] == []
        assert is_substantive(spec, "spec") is False

    def test_suffixed_placeholder_row_stays_non_substantive(self, tmp_path: Path) -> None:
        spec = self._spec(tmp_path, "| FR-006a | [Short title] | As a [role], I want [goal] so that [benefit]. | High | Open |")
        assert is_substantive(spec, "spec") is False

    def test_bullet_separator_hyphen_still_accepted(self, tmp_path: Path) -> None:
        spec = self._spec(tmp_path, "- **FR-001** - Operators can export the ledger as CSV.")
        assert is_substantive(spec, "spec") is True
