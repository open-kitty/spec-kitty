"""#4786: a blank live ``agent`` slot explained by a known implementer is not corrupt state.

``agent`` is a *live-claim* slot that a review-rejection rollback releases (#4673). The implementer of
record outlives that release (served by the read service, ``test_served_status.py``), so
``status.doctor.check_blanked_runtime_slots`` does not flag a work package whose blank ``agent`` it explains.
"""

from __future__ import annotations

import pytest

from specify_cli.status.doctor import Category, check_blanked_runtime_slots
from specify_cli.status.models import Lane

pytestmark = [pytest.mark.fast]


def test_blanked_agent_with_recoverable_history_is_not_flagged() -> None:
    """A blank ``agent`` explained by ``implementer_of_record`` is not corrupt."""
    snapshot = {
        "work_packages": {
            "WP01": {
                "lane": str(Lane.FOR_REVIEW),
                "agent": "",
                "implementer_of_record": "impl-alice",
            },
        }
    }
    assert check_blanked_runtime_slots(snapshot) == []


def test_blanked_agent_without_recoverable_history_is_still_flagged() -> None:
    """A blank ``agent`` with NO derivable claim history is still genuine corruption."""
    snapshot = {
        "work_packages": {
            "WP01": {"lane": str(Lane.FOR_REVIEW), "agent": ""},
        }
    }
    findings = check_blanked_runtime_slots(snapshot)
    assert len(findings) == 1
    assert findings[0].category == Category.BLANKED_RUNTIME_SLOT
    assert "spec-kitty doctor mission-state --fix --mission" in findings[0].recommended_action


def test_other_blank_scalar_slots_are_unaffected_by_the_narrowing() -> None:
    """The narrowing is scoped to ``agent`` alone — an unrelated blank slot still flags."""
    snapshot = {
        "work_packages": {
            "WP01": {
                "lane": str(Lane.IN_PROGRESS),
                "assignee": "",
                "implementer_of_record": "impl-alice",
            },
        }
    }
    findings = check_blanked_runtime_slots(snapshot)
    assert len(findings) == 1
    assert findings[0].message.startswith("WP01 runtime slot 'assignee'")
