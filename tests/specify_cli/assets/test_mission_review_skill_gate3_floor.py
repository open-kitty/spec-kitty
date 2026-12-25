"""Regression pins for the Gate 3 floor of Spec Kitty's own mission-review release gates.

Since Afterimage R4 these gates live in the development how-to
``docs/development/how-to/mission-review-release-gates.md``, not in the shipped
``spec-kitty-mission-review`` skill; the pins follow them there.
"""

from __future__ import annotations


from pathlib import Path

import pytest

pytestmark = [pytest.mark.fast, pytest.mark.doctrine]

# Afterimage R4: Spec Kitty's own release gates (Gates 1-3) left the shipped skill for this
# repository's development how-to; these pins follow them there.
_MISSION_REVIEW_SKILL = Path(__file__).resolve().parents[3] / "docs" / "development" / "how-to" / "mission-review-release-gates.md"


@pytest.fixture(scope="module")
def skill_text() -> str:
    assert _MISSION_REVIEW_SKILL.is_file(), f"SOURCE skill not found: {_MISSION_REVIEW_SKILL!s}. If the file was moved, update the path in this test."
    return _MISSION_REVIEW_SKILL.read_text(encoding="utf-8")


def test_gate3_floor_lists_exactly_the_three_surviving_scenarios(skill_text: str) -> None:
    for name in (
        "dependent_wp_planning_lane.py",
        "uninitialized_repo_fail_loud.py",
        "contract_drift_caught.py",
    ):
        assert name in skill_text, f"Regression: Gate 3 floor scenario {name} missing from the skill."
