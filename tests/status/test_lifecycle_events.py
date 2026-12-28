"""Tests for the lifecycle writers: ``ProjectInitialized`` (local), the Mission lifecycle rows (Events services).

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
    MISSION_CREATED,
    PLAN_COMPLETED,
    PROJECT_INITIALIZED,
    REVIEWER_SELF_APPROVAL,
    SPECIFY_COMPLETED,
    TASKS_COMPLETED,
    WP_CREATED,
    SPECIFY_STARTED,
    append_lifecycle_event,
    emit_artifact_phase,
    emit_mission_created,
    emit_project_initialized,
    emit_reviewer_self_approval,
    emit_wp_created,
    has_lifecycle_event,
    has_non_bootstrap_status_history,
    mission_event_log_path,
    project_event_log_path,
    fanout_lifecycle_event,
    persist_lifecycle_event_local,
)
from tests._support.ledger_harness import PredeterminedLedger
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
# ProjectInitialized
# ---------------------------------------------------------------------------


def test_project_initialized_persists_and_dedupes(repo: Path) -> None:
    env1 = emit_project_initialized(
        repo,
        project_uuid="proj-123",
        project_slug="demo",
        actor="test",
    )
    env2 = emit_project_initialized(
        repo,
        project_uuid="proj-123",
        project_slug="demo",
        actor="test",
    )

    log = project_event_log_path(repo)
    assert log.exists(), "project event log was not created"
    assert env1 is not None and env1["event_type"] == PROJECT_INITIALIZED
    assert env2 is None, "duplicate ProjectInitialized for the same UUID must be skipped"

    entries = _lifecycle_rows(log)
    assert len(entries) == 1
    payload = entries[0]["payload"]
    assert payload["project_uuid"] == "proj-123"
    assert payload["project_slug"] == "demo"
    assert payload["actor"] == "test"


def test_project_initialized_writes_canonical_jsonl(repo: Path) -> None:
    emit_project_initialized(repo, project_uuid="abc", project_slug="x", actor="t")
    log = project_event_log_path(repo)
    raw = log.read_text(encoding="utf-8").strip().splitlines()
    assert len(raw) == 1
    payload = json.loads(raw[0])
    assert payload["event_type"] == PROJECT_INITIALIZED
    assert payload["aggregate_type"] == "Project"


# ---------------------------------------------------------------------------
# Mission lifecycle rows: the command sent through the write seam (Events 13).
# The predetermined ledger stands in for the service: it acknowledges and
# records the request; the service's own behaviour is not tested here.
# ---------------------------------------------------------------------------

_MISSION_ID = "01J6XW9KQT7M0YB3N4R5CQZ2EX"


@pytest.fixture()
def mission_dir(tmp_path: Path) -> Path:
    from tests._support.mission_definition import record_mission_type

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
    from specify_cli.status.mission_rows import MissionRowRefused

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


def test_artifact_phase_rejects_unknown_event_type(mission_dir: Path, predetermined_ledger: PredeterminedLedger) -> None:
    with pytest.raises(ValueError, match="Unsupported artifact phase"):
        emit_artifact_phase(mission_dir, mission_dir.parent.parent, event_type="ImplementCompleted", mission_slug="demo-mission")
    assert predetermined_ledger.writes == []


def test_artifact_phases_send_the_fields_their_contract_carries(mission_dir: Path, predetermined_ledger: PredeterminedLedger) -> None:
    root = mission_dir.parent.parent
    emit_artifact_phase(mission_dir, root, event_type=SPECIFY_STARTED, mission_slug="demo-mission", actor="cli", artifact_path="kitty-specs/demo-mission/spec.md")
    emit_artifact_phase(mission_dir, root, event_type=PLAN_COMPLETED, mission_slug="demo-mission", actor="cli", artifact_path="plan.md", summary="planned")
    emit_artifact_phase(mission_dir, root, event_type=TASKS_COMPLETED, mission_slug="demo-mission", actor="cli", artifact_path="tasks.md", wp_count=3)

    started, plan_completed, tasks_completed = _sent_rows(predetermined_ledger)
    assert started.payload.artifact_path == "kitty-specs/demo-mission/spec.md"
    assert (plan_completed.payload.artifact_path, plan_completed.payload.summary) == ("plan.md", "planned")
    assert (tasks_completed.payload.artifact_path, tasks_completed.payload.wp_count) == ("tasks.md", 3)


def test_a_completed_phase_without_its_artifact_is_refused_before_sending(mission_dir: Path, predetermined_ledger: PredeterminedLedger) -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        emit_artifact_phase(mission_dir, mission_dir.parent.parent, event_type=SPECIFY_COMPLETED, mission_slug="demo-mission")
    assert predetermined_ledger.writes == []


def test_wp_created_sends_one_row_per_call(mission_dir: Path, predetermined_ledger: PredeterminedLedger) -> None:
    root = mission_dir.parent.parent
    emit_wp_created(mission_dir, root, mission_slug="demo-mission", wp_id="WP01", wp_title="One", wp_path="tasks/WP01.md", depends_on=["WP00"])
    emit_wp_created(mission_dir, root, mission_slug="demo-mission", wp_id="WP02", wp_title="Two")

    first, second = _sent_rows(predetermined_ledger)
    assert (first.payload.wp_id, first.payload.wp_title, first.payload.wp_path, first.payload.depends_on) == ("WP01", "One", "tasks/WP01.md", ["WP00"])
    assert (second.payload.wp_id, second.payload.depends_on) == ("WP02", [])
    assert predetermined_ledger.writes[0][3] != predetermined_ledger.writes[1][3], "each call is its own logical write"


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
        PROJECT_INITIALIZED,
        MISSION_CREATED,
        SPECIFY_COMPLETED,
        TASKS_COMPLETED,
        WP_CREATED,
        REVIEWER_SELF_APPROVAL,
    } <= LIFECYCLE_EVENT_TYPES


def test_has_lifecycle_event_matches_dedup_keys(feature_dir: Path) -> None:
    log = mission_event_log_path(feature_dir)
    append_lifecycle_event(
        log,
        WP_CREATED,
        {
            "mission_slug": "demo-mission",
            "wp_id": "WP07",
            "wp_title": "demo",
            "depends_on": [],
            "actor": "test",
        },
        aggregate_id="WP07",
        aggregate_type="WorkPackage",
        dedup_keys={"mission_slug": "demo-mission", "wp_id": "WP07"},
    )
    assert has_lifecycle_event(log, event_type=WP_CREATED, dedup_keys={"mission_slug": "demo-mission", "wp_id": "WP07"})
    assert not has_lifecycle_event(log, event_type=WP_CREATED, dedup_keys={"mission_slug": "demo-mission", "wp_id": "WP99"})


def test_has_lifecycle_event_ignores_non_mapping_payload(feature_dir: Path) -> None:
    log = mission_event_log_path(feature_dir)
    _write_jsonl(log, [{"event_type": WP_CREATED, "payload": ["not", "a", "mapping"]}])

    assert not has_lifecycle_event(log, event_type=WP_CREATED, dedup_keys={"mission_slug": "demo-mission"})


def test_append_lifecycle_event_rejects_unknown_type(feature_dir: Path) -> None:
    assert (
        append_lifecycle_event(
            mission_event_log_path(feature_dir),
            "NotARealLifecycleEvent",
            {},
            aggregate_id="x",
            aggregate_type="Unknown",
        )
        is None
    )


def test_append_lifecycle_event_returns_none_when_write_fails(feature_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def _raise(path: Path, line: str) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(lifecycle, "_atomic_append", _raise)

    assert (
        append_lifecycle_event(
            mission_event_log_path(feature_dir),
            WP_CREATED,
            {"mission_slug": "demo-mission", "wp_id": "WP01"},
            aggregate_id="WP01",
            aggregate_type="WorkPackage",
        )
        is None
    )


def test_persist_local_then_explicit_hosted_fanout_uses_same_envelope(
    feature_dir: Path,
) -> None:
    from specify_cli.status import adapters

    adapters.reset_handlers()
    captured: list[dict[str, object]] = []
    adapters.register_lifecycle_fanout_handler(lambda **kwargs: captured.append(dict(kwargs)))
    log_path = mission_event_log_path(feature_dir)
    try:
        envelope = persist_lifecycle_event_local(
            log_path,
            WP_CREATED,
            {"mission_slug": "demo-mission", "wp_id": "WP01"},
            aggregate_id="WP01",
            aggregate_type="WorkPackage",
            mission_slug="demo-mission",
        )

        assert envelope is not None
        assert _lifecycle_rows(log_path) == [envelope]
        assert captured == []

        fanout_lifecycle_event(envelope, log_path=log_path)

        assert captured == [{"envelope": envelope, "log_path": log_path}]
        assert captured[0]["envelope"] is envelope
        assert _lifecycle_rows(log_path) == [envelope]
    finally:
        adapters.reset_handlers()


def test_append_lifecycle_event_composes_local_write_and_hosted_fanout(
    feature_dir: Path,
) -> None:
    from specify_cli.status import adapters

    adapters.reset_handlers()
    captured: list[dict[str, object]] = []
    adapters.register_lifecycle_fanout_handler(lambda **kwargs: captured.append(dict(kwargs)))
    log_path = mission_event_log_path(feature_dir)
    try:
        envelope = append_lifecycle_event(
            log_path,
            WP_CREATED,
            {"mission_slug": "demo-mission", "wp_id": "WP01"},
            aggregate_id="WP01",
            aggregate_type="WorkPackage",
            mission_slug="demo-mission",
        )

        assert envelope is not None
        assert _lifecycle_rows(log_path) == [envelope]
        assert captured == [{"envelope": envelope, "log_path": log_path}]
    finally:
        adapters.reset_handlers()


def test_local_write_failure_returns_none_without_hosted_fanout(
    feature_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from specify_cli.status import adapters

    adapters.reset_handlers()
    captured: list[dict[str, object]] = []
    adapters.register_lifecycle_fanout_handler(lambda **kwargs: captured.append(dict(kwargs)))

    def fail_write(path: Path, line: str) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(lifecycle, "_atomic_append", fail_write)
    try:
        envelope = persist_lifecycle_event_local(
            mission_event_log_path(feature_dir),
            WP_CREATED,
            {"mission_slug": "demo-mission", "wp_id": "WP01"},
            aggregate_id="WP01",
            aggregate_type="WorkPackage",
            mission_slug="demo-mission",
        )

        assert envelope is None
        assert captured == []
    finally:
        adapters.reset_handlers()


def test_lifecycle_repo_root_resolution_handles_supported_logs(repo: Path) -> None:
    """FR-001 adoption: ``_repo_root_for_lifecycle_log`` routes to
    ``resolve_canonical_root`` so it is CWD-invariant (D-12).

    Any log path INSIDE a git repo resolves to the canonical root.  The old
    structural path-name filter (project vs mission log pattern check) is
    replaced by the public resolver, so ``unknown_log`` (a path inside the
    same git repo) also resolves correctly.  A path not inside any git repo,
    and ``None``, still returns ``None`` (fail-closed).
    """
    project_log = project_event_log_path(repo)
    mission_log = repo / "kitty-specs" / "demo-mission" / "status.events.jsonl"
    # Any path inside the same git repo resolves to the canonical root.
    other_log = repo / "other" / "status.events.jsonl"

    assert lifecycle._repo_root_for_lifecycle_log(None) is None
    assert lifecycle._repo_root_for_lifecycle_log(project_log) == repo
    assert lifecycle._repo_root_for_lifecycle_log(mission_log) == repo
    # After adoption: other paths inside the git repo also resolve (no path-name filter).
    assert lifecycle._repo_root_for_lifecycle_log(other_log) == repo


def test_lifecycle_repo_root_resolution_fails_closed_outside_git(
    repo: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A path the resolver cannot anchor to a git root returns ``None``.

    Fail-closed branch: when ``resolve_canonical_root`` raises
    ``WorkspaceRootNotFound`` (path not inside any git repo), the helper
    swallows it and returns ``None`` rather than guessing a root.
    """
    from specify_cli.workspace.root_resolver import WorkspaceRootNotFound

    def _raise(_start: Path) -> Path:
        raise WorkspaceRootNotFound("no git root")

    monkeypatch.setattr(lifecycle, "resolve_canonical_root", _raise)
    assert lifecycle._repo_root_for_lifecycle_log(repo / "anywhere.jsonl") is None
