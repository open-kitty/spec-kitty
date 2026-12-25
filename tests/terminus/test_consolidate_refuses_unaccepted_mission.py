"""``consolidate`` refuses a Mission whose acceptance was never recorded (#8241).

Witnessed on main before the fix: a Mission with every work package approved and no ``accept``
(``meta.json`` without ``accepted_at``) landed on ``main``, exit 0, "Reconciliation verified", no
warning. The run is now refused up front, pre-lock and before any snapshot, with
``ACCEPTANCE_NOT_RECORDED``; ``--dry-run`` reports the same code. The control: the same Mission, accepted, still lands.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.terminus.conftest import CoordMission, blob_present_at
from tests.terminus.conftest import _git as git
from tests.terminus.retarget_support import CODE_FILE, PREFLIGHT_LINE, dry_run
from tests.terminus.rollback_harness import flat, reflog_shas
from tests.terminus.test_target_override_recorded_target_unwritable import _branches, _consolidate, _lanes, _merge_records

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

_CODE = "ACCEPTANCE_NOT_RECORDED"
_TARGET = "main"
_ACCEPTANCE_KEYS = ("accepted_at", "accepted_by", "acceptance_mode")


def _rewrite_meta(mission: CoordMission, *, accepted: bool) -> None:
    """Commit the root checkout's ``meta.json`` with or without the acceptance record ``accept`` writes."""
    path = mission.feature_dir / "meta.json"
    meta = json.loads(path.read_text(encoding="utf-8"))
    if accepted:
        meta.update({"accepted_at": "2026-12-14T00:00:00+00:00", "accepted_by": "operator", "acceptance_mode": "local"})
    else:
        for key in _ACCEPTANCE_KEYS:
            meta.pop(key, None)
    path.write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    git(mission.repo, "add", str(path))
    git(mission.repo, "commit", "-qm", "test: set the acceptance record")


def _snapshot(mission: CoordMission) -> tuple[dict[str, str], list[str]]:
    return _branches(mission), reflog_shas(mission, _TARGET)


def _unaccepted(tmp_path: Path, mid8: str) -> CoordMission:
    mission = _lanes(tmp_path, mid8)
    _rewrite_meta(mission, accepted=False)
    return mission


def test_an_unaccepted_mission_is_refused_before_any_branch_moves_and_lands_once_accepted(tmp_path: Path) -> None:
    mission = _unaccepted(tmp_path, "01M8241A")
    before = _snapshot(mission)

    forecast, payload = dry_run(mission)
    assert forecast.returncode == 1, flat(forecast)
    assert payload.get("error_code") == _CODE, payload

    result = _consolidate(mission)

    output = flat(result)
    assert result.returncode == 1, output
    assert _CODE in output and PREFLIGHT_LINE in output, output
    assert f"spec-kitty accept --mission {mission.slug}" in output, output
    assert "Reconciliation verified" not in output, output
    assert "Traceback" not in result.stderr, result.stderr
    assert _snapshot(mission) == before, f"no branch may move. output={output}"
    assert _merge_records(mission) == [], output
    assert not blob_present_at(mission.repo, _TARGET, CODE_FILE), output

    # Control: the same Mission, once its acceptance is recorded, consolidates.
    _rewrite_meta(mission, accepted=True)
    landed = _consolidate(mission)
    assert landed.returncode == 0, flat(landed)
    assert blob_present_at(mission.repo, _TARGET, CODE_FILE)


def test_an_accepted_mission_dry_run_is_not_refused(tmp_path: Path) -> None:
    mission = _lanes(tmp_path, "01M8241B")
    forecast, payload = dry_run(mission)
    assert forecast.returncode == 0, flat(forecast)
    assert payload.get("error_code") != _CODE, payload


@pytest.mark.parametrize("exemption", [None, "merged_at", "merge_record", "slug_keyed_merge_record"])
def test_the_verdict_exempts_a_recorded_landing_and_a_run_in_flight(tmp_path: Path, exemption: str | None) -> None:
    """A Mission already consolidated (``merged_at``) or with a merge record is not refused; nothing else is exempt."""
    from specify_cli.consolidation.preflight_acceptance import acceptance_not_recorded_refusal
    from specify_cli.consolidation.preflight_retarget import merge_record_key
    from specify_cli.consolidation.state import ConsolidationState, get_state_path, save_state

    mission = _unaccepted(tmp_path, "01M8241D")
    if exemption == "merged_at":
        path = mission.feature_dir / "meta.json"
        meta = json.loads(path.read_text(encoding="utf-8"))
        meta["merged_at"] = "2026-12-14T00:00:00+00:00"
        path.write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    elif exemption in ("merge_record", "slug_keyed_merge_record"):
        # A legacy run's record keyed by the slug, not the mission_id: the executor still finds it on --resume.
        key = mission.slug if exemption == "slug_keyed_merge_record" else merge_record_key(mission.repo, mission.slug)
        save_state(ConsolidationState(mission_id=key, mission_slug=mission.slug, target_branch=_TARGET, wp_order=["WP01"]), mission.repo)
        assert get_state_path(mission.repo, key).exists()

    verdict = acceptance_not_recorded_refusal(mission.repo, mission.slug, target_branch=_TARGET)

    if exemption is None:
        assert verdict is not None and verdict.error_code == _CODE
    else:
        assert verdict is None


def test_acceptance_is_refused_before_the_origin_gate_contacts_an_unreachable_remote(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The check is local, so an unaccepted Mission whose remote is unreachable is told it is unaccepted, not ORIGIN_UNREACHABLE."""
    from tests._support.two_clone import attach_and_push, isolated_git_env, make_bare_remote, unreachable_remote

    isolated_git_env(monkeypatch, tmp_path)
    mission = _unaccepted(tmp_path, "01M8241E")
    attach_and_push(mission.repo, make_bare_remote(tmp_path), [mission.target_branch, *mission.lane_branches.values()])
    unreachable_remote(mission.repo)
    before = _snapshot(mission)

    result = _consolidate(mission, "--origin-check", "enforce")

    output = flat(result)
    assert result.returncode == 1, output
    assert _CODE in output and "ORIGIN_UNREACHABLE" not in output, output
    assert _snapshot(mission) == before, output

    # Control: once accepted, the same run reaches the origin gate, which refuses the unreachable remote.
    _rewrite_meta(mission, accepted=True)
    gated = _consolidate(mission, "--origin-check", "enforce")
    assert gated.returncode == 1 and "ORIGIN_UNREACHABLE" in flat(gated), flat(gated)


def test_a_corrupt_meta_json_fails_closed(tmp_path: Path) -> None:
    """No acceptance can be read from an undecodable ``meta.json``: refused, the reason named."""
    from specify_cli.consolidation.preflight_acceptance import acceptance_not_recorded_refusal

    mission = _unaccepted(tmp_path, "01M8241F")
    (mission.feature_dir / "meta.json").write_text("{not json", encoding="utf-8")

    verdict = acceptance_not_recorded_refusal(mission.repo, mission.slug, target_branch=_TARGET)

    assert verdict is not None and verdict.error_code == _CODE
    assert "cannot be read" in verdict.message


def test_an_absent_meta_json_defers_to_the_placement_refusal(tmp_path: Path) -> None:
    """An absent ``meta.json`` is not a missing acceptance (the checkout may not hold the Mission's metadata).

    The placement seam's own refusal owns that case and names the branch to check out; the CLI-level
    proof is ``tests/specify_cli/consolidation/test_single_branch_consolidate_e2e.py::
    test_consolidate_from_target_names_the_mission_branch_when_lanes_json_is_absent``.
    """
    from specify_cli.consolidation.preflight_acceptance import acceptance_not_recorded_refusal

    mission = _unaccepted(tmp_path, "01M8241G")
    (mission.feature_dir / "meta.json").unlink()

    assert acceptance_not_recorded_refusal(mission.repo, mission.slug, target_branch=_TARGET) is None
