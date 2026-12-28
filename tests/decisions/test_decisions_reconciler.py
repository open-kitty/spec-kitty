"""The ``doctor decisions`` reconciler over the Mission's served decision rows (WP15).

``doctor decisions`` compares ``decisions/index.json`` with the decision rows the Events read
service serves, through Core's own fold (``decisions/index_fold.py``), and ``--repair`` rebuilds the
index from those rows. Here the index and the served rows are both supplied by hand: the service is
stubbed (``predetermined_ledger``) and serves exactly the rows the test spells out, so each test pins
Core's interpretation of a ledger, never the service's behaviour.
"""

from __future__ import annotations

import contextlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
import typer
from typer.testing import CliRunner

from kernel.clock import parse_iso
from mission_runtime import MissionTopology
from specify_cli import app as root_app
from specify_cli.cli.commands import _decisions_doctor as _doctor
from specify_cli.decisions import index_fold
from specify_cli.decisions import lock as _lock_mod
from specify_cli.decisions import store as _store
from specify_cli.decisions.models import DecisionIndex, DecisionStatus, IndexEntry, OriginFlow
from specify_cli.decisions.service import open_decision
from tests._factories.coord_mission import make_fork_fixture
from tests._support.decision_rows import decision_mission, opened_payload, served_history, served_row
from tests._support.ledger_harness import PredeterminedLedger

pytestmark = [pytest.mark.unit, pytest.mark.fast]

_runner = CliRunner()

MISSION_ID = "01KTESTRECGNC1MER000000000"
MISSION_SLUG = "reconciler-mission"
_OPENED_AT = "2026-12-28T09:00:00+00:00"
_CLOSED_AT = "2026-12-28T10:00:00+00:00"


def _mission_dir(repo_root: Path) -> Path:
    return repo_root / "kitty-specs" / MISSION_SLUG


@dataclass(frozen=True)
class _Decision:
    """One decision as the test states it: the index entry and the rows the ledger serves for it, from the same values."""

    decision_id: str
    step_id: str | None = "step"
    slot_key: str | None = None
    input_key: str = "key"
    status: DecisionStatus = DecisionStatus.OPEN
    final_answer: str | None = None
    summary_json: dict[str, str] | None = None

    def entry(self) -> IndexEntry:
        closed = self.status is not DecisionStatus.OPEN
        return IndexEntry(
            decision_id=self.decision_id,
            origin_flow=OriginFlow.SPECIFY,
            step_id=self.step_id,
            slot_key=self.slot_key,
            input_key=self.input_key,
            question="Q?",
            options=("a", "b"),
            status=self.status,
            final_answer=(self.final_answer or "a") if self.status is DecisionStatus.RESOLVED else None,
            rationale=None if self.status is DecisionStatus.RESOLVED else ("later" if closed else None),
            resolved_at=parse_iso(_CLOSED_AT) if closed else None,
            resolved_by="bob" if closed else None,
            summary_json=self.summary_json,
            created_at=parse_iso(_OPENED_AT),
            opened_by="alice",
            mission_id=MISSION_ID,
            mission_slug=MISSION_SLUG,
        )

    def rows(self) -> list[Any]:
        opening = opened_payload(
            self.decision_id,
            mission_slug=MISSION_SLUG,
            step_id=self.step_id if self.step_id is not None else str(self.slot_key),
            input_key=self.input_key,
            question="Q?",
            options=["a", "b"],
        )
        rows = [served_row("DecisionPointOpened", MISSION_ID, opening)]
        if self.status is not DecisionStatus.OPEN:
            rows.append(_close_row(self.decision_id, self.status, final_answer=self.final_answer))
        return rows


def _close_row(decision_id: str, status: DecisionStatus, *, final_answer: str | None = None, **overrides: Any) -> Any:
    common: dict[str, Any] = {
        "origin_surface": "planning_interview",
        "decision_point_id": decision_id,
        "run_id": decision_id,
        "mission_slug": MISSION_SLUG,
        "mission_type": "software-dev",
        "state_entered_at": _CLOSED_AT,
    }
    if status is DecisionStatus.RESOLVED:
        kind, extra = "DecisionPointResolved", {"terminal_outcome": "resolved", "final_answer": final_answer or "a", "resolved_by": "bob"}
    elif status is DecisionStatus.DEFERRED:
        kind, extra = "DecisionPointDeferred", {"rationale": "later", "deferred_by": "bob"}
    else:
        kind, extra = "DecisionPointCanceled", {"rationale": "later", "canceled_by": "bob"}
    return served_row(kind, MISSION_ID, common | extra | overrides)


def _did(i: int) -> str:
    return f"01KTESTDEC1S10N0000000{i:04d}"


def _seed(repo_root: Path, ledger: PredeterminedLedger, *, indexed: list[_Decision], served: list[Any] | None) -> None:
    """The Mission, its index (``indexed``) and the rows its ledger serves (``served``; ``None``: no ledger)."""
    decision_mission(repo_root, MISSION_SLUG, mission_id=MISSION_ID)
    _store.save_index(_mission_dir(repo_root), DecisionIndex(mission_id=MISSION_ID, entries=tuple(d.entry() for d in indexed)))
    if served is not None:
        ledger.serve("mission_history", MISSION_ID, served_history(*served))


def _rows_of(*decisions: _Decision) -> list[Any]:
    return [row for d in decisions for row in d.rows()]


def _diagnose(repo_root: Path) -> Any:
    report, _ = _doctor._diagnose(repo_root, _doctor._ledger_dir(repo_root, MISSION_SLUG), MISSION_SLUG)
    return report


def _repair(repo_root: Path, *, json_output: bool = False) -> int:
    with pytest.raises(typer.Exit) as exc:
        _doctor.run_decisions_reconciliation(repo_root, MISSION_SLUG, json_output=json_output, repair=True)
    return int(exc.value.exit_code)


def _index(repo_root: Path) -> dict[str, IndexEntry]:
    return {e.decision_id: e for e in _store.load_index(_mission_dir(repo_root)).entries}


# ---------------------------------------------------------------------------
# one assembler for the forward path and the fold
# ---------------------------------------------------------------------------


def test_service_forward_path_shares_build_opened_entry(tmp_path: Path) -> None:
    """T008: the forward path constructs its OPEN entry via the SAME ``index_fold.build_opened_entry`` the fold uses."""
    decision_mission(tmp_path, MISSION_SLUG, mission_id=MISSION_ID)
    with patch("specify_cli.decisions.index_fold.build_opened_entry", wraps=index_fold.build_opened_entry) as spy:
        open_decision(tmp_path, MISSION_SLUG, origin_flow=OriginFlow.SPECIFY, step_id="shared-ctor-step", input_key="shared", question="Q?", actor="alice")
    spy.assert_called_once()


def test_a_served_decision_folds_back_to_its_index_entry_on_every_field() -> None:
    """I9: the rows of a decision fold to the entry they were stated from, field for field (except what the wire never carries)."""
    decision = _Decision(_did(1), status=DecisionStatus.RESOLVED, final_answer="b")
    (rows,) = index_fold.group_decision_rows(decision.rows()).values()

    folded = index_fold.fold_rows(rows)

    expected = decision.entry()
    for field in IndexEntry.model_fields:
        assert getattr(folded, field) == getattr(expected, field), field


# ---------------------------------------------------------------------------
# diagnose
# ---------------------------------------------------------------------------


def test_diagnose_reports_missing_from_index(tmp_path: Path, decision_ledger: PredeterminedLedger) -> None:
    decisions = [_Decision(_did(i), input_key=f"k{i}") for i in range(8)]
    _seed(tmp_path, decision_ledger, indexed=decisions[:5], served=_rows_of(*decisions))

    report = _diagnose(tmp_path)

    assert not report.clean
    assert len(report.log_decision_ids) == 8 and len(report.index_decision_ids) == 5
    assert set(report.missing_from_index) == {d.decision_id for d in decisions[5:]}
    assert report.orphaned_in_index == []


def test_diagnose_reports_an_orphaned_entry_and_a_stale_status(tmp_path: Path, decision_ledger: PredeterminedLedger) -> None:
    orphan = _Decision(_did(1), input_key="orphan")
    stale = _Decision(_did(2), input_key="stale", status=DecisionStatus.DEFERRED)
    _seed(tmp_path, decision_ledger, indexed=[orphan, stale], served=[*stale.rows(), _close_row(stale.decision_id, DecisionStatus.RESOLVED)])

    report = _diagnose(tmp_path)

    assert report.orphaned_in_index == [orphan.decision_id]
    assert report.status_mismatch == [{"decision_id": stale.decision_id, "index_status": "deferred", "folded_status": "resolved"}]


def test_diagnose_reports_an_unfoldable_decision(tmp_path: Path, decision_ledger: PredeterminedLedger) -> None:
    bad = _Decision(_did(1), status=DecisionStatus.RESOLVED)
    _seed(tmp_path, decision_ledger, indexed=[bad], served=[*bad.rows(), _close_row(bad.decision_id, DecisionStatus.CANCELED)])

    report = _diagnose(tmp_path)

    assert report.malformed_folds == [bad.decision_id] and not report.clean


def test_a_mission_with_no_ledger_is_reported_and_nothing_is_judged(tmp_path: Path, decision_ledger: PredeterminedLedger) -> None:
    """A Mission the service holds no ledger for (decisions recorded before Events 13): no entry reads as orphaned."""
    _seed(tmp_path, decision_ledger, indexed=[_Decision(_did(1))], served=None)

    report = _diagnose(tmp_path)

    assert report.ledger_absent is True
    assert report.orphaned_in_index == [] and report.missing_from_index == []
    assert _repair(tmp_path) == 0
    assert set(_index(tmp_path)) == {_did(1)}


def _ledger_started_after(decision: _Decision, *, at: str) -> Any:
    """A served row of another kind dated *at*: the ledger began after *decision* was opened (09:00)."""
    return served_row("SpecifyStarted", MISSION_ID, {"actor": "alice", "mission_slug": MISSION_SLUG}, at=at)


def test_repair_keeps_an_entry_opened_before_the_ledger_began(tmp_path: Path, decision_ledger: PredeterminedLedger) -> None:
    """A pre-Events-13 decision on a Mission whose ledger began later is reported, never removed.

    The ledger's first row (10:00) is after the old entry was opened (09:00), so its absence from the
    ledger says nothing; an entry opened within the ledger's lifetime and absent from it is still an orphan.
    """
    old = _Decision(_did(1), input_key="old")
    served = _Decision(_did(2), input_key="served")
    late_orphan = _Decision(_did(3), input_key="late")
    late_entry = late_orphan.entry().model_copy(update={"created_at": parse_iso("2026-12-28T11:00:00+00:00")})
    decision_mission(tmp_path, MISSION_SLUG, mission_id=MISSION_ID)
    _store.save_index(_mission_dir(tmp_path), DecisionIndex(mission_id=MISSION_ID, entries=(old.entry(), served.entry(), late_entry)))
    later_opening = served_row(
        "DecisionPointOpened",
        MISSION_ID,
        opened_payload(served.decision_id, mission_slug=MISSION_SLUG, input_key="served", question="Q?", options=["a", "b"]),
        at="2026-12-28T10:30:00+00:00",
    )
    decision_ledger.serve("mission_history", MISSION_ID, served_history(_ledger_started_after(old, at="2026-12-28T10:00:00+00:00"), later_opening))

    report = _diagnose(tmp_path)
    assert report.pre_ledger == [old.decision_id]
    assert report.orphaned_in_index == [late_orphan.decision_id]

    assert _repair(tmp_path) == 0

    index = _index(tmp_path)
    assert index[old.decision_id] == old.entry(), "an entry older than the ledger must survive --repair unchanged"
    assert served.decision_id in index
    assert late_orphan.decision_id not in index, "an orphan within the ledger's lifetime is still removed"


def test_doctor_decisions_json_names_pre_ledger_entries(tmp_path: Path, decision_ledger: PredeterminedLedger) -> None:
    old = _Decision(_did(1), input_key="old")
    _seed(tmp_path, decision_ledger, indexed=[old], served=[_ledger_started_after(old, at="2026-12-28T10:00:00+00:00")])
    (tmp_path / ".kittify").mkdir(exist_ok=True)

    exit_code, output, _ = _invoke_doctor_decisions(tmp_path, MISSION_SLUG, repair=True)

    payload = json.loads(output)
    assert exit_code == 0
    assert payload["pre_ledger"] == [old.decision_id] and payload["orphaned_in_index"] == []
    assert old.decision_id in _index(tmp_path)


def test_diagnose_without_repair_leaves_index_unchanged(tmp_path: Path, decision_ledger: PredeterminedLedger) -> None:
    decisions = [_Decision(_did(i), input_key=f"k{i}") for i in range(3)]
    _seed(tmp_path, decision_ledger, indexed=decisions[:1], served=_rows_of(*decisions))
    before = _store.index_path(_mission_dir(tmp_path)).read_bytes()

    with pytest.raises(typer.Exit):
        _doctor.run_decisions_reconciliation(tmp_path, MISSION_SLUG, json_output=True, repair=False)

    assert _store.index_path(_mission_dir(tmp_path)).read_bytes() == before


# ---------------------------------------------------------------------------
# --repair
# ---------------------------------------------------------------------------


def test_repair_rebuilds_missing_entries_and_drops_orphans(tmp_path: Path, decision_ledger: PredeterminedLedger) -> None:
    decisions = [_Decision(_did(i), input_key=f"k{i}") for i in range(8)]
    orphan = _Decision(_did(99), input_key="orphan")
    _seed(tmp_path, decision_ledger, indexed=[*decisions[:5], orphan], served=_rows_of(*decisions))

    assert _repair(tmp_path) == 0

    assert set(_index(tmp_path)) == {d.decision_id for d in decisions}


def test_repair_is_no_op_on_agreeing_ledger(tmp_path: Path, decision_ledger: PredeterminedLedger) -> None:
    decision = _Decision(_did(1), status=DecisionStatus.RESOLVED)
    _seed(tmp_path, decision_ledger, indexed=[decision], served=decision.rows())
    index_path = _store.index_path(_mission_dir(tmp_path))
    before = (index_path.read_bytes(), index_path.stat().st_mtime_ns)

    assert _repair(tmp_path) == 0

    assert (index_path.read_bytes(), index_path.stat().st_mtime_ns) == before, "a no-op repair must not rewrite index.json"


def test_repair_heals_a_stale_status_and_keeps_every_summary_json(tmp_path: Path, decision_ledger: PredeterminedLedger) -> None:
    """#4919: the stale entry takes the ledger's status; summary_json (never on the wire) is kept, on it and on the others."""
    summary = {"text": "widened", "source": "manual"}
    stale = _Decision(_did(1), input_key="stale", status=DecisionStatus.DEFERRED, summary_json=summary)
    healthy = _Decision(_did(2), input_key="healthy", status=DecisionStatus.RESOLVED, summary_json=summary)
    missing = _Decision(_did(3), input_key="missing")
    _seed(
        tmp_path,
        decision_ledger,
        indexed=[stale, healthy],
        served=[*stale.rows(), _close_row(stale.decision_id, DecisionStatus.RESOLVED, final_answer="b"), *healthy.rows(), *missing.rows()],
    )

    assert _repair(tmp_path) == 0

    index = _index(tmp_path)
    assert index[stale.decision_id].status is DecisionStatus.RESOLVED and index[stale.decision_id].final_answer == "b"
    assert index[stale.decision_id].summary_json == summary
    assert index[healthy.decision_id] == healthy.entry()
    assert missing.decision_id in index


def test_repair_refuses_to_mis_attribute_slot_key_origin_decision(tmp_path: Path, decision_ledger: PredeterminedLedger, capsys: pytest.CaptureFixture[str]) -> None:
    """Fold A: the opening carries one collapsed ``step_id``; a slot_key-origin entry keeps its attribution and is named."""
    slot = _Decision(_did(1), step_id=None, slot_key="slot-origin-key", input_key="slot", status=DecisionStatus.OPEN)
    others = [_Decision(_did(i), input_key=f"k{i}") for i in range(2, 5)]
    _seed(tmp_path, decision_ledger, indexed=[slot, others[0]], served=_rows_of(slot, *others))

    assert _repair(tmp_path) == 0

    index = _index(tmp_path)
    assert index[slot.decision_id] == slot.entry(), "repair silently mis-attributed a slot_key-origin decision"
    assert {d.decision_id for d in others} <= set(index)
    out = capsys.readouterr().out
    assert slot.decision_id in out and "refused to rewrite" in out.lower()


def test_repair_leaves_an_agreeing_slot_key_entry_untouched(tmp_path: Path, decision_ledger: PredeterminedLedger) -> None:
    slot = _Decision(_did(1), step_id=None, slot_key="agree-slot", input_key="slot")
    _seed(tmp_path, decision_ledger, indexed=[slot], served=slot.rows())

    assert _repair(tmp_path) == 0

    assert _index(tmp_path)[slot.decision_id] == slot.entry()


def test_repair_keeps_a_malformed_decisions_entry_and_exits_1(tmp_path: Path, decision_ledger: PredeterminedLedger, capsys: pytest.CaptureFixture[str]) -> None:
    """Fold C: an unfoldable decision keeps its pre-repair entry, is named, and the other decisions still heal."""
    bad = _Decision(_did(1), input_key="bad")
    dropped = _Decision(_did(2), input_key="dropped")
    differing = served_row("DecisionPointOpened", MISSION_ID, opened_payload(bad.decision_id, mission_slug=MISSION_SLUG, input_key="bad", question="Another?"))
    _seed(tmp_path, decision_ledger, indexed=[bad], served=[*bad.rows(), differing, *dropped.rows()])

    assert _repair(tmp_path) == 1

    index = _index(tmp_path)
    assert index[bad.decision_id] == bad.entry() and dropped.decision_id in index
    out = capsys.readouterr().out
    assert bad.decision_id in out and "could not fold" in out.lower()


def test_rebuild_omits_a_malformed_decision_with_no_prior_entry() -> None:
    did = _did(1)
    grouped = index_fold.group_decision_rows([_close_row(did, DecisionStatus.RESOLVED)])

    rebuilt, lossy_ids, malformed_ids = _doctor._rebuild_index_from_log(DecisionIndex(mission_id=MISSION_ID, entries=()), grouped)

    assert (rebuilt.entries, lossy_ids, malformed_ids) == ((), [], [did])


def test_repair_reads_the_ledger_fresh_inside_the_lock(tmp_path: Path, decision_ledger: PredeterminedLedger) -> None:
    """Fold B: a decision the ledger gains between the pre-lock diagnose and the lock survives the repair."""
    decisions = [_Decision(_did(i), input_key=f"k{i}") for i in range(3)]
    late = _Decision(_did(9), input_key="late")
    _seed(tmp_path, decision_ledger, indexed=decisions[:1], served=_rows_of(*decisions))
    real_diagnose = _doctor._diagnose
    calls: list[int] = []

    def diagnose_then_the_ledger_grows(*args: Any, **kwargs: Any) -> Any:
        result = real_diagnose(*args, **kwargs)
        if not calls:
            decision_ledger.serve("mission_history", MISSION_ID, served_history(*_rows_of(*decisions, late)))
        calls.append(1)
        return result

    with patch.object(_doctor, "_diagnose", side_effect=diagnose_then_the_ledger_grows):
        assert _repair(tmp_path) == 0

    assert {d.decision_id for d in (*decisions, late)} <= set(_index(tmp_path))


def test_repair_takes_no_pre_lock_snapshot(tmp_path: Path, decision_ledger: PredeterminedLedger) -> None:
    """Fold B companion: ``_repair`` reads the ledger and the index itself, from its repo root, ledger dir and slug only."""
    decisions = [_Decision(_did(i), input_key=f"k{i}") for i in range(2)]
    _seed(tmp_path, decision_ledger, indexed=[], served=_rows_of(*decisions))

    assert _doctor._repair(tmp_path, _mission_dir(tmp_path), MISSION_SLUG) == ([], [])
    assert set(_index(tmp_path)) == {d.decision_id for d in decisions}


# ---------------------------------------------------------------------------
# the ledger dir: one PRIMARY home for the service and the doctor (#4966 AC-D2)
# ---------------------------------------------------------------------------


def test_service_and_doctor_resolve_ledger_dir_in_lockstep(tmp_path: Path) -> None:
    from specify_cli.decisions import service as _service_mod

    decision_mission(tmp_path, MISSION_SLUG, mission_id=MISSION_ID)

    assert _doctor._ledger_dir is _service_mod._ledger_dir, "the doctor must reuse service.py::_ledger_dir, not a second resolver"
    assert not hasattr(_doctor, "_decisions_lock_path"), "the doctor must not keep a second decisions-lock path resolver"
    assert _service_mod._ledger_dir(tmp_path, MISSION_SLUG) == _mission_dir(tmp_path)


def test_the_ledger_dir_is_the_decision_ledger_kind_under_a_coordination_topology(tmp_path: Path) -> None:
    """A drift of ``_ledger_dir`` to another kind (the coordination surface) fails here."""
    from mission_runtime import MissionArtifactKind

    from specify_cli.decisions import service as _service_mod

    primary_dir = tmp_path / "kitty-specs" / MISSION_SLUG
    coord_dir = tmp_path / ".worktrees" / f"{MISSION_SLUG}-coord" / "kitty-specs" / MISSION_SLUG

    class _FakeSeam:
        def read_dir(self, kind: MissionArtifactKind) -> Path:
            return primary_dir if kind is MissionArtifactKind.DECISION_LEDGER else coord_dir

    with patch.object(_service_mod, "placement_seam", return_value=_FakeSeam()):
        assert _service_mod._ledger_dir(tmp_path, MISSION_SLUG) == primary_dir


# ---------------------------------------------------------------------------
# a ledger committed only on the coordination branch (FR-009c)
# ---------------------------------------------------------------------------


def _invoke_doctor_decisions(cwd: Path, mission: str, *, repair: bool, json_output: bool = True) -> tuple[int, str, BaseException | None]:
    """Invoke the REAL ``doctor decisions`` CLI in-process, keeping an escaping exception."""
    args = ["doctor", "decisions", "--mission", mission]
    if json_output:
        args.append("--json")
    if repair:
        args.append("--repair")
    with contextlib.chdir(cwd):
        result = _runner.invoke(root_app, args, catch_exceptions=True)
    return result.exit_code, result.output, result.exception


def test_doctor_reports_and_repairs_coord_only_ledger(tmp_path: Path) -> None:
    """R16: the ledger committed only on the coordination branch is reported, and ``--repair`` copies it additively, without a commit."""
    import subprocess

    fixture = make_fork_fixture(tmp_path, "ledger_only_on_coordination", MissionTopology.COORD)

    exit_code, output, _ = _invoke_doctor_decisions(fixture.repo_root, fixture.mission_dir_name, repair=False)
    payload = json.loads(output)
    assert exit_code == 0
    assert payload["ledger"]["state"] == "coordination_only"
    assert "DECISION_LEDGER_ONLY_ON_COORDINATION" in payload["findings"]
    assert payload["clean"] is False

    head = ["git", "-C", str(fixture.repo_root), "rev-parse", "HEAD"]
    before_sha = subprocess.run(head, capture_output=True, text=True, check=True).stdout.strip()
    exit_code, output, _ = _invoke_doctor_decisions(fixture.repo_root, fixture.mission_dir_name, repair=True)
    payload = json.loads(output)
    assert exit_code == 0
    assert payload["ledger_copied"] is True
    assert subprocess.run(head, capture_output=True, text=True, check=True).stdout.strip() == before_sha, "the repair must create NO commit (FR-009b)"

    index = _store.load_index(fixture.root_mission_dir)
    assert {e.decision_id for e in index.entries} == set(fixture.decision_ids_coord)
    assert sorted(p.name for p in (fixture.root_mission_dir / "decisions").glob("DM-*.md")) == [f"DM-{did}.md" for did in fixture.decision_ids_coord]


# ---------------------------------------------------------------------------
# #6763 -- a decisions-lock wait that times out is the doctor's structured C2 refusal
# ---------------------------------------------------------------------------


def _diverged_mission(tmp_path: Path, ledger: PredeterminedLedger) -> tuple[Path, str]:
    """A Mission whose index lacks a decision its ledger serves (``--repair`` takes the lock only when not clean)."""
    decision = _Decision(_did(1), input_key="lock_timeout_key")
    _seed(tmp_path, ledger, indexed=[], served=decision.rows())
    (tmp_path / ".kittify").mkdir(exist_ok=True)
    with _lock_mod.decisions_lock(_lock_mod.lock_path(_mission_dir(tmp_path)), timeout_s=1.0, mission_slug=MISSION_SLUG, decision_id=None):
        pass  # the sidecar exists from here on, as after any earlier decision command
    return _mission_dir(tmp_path), decision.decision_id


def _tree_bytes(directory: Path) -> dict[str, bytes]:
    return {str(path.relative_to(directory)): path.read_bytes() for path in sorted(directory.rglob("*")) if path.is_file()}


def _hold_decisions_lock(lock_path: Path) -> Any:
    from kernel.locks import machine_file_lock

    return machine_file_lock(lock_path, blocking=True, timeout_s=5.0)


def test_repair_lock_timeout_is_a_structured_refusal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, decision_ledger: PredeterminedLedger) -> None:
    mission_dir, decision_id = _diverged_mission(tmp_path, decision_ledger)
    lock_path = _lock_mod.lock_path(mission_dir)
    before = _tree_bytes(mission_dir / "decisions")
    monkeypatch.setattr(_lock_mod, "ACQUIRE_TIMEOUT_S", 0.2)

    with _hold_decisions_lock(lock_path):
        exit_code, output, exception = _invoke_doctor_decisions(tmp_path, MISSION_SLUG, repair=True)

    assert exception is None or isinstance(exception, SystemExit), repr(exception)
    assert exit_code == 1, output
    payload = json.loads(output)
    assert payload["ok"] is False
    assert payload["error"]["code"] == "DECISION_LOCK_TIMEOUT"
    assert str(lock_path) in payload["error"]["message"]
    assert "retry" in payload["error"]["message"].lower()
    assert _tree_bytes(mission_dir / "decisions") == before, "a timed-out repair must not write"
    assert decision_id not in _index(tmp_path)


def test_repair_with_a_free_lock_still_rebuilds_the_index(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, decision_ledger: PredeterminedLedger) -> None:
    _mission, decision_id = _diverged_mission(tmp_path, decision_ledger)
    monkeypatch.setattr(_lock_mod, "ACQUIRE_TIMEOUT_S", 0.2)

    exit_code, output, exception = _invoke_doctor_decisions(tmp_path, MISSION_SLUG, repair=True)

    assert exception is None or isinstance(exception, SystemExit), repr(exception)
    assert exit_code == 0, output
    assert json.loads(output)["repaired"] is True
    assert decision_id in _index(tmp_path)


def test_repair_lock_timeout_refusal_human_mode(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, decision_ledger: PredeterminedLedger) -> None:
    mission_dir, decision_id = _diverged_mission(tmp_path, decision_ledger)
    lock_path = _lock_mod.lock_path(mission_dir)
    before = _tree_bytes(mission_dir / "decisions")
    monkeypatch.setattr(_lock_mod, "ACQUIRE_TIMEOUT_S", 0.2)

    with _hold_decisions_lock(lock_path):
        exit_code, output, exception = _invoke_doctor_decisions(tmp_path, MISSION_SLUG, repair=True, json_output=False)

    assert exception is None or isinstance(exception, SystemExit), repr(exception)
    assert exit_code == 1, output
    flat = " ".join(output.split())
    assert output.count("DECISION_LOCK_TIMEOUT") == 1, output
    assert "Error:" in flat and str(lock_path) in flat and "Nothing was written" in flat and "retry" in flat.lower()
    assert "repaired" not in flat
    with pytest.raises(json.JSONDecodeError):
        json.loads(output)
    assert _tree_bytes(mission_dir / "decisions") == before
    assert decision_id not in _index(tmp_path)


def test_coordination_only_ledger_copy_lock_timeout_is_the_seam_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, decision_ledger: PredeterminedLedger
) -> None:
    from specify_cli.decisions.models import DecisionErrorCode
    from specify_cli.decisions.service import DecisionError

    mission_dir, _ = _diverged_mission(tmp_path, decision_ledger)
    lock_path = _lock_mod.lock_path(mission_dir)
    before = _tree_bytes(mission_dir / "decisions")
    monkeypatch.setattr(_lock_mod, "ACQUIRE_TIMEOUT_S", 0.2)

    with (
        patch.object(_doctor._fork, "read_coordination_ledger_raw", return_value=({"decisions": []}, {})),
        _hold_decisions_lock(lock_path),
        pytest.raises(DecisionError) as excinfo,
    ):
        _doctor._copy_coordination_only_ledger(tmp_path, MISSION_SLUG, mission_dir)

    assert excinfo.value.code is DecisionErrorCode.LOCK_TIMEOUT
    assert str(lock_path) in str(excinfo.value) and "retry" in str(excinfo.value).lower()
    assert _tree_bytes(mission_dir / "decisions") == before


def test_repair_lets_a_non_lock_decision_error_propagate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, decision_ledger: PredeterminedLedger) -> None:
    from specify_cli.decisions.models import DecisionErrorCode
    from specify_cli.decisions.service import DecisionError

    _diverged_mission(tmp_path, decision_ledger)

    def boom(*_args: object, **_kwargs: object) -> None:
        raise DecisionError(DecisionErrorCode.MISSION_NOT_FOUND, message="not ours to reinterpret")

    monkeypatch.setattr(_doctor, "_repair", boom)

    exit_code, output, exception = _invoke_doctor_decisions(tmp_path, MISSION_SLUG, repair=True)

    assert isinstance(exception, DecisionError), repr(exception)
    assert str(exception) == "not ours to reinterpret"
    assert "DECISION_LOCK_TIMEOUT" not in output


def test_copy_refused_after_a_saved_repair_says_the_rebuild_was_kept(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, decision_ledger: PredeterminedLedger) -> None:
    _mission, decision_id = _diverged_mission(tmp_path, decision_ledger)

    def refused_copy(_repo_root: Path, mission_slug: str, ledger_dir: Path) -> None:
        raise _lock_mod.lock_timeout_error(_lock_mod.lock_path(ledger_dir), timeout_s=0.2, mission_slug=mission_slug, decision_id=None)

    monkeypatch.setattr(_doctor._fork, "ledger_is_coordination_only", lambda _ledger: True)
    monkeypatch.setattr(_doctor, "_copy_coordination_only_ledger", refused_copy)

    exit_code, output, exception = _invoke_doctor_decisions(tmp_path, MISSION_SLUG, repair=True)

    assert exception is None or isinstance(exception, SystemExit), repr(exception)
    assert exit_code == 1, output
    payload = json.loads(output)
    assert payload["error"]["code"] == "DECISION_LOCK_TIMEOUT"
    assert "index rebuild finished" in payload["error"]["message"]
    assert decision_id in _index(tmp_path), "the saved rebuild stays"


def test_a_refused_first_phase_carries_no_rebuild_note(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, decision_ledger: PredeterminedLedger) -> None:
    mission_dir, _ = _diverged_mission(tmp_path, decision_ledger)
    monkeypatch.setattr(_lock_mod, "ACQUIRE_TIMEOUT_S", 0.2)

    with _hold_decisions_lock(_lock_mod.lock_path(mission_dir)):
        exit_code, output, _exception = _invoke_doctor_decisions(tmp_path, MISSION_SLUG, repair=True)

    assert exit_code == 1, output
    assert "index rebuild finished" not in json.loads(output)["error"]["message"]


def test_doctor_decisions_json_names_an_absent_ledger(tmp_path: Path, decision_ledger: PredeterminedLedger) -> None:
    _seed(tmp_path, decision_ledger, indexed=[_Decision(_did(1))], served=None)
    (tmp_path / ".kittify").mkdir(exist_ok=True)

    exit_code, output, _ = _invoke_doctor_decisions(tmp_path, MISSION_SLUG, repair=False)

    payload = json.loads(output)
    assert exit_code == 0
    assert payload["ledger_absent"] is True and payload["orphaned_in_index"] == []
    assert "unreadable_lines" not in payload and "duplicate_openings_tolerated" not in payload and "streams" not in payload
