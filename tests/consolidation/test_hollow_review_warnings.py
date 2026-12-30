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
from tests._support.mission_definition import ensure_recorded_lifecycle
from tests._support.status_seed import seed_status_rows

pytestmark = pytest.mark.fast


def _self_approval(feature_dir: Path, repo_root: Path, wp_id: str = "WP01") -> None:
    emit_reviewer_self_approval(
        feature_dir, repo_root, mission_slug="034-test", wp_id=wp_id, implementing_actor="codex", intended_reviewer="claude", failure_reason="exit 1"
    )


def test_only_a_recorded_self_approval_is_a_hollow_review(tmp_path: Path) -> None:
    """How often a work package's moves were forced says nothing about its review: a forced acceptance is an acceptance."""
    feature_dir = tmp_path / "kitty-specs" / "034-test"
    _record(feature_dir, [{"actor": "operator", "to_lane": "planned", "force": True, "reason": "fixture"} for _ in range(3)])
    _self_approval(feature_dir, tmp_path, "WP02")

    warnings = _collect_hollow_review_warnings(feature_dir, ["WP01", "WP02", "WP03"])

    assert warnings == {"WP02": ["ReviewerSelfApproval (claude failed: exit 1; codex self-reviewed)"]}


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
    _record(feature_dir, [{"actor": "claude", "to_lane": "claimed"}])
    _self_approval(feature_dir, tmp_path)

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
    _record(feature_dir, [{"actor": "claude", "to_lane": "claimed"}])
    _self_approval(feature_dir, tmp_path)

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


def _approvals(*approvals: tuple[object, str]) -> list[dict[str, object]]:
    """An implementation by ``claude``, then each ``(actor, at)`` approval."""
    implemented: list[dict[str, object]] = [{"actor": "claude", "to_lane": lane} for lane in ("claimed", "in_progress", "for_review")]
    for actor, at in approvals:
        implemented += [{"actor": actor, "to_lane": "in_review"}, {"actor": actor, "to_lane": "approved", "at": at}]
    return implemented


@pytest.mark.regression
@pytest.mark.parametrize(
    ("approvals", "expected"),
    [
        # A skewed clock must not let an earlier-recorded approval outrank a later one: record order decides.
        pytest.param([("claude", "2026-10-07T12:00:00+00:00"), ("codex", "2026-10-07T11:00:00+00:00")], "codex::", id="record-order-not-the-clock"),
        # #6257: a backfill seed restates a verdict; it is not a review.
        pytest.param([("codex", "2026-10-07T11:00:00+00:00"), ("migration:verdict_provenance_backfill", "2026-10-07T12:00:00+00:00")], "codex::", id="seed"),
        # #6715: a placeholder names nobody, and an older reviewer never stands in for it.
        pytest.param([("codex", "2026-10-07T11:00:00+00:00"), ("user", "2026-10-07T12:00:00+00:00")], None, id="placeholder"),
    ],
)
def test_the_accepting_actor_is_the_newest_recorded_acceptances(tmp_path: Path, approvals: list[tuple[object, str]], expected: str | None) -> None:
    from specify_cli.consolidation import preflight

    feature_dir = tmp_path / "kitty-specs" / "034-test"
    _record(feature_dir, _approvals(*approvals))

    assert preflight._accepting_actor(feature_dir, "WP01", frozenset({"approved"})) == expected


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

    ensure_recorded_lifecycle(tmp_path)
    monkeypatch.setattr(preflight, "_implementer_identities", lambda _dir, _wp: ("claude:claude-opus:implementer-ivan",))
    monkeypatch.setattr(preflight, "_accepting_actor", lambda _dir, _wp, _accepting: reviewer)

    notes = preflight.profile_only_review_notes(tmp_path, ["WP01"])

    assert bool(notes) is noted
    if noted:
        assert notes[0].startswith("WP01: reviewed by claude:claude-opus:reviewer-renata")
        assert "the profile is self-declared, not independently verified" in notes[0]
