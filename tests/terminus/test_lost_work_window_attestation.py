"""Reviewed work whose work window is lost lands only on the operator's recorded word (Operator ruling, 29 Dec 2026).

Under Open Packs v0.6.0 ``implementation-ready`` decides ``approved -> done``, the move
``consolidate`` records. A work package claimed before its moves recorded a work window has none to
judge, so ``consolidate`` refuses before any branch moves and names ``--attest-lost-window``. The
attestation lifts that one gap, never a window that can be read and holds no owned change.

Driven through the real ``spec-kitty consolidate`` (a subprocess); the window-less claim is a log
recorded before the key existed.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from tests._support.mission_definition import record_mission_type, record_renamed
from tests._support.status_seed import edit_status_rows, recorded_facts, status_rows
from tests.terminus.conftest import CoordMission, _git, blob_present_at, git_rev, run_terminus
from tests.terminus.mixed_lane_support import collapse
from tests.terminus.post_approval_support import WP01_PATH, WP02_PATH, Topology, build_post_approval_mission

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

_FLAG = "--attest-lost-window"
_CODE = "LANDING_EVIDENCE_REFUSED"
_REASON = "read lane-a against the review: the work is there"


def _build(tmp_path: Path, topology: Topology) -> CoordMission:
    """Two approved work packages of a Mission that recorded the pinned Open Packs definition."""
    mission = build_post_approval_mission(tmp_path, topology)
    record_mission_type(mission.feature_dir)
    _git(mission.repo, "add", "-A", "kitty-specs")
    _git(mission.repo, "commit", "-qm", "chore: record the Mission Type")
    return mission


def _consolidate(mission: CoordMission, *flags: str) -> tuple[int, str]:
    result = run_terminus(mission, ["consolidate", "--mission", mission.slug, "--yes", *flags])
    return result.returncode, collapse(result.stdout + "\n" + result.stderr)


def _attest(wp_id: str) -> tuple[str, ...]:
    return (_FLAG, wp_id, "--attest-reason", _REASON)


def _log(mission: CoordMission) -> list[dict[str, object]]:
    return status_rows(mission.feature_dir)


def _attestations(mission: CoordMission) -> list[dict[str, object]]:
    return [event for event in _log(mission) if (event.get("policy_metadata") or {}).get("attestation") == "lost_window"]  # type: ignore[attr-defined]


def test_an_attestation_lands_work_whatever_the_landed_state_is_called(tmp_path: Path) -> None:
    mission = build_post_approval_mission(tmp_path, "lanes")
    record_renamed(mission.feature_dir, {"done": "canceled", "canceled": "done"}, evidence_guards=True)
    _git(mission.repo, "add", "-A", "kitty-specs")
    _git(mission.repo, "commit", "-qm", "chore: record the Mission Type")
    _edit_window(mission, "WP01", None)
    rc, flat = _consolidate(mission)
    assert rc == 1 and "WP01 [EVIDENCE_WINDOW_UNCOMPUTABLE]" in flat, flat

    rc, flat = _consolidate(mission, *_attest("WP01"))

    assert rc == 0, flat
    (landing,) = _attestations(mission)
    assert (landing["wp_id"], landing["from_lane"], landing["to_lane"]) == ("WP01", "approved", "canceled")


def _edit_window(mission: CoordMission, wp_id: str, open_sha: str | None) -> None:
    """Record *wp_id*'s work window differently: opened at *open_sha*, or never recorded (``None``)."""

    def _reopened(row: dict[str, Any]) -> dict[str, Any] | None:
        metadata = row.get("policy_metadata")
        if row["wp_id"] != wp_id or not isinstance(metadata, dict) or "wp_window" not in metadata:
            return None
        kept = {key: value for key, value in metadata.items() if key != "wp_window"}
        return {**row, "policy_metadata": kept if open_sha is None else {**kept, "wp_window": {"schema_version": 1, "open_sha": open_sha}}}

    edit_status_rows(mission.feature_dir, _reopened)


@pytest.mark.parametrize("topology", ["lanes", "coord"])
def test_a_lost_window_refuses_before_anything_moves_and_an_attestation_lands_it(tmp_path: Path, topology: Topology) -> None:
    mission = _build(tmp_path, topology)
    _edit_window(mission, "WP01", None)
    target = git_rev(mission.repo, mission.target_branch)
    log_before = _log(mission)

    for preview in ((), ("--dry-run",)):
        rc, flat = _consolidate(mission, *preview)
        assert rc == 1 and _CODE in flat and "WP01 [EVIDENCE_WINDOW_UNCOMPUTABLE]" in flat, flat
        assert f"spec-kitty consolidate --mission {mission.slug} {_FLAG} WP01 --attest-reason" in flat, "the remedy is a full command"
        assert "WP02 [" not in flat, "a work package with a window is not named"
    rc, flat = _consolidate(mission, _FLAG, "WP01")
    assert rc == 2 and f"{_FLAG} requires --attest-reason" in flat, flat
    rc, flat = _consolidate(mission, "--dry-run", *_attest("WP01"))
    assert rc == 0, f"the forecast lifts what the run would lift:\n{flat}"
    assert git_rev(mission.repo, mission.target_branch) == target and _log(mission) == log_before, "nothing moved and nothing was recorded"

    rc, flat = _consolidate(mission, *_attest("WP01"))
    assert rc == 0, flat
    assert blob_present_at(mission.repo, mission.target_branch, WP01_PATH) and blob_present_at(mission.repo, mission.target_branch, WP02_PATH)
    (landing,) = _attestations(mission)
    assert (landing["wp_id"], landing["from_lane"], landing["to_lane"], landing["force"]) == ("WP01", "approved", "done", False), (
        "the declared landing move carries it"
    )
    assert _REASON in str(landing["reason"]) and landing["policy_metadata"]["attested_by"]  # type: ignore[index]
    facts = recorded_facts(mission.feature_dir, "landing")
    assert {fact["wp_id"]: fact["target"] for fact in facts} == {"WP01": mission.target_branch, "WP02": mission.target_branch}
    assert not [event for event in _log(mission) if event.get("from_lane") == event.get("to_lane") and "from_lane" in event], "no self-transition is written"
    reviewers = {event["wp_id"]: event["evidence"]["review"]["reviewer"] for event in _log(mission) if event.get("to_lane") == "done"}  # type: ignore[index]
    assert reviewers["WP01"] == reviewers["WP02"], "the attesting operator is not named as the reviewer"


def test_the_printed_command_keeps_the_attestations_already_given(tmp_path: Path) -> None:
    mission = _build(tmp_path, "lanes")
    for wp_id in ("WP01", "WP02"):
        _edit_window(mission, wp_id, None)

    rc, flat = _consolidate(mission, *_attest("WP01"))

    assert rc == 1 and _CODE in flat, flat
    assert f"spec-kitty consolidate --mission {mission.slug} {_FLAG} WP01 {_FLAG} WP02 --attest-reason" in flat, flat


def test_an_attestation_does_not_lift_a_window_that_holds_no_owned_change(tmp_path: Path) -> None:
    mission = _build(tmp_path, "lanes")
    _edit_window(mission, "WP01", git_rev(mission.repo, mission.lane_branches["WP01"]))

    rc, flat = _consolidate(mission)
    assert rc == 1 and "WP01 [IMPLEMENTATION_MISSING]" in flat and _FLAG not in flat, flat
    rc, flat = _consolidate(mission, *_attest("WP01"))
    assert rc == 1 and f"{_FLAG} applies only to" in flat, flat
    assert not _attestations(mission)


def test_an_attestation_for_a_work_package_with_a_window_is_refused(tmp_path: Path) -> None:
    mission = _build(tmp_path, "lanes")

    rc, flat = _consolidate(mission, *_attest("WP02"))

    assert rc == 1 and "not one: WP02. Nothing was recorded." in flat, flat
    assert not _attestations(mission)
