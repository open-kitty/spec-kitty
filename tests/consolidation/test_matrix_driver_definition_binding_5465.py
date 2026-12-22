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

from specify_cli.consolidation.drivers import reconcile_acceptance_matrix_documents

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
    # Before #5465 the two results diverged on both sides and the merge refused; the old command's verdict is moot.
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
