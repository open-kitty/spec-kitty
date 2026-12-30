"""#2959: an arbiter override of a rejected review clears the gate that refuses the landing.

The Mission has a coordination worktree and the override names an artifact path in the repository root
checkout: whichever directory a caller holds, both sides use the Mission's one ledger.
"""

from __future__ import annotations

import pytest

from specify_cli.cli.commands.agent.tasks_materialization import _persist_review_artifact_override
from specify_cli.status import materialize_snapshot
from specify_cli.status.models import ReviewOverride
from tests.integration.coord_topology_fixture import (  # noqa: F401 -- pytest fixture re-export
    coord_topology_mission,
)
from tests.status.conftest import seed_wp_to_planned

pytestmark = [pytest.mark.git_repo]


def test_a_recorded_override_is_read_from_either_mission_directory(coord_topology_mission) -> None:  # noqa: F811 -- the imported fixture
    ctx = coord_topology_mission
    seed_wp_to_planned(ctx.primary_feature_dir, "WP01", ctx.slug)
    artifact = ctx.primary_feature_dir / "tasks" / "WP01-fixture-slug" / "review-cycle-1.md"
    artifact.parent.mkdir(parents=True, exist_ok=True)
    artifact.write_text("# review\nVerdict: rejected\n", encoding="utf-8")

    _persist_review_artifact_override(artifact, repo_root=ctx.repo, wp_id="WP01", actor="operator", reason="accepted after all")

    for held in (ctx.primary_feature_dir, ctx.coord_feature_dir):
        override = ReviewOverride.from_dict(materialize_snapshot(held).work_packages["WP01"]["review"])
        assert override.complete and override.reason == "accepted after all"
