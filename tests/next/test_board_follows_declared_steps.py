"""The step that hands out work packages is the one that declares it (FR-014).

``next`` reads the board at a step whose recorded definition declares work-package moves, never
at a step or Mission Type id it knows: on the base revision (09c76ee62f) the board behaviour was
keyed on ``mission_type == "software-dev"``. Step ids other than software-dev's own are covered by
``test_definition_driven_steps.py``.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from specify_cli.status.models import Lane
from tests._support.mission_definition import pinned_as, record_mission_type, strip_lifecycle
from runtime.next.decision import DecisionKind
from tests.next.test_position_comes_from_the_run import _board, _bridge, _commit
from tests.runtime._next_mission_scaffold import advance_to_step

pytestmark = [pytest.mark.git_repo, pytest.mark.regression]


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


def test_a_new_id_declaring_the_work_package_steps_hands_out_work(tmp_path: Path) -> None:
    repo, slug, feature_dir = _board(tmp_path, {"WP01": Lane.PLANNED})
    _retype(tmp_path, repo, feature_dir, as_id="my-dev")
    advance_to_step(repo, slug, "my-dev", "implement")

    decision = _bridge(repo, slug)

    assert (decision.kind, decision.action, decision.wp_id) == (DecisionKind.step, "implement", "WP01"), decision.to_dict()


def test_a_software_dev_id_without_the_work_package_steps_hands_out_none(tmp_path: Path) -> None:
    """Neither the id nor anything but the declaration grants Work Packages: drop the steps and the lifecycle they move on."""
    repo, slug, feature_dir = _board(tmp_path, {"WP01": Lane.PLANNED})
    _retype(tmp_path, repo, feature_dir, as_id="software-dev", drop=("implement", "review"), lifecycle=False)

    advance_to_step(repo, slug, "software-dev", "analyze")

    decision = _bridge(repo, slug)

    assert (decision.mission_state, decision.wp_id) == ("accept", None), decision.to_dict()
