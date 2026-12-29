"""Rendering and wiring units of ``consolidation.origin_gate`` (#5780).

The verdict engine and policy are covered by ``tests/specify_cli/git/test_origin_freshness.py``;
these pin what the executor-side wrapper adds: lane selection inputs, the refusal it raises and the warnings
it returns; the executor's ``_enforce_origin_gate`` prints them and exits 1. The wrapper is exercised at its own boundary (the
freshness check and the seam are replaced), never by reordering assertions.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import typer

from specify_cli.consolidation import executor, origin_gate
from specify_cli.consolidation.state import ConsolidationState, MergeAmbiguousStateError
from specify_cli.git.origin_freshness import FreshnessState, FreshnessVerdict, OriginFreshnessRefused
from specify_cli.lanes.persistence import CorruptLanesError

pytestmark = pytest.mark.fast

_SLUG = "terminus-01M5001A"
_LANE = "kitty/mission-terminus-01M5001A-lane-a"


def _verdict(branch: str, state: FreshnessState, *, behind: int = 0) -> FreshnessVerdict:
    return FreshnessVerdict(branch=branch, remote="origin", state=state, behind=behind, remote_sha="a" * 40)


def _seam(tmp_path: Path) -> Any:
    return SimpleNamespace(repo_root=tmp_path, mission_slug=_SLUG, read_dir=lambda kind: tmp_path)


class _Outcome:
    """What one gate run produced: the warnings it returned, or the refusal text it raised."""

    def __init__(self) -> None:
        self.lines: list[str] = []
        self.refused = False

    @property
    def text(self) -> str:
        return "\n".join(self.lines)


@pytest.fixture
def console() -> _Outcome:
    return _Outcome()


@pytest.fixture
def stub(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> SimpleNamespace:
    """Boundary stubs: the lanes selected and their freshness verdicts."""
    state = SimpleNamespace(
        verdicts=[_verdict(_LANE, FreshnessState.UP_TO_DATE)],
        calls=[],
        resume_flags=[],
    )

    def fake_check(repo: Path, branches: list[str]) -> list[FreshnessVerdict]:
        state.calls.append(list(branches))
        verdicts: list[FreshnessVerdict] = state.verdicts
        return verdicts

    monkeypatch.setattr(origin_gate, "check_branches", fake_check)

    def fake_lane_branches(seam: object, *, resume: bool) -> list[str]:
        state.resume_flags.append(resume)
        return [_LANE]

    monkeypatch.setattr(origin_gate, "origin_lane_branches", fake_lane_branches)
    monkeypatch.delenv("SPEC_KITTY_ORIGIN_CHECK", raising=False)
    return state


def _run(tmp_path: Path, outcome: _Outcome, origin_check: str | None = None) -> None:
    try:
        outcome.lines.extend(origin_gate.check_origin_before_status_dir(tmp_path, _seam(tmp_path), origin_check))
    except OriginFreshnessRefused as exc:
        outcome.refused = True
        outcome.lines.append(str(exc))


def test_up_to_date_checks_once_and_prints_nothing(stub: SimpleNamespace, console: _Outcome, tmp_path: Path) -> None:
    _run(tmp_path, console)
    assert stub.calls == [[_LANE]]
    assert stub.resume_flags == [True]  # consolidate may be a resume: the lanes a record already consolidated are skipped
    assert console.lines == []


def test_a_stale_lane_refuses(stub: SimpleNamespace, console: _Outcome, tmp_path: Path) -> None:
    stub.verdicts = [_verdict(_LANE, FreshnessState.BEHIND, behind=2)]
    _run(tmp_path, console)
    assert console.refused
    assert console.text.startswith(f"ORIGIN_LANE_STALE: {_LANE}")


def test_off_contacts_nothing_and_says_so(stub: SimpleNamespace, console: _Outcome, tmp_path: Path) -> None:
    _run(tmp_path, console, "off")
    assert stub.calls == []
    assert len(console.lines) == 1 and "no remote was contacted" in console.text


def test_the_origin_check_flag_is_threaded_through_to_the_policy(stub: SimpleNamespace, console: _Outcome, tmp_path: Path) -> None:
    stub.verdicts = [_verdict(_LANE, FreshnessState.BEHIND, behind=3)]
    _run(tmp_path, console, "warn")
    assert "ORIGIN_LANE_STALE" in console.text
    assert "source: flag" in console.text
    assert "continuing" in console.text


# --- lane selection inputs ---------------------------------------------------------------


def test_origin_lane_branches_are_empty_without_a_readable_manifest(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(origin_gate, "read_lanes_json", lambda directory: None)
    assert origin_gate.origin_lane_branches(_seam(tmp_path), resume=True) == []

    def corrupt(directory: Path) -> None:
        raise CorruptLanesError("bad")

    monkeypatch.setattr(origin_gate, "read_lanes_json", corrupt)
    assert origin_gate.origin_lane_branches(_seam(tmp_path), resume=True) == []


def test_origin_lane_branches_pass_the_resume_progress_only_when_resuming(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    seen: dict[str, object] = {}
    manifest = object()
    monkeypatch.setattr(origin_gate, "read_lanes_json", lambda directory: manifest)
    monkeypatch.setattr(origin_gate, "_completed_wps", lambda seam: frozenset({"WP01"}))

    def select(repo: Path, slug: str, given: object, *, completed_wps: frozenset[str]) -> list[str]:
        seen.update(manifest=given, completed=completed_wps)
        return [_LANE]

    monkeypatch.setattr(origin_gate, "approved_lane_branches", select)
    assert origin_gate.origin_lane_branches(_seam(tmp_path), resume=True) == [_LANE]
    assert seen == {"manifest": manifest, "completed": frozenset({"WP01"})}
    # Without resume no persisted record is read, so every lane is checked.
    assert origin_gate.origin_lane_branches(_seam(tmp_path), resume=False) == [_LANE]
    assert seen["completed"] == frozenset()


def _stub_identity(monkeypatch: pytest.MonkeyPatch, mission_id: str | None) -> None:
    monkeypatch.setattr(origin_gate, "resolve_mission_identity", lambda directory: SimpleNamespace(mission_id=mission_id))


def test_completed_wps_come_from_the_persisted_record(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _stub_identity(monkeypatch, "01M5001A" + "0" * 18)
    record = ConsolidationState(mission_id="x", mission_slug=_SLUG, target_branch="main", wp_order=["WP01", "WP02"], completed_wps=["WP01"])
    monkeypatch.setattr(origin_gate, "load_state", lambda repo, mission_id: record)
    assert origin_gate._completed_wps(_seam(tmp_path)) == frozenset({"WP01"})


def test_completed_wps_fall_back_to_the_slug_key_and_to_empty_without_a_record(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _stub_identity(monkeypatch, None)
    keys: list[object] = []

    def load(repo: Path, mission_id: object) -> None:
        keys.append(mission_id)

    monkeypatch.setattr(origin_gate, "load_state", load)
    assert origin_gate._completed_wps(_seam(tmp_path)) == frozenset()
    assert keys == [_SLUG]


def test_unreadable_record_over_selects_instead_of_failing(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _stub_identity(monkeypatch, "id")

    def ambiguous(repo: Path, mission_id: object) -> None:
        raise MergeAmbiguousStateError("two records")

    monkeypatch.setattr(origin_gate, "load_state", ambiguous)
    assert origin_gate._completed_wps(_seam(tmp_path)) == frozenset()


# --- the executor prints and exits ---------------------------------------------------------


class _Printer:
    def __init__(self) -> None:
        self.lines: list[str] = []

    def print(self, text: str, **_: object) -> None:
        self.lines.append(text)


@pytest.fixture
def printer(monkeypatch: pytest.MonkeyPatch) -> _Printer:
    fake = _Printer()
    monkeypatch.setattr(executor, "console", fake)
    return fake


def test_executor_prints_the_refusal_and_exits_one(monkeypatch: pytest.MonkeyPatch, printer: _Printer, tmp_path: Path) -> None:
    refusal = OriginFreshnessRefused("ORIGIN_LANE_STALE", ["ORIGIN_LANE_STALE"], [], "ORIGIN_LANE_STALE: lane-a is behind")

    def refuse(*_: object) -> list[str]:
        raise refusal

    monkeypatch.setattr(executor, "check_origin_before_status_dir", refuse)
    with pytest.raises(typer.Exit) as raised:
        executor._enforce_origin_gate(tmp_path, _seam(tmp_path), None)
    assert raised.value.exit_code == 1
    assert printer.lines == ["ORIGIN_LANE_STALE: lane-a is behind"]


def test_executor_prints_warnings_and_continues(monkeypatch: pytest.MonkeyPatch, printer: _Printer, tmp_path: Path) -> None:
    monkeypatch.setattr(executor, "check_origin_before_status_dir", lambda *_: ["first", "second"])
    executor._enforce_origin_gate(tmp_path, _seam(tmp_path), "warn")
    assert printer.lines == ["first", "second"]
