"""Unit coverage for the owned-file evidence primitives that stay in ``consolidation/wp_evidence.py``.

What counts as evidence (Mission bookkeeping never does), where ownership is read from, and the
attestation constants. The interim accept/consolidate verdicts these tests once pinned are deleted
(Operator ruling, 28 Dec 2026); the guard's work-window verdict is ``test_owned_change_verdict.py``.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from tests._support.standing import served_row
from specify_cli.consolidation import wp_evidence as ev
from specify_cli.lanes.models import ExecutionLane, LanesManifest
from tests._support.status_seed import replace_status_rows

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

_SLUG = "fx"
_LANE_BRANCH = "kitty/mission-fx-lane-a"


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.name", "QA")
    _git(repo, "config", "user.email", "qa@example.invalid")
    _git(repo, "config", "commit.gpgsign", "false")
    (repo / "seed.txt").write_text("seed\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "seed")
    return repo


def _commit(repo: Path, relpath: str, text: str = "x\n", message: str = "change") -> str:
    target = repo / relpath
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", message)
    return _git(repo, "rev-parse", "HEAD")


def _feature_dir(repo: Path, owned: dict[str, str]) -> Path:
    fd = repo / "kitty-specs" / _SLUG
    (fd / "tasks").mkdir(parents=True, exist_ok=True)
    for wp, glob in owned.items():
        (fd / "tasks" / f"{wp}-x.md").write_text(
            f"---\nwork_package_id: {wp}\ntitle: {wp}\ndependencies: []\nowned_files:\n  - {glob}\nsubtasks:\n  - T1\n---\n# {wp}\n",
            encoding="utf-8",
        )
    return fd


def _lane(lane_id: str, wp_ids: list[str]) -> ExecutionLane:
    return ExecutionLane(lane_id=lane_id, wp_ids=wp_ids, write_scope=[], predicted_surfaces=[], depends_on_lanes=[], parallel_group=0)


def _manifest(lanes: list[ExecutionLane], planning_commit: str | None) -> LanesManifest:
    return LanesManifest(
        version=1,
        mission_slug=_SLUG,
        mission_id=None,
        mission_branch="kitty/mission-fx",
        target_branch="main",
        lanes=lanes,
        computed_at="now",
        computed_from="test",
        planning_commit_sha=planning_commit,
    )


def _event(event_id: str, wp: str, from_lane: str, to_lane: str, actor: str, *, minute: int, metadata: dict[str, object] | None = None) -> dict[str, object]:
    event: dict[str, object] = {
        "event_id": event_id,
        "at": f"2026-02-08T12:{minute:02d}:00+00:00",
        "wp_id": wp,
        "from_lane": from_lane,
        "to_lane": to_lane,
        "actor": actor,
        "evidence": None,
        "execution_mode": "worktree",
        "feature_slug": _SLUG,
        "force": False,
        "reason": None,
        "review_ref": None,
    }
    if metadata is not None:
        event["policy_metadata"] = metadata
    return event


def _independent_review(fd: Path, wp: str, *, implementer: str = "alice", reviewer: str = "bob", seq: int = 0) -> list[dict[str, object]]:
    return [
        _event(f"01AAAAAAAAAAAAAAAAAAAAA{seq:03d}", wp, "planned", "in_progress", implementer, minute=seq),
        _event(f"01BBBBBBBBBBBBBBBBBBBBB{seq:03d}", wp, "in_progress", "for_review", implementer, minute=seq + 1),
        _event(f"01CCCCCCCCCCCCCCCCCCCCC{seq:03d}", wp, "for_review", "in_review", reviewer, minute=seq + 2),
        _event(f"01DDDDDDDDDDDDDDDDDDDDD{seq:03d}", wp, "in_review", "approved", reviewer, minute=seq + 3),
    ]


def _write_events(fd: Path, events: list[dict[str, object]]) -> None:
    replace_status_rows(fd, events)


def _evaluate(
    repo: Path,
    fd: Path,
    manifest: LanesManifest,
    approved: dict[str, str],
    *,
    events: list[object] | None = None,
    single_branch: bool = False,
    landed_commit: str | None = None,
) -> ev.EvidenceReport:
    work_packages = {wp: served_row(lane) for wp, lane in approved.items()}
    return ev.evaluate_evidence(repo, fd, manifest, work_packages, (), events=lambda: events or [], is_single_branch=single_branch, landed_commit=landed_commit)


# --------------------------------------------------------------------------- pure helpers


def test_owned_pattern_helpers_normalize_and_match() -> None:
    assert ev.owned_patterns(["./src/m1/**", "  ", "a\\b/*"]) == ("src/m1/**", "a/b/*")
    assert ev.matches_owned("src/m1/deep/x.py", ("src/m1/**",))
    assert ev.matches_owned("./src/m1/x.py", ("src/m1/**",))
    assert ev.matches_owned("tools/check.sh", ("tools/check.sh",))
    assert not ev.matches_owned("src/m2/x.py", ("src/m1/**",))
    assert not ev.has_owned_change(["src/m1/x.py"], ())


def test_bookkeeping_paths_are_not_evidence() -> None:
    for path in (f"kitty-specs/{_SLUG}/status.events.jsonl", f"kitty-specs/{_SLUG}/issue-matrix.json", f"kitty-specs/{_SLUG}/meta.json", ".kittify/config.yaml"):
        assert not ev._is_evidence_path(path, _SLUG), path
    assert ev._is_evidence_path(f"kitty-specs/{_SLUG}/research/notes.md", _SLUG)
    assert ev._is_evidence_path("src/m1/x.py", _SLUG)


_TOOL_WRITTEN = (
    "tasks/WP01-m1.md",
    "tasks/WP01-m1/review-cycle-1.md",
    "tasks/WP01-m1/review-feedback-1.md",
    "tasks/WP01-m1/baseline-tests.json",
    "lanes.json",
    "acceptance-matrix.json",
    "analysis-report.md",
    "decisions/index.json",
    "decisions/DM-01J0000000000000000000000A.md",
    "decisions.events.jsonl",
    "traces/friction.md",
)
_AUTHOR_WRITTEN = (
    "spec.md",
    "plan.md",
    "tasks.md",
    "research.md",
    "data-model.md",
    "quickstart.md",
    "contracts/api.yaml",
    "checklists/requirements.md",
    "research/notes.md",
)


@pytest.mark.parametrize("relpath", _TOOL_WRITTEN)
def test_tool_written_mission_files_are_not_evidence(relpath: str) -> None:
    """#6715 squad fold, operator ruling R2: the Mission's own tool-written planning/lifecycle files never count."""
    assert not ev._is_evidence_path(f"kitty-specs/{_SLUG}/{relpath}", _SLUG)


@pytest.mark.parametrize("relpath", _AUTHOR_WRITTEN)
def test_author_written_mission_files_are_evidence(relpath: str) -> None:
    assert ev._is_evidence_path(f"kitty-specs/{_SLUG}/{relpath}", _SLUG)


@pytest.mark.parametrize("relpath", _TOOL_WRITTEN)
def test_another_missions_tool_written_files_are_not_this_missions_bookkeeping(relpath: str) -> None:
    assert ev._is_evidence_path(f"kitty-specs/other-mission/{relpath}", _SLUG)


def test_work_package_ownership_is_read_from_the_primary_partition(tmp_path: Path) -> None:
    """#2118: under coordination topology the coord-aware mission dir holds no ``tasks/``; ownership comes from the primary dir."""
    repo = _repo(tmp_path)
    fd = _feature_dir(repo, {"WP01": "src/m1/**"})
    coord_dir = repo / ".worktrees" / "fx-coord" / "kitty-specs" / _SLUG
    coord_dir.mkdir(parents=True)
    (coord_dir / "status.events.jsonl").write_text("", encoding="utf-8")

    assert ev._wp_task_dir(repo, _SLUG, coord_dir) == fd
    assert ev.read_wp_ownership(repo, _SLUG, coord_dir, ["WP01"])[0] == {"WP01": ("src/m1/**",)}


def test_ownership_is_never_read_from_a_coordination_copy(tmp_path: Path) -> None:
    """Fail closed: with no ``tasks/`` on the primary partition, a stale coordination copy is not read."""
    repo = _repo(tmp_path)
    coord_dir = repo / ".worktrees" / "fx-coord" / "kitty-specs" / _SLUG
    (coord_dir / "tasks").mkdir(parents=True)
    (coord_dir / "tasks" / "WP01-x.md").write_text(
        "---\nwork_package_id: WP01\ntitle: WP01\ndependencies: []\nowned_files:\n  - src/**\nsubtasks:\n  - T1\n---\n# WP01\n",
        encoding="utf-8",
    )

    assert ev._wp_task_dir(repo, _SLUG, coord_dir) == repo / "kitty-specs" / _SLUG
    assert ev.read_wp_ownership(repo, _SLUG, coord_dir, ["WP01"])[0] == {}


def test_constants_for_the_attestation_writers() -> None:
    assert ev.NO_IMPLEMENTATION == "no_implementation"
    assert ev.is_no_implementation_attestation({"attestation": "no_implementation"})
    assert not ev.is_no_implementation_attestation({"attestation": "approved_reviewed"}) and not ev.is_no_implementation_attestation(None)


# --------------------------------------------------------------------------- lanes / coord verdicts


def _lane_fixture(tmp_path: Path) -> tuple[Path, Path, str]:
    """A repo with a planning commit on main and a lane branch cut from it."""
    repo = _repo(tmp_path)
    fd = _feature_dir(repo, {"WP01": "src/m1/**"})
    planning = _commit(repo, f"kitty-specs/{_SLUG}/plan.md", "# plan\n", "planning")
    _git(repo, "branch", _LANE_BRANCH)
    return repo, fd, planning


# --------------------------------------------------------------------------- attestation scope (#6715 cycle 2)
#
# Operator ruling 2026-10-27: an attestation counts only while the work package has stayed in
# {approved, done} since it was recorded. A later non-migration move outside that set voids it.


def _attest(event_id: str, wp: str, lane: str, *, minute: int, actor: str = "operator") -> dict[str, object]:
    event = _event(event_id, wp, lane, lane, actor, minute=minute, metadata={"attestation": ev.NO_IMPLEMENTATION})
    event["force"] = True
    return event


# ------------------------------------------------------- the landed window for a pruned tip (#6780)


_LANE_B = "kitty/mission-fx-lane-b"


# --------------------------------------------------------------------------- single_branch keeps its voice


# ------------------------------------------- a lane window that was never created (#7120)
