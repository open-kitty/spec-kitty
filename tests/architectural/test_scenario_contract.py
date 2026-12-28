"""Per-PR contract check for the CLI acceptance scenarios (no JDK needed).

Runs ``scripts/ci/scenario_contract.py`` over the real ``tests/scenarios`` tree against the
real Java step definitions, and over broken fixtures (one rule each) to prove every rule can
fail. The step vocabulary is read from the Java sources; nothing here duplicates it.

Also checks, per ADR 2026-10-15-1, the ownership rules: ``.github/CODEOWNERS`` gives the
scenarios to QA and core together and the runner to core, resolved with the last-matching-rule
semantics of ``codeowners_check.py`` of the pinned ``contract-tools`` extra (reused, not
re-implemented; ``make sync-services`` fetches it, #6915).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from runtime.next._tmp_namespace import SPEC_KITTY_PROMPT_NAMESPACE
from scripts.ci import scenario_contract as contract
from specify_cli.review.pre_review_gate import GATE_LOCK_DIRECTORY
from tests.contract._loader import load_tool
from tests.pinned_service_assets import contract_tools_dir

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).parent / "fixtures" / "scenarios"
FIXTURE_FEATURES = FIXTURES / "features"
FIXTURE_STEPS = FIXTURES / "steps"
REAL_FEATURES = REPO_ROOT / "tests" / "scenarios"
REAL_STEPS = REPO_ROOT / "acceptance-jvm" / "src" / "test" / "java"


@pytest.fixture(scope="module")
def fixture_defs():
    defs, problems = contract.load_step_definitions(FIXTURE_STEPS)
    assert problems == []
    return defs


def _codes(problems, severity="error"):
    return sorted(p.code for p in problems if p.severity == severity)


EXPECTED_ERRORS = {
    "parse_error.feature": ["PARSE_ERROR"],
    "no_steps.feature": ["NO_STEPS"],
    "no_scenarios.feature": ["NO_SCENARIOS"],
    "bad_promise.feature": ["BAD_PROMISE_ID"],
    "duplicate_promise.feature": ["DUPLICATE_PROMISE"],
    "wip_missing_owner.feature": ["WIP_MISSING_OWNER"],
    "wip_missing_since.feature": ["WIP_MISSING_SINCE"],
    "bad_wip_since.feature": ["BAD_WIP_SINCE"],
    "bad_wip_owner.feature": ["BAD_WIP_OWNER"],
    "bad_defect.feature": ["BAD_DEFECT"],
    "bad_qa.feature": ["BAD_QA_REF"],
    "unknown_prefixed_tag.feature": ["UNKNOWN_PREFIXED_TAG"],
    "bad_bare_tag.feature": ["BAD_BARE_TAG"],
    "unbound_step.feature": ["UNBOUND_STEP"],
    "ambiguous_step.feature": ["AMBIGUOUS_STEP"],
    "outline_unbound.feature": ["UNBOUND_STEP"],
    "outline_no_examples.feature": ["NO_EXAMPLES"],
}


@pytest.mark.parametrize("name,codes", sorted(EXPECTED_ERRORS.items()))
def test_each_broken_fixture_reports_its_rule(name, codes, fixture_defs):
    problems = contract.check_feature_file(FIXTURE_FEATURES / name, fixture_defs)
    assert _codes(problems) == codes


@pytest.mark.parametrize("name", ["wip_unbound.feature", "manual_unbound.feature"])
def test_non_gating_unbound_steps_are_information_only(name, fixture_defs):
    problems = contract.check_feature_file(FIXTURE_FEATURES / name, fixture_defs)
    assert _codes(problems) == []
    assert _codes(problems, "info") == ["UNBOUND_STEP"]


def test_valid_fixture_is_clean(fixture_defs):
    assert contract.check_feature_file(FIXTURE_FEATURES / "valid.feature", fixture_defs) == []


def test_unsupported_expressions_are_reported_with_their_source():
    problems = contract.load_step_definitions(FIXTURES / "steps_unsupported")[1]
    assert _codes(problems) == ["UNSUPPORTED_EXPRESSION"] * 3
    assert all(Path(p.file).name == "BadSteps.java" and p.line > 0 for p in problems)


def test_fixture_tree_reports_every_broken_file(fixture_defs):
    problems = contract.check_tree(FIXTURE_FEATURES, FIXTURE_STEPS)
    broken = {Path(p.file).name for p in problems if p.severity == "error"}
    assert broken == set(EXPECTED_ERRORS)


def test_real_tree_is_non_empty_and_clean():
    features = sorted(REAL_FEATURES.rglob("*.feature"))
    assert features, "tests/scenarios has no .feature files"
    problems = contract.check_tree(REAL_FEATURES, REAL_STEPS)
    assert _codes(problems) == [], contract.format_problems(problems)


def test_real_step_vocabulary_is_read_from_java():
    defs, problems = contract.load_step_definitions(REAL_STEPS)
    assert problems == []
    expressions = {d.expression for d in defs}
    assert "the command succeeds" in expressions
    assert "I run {string}" in expressions


def test_cli_exit_codes(capsys):
    bad = contract.main(["--features", str(FIXTURE_FEATURES), "--steps", str(FIXTURE_STEPS)])
    assert bad == 1
    assert "UNBOUND_STEP" in capsys.readouterr().out
    good = contract.main(["--features", str(REAL_FEATURES), "--steps", str(REAL_STEPS)])
    assert good == 0


# --- ownership (ADR 2026-10-15-1, decision 1) ----------------------------------------------------

CODEOWNERS = REPO_ROOT / ".github" / "CODEOWNERS"
SHARED_OWNERS = ("@stijn-dejongh", "@kentonium3", "@Ivan-Melck")
ENGINEERING_OWNERS = ("@stijn-dejongh",)
EXPECTED_OWNERS = {
    "tests/scenarios/init/init.feature": SHARED_OWNERS,
    "docs/development/testing/acceptance-scenarios.md": SHARED_OWNERS,
    "docs/development/testing/test-pyramid-rebalance.md": SHARED_OWNERS,
    "acceptance-jvm/src/test/java/kitty/acceptance/steps/ArrangeSteps.java": ENGINEERING_OWNERS,
    "acceptance-jvm/build.gradle": ENGINEERING_OWNERS,
}


@pytest.fixture(scope="module")
def owners_tool():
    tools = contract_tools_dir()  # fails closed (never skips) when the pinned contract-tools extra is not fetched
    with pytest.MonkeyPatch.context() as mp:
        yield load_tool(mp, tools / "codeowners_check.py", "codeowners_check_for_scenarios", syspath=tools)


def ownership_mismatches(tool, text: str) -> dict[str, tuple[str, ...]]:
    """Paths whose last matching CODEOWNERS rule does not name exactly the expected owners."""
    rules = tool.parse_rules(text)
    mismatches = {}
    for path, expected in EXPECTED_OWNERS.items():
        matching = [rule for rule in rules if tool.pattern_covers(rule.pattern, path)]
        owners = matching[-1].owners if matching else ()
        if sorted(owners) != sorted(expected):
            mismatches[path] = owners
    return mismatches


def test_codeowners_shares_the_scenarios_and_gives_the_runner_to_core(owners_tool):
    assert ownership_mismatches(owners_tool, CODEOWNERS.read_text(encoding="utf-8")) == {}


def test_ownership_check_fails_when_a_later_rule_overrides_the_scenarios(owners_tool):
    planted = CODEOWNERS.read_text(encoding="utf-8") + "\n/tests/ @stijn-dejongh\n"
    mismatches = ownership_mismatches(owners_tool, planted)
    assert set(mismatches) == {"tests/scenarios/init/init.feature"}


def test_real_home_fingerprint_constants_match_java_literals() -> None:
    """Test that Java literals in RealHomeFingerprint match production constants.

    This test ensures that if the Python constants are renamed, the Java literals
    will also need to be updated, preventing silent mismatches.
    """
    # Read the Java file
    java_path = REAL_STEPS / "kitty" / "acceptance" / "environment" / "RealHomeFingerprint.java"
    java_content = java_path.read_text(encoding="utf-8")

    # Extract PROMPT_NAMESPACE_DIRECTORY literal
    prompt_match = re.search(r'static final String PROMPT_NAMESPACE_DIRECTORY = "([^"]+)";', java_content)
    assert prompt_match is not None, "Could not find PROMPT_NAMESPACE_DIRECTORY in Java file"
    prompt_literal = prompt_match.group(1)

    # Extract GATE_LOCK_DIRECTORY literal
    gate_match = re.search(r'static final String GATE_LOCK_DIRECTORY = "([^"]+)";', java_content)
    assert gate_match is not None, "Could not find GATE_LOCK_DIRECTORY in Java file"
    gate_literal = gate_match.group(1)

    # Compare with production constants
    assert prompt_literal == SPEC_KITTY_PROMPT_NAMESPACE, f"Java literal {prompt_literal!r} does not match production constant {SPEC_KITTY_PROMPT_NAMESPACE!r}"
    assert gate_literal == GATE_LOCK_DIRECTORY, f"Java literal {gate_literal!r} does not match production constant {GATE_LOCK_DIRECTORY!r}"
