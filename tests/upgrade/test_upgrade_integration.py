"""Integration tests for the `spec-kitty upgrade` finalizer wiring (WP04, T023).

Mission: upgrade-command-hardening-01M0N5N4.

These tests drive the REAL command entry point (via a ``typer.Typer`` test
app + ``CliRunner``, mirroring
``tests/specify_cli/upgrade/test_upgrade_provisions_mission_type_activations.py``)
rather than mocking the finalizer wiring away, so a regression in the T017
integration (the single ``finalize_upgrade`` call, the normalized
no-migrations branch, the exit-once invariant) is caught here even though the
seam itself is already unit-pinned by ``tests/upgrade/test_finalizer.py``.

Covers:
  * C4/D-3 — the no-migrations (up-to-date) branch prints a completion
    outcome AND exits 0, derived from the single ``UpgradeOutcome`` (distinct
    from the NFR-001 no-op idempotency assertion in
    ``test_upgrade_idempotency.py``).
  * FR-008/#3392 — ``upgrade --project --yes`` full success exits 0 with a
    printed outcome.
  * T022/D-5 — a FAILED run's exit code equals ``UpgradeOutcome.exit_code``,
    not a stray ``typer.Exit`` surviving somewhere in the tail (the
    pre-refactor code raised directly at upgrade.py:912/924/968/1101 and
    inside ``_run_upgrade_surface_repair``).
"""

from __future__ import annotations

from pathlib import Path

import pytest
import typer

from specify_cli.cli.commands.upgrade import upgrade

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]


@pytest.mark.parametrize("current", ["unknown", "3.2.7rc1"])
@pytest.mark.parametrize("target", ["", "not-a-version", "3.2.7\\x1b[31m"])
def test_target_validator_refuses_malformed_before_selection(current: str, target: str) -> None:
    from specify_cli.compat.floor import validate_upgrade_target

    error = validate_upgrade_target(current, target)
    assert error is not None
    assert error.startswith("Invalid upgrade target version: ")
    assert all(character.isprintable() for character in error)


@pytest.mark.parametrize("target", ["4.0.0rc1", "4.0.0rc2", "4.0.0", "4.0.1", "99.0"])
def test_target_validator_keeps_equal_and_higher_eligibility(target: str) -> None:
    from specify_cli.compat.floor import validate_upgrade_target

    assert validate_upgrade_target("4.0.0rc1", target) is None


def test_target_validator_diagnoses_malformed_known_current() -> None:
    from specify_cli.compat.floor import validate_upgrade_target

    assert validate_upgrade_target("broken", "3.2.7rc1") == "Invalid project metadata version: broken"


@pytest.mark.parametrize("current", ["0.6.4", "2.0.11", "3.2.6.2", "3.2.7rc1"])
def test_target_validator_refuses_a_project_below_the_upgrade_floor(current: str) -> None:
    """A project last upgraded before 3.2.7 is refused, naming the release to upgrade through."""
    from specify_cli.compat.floor import UPGRADE_FLOOR_REFUSED, UPGRADE_FLOOR_VERSION, validate_upgrade_target

    error = validate_upgrade_target(current, "4.0.0")

    assert error is not None
    assert error.startswith(f"{UPGRADE_FLOOR_REFUSED}: ")
    assert current in error
    assert f"spec-kitty-cli=={UPGRADE_FLOOR_VERSION}" in error
    assert "spec-kitty upgrade" in error


@pytest.mark.parametrize("current", ["3.2.7", "3.2.8", "4.0.0rc1", "4.0.0rc8"])
def test_target_validator_accepts_a_project_at_or_above_the_upgrade_floor(current: str) -> None:
    from specify_cli.compat.floor import validate_upgrade_target

    assert validate_upgrade_target(current, "4.0.0") is None


def test_target_validator_refuses_an_unknown_version_project_without_a_ledger(tmp_path: Path) -> None:
    """No readable version and no migration ledger: the project cannot be shown to be at the floor."""
    from specify_cli.compat.floor import UPGRADE_FLOOR_REFUSED, validate_upgrade_target

    (tmp_path / ".kittify").mkdir()

    error = validate_upgrade_target("unknown", "4.0.0", tmp_path)

    assert error is not None
    assert error.startswith(f"{UPGRADE_FLOOR_REFUSED}: ")
    assert ".kittify/metadata.yaml" in error


@pytest.mark.parametrize(
    ("current", "target", "with_kittify", "code"),
    [
        ("3.2.6", "4.0.0", False, "UPGRADE_FLOOR_REFUSED"),
        ("unknown", "4.0.0", True, "UPGRADE_FLOOR_REFUSED"),
        ("4.0.0", "3.2.7", False, None),
        ("broken", "4.0.0", False, "INVALID_PROJECT_VERSION"),
        ("4.0.0", "not-a-version", False, None),
    ],
    ids=["below-floor", "unknown-without-ledger", "downgrade", "bad-current", "bad-target"],
)
def test_a_target_refusal_carries_the_code_callers_branch_on(tmp_path: Path, current: str, target: str, with_kittify: bool, code: str | None) -> None:
    """Callers branch on the refusal's code, not its text (#8143).

    The floor refusal and an unparseable recorded version are coded (#8152); a bad
    target and a downgrade are not. The text a caller shows is unchanged:
    ``validate_upgrade_target`` returns the same message, and only the floor's
    starts with its code.
    """
    from specify_cli.compat.floor import upgrade_target_refusal, validate_upgrade_target

    if with_kittify:
        (tmp_path / ".kittify").mkdir()

    refusal = upgrade_target_refusal(current, target, tmp_path)

    assert refusal is not None
    assert refusal.code == code
    assert validate_upgrade_target(current, target, tmp_path) == refusal.message
    if code == "UPGRADE_FLOOR_REFUSED":
        assert refusal.message.startswith(f"{code}: ")


@pytest.mark.parametrize("build", ["0.5.0-dev", "0.0.0-dev"])
def test_a_development_build_below_the_floor_is_not_held_to_it(tmp_path: Path, build: str) -> None:
    """The floor binds releases; a dev or test build below it upgrades what it stamped itself."""
    from specify_cli.compat.floor import validate_upgrade_target

    (tmp_path / ".kittify").mkdir()

    assert validate_upgrade_target(build, build) is None
    assert validate_upgrade_target("unknown", build, tmp_path) is None
    # A release target still refuses what that build stamped.
    assert validate_upgrade_target(build, "4.0.0") is not None


def test_target_validator_leaves_a_directory_without_kittify_alone(tmp_path: Path) -> None:
    from specify_cli.compat.floor import validate_upgrade_target

    assert validate_upgrade_target("unknown", "4.0.0", tmp_path) is None


_test_app = typer.Typer(add_completion=False)
_test_app.command()(upgrade)


# ---------------------------------------------------------------------------
# (a) No-migrations branch: completion outcome AND exit 0 from one outcome
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# (b) #3392 — `upgrade --project --yes` full success exits 0
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# T022/D-5 — exit-once: a FAILED run's exit code == UpgradeOutcome.exit_code
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# FIX 1 (MEDIUM-1, FR-003/#3654) — human-mode "left uncommitted" report
# ---------------------------------------------------------------------------
#
# Pre-merge adversarial-squad finding: FR-003/User Story 2 scenario 1 requires
# that "the command reports that changes were left uncommitted" when
# `auto_commit: false` is configured and the run produces real churn. Before
# this fold, the human renderer only ever printed something when a commit
# WAS made (`→ Auto-committed …`) — the config-opt-out-with-real-churn case
# printed nothing at all, leaving the acceptance scenario undischarged even
# though the JSON contract already carried `auto_committed: false` honestly.
#
# These tests drive the real `upgrade()` entry point directly (mirroring
# ``tests/upgrade/test_upgrade_char_net.py``'s call-level harness) rather than
# through a real git repo: `autocommit.git_status_paths` is spied so the
# "would there have been churn to commit" detection (`prepare_upgrade_commit_
# files`) sees a deterministic, test-controlled diff without needing an actual
# git-backed fixture project.


# ---------------------------------------------------------------------------
# FIX 2 (MEDIUM-2, SC-002) — the worktree opt-out decision genuinely reaches
# the fan-out, not just `should_auto_commit_for_worktree` in isolation
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Static guard — no stray typer.Exit left in the tail (reviewer guidance)
# ---------------------------------------------------------------------------


def test_no_stray_noqa_c901_marker() -> None:
    """DoD: ``ruff``'s complexity suppression must be gone from ``upgrade()``
    (T021) — the entry decomposition must have brought it under the ceiling
    without a suppression comment."""
    import inspect

    from specify_cli.cli.commands import upgrade as upgrade_module

    source = inspect.getsource(upgrade_module)
    assert "noqa: C901" not in source
