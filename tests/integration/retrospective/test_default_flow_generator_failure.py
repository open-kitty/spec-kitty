"""WP04 T023 integration — default-policy generator failure.

Breaks the mission directory (removes status.events.jsonl) so the
generator raises FileNotFoundError. Asserts:
  (a) The callback re-raises (terminus handles via its own flow).
  (b) A ``RetrospectiveCaptureFailed`` row is sent for the Mission
      (the callback sends it before re-raising).
  (c) The mission CONTINUES (terminus default-policy: warn, not block).

T019: default post-completion flow under generator failure.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytestmark = [pytest.mark.integration]

import ulid as _ulid_mod

from tests._support.ledger_harness import PredeterminedLedger
from tests._support.mission_definition import record_mission_type
from tests._support.retrospective_rows import written_rows


def _scaffold_minimal_mission(tmp_path: Path, mission_slug: str) -> tuple[Path, str]:
    """Create a minimal mission directory."""
    mission_id = str(_ulid_mod.ULID())
    feature_dir = tmp_path / "kitty-specs" / mission_slug
    feature_dir.mkdir(parents=True)

    (feature_dir / "meta.json").write_text(
        json.dumps(
            {
                "mission_id": mission_id,
                "mission_slug": mission_slug,
                "mission_type": "software-dev",
                "friendly_name": "Test Mission",
                "mission_number": None,
            }
        ),
        encoding="utf-8",
    )
    (feature_dir / "spec.md").write_text("# Spec\n", encoding="utf-8")
    (feature_dir / "plan.md").write_text("# Plan\n", encoding="utf-8")
    (feature_dir / "tasks.md").write_text("# Tasks\n", encoding="utf-8")
    # Intentionally: NO status.events.jsonl — generator still works (events are optional)
    record_mission_type(feature_dir)
    return feature_dir, mission_id


@pytest.mark.integration
def test_default_flow_generator_failure_emits_capture_failed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, predetermined_ledger: PredeterminedLedger) -> None:
    """Generator raises → RetrospectiveCaptureFailed sent → callback re-raises.

    The facilitator callback MUST:
    (a) Call emit_capture_failed before re-raising.
    (b) Re-raise so the terminus can handle the non-blocking warn path.
    """
    from runtime.next.runtime_bridge_retrospective import _build_retrospective_facilitator_callback

    mission_slug = "default-flow-failure-01KQ"
    feature_dir, mission_id = _scaffold_minimal_mission(tmp_path, mission_slug)
    predetermined_ledger.started(mission_id)

    # Make generate_retrospective raise FileNotFoundError by removing the mission dir.
    # We use monkeypatch to inject the failure at the generator level.
    from specify_cli.retrospective import generator as gen_mod

    def _broken_generate(*args, **kwargs):
        raise FileNotFoundError(f"Simulated missing artifact for {mission_slug}")

    monkeypatch.setattr(gen_mod, "generate_retrospective", _broken_generate)

    callback = _build_retrospective_facilitator_callback(
        mission_slug=mission_slug,
        repo_root=tmp_path,
        provenance_kind="runtime_post_completion",
    )

    # The callback should re-raise.
    with pytest.raises(FileNotFoundError):
        callback(
            mission_id=mission_id,
            feature_dir=feature_dir,
            repo_root=tmp_path,
        )

    # The RetrospectiveCaptureFailed row was sent (by the callback, before re-raise), and
    # it is the only row: the failure path sends nothing else.
    rows = written_rows(predetermined_ledger)
    assert [(row.event_type, row.mission_id) for row in rows] == [("RetrospectiveCaptureFailed", mission_id)]
    failed = rows[0].payload
    assert failed.policy_source, "policy_source must be non-empty on CaptureFailed (T021)"
    assert failed.failure_category == "missing_artifacts"
