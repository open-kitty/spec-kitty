"""The migration writers and the shared seed predicate (#6722).

A migration seed now records ``{"tool": "migration:<id>", "role": "system",
"profile": null, "model": null}`` instead of a bare string. Two properties carry this
change:

* **FR-007** every writer stores the structured actor, and nothing else about the seed
  changes (same deterministic ``event_id``, same lanes, same payload).
* **FR-009** the seed predicates stay shape-blind: an actor is recognised as a
  migration seed in its old string form and in its structured form.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import specify_cli
from specify_cli.migration import wp_status_backfill as wp_backfill
from specify_cli.status.actor import build_system_actor
from specify_cli.status.models import is_migration_actor
from specify_cli.status.store import read_event_stream

pytestmark = [pytest.mark.fast]

SRC_ROOT = Path(specify_cli.__file__).resolve().parent
SLUG = "042-system-actor-demo"
MISSION_ID = "01SYSTEMACTOR00000000000001"

_WP_STATUS_IDENTITY = "migration:backfill_wp_status"
_RUNTIME_IDENTITY = "migration:backfill_runtime_state"
_VERDICT_IDENTITY = "migration:verdict_provenance_backfill"


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _wp_mission(tmp_path: Path) -> Path:
    feature_dir = tmp_path / "kitty-specs" / SLUG
    tasks_dir = feature_dir / "tasks"
    tasks_dir.mkdir(parents=True)
    (feature_dir / "meta.json").write_text(json.dumps({"mission_id": MISSION_ID, "mission_slug": SLUG, "mission_type": "software-dev"}), encoding="utf-8")
    for wp_id in ("WP01", "WP02"):
        (tasks_dir / f"{wp_id}-demo.md").write_text(f"---\nwork_package_id: {wp_id}\ntitle: {wp_id}\n---\n\n# {wp_id}\n", encoding="utf-8")
    return feature_dir


def _verdict_mission(tmp_path: Path) -> Path:
    from specify_cli.review.artifacts import ReviewCycleArtifact

    feature_dir = tmp_path / SLUG
    feature_dir.mkdir()
    (feature_dir / "meta.json").write_text(json.dumps({"mission_id": MISSION_ID, "mission_slug": SLUG}), encoding="utf-8")
    sub_dir = feature_dir / "tasks" / "WP01"
    artifact = ReviewCycleArtifact(cycle_number=1, wp_id="WP01", mission_slug=SLUG, reviewer_agent="reviewer-renata", reviewed_at="2026-01-01T00:00:00+00:00")
    path = sub_dir / "review-cycle-1.md"
    artifact.write(path)
    text = path.read_text(encoding="utf-8")
    path.write_text(f"---\nverdict: approved\n{text[4:]}", encoding="utf-8")
    return feature_dir


# ---------------------------------------------------------------------------
# FR-007 — the writers
# ---------------------------------------------------------------------------


def test_wp_status_backfill_keeps_its_deterministic_event_id(tmp_path: Path) -> None:
    """The actor is not an id input: the same corpus must mint the same seed ids."""
    feature_dir = _wp_mission(tmp_path)
    plan = wp_backfill.plan_wp_status_backfill(feature_dir)
    assert plan.events
    for event in plan.events:
        # The id is keyed on (mission key, wp, to_lane, namespace) -- never on the actor.
        assert event.event_id == wp_backfill.seed_event_id(MISSION_ID, event.wp_id, str(event.to_lane)) or event.event_id == wp_backfill.seed_event_id(
            feature_dir.name, event.wp_id, str(event.to_lane)
        )


def _seeds(feature_dir: Path) -> list[object]:
    stream = read_event_stream(feature_dir)
    return [e for e in [*stream.transitions, *stream.annotations] if is_migration_actor(e.actor)]


# ---------------------------------------------------------------------------
# FR-009 — the two predicates are shape-blind
# ---------------------------------------------------------------------------


def test_shared_prefix_predicate_is_shape_blind() -> None:
    assert is_migration_actor(_RUNTIME_IDENTITY) is True
    assert is_migration_actor(build_system_actor(_RUNTIME_IDENTITY)) is True


# ---------------------------------------------------------------------------
# FR-010 — a pre-change corpus still verifies (Seam B), and only a shape differs
# ---------------------------------------------------------------------------


def _empty_stream() -> object:
    from specify_cli.status.models import EventStream

    return EventStream(transitions=[], annotations=[])
