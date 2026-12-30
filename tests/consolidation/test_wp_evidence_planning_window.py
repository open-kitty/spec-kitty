"""#7860: a default Mission's planning evidence window runs on its Mission branch, one window per work package.

Before a default Mission (``topology_source: default``) lands, its planning lane writes to its
Mission branch (the coordination branch). The planning-lane credit rule reads each planning work
package from where its recorded work window opens to the Mission branch
(:func:`~specify_cli.consolidation.wp_evidence.planning_evidence_window`, operator ruling
2026-11-25): Mission content authored before the claim never counts (FR-010), the window ends at
the Mission branch (FR-003/FR-004), an unprovable start refuses (NFR-002), and every other shape
has no planning window (FR-006). The ``implementation-ready`` guard reads the recorded work
window instead (FR-024, Operator ruling 28 Dec 2026).

Real git throughout: the Mission is built by hand on its Mission branch. Each status event is recorded
in the Mission's ledger with the head of that branch at the move (``lane_head``, and ``wp_window`` on
the opening moves), as Core stamps it.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from specify_cli.consolidation import wp_evidence
from specify_cli.lanes.compute import PLANNING_LANE_ID
from specify_cli.lanes.models import ExecutionLane, LanesManifest
from specify_cli.lanes.persistence import read_lanes_json, write_lanes_json
from specify_cli.status import read_events
from tests._support.git_cli import git_out
from tests._support.status_seed import seed_status_rows, start_ledger

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

_SLUG = "fx-01M8A725"
_MISSION_BRANCH = f"kitty/mission-{_SLUG}"
_TARGET = "main"
_MISSION_DIR = f"kitty-specs/{_SLUG}"
_IMPLEMENTER = "claude:sonnet:implementer"
_REVIEWER = "codex:gpt:reviewer"
_OWNED = {
    "WP01": "src/m1/**",
    "WP02": f"{_MISSION_DIR}/research/notes.md",
    "WP03": f"{_MISSION_DIR}/research/other.md",
}


@dataclass
class _Fixture:
    repo: Path
    pin: str
    counter: list[int] = field(default_factory=lambda: [0])

    @property
    def feature_dir(self) -> Path:
        return self.repo / _MISSION_DIR

    def manifest(self) -> LanesManifest:
        manifest = read_lanes_json(self.feature_dir)
        assert manifest is not None
        return manifest

    def next_event_id(self) -> str:
        self.counter[0] += 1
        return f"01M8A7{self.counter[0]:020d}"


def _git(repo: Path, *args: str) -> str:
    return git_out(repo, *args).strip()


def _wp_file(wp_id: str) -> str:
    planning = "" if wp_id == "WP01" else "execution_mode: planning_artifact\n"
    return f"---\nwork_package_id: {wp_id}\ntitle: {wp_id}\ndependencies: []\n{planning}owned_files:\n  - {_OWNED[wp_id]}\n---\n# {wp_id}\n"


def _meta(**fields: object) -> dict[str, object]:
    meta: dict[str, object] = {
        "mission_slug": _SLUG,
        "mission_id": "01M8A725AAAAAAAAAAAAAAAAAA",
        "target_branch": _TARGET,
        "topology": "lanes_with_coord",
        "topology_source": "default",
        "mission_branch": _MISSION_BRANCH,
        "coordination_branch": _MISSION_BRANCH,
    }
    meta.update(fields)
    return meta


def _manifest(pin: str, planning_wps: Sequence[str], code_wps: Sequence[str]) -> LanesManifest:
    lanes = [ExecutionLane("lane-a", tuple(code_wps), (_OWNED["WP01"],), (), (), 0)] if code_wps else []
    lanes.append(ExecutionLane(PLANNING_LANE_ID, tuple(planning_wps), tuple(_OWNED[wp] for wp in planning_wps), (), (), 0))
    return LanesManifest(
        version=1,
        mission_slug=_SLUG,
        mission_id="01M8A725AAAAAAAAAAAAAAAAAA",
        mission_branch=_MISSION_BRANCH,
        target_branch=_TARGET,
        lanes=lanes,
        computed_at="2026-11-26T00:00:00+00:00",
        computed_from="test",
        planning_artifact_wps=list(planning_wps),
        planning_commit_sha=pin,
    )


def _commit_file(repo: Path, relpath: str, text: str, message: str) -> str:
    path = repo / relpath
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    _git(repo, "add", "--", relpath)
    _git(repo, "commit", "-qm", message)
    return _git(repo, "rev-parse", "HEAD")


def _event(fx: _Fixture, wp_id: str, from_lane: str, to_lane: str, actor: str) -> dict[str, Any]:
    return {
        "actor": actor,
        "at": f"2026-11-26T00:{fx.counter[0] // 60:02d}:{fx.counter[0] % 60:02d}+00:00",
        "event_id": fx.next_event_id(),
        "evidence": None,
        "execution_mode": "direct_repo",
        "mission_slug": _SLUG,
        "force": False,
        "from_lane": from_lane,
        "reason": None,
        "review_ref": None,
        "to_lane": to_lane,
        "wp_id": wp_id,
    }


def _record(fx: _Fixture, events: Iterable[dict[str, Any]], *, stamped: bool = True) -> None:
    """Record *events*, each with the Mission branch head of the moment unless *stamped* is ``False``."""
    head = _git(fx.repo, "rev-parse", "HEAD")
    for event in events:
        stamps: dict[str, Any] = {"lane_head": head}
        if event["to_lane"] in ("claimed", "in_progress"):
            stamps["wp_window"] = {"schema_version": 1, "open_sha": head}
        if stamped:
            event["policy_metadata"] = {**(event.get("policy_metadata") or {}), **stamps}
        seed_status_rows(fx.feature_dir, [event])


def _claim(fx: _Fixture, wp_id: str, *, stamped: bool = True) -> None:
    _record(fx, [_event(fx, wp_id, "planned", "claimed", _IMPLEMENTER), _event(fx, wp_id, "claimed", "in_progress", _IMPLEMENTER)], stamped=stamped)


def _approve(fx: _Fixture, wp_id: str) -> None:
    _record(
        fx,
        [
            _event(fx, wp_id, "in_progress", "for_review", _IMPLEMENTER),
            _event(fx, wp_id, "for_review", "in_review", _REVIEWER),
            _event(fx, wp_id, "in_review", "approved", _REVIEWER),
        ],
    )


def _build(
    tmp_path: Path,
    *,
    planning_wps: Sequence[str] = ("WP02",),
    code_wps: Sequence[str] = (),
    meta: dict[str, object] | None = None,
    before_claim: Sequence[str] = (),
) -> _Fixture:
    """A Mission whose repository root checkout holds its Mission branch, cut from ``main``.

    *before_claim* owned paths are committed on the Mission branch during planning (FR-010).
    """
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", _TARGET)
    _git(repo, "config", "user.email", "t@example.com")
    _git(repo, "config", "user.name", "Test")
    _git(repo, "config", "commit.gpgsign", "false")
    _commit_file(repo, "README.md", "x\n", "init")
    pin = _git(repo, "rev-parse", "HEAD")
    _git(repo, "switch", "-qc", _MISSION_BRANCH)
    fx = _Fixture(repo, pin)
    fx.feature_dir.mkdir(parents=True)
    (fx.feature_dir / "meta.json").write_text(json.dumps(meta if meta is not None else _meta()), encoding="utf-8")
    (fx.feature_dir / "spec.md").write_text("# Spec\n", encoding="utf-8")
    (fx.feature_dir / "tasks").mkdir()
    for wp_id in (*code_wps, *planning_wps):
        (fx.feature_dir / "tasks" / f"{wp_id}-work.md").write_text(_wp_file(wp_id), encoding="utf-8")
    write_lanes_json(fx.feature_dir, _manifest(pin, planning_wps, code_wps))
    for relpath in before_claim:
        (repo / relpath).parent.mkdir(parents=True, exist_ok=True)
        (repo / relpath).write_text("planning-time draft\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "planning")
    start_ledger(fx.feature_dir)
    return fx


@dataclass(frozen=True)
class _Verdict:
    """What the planning window holds for one work package: the code (``None``: an owned change), the window, why not."""

    code: str | None
    window: tuple[str, str] | None = None
    detail: str = ""


def _verdict(fx: _Fixture, wp_id: str, *, events_readable: bool = True) -> _Verdict:
    """The planning-lane credit rule's reading of *wp_id* (``planning_evidence_window`` diffed for its ``owned_files``)."""
    events = read_events(fx.feature_dir)
    manifest = fx.manifest()
    lane = manifest.lane_for_wp(wp_id)
    assert lane is not None
    try:
        window = wp_evidence.planning_evidence_window(fx.repo, manifest, lane, wp_id, lambda: events if events_readable else None)
    except wp_evidence.PlanningWindowUnresolved as exc:
        return _Verdict(exc.code, detail=exc.detail)
    assert window is not None, "fixture: a planning work package of a default Mission that has not landed"
    patterns, _unresolved, _tasks = wp_evidence.read_wp_ownership(fx.repo, fx.feature_dir.name, fx.feature_dir, [wp_id])
    changed = wp_evidence.has_owned_change(wp_evidence.evidence_paths(fx.repo, window, fx.feature_dir.name), patterns[wp_id])
    return _Verdict(None if changed else wp_evidence.IMPLEMENTATION_MISSING, window)


def _verdicts(fx: _Fixture, wp_ids: Sequence[str]) -> dict[str, str]:
    """Every work package of *wp_ids* whose planning window holds no owned change, with its code."""
    return {wp_id: code for wp_id in wp_ids if (code := _verdict(fx, wp_id).code) is not None}


def _on_target(fx: _Fixture, relpath: str, text: str, message: str) -> str:
    _git(fx.repo, "switch", "-q", _TARGET)
    sha = _commit_file(fx.repo, relpath, text, message)
    _git(fx.repo, "switch", "-q", _MISSION_BRANCH)
    return sha


# ---------------------------------------------------------------- FR-003 / FR-004 / FR-010


def test_owned_work_committed_on_the_mission_branch_after_the_claim_counts(tmp_path: Path) -> None:
    fx = _build(tmp_path)
    _claim(fx, "WP02")
    _commit_file(fx.repo, _OWNED["WP02"], "# notes\n", "feat(WP02): research notes")
    _approve(fx, "WP02")

    assert _verdicts(fx, ["WP02"]) == {}


def test_a_hollow_planning_work_package_is_refused_with_a_window_ending_at_the_mission_branch(tmp_path: Path) -> None:
    fx = _build(tmp_path)
    _claim(fx, "WP02")
    claim_head = _git(fx.repo, "rev-parse", "HEAD")
    _approve(fx, "WP02")

    verdict = _verdict(fx, "WP02")

    assert verdict.code == wp_evidence.IMPLEMENTATION_MISSING
    assert verdict.window == (claim_head, _MISSION_BRANCH)


def test_an_owned_file_authored_before_the_claim_is_not_evidence(tmp_path: Path) -> None:
    """FR-010: a planning-time draft of the owned file must not make a hollow work package pass."""
    fx = _build(tmp_path, before_claim=[_OWNED["WP02"]])
    _claim(fx, "WP02")
    _approve(fx, "WP02")

    assert _verdicts(fx, ["WP02"]) == {"WP02": wp_evidence.IMPLEMENTATION_MISSING}


def test_each_planning_work_package_is_judged_on_its_own_window(tmp_path: Path) -> None:
    fx = _build(tmp_path, planning_wps=("WP02", "WP03"))
    _claim(fx, "WP02")
    _commit_file(fx.repo, _OWNED["WP02"], "# notes\n", "feat(WP02): research notes")
    _claim(fx, "WP03")
    _approve(fx, "WP02")
    _approve(fx, "WP03")

    assert _verdicts(fx, ["WP02", "WP03"]) == {"WP03": wp_evidence.IMPLEMENTATION_MISSING}


# ---------------------------------------------------------------- NFR-002


def test_a_claim_that_recorded_no_window_refuses(tmp_path: Path) -> None:
    fx = _build(tmp_path)
    _claim(fx, "WP02", stamped=False)
    _commit_file(fx.repo, _OWNED["WP02"], "# notes\n", "feat(WP02): research notes")

    verdict = _verdict(fx, "WP02")

    assert verdict.code == wp_evidence.EVIDENCE_WINDOW_UNCOMPUTABLE
    assert _MISSION_BRANCH in verdict.detail


def test_a_window_opened_off_the_mission_branch_refuses(tmp_path: Path) -> None:
    """The recorded open commit is not on the Mission branch and no commit there carries its change."""
    fx = _build(tmp_path)
    _git(fx.repo, "switch", "-qc", "elsewhere")
    _commit_file(fx.repo, "docs/elsewhere.md", "x\n", "docs: on another branch")
    _claim(fx, "WP02")
    _git(fx.repo, "switch", "-q", _MISSION_BRANCH)
    _commit_file(fx.repo, _OWNED["WP02"], "# notes\n", "feat(WP02): research notes")

    assert _verdict(fx, "WP02").code == wp_evidence.EVIDENCE_WINDOW_UNCOMPUTABLE


def test_a_rebased_mission_branch_keeps_its_window_and_approval_end(tmp_path: Path) -> None:
    """A rebase rewrites the recorded heads: both ends follow the commit that carries the same change."""
    fx = _build(tmp_path)
    _claim(fx, "WP02")
    _commit_file(fx.repo, _OWNED["WP02"], "# notes\n", "feat(WP02): research notes")
    _approve(fx, "WP02")
    recorded = _git(fx.repo, "rev-parse", "HEAD")
    _on_target(fx, "docs/moved.md", "moved\n", "docs: the target moved")
    _git(fx.repo, "rebase", "-q", _TARGET)
    rebased = _git(fx.repo, "rev-parse", "HEAD")
    assert rebased != recorded, "fixture: the rebase must rewrite the branch"

    verdict = _verdict(fx, "WP02")

    assert verdict == _Verdict(None, (_git(fx.repo, "rev-parse", "HEAD^"), _MISSION_BRANCH))
    assert wp_evidence.planning_approval_end(fx.repo, fx.manifest(), "WP02", read_events(fx.feature_dir)) == rebased


def test_a_planning_work_package_with_no_opener_refuses(tmp_path: Path) -> None:
    fx = _build(tmp_path)
    _commit_file(fx.repo, _OWNED["WP02"], "# notes\n", "feat(WP02): research notes")

    assert _verdicts(fx, ["WP02"]) == {"WP02": wp_evidence.EVIDENCE_WINDOW_UNCOMPUTABLE}


def _unresolved(fx: _Fixture, wp_id: str) -> wp_evidence.PlanningWindowUnresolved:
    manifest = fx.manifest()
    (lane,) = [lane for lane in manifest.lanes if lane.lane_id == PLANNING_LANE_ID]
    events = read_events(fx.feature_dir)
    with pytest.raises(wp_evidence.PlanningWindowUnresolved) as raised:
        wp_evidence.planning_evidence_window(fx.repo, manifest, lane, wp_id, lambda: events)
    return raised.value


def test_the_unresolved_window_says_whether_an_opener_is_recorded(tmp_path: Path) -> None:
    """Review 7 item 4: no opener needs one reopen; an opener that cannot be proven needs two."""
    fx = _build(tmp_path)
    assert _unresolved(fx, "WP02").opener_recorded is False
    _claim(fx, "WP02", stamped=False)
    assert _unresolved(fx, "WP02").opener_recorded is True


def test_an_unreadable_history_refuses(tmp_path: Path) -> None:
    fx = _build(tmp_path)
    _claim(fx, "WP02")
    _commit_file(fx.repo, _OWNED["WP02"], "# notes\n", "feat(WP02): research notes")

    assert _verdict(fx, "WP02", events_readable=False).code == wp_evidence.IMPLEMENTATION_UNREADABLE


def test_an_unreadable_meta_json_refuses(tmp_path: Path) -> None:
    fx = _build(tmp_path)
    _claim(fx, "WP02")
    _commit_file(fx.repo, _OWNED["WP02"], "# notes\n", "feat(WP02): research notes")
    _approve(fx, "WP02")
    (fx.feature_dir / "meta.json").write_text("{not json", encoding="utf-8")

    with pytest.raises(wp_evidence.PlanningWindowUnresolved) as window_error:
        wp_evidence.planning_evidence_window(fx.repo, fx.manifest(), fx.manifest().lanes[-1], "WP02", lambda: read_events(fx.feature_dir))

    assert window_error.value.code == wp_evidence.IMPLEMENTATION_UNREADABLE


# ---------------------------------------------------------------- FR-006


def test_an_explicit_topology_keeps_the_target_window(tmp_path: Path) -> None:
    meta = _meta()
    del meta["topology_source"]
    fx = _build(tmp_path, meta=meta)
    _claim(fx, "WP02")
    _approve(fx, "WP02")
    _on_target(fx, _OWNED["WP02"], "# notes\n", "feat(WP02): research notes on the target")
    lane = fx.manifest().lanes[-1]

    assert wp_evidence.planning_evidence_window(fx.repo, fx.manifest(), lane, "WP02", lambda: read_events(fx.feature_dir)) is None


def test_a_landed_default_mission_has_no_planning_window(tmp_path: Path) -> None:
    fx = _build(tmp_path, meta=_meta(merged_at="2026-11-26T01:00:00+00:00", merged_into=_TARGET))
    _claim(fx, "WP02")
    _approve(fx, "WP02")
    lane = fx.manifest().lane_for_wp("WP02")
    assert lane is not None

    assert wp_evidence.planning_evidence_window(fx.repo, fx.manifest(), lane, "WP02", lambda: read_events(fx.feature_dir)) is None


def test_a_code_lane_beside_the_planning_lane_has_no_planning_window(tmp_path: Path) -> None:
    fx = _build(tmp_path, code_wps=("WP01",))
    _claim(fx, "WP01")
    _claim(fx, "WP02")
    _commit_file(fx.repo, _OWNED["WP02"], "# notes\n", "feat(WP02): research notes")
    code_lane = fx.manifest().lane_for_wp("WP01")
    assert code_lane is not None

    assert wp_evidence.planning_evidence_window(fx.repo, fx.manifest(), code_lane, "WP01", lambda: read_events(fx.feature_dir)) is None
    assert _verdicts(fx, ["WP02"]) == {}


# ---------------------------------------------------------------- planning_approval_end (#7860 review M1)


def _force_approve(fx: _Fixture, wp_id: str, *, attestation: bool = False) -> str:
    """Record a forced move into ``approved`` (no review), or a no-implementation attestation of it; returns the branch head."""
    event = _event(fx, wp_id, "approved" if attestation else "in_progress", "approved", "operator")
    event["force"] = True
    if attestation:
        event["policy_metadata"] = {"attestation": wp_evidence.NO_IMPLEMENTATION}
    event["reason"] = "operator decision"
    _record(fx, [event])
    return _git(fx.repo, "rev-parse", "HEAD")


@pytest.mark.parametrize("case", ["review_approval", "forced_move_skips_attestation", "no_approval", "not_on_mission_branch"])
def test_planning_approval_end_is_the_head_the_approval_recorded(tmp_path: Path, case: str) -> None:
    """The window end is the Mission branch head the newest approval recorded; with no review approval, the newest forced move (never an attestation)."""
    # ``not_on_mission_branch``: an explicit Mission's planning lane never writes to a Mission branch. Since
    # ADR 2026-11-06-3 Amendment 2026-12-03 an explicit ``lanes_with_coord`` Mission whose planning branch
    # (its target) no checkout holds refuses PLANNING_CHECKOUT_MISSING before this window is read, so the
    # case uses an explicit topology outside that rule (``lanes``) to keep exercising this path.
    explicit_meta = _meta(topology_source="explicit", topology="lanes")
    fx = _build(tmp_path, meta=explicit_meta if case == "not_on_mission_branch" else None)
    _claim(fx, "WP02")
    expected: str | None = None
    if case == "review_approval":
        _approve(fx, "WP02")
        expected = _git(fx.repo, "rev-parse", "HEAD")
    elif case == "forced_move_skips_attestation":
        expected = _force_approve(fx, "WP02")
        _commit_file(fx.repo, _OWNED["WP02"], "# later\n", "feat(WP02): after the approval")
        _force_approve(fx, "WP02", attestation=True)

    _commit_file(fx.repo, _OWNED["WP02"], "# later still\n", "feat(WP02): later")
    events = read_events(fx.feature_dir)
    if expected is not None:
        assert wp_evidence.planning_approval_end(fx.repo, fx.manifest(), "WP02", events) == expected
        return
    with pytest.raises(wp_evidence.PlanningWindowUnresolved) as raised:
        wp_evidence.planning_approval_end(fx.repo, fx.manifest(), "WP02", events)
    assert raised.value.code == wp_evidence.EVIDENCE_WINDOW_UNCOMPUTABLE
    assert ("no approval is recorded for WP02" if case == "no_approval" else "does not write to the Mission branch") in raised.value.detail
