"""Regression scenarios for the squash target-presence axis (#7862), from its adversarial review.

The first design judged a lane's change against the commit the lane was cut from. The
review reproduced three false FAILs of ordinary work (a lane that syncs the target and then
edits the merged lines, a lane that renames a file the target edited, a target that changes a
line twice around a sync) and one missed drop (a lane that keeps its own version over a
target revert). The axis now judges each merge of the target into a lane, and the target's
changes after the lane's last such merge, with git's own merge. Each scenario lands with a real
``git merge --squash`` and is judged through ``build_approved_wp_set`` and
``MergeOutcomeVerifier.verify``, as the real squash gate runs them.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from specify_cli.consolidation.reconciliation import MergeOutcomeVerifier, VerifyResult, VerifyStatus, build_approved_wp_set
from specify_cli.lanes.models import ExecutionLane, LanesManifest
from specify_cli.lanes.persistence import write_lanes_json
from tests.consolidation.test_dependency_merge_attribution_7307 import (
    _SHARED,
    _SHARED_BASE,
    _TARGET,
    _approve_chain,
    _branch,
    _commit,
    _git,
    _init_repo,
    _lane,
    _write,
)

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

AUTH = "u/auth.py"
L = "check = False\nlevel = 1\nretries = 3\nmode = 'strict'\ntimeout = 5\n"


def _setup(tmp_path: Path, lanes: list[ExecutionLane], drop: tuple[str, ...] = ()) -> tuple[Path, Path, LanesManifest, str]:
    repo, fd, man, _bootstrap = _init_repo(tmp_path)
    man.lanes = lanes
    for wp in drop:
        (fd / "tasks" / f"{wp}-work.md").unlink()
    write_lanes_json(fd, man)
    _write(repo, AUTH, L)
    base = _commit(repo, "auth base")
    return repo, fd, man, base


def _finish(repo: Path, fd: Path, man: LanesManifest, base: str, fixed: str, approvals: list[tuple[str, str, str]], land_branch: str) -> VerifyResult:
    events: list[dict[str, object]] = []
    for wp, claim_stamp, approve_stamp in approvals:
        _approve_chain(events, wp, claim_stamp=claim_stamp, approve_stamp=approve_stamp)
    (fd / "status.events.jsonl").write_text("".join(json.dumps(e, sort_keys=True) + "\n" for e in events), encoding="utf-8")
    _git(repo, "checkout", "-q", "-b", "target-squash", fixed)
    squashed = subprocess.run(["git", "merge", "--squash", land_branch], cwd=repo, capture_output=True, text=True, check=False)
    assert squashed.returncode == 0, f"fixture: the squash landing is clean: {squashed.stdout} {squashed.stderr}"
    _git(repo, "commit", "-qm", "squash")
    claim = build_approved_wp_set(repo, fd, man, coord_base_ref=base, excluded_window_base=fixed)
    assert claim.refusal is None, f"fixture: the claim is not refused: {claim.refusal}"
    return MergeOutcomeVerifier(repo).verify("target-squash", replace(claim, verify_reachability=False))


def _reverted(res: VerifyResult) -> str:
    assert res.status is VerifyStatus.FAIL
    assert res.divergence is not None and res.divergence.target_change_reverted, res.divergence
    return res.divergence.describe()


def test_lane_builds_on_synced_target_change(tmp_path: Path) -> None:
    repo, fd, man, base = _setup(tmp_path, [_lane("lane-a", "WP01")], drop=("WP02", "WP03"))
    _git(repo, "checkout", "-q", "-b", _branch("lane-a"), base)
    _write(repo, _SHARED, _SHARED_BASE.replace("one", "ONE"))
    _commit(repo, "WP01 start")
    _git(repo, "checkout", "-q", _TARGET)
    _write(repo, AUTH, L.replace("check = False", "check = True"))
    fixed = _commit(repo, "fix")
    _git(repo, "checkout", "-q", _branch("lane-a"))
    _git(repo, "merge", "--no-edit", _TARGET)
    _write(repo, AUTH, L.replace("check = False", "check = True  # enforced since fix"))
    _commit(repo, "WP01 builds on fix")
    a_tip = _git(repo, "rev-parse", "HEAD")
    res = _finish(repo, fd, man, base, fixed, [("WP01", base, a_tip)], _branch("lane-a"))
    assert res.status is VerifyStatus.PASS


def test_dependent_lane_after_reverting_merge(tmp_path: Path) -> None:
    repo, fd, man, base = _setup(tmp_path, [_lane("lane-a", "WP01"), _lane("lane-b", "WP02", ("lane-a",))], drop=("WP03",))
    _git(repo, "checkout", "-q", "-b", _branch("lane-a"), base)
    _write(repo, AUTH, L.replace("check = False", "check = False  # lane"))
    _commit(repo, "WP01")
    _git(repo, "checkout", "-q", _TARGET)
    _write(repo, AUTH, L.replace("check = False", "check = True"))
    fixed = _commit(repo, "fix")
    _git(repo, "checkout", "-q", _branch("lane-a"))
    subprocess.run(["git", "merge", "--no-edit", _TARGET], cwd=repo, capture_output=True, check=False)
    _git(repo, "checkout", "--ours", "--", AUTH)
    _git(repo, "add", "-A")
    _commit(repo, "merge keep lane")
    a_tip = _git(repo, "rev-parse", "HEAD")
    _git(repo, "checkout", "-q", "-b", _branch("lane-b"))
    _write(repo, AUTH, L.replace("check = False", "check = False  # lane").replace("timeout = 5", "timeout = 10"))
    _commit(repo, "WP02")
    b_tip = _git(repo, "rev-parse", "HEAD")
    res = _finish(repo, fd, man, base, fixed, [("WP01", base, a_tip), ("WP02", a_tip, b_tip)], _branch("lane-b"))
    described = _reverted(res)
    assert "lane lane-a, lane-b (WP01, WP02)" in described, "the lane that made the merge is named, not only the lane built atop it"


def test_lane_rename_of_target_edited_file(tmp_path: Path) -> None:
    repo, fd, man, base = _setup(tmp_path, [_lane("lane-a", "WP01")], drop=("WP02", "WP03"))
    _git(repo, "checkout", "-q", "-b", _branch("lane-a"), base)
    _git(repo, "mv", AUTH, "u/auth2.py")
    _commit(repo, "WP01 rename")
    a_tip = _git(repo, "rev-parse", "HEAD")
    _git(repo, "checkout", "-q", _TARGET)
    _write(repo, AUTH, L.replace("check = False", "check = True"))
    fixed = _commit(repo, "fix")
    res = _finish(repo, fd, man, base, fixed, [("WP01", base, a_tip)], _branch("lane-a"))
    assert res.status is VerifyStatus.PASS
    assert "check = True" in _git(repo, "show", "target-squash:u/auth2.py"), "fixture: rename detection carried the fix"


def test_target_changes_same_line_twice_lane_synced_between(tmp_path: Path) -> None:
    repo, fd, man, base = _setup(tmp_path, [_lane("lane-a", "WP01")], drop=("WP02", "WP03"))
    _git(repo, "checkout", "-q", "-b", _branch("lane-a"), base)
    _write(repo, AUTH, L.replace("timeout = 5", "timeout = 10"))
    _commit(repo, "WP01")
    _git(repo, "checkout", "-q", _TARGET)
    _write(repo, AUTH, L.replace("check = False", "check = True"))
    _commit(repo, "fix1")
    _git(repo, "checkout", "-q", _branch("lane-a"))
    _git(repo, "merge", "--no-edit", _TARGET)
    a_tip = _git(repo, "rev-parse", "HEAD")
    _git(repo, "checkout", "-q", _TARGET)
    _write(repo, AUTH, L.replace("check = False", "check = True  # hardened"))
    fixed = _commit(repo, "fix2")
    res = _finish(repo, fd, man, base, fixed, [("WP01", base, a_tip)], _branch("lane-a"))
    assert res.status is VerifyStatus.PASS


def test_lane_merge_reverts_path_lane_never_changed(tmp_path: Path) -> None:
    repo, fd, man, base = _setup(tmp_path, [_lane("lane-a", "WP01")], drop=("WP02", "WP03"))
    _git(repo, "checkout", "-q", "-b", _branch("lane-a"), base)
    _write(repo, _SHARED, _SHARED_BASE.replace("one", "ONE"))
    _commit(repo, "WP01")
    _git(repo, "checkout", "-q", _TARGET)
    _write(repo, AUTH, L.replace("check = False", "check = True"))
    fixed = _commit(repo, "fix")
    _git(repo, "checkout", "-q", _branch("lane-a"))
    _git(repo, "merge", "--no-commit", "--no-ff", _TARGET)
    _git(repo, "checkout", base, "--", AUTH)
    _git(repo, "add", "-A")
    _commit(repo, "merge reverting auth")
    a_tip = _git(repo, "rev-parse", "HEAD")
    res = _finish(repo, fd, man, base, fixed, [("WP01", base, a_tip)], _branch("lane-a"))
    assert res.status is VerifyStatus.FAIL, "the lane holds no state for the path, so blob attribution fails it"
    assert res.divergence is not None and res.divergence.unattributable_blobs


def test_target_reverts_its_own_change_after_lane_synced(tmp_path: Path) -> None:
    repo, fd, man, base = _setup(tmp_path, [_lane("lane-a", "WP01")], drop=("WP02", "WP03"))
    _git(repo, "checkout", "-q", "-b", _branch("lane-a"), base)
    _write(repo, AUTH, L.replace("timeout = 5", "timeout = 10"))
    _commit(repo, "WP01")
    _git(repo, "checkout", "-q", _TARGET)
    _write(repo, AUTH, L.replace("check = False", "check = True"))
    _commit(repo, "fix1")
    _git(repo, "checkout", "-q", _branch("lane-a"))
    _git(repo, "merge", "--no-edit", _TARGET)
    a_tip = _git(repo, "rev-parse", "HEAD")
    _git(repo, "checkout", "-q", _TARGET)
    _git(repo, "revert", "--no-edit", "HEAD")
    fixed = _git(repo, "rev-parse", "HEAD")
    res = _finish(repo, fd, man, base, fixed, [("WP01", base, a_tip)], _branch("lane-a"))
    assert res.status is VerifyStatus.PASS


def test_lane_keeps_its_version_over_a_target_revert(tmp_path: Path) -> None:
    repo, fd, man, base = _setup(tmp_path, [_lane("lane-a", "WP01")], drop=("WP02", "WP03"))
    _git(repo, "checkout", "-q", "-b", _branch("lane-a"), base)
    _write(repo, AUTH, L.replace("timeout = 5", "timeout = 10"))
    _commit(repo, "WP01")
    _git(repo, "checkout", "-q", _TARGET)
    _write(repo, AUTH, L.replace("check = False", "check = True"))
    _commit(repo, "T1 (dangerous)")
    _git(repo, "checkout", "-q", _branch("lane-a"))
    _git(repo, "merge", "--no-edit", _TARGET)
    _write(repo, AUTH, L.replace("check = False", "check = True  # documented").replace("timeout = 5", "timeout = 10"))
    _commit(repo, "WP01 documents check")
    _git(repo, "checkout", "-q", _TARGET)
    _git(repo, "revert", "--no-edit", "HEAD")
    fixed = _git(repo, "rev-parse", "HEAD")
    _git(repo, "checkout", "-q", _branch("lane-a"))
    subprocess.run(["git", "merge", "--no-edit", _TARGET], cwd=repo, capture_output=True, check=False)
    _git(repo, "checkout", "--ours", "--", AUTH)
    _git(repo, "add", "-A")
    _commit(repo, "merge keep lane")
    a_tip = _git(repo, "rev-parse", "HEAD")
    res = _finish(repo, fd, man, base, fixed, [("WP01", base, a_tip)], _branch("lane-a"))
    assert "resolves 'u/auth.py' without the target's change" in _reverted(res)


@pytest.mark.xfail(
    strict=True,
    reason=(
        "Residual (ADR 2026-09-29-1 Amendment 2026-12-22): after a lane merges the target keeping its change, "
        "a later ordinary lane commit that writes the old content back is the lane's own reviewed change and "
        "lands under squash, as under --strategy merge; review is the only guard. Accepted by the Operator, 22 Dec 2026."
    ),
)
def test_a_later_lane_commit_that_undoes_a_merged_target_change_is_not_refused(tmp_path: Path) -> None:
    repo, fd, man, base = _setup(tmp_path, [_lane("lane-a", "WP01")], drop=("WP02", "WP03"))
    _git(repo, "checkout", "-q", "-b", _branch("lane-a"), base)
    _write(repo, AUTH, L.replace("check = False", "check = False  # lane"))
    _commit(repo, "WP01")
    _git(repo, "checkout", "-q", _TARGET)
    _write(repo, AUTH, L.replace("check = False", "check = True"))
    fixed = _commit(repo, "fix")
    _git(repo, "checkout", "-q", _branch("lane-a"))
    subprocess.run(["git", "merge", "--no-edit", _TARGET], cwd=repo, capture_output=True, check=False)
    _git(repo, "checkout", "--theirs", "--", AUTH)
    _git(repo, "add", "-A")
    _commit(repo, "merge keeping the target's version")
    _write(repo, AUTH, L.replace("check = False", "check = False  # lane"))
    a_tip = _commit(repo, "WP01 writes the lane's old version back")
    res = _finish(repo, fd, man, base, fixed, [("WP01", base, a_tip)], _branch("lane-a"))
    assert res.status is not VerifyStatus.PASS
