"""The squash target-presence axis (#7862, ``TARGET_CHANGE_REVERTED``): what it refuses and what it lets through.

The red-first reproduction (``test_squash_dropped_target_change_p0_repro_7862.py``) pins the
outcome for the issue's exact shape. These cases pin the rule the Operator ruled on 21 Dec 2026
(ADR ``2026-09-29-1`` Amendment 2026-12-22): a path the target changed after the lane was cut must
land as the target's own state or as the clean merge of the target's change and the approved
change. The negative cases matter as much as the positive ones: a tool-made clean merge and a
resolution that keeps the target's version must still PASS, or the axis would refuse ordinary
work.

Driven through the gate's public entry points, as the real squash run and the ``--dry-run``
forecast use them.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from specify_cli.consolidation.reconciliation import ApprovedWpCommitSet, MergeOutcomeVerifier, VerifyResult, VerifyStatus, build_approved_wp_set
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

_AUTH = "lib/auth.py"
_LINES = "check = False\nlevel = 1\nretries = 3\nmode = 'strict'\ntimeout = 5\n"
_KEEP_LANE = "keep-lane"
_KEEP_TARGET = "keep-target"
_AUTO = "auto"


def _land(tmp_path: Path, *, lane_auth: str, target_auth: str | None, resolution: str) -> tuple[Path, ApprovedWpCommitSet, str]:
    """Build the lane, the target change, the lane's pre-approval merge of the target and the squash landing.

    *target_auth* ``None`` deletes the path on the target. *resolution* is how the lane resolves
    its merge of the target: ``auto`` (git's own clean merge, which must succeed), ``keep-lane``
    or ``keep-target``. Returns the repo, the claim and the landed ref.
    """
    repo, feature_dir, manifest, _bootstrap = _init_repo(tmp_path)
    manifest.lanes = [_lane("lane-a", "WP01")]
    for wp_id in ("WP02", "WP03"):
        (feature_dir / "tasks" / f"{wp_id}-work.md").unlink()
    write_lanes_json(feature_dir, manifest)
    _write(repo, _AUTH, _LINES)
    base = _commit(repo, "auth: base")

    _git(repo, "checkout", "-q", "-b", _branch("lane-a"), base)
    _write(repo, _AUTH, lane_auth)
    _write(repo, _SHARED, _SHARED_BASE.replace("one", "ONE-approved"))
    _commit(repo, "WP01: edit auth.py and its owned file")

    _git(repo, "checkout", "-q", _TARGET)
    if target_auth is None:
        _git(repo, "rm", "-q", _AUTH)
    else:
        _write(repo, _AUTH, target_auth)
    fixed = _commit(repo, "auth: change on the target")

    _git(repo, "checkout", "-q", _branch("lane-a"))
    merged = subprocess.run(["git", "merge", "--no-edit", _TARGET], cwd=repo, check=False, capture_output=True)
    if resolution == _AUTO:
        assert merged.returncode == 0, f"fixture: the lane's merge of the target must be clean: {merged.stdout!r} {merged.stderr!r}"
    else:
        _git(repo, "checkout", "--ours" if resolution == _KEEP_LANE else "--theirs", "--", _AUTH)
        _git(repo, "add", "-A")
        _commit(repo, "merge the target, resolving auth.py")
    reviewed_tip = _git(repo, "rev-parse", "HEAD")

    events: list[dict[str, object]] = []
    _approve_chain(events, "WP01", claim_stamp=base, approve_stamp=reviewed_tip)
    (feature_dir / "status.events.jsonl").write_text("".join(json.dumps(e, sort_keys=True) + "\n" for e in events), encoding="utf-8")

    _git(repo, "checkout", "-q", "-b", "target-squash", fixed)
    _git(repo, "merge", "--squash", _branch("lane-a"))
    _git(repo, "commit", "-qm", "squash lane-a")

    claim = build_approved_wp_set(repo, feature_dir, manifest, coord_base_ref=base, excluded_window_base=fixed)
    assert claim.refusal is None, f"fixture: the reviewed resolution is not refused at claim time; got {claim.refusal}"
    return repo, replace(claim, verify_reachability=False), "target-squash"


def _verify(repo: Path, claim: ApprovedWpCommitSet, landed: str) -> VerifyResult:
    return MergeOutcomeVerifier(repo).verify(landed, claim)


def test_a_resolution_that_keeps_the_lanes_version_over_a_target_change_fails(tmp_path: Path) -> None:
    repo, claim, landed = _land(
        tmp_path,
        lane_auth=_LINES.replace("check = False", "check = False  # lane: documented"),
        target_auth=_LINES.replace("check = False", "check = True"),
        resolution=_KEEP_LANE,
    )

    result = _verify(repo, claim, landed)

    assert result.status is VerifyStatus.FAIL
    assert result.divergence is not None
    assert [entry.path for entry in result.divergence.target_change_reverted] == [_AUTH]
    assert result.divergence.target_change_reverted[0].clean_merge is None, "the two changes conflict: no clean merge exists"
    described = result.divergence.describe()
    assert "TARGET_CHANGE_REVERTED" in described
    assert "WP01" in described and "lane-a" in described


def test_the_dry_run_forecast_refuses_the_same_landing(tmp_path: Path) -> None:
    repo, claim, landed = _land(
        tmp_path,
        lane_auth=_LINES.replace("check = False", "check = False  # lane: documented"),
        target_auth=_LINES.replace("check = False", "check = True"),
        resolution=_KEEP_LANE,
    )
    squashed_tree = _git(repo, "rev-parse", f"{landed}^{{tree}}")

    result = MergeOutcomeVerifier(repo).forecast_content_verdict([landed], claim, squashed_tree=squashed_tree)

    assert result.status is VerifyStatus.FAIL
    assert result.divergence is not None and result.divergence.target_change_reverted


def test_a_lane_change_kept_over_a_target_deletion_fails(tmp_path: Path) -> None:
    repo, claim, landed = _land(
        tmp_path,
        lane_auth=_LINES.replace("level = 1", "level = 2"),
        target_auth=None,
        resolution=_KEEP_LANE,
    )

    result = _verify(repo, claim, landed)

    assert result.status is VerifyStatus.FAIL
    assert result.divergence is not None
    assert [entry.path for entry in result.divergence.target_change_reverted] == [_AUTH]


def test_a_clean_merge_of_the_target_change_and_the_lane_change_passes(tmp_path: Path) -> None:
    repo, claim, landed = _land(
        tmp_path,
        lane_auth=_LINES.replace("timeout = 5", "timeout = 10"),
        target_auth=_LINES.replace("check = False", "check = True"),
        resolution=_AUTO,
    )
    landed_auth = _git(repo, "show", f"{landed}:{_AUTH}")
    assert "check = True" in landed_auth and "timeout = 10" in landed_auth, "fixture: the landing carries both changes"

    assert _verify(repo, claim, landed).status is VerifyStatus.PASS


def test_a_resolution_that_keeps_the_target_version_passes(tmp_path: Path) -> None:
    repo, claim, landed = _land(
        tmp_path,
        lane_auth=_LINES.replace("check = False", "check = False  # lane: documented"),
        target_auth=_LINES.replace("check = False", "check = True"),
        resolution=_KEEP_TARGET,
    )

    assert _verify(repo, claim, landed).status is VerifyStatus.PASS
