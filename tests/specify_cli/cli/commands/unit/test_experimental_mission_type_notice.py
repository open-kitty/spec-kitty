"""Experimental Mission type notice at the point of use (operator ruling R3).

The ``research`` and ``documentation`` Mission types are experimental
(#4221, #4034, #4906). A doc label alone does not reach the operator, so the
CLI prints one notice -- one constant, one experimental list
(``specify_cli.core.experimental_mission_types``) -- where a type is chosen or
inspected: ``agent mission create``, ``mission list`` (= ``charter
mission-type list``), ``mission info`` and ``mission show``.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from specify_cli.cli.commands.agent import mission_create
from specify_cli.cli.console import console
from specify_cli.core.constants import MISSION_TYPE_DOCUMENTATION, MISSION_TYPE_RESEARCH, MISSION_TYPE_SOFTWARE_DEV
from specify_cli.core import experimental_mission_types
from specify_cli.core.experimental_mission_types import experimental_notice

# The module keeps its one list and one text constant private: production code
# reads them only through ``experimental_notice`` (dead-symbol gate).
EXPERIMENTAL_MISSION_TYPES = experimental_mission_types._EXPERIMENTAL_MISSION_TYPES
EXPERIMENTAL_MISSION_TYPE_NOTICE = experimental_mission_types._EXPERIMENTAL_MISSION_TYPE_NOTICE

pytestmark = [pytest.mark.unit, pytest.mark.fast]

_ISSUES = ("#4221", "#4034", "#4906")
_MARKER = "Experimental Mission type"


@pytest.fixture(autouse=True)
def _plain_narrow_console() -> Any:
    console.set_plain(True)
    previous_width = console.width
    console.width = 80  # the notice soft-wraps: it must stay one greppable line at 80 columns
    yield
    console.width = previous_width


# ---------------------------------------------------------------------------
# The one list and the one constant
# ---------------------------------------------------------------------------


def test_experimental_set_is_research_and_documentation_only() -> None:
    assert set(EXPERIMENTAL_MISSION_TYPES) == {MISSION_TYPE_RESEARCH, MISSION_TYPE_DOCUMENTATION}
    assert experimental_notice([MISSION_TYPE_SOFTWARE_DEV, None]) is None


def test_notice_constant_names_every_tracking_issue() -> None:
    for issue in _ISSUES:
        assert issue in EXPERIMENTAL_MISSION_TYPE_NOTICE


def test_notice_names_only_the_experimental_types_present() -> None:
    assert experimental_notice([MISSION_TYPE_SOFTWARE_DEV]) is None
    assert experimental_notice([]) is None
    single = experimental_notice([MISSION_TYPE_SOFTWARE_DEV, MISSION_TYPE_DOCUMENTATION])
    assert single == EXPERIMENTAL_MISSION_TYPE_NOTICE.format(mission_types=MISSION_TYPE_DOCUMENTATION)
    both = experimental_notice([MISSION_TYPE_DOCUMENTATION, MISSION_TYPE_RESEARCH])
    assert both is not None
    assert f"({MISSION_TYPE_RESEARCH}, {MISSION_TYPE_DOCUMENTATION})" in both


# ---------------------------------------------------------------------------
# agent mission create
# ---------------------------------------------------------------------------


def _mk_create_result(tmp_path: Path, mission_type: str = MISSION_TYPE_SOFTWARE_DEV) -> Any:
    from specify_cli.core.mission_creation import MissionCreationResult

    feature_dir = tmp_path / "kitty-specs" / "001-demo"
    feature_dir.mkdir(parents=True, exist_ok=True)
    return MissionCreationResult(
        feature_dir=feature_dir,
        mission_slug="001-demo",
        mission_number=None,
        meta={"mission_id": "01ABC", "friendly_name": "Demo", "mission_type": mission_type},
        target_branch="main",
        current_branch="main",
    )


@pytest.mark.parametrize("chosen", [MISSION_TYPE_RESEARCH, MISSION_TYPE_DOCUMENTATION])
def test_create_prints_notice_for_experimental_type(tmp_path: Path, capsys: pytest.CaptureFixture[str], chosen: str) -> None:
    mission_create._emit_create_result_phase(_mk_create_result(tmp_path, chosen), resolved_mission_type=chosen, json_output=False)
    out = capsys.readouterr().out
    assert experimental_notice([chosen]) in out
    assert "Mission created: 001-demo" in out


@pytest.mark.parametrize("chosen", [MISSION_TYPE_RESEARCH, MISSION_TYPE_DOCUMENTATION])
def test_create_json_carries_notice_in_payload_only(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str], chosen: str) -> None:
    emitted: dict[str, Any] = {}
    monkeypatch.setattr(mission_create, "_emit_json", lambda payload: emitted.update(payload))
    mission_create._emit_create_result_phase(_mk_create_result(tmp_path, chosen), resolved_mission_type=chosen, json_output=True)
    captured = capsys.readouterr()
    assert emitted["experimental_notice"] == experimental_notice([chosen])
    assert _MARKER not in captured.out + captured.err  # merged streams stay one JSON document


def test_create_json_payload_has_no_notice_key_for_software_dev(tmp_path: Path) -> None:
    payload = mission_create._build_create_payload(_mk_create_result(tmp_path, MISSION_TYPE_SOFTWARE_DEV))
    assert "experimental_notice" not in payload


def test_create_prints_no_notice_for_software_dev(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    mission_create._emit_create_result_phase(_mk_create_result(tmp_path), resolved_mission_type=MISSION_TYPE_SOFTWARE_DEV, json_output=False)
    assert _MARKER not in capsys.readouterr().out


# ---------------------------------------------------------------------------
# spec-kitty next (B8)
# ---------------------------------------------------------------------------


def _mission_dir(tmp_path: Path, mission_type: str) -> Path:
    mission_dir = tmp_path / "kitty-specs" / "m"
    mission_dir.mkdir(parents=True)
    (mission_dir / "meta.json").write_text(f'{{"mission_type": "{mission_type}"}}', encoding="utf-8")
    return mission_dir


@pytest.mark.parametrize("chosen", [MISSION_TYPE_RESEARCH, MISSION_TYPE_DOCUMENTATION])
def test_next_prints_notice_for_experimental_mission(tmp_path: Path, capsys: pytest.CaptureFixture[str], chosen: str) -> None:
    from specify_cli.cli.commands import next_cmd

    owned: Any = SimpleNamespace(mission_dir=_mission_dir(tmp_path, chosen))
    next_cmd._maybe_emit_experimental_notice("m", tmp_path, False, owned=owned)
    out = capsys.readouterr().out
    assert _MARKER in out
    assert chosen in out


def test_next_prints_no_notice_for_software_dev(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from specify_cli.cli.commands import next_cmd

    owned: Any = SimpleNamespace(mission_dir=_mission_dir(tmp_path, MISSION_TYPE_SOFTWARE_DEV))
    next_cmd._maybe_emit_experimental_notice("m", tmp_path, False, owned=owned)
    assert _MARKER not in capsys.readouterr().out


def test_next_json_prints_no_notice(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from specify_cli.cli.commands import next_cmd

    owned: Any = SimpleNamespace(mission_dir=_mission_dir(tmp_path, MISSION_TYPE_RESEARCH))
    next_cmd._maybe_emit_experimental_notice("m", tmp_path, True, owned=owned)
    captured = capsys.readouterr()
    assert _MARKER not in captured.out + captured.err
