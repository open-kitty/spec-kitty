"""Patch-free characterisation of the two bridge adapter behaviours (#2561 WP01).

Two bridge delegates are not pure forwards; each adds behaviour the owning seam
does not have on its own:

* ``_load_feature_runs`` resolves the runs-index path from ``repo_root``
  (``load_feature_runs(_feature_runs_path(repo_root))``);
* ``_build_run_ref`` threads an explicit ``run_ref_cls=`` (its seam-level
  tests live in ``tests/runtime/test_bridge_io.py``).

The mission deletes those delegates and moves their behaviour to the call
sites. A naive rename already regressed once (the grounding prototype), and only
a patch-free test caught it. These tests therefore drive production entry points
and the owning seams, never a removed name on ``runtime_bridge``, so they stay
green and unmodified through WP02-WP05. They reference only the owning seams,
the two kept public re-exports and bridge-owned names.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from runtime.next import runtime_bridge_io
from runtime.next._internal_runtime import MissionRunRef
from tests.runtime._next_mission_scaffold import scaffold_software_dev

pytestmark = [pytest.mark.unit, pytest.mark.fast]

_SLUG = "042-characterise"
_MISSION_TYPE = "software-dev"


# ---------------------------------------------------------------------------
# Run index: _load_feature_runs and _build_run_ref, through the entry points
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def started_run(module_real_events: None, tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[Path, MissionRunRef]]:
    """One real run started once (starting a run bootstraps templates, which is slow)."""
    repo_root = tmp_path_factory.mktemp("characterise-run")
    scaffold_software_dev(repo_root, _SLUG, wps={"WP01": "planned"})
    yield repo_root, runtime_bridge_io.get_or_start_run(_SLUG, repo_root, _MISSION_TYPE)


def test_first_start_returns_a_mission_run_ref_under_the_runs_dir(started_run: tuple[Path, MissionRunRef]) -> None:
    repo_root, run_ref = started_run
    assert isinstance(run_ref, MissionRunRef)
    assert run_ref.mission_key == _MISSION_TYPE
    assert run_ref.run_id
    assert Path(run_ref.run_dir) == repo_root / ".kittify" / "runtime" / "runs" / run_ref.run_id
    assert Path(run_ref.run_dir).is_dir()


def test_second_start_reuses_the_run_read_back_from_the_resolved_index(started_run: tuple[Path, MissionRunRef]) -> None:
    """Proves the index is read from the path derived from ``repo_root``.

    Reading the wrong path (the grounding prototype's regression) would find no
    entry and start a second run with a new ``run_id``.
    """
    repo_root, first = started_run
    again = runtime_bridge_io.get_or_start_run(_SLUG, repo_root, _MISSION_TYPE)
    assert again.run_id == first.run_id
    assert again.run_dir == first.run_dir
    assert again.mission_key == first.mission_key


def test_runs_index_on_disk_maps_the_mission_to_the_started_run(started_run: tuple[Path, MissionRunRef]) -> None:
    repo_root, first = started_run
    index = runtime_bridge_io.load_feature_runs(runtime_bridge_io._feature_runs_path(repo_root))
    entries = [e for e in index.values() if e["run_id"] == first.run_id]
    assert len(entries) == 1
    assert entries[0]["mission_slug"] == _SLUG
    assert entries[0]["mission_type"] == _MISSION_TYPE
    assert runtime_bridge_io._feature_runs_path(repo_root) == repo_root / ".kittify" / "runtime" / "feature-runs.json"


def test_load_feature_runs_of_a_missing_index_is_empty(tmp_path: Path) -> None:
    assert runtime_bridge_io.load_feature_runs(runtime_bridge_io._feature_runs_path(tmp_path)) == {}
