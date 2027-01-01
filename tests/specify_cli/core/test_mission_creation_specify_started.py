"""Regression: ``create_mission_core`` writes ``MissionCreated`` and ``SpecifyStarted`` to the Mission's ledger.

Issue #1067 requires the canonical lifecycle stream to record the
specify-phase entry point, not just its completion. Mission creation
already scaffolds ``spec.md`` from mission configuration and opens the specify phase —
that is the canonical moment to emit ``SpecifyStarted``. Without it, a
fresh mission's ``status.events.jsonl`` skips straight from
``MissionCreated`` to ``SpecifyCompleted`` (emitted at setup-plan time),
leaving TeamSpace and the local dashboard blind to the in-progress
specify state.

This regression test was missing when #1067 was first closed; the
constant ``SPECIFY_STARTED`` was defined but never emitted. Reopening
fixed that gap and proved it stays fixed.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest

from runtime.next.mission_definition import MissionDefinitionNotFoundError
from tests._support.mission_definition import supply_mission_types, write_definition
from specify_cli.core.mission_creation import create_mission_core
from tests._support.ledger_harness import PredeterminedLedger


pytestmark = [pytest.mark.integration, pytest.mark.git_repo]


@pytest.fixture(autouse=True)
def _cwd_outside_any_worktree(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The worktree-context guard reads the real process cwd, and pytest may run
    from inside a lane worktree. Run each test from its ``tmp_path`` so the real
    guard sees a non-worktree directory (no patch)."""
    monkeypatch.chdir(tmp_path)


def _init_repo(repo: Path) -> None:
    kittify_dir = repo / ".kittify"
    kittify_dir.mkdir(exist_ok=True)
    (repo / "kitty-specs").mkdir(exist_ok=True)
    # A REAL ``main`` (independent of ``init.defaultBranch``); the
    # default coord create mints the coordination branch for real, so the
    # canonical status log is the coordination surface's (see _canonical_log).
    subprocess.run(["git", "init", "-b", "main"], cwd=repo, capture_output=True, check=True)
    subprocess.run(
        ["git", "config", "user.email", "test@test.com"],
        cwd=repo,
        capture_output=True,
        check=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Test"],
        cwd=repo,
        capture_output=True,
        check=True,
    )
    subprocess.run(
        ["git", "commit", "-m", "init", "--allow-empty"],
        cwd=repo,
        capture_output=True,
        check=True,
    )
    # FR-003: creation records a definition the project supplies (software-dev only).
    supply_mission_types(repo)


def _mission_summary(slug: str) -> dict[str, str]:
    title = slug.replace("-", " ").title()
    return {
        "friendly_name": title,
        "purpose_tldr": f"Deliver {title} cleanly for the team.",
        "purpose_context": (f"This mission delivers {title} so product and engineering can move forward with a clear outcome and shared understanding."),
    }


def _sent(ledger: PredeterminedLedger) -> list[Any]:
    """The Mission rows the create sent through the write seam, in order."""
    return [row.actual_instance for _what, _mission, request, _key in ledger.writes for row in request.rows]


def _event_type(row: Any) -> str:
    return str(getattr(row.event_type, "value", row.event_type))


def test_mission_create_writes_mission_created_then_specify_started(tmp_path: Path, predetermined_ledger: PredeterminedLedger) -> None:
    """A fresh Mission's ledger is started by ``MissionCreated``, then records ``SpecifyStarted`` (#1067)."""
    _init_repo(tmp_path)
    result = create_mission_core(tmp_path, "lifecycle-stream-1067", **{"mission": "software-dev", **_mission_summary("lifecycle-stream-1067")})

    rows = _sent(predetermined_ledger)
    assert [_event_type(row) for row in rows] == ["MissionCreated", "SpecifyStarted"]
    created, specify = rows
    assert created.mission_id == result.meta["mission_id"] == specify.mission_id
    assert created.payload.mission_slug == result.mission_slug
    assert created.payload.wp_count == 0 and created.payload.mission_number is None
    assert (specify.payload.mission_slug, (specify.payload.artifact_path or "").endswith("spec.md")) == (result.mission_slug, True)


@pytest.mark.parametrize(("configured", "recorded"), [(None, "operator"), ("Ann Example", "Ann Example")])
def test_mission_created_names_the_configured_operator_and_never_the_git_identity(
    tmp_path: Path, predetermined_ledger: PredeterminedLedger, monkeypatch: pytest.MonkeyPatch, configured: str | None, recorded: str
) -> None:
    """#7907: the row is permanent, so it holds the name the operator chose to give, else a neutral word."""
    _init_repo(tmp_path)
    monkeypatch.delenv("SPEC_KITTY_OPERATOR", raising=False)
    if configured is not None:
        monkeypatch.setenv("SPEC_KITTY_OPERATOR", configured)

    create_mission_core(tmp_path, "operator-7907", **{"mission": "software-dev", **_mission_summary("operator-7907")})

    created = _sent(predetermined_ledger)[0]
    assert created.payload.actor == recorded
    assert [request.context.actor for _what, _mission, request, _key in predetermined_ledger.writes] == [recorded]


def test_a_refused_mission_created_fails_the_create_by_name(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """``MissionCreated`` is the write that starts the ledger: when it is refused the create fails (no silent Mission)."""
    from specify_cli.core.mission_creation_errors import MissionCreationError
    from specify_cli.status import ledger_services
    from specify_cli.status.write_client import CoreWriteCode, StatusWriteRefused

    class _Refusing:
        def record_mission_rows(self, *_args: Any, **_kwargs: Any) -> tuple[str, ...]:
            raise StatusWriteRefused(next(iter(CoreWriteCode)), "the service refused the write")

    _init_repo(tmp_path)
    monkeypatch.setattr(ledger_services, "_seams", (lambda _root: _Refusing(), ledger_services._seams[1] if ledger_services._seams else None))
    with pytest.raises(MissionCreationError, match="MissionCreated could not be recorded"):
        create_mission_core(tmp_path, "refused-create", **{"mission": "software-dev", **_mission_summary("refused-create")})


def test_creation_refusal_emits_no_lifecycle_events(tmp_path: Path, predetermined_ledger: PredeterminedLedger) -> None:
    """A create that refuses before scaffolding emits neither MissionCreated nor SpecifyStarted.

    The refusal is the unsupplied Mission Type (FR-003, ``MISSION_DEFINITION_NOT_FOUND``),
    which replaced the template-configuration refusal of the deleted activation layer.
    """
    _init_repo(tmp_path)

    with pytest.raises(MissionDefinitionNotFoundError):
        create_mission_core(
            tmp_path,
            "no-false-lifecycle",
            mission="documentation",
            **_mission_summary("no-false-lifecycle"),
        )

    assert predetermined_ledger.writes == []
    event_logs = list((tmp_path / "kitty-specs").glob("*/status.events.jsonl"))
    assert event_logs == []
    # Nor on a coordination surface: the failure precedes the coordination mint.
    assert not (tmp_path / ".worktrees").exists()


def test_a_mission_whose_definition_has_no_spec_starts_no_specify_phase(tmp_path: Path, predetermined_ledger: PredeterminedLedger) -> None:
    """A phase the recorded definition does not have is not written into the Mission's history."""
    _init_repo(tmp_path)
    write_definition(tmp_path / ".kittify" / "mission-types" / "survey", "survey", ("walk", "map"))

    result = create_mission_core(tmp_path, "no-spec-here", **{"mission": "survey", **_mission_summary("no-spec-here")})

    assert [_event_type(row) for row in _sent(predetermined_ledger)] == ["MissionCreated"]
    assert result.spec_file is None
