"""Strict readiness accepts the status-row shapes real repositories already hold (#5781, #5818).

The removed ``orchestrator-api`` wrote claim rows with no ``agent`` key: the orchestrator
``--policy`` as the claim's ``policy_metadata`` and nothing else. Repositories keep those rows
after the interface is gone, so ``collect_feature_summary(strict_metadata=True)`` (the readiness
function ``spec-kitty accept`` calls) must keep reading them (C-005). A work package canceled
straight from ``planned`` by an operator, with no claim at all, is likewise an acceptable ending
that needs no implementer (#5818).

Each row is written with ``emit_status_transition`` in the shape its writer left on disk, as
captured from the end-to-end reproductions of #5781 and #5818, on a Mission whose recorded
definition predates ``review-independent`` (Open Packs v0.6.0), as those repositories' do. Before #5781 the strict gate
demanded the snapshot ``agent`` slot, filled only by a claim sidecar, so every case here refused.

Same-fixture negative: a synthetic cancellation (``--force`` with the default reason) carries no
operator provenance, so it stays a lane blocker and the Mission is not ready.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from specify_cli.acceptance import collect_feature_summary
from specify_cli.acceptance.matrix import AcceptanceCriterion, AcceptanceMatrix, write_acceptance_matrix
from specify_cli.status.emit import emit_inner_state_changed, emit_status_transition
from specify_cli.status.models import ReviewResult, TransitionRequest, WPInnerStateDelta
from tests.integration.coord_topology_fixture import CoordTopologyContext, coord_topology_mission
from tests._support.mission_definition import record_without_path_conventions
from tests.lane_test_utils import derive_mission_id, write_single_lane_manifest
from tests.specify_cli.test_acceptance_regressions import _create_test_feature
from tests.status.conftest import seed_wp_to_planned

# Re-exported so pytest discovers the coordination-topology fixture in this module.
__all__ = ["coord_topology_mission"]

pytestmark = [pytest.mark.git_repo, pytest.mark.integration]

_SLUG = "issue-5781-accept-readiness"

#: The ``--policy`` an orchestrator passed, as the removed API stored it on its claim rows.
_ORCHESTRATOR_POLICY: dict[str, Any] = {
    "orchestrator_id": "qa",
    "orchestrator_version": "1.0.0",
    "agent_family": "claude",
    "approval_mode": "auto",
    "sandbox_mode": "none",
    "network_mode": "none",
    "dangerous_flags": [],
    "tool_restrictions": None,
}

_NOT_INDEPENDENT = "not independently verified"


def _git(repo_root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo_root), *args], check=True, capture_output=True)


def _emit(feature_dir: Path, wp_id: str, to_lane: str, actor: object, **kwargs: Any) -> None:
    emit_status_transition(TransitionRequest(feature_dir=feature_dir, mission_slug=_SLUG, wp_id=wp_id, to_lane=to_lane, actor=actor, **kwargs))


def _passing_matrix() -> AcceptanceMatrix:
    return AcceptanceMatrix(
        mission_slug=_SLUG,
        criteria=[
            AcceptanceCriterion(
                criterion_id="AC-001",
                description="WP01 completes as specified",
                proof_type="automated_test",
                pass_fail="pass",
                evidence="test evidence",
            )
        ],
    )


def _api_claimed_and_independently_approved(feature_dir: Path) -> None:
    """WP01 as the API drove it: a claim without an ``agent`` sidecar, then an independent review."""
    seed_wp_to_planned(feature_dir, "WP01", slug=_SLUG)
    _emit(feature_dir, "WP01", "claimed", "claude", policy_metadata=dict(_ORCHESTRATOR_POLICY))
    _emit(feature_dir, "WP01", "in_progress", "claude", workspace_context="worktree:lane-a", policy_metadata=dict(_ORCHESTRATOR_POLICY))
    _emit(feature_dir, "WP01", "for_review", "claude", implementation_evidence_present=True)
    _emit(feature_dir, "WP01", "in_review", "codex")
    _emit(
        feature_dir,
        "WP01",
        "approved",
        "codex",
        review_result=ReviewResult(reviewer="codex", verdict="approved", reference="review-5781"),
    )


def _cancel_wp02(feature_dir: Path, variant: str) -> None:
    seed_wp_to_planned(feature_dir, "WP02", slug=_SLUG)
    if variant == "host_without_agent":
        _emit(feature_dir, "WP02", "canceled", {"tool": "user", "role": "implementer", "profile": None, "model": None}, reason="descoped", reason_source="operator")
    elif variant == "host_with_agent":
        _emit(
            feature_dir, "WP02", "canceled", {"tool": "claude", "role": "implementer", "profile": None, "model": None}, reason="descoped", reason_source="operator"
        )
        emit_inner_state_changed(feature_dir, "WP02", WPInnerStateDelta(agent="claude", note="descoped"), actor="claude", mission_slug=_SLUG)
    elif variant == "api":
        # The removed API's ``transition --to canceled`` row: a structured ``orch`` actor and the
        # policy sidecar, with the operator's note as the reason.
        _emit(
            feature_dir,
            "WP02",
            "canceled",
            {"tool": "orch", "role": "implementer", "profile": None, "model": None},
            reason="descoped",
            policy_metadata=dict(_ORCHESTRATOR_POLICY),
        )
    elif variant == "synthetic":
        # ``move-task --to canceled --force`` with no ``--note``: the default reason, marked synthetic.
        _emit(feature_dir, "WP02", "canceled", "orch", force=True, reason="Force move to canceled", reason_source="synthetic")
    else:  # pragma: no cover - parametrization guard
        raise AssertionError(variant)


def _seed_mission(tmp_path: Path, *, wp02_cancel: str | None) -> Path:
    repo_root, feature_dir = _create_test_feature(tmp_path, _SLUG, omit_status_events=True)
    # The removed API wrote these rows for Missions recorded before Open Packs v0.6.0 declared
    # ``review-independent``: its bare-string actors record no role, which that guard reads, and its
    # claims record no work window, which ``implementation-ready`` reads now. The
    # Mission records the definition as such a repository holds it.
    record_without_path_conventions(feature_dir, dropped_guards=("review-independent", "implementation-ready"))
    _git(repo_root, "branch", "-M", "main")
    mission_id = derive_mission_id(_SLUG)
    meta_path = feature_dir / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta.update(mission_id=mission_id, mid8=mission_id[:8])
    meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")

    wp_ids: tuple[str, ...] = ("WP01",)
    if wp02_cancel is not None:
        (feature_dir / "tasks" / "WP02-descoped.md").write_text('---\nwork_package_id: "WP02"\ntitle: "Descoped WP"\nsubtasks: []\n---\n# WP02\n', encoding="utf-8")
        wp_ids = ("WP01", "WP02")

    _api_claimed_and_independently_approved(feature_dir)
    if wp02_cancel is not None:
        _cancel_wp02(feature_dir, wp02_cancel)

    write_single_lane_manifest(feature_dir, wp_ids=wp_ids, target_branch="main", mission_id=mission_id)
    write_acceptance_matrix(feature_dir, _passing_matrix())
    _git(repo_root, "add", "-A")
    _git(repo_root, "commit", "-m", "seed the orchestrator-driven Mission")
    return repo_root


def _missing_agent(issues: list[str]) -> list[str]:
    return [issue for issue in issues if "missing agent" in issue]


def _summary(repo_root: Path) -> Any:
    return collect_feature_summary(repo_root, _SLUG, strict_metadata=True, mutate_matrix=False)


def test_an_api_claimed_mission_is_ready(tmp_path: Path) -> None:
    summary = _summary(_seed_mission(tmp_path, wp02_cancel=None))

    assert _missing_agent(summary.metadata_issues) == []
    assert summary.ok, summary.outstanding()


@pytest.mark.parametrize("variant", ["host_without_agent", "host_with_agent", "api"])
def test_a_wp_canceled_before_any_claim_needs_no_implementer(tmp_path: Path, variant: str) -> None:
    summary = _summary(_seed_mission(tmp_path, wp02_cancel=variant))

    assert _missing_agent(summary.metadata_issues) == []
    assert [entry["wp_id"] for entry in summary.canceled_wps] == ["WP02"]
    assert summary.ok, summary.outstanding()


def test_a_synthetic_cancellation_is_not_ready(tmp_path: Path) -> None:
    """Same fixture as the cases above, with a cancellation that carries no operator provenance."""
    summary = _summary(_seed_mission(tmp_path, wp02_cancel="synthetic"))

    assert summary.canceled_wps == []
    assert summary.lanes.get("canceled") == ["WP02"]
    assert not summary.ok
    assert any("WP02" in blocker for blocker in summary.outstanding().get("lane_blockers", [])), summary.outstanding()


# ---------------------------------------------------------------------------
# Coordination topology: the gate reads the implementer from the coordination status surface
# ---------------------------------------------------------------------------


def _event_row(n: int, slug: str, from_lane: str, to_lane: str, actor: object, **extra: Any) -> str:
    row: dict[str, Any] = {
        "event_id": f"01M5781C00RD000000000000{n:02d}",
        "mission_slug": slug,
        "wp_id": "WP01",
        "from_lane": from_lane,
        "to_lane": to_lane,
        "at": f"2026-11-20T00:00:{n:02d}+00:00",
        "actor": actor,
        "force": False,
        "execution_mode": "worktree",
        **extra,
    }
    return json.dumps(row) + "\n"


def test_an_api_claimed_wp_on_the_coordination_surface_passes_the_strict_gate(coord_topology_mission: CoordTopologyContext) -> None:
    """The claim rows sit on the coordination surface, exactly as on disk in the #5781 reproduction.

    This fixture carries no planning artifacts or acceptance matrix, so the summary is not ``ok``
    on those; the test judges only the metadata axis and the lane the gate reads.
    """
    ctx = coord_topology_mission
    review = {"reviewer": "codex", "verdict": "approved", "reference": "review-5781"}
    claude = {"tool": "claude", "role": "implementer", "profile": None, "model": None}
    codex = {"tool": "codex", "role": "reviewer", "profile": None, "model": None}
    ctx.status_events_path.write_text(
        "".join(
            [
                _event_row(1, ctx.slug, "genesis", "planned", "finalize-tasks"),
                _event_row(2, ctx.slug, "planned", "claimed", claude, policy_metadata=dict(_ORCHESTRATOR_POLICY)),
                _event_row(3, ctx.slug, "claimed", "in_progress", claude, policy_metadata=dict(_ORCHESTRATOR_POLICY)),
                _event_row(4, ctx.slug, "in_progress", "for_review", claude),
                _event_row(5, ctx.slug, "for_review", "in_review", codex),
                _event_row(6, ctx.slug, "in_review", "approved", codex, review_result=review),
            ]
        ),
        encoding="utf-8",
    )

    summary = collect_feature_summary(ctx.repo, ctx.slug, strict_metadata=True, mutate_matrix=False)

    assert summary.metadata_issues == []
    assert "metadata" not in summary.outstanding()
    wp01 = next(state for state in summary.work_packages if state.work_package_id == "WP01")
    assert wp01.lane == "approved"


# ---------------------------------------------------------------------------
# A review distinct from the implementation only by a self-stated profile is named (Afterimage Q3)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("reviewer", "noted"),
    [
        pytest.param("claude:claude-opus:reviewer-renata", True, id="profile-only"),
        pytest.param("codex:gpt-5:reviewer-renata", False, id="another-tool"),
    ],
)
def test_readiness_names_a_review_distinct_only_by_self_stated_profile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, reviewer: str, noted: bool) -> None:
    from specify_cli.consolidation import preflight

    repo_root = _seed_mission(tmp_path, wp02_cancel=None)
    monkeypatch.setattr(preflight, "_implementer_identities", lambda _dir, _wp: ("claude:claude-opus:implementer-ivan",))
    monkeypatch.setattr(preflight, "_latest_actor_for_transition", lambda _dir, wp, _lane: reviewer if wp == "WP01" else None)

    notes = [warning for warning in _summary(repo_root).warnings if _NOT_INDEPENDENT in warning]

    if noted:
        assert len(notes) == 1, notes
        assert notes[0].startswith("WP01: reviewed by claude:claude-opus:reviewer-renata"), notes
    else:
        assert notes == []
