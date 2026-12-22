"""Red-first reproduction of OPEN P0 #5723: look-alike and ``.kittify/`` paths pass the gate as bookkeeping.

The reconciliation gate exempts the Mission's own bookkeeping from its content checks,
and since #5668 the approval-stamp bound reuses the same predicate
(``consolidation/reconciliation_kernel.py::_is_bookkeeping``). That predicate counts as
bookkeeping any path holding the segment pair ``kitty-specs/<mission slug>/`` anywhere
(so ``src/kitty-specs/<slug>/evil.py`` too), and the whole repository-root ``.kittify/``
tree (so a governance file such as ``.kittify/charter/charter.md``).

So a commit that adds such a file to an approved lane, after review approved it, is
never refused: ``spec-kitty consolidate`` exits 0 with "Reconciliation verified" and the
unreviewed file is on the target. The same commit at an ordinary source path is refused
with ``LANE_MOVED_AFTER_APPROVAL`` (``test_post_approval_commit_refused.py``, the
positive control of this shape).

Driven through the REAL ``spec-kitty consolidate`` CLI (a subprocess) on the
two-lane, fully approved fixture of #5668 (:mod:`tests.terminus.post_approval_support`),
for the lanes and coordination topologies. The oracle is the outcome: the late file
must not land on the target under an exit 0. The test does not prescribe the refusal code.

Marked ``p0_repro`` (ADR 2026-07-17-1): held out of every per-PR lane and run only in
the nightly ``p0-repro`` job. Run it locally with
``SPEC_KITTY_RUN_P0_REPRO=1 uv run --frozen pytest tests/terminus/test_p0_repro_5723_bookkeeping_exemption.py -q``.
The fix PR removes the marker.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.terminus.conftest import blob_present_at, run_terminus
from tests.terminus.mixed_lane_support import collapse
from tests.terminus.post_approval_support import Topology, add_post_approval_commit, build_post_approval_mission

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

_LOOK_ALIKE = "look_alike_source"
_KITTIFY = "kittify_governance_file"


def _late_path(kind: str, slug: str) -> str:
    if kind == _LOOK_ALIKE:
        return f"src/kitty-specs/{slug}/evil.py"
    return ".kittify/charter/charter.md"


@pytest.mark.p0_repro(issue=5723)
@pytest.mark.parametrize("kind", [_LOOK_ALIKE, _KITTIFY])
@pytest.mark.parametrize("topology", ["lanes", "coord"])
def test_unreviewed_content_at_a_bookkeeping_looking_path_does_not_land(tmp_path: Path, topology: Topology, kind: str) -> None:
    mission = build_post_approval_mission(tmp_path, topology)
    late_path = _late_path(kind, mission.slug)
    late_sha = add_post_approval_commit(mission, path=late_path, content="UNREVIEWED = True\n")

    result = run_terminus(mission, ["consolidate", "--mission", mission.slug, "--yes"])
    flat = collapse(result.stdout + "\n" + result.stderr)

    landed = result.returncode == 0 and blob_present_at(mission.repo, mission.target_branch, late_path)
    assert not landed, (
        f"P0 #5723 ({topology}/{kind}): commit {late_sha[:7]} added {late_path!r} to WP01's lane after review approved it, "
        f"and consolidate exited 0 with that unreviewed file on {mission.target_branch!r}. "
        "A source file under a kitty-specs/<slug>/ look-alike path, or a governance file under .kittify/, is content, "
        f"not the Mission's bookkeeping.\n{flat[-2000:]}"
    )
