"""Real create/refusal; the Events write seam is the predetermined ledger, which records the command.

The ledger-starting ``MissionCreated`` (FR-004) is written only once the local create committed: a
create that fails earlier sends nothing (its rows could not be taken back).
"""

import pytest
import subprocess
from pathlib import Path
from typing import Any

from specify_cli.core.mission_creation import MissionCreationResult
from tests._support.ledger_harness import PredeterminedLedger


def _git(repo: Path, *args: str):
    return subprocess.run(["git", *args], cwd=repo, text=True, capture_output=True, check=True)


pytestmark = [pytest.mark.integration, pytest.mark.git_repo]


def _committed_in_own_worktree(log_path: Path) -> bool:
    """True when *log_path* is committed at HEAD of the worktree that holds it.

    A coordination-routed create keeps the status log in the coordination
    worktree and commits it on the coordination branch (#5440), so "committed"
    is read against the log's own worktree, never the primary checkout.
    """
    toplevel = Path(_git(log_path.parent, "rev-parse", "--show-toplevel").stdout.strip())
    relative = log_path.relative_to(toplevel).as_posix()
    shown = subprocess.run(["git", "show", f"HEAD:{relative}"], cwd=toplevel, capture_output=True, check=False)
    return shown.returncode == 0


def _sent_types(ledger: PredeterminedLedger) -> list[str]:
    rows = [row.actual_instance for _what, _mission, request, _key in ledger.writes for row in request.rows]
    return [str(getattr(row.event_type, "value", row.event_type)) for row in rows]


def _assert_status_log_seeded_on_coordination(result: MissionCreationResult) -> None:
    """The disclosed bootstrap skip covers the target scaffold only; the status
    log is already committed on the (never protected) coordination branch."""
    (log_path,) = [path for path in result.created_files if path.name == "status.events.jsonl"]
    assert ".worktrees" in log_path.parts
    assert _committed_in_own_worktree(log_path)
    assert log_path not in result.uncommitted_files
    assert result.feature_dir / "status.events.jsonl" not in result.uncommitted_files
    assert result.feature_dir / "meta.json" in result.uncommitted_files


def test_protected_bootstrap_preserves_disclosed_local_source(tmp_path, predetermined_ledger):
    """Re-pinned (coord-artifact-single-home-01M3V4BE WP06, T032/FR-002a): the default
    (coord) topology now seeds + commits the creation events onto the coordination
    branch UNCONDITIONALLY, even when the TARGET scaffold commit itself is a
    disclosed bootstrap skip on a protected primary branch -- ``status.events.jsonl``
    is never scaffolded at ``feature_dir`` at all for a coord mission (#5440), so it
    can no longer appear in ``uncommitted_files``; it is fully committed on the
    coordination branch instead.
    """
    from specify_cli.core.mission_creation import create_mission_core
    from tests.core.test_mission_create_scaffold_rollback import _init_git_repo, _mission_summary

    _init_git_repo(tmp_path)
    _git(tmp_path, "branch", "-M", "main")
    result = create_mission_core(tmp_path, "bootstrap", allow_worktree_context=True, **{"mission": "software-dev", **_mission_summary("bootstrap")})
    assert result.feature_dir / "status.events.jsonl" not in result.uncommitted_files
    assert not (result.feature_dir / "status.events.jsonl").exists()
    coordination_branch = result.meta["coordination_branch"]
    coord_tree = _git(tmp_path, "ls-tree", "-r", "--name-only", coordination_branch).stdout.splitlines()
    assert f"kitty-specs/{result.mission_slug}/status.events.jsonl" in coord_tree
    assert _sent_types(predetermined_ledger) == ["MissionCreated", "SpecifyStarted"]
    _assert_status_log_seeded_on_coordination(result)


def test_mission_created_is_written_after_the_scaffold_commit(tmp_path, predetermined_ledger, monkeypatch):
    """``MissionCreated`` reaches the write seam only once the create's status log is committed."""
    from specify_cli.core.mission_creation import create_mission_core
    from specify_cli.status import ledger_services
    from tests.core.test_mission_create_scaffold_rollback import _init_git_repo, _mission_summary

    _init_git_repo(tmp_path)
    committed_at_write: list[bool] = []
    stand_in = predetermined_ledger.write_seam

    def _write_seam(root: Path) -> Any:
        logs = list((tmp_path / ".worktrees").rglob("status.events.jsonl"))
        committed_at_write.append(bool(logs) and all(_committed_in_own_worktree(log) for log in logs))
        return stand_in(root)

    monkeypatch.setattr(ledger_services, "_seams", (_write_seam, predetermined_ledger.read_seam))
    create_mission_core(tmp_path, "committed-first", allow_worktree_context=True, **{"mission": "software-dev", **_mission_summary("committed-first")})
    assert _sent_types(predetermined_ledger) == ["MissionCreated", "SpecifyStarted"]
    assert committed_at_write and all(committed_at_write), committed_at_write


def _install_commit_msg_hook(repo: Path, *, refuse_prefix: str, message: str) -> Path:
    """Real hard git failure: a ``commit-msg`` hook on the operator branch.

    It records every commit message it sees on ``operator-work`` and refuses the
    commit whose message starts with ``refuse_prefix`` (the coordination branch's
    commits pass untouched). Returns the record file.
    """
    record = repo / ".git" / "commit-attempts.log"
    hooks = repo / ".git" / "hooks"
    hooks.mkdir(parents=True, exist_ok=True)
    hook = hooks / "commit-msg"
    hook.write_text(
        "#!/bin/sh\n"
        '[ "$(git rev-parse --abbrev-ref HEAD)" = "operator-work" ] || exit 0\n'
        f'head -n 1 "$1" >> "{record}"\n'
        f'case "$(head -n 1 "$1")" in "{refuse_prefix}"*) echo "{message}" >&2; exit 1 ;; esac\n'
        "exit 0\n",
        encoding="utf-8",
    )
    hook.chmod(0o755)
    _git(repo, "config", "core.hooksPath", str(hooks))
    return record


def test_hard_commit_failure_sends_no_mission_created(tmp_path, predetermined_ledger):
    from specify_cli.core.mission_creation import create_mission_core
    from tests.core.test_mission_create_scaffold_rollback import _init_git_repo, _mission_summary

    _init_git_repo(tmp_path)
    _install_commit_msg_hook(tmp_path, refuse_prefix="Add scaffold for", message="injected scaffold commit failure")

    with pytest.raises(RuntimeError, match="injected scaffold commit failure"):
        create_mission_core(tmp_path, "late-refusal", allow_worktree_context=True, **{"mission": "software-dev", **_mission_summary("late-refusal")})
    assert predetermined_ledger.writes == []


def test_head_mismatch_bootstrap_keeps_planning_target_and_disclosure(tmp_path, predetermined_ledger):
    """Re-pinned (coord-artifact-single-home-01M3V4BE WP06, T032/FR-002a): same
    shape as ``test_protected_bootstrap_preserves_disclosed_local_source`` -- the
    target scaffold commit is a disclosed bootstrap skip (HEAD/destination
    mismatch), but the default (coord) topology's creation-events commit onto the
    coordination branch runs unconditionally regardless, so ``status.events.jsonl``
    is never scaffolded at ``feature_dir`` and cannot appear in ``uncommitted_files``.
    """
    from specify_cli.core.mission_creation import create_mission_core
    from tests.core.test_mission_create_scaffold_rollback import _init_git_repo, _mission_summary

    _init_git_repo(tmp_path)
    _git(tmp_path, "branch", "planning-work")
    result = create_mission_core(
        tmp_path, "other-target", target_branch="planning-work", allow_worktree_context=True, **{"mission": "software-dev", **_mission_summary("other-target")}
    )
    assert result.target_branch == "planning-work"
    assert result.current_branch == "operator-work"
    assert result.feature_dir / "status.events.jsonl" not in result.uncommitted_files
    assert not (result.feature_dir / "status.events.jsonl").exists()
    coordination_branch = result.meta["coordination_branch"]
    coord_tree = _git(tmp_path, "ls-tree", "-r", "--name-only", coordination_branch).stdout.splitlines()
    assert f"kitty-specs/{result.mission_slug}/status.events.jsonl" in coord_tree
    assert _sent_types(predetermined_ledger) == ["MissionCreated", "SpecifyStarted"]
    _assert_status_log_seeded_on_coordination(result)
    assert _git(tmp_path, "branch", "--show-current").stdout.strip() == "operator-work"
