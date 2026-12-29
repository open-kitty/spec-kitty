"""#4919: ``--repair`` keeps what the wire never carries when it reconciles an entry.

``_reconcile_entry`` decides, per decision, what a rebuild writes: the fold where no entry exists, the
on-disk entry verbatim where it agrees with the fold on every wire-faithful field, and otherwise the
fold's wire fields with ``summary_json`` and the ``step_id``/``slot_key`` attribution carried over.

The ledger-driven halves of #4919 (open -> defer -> resolve rebuilds as resolved, unfoldable rows are
reported and never dropped, a stale status is healed) are pinned over served rows in
``tests/decisions/test_decisions_reconciler.py`` and ``tests/specify_cli/decisions/test_index_fold.py``.
"""

from __future__ import annotations

from typing import Any

import pytest

from specify_cli.decisions.models import DecisionStatus, IndexEntry, OriginFlow

pytestmark = [pytest.mark.unit, pytest.mark.fast]

MISSION_ID = "01KTEST4919M1SS10N00000000"
MISSION_SLUG = "defer-resolve-repair-4919"


def _index_entry(**overrides: Any) -> IndexEntry:
    from kernel.clock import parse_iso

    fields: dict[str, Any] = {
        "decision_id": "01KRECONCILE0000000000000A",
        "origin_flow": OriginFlow.CHARTER,
        "step_id": "step-a",
        "input_key": "in",
        "question": "Q?",
        "status": DecisionStatus.RESOLVED,
        "final_answer": "yes",
        "created_at": parse_iso("2026-09-01T00:00:00+00:00"),
        "resolved_at": parse_iso("2026-09-02T00:00:00+00:00"),
        "resolved_by": "alice",
        "opened_by": "alice",
        "mission_id": MISSION_ID,
        "mission_slug": MISSION_SLUG,
    }
    fields.update(overrides)
    return IndexEntry(**fields)


def test_reconcile_entry_without_existing_takes_the_fold() -> None:
    from specify_cli.cli.commands._decisions_doctor import _reconcile_entry

    folded = _index_entry()
    assert _reconcile_entry(None, folded) is folded


def test_reconcile_entry_keeps_wire_agreeing_entry_verbatim() -> None:
    """Emission-normalised fields (``resolved_by``/``rationale``) and
    non-wire fields never count as disagreement."""
    from specify_cli.cli.commands._decisions_doctor import _reconcile_entry

    existing = _index_entry(resolved_by=None, rationale=None, summary_json={"k": "v"}, slot_key="also")
    folded = _index_entry(resolved_by="alice", rationale="no rationale")
    assert _reconcile_entry(existing, folded) is existing


def test_reconcile_entry_carries_slot_key_beside_agreeing_step_id() -> None:
    from specify_cli.cli.commands._decisions_doctor import _reconcile_entry

    existing = _index_entry(status=DecisionStatus.DEFERRED, final_answer=None, slot_key="side-slot", summary_json={"k": "v"})
    folded = _index_entry()
    merged = _reconcile_entry(existing, folded)
    assert merged.status is DecisionStatus.RESOLVED
    assert merged.slot_key == "side-slot"
    assert merged.summary_json == {"k": "v"}


def test_reconcile_entry_takes_fold_step_id_when_it_disagrees() -> None:
    from specify_cli.cli.commands._decisions_doctor import _reconcile_entry

    existing = _index_entry(step_id="hand-edited", slot_key="stale-slot")
    folded = _index_entry(step_id="step-a")
    merged = _reconcile_entry(existing, folded)
    assert merged.step_id == "step-a"
    assert merged.slot_key is None


def test_reconcile_entry_keeps_slot_key_origin_attribution() -> None:
    from specify_cli.cli.commands._decisions_doctor import _reconcile_entry

    existing = _index_entry(step_id=None, slot_key="origin-slot", status=DecisionStatus.DEFERRED, final_answer=None)
    folded = _index_entry(step_id="origin-slot")
    merged = _reconcile_entry(existing, folded)
    assert (merged.step_id, merged.slot_key) == (None, "origin-slot")
    assert merged.status is DecisionStatus.RESOLVED
