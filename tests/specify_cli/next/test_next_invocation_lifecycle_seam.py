"""Shared regression test for the FR-014 next-invocation lifecycle seam.

Mission ``design-phase-orchestrator-api-01M1HE6M``, WP02. The side effects of a
``next`` invocation -- ``pair_previous_lifecycle_record`` and
``write_issuance_lifecycle_record`` -- live in one extracted, shared seam
(``runtime.next.next_invocation_lifecycle``), beside ``mission_event_log_write``,
which locates the Mission event log ``next`` commits. The third effect, a
``MissionNextInvoked`` row, is retired (Decision Moment 01MASGC7MC7G20RYWWD1AMAYW4).

:func:`assert_lifecycle_seam_effects` is a caller-agnostic regression helper
that fails if a caller stops writing the issuance-lifecycle-record store, or
writes a ``MissionNextInvoked`` row again. Its answer-path callers (``next --answer`` and
the orchestrator-api ``answer-decision`` verb) were retired with the runtime
decision-input mechanism (ruling (c), 20 December 2026); the advancing
``next --result`` path drives it now.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from typer.testing import CliRunner

from runtime.next.next_invocation_lifecycle import (
    mission_event_log_write,
    pair_previous_lifecycle_record,
    write_issuance_lifecycle_record,
)

from specify_cli import app as cli_app
from specify_cli.invocation.lifecycle import read_lifecycle_records
from specify_cli.mission_v1.events import MISSION_EVENTS_FILE

from tests.runtime._next_mission_scaffold import direct_on_main_meta
from tests._factories import provision_test_charter
from tests._support.status_seed import start_ledger

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

runner = CliRunner()

# Referenced directly (not just imported) so a stale re-export or a renamed
# symbol fails loudly here too, not only via the CLI-path exercise below --
# and so ruff does not flag the seam import as unused.
_SEAM_FUNCTIONS: tuple[Callable[..., Any], ...] = (
    pair_previous_lifecycle_record,
    mission_event_log_write,
    write_issuance_lifecycle_record,
)

_MISSION_SLUG = "042-lifecycle-seam-feature"


def _event_log_rows(feature_dir: Path) -> list[dict[str, Any]]:
    log = feature_dir / MISSION_EVENTS_FILE
    if not log.is_file():
        return []
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]


_MISSION_TYPE = "lifecycle-seam-mission"


def assert_lifecycle_seam_effects(
    feature_dir: Path,
    repo_root: Path,
    mission_slug: str,
    run_action: Callable[[], None],
) -> None:
    """Assert ``run_action`` exercised the lifecycle-seam side effects, and wrote no retired row.

    ``run_action``: zero-arg callable performing the action under test.

    Snapshots the mission-events log and the issuance-lifecycle-record store
    before and after ``run_action()``, then asserts (via plain ``assert`` --
    this repo's pytest-native style, no bool return) that:

    1. ``mission-events.jsonl`` gained rows (the progression record), none of
       them a retired ``MissionNextInvoked`` row.
    2. The count of paired (``completed``/``failed``) lifecycle records
       increased (``pair_previous_lifecycle_record`` paired an outstanding
       ``started`` record).
    3. The count of ``started`` lifecycle records increased
       (``write_issuance_lifecycle_record`` wrote a new issuance record).

    A failing assertion here points directly at which seam effect regressed -- mission_slug is accepted for symmetry with a
    future caller that needs it to scope its own read, even though the CLI
    path here reads via ``repo_root``/``feature_dir`` alone.
    """
    del mission_slug  # accepted for shape-symmetry

    events_before = _event_log_rows(feature_dir)
    records_before = read_lifecycle_records(repo_root)
    paired_before = sum(1 for r in records_before if r.phase != "started")
    started_before = sum(1 for r in records_before if r.phase == "started")

    run_action()

    events_after = _event_log_rows(feature_dir)
    records_after = read_lifecycle_records(repo_root)
    paired_after = sum(1 for r in records_after if r.phase != "started")
    started_after = sum(1 for r in records_after if r.phase == "started")

    new_events = events_after[len(events_before) :]
    assert new_events, "expected the advance to append its progression rows to mission-events.jsonl"
    assert not any(e.get("type") == "MissionNextInvoked" for e in new_events), (
        f"MissionNextInvoked is retired (Decision Moment 01MASGC7MC7G20RYWWD1AMAYW4); new mission-events.jsonl entries: {new_events!r}"
    )
    assert paired_after > paired_before, (
        f"expected pair_previous_lifecycle_record to pair an outstanding `started` record (paired count {paired_before} -> {paired_after})"
    )
    assert started_after > started_before, (
        f"expected write_issuance_lifecycle_record to write a new `started` record (started count {started_before} -> {started_after})"
    )


# ---------------------------------------------------------------------------
# Fixture-mission builders.
#
# Verbatim-pattern reuse of ``tests/next/test_next_command_integration.py``'s
# proven, real (unmocked) fixture builders, duplicated here rather than
# imported across test-suite boundaries. The mission is a THREE-step chain:
# see ``_write_three_step_mission`` for why.
# ---------------------------------------------------------------------------


def _init_git_repo(path: Path) -> None:
    subprocess.run(["git", "init", "--initial-branch=main"], cwd=path, capture_output=True, check=True)
    subprocess.run(["git", "config", "user.email", "test@test.com"], cwd=path, capture_output=True, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=path, capture_output=True, check=True)
    (path / "README.md").write_text("# test", encoding="utf-8")
    subprocess.run(["git", "add", "README.md"], cwd=path, capture_output=True, check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=path, capture_output=True, check=True)


def _scaffold_project(tmp_path: Path, *, mission_slug: str, mission_type: str) -> Path:
    """Scaffold a minimal spec-kitty project with a mission carrying a real
    ``mission_id`` -- the lifecycle seam's PRIMARY-anchoring reads
    (``resolve_mission_identity(...).mission_id``) are a fail-closed no-op
    without one (FR-004/#2278), which would silently defeat this test.
    """
    repo_root = tmp_path / "project"
    repo_root.mkdir()
    _init_git_repo(repo_root)

    kittify = repo_root / ".kittify"
    kittify.mkdir()
    provision_test_charter(repo_root)

    from specify_cli.identity.project import ensure_identity

    ensure_identity(repo_root)

    feature_dir = repo_root / "kitty-specs" / mission_slug
    feature_dir.mkdir(parents=True)
    (feature_dir / "meta.json").write_text(
        json.dumps(direct_on_main_meta(mission_type, mission_id="01K2SEAM000000000000000001")),
        encoding="utf-8",
    )
    return repo_root


def _write_three_step_mission(repo_root: Path, mission_type: str, mission_slug: str) -> None:
    """Record a definition of three plain steps in a linear chain for ``mission_slug``.

    Three steps, so that after one issuing call a further advancing call both
    pairs the outstanding ``started`` record and issues the next step. The
    definition is recorded in the Mission the way ``agent mission create`` does
    (FR-003).
    """
    from tests._support.mission_definition import record_mission_type, write_definition

    source = write_definition(repo_root / ".kittify" / "mission-types" / mission_type, mission_type, ("step_one", "step_two", "execute"))
    record_mission_type(repo_root / "kitty-specs" / mission_slug, mission_type, source=source)
    start_ledger(repo_root / "kitty-specs" / mission_slug)


class TestNextAdvanceLifecycleSeamEffects:
    """Drives the real ``spec-kitty next --result`` CLI path through the shared seam."""

    def test_advance_path_pairs_and_issues_through_the_shared_seam(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        repo_root = _scaffold_project(tmp_path, mission_slug=_MISSION_SLUG, mission_type=_MISSION_TYPE)
        _write_three_step_mission(repo_root, _MISSION_TYPE, _MISSION_SLUG)
        monkeypatch.chdir(repo_root)
        feature_dir = repo_root / "kitty-specs" / _MISSION_SLUG
        agent = "wp02-seam-test"

        # --- setup: issue `step_one`, so an outstanding `started` record exists
        # outside the measured window.
        issue_step_one = runner.invoke(
            cli_app,
            ["next", "--agent", agent, "--mission", _MISSION_SLUG, "--result", "success", "--json"],
        )
        assert issue_step_one.exit_code == 0, issue_step_one.output
        assert json.loads(issue_step_one.stdout)["kind"] == "step"

        # --- run_action: the advancing call pairs `step_one` and issues the next step.
        def run_action() -> None:
            advance_result = runner.invoke(
                cli_app,
                ["next", "--agent", agent, "--mission", _MISSION_SLUG, "--result", "success", "--json"],
            )
            assert advance_result.exit_code == 0, advance_result.output
            assert json.loads(advance_result.stdout)["kind"] == "step"

        assert_lifecycle_seam_effects(feature_dir, repo_root, _MISSION_SLUG, run_action)


# ---------------------------------------------------------------------------
# Direct-call branch coverage (diff-coverage 90% floor on
# ``src/runtime/next/*`` -- ci-quality.yml's ``diff-coverage`` critical-path
# job). The CLI-path test above genuinely exercises the seam end-to-end (the
# WP's own real acceptance evidence) but only walks the "happy" branch of
# each function once; these narrower, direct calls into the public seam
# functions themselves (bypassing the CLI) hit the remaining best-effort
# fail-closed branches -- the owned fork, the placement-seam
# exception guard, a corrupt/legacy meta.json, a non-"success" result, and a
# write failure -- without the overhead of a full CLI+git fixture per case.
# Fixture shape (a bare ``repo_root/kitty-specs/<slug>/meta.json``, no git
# init, no charter) is the verbatim pattern already used the same way by
# ``tests/integration/test_next_lifecycle_records.py``'s ``_setup_mission``
# for the pre-extraction private functions.
# ---------------------------------------------------------------------------


def _setup_mission_dir(repo_root: Path, *, mission_slug: str, mission_id: str | None) -> Path:
    feature_dir = repo_root / "kitty-specs" / mission_slug
    feature_dir.mkdir(parents=True, exist_ok=True)
    meta: dict[str, object] = {"mission_type": "software-dev"}
    if mission_id is not None:
        meta["mission_id"] = mission_id
    (feature_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    return feature_dir


class _FakeArtifact:
    def __init__(self, read_dir: Path) -> None:
        self.read_dir = read_dir


class _FakeMissionContext:
    """Stands in for ``mission_runtime.MissionContext`` on the
    owned fork -- only ``.artifact(kind).read_dir``
    is used by the seam functions."""

    def __init__(self, read_dir: Path) -> None:
        self._read_dir = read_dir

    def artifact(self, _kind: object) -> _FakeArtifact:
        return _FakeArtifact(self._read_dir)


def _owned_stand_in(store_root: Path, mission_dir: Path | None = None) -> Any:
    """A stand-in fact whose owned root is the record store under test.

    These tests exercise the seam functions, not the validator, so a
    ``SimpleNamespace`` carrying the fields the seam reads is enough: the owned
    root and Mission directory, plus the topology and repository root the
    status read door reads (#7539).
    """
    from mission_runtime import MissionTopology

    return SimpleNamespace(
        owned_root=store_root,
        mission_dir=mission_dir,
        repository_root=store_root,
        topology=MissionTopology.SINGLE_BRANCH,
    )


class TestSeamFunctionsOwnedFork:
    """WP11: the three functions read the fact's own mission dir on the
    owned fork (WP18 re-pointed these from the retired ``effective_root=``
    keyword to ``owned=``)."""

    def test_pair_previous_lifecycle_record_uses_the_owned_fact(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        mission_slug = "042-effective-root-mission"
        mission_id = "01HSEAMEFFECTIVEROOTULID01"
        feature_dir = _setup_mission_dir(tmp_path, mission_slug=mission_slug, mission_id=mission_id)
        from specify_cli.invocation.lifecycle import write_started

        write_started(
            tmp_path,
            canonical_action_id="step_one::step_one",
            agent="wp02-direct",
            mission_id=mission_id,
        )

        monkeypatch.setattr(
            "runtime.next.next_invocation_lifecycle.mission_context_for",
            lambda *_a, **_k: _FakeMissionContext(feature_dir),
        )

        pair_previous_lifecycle_record(
            "wp02-direct",
            mission_slug,
            "success",
            tmp_path,
            owned=_owned_stand_in(tmp_path, feature_dir),
        )

        from specify_cli.invocation.lifecycle import read_lifecycle_records

        records = read_lifecycle_records(tmp_path)
        assert any(r.phase == "completed" for r in records), f"expected the owned fork to still pair the outstanding started record; records={records!r}"

    def test_write_issuance_lifecycle_record_uses_the_owned_fact(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        mission_slug = "042-effective-root-mission-2"
        mission_id = "01HSEAMEFFECTIVEROOTULID02"
        feature_dir = _setup_mission_dir(tmp_path, mission_slug=mission_slug, mission_id=mission_id)
        monkeypatch.setattr(
            "runtime.next.next_invocation_lifecycle.mission_context_for",
            lambda *_a, **_k: _FakeMissionContext(feature_dir),
        )
        decision = SimpleNamespace(action="step_one", mission_state="step_one", kind="step", wp_id=None)

        write_issuance_lifecycle_record(
            "wp02-direct",
            mission_slug,
            tmp_path,
            decision,
            owned=_owned_stand_in(tmp_path, feature_dir),
        )

        from specify_cli.invocation.lifecycle import read_lifecycle_records

        records = read_lifecycle_records(tmp_path)
        assert any(r.phase == "started" for r in records), f"expected a started record via the owned fork; records={records!r}"


class TestOwnedArm:
    """WP11 T063/T060 (review cycle 1 finding 9): on the owned arm the
    lifecycle store is P's (WP18 retired the legacy ``effective_root=`` mint
    arm and its test)."""

    def test_owned_arm_writes_and_pairs_records_in_the_owned_root_store(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        repo_root = tmp_path / "R"
        owned_root = tmp_path / "P"
        repo_root.mkdir()
        owned_root.mkdir()
        mission_slug = "042-owned-arm-mission"
        feature_dir = _setup_mission_dir(owned_root, mission_slug=mission_slug, mission_id="01HSEAMOWNEDARMULID0001")
        monkeypatch.setattr(
            "runtime.next.next_invocation_lifecycle.mission_context_for",
            lambda *_a, **_k: _FakeMissionContext(feature_dir),
        )
        owned: Any = SimpleNamespace(owned_root=owned_root, mission_dir=feature_dir)
        decision = SimpleNamespace(action="step_one", mission_state="step_one", kind="step", wp_id=None)

        write_issuance_lifecycle_record("wp11-agent", mission_slug, repo_root, decision, owned=owned)
        assert [r.phase for r in read_lifecycle_records(owned_root)] == ["started"]
        assert read_lifecycle_records(repo_root) == []

        pair_previous_lifecycle_record("wp11-agent", mission_slug, "success", repo_root, owned=owned)
        assert sorted(r.phase for r in read_lifecycle_records(owned_root)) == ["completed", "started"]
        assert read_lifecycle_records(repo_root) == []


class TestSeamFunctionsFailClosedBranches:
    """Every best-effort ``except``/early-return branch, exercised directly."""

    def test_pair_previous_lifecycle_record_swallows_mission_context_exception(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(
            "runtime.next.next_invocation_lifecycle.mission_context_for",
            lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("boom")),
        )
        # Must not raise -- best-effort, fail-closed.
        pair_previous_lifecycle_record("agent", "no-such-mission", "success", tmp_path)

    def test_pair_previous_lifecycle_record_swallows_corrupt_meta(self, tmp_path: Path) -> None:
        mission_slug = "042-corrupt-meta-mission"
        feature_dir = tmp_path / "kitty-specs" / mission_slug
        feature_dir.mkdir(parents=True)
        (feature_dir / "meta.json").write_text("{not valid json", encoding="utf-8")

        # Must not raise -- MissionMetaReadError is caught, not propagated.
        pair_previous_lifecycle_record("agent", mission_slug, "success", tmp_path)

    def test_pair_previous_lifecycle_record_noop_without_mission_id(self, tmp_path: Path) -> None:
        mission_slug = "042-legacy-no-mission-id"
        _setup_mission_dir(tmp_path, mission_slug=mission_slug, mission_id=None)

        # Must not raise, and must not write anything (fail-closed, #2278).
        pair_previous_lifecycle_record("agent", mission_slug, "success", tmp_path)

        from specify_cli.invocation.lifecycle import read_lifecycle_records

        assert read_lifecycle_records(tmp_path) == []

    def test_pair_previous_lifecycle_record_non_success_result_writes_failed_phase(self, tmp_path: Path) -> None:
        mission_slug = "042-blocked-result-mission"
        mission_id = "01HSEAMBLOCKEDRESULTULID04"
        _setup_mission_dir(tmp_path, mission_slug=mission_slug, mission_id=mission_id)
        from specify_cli.invocation.lifecycle import (
            read_lifecycle_records,
            write_started,
        )

        write_started(
            tmp_path,
            canonical_action_id="step_one::step_one",
            agent="agent",
            mission_id=mission_id,
        )

        pair_previous_lifecycle_record("agent", mission_slug, "blocked", tmp_path)

        records = read_lifecycle_records(tmp_path)
        paired = [r for r in records if r.phase != "started"]
        assert len(paired) == 1
        assert paired[0].phase == "failed"
        assert paired[0].reason == "blocked"

    def test_write_issuance_lifecycle_record_swallows_mission_context_exception(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(
            "runtime.next.next_invocation_lifecycle.mission_context_for",
            lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("boom")),
        )
        decision = SimpleNamespace(action="step_one", mission_state="step_one", kind="step", wp_id=None)
        write_issuance_lifecycle_record("agent", "no-such-mission", tmp_path, decision)

    def test_write_issuance_lifecycle_record_swallows_corrupt_meta(self, tmp_path: Path) -> None:
        mission_slug = "042-corrupt-meta-mission-2"
        feature_dir = tmp_path / "kitty-specs" / mission_slug
        feature_dir.mkdir(parents=True)
        (feature_dir / "meta.json").write_text("{not valid json", encoding="utf-8")
        decision = SimpleNamespace(action="step_one", mission_state="step_one", kind="step", wp_id=None)

        write_issuance_lifecycle_record("agent", mission_slug, tmp_path, decision)

    def test_write_issuance_lifecycle_record_noop_without_mission_id(self, tmp_path: Path) -> None:
        mission_slug = "042-legacy-no-mission-id-2"
        _setup_mission_dir(tmp_path, mission_slug=mission_slug, mission_id=None)
        decision = SimpleNamespace(action="step_one", mission_state="step_one", kind="step", wp_id=None)

        write_issuance_lifecycle_record("agent", mission_slug, tmp_path, decision)

        from specify_cli.invocation.lifecycle import read_lifecycle_records

        assert read_lifecycle_records(tmp_path) == []

    def test_write_issuance_lifecycle_record_swallows_canonical_id_value_error(self, tmp_path: Path) -> None:
        mission_slug = "042-whitespace-action-mission"
        mission_id = "01HSEAMWHITESPACEULID05"
        _setup_mission_dir(tmp_path, mission_slug=mission_slug, mission_id=mission_id)
        # Truthy (non-empty) but whitespace-only after strip -- passes the
        # ``if not action or not mission_state`` guard, then
        # ``make_canonical_action_id`` raises ValueError, which must be
        # swallowed (fail-closed), not propagated.
        decision = SimpleNamespace(action=" ", mission_state="step_one", kind="step", wp_id=None)

        write_issuance_lifecycle_record("agent", mission_slug, tmp_path, decision)

        from specify_cli.invocation.lifecycle import read_lifecycle_records

        assert read_lifecycle_records(tmp_path) == []

    def test_write_issuance_lifecycle_record_swallows_write_started_oserror(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        mission_slug = "042-write-started-oserror-mission"
        mission_id = "01HSEAMOSERRORULID06"
        _setup_mission_dir(tmp_path, mission_slug=mission_slug, mission_id=mission_id)
        monkeypatch.setattr(
            "specify_cli.invocation.lifecycle.write_started",
            lambda *_a, **_k: (_ for _ in ()).throw(OSError("disk full")),
        )
        decision = SimpleNamespace(action="step_one", mission_state="step_one", kind="step", wp_id=None)

        # Must not raise -- the lifecycle log is observability only.
        write_issuance_lifecycle_record("agent", mission_slug, tmp_path, decision)

    def test_mission_event_log_write_degrades_to_none_on_exception(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        # WP06 (FR-009): resolved through the status write seam; an unresolvable Mission degrades to None.
        monkeypatch.setattr(
            "runtime.next.next_invocation_lifecycle.placement_seam",
            lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("boom")),
        )
        decision = SimpleNamespace(kind="query", action=None, wp_id=None, mission_state=None, mission="no-such-mission")

        # Must not raise -- locating the log never breaks ``next``.
        assert mission_event_log_write("no-such-mission", tmp_path, decision) is None
