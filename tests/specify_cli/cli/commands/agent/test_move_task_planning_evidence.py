"""#7860: ``move-task``'s evidence leg and auto-commit guard for a default Mission's planning lane.

Before a default Mission lands, a planning work package is judged on its own window on the Mission
branch (the coordination branch): ``move-task`` asks the one decision,
:func:`~specify_cli.consolidation.wp_evidence.planning_evidence_window`, as consolidate's claim
does, names the Mission branch in its refusal, and appends the in-flight guidance (FR-007) only for
owned work found on the target branch only. Its deliverables auto-commit never runs in the shared
checkout of the Mission branch, so a sibling work package's dirty files stay untouched (FR-013).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from specify_cli.cli.commands.agent import tasks as tasks_module
from specify_cli.cli.commands.agent import tasks_move_task as move_task_module
from specify_cli.lanes.compute import PLANNING_LANE_ID
from specify_cli.lanes.models import ExecutionLane, LanesManifest
from specify_cli.lanes.persistence import write_lanes_json
from specify_cli.status.models import Lane
from specify_cli.workspace.context import MISSION_BRANCH_CHECKOUT_KIND, REPO_ROOT_KIND, ResolvedWorkspace
from tests._support.git_cli import git_out

pytestmark = [pytest.mark.git_repo]

_SLUG = "fx-01M8A725"
_MISSION_BRANCH = f"kitty/mission-{_SLUG}"
_PIN = "plan0000"
_OWNED = f"kitty-specs/{_SLUG}/research/notes.md"


def _manifest(pin: str = _PIN) -> LanesManifest:
    return LanesManifest(
        version=1,
        mission_slug=_SLUG,
        mission_id=None,
        mission_branch=_MISSION_BRANCH,
        target_branch="main",
        lanes=[ExecutionLane(PLANNING_LANE_ID, ("WP02",), (_OWNED,), (), (), 0)],
        computed_at="2026-11-26T00:00:00+00:00",
        computed_from="test",
        planning_artifact_wps=["WP02"],
        planning_commit_sha=pin,
    )


def _state(repo: Path = Path(), *, target_lane: Lane = Lane.FOR_REVIEW, json_output: bool = True) -> move_task_module._MoveTaskState:
    return move_task_module._MoveTaskState(
        task_id="WP02",
        to=target_lane.value,
        mission=_SLUG,
        agent="claude",
        assignee=None,
        shell_pid=None,
        note=None,
        review_feedback_file=None,
        approval_ref=None,
        reviewer=None,
        self_review_fallback=False,
        intended_reviewer=None,
        reviewer_failure_reason=None,
        done_override_reason=None,
        force=False,
        tracker_ref=None,
        skip_review_artifact_check=False,
        auto_commit=None,
        json_output=json_output,
        target_lane=target_lane,
        feature_dir=repo / "kitty-specs" / _SLUG,
        old_lane=Lane.IN_PROGRESS,
        mission_slug=_SLUG,
        main_repo_root=repo,
    )


# ---------------------------------------------------------------- unit: the evidence leg


# ---------------------------------------------------------------- real git


def _git(repo: Path, *args: str) -> str:
    return git_out(repo, *args).strip()


def _event(n: int, from_lane: str, to_lane: str) -> dict[str, Any]:
    return {
        "actor": "claude:sonnet:implementer",
        "at": f"2026-11-26T00:00:{n:02d}+00:00",
        "event_id": f"01M8A7{n:020d}",
        "evidence": None,
        "execution_mode": "direct_repo",
        "mission_slug": _SLUG,
        "force": False,
        "from_lane": from_lane,
        "reason": None,
        "review_ref": None,
        "to_lane": to_lane,
        "wp_id": "WP02",
    }


def _default_mission(tmp_path: Path) -> tuple[Path, str]:
    """A default Mission on its Mission branch (held by the repository root checkout), WP02 claimed in its own commit."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "t@example.com")
    _git(repo, "config", "user.name", "Test")
    _git(repo, "config", "commit.gpgsign", "false")
    (repo / "README.md").write_text("x\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "init")
    pin = _git(repo, "rev-parse", "HEAD")
    _git(repo, "switch", "-qc", _MISSION_BRANCH)
    feature_dir = repo / "kitty-specs" / _SLUG
    feature_dir.mkdir(parents=True)
    meta = {
        "mission_slug": _SLUG,
        "mission_id": "01M8A725AAAAAAAAAAAAAAAAAA",
        "target_branch": "main",
        "topology": "lanes_with_coord",
        "topology_source": "default",
        "mission_branch": _MISSION_BRANCH,
        "coordination_branch": _MISSION_BRANCH,
    }
    (feature_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    write_lanes_json(feature_dir, _manifest(pin))
    (feature_dir / "research").mkdir()
    (feature_dir / "research" / "notes.md").write_text("planning-time draft\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "planning")
    events = [_event(1, "planned", "claimed"), _event(2, "claimed", "in_progress")]
    (feature_dir / "status.events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "chore: claim WP02")
    return repo, _git(repo, "rev-parse", "HEAD")


# ---------------------------------------------------------------- T025: the auto-commit guard


def _workspace(path: Path, kind: str, branch: str) -> ResolvedWorkspace:
    return ResolvedWorkspace(
        mission_slug=_SLUG,
        wp_id="WP02",
        execution_mode="planning_artifact",
        mode_source="frontmatter",
        resolution_kind=kind,
        workspace_name=f"{_SLUG}-{PLANNING_LANE_ID}",
        worktree_path=path,
        branch_name=branch,
        lane_id=PLANNING_LANE_ID,
        lane_wp_ids=["WP02", "WP03"],
    )


@pytest.mark.integration
@pytest.mark.parametrize("kind", [MISSION_BRANCH_CHECKOUT_KIND, REPO_ROOT_KIND])
def test_the_shared_checkout_is_never_swept_into_a_deliverables_commit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str) -> None:
    repo, _claim = _default_mission(tmp_path)
    sibling_modified = repo / "kitty-specs" / _SLUG / "research" / "notes.md"
    sibling_untracked = repo / "kitty-specs" / _SLUG / "research" / "WP03-draft.md"
    sibling_modified.write_text("WP03 half-done edit\n", encoding="utf-8")
    sibling_untracked.write_text("WP03 untracked draft\n", encoding="utf-8")
    head_before = _git(repo, "rev-parse", "HEAD")
    monkeypatch.setattr(tasks_module, "resolve_workspace_for_wp", lambda *_args: _workspace(repo, kind, _MISSION_BRANCH))

    move_task_module._mt_commit_lane_deliverables(_state(repo, json_output=False))

    assert _git(repo, "rev-parse", "HEAD") == head_before, "no deliverables commit in a shared checkout"
    assert sibling_modified.read_text(encoding="utf-8") == "WP03 half-done edit\n"
    assert sibling_untracked.read_text(encoding="utf-8") == "WP03 untracked draft\n"
    porcelain = _git(repo, "status", "--porcelain", "--untracked-files=all")
    assert f"M kitty-specs/{_SLUG}/research/notes.md" in porcelain
    assert f"?? kitty-specs/{_SLUG}/research/WP03-draft.md" in porcelain


@pytest.mark.unit
def test_the_auto_commit_note_names_the_mission_branch_checkout(tmp_path: Path) -> None:
    phrase = move_task_module._mt_shared_checkout_phrase(_workspace(tmp_path, MISSION_BRANCH_CHECKOUT_KIND, _MISSION_BRANCH))

    assert phrase == f"the checkout of the Mission branch {_MISSION_BRANCH} ({tmp_path}), which other work packages share"
    assert move_task_module._mt_shared_checkout_phrase(_workspace(tmp_path, REPO_ROOT_KIND, "main")) == "the repository root checkout"
