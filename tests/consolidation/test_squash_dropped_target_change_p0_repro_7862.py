"""Red-first reproduction of OPEN P0 #7862: a squash landing silently drops a target change.

Shape (the issue's, and the Operator ruling of 21 Dec 2026 on it):

1. ``lib/auth.py`` is ``CHECK = False`` on the base.
2. The lane edits it (``CHECK = False  # lane: documented``).
3. The target then lands a security fix (``CHECK = True``).
4. The lane merges the target and resolves the conflict by keeping its own version.
   The resolution is made BEFORE approval, so the approval stamp reaches it: it was
   reviewed, and ``RESOLUTION_MERGE_UNREVIEWED`` (#5604) rightly does not refuse it.
5. The default ``squash`` landing carries the lane's ``auth.py``. The target's fix is gone.

Under ``--strategy merge`` the per-commit closed world names the merge as content and
the landing FAILs (``test_merge_keeping_the_lanes_change_over_a_target_fix_fails``,
#7857). Under squash no axis judges the target's side: the final blob is the
approved lane's own authored blob (blob attribution passes), the presence axis
(#5571) judges approved content only, and the approved bound skips merges.

The oracle is the Operator's rule, stated as an outcome: a path the target changed
inside the window must not land as a blob that silently reverts that change, so
the squash gate must not PASS this landing. It does not prescribe how the gate
refuses (FAIL or REFUSE both hold).

Driven through the gate's public entry points, exactly as the real squash run uses
them: ``build_approved_wp_set`` builds the claim and ``MergeOutcomeVerifier.verify``
judges the landed target with ``verify_reachability=False`` (what
``phase_gate`` hands the verifier for a squash).

Marked ``p0_repro`` (ADR 2026-07-17-1): held out of every per-PR lane and run only
in the nightly ``p0-repro`` job. Run it locally with
``SPEC_KITTY_RUN_P0_REPRO=1 uv run --frozen pytest tests/consolidation/test_squash_dropped_target_change_p0_repro_7862.py -q``.
The fix PR removes the marker.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from specify_cli.consolidation.reconciliation import MergeOutcomeVerifier, VerifyStatus, build_approved_wp_set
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
_FIX = "CHECK = True\n"
_LANE_EDIT = "CHECK = False  # lane: documented\n"


@pytest.mark.p0_repro(issue=7862)
def test_squash_landing_that_drops_a_target_fix_does_not_pass(tmp_path: Path) -> None:
    repo, feature_dir, manifest, _bootstrap = _init_repo(tmp_path)
    manifest.lanes = [_lane("lane-a", "WP01")]
    for wp_id in ("WP02", "WP03"):
        (feature_dir / "tasks" / f"{wp_id}-work.md").unlink()
    write_lanes_json(feature_dir, manifest)
    _write(repo, _AUTH, "CHECK = False\n")
    base = _commit(repo, "auth: check off")

    # The lane edits auth.py (and its owned file).
    _git(repo, "checkout", "-q", "-b", _branch("lane-a"), base)
    _write(repo, _AUTH, _LANE_EDIT)
    _write(repo, _SHARED, _SHARED_BASE.replace("one", "ONE-approved"))
    _commit(repo, "WP01: edit auth.py and its owned file")

    # The target lands a security fix to the same path.
    _git(repo, "checkout", "-q", _TARGET)
    _write(repo, _AUTH, _FIX)
    fixed = _commit(repo, "auth: security fix on the target")

    # Before approval, the lane merges the target and keeps its own auth.py.
    _git(repo, "checkout", "-q", _branch("lane-a"))
    subprocess.run(["git", "merge", "--no-edit", _TARGET], cwd=repo, check=False, capture_output=True)
    _git(repo, "checkout", "--ours", "--", _AUTH)
    _git(repo, "add", "-A")
    reviewed_tip = _commit(repo, "merge the target, keeping the lane's auth.py")

    # The WP is then reviewed and approved at that tip: the resolution is inside the approval.
    events: list[dict[str, object]] = []
    _approve_chain(events, "WP01", claim_stamp=base, approve_stamp=reviewed_tip)
    (feature_dir / "status.events.jsonl").write_text("".join(json.dumps(e, sort_keys=True) + "\n" for e in events), encoding="utf-8")

    # The default squash landing onto the target.
    _git(repo, "checkout", "-q", "-b", "target-squash", fixed)
    _git(repo, "merge", "--squash", _branch("lane-a"))
    _git(repo, "commit", "-qm", "squash lane-a")
    assert (repo / _AUTH).read_text(encoding="utf-8") == _LANE_EDIT, "fixture: the squash landing drops the target's fix"

    claim = build_approved_wp_set(repo, feature_dir, manifest, coord_base_ref=base, excluded_window_base=fixed)
    assert claim.refusal is None, f"fixture: the reviewed resolution is not refused at claim time; got {claim.refusal}"
    result = MergeOutcomeVerifier(repo).verify("target-squash", replace(claim, verify_reachability=False))

    assert result.status is not VerifyStatus.PASS, (
        f"P0 #7862: the squash landing reverts the target's change to {_AUTH} ({_FIX.strip()!r} -> {_LANE_EDIT.strip()!r}) "
        "made inside the window, yet the reconciliation gate returned PASS, so consolidate would land it at exit 0. "
        "Under --strategy merge the same landing FAILs (#7857)."
    )
