"""Unit tests for merge-time hollow review warnings."""

from __future__ import annotations

from pathlib import Path

import pytest

import typer
from ulid import ULID

from specify_cli.cli.commands.consolidate import (
    _collect_hollow_review_warnings,
    _warn_or_confirm_hollow_reviews,
)
from specify_cli.status import emit_reviewer_self_approval
from tests._support.status_seed import seed_status_rows

pytestmark = pytest.mark.fast


def test_collect_hollow_review_warnings_reads_force_count_and_self_approval(tmp_path: Path) -> None:
    feature_dir = tmp_path / "kitty-specs" / "034-test"
    _record(feature_dir, _undocumented_forces(3))
    emit_reviewer_self_approval(
        feature_dir, tmp_path, mission_slug="034-test", wp_id="WP02", implementing_actor="codex", intended_reviewer="claude", failure_reason="exit 1"
    )

    warnings = _collect_hollow_review_warnings(feature_dir, ["WP01", "WP02", "WP03"])

    assert warnings["WP01"] == ["force_count=3"]
    assert warnings["WP02"] == ["ReviewerSelfApproval (claude failed: exit 1; codex self-reviewed)"]
    assert "WP03" not in warnings


def test_warn_or_confirm_hollow_reviews_assume_yes_does_not_prompt(tmp_path: Path, capsys, monkeypatch: pytest.MonkeyPatch) -> None:
    """``--yes`` skips the confirm prompt even at an interactive terminal.

    The terminal is forced interactive and the prompt would decline, so the
    merge proceeds only because ``assume_yes`` short-circuits the prompt (under
    pytest's non-TTY stdin the non-interactive arm alone would proceed).
    """
    monkeypatch.setenv("SPEC_KITTY_FORCE_INTERACTIVE", "1")
    prompts: list[str] = []

    def _declining_confirm(text: str, **_kwargs: object) -> bool:
        prompts.append(text)
        return False

    monkeypatch.setattr(typer, "confirm", _declining_confirm)
    feature_dir = tmp_path / "kitty-specs" / "034-test"
    _record(feature_dir, _undocumented_forces(2))

    _warn_or_confirm_hollow_reviews(feature_dir=feature_dir, wp_ids=["WP01"], assume_yes=True)

    out = capsys.readouterr().out
    assert "Hollow reviews detected" in out
    assert "Proceeding without interactive confirmation" in out
    assert prompts == []


def test_warn_or_confirm_hollow_reviews_non_interactive_env_does_not_prompt(tmp_path: Path, capsys, monkeypatch: pytest.MonkeyPatch) -> None:
    """#2912: with SPEC_KITTY_NON_INTERACTIVE set the hollow-review gate
    auto-proceeds without a confirm prompt even without --yes. Before routing
    through is_interactive(), the bare ``sys.stdin.isatty()`` check would prompt
    (and could hang an agent) whenever stdin merely looked like a TTY."""
    monkeypatch.setenv("SPEC_KITTY_NON_INTERACTIVE", "1")
    feature_dir = tmp_path / "kitty-specs" / "034-test"
    _record(feature_dir, _undocumented_forces(2))

    _warn_or_confirm_hollow_reviews(feature_dir=feature_dir, wp_ids=["WP01"], assume_yes=False)

    out = capsys.readouterr().out
    assert "Hollow reviews detected" in out
    assert "Proceeding without interactive confirmation" in out


def _record(feature_dir: Path, steps: list[dict[str, object]]) -> None:
    """Record WP01's *steps* (``actor``, ``to_lane`` and any other field of a row), each from the state the one before it left."""
    feature_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, object]] = []
    lane = "planned"
    for n, step in enumerate(steps):
        row: dict[str, object] = {
            "event_id": str(ULID()),
            "wp_id": "WP01",
            "from_lane": lane,
            "at": f"2026-10-07T10:{n:02d}:00+00:00",
            "force": False,
            "execution_mode": "worktree",
            **step,
        }
        rows.append(row)
        lane = str(step["to_lane"])
    seed_status_rows(feature_dir, rows)


def _undocumented_forces(count: int) -> list[dict[str, object]]:
    """*count* forced moves no review documents, before the work package is claimed."""
    return [{"actor": "operator", "to_lane": "planned", "force": True, "reason": "fixture"} for _ in range(count)]


def _write_force_history(feature_dir: Path, review_refs: list[str | None], *after: dict[str, object]) -> None:
    """One forced rewind to ``planned`` per review ref, then an approval, then the steps of *after*.

    Implementer and approver are the same actor, so the independent-reviewer
    suppression does not apply and only the force signal decides.
    """
    implement = [{"actor": "claude", "to_lane": lane} for lane in ("claimed", "in_progress", "for_review")]
    steps: list[dict[str, object]] = [*implement]
    for ref in review_refs:
        steps += [{"actor": "claude", "to_lane": "planned", "force": True, "reason": "sent back", "review_ref": ref}, *implement]
    steps += [{"actor": "claude", "to_lane": "in_review"}, {"actor": "claude", "to_lane": "approved"}]
    _record(feature_dir, [*steps, *after])


def test_documented_rejections_do_not_count_as_hollow_review(tmp_path: Path) -> None:
    """#2267: the --force a documented rejection requires is not hollow-review evidence."""
    feature_dir = tmp_path / "kitty-specs" / "034-test"
    refs = ["review-cycle://034-test/WP01/review-cycle-1.md", "review-cycle://034-test/WP01/review-cycle-2.md"]
    _write_force_history(feature_dir, refs)

    assert _collect_hollow_review_warnings(feature_dir, ["WP01"]) == {}


def test_undocumented_forcing_still_warns(tmp_path: Path) -> None:
    """Non-vacuity: forced rewinds with only the force-override sentinel still warn."""
    feature_dir = tmp_path / "kitty-specs" / "034-test"
    _write_force_history(feature_dir, ["force-override", None])

    assert _collect_hollow_review_warnings(feature_dir, ["WP01"]) == {"WP01": ["force_count=2"]}


def test_an_attested_approval_does_not_confirm_an_independent_review(tmp_path: Path) -> None:
    """#5668: ``--attest-approved-reviewed`` records an operator's forced ``approved -> approved``; it is not a review, so the warning stays
    (and the attestation, a forced move, counts)."""
    feature_dir = tmp_path / "kitty-specs" / "034-test"
    attestation = {"actor": "operator", "to_lane": "approved", "force": True, "reason": "read it", "policy_metadata": {"attestation": "approved_reviewed"}}
    _write_force_history(feature_dir, ["force-override", None], attestation)

    assert _collect_hollow_review_warnings(feature_dir, ["WP01"]) == {"WP01": ["force_count=3"]}


def test_mixed_forcing_reports_the_undocumented_count(tmp_path: Path) -> None:
    """Only the undocumented forced transitions count towards the threshold."""
    feature_dir = tmp_path / "kitty-specs" / "034-test"
    refs = ["review-cycle://034-test/WP01/review-cycle-1.md", None, None]
    _write_force_history(feature_dir, refs)

    assert _collect_hollow_review_warnings(feature_dir, ["WP01"]) == {"WP01": ["force_count=2"]}


def test_review_claims_do_not_count_as_hollow_review(tmp_path: Path) -> None:
    """#2267: forced review claims (for_review -> in_progress) are the review path."""
    feature_dir = tmp_path / "kitty-specs" / "034-test"
    claims: list[dict[str, object]] = []
    for marker in ("action-review-claim", "workflow-review-claim"):
        claims += [
            {"actor": "claude", "to_lane": "for_review"},
            {"actor": "claude", "to_lane": "in_progress", "force": True, "reason": "review claim", "review_ref": marker},
        ]
    _write_force_history(feature_dir, [], *claims)

    assert _collect_hollow_review_warnings(feature_dir, ["WP01"]) == {}


def _write_loop(feature_dir: Path, steps: list[tuple[object, str]]) -> None:
    """Three undocumented forced moves, then the ``(actor, to)`` steps; the second may carry ``@ref``, a forced documented rejection."""
    rows = _undocumented_forces(3)
    for actor, target in steps:
        to_lane, _, ref = target.partition("@")
        rows.append({"actor": actor, "to_lane": to_lane, **({"force": True, "reason": "rejected", "review_ref": ref} if ref else {})})
    _record(feature_dir, rows)


def _loop_steps(implementer: str, reviewer: str) -> list[tuple[object, str]]:
    return [
        (implementer, "claimed"),
        (implementer, "in_progress"),
        (implementer, "for_review"),
        (reviewer, "in_review"),
        (reviewer, "in_progress@review-cycle-1.md"),
        (implementer, "for_review"),
        (reviewer, "in_review"),
        (reviewer, "approved"),
    ]


@pytest.mark.regression
def test_rework_loop_with_independent_reviewer_does_not_warn(tmp_path: Path) -> None:
    """#5340: the reviewer's rework verdict (``in_review -> in_progress``) is not an implementation claim.

    Read as one, the reviewer became "the implementer" and approving made them
    look like a self-reviewer, so an honest reject -> rework -> approve loop
    raised a false hollow-review warning.
    """
    feature_dir = tmp_path / "kitty-specs" / "034-test"
    _write_loop(feature_dir, _loop_steps("claude", "codex"))

    assert _collect_hollow_review_warnings(feature_dir, ["WP01"]) == {}


def test_rework_loop_where_the_implementer_approves_still_warns(tmp_path: Path) -> None:
    """Non-vacuity: the implementer approving its own work still warns."""
    feature_dir = tmp_path / "kitty-specs" / "034-test"
    _write_loop(feature_dir, _loop_steps("claude", "claude"))

    assert _collect_hollow_review_warnings(feature_dir, ["WP01"]) == {"WP01": ["force_count=3"]}


def test_same_tool_different_profile_pair_does_not_newly_warn(tmp_path: Path) -> None:
    """Full-identity comparison is kept: one tool with two profiles is not a self-review (H3)."""
    feature_dir = tmp_path / "kitty-specs" / "034-test"
    _write_loop(
        feature_dir,
        _loop_steps("claude:opus:implementer-ivan:implementer", "claude:opus:reviewer-renata:reviewer"),
    )

    assert _collect_hollow_review_warnings(feature_dir, ["WP01"]) == {}


def _dict_actor(tool: str, *, profile: str | None = None, role: str | None = None) -> dict[str, str | None]:
    return {"model": None, "profile": profile, "role": role, "tool": tool}


def _write_dict_loop(feature_dir: Path, implementer: object, reviewer: object) -> None:
    _write_loop(feature_dir, [*((implementer, lane) for lane in ("claimed", "in_progress", "for_review", "in_review")), (reviewer, "approved")])


def test_dict_actor_self_approval_still_warns(tmp_path: Path) -> None:
    """The same structured actor implementing and approving is a self-review (#5340)."""
    feature_dir = tmp_path / "kitty-specs" / "034-test"
    actor = _dict_actor("claude", role="implementer")
    _write_dict_loop(feature_dir, actor, actor)

    assert _collect_hollow_review_warnings(feature_dir, ["WP01"]) == {"WP01": ["force_count=3"]}


def test_same_tool_dict_actors_with_different_profiles_do_not_warn(tmp_path: Path) -> None:
    feature_dir = tmp_path / "kitty-specs" / "034-test"
    _write_dict_loop(
        feature_dir,
        _dict_actor("claude", profile="implementer-ivan", role="implementer"),
        _dict_actor("claude", profile="reviewer-renata", role="reviewer"),
    )

    assert _collect_hollow_review_warnings(feature_dir, ["WP01"]) == {}


@pytest.mark.regression
@pytest.mark.parametrize(
    ("implementer", "reviewer"),
    [
        pytest.param(_dict_actor("claude", role="implementer"), _dict_actor("claude", role="reviewer"), id="dict-roles"),
        pytest.param("claude", _dict_actor("claude", role="reviewer"), id="compact-and-dict"),
        pytest.param("claude:opus:ivan:implementer", {"tool": "claude", "model": "opus", "profile": "ivan", "role": "reviewer"}, id="full-compact-and-dict"),
    ],
)
def test_the_same_tool_model_and_profile_is_a_self_review_whatever_the_role(tmp_path: Path, implementer: object, reviewer: object) -> None:
    """#5340: the claim stamps role implementer and the approval role reviewer; the role never makes two actors different."""
    feature_dir = tmp_path / "kitty-specs" / "034-test"
    _write_dict_loop(feature_dir, implementer, reviewer)

    assert _collect_hollow_review_warnings(feature_dir, ["WP01"]) == {"WP01": ["force_count=3"]}


@pytest.mark.regression
def test_the_approving_reviewer_is_the_latest_appended_approval_whatever_the_clock_says(tmp_path: Path) -> None:
    """A skewed wall clock must not let an earlier-appended approval outrank a later one.

    The ledger orders events as it received them, not by timestamp: the second approval is
    recorded after the first, so its reviewer is the approving one even though its ``at`` is earlier.
    """
    feature_dir = tmp_path / "kitty-specs" / "034-test"
    implemented = [{"actor": "claude", "to_lane": lane} for lane in ("claimed", "in_progress", "for_review", "in_review")]
    ahead = {"actor": "claude", "to_lane": "approved", "at": "2026-10-07T12:00:00+00:00"}  # self-approval, clock ahead
    behind = {"actor": "codex", "to_lane": "approved", "at": "2026-10-07T11:00:00+00:00"}  # recorded later, clock behind
    _record(feature_dir, [*_undocumented_forces(3), *implemented, ahead, {"actor": "codex", "to_lane": "in_review"}, behind])

    assert _collect_hollow_review_warnings(feature_dir, ["WP01"]) == {}


_BACKFILL_SEED = "migration:backfill_runtime_state"
_VERDICT_SEED = "migration:verdict_provenance_backfill"
_CLAIM_SEED = (_BACKFILL_SEED, "claimed")
_APPROVAL_SEED = (_VERDICT_SEED, "approved")


@pytest.mark.regression
def test_an_appended_claim_seed_does_not_make_a_self_review_look_independent(tmp_path: Path) -> None:
    """#6257: a backfill claim seed appended last is not the implementer, so a self-review still warns."""
    feature_dir = tmp_path / "kitty-specs" / "034-test"
    _write_loop(feature_dir, [*_loop_steps("claude", "claude"), _CLAIM_SEED])

    assert _collect_hollow_review_warnings(feature_dir, ["WP01"]) == {"WP01": ["force_count=3"]}


@pytest.mark.regression
def test_an_appended_approval_seed_is_not_the_approving_reviewer(tmp_path: Path) -> None:
    """#6257 / FR-009: a ``verdict_provenance_backfill`` seed into ``approved`` restates a verdict; it is not a review."""
    feature_dir = tmp_path / "kitty-specs" / "034-test"
    _write_loop(feature_dir, [*_loop_steps("claude", "claude"), _APPROVAL_SEED])

    assert _collect_hollow_review_warnings(feature_dir, ["WP01"]) == {"WP01": ["force_count=3"]}


def test_an_independent_review_with_both_seeds_still_does_not_warn(tmp_path: Path) -> None:
    """#6257 positive control: the same seeds around a genuinely independent loop leave no warning."""
    feature_dir = tmp_path / "kitty-specs" / "034-test"
    _write_loop(feature_dir, [*_loop_steps("claude", "codex"), _CLAIM_SEED, _APPROVAL_SEED])

    assert _collect_hollow_review_warnings(feature_dir, ["WP01"]) == {}


@pytest.mark.regression
def test_a_seeds_only_implementer_leaves_independence_unconfirmed(tmp_path: Path) -> None:
    """#6257: with no real implementer on record (generic ``user`` plus a seed), independence is not confirmed, so the force signal warns."""
    feature_dir = tmp_path / "kitty-specs" / "034-test"
    _write_loop(feature_dir, [*_loop_steps("user", "codex"), _CLAIM_SEED])

    assert _collect_hollow_review_warnings(feature_dir, ["WP01"]) == {"WP01": ["force_count=3"]}


@pytest.mark.regression
def test_a_verdict_seed_alone_never_confirms_an_independent_review(tmp_path: Path) -> None:
    """#6257 / FR-009: a WP whose ONLY approval is a verdict seed has no real approver, so independence is unconfirmed and the force signal warns."""
    feature_dir = tmp_path / "kitty-specs" / "034-test"
    without_real_approval = _loop_steps("claude", "claude")[:-1]
    _write_loop(feature_dir, [*without_real_approval, _APPROVAL_SEED])

    assert _collect_hollow_review_warnings(feature_dir, ["WP01"]) == {"WP01": ["force_count=3"]}


@pytest.mark.parametrize(
    ("reviewer", "noted"),
    [
        pytest.param("claude:claude-opus:reviewer-renata", True, id="profile-only"),
        pytest.param("claude:claude-sonnet:reviewer-renata", False, id="another-model"),
    ],
)
def test_consolidate_reports_a_review_distinct_only_by_self_stated_profile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, reviewer: str, noted: bool) -> None:
    """Afterimage Q3: such a review is named on the landing: distinct, its profile self-declared, not independently verified."""
    from specify_cli.consolidation import preflight

    monkeypatch.setattr(preflight, "_implementer_identities", lambda _dir, _wp: ("claude:claude-opus:implementer-ivan",))
    monkeypatch.setattr(preflight, "_latest_actor_for_transition", lambda _dir, _wp, _lane: reviewer)

    notes = preflight.profile_only_review_notes(tmp_path, ["WP01"])

    assert bool(notes) is noted
    if noted:
        assert notes[0].startswith("WP01: reviewed by claude:claude-opus:reviewer-renata")
        assert "the profile is self-declared, not independently verified" in notes[0]
