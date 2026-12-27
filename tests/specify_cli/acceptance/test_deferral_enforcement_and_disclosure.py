"""WP18 (lifecycle-gate-execution-context-01KY72GQ) — FR-016 / FR-017.

Pins the two runtime-visible halves of the deferral contract (ADR
2026-07-23-2, data-model.md NI-6/NI-7), building on WP04's deferral schema
and NI-3/NI-5 machinery (``acceptance/matrix.py``) and WP06's
``TopologySurface.CONSOLIDATED`` seam:

* **FR-016** — the external CI check ``scripts/ci/check_dangling_deferrals.py``
  is retired (Operator, 27 Dec 2026): since #5464 every negative invariant is
  deferred at accept and judged by ``consolidate`` on the landed tree, so a
  deferral left in a matrix is expected and there is nothing for it to enforce.
* **FR-017** — the assignment-time disclosure WP04 wired into
  ``gates_core._evaluate_acceptance_matrix``: the moment a matrix's
  ``overall_verdict`` reads ``pass_pending_consolidation`` (i.e. at least one
  invariant was just deferred, or was already deferred and is being
  reported again), a ``negative_invariants_deferred`` entry lands in
  ``skipped_checks`` naming that ``consolidate`` judges it on the landed tree (#5464). This
  test drives the REAL ``enforce_negative_invariants`` deferral logic (no
  mock) so both the WP04 assignment and the WP18 disclosure are exercised
  together, end to end at the unit level — no git shelling required.

Fixtures use production-shaped identifiers (a real mission slug/invariant id
convention, not toy placeholders) per repo testing doctrine.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from specify_cli.acceptance.gates_core import (
    AcceptanceCheckDiagnostic,
    _evaluate_acceptance_matrix,
)
from specify_cli.acceptance.matrix import AcceptanceMatrix, NegativeInvariant

pytestmark = pytest.mark.unit


class TestNi7AssignmentTimeDisclosure:
    def test_deferral_emits_a_skipped_check_naming_the_gate(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Driving the REAL WP04 deferral logic (no mock of
        ``enforce_negative_invariants``): a scoped ``grep_absence`` invariant
        whose scope does not exist under *repo_root* defers, and the SAME
        ``_evaluate_acceptance_matrix`` call that just wrote that deferral
        must disclose it (FR-017) — the operator is told, at assignment
        time, that the loop will not verify it and which gate must.
        """
        ni = NegativeInvariant(
            invariant_id="NI-CONSOLIDATION-007",
            description="the new dispatch surface has no TODO markers",
            verification_method="grep_absence",
            verification_command="TODO",
            scope="src/specify_cli/not_yet_consolidated",
        )
        matrix = AcceptanceMatrix(
            mission_slug="lifecycle-gate-execution-context-01KY72GQ",
            negative_invariants=[ni],
        )
        monkeypatch.setattr("specify_cli.acceptance.matrix.read_acceptance_matrix", lambda _fd: matrix)
        written: list[Any] = []
        monkeypatch.setattr(
            "specify_cli.acceptance.matrix.write_acceptance_matrix",
            lambda _fd, m: written.append(m),
        )

        activity_issues: list[str] = []
        skipped: list[AcceptanceCheckDiagnostic] = []
        _evaluate_acceptance_matrix(tmp_path, tmp_path, activity_issues, skipped, [], mutate_matrix=True)

        # WP04 half: the invariant was actually deferred (not silently left
        # pending, and not a false still_present — NI-3/FR-003).
        assert matrix.negative_invariants[0].result == "deferred_to_consolidation"
        assert written == [matrix]

        # WP18 half: disclosed in the SAME call, naming where the deferral is judged (#5464): accept
        # does not run it, and consolidate judges it on the landed tree and refuses a violation.
        disclosures = [item for item in skipped if item.check == "negative_invariants_deferred"]
        assert len(disclosures) == 1
        detail = disclosures[0].detail
        assert "accept does not run them" in detail
        assert "spec-kitty consolidate judges each one on the landed tree" in detail
        # Acceptance is NOT blocked by a deferral (NI-5/C5) — it must never
        # be reported as an activity_issue (which would fail acceptance).
        assert activity_issues == []

    def test_no_deferral_no_disclosure(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """A clean matrix (no negative invariants) never emits the FR-017 disclosure."""
        matrix = AcceptanceMatrix(mission_slug="clean-mission-01KY0006", negative_invariants=[])
        monkeypatch.setattr("specify_cli.acceptance.matrix.read_acceptance_matrix", lambda _fd: matrix)
        # WP04 / T016 (#2318): the gate now persists the recomputed verdict
        # unconditionally when mutate_matrix=True, even with zero negative
        # invariants (this test's exact scenario). The write itself is not
        # under test here (see test_acceptance_verdict_command.py for that);
        # stub it out rather than materialize the resolved surface directory.
        monkeypatch.setattr("specify_cli.acceptance.matrix.write_acceptance_matrix", lambda _fd, _m: None)

        skipped: list[AcceptanceCheckDiagnostic] = []
        _evaluate_acceptance_matrix(tmp_path, tmp_path, [], skipped, [], mutate_matrix=True)

        assert not any(item.check == "negative_invariants_deferred" for item in skipped)

    def test_already_deferred_invariant_re_discloses_on_every_read(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """A matrix already carrying a recorded deferral (e.g. a diagnose-mode
        read, ``mutate_matrix=False``) still discloses on every subsequent
        read — the operator is never left to assume a stale deferral was
        silently resolved.
        """
        ni = NegativeInvariant(
            invariant_id="NI-002",
            description="already deferred from a prior run",
            verification_method="custom_command",
            verification_command="true",
            result="deferred_to_consolidation",
            deferred_reason="recorded on a prior accept run",
        )
        matrix = AcceptanceMatrix(mission_slug="demo-01KY0007", negative_invariants=[ni])
        monkeypatch.setattr("specify_cli.acceptance.matrix.read_acceptance_matrix", lambda _fd: matrix)

        skipped: list[AcceptanceCheckDiagnostic] = []
        _evaluate_acceptance_matrix(tmp_path, tmp_path, [], skipped, [], mutate_matrix=False)

        assert any(item.check == "negative_invariants_deferred" for item in skipped)
