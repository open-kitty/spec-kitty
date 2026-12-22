"""The acceptance-matrix merge driver keeps a judgement with the definition it judged (#5465).

A negative invariant's ``result``/``evidence`` and its provenance belong to the
``verification_method``/``verification_command``/``scope`` they were recorded under,
and a criterion's ``pass_fail``/``evidence``/``verified_*`` to its ``proof_type``/
``description``: the FR-003 row-ownership rule accept's splice already reads
(``acceptance.matrix.INVARIANT_OWNERSHIP`` / ``CRITERION_OWNERSHIP``). Merging such a
row one field at a time paired one side's new command with the other side's verdict
for the old one. The end-to-end reproduction is
``tests/integration/test_p0_repro_5465_matrix_driver_stale_verdict.py``; these drive
the driver's document reconciler directly, both directions and the edge cases.
"""

from __future__ import annotations

from typing import Any

import pytest

from specify_cli.acceptance.matrix import SCAFFOLD_TODO_MARKER
from specify_cli.consolidation.drivers import RowMatrixMergeError, reconcile_acceptance_matrix_documents

pytestmark = [pytest.mark.unit]

_OLD = "XYZZY_PLACEHOLDER"
_NEW = "TODO_HACK"


def _invariant(command: str, *, scope: str = "src", judged: str | None = None) -> dict[str, Any]:
    row: dict[str, Any] = {
        "invariant_id": "NI-001",
        "description": "no hack markers under src/",
        "verification_method": "grep_absence",
        "verification_command": command,
        "scope": scope,
        "result": "pending",
    }
    if judged is not None:
        row.update(
            result=judged,
            evidence=f"grep for {command}: {judged}",
            verified_ref="HEAD",
            verified_surface_kind="primary",
            provenance_origin="recorded",
        )
    return row


def _doc(*invariants: dict[str, Any], criteria: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {"mission_slug": "demo", "criteria": criteria or [], "negative_invariants": list(invariants)}


def _merged_invariant(base: dict[str, Any], ours: dict[str, Any], theirs: dict[str, Any]) -> dict[str, Any]:
    merged = reconcile_acceptance_matrix_documents(_doc(base), _doc(ours), _doc(theirs))
    (row,) = merged["negative_invariants"]
    return dict(row)


def _assert_unjudged(row: dict[str, Any]) -> None:
    assert row["result"] == "pending"
    for field in ("evidence", "verified_ref", "verified_surface_kind"):
        assert row.get(field) is None, f"{field} of a judgement of another definition survived: {row}"
    assert row.get("provenance_origin") != "recorded"


@pytest.mark.parametrize("judged_on", ["ours", "theirs"])
def test_a_verdict_for_the_old_command_does_not_survive_a_new_command(judged_on: str) -> None:
    base = _invariant(_OLD)
    ran_old = _invariant(_OLD, judged="confirmed_absent")
    redefined = _invariant(_NEW)
    ours, theirs = (ran_old, redefined) if judged_on == "ours" else (redefined, ran_old)

    row = _merged_invariant(base, ours, theirs)

    assert row["verification_command"] == _NEW
    _assert_unjudged(row)


def test_each_side_judging_its_own_definition_keeps_the_judgement_of_the_merged_one() -> None:
    # Only one side redefined the check, so the merged definition is that side's and so is the judgement; the
    # old command's verdict is moot. (Both sides redefining it differently refuses, below.)
    base = _invariant(_OLD)
    ours = _invariant(_OLD, judged="confirmed_absent")
    theirs = _invariant(_NEW, judged="still_present")

    row = _merged_invariant(base, ours, theirs)

    assert row["verification_command"] == _NEW
    assert row["result"] == "still_present"
    assert row["evidence"] == f"grep for {_NEW}: still_present"


def test_a_definition_neither_side_judged_is_pending() -> None:
    # Ours narrowed the scope and ran; theirs changed the command: the merged row has both changes, which nobody ran.
    base = _invariant(_OLD)
    ours = _invariant(_OLD, scope="src/a", judged="confirmed_absent")
    theirs = _invariant(_NEW)

    row = _merged_invariant(base, ours, theirs)

    assert (row["verification_command"], row["scope"]) == (_NEW, "src/a")
    _assert_unjudged(row)


def test_with_one_definition_a_judgement_still_merges_with_other_edits() -> None:
    # The control: same definition on both sides, so a description edit beside a run keeps the verdict.
    base = _invariant(_OLD)
    ours = _invariant(_OLD, judged="confirmed_absent")
    theirs = {**_invariant(_OLD), "description": "no hack markers anywhere under src/"}

    row = _merged_invariant(base, ours, theirs)

    assert row["result"] == "confirmed_absent"
    assert row["description"] == "no hack markers anywhere under src/"


def test_a_criterion_verdict_does_not_survive_a_reauthored_criterion() -> None:
    def criterion(description: str, pass_fail: str = "pending") -> dict[str, Any]:
        row: dict[str, Any] = {"criterion_id": "AC-001", "description": description, "proof_type": "automated_test", "pass_fail": pass_fail}
        if pass_fail != "pending":
            row.update(evidence="tests/test_x.py", verified_by="qa", verified_at="2026-12-22T00:00:00Z")
        return row

    base = criterion("login works")
    ours = criterion("login works", "pass")
    theirs = criterion("login works with SSO")

    merged = reconcile_acceptance_matrix_documents(_doc(criteria=[base]), _doc(criteria=[ours]), _doc(criteria=[theirs]))
    (row,) = merged["criteria"]

    assert row["description"] == "login works with SSO"
    assert row["pass_fail"] == "pending"
    assert row.get("evidence") is None and row.get("verified_by") is None


# --- Review of #8444 (opposed lens, 22 Dec) ---------------------------------------------------


@pytest.mark.parametrize("ours_wins_tie", [True, False])
def test_both_sides_redefining_one_field_differently_and_judging_refuses(ours_wins_tie: bool) -> None:
    # #4880 kept: neither redefinition outranks the other, so neither judgement may land on the merged row.
    base = _invariant(_OLD)
    weak = _invariant("WEAK", judged="confirmed_absent")
    strict = _invariant("STRICT", judged="still_present")
    ours, theirs = (weak, strict) if ours_wins_tie else (strict, weak)

    with pytest.raises(RowMatrixMergeError, match="NI-001"):
        _merged_invariant(base, ours, theirs)


def test_both_sides_redefining_one_field_differently_with_one_judged_refuses() -> None:
    base = _invariant(_OLD)
    ours = _invariant("WEAK", judged="confirmed_absent")
    theirs = _invariant("STRICT")

    with pytest.raises(RowMatrixMergeError, match="verification_command"):
        _merged_invariant(base, ours, theirs)


def test_both_sides_redefining_one_field_differently_with_nothing_judged_keeps_the_target_pending() -> None:
    # Nothing judged, nothing to misattribute: the target-authoritative tie rule (#2804) is unchanged.
    row = _merged_invariant(_invariant(_OLD), _invariant("WEAK"), _invariant("STRICT"))

    assert (row["verification_command"], row["result"]) == ("WEAK", "pending")


def test_two_differently_reauthored_criteria_with_verdicts_refuse() -> None:
    def criterion(description: str, pass_fail: str) -> dict[str, Any]:
        return {"criterion_id": "AC-001", "description": description, "proof_type": "automated_test", "pass_fail": pass_fail, "evidence": "e"}

    base = {"criterion_id": "AC-001", "description": "login works", "proof_type": "automated_test", "pass_fail": "pending"}

    with pytest.raises(RowMatrixMergeError, match="AC-001"):
        reconcile_acceptance_matrix_documents(
            _doc(criteria=[base]), _doc(criteria=[criterion("login works with SSO", "pass")]), _doc(criteria=[criterion("login works offline", "fail")])
        )


def test_a_deferral_reason_does_not_survive_a_reauthored_criterion() -> None:
    base = {"criterion_id": "AC-001", "description": "login works", "proof_type": "automated_test", "pass_fail": "pending"}
    ours = {**base, "pass_fail": "deferred", "deferral_reason": "needs the SSO tenant", "deferral_follow_up": "#9999"}
    theirs = {**base, "description": "login works with SSO"}

    merged = reconcile_acceptance_matrix_documents(_doc(criteria=[base]), _doc(criteria=[ours]), _doc(criteria=[theirs]))
    (row,) = merged["criteria"]

    assert row["pass_fail"] == "pending"
    assert "deferral_reason" not in row and "deferral_follow_up" not in row


@pytest.mark.parametrize("authored_on", ["ours", "theirs"])
def test_an_authored_criterion_supersedes_a_scaffold_row_added_on_both_sides(authored_on: str) -> None:
    # The #2804 shape: no base row; one side still has the scaffold's seeded description.
    scaffold = {
        "criterion_id": "AC-001",
        "description": "Verify AC-001 is satisfied",
        "proof_type": "automated_test",
        "pass_fail": "pending",
        "notes": SCAFFOLD_TODO_MARKER,
    }
    authored = {**scaffold, "description": "login works end to end", "pass_fail": "pass", "evidence": "tests/test_login.py"}
    ours, theirs = (authored, scaffold) if authored_on == "ours" else (scaffold, authored)

    merged = reconcile_acceptance_matrix_documents(_doc(), _doc(criteria=[ours]), _doc(criteria=[theirs]))
    (row,) = merged["criteria"]

    assert (row["description"], row["pass_fail"], row["evidence"]) == ("login works end to end", "pass", "tests/test_login.py")
