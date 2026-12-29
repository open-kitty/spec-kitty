"""T017 — Unit tests for service.open_decision() idempotency semantics.

Tests verify that open_decision correctly implements the idempotency
semantics from research.md R-3 and spec.md FR-004, FR-005.

The service API uses (repo_root, mission_slug) to derive the mission_dir
as ``repo_root / "kitty-specs" / mission_slug``, and reads mission_id from
``meta.json`` in that directory.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from specify_cli.decisions.models import DecisionErrorCode, DecisionStatus, OriginFlow
from specify_cli.decisions.service import DecisionError, open_decision
from specify_cli.decisions import store as _store
from tests._support.decision_rows import decision_mission, sent_decision_rows
from tests._support.ledger_harness import PredeterminedLedger

pytestmark = [pytest.mark.unit, pytest.mark.fast]
MISSION_ID = "01KTESTM1SS10N1D000000000A"
_EVENT_ID = "01KTESTEVENT0000000000000A"
MISSION_SLUG = "test-mission"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _mission_dir(repo_root: Path) -> Path:
    return repo_root / "kitty-specs" / MISSION_SLUG


def _setup_meta(repo_root: Path) -> None:
    """A Mission open_decision can record rows for (meta.json with a ULID id, the recorded definition)."""
    decision_mission(repo_root, MISSION_SLUG, mission_id=MISSION_ID)


def _open(
    repo_root: Path,
    *,
    step_id: str | None = "step-1",
    slot_key: str | None = None,
    input_key: str = "team_size",
    actor: str = "alice",
    dry_run: bool = False,
):
    _setup_meta(repo_root)
    return open_decision(
        repo_root,
        MISSION_SLUG,
        origin_flow=OriginFlow.CHARTER,
        step_id=step_id,
        slot_key=slot_key,
        input_key=input_key,
        question="How large is the team?",
        options=("1-5", "6-20", "20+"),
        actor=actor,
        dry_run=dry_run,
    )


# ---------------------------------------------------------------------------
# T017a — First call returns idempotent=False and creates index + artifact
# ---------------------------------------------------------------------------


def test_first_open_returns_not_idempotent(tmp_path: Path) -> None:
    with patch("specify_cli.decisions.emit.emit_decision_opened", return_value=_EVENT_ID):
        resp = _open(tmp_path)

    assert resp.idempotent is False
    assert resp.decision_id != "DRY_RUN"
    assert len(resp.decision_id) == 26  # ULID

    mission_dir = _mission_dir(tmp_path)
    # Index and artifact should exist
    index = _store.load_index(mission_dir)
    assert len(index.entries) == 1
    artifact = _store.artifact_path(mission_dir, resp.decision_id)
    assert artifact.exists()


# ---------------------------------------------------------------------------
# T017b — Second call with same logical key returns idempotent=True + same id
# ---------------------------------------------------------------------------


def test_second_open_same_logical_key_is_idempotent(tmp_path: Path) -> None:
    with patch("specify_cli.decisions.emit.emit_decision_opened", return_value=_EVENT_ID):
        resp1 = _open(tmp_path)
        resp2 = _open(tmp_path)

    assert resp2.idempotent is True
    assert resp2.decision_id == resp1.decision_id

    # No extra index entries
    index = _store.load_index(_mission_dir(tmp_path))
    assert len(index.entries) == 1


_ARGS = {
    "origin_flow": OriginFlow.SPECIFY,
    "step_id": "step-1",
    "input_key": "team_size",
    "question": "How large?",
    "options": ("1-5",),
    "actor": "alice",
}


def test_second_open_resends_the_same_opening(tmp_path: Path, decision_ledger: PredeterminedLedger) -> None:
    """An identical open re-sends the first opening as the same keyed write (the service answers it once)."""
    _setup_meta(tmp_path)
    first = open_decision(tmp_path, MISSION_SLUG, **_ARGS)
    open_decision(tmp_path, MISSION_SLUG, **_ARGS)

    sent = sent_decision_rows(decision_ledger)
    assert [r.event_type for r in sent] == ["DecisionPointOpened", "DecisionPointOpened"]
    assert sent[0] == sent[1]
    assert sent[0].idempotency_key == f"{MISSION_ID}:{first.decision_id}:DecisionPointOpened"


def test_opening_row_carries_the_entry_and_its_time(tmp_path: Path, decision_ledger: PredeterminedLedger) -> None:
    """The opening is built from the index entry: its ``at`` is the entry's ``created_at``, never a later clock."""
    _setup_meta(tmp_path)
    resp = open_decision(tmp_path, MISSION_SLUG, **_ARGS)
    entry = _store.load_index(_mission_dir(tmp_path)).entries[0]

    (row,) = sent_decision_rows(decision_ledger)
    assert row.mission_id == MISSION_ID
    assert row.at == row.payload["state_entered_at"] == entry.created_at.isoformat()
    assert row.payload["decision_point_id"] == resp.decision_id
    assert (row.payload["origin_flow"], row.payload["phase"], row.payload["step_id"]) == ("specify", "SPECIFY", "step-1")
    assert (row.payload["actor_id"], row.payload["question"], row.payload["options"]) == ("alice", "How large?", ["1-5"])


def test_idempotent_retry_sends_the_opening_an_interrupted_open_never_sent(tmp_path: Path, decision_ledger: PredeterminedLedger) -> None:
    _setup_meta(tmp_path)
    with (
        pytest.raises(RuntimeError, match="emit failed"),
        patch(
            "specify_cli.decisions.emit.emit_decision_opened",
            side_effect=RuntimeError("emit failed"),
        ),
    ):
        open_decision(tmp_path, MISSION_SLUG, **_ARGS)

    mission_dir = _mission_dir(tmp_path)
    persisted = _store.load_index(mission_dir).entries[0]
    assert _store.artifact_path(mission_dir, persisted.decision_id).exists()
    assert sent_decision_rows(decision_ledger) == []

    resp = open_decision(tmp_path, MISSION_SLUG, **_ARGS)

    assert resp.idempotent is True
    assert resp.decision_id == persisted.decision_id
    assert resp.event_id is not None
    (row,) = sent_decision_rows(decision_ledger)
    assert row.event_type == "DecisionPointOpened"
    assert row.payload["decision_point_id"] == persisted.decision_id
    assert row.payload["actor_id"] == "alice"


def test_idempotent_retry_without_persisted_actor_sends_nothing(tmp_path: Path, decision_ledger: PredeterminedLedger) -> None:
    """A legacy entry without its opening actor cannot rebuild the opening: nothing is sent for it."""
    _setup_meta(tmp_path)
    open_decision(tmp_path, MISSION_SLUG, **_ARGS)
    mission_dir = _mission_dir(tmp_path)
    index_path = _store.index_path(mission_dir)
    raw = json.loads(index_path.read_text(encoding="utf-8"))
    raw["entries"][0].pop("opened_by")
    index_path.write_text(json.dumps(raw), encoding="utf-8")
    decision_ledger.writes.clear()

    resp = open_decision(tmp_path, MISSION_SLUG, **_ARGS)

    assert resp.idempotent is True
    assert resp.event_id is None
    assert sent_decision_rows(decision_ledger) == []


def test_on_minted_receives_persisted_id_for_idempotent_open(tmp_path: Path) -> None:
    _setup_meta(tmp_path)
    minted_ids: list[str] = []
    with patch("specify_cli.decisions.emit.emit_decision_opened", return_value=_EVENT_ID):
        resp1 = open_decision(
            tmp_path,
            MISSION_SLUG,
            origin_flow=OriginFlow.CHARTER,
            step_id="step-1",
            input_key="team_size",
            question="How large?",
            options=("1-5",),
            actor="alice",
            on_minted=minted_ids.append,
        )
        resp2 = open_decision(
            tmp_path,
            MISSION_SLUG,
            origin_flow=OriginFlow.CHARTER,
            step_id="step-1",
            input_key="team_size",
            question="How large?",
            options=("1-5",),
            actor="alice",
            on_minted=minted_ids.append,
        )

    assert resp2.idempotent is True
    assert resp2.decision_id == resp1.decision_id
    assert minted_ids == [resp1.decision_id, resp1.decision_id]


def test_on_minted_runs_after_fresh_open_writes_artifact(tmp_path: Path) -> None:
    _setup_meta(tmp_path)
    observations: list[tuple[str, bool]] = []

    def record_minted(decision_id: str) -> None:
        observations.append((decision_id, _store.artifact_path(_mission_dir(tmp_path), decision_id).exists()))

    with patch("specify_cli.decisions.emit.emit_decision_opened", return_value=_EVENT_ID):
        resp = open_decision(
            tmp_path,
            MISSION_SLUG,
            origin_flow=OriginFlow.CHARTER,
            step_id="step-1",
            input_key="team_size",
            question="How large?",
            options=("1-5",),
            actor="alice",
            on_minted=record_minted,
        )

    assert observations == [(resp.decision_id, True)]
    assert _store.artifact_path(_mission_dir(tmp_path), resp.decision_id).exists()


# ---------------------------------------------------------------------------
# T017c — Open on terminal entry raises ALREADY_CLOSED
# ---------------------------------------------------------------------------


def test_open_after_terminal_raises_already_closed(tmp_path: Path) -> None:
    with patch("specify_cli.decisions.emit.emit_decision_opened", return_value=_EVENT_ID):
        resp = _open(tmp_path)

    # Manually transition to terminal
    _store.update_entry(_mission_dir(tmp_path), resp.decision_id, status=DecisionStatus.RESOLVED)

    with pytest.raises(DecisionError) as exc_info, patch("specify_cli.decisions.emit.emit_decision_opened", return_value=_EVENT_ID):
        _open(tmp_path)

    err = exc_info.value
    assert err.code == DecisionErrorCode.ALREADY_CLOSED
    assert err.details["decision_id"] == resp.decision_id


# ---------------------------------------------------------------------------
# T017d — Different input_keys on same step_id produce separate entries
# ---------------------------------------------------------------------------


def test_different_input_keys_produce_separate_entries(tmp_path: Path) -> None:
    _setup_meta(tmp_path)
    with patch("specify_cli.decisions.emit.emit_decision_opened", return_value=_EVENT_ID):
        resp1 = open_decision(
            tmp_path,
            MISSION_SLUG,
            origin_flow=OriginFlow.CHARTER,
            step_id="step-1",
            input_key="team_size",
            question="How large?",
            actor="alice",
        )
        resp2 = open_decision(
            tmp_path,
            MISSION_SLUG,
            origin_flow=OriginFlow.CHARTER,
            step_id="step-1",
            input_key="budget",
            question="What budget?",
            actor="alice",
        )

    assert resp1.decision_id != resp2.decision_id
    index = _store.load_index(_mission_dir(tmp_path))
    assert len(index.entries) == 2


# ---------------------------------------------------------------------------
# T017e — dry_run returns DRY_RUN id with no filesystem side effects
# ---------------------------------------------------------------------------


def test_dry_run_returns_dry_run_id(tmp_path: Path) -> None:
    resp = _open(tmp_path, dry_run=True)
    assert resp.decision_id == "DRY_RUN"
    assert resp.idempotent is False


def test_dry_run_creates_no_index(tmp_path: Path) -> None:
    _open(tmp_path, dry_run=True)
    index_file = _store.index_path(_mission_dir(tmp_path))
    assert not index_file.exists()


def test_dry_run_emits_no_event(tmp_path: Path) -> None:
    with patch("specify_cli.decisions.emit.emit_decision_opened", return_value=_EVENT_ID) as mock_emit:
        _open(tmp_path, dry_run=True)
    mock_emit.assert_not_called()


# ---------------------------------------------------------------------------
# T017f — Missing step_id and slot_key raises MISSING_STEP_OR_SLOT
# ---------------------------------------------------------------------------


def test_missing_step_and_slot_raises_error(tmp_path: Path) -> None:
    _setup_meta(tmp_path)
    with pytest.raises(DecisionError) as exc_info:
        open_decision(
            tmp_path,
            MISSION_SLUG,
            origin_flow=OriginFlow.CHARTER,
            step_id=None,
            slot_key=None,
            input_key="team_size",
            question="Q?",
            actor="alice",
        )

    assert exc_info.value.code == DecisionErrorCode.MISSING_STEP_OR_SLOT


# ---------------------------------------------------------------------------
# Bonus: slot_key works as an alternative identifier
# ---------------------------------------------------------------------------


def test_slot_key_opens_successfully(tmp_path: Path) -> None:
    with patch("specify_cli.decisions.emit.emit_decision_opened", return_value=_EVENT_ID):
        resp = _open(tmp_path, step_id=None, slot_key="slot-abc")
    assert resp.decision_id != "DRY_RUN"
    assert not resp.idempotent


def test_slot_key_idempotent_on_retry(tmp_path: Path) -> None:
    with patch("specify_cli.decisions.emit.emit_decision_opened", return_value=_EVENT_ID):
        resp1 = _open(tmp_path, step_id=None, slot_key="slot-abc")
        resp2 = _open(tmp_path, step_id=None, slot_key="slot-abc")
    assert resp2.idempotent is True
    assert resp2.decision_id == resp1.decision_id
