"""FR-016: the one bound review gate still runs, where it runs today (interim).

``in_progress -> for_review`` runs the pre-review regression gate for a
code-producing Mission (its recorded definition declares the work-package
steps) and for no other. One code-producing fixture shows a failing gate (a new
test failure, block mode on: the move is refused) and a passing gate (the same
work with the failure fixed: the move is recorded with a passing verdict). A
research Mission carrying the same failing work is not gated.

The gate's command is the project's declared ``review.test_command``. A per-WP
``pre_review_test_scope`` override is deliberately not used: it bypasses binding
resolution, today as on the base revision, so it would not show the binding.

Everything runs for real through ``move-task``'s orchestrator: real git, real
pytest, the real gate engine. Only the Mission bookkeeping ports are faked, as
in ``test_pre_review_gate_integration.py`` whose fixture helpers this reuses.
"""

from __future__ import annotations

import json
import shlex
import sys
from pathlib import Path

import pytest
import typer

from specify_cli.review.gate_bindings import GateCoverage, resolve_gate_bindings_for_transition
from tests.lane_test_utils import write_mission_meta
from tests.review.test_pre_review_gate_integration import (
    _CONSUMER_TEST_BODY,
    _MISSION,
    _build_base_repo,
    _fake_ports,
    _fixture_workspace,
    _gate_metadata,
    _git_commit_all,
    _probe_failure_nodeid,
    _run_move,
    _seed_baseline,
    _seed_wp_event,
    _write_file,
)

pytestmark = [pytest.mark.git_repo, pytest.mark.integration]

_EDGE = "in_progress->for_review"


def _mission_with_failing_work(tmp_path: Path, mission_type: str) -> tuple[Path, Path, str]:
    """A repo whose lane work breaks a consuming test that passes on the base.

    It holds a Mission of ``mission_type`` (its definition recorded) with WP01 in
    progress, a declared gate command, and block mode on. Returns
    ``(repo, feature_dir, failing_nodeid)``.
    """
    repo = _build_base_repo(
        tmp_path,
        extra_base_files={"src/specify_cli/git/foo.py": "VALUE = 1\n", "tests/git/test_consumer.py": _CONSUMER_TEST_BODY},
    )
    feature_dir = repo / "kitty-specs" / _MISSION
    (feature_dir / "tasks").mkdir(parents=True)
    write_mission_meta(feature_dir, mission_type=mission_type)
    (feature_dir / "tasks" / "WP01-test.md").write_text(
        "---\nwork_package_id: WP01\ntitle: Test WP01\nexecution_mode: code_change\nagent: testbot\n"
        "owned_files:\n  - src/specify_cli/git/**\nauthoritative_surface: src/specify_cli/git/\n---\n\n# WP01\n\n## Activity Log\n",
        encoding="utf-8",
    )
    _seed_wp_event(feature_dir, "WP01", "in_progress")
    _seed_baseline(feature_dir, "WP01-test", failed=0)
    command = f"{shlex.quote(sys.executable)} -m pytest tests/git -q --junitxml={{output_file}}"
    (repo / ".kittify").mkdir(exist_ok=True)
    (repo / ".kittify" / "config.yaml").write_text(
        f"review:\n  test_command: {json.dumps(command)}\n  test_output_format: junit_xml\n  fail_on_pre_review_regression: true\n",
        encoding="utf-8",
    )
    _write_file(repo, "src/specify_cli/git/foo.py", "VALUE = 2\n")
    _git_commit_all(repo, "wip: bump VALUE without updating the consumer")
    return repo, feature_dir, _probe_failure_nodeid(repo)


def test_code_producing_mission_gate_fails_then_passes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    repo, feature_dir, failing_nodeid = _mission_with_failing_work(tmp_path, "software-dev")
    binding = resolve_gate_bindings_for_transition(feature_dir, _EDGE)
    assert binding.coverage is GateCoverage.ACTIVE, binding.reason

    # Failing gate: the new failure blocks the move (block mode), nothing is recorded.
    ports, router = _fake_ports(feature_dir)
    with pytest.raises(typer.Exit) as refused:
        _run_move(repo, ports=ports, workspace_resolution=_fixture_workspace(repo))
    assert refused.value.exit_code == 1
    assert router.status_calls == []
    assert failing_nodeid in json.loads(capsys.readouterr().out)["error"]

    # Passing gate: the same Mission and lane once the consumer is fixed.
    _write_file(repo, "src/specify_cli/git/foo.py", "VALUE = 1\n")
    _write_file(repo, "src/specify_cli/git/bar.py", "OTHER = 1\n")
    _git_commit_all(repo, "fix: keep the consumer contract")
    ports, router = _fake_ports(feature_dir)
    _run_move(repo, ports=ports, workspace_resolution=_fixture_workspace(repo))
    assert len(router.status_calls) == 1
    metadata = _gate_metadata(router.status_calls[0])
    assert metadata["outcome"] == "no_new_failures", metadata
    assert metadata["blocked"] is False


def test_research_mission_is_not_gated(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A Mission whose recorded definition declares no work-package lifecycle is not gated: it has no
    Work Packages, so the move is refused by name before any gate runs (FR-005)."""
    repo, feature_dir, failing_nodeid = _mission_with_failing_work(tmp_path, "research")
    binding = resolve_gate_bindings_for_transition(feature_dir, _EDGE)
    assert binding.coverage is GateCoverage.NO_BINDING

    ports, router = _fake_ports(feature_dir)
    with pytest.raises(typer.Exit):
        _run_move(repo, ports=ports, workspace_resolution=_fixture_workspace(repo))

    # The same failing work, block mode on: nothing is recorded and no test ran.
    assert router.status_calls == []
    output = capsys.readouterr().out
    assert "MISSION_HAS_NO_WORK_PACKAGES" in output
    assert failing_nodeid not in output
