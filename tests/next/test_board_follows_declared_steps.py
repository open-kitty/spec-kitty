"""The finalized work-package board behaviour of ``next`` follows the declared steps (FR-014).

The never-rewind gate, the board front phase and the finished-board command belong
to the steps that iterate work packages. They apply to a Mission whose recorded
definition declares those steps, never to a Mission Type id: on the base revision
(09c76ee62f) they were keyed on ``mission_type == "software-dev"``, so a supplied
type with a new id declaring software-dev's steps walked its finished board back
through the DAG, and a ``software-dev`` id without those steps was still gated.
Fixture and cell vocabulary: ``test_finished_board_gate_7553.py``.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from specify_cli.status.models import Lane
from tests._support.mission_definition import pinned_as, record_mission_type, strip_lifecycle
from tests.next.test_finished_board_gate_7553 import _GATE_CODES, _assert_awaiting_acceptance, _board, _bridge, _commit, _gated_bridge_call

pytestmark = [pytest.mark.git_repo, pytest.mark.regression]

_FINISHED = {"WP01": Lane.APPROVED, "WP02": Lane.DONE}


def _retype(tmp_path: Path, repo: Path, feature_dir: Path, *, as_id: str, drop: tuple[str, ...] = (), lifecycle: bool = True) -> None:
    """Record ``feature_dir``'s Mission as the pinned software-dev written as ``as_id`` without ``drop`` (and its lifecycle, unless ``lifecycle``)."""
    meta_path = feature_dir / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["mission_type"] = as_id
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    shutil.rmtree(feature_dir / "mission-type")
    source = pinned_as(tmp_path / "definitions" / as_id, "software-dev", as_id=as_id, drop=drop)
    record_mission_type(feature_dir, source=source if lifecycle else strip_lifecycle(source, as_id))
    _commit(repo, f"record {as_id}")


def test_a_new_id_declaring_the_work_package_steps_gets_the_finished_board_answer(tmp_path: Path) -> None:
    repo, slug, feature_dir = _board(tmp_path, _FINISHED)
    _retype(tmp_path, repo, feature_dir, as_id="my-dev")

    decision = _gated_bridge_call(repo, slug)

    _assert_awaiting_acceptance(decision.to_dict(), slug)


def test_a_software_dev_id_without_the_work_package_steps_is_not_gated(tmp_path: Path) -> None:
    repo, slug, feature_dir = _board(tmp_path, _FINISHED)
    # Neither the id nor anything but the declaration grants Work Packages: drop the steps and the lifecycle they move on.
    _retype(tmp_path, repo, feature_dir, as_id="software-dev", drop=("implement", "review"), lifecycle=False)

    decision = _bridge(repo, slug)

    assert decision.error_code not in _GATE_CODES, decision.to_dict()
    assert decision.next_command != f"spec-kitty accept --mission {slug}"


def test_control_the_pinned_software_dev_definition_is_gated(tmp_path: Path) -> None:
    repo, slug, _ = _board(tmp_path, _FINISHED)

    _assert_awaiting_acceptance(_gated_bridge_call(repo, slug).to_dict(), slug)
