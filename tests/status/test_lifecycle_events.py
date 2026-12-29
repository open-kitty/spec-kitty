"""Tests for the Mission lifecycle writers (Events services) and the local-row helpers that remain.

The Mission rows are checked as the command sent through the write seam (#1067, #1068),
with the predetermined ledger standing in for the service; plus the diagnostic
``has_non_bootstrap_status_history`` helper consumed by the merge
gate added for #1069.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]


def _git_init(path: Path) -> None:
    """Minimal git init for test fixtures that need a real git root."""
    subprocess.run(
        ["git", "init", "-q", "-b", "main", str(path)],
        check=True,
        capture_output=True,
    )


import specify_cli.status.lifecycle_events as lifecycle
from specify_cli.status.lifecycle_events import (
    LIFECYCLE_EVENT_TYPES,
    LifecycleFact,
    MISSION_CREATED,
    REVIEWER_SELF_APPROVAL,
    SPECIFY_COMPLETED,
    TASKS_COMPLETED,
    WP_CREATED,
    artifact_phase_fact,
    emit_mission_created,
    emit_reviewer_self_approval,
    has_non_bootstrap_status_history,
    mission_event_log_path,
    record_lifecycle_facts_once,
    wp_created_fact,
)
from specify_cli.status.mission_rows import MissionRowRefused
from tests._support.ledger_harness import PredeterminedLedger
from tests._support.served_rows import served_history
from tests._support.status_seed import seed_status_rows


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    _git_init(tmp_path)
    (tmp_path / ".kittify").mkdir()
    return tmp_path


@pytest.fixture()
def feature_dir(tmp_path: Path) -> Path:
    _git_init(tmp_path)
    fd = tmp_path / "kitty-specs" / "demo-mission"
    fd.mkdir(parents=True)
    return fd


# ---------------------------------------------------------------------------
# Mission lifecycle rows: the command sent through the write seam (Events 13).
# The predetermined ledger stands in for the service: it acknowledges and
# records the request; the service's own behaviour is not tested here.
# ---------------------------------------------------------------------------

_MISSION_ID = "01J6XW9KQT7M0YB3N4R5CQZ2EX"


@pytest.fixture()
def mission_dir(tmp_path: Path, predetermined_ledger: PredeterminedLedger) -> Path:
    """A created Mission: its ledger exists (stated for the stand-in), so its later lifecycle rows are sent (FR-004)."""
    from tests._support.mission_definition import record_mission_type

    predetermined_ledger.started(_MISSION_ID)

    fd = tmp_path / "kitty-specs" / "demo-mission"
    fd.mkdir(parents=True)
    (fd / "meta.json").write_text(json.dumps({"mission_id": _MISSION_ID, "mission_slug": "demo-mission", "slug": "demo-mission"}), encoding="utf-8")
    record_mission_type(fd)
    return fd


def _sent_rows(ledger: PredeterminedLedger) -> list[Any]:
    rows: list[Any] = []
    for what, mission_id, request, key in ledger.writes:
        assert what == "mission_rows" and mission_id == _MISSION_ID
        assert key is not None and key.startswith(f"{_MISSION_ID}:")
        rows.extend(row.actual_instance for row in request.rows)
    return rows


def _created_payload(**overrides: Any) -> Any:
    from specify_cli.core.mission_payload import build_mission_created_payload

    fields: dict[str, Any] = {
        "mission_slug": "demo-mission",
        "target_branch": "main",
        "mission_type": "software-dev",
        "wp_count": 0,
        "friendly_name": "Demo Mission",
        "created_at": "2026-12-28T09:00:00+00:00",
        "actor": "robert@example.com",
    }
    return build_mission_created_payload(**{**fields, **overrides})


def test_mission_created_is_sent_as_one_row_addressed_by_the_missions_id(mission_dir: Path, predetermined_ledger: PredeterminedLedger) -> None:
    event_id = emit_mission_created(mission_dir, mission_dir.parent.parent, _created_payload(), actor="robert@example.com")

    (row,) = _sent_rows(predetermined_ledger)
    assert event_id
    assert str(row.event_type.value if hasattr(row.event_type, "value") else row.event_type) == MISSION_CREATED
    assert row.mission_id == _MISSION_ID
    assert row.definition is not None
    payload = row.payload
    assert (payload.mission_slug, payload.mission_type, payload.wp_count, payload.target_branch) == ("demo-mission", "software-dev", 0, "main")
    assert (payload.friendly_name, payload.mission_number, payload.actor) == ("Demo Mission", None, "robert@example.com")
    assert predetermined_ledger.writes[0][2].context.actor == "robert@example.com"


def test_a_mission_without_a_mission_id_is_refused_before_anything_is_sent(mission_dir: Path, predetermined_ledger: PredeterminedLedger) -> None:
    (mission_dir / "meta.json").write_text(json.dumps({"mission_slug": "demo-mission"}), encoding="utf-8")
    with pytest.raises(MissionRowRefused) as refused:
        emit_mission_created(mission_dir, mission_dir.parent.parent, _created_payload(), actor="cli")
    assert refused.value.error_code == MissionRowRefused.NO_MISSION_ID
    assert predetermined_ledger.writes == []


def test_local_actor_is_the_git_email(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _fake_git_config(monkeypatch, stdout="robert@example.com\n")
    assert lifecycle._resolve_local_actor() == "robert@example.com"
    assert calls and calls[0][:3] == ["git", "config", "user.email"]


@pytest.mark.parametrize("error", [False, True])
def test_local_actor_falls_back_to_cli(monkeypatch: pytest.MonkeyPatch, error: bool) -> None:
    _fake_git_config(monkeypatch, stdout="", error=error)
    assert lifecycle._resolve_local_actor() == "cli"


def test_local_actor_keeps_a_long_email(monkeypatch: pytest.MonkeyPatch) -> None:
    long_email = "a" * 200 + "@example.com"
    _fake_git_config(monkeypatch, stdout=f"{long_email}\n")
    assert lifecycle._resolve_local_actor() == long_email


def _fake_git_config(monkeypatch: pytest.MonkeyPatch, *, stdout: str, error: bool = False) -> list[list[str]]:
    calls: list[list[str]] = []

    def _run(argv: list[str], *args: Any, **kwargs: Any) -> subprocess.CompletedProcess[str]:
        calls.append(list(argv))
        if error:
            raise OSError("git missing")
        return subprocess.CompletedProcess(argv, 0, stdout=stdout, stderr="")

    monkeypatch.setattr(subprocess, "run", _run)
    return calls


def test_artifact_phase_rejects_unknown_event_type() -> None:
    with pytest.raises(ValueError, match="Unsupported artifact phase"):
        artifact_phase_fact("ImplementCompleted", mission_slug="demo-mission")


def test_a_completed_phase_without_its_artifact_is_refused() -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        artifact_phase_fact(SPECIFY_COMPLETED, mission_slug="demo-mission")


def _finalize_facts(*wp_ids: str, tasks_path: str = "kitty-specs/demo-mission/tasks.md") -> list[LifecycleFact]:
    """What one finalize-tasks run states: each work package's creation, then TasksCompleted."""
    created = [wp_created_fact(mission_slug="demo-mission", wp_id=wp_id, wp_title=f"Title {wp_id}", wp_path=f"tasks/{wp_id}.md") for wp_id in wp_ids]
    return [*created, artifact_phase_fact(TASKS_COMPLETED, mission_slug="demo-mission", artifact_path=tasks_path, wp_count=len(wp_ids))]


def _serve_rows(ledger: PredeterminedLedger, *rows: tuple[str, dict[str, Any]]) -> None:
    at = "2026-12-28T09:00:00+00:00"
    base = {"mission_slug": "demo-mission", "actor": "cli"}
    ledger.serve(
        "mission_history",
        _MISSION_ID,
        served_history(_MISSION_ID, [(kind, at, {**base, ("created_at" if kind == WP_CREATED else "at"): at, **payload}) for kind, payload in rows]),
    )


def test_a_first_run_records_every_fact_in_order_as_one_write(mission_dir: Path, predetermined_ledger: PredeterminedLedger) -> None:
    event_ids = record_lifecycle_facts_once(mission_dir, mission_dir.parent.parent, _finalize_facts("WP01", "WP02"), actor="finalize-tasks")

    first, second, completed = _sent_rows(predetermined_ledger)
    assert len(predetermined_ledger.writes) == 1 and len(event_ids) == 3
    assert (first.payload.wp_id, first.payload.wp_title, first.payload.wp_path, first.payload.depends_on) == ("WP01", "Title WP01", "tasks/WP01.md", [])
    assert second.payload.wp_id == "WP02"
    assert (completed.payload.artifact_path, completed.payload.wp_count) == ("kitty-specs/demo-mission/tasks.md", 2)


def test_a_re_run_records_nothing_the_ledger_already_holds(mission_dir: Path, predetermined_ledger: PredeterminedLedger) -> None:
    """Also when the first run named the artifact from another checkout: the fact is the artifact, not the path to it."""
    _serve_rows(
        predetermined_ledger,
        (WP_CREATED, {"wp_id": "WP01", "wp_title": "One", "depends_on": []}),
        (TASKS_COMPLETED, {"artifact_path": ".worktrees/demo-mission-coord/kitty-specs/demo-mission/tasks.md", "wp_count": 1}),
    )

    assert record_lifecycle_facts_once(mission_dir, mission_dir.parent.parent, _finalize_facts("WP01"), actor="finalize-tasks") == ()
    assert predetermined_ledger.writes == []


def test_a_re_run_records_only_the_work_package_added_since(mission_dir: Path, predetermined_ledger: PredeterminedLedger) -> None:
    _serve_rows(
        predetermined_ledger,
        (WP_CREATED, {"wp_id": "WP01", "wp_title": "One", "depends_on": []}),
        (TASKS_COMPLETED, {"artifact_path": "tasks.md", "wp_count": 1}),
    )

    record_lifecycle_facts_once(mission_dir, mission_dir.parent.parent, _finalize_facts("WP01", "WP02"), actor="finalize-tasks")

    (added,) = _sent_rows(predetermined_ledger)
    assert added.payload.wp_id == "WP02"


def test_more_facts_than_one_write_carries_are_all_recorded(mission_dir: Path, predetermined_ledger: PredeterminedLedger) -> None:
    wp_ids = [f"WP{number:02d}" for number in range(1, 71)]
    event_ids = record_lifecycle_facts_once(mission_dir, mission_dir.parent.parent, _finalize_facts(*wp_ids), actor="finalize-tasks")

    rows = _sent_rows(predetermined_ledger)
    assert [row.payload.wp_id for row in rows[:-1]] == wp_ids
    assert len(event_ids) == 71


def test_facts_of_a_mission_without_a_ledger_are_refused_and_nothing_is_sent(mission_dir: Path, predetermined_ledger: PredeterminedLedger) -> None:
    predetermined_ledger.served.clear()
    with pytest.raises(MissionRowRefused) as refused:
        record_lifecycle_facts_once(mission_dir, mission_dir.parent.parent, _finalize_facts("WP01"), actor="finalize-tasks")
    assert refused.value.error_code == MissionRowRefused.LEDGER_NOT_FOUND
    assert predetermined_ledger.writes == []


def test_reviewer_self_approval_is_sent_and_an_empty_reason_is_refused_first(mission_dir: Path, predetermined_ledger: PredeterminedLedger) -> None:
    from pydantic import ValidationError

    fields: dict[str, Any] = {"mission_slug": "demo-mission", "wp_id": "WP01", "implementing_actor": "claude", "intended_reviewer": "codex"}
    with pytest.raises(ValidationError):
        emit_reviewer_self_approval(mission_dir, mission_dir.parent.parent, failure_reason="", **fields)
    assert predetermined_ledger.writes == []

    emit_reviewer_self_approval(mission_dir, mission_dir.parent.parent, failure_reason="reviewer timed out", **fields)
    (row,) = _sent_rows(predetermined_ledger)
    assert (row.payload.wp_id, row.payload.failure_reason, row.payload.fallback_approved) == ("WP01", "reviewer timed out", True)


# ---------------------------------------------------------------------------
# Merge guard: has_non_bootstrap_status_history
# ---------------------------------------------------------------------------


#: A ``MissionCreated`` row as earlier releases wrote it to ``status.events.jsonl``.
_OLD_MISSION_CREATED_ROW: dict[str, Any] = {"event_id": "01H0", "event_type": MISSION_CREATED, "payload": {"mission_slug": "demo-mission"}}


def _lifecycle_rows(path: Path) -> list[dict[str, Any]]:
    """The rows with an ``event_type`` in a local JSONL log (the ``ProjectInitialized`` log, or an old mission log)."""
    if not path.exists():
        return []
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [row for row in rows if isinstance(row, dict) and isinstance(row.get("event_type"), str)]


def _write_jsonl(path: Path, entries: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(json.dumps(e, sort_keys=True) for e in entries) + "\n",
        encoding="utf-8",
    )


def test_has_non_bootstrap_status_history_false_when_only_bootstrap(
    feature_dir: Path,
) -> None:
    seed_status_rows(
        feature_dir,
        [
            {
                "event_id": "01H1",
                "wp_id": "WP01",
                "from_lane": None,
                "to_lane": "planned",
                "force": True,
                "actor": "finalize-tasks",
                "at": "2026-01-01T00:00:00Z",
                "mission_slug": "demo-mission",
            },
            {
                "event_id": "01H2",
                "wp_id": "WP02",
                "from_lane": "planned",
                "to_lane": "planned",
                "force": True,
                "actor": "finalize-tasks",
                "at": "2026-01-01T00:00:01Z",
                "mission_slug": "demo-mission",
            },
        ],
    )
    assert has_non_bootstrap_status_history(feature_dir) is False


def test_has_non_bootstrap_status_history_false_for_genesis_seed(
    feature_dir: Path,
) -> None:
    """#1775 review M6: the canonical post-FSM seed is genesis -> planned with
    force=False. The merge guard must still recognise it as bootstrap (not real
    history), otherwise every seeded log looks like it has advanced past planned.
    """
    seed_status_rows(
        feature_dir,
        [
            {
                "event_id": "01H1",
                "wp_id": "WP01",
                "from_lane": "genesis",
                "to_lane": "planned",
                "force": False,
                "actor": "finalize-tasks",
                "at": "2026-01-01T00:00:00Z",
                "mission_slug": "demo-mission",
            },
        ],
    )
    assert has_non_bootstrap_status_history(feature_dir) is False


def test_has_non_bootstrap_status_history_true_for_real_transition(
    feature_dir: Path,
) -> None:
    seed_status_rows(
        feature_dir,
        [
            {
                "event_id": "01H1",
                "wp_id": "WP01",
                "from_lane": None,
                "to_lane": "planned",
                "force": True,
                "actor": "finalize-tasks",
            },
            {
                "event_id": "01H2",
                "wp_id": "WP01",
                "from_lane": "planned",
                "to_lane": "in_progress",
                "force": False,
                "actor": "claude",
            },
        ],
    )
    assert has_non_bootstrap_status_history(feature_dir) is True


def test_has_non_bootstrap_status_history_false_when_lifecycle_event_present_without_real_transition(
    feature_dir: Path,
) -> None:
    _write_jsonl(mission_event_log_path(feature_dir), [_OLD_MISSION_CREATED_ROW])
    assert has_non_bootstrap_status_history(feature_dir) is False


def test_has_non_bootstrap_status_history_false_for_lifecycle_plus_bootstrap(
    feature_dir: Path,
) -> None:
    _write_jsonl(mission_event_log_path(feature_dir), [_OLD_MISSION_CREATED_ROW])
    seed_status_rows(
        feature_dir,
        [
            {
                "event_id": "01H1",
                "wp_id": "WP01",
                "from_lane": "planned",
                "to_lane": "planned",
                "force": True,
                "actor": "finalize-tasks",
            },
        ],
    )
    assert has_non_bootstrap_status_history(feature_dir) is False


def test_has_non_bootstrap_status_history_false_when_log_absent(
    tmp_path: Path,
) -> None:
    assert has_non_bootstrap_status_history(tmp_path / "absent") is False


def test_has_non_bootstrap_status_history_tolerates_noise_and_detects_planned_repair(
    feature_dir: Path,
) -> None:
    log = mission_event_log_path(feature_dir)
    log.write_text(
        "\n"
        "not-json\n"
        '["not", "an", "event"]\n'
        + json.dumps(
            {
                "event_id": "01H3",
                "wp_id": "WP01",
                "from_lane": "approved",
                "to_lane": "planned",
                "force": False,
                "actor": "repair",
            },
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )

    assert has_non_bootstrap_status_history(feature_dir) is True


def test_has_non_bootstrap_status_history_false_when_log_read_fails(feature_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    mission_event_log_path(feature_dir).write_text("{}", encoding="utf-8")

    def _raise(*args, **kwargs):  # noqa: ANN002, ANN003
        raise OSError("boom")

    monkeypatch.setattr(Path, "read_text", _raise)
    assert has_non_bootstrap_status_history(feature_dir) is False


# ---------------------------------------------------------------------------
# Sanity checks on the public surface
# ---------------------------------------------------------------------------


def test_lifecycle_event_types_complete() -> None:
    assert {
        MISSION_CREATED,
        SPECIFY_COMPLETED,
        TASKS_COMPLETED,
        WP_CREATED,
        REVIEWER_SELF_APPROVAL,
    } <= LIFECYCLE_EVENT_TYPES


def test_project_initialized_is_not_a_lifecycle_event() -> None:
    """ProjectInitialized is retired (Decision Moment 01MASGC2E0CR4T75DPBNMESCCK): no writer accepts it."""
    from spec_kitty_events import PROJECT_INITIALIZED

    assert PROJECT_INITIALIZED not in LIFECYCLE_EVENT_TYPES
