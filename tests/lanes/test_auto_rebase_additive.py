"""Integration tests for the stale-lane auto-rebase orchestrator.

Covers WP08 / T044 (happy path — two-lane additive merge) and T045 (negative
path — semantic conflict).

The orchestrator operates inside a git worktree and shells out to ``git``;
these tests construct a minimal real git repository in ``tmp_path``.
"""

from __future__ import annotations

from collections.abc import Callable

import json
import subprocess
import tomllib
from pathlib import Path

import pytest

from specify_cli.lanes import auto_rebase
from specify_cli.lanes.auto_rebase import AutoRebaseReport, attempt_auto_rebase
from specify_cli.lanes.models import ExecutionLane

pytestmark = pytest.mark.git_repo
REPO_ROOT = Path(__file__).resolve().parents[2]


def _run(cmd: list[str], cwd: Path, *, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, check=check)


def _init_repo(tmp_path: Path) -> Path:
    """Create a minimal git repo with main + mission branches and one shared file."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _run(["git", "init", "-b", "main", str(repo)], tmp_path)
    _run(["git", "config", "user.email", "test@spec-kitty"], repo)
    _run(["git", "config", "user.name", "test"], repo)
    # Seed with a pyproject.toml.
    seed = '[project]\nname = "demo"\ndependencies = [\n  "alpha",\n  "bravo",\n]\n'
    (repo / "pyproject.toml").write_text(seed)
    _run(["git", "add", "pyproject.toml"], repo)
    _run(["git", "commit", "-m", "seed"], repo)
    return repo


def _make_lane() -> ExecutionLane:
    return ExecutionLane(
        lane_id="lane-a",
        wp_ids=("WP01",),
        write_scope=("pyproject.toml",),
        predicted_surfaces=(),
        depends_on_lanes=(),
        parallel_group=0,
    )


def _make_lane_worktree(repo: Path, mission_slug: str, lane_id: str, branch: str) -> Path:
    """Create a lane worktree following the spec-kitty path convention."""
    worktree = repo / ".worktrees" / f"{mission_slug}-{lane_id}"
    worktree.parent.mkdir(parents=True, exist_ok=True)
    _run(["git", "worktree", "add", "-b", branch, str(worktree), "main"], repo)
    return worktree


def _write_pyproject(path: Path, deps: list[str]) -> None:
    body = '[project]\nname = "demo"\ndependencies = [\n'
    for d in deps:
        body += f'  "{d}",\n'
    body += "]\n"
    path.write_text(body)


def _status_event(
    event_id: str,
    *,
    at: str,
    mission_slug: str,
    wp_id: str,
    from_lane: str,
    to_lane: str,
) -> dict[str, object]:
    return {
        "actor": "tester",
        "at": at,
        "event_id": event_id,
        "execution_mode": "worktree",
        "force": False,
        "from_lane": from_lane,
        "mission_slug": mission_slug,
        "reason": None,
        "review_ref": None,
        "to_lane": to_lane,
        "wp_id": wp_id,
    }


def _second_wp_event(event_id: str, mission_slug: str, wp_id: str) -> dict[str, object]:
    return _status_event(event_id, at="2026-06-15T04:01:00Z", mission_slug=mission_slug, wp_id=wp_id, from_lane="genesis", to_lane="planned")


def _write_status_events(path: Path, events: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "".join(json.dumps(event, sort_keys=True) + "\n" for event in events),
        encoding="utf-8",
    )


class TestAutoRebaseAdditive:
    """T044 — Happy path: two lanes add distinct deps; auto-resolve."""

    def test_two_lane_additive_pyproject_merge(self, tmp_path: Path) -> None:
        repo = _init_repo(tmp_path)
        mission_slug = "008-demo"
        mission_branch = f"kitty/mission-{mission_slug}"

        # Create the mission branch at main's tip.
        _run(["git", "branch", mission_branch, "main"], repo)

        # Lane A's branch — simulated past-merge state via the mission branch:
        # we directly add a dep on the mission branch.
        _run(["git", "checkout", mission_branch], repo)
        _write_pyproject(repo / "pyproject.toml", ["alpha", "bravo", "charlie"])
        _run(["git", "add", "pyproject.toml"], repo)
        _run(["git", "commit", "-m", "mission: add charlie"], repo)
        _run(["git", "checkout", "main"], repo)

        # Lane B's branch with a different additive change.
        branch_b = f"kitty/mission-{mission_slug}-lane-a"
        worktree_b = _make_lane_worktree(repo, mission_slug, "lane-a", branch_b)
        _write_pyproject(worktree_b / "pyproject.toml", ["alpha", "bravo", "delta"])
        _run(["git", "add", "pyproject.toml"], worktree_b)
        _run(["git", "config", "user.email", "test@spec-kitty"], worktree_b)
        _run(["git", "config", "user.name", "test"], worktree_b)
        _run(["git", "commit", "-m", "lane: add delta"], worktree_b)

        # Now Lane B is stale — its pyproject.toml conflicts with mission's.
        lane = _make_lane()
        report = attempt_auto_rebase(
            lane=lane,
            branch=branch_b,
            mission_branch=mission_branch,
            repo_root=repo,
            worktree_path=worktree_b,
        )

        assert isinstance(report, AutoRebaseReport)
        assert report.attempted is True
        assert report.succeeded is True, f"halt_reason={report.halt_reason}"
        assert report.halt_reason is None

        # Verify both deps survived.
        merged = (worktree_b / "pyproject.toml").read_text()
        data = tomllib.loads(merged)
        deps = data["project"]["dependencies"]
        # All four deps (alpha, bravo, charlie, delta) should be present.
        names = [d.split(">=")[0].split("==")[0].strip() for d in deps]
        for expected in ("alpha", "bravo", "charlie", "delta"):
            assert expected in names, f"expected {expected} in {names}"

        # Verify a merge commit landed with the expected message format.
        log = _run(["git", "log", "-1", "--pretty=%s"], worktree_b, check=False)
        assert log.returncode == 0
        assert "auto-rebase(lane=lane-a)" in log.stdout
        assert "R-PYPROJECT-DEPS-UNION" in log.stdout

    def test_managed_planning_artifacts_are_resolved_deterministically(
        self,
        tmp_path: Path,
    ) -> None:
        repo = _init_repo(tmp_path)
        mission_slug = "1968-managed-artifacts"
        mission_branch = f"kitty/mission-{mission_slug}"
        mission_dir = Path("kitty-specs") / mission_slug
        status_events_rel = mission_dir / "status.events.jsonl"
        status_json_rel = mission_dir / "status.json"
        task_rel = mission_dir / "tasks" / "WP08-renderer-unit-tests.md"
        lanes_rel = mission_dir / "lanes.json"

        mission_event = _status_event(
            "01AAA000000000000000000001",
            at="2026-06-15T04:00:00Z",
            mission_slug=mission_slug,
            wp_id="WP01",
            from_lane="genesis",
            to_lane="planned",
        )
        lane_event = _status_event(
            "01BBB000000000000000000002",
            at="2026-06-15T04:01:00Z",
            mission_slug=mission_slug,
            wp_id="WP08",
            from_lane="planned",
            to_lane="in_progress",
        )

        _run(["git", "branch", mission_branch, "main"], repo)
        _run(["git", "checkout", mission_branch], repo)
        _write_status_events(repo / status_events_rel, [mission_event])
        (repo / status_json_rel).write_text('{"stale": "mission"}\n', encoding="utf-8")
        (repo / task_rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / task_rel).write_text("# WP08\ncoordination copy\n", encoding="utf-8")
        (repo / lanes_rel).write_text('{"coordination": true}\n', encoding="utf-8")
        _run(["git", "add", str(mission_dir)], repo)
        _run(["git", "commit", "-m", "mission: managed artifacts"], repo)
        _run(["git", "checkout", "main"], repo)

        branch_b = f"kitty/mission-{mission_slug}-lane-a"
        worktree_b = _make_lane_worktree(repo, mission_slug, "lane-a", branch_b)
        _run(["git", "config", "user.email", "test@spec-kitty"], worktree_b)
        _run(["git", "config", "user.name", "test"], worktree_b)
        _write_status_events(worktree_b / status_events_rel, [lane_event])
        (worktree_b / status_json_rel).write_text('{"stale": "lane"}\n', encoding="utf-8")
        (worktree_b / task_rel).parent.mkdir(parents=True, exist_ok=True)
        (worktree_b / task_rel).write_text("# WP08\nlane copy\n", encoding="utf-8")
        (worktree_b / lanes_rel).write_text('{"coordination": false}\n', encoding="utf-8")
        _run(["git", "add", str(mission_dir)], worktree_b)
        _run(["git", "commit", "-m", "lane: managed artifacts"], worktree_b)

        lane = _make_lane()
        report = attempt_auto_rebase(
            lane=lane,
            branch=branch_b,
            mission_branch=mission_branch,
            repo_root=repo,
            worktree_path=worktree_b,
        )

        assert report.succeeded is True, report.halt_reason
        events = [json.loads(line) for line in (worktree_b / status_events_rel).read_text(encoding="utf-8").splitlines()]
        assert [event["event_id"] for event in events] == ["01AAA000000000000000000001"], "a stored log takes the incoming side; the two are never united"
        status = json.loads((worktree_b / status_json_rel).read_text(encoding="utf-8"))
        assert status == {"stale": "mission"}, "a stored snapshot takes the incoming side; it is never folded again"
        assert (worktree_b / task_rel).read_text(encoding="utf-8") == "# WP08\ncoordination copy\n"
        assert json.loads((worktree_b / lanes_rel).read_text(encoding="utf-8")) == {"coordination": True}

        rule_ids = {classification.resolution.rule_id for classification in report.classifications if hasattr(classification.resolution, "rule_id")}
        assert "R-STORED-STATUS-KEEP-TARGET-SIDE" in rule_ids
        assert "R-COORDINATION-ARTIFACT-THEIRS" in rule_ids

    @pytest.mark.parametrize("deleting_side", ["lane", "mission"])
    def test_a_deleted_against_changed_stored_log_ends_as_the_mission_branch_has_it(self, tmp_path: Path, deleting_side: str) -> None:
        """A stored log one side deleted and the other changed ends as the merged Mission branch has it: changed, or gone."""
        repo = _init_repo(tmp_path)
        mission_slug = "1968-modify-delete"
        mission_branch = f"kitty/mission-{mission_slug}"
        status_events_rel = Path("kitty-specs") / mission_slug / "status.events.jsonl"
        base_event = _second_wp_event("01AAA000000000000000000001", mission_slug, "WP01")
        more = [base_event, _second_wp_event("01BBB000000000000000000002", mission_slug, "WP02")]
        _write_status_events(repo / status_events_rel, [base_event])
        _run(["git", "add", str(status_events_rel)], repo)
        _run(["git", "commit", "-m", "seed status events"], repo)
        _run(["git", "branch", mission_branch, "main"], repo)

        def change(checkout: Path, side: str) -> None:
            if side == deleting_side:
                (checkout / status_events_rel).unlink()
            else:
                _write_status_events(checkout / status_events_rel, more)
            _run(["git", "add", str(status_events_rel)], checkout)
            _run(["git", "commit", "-m", f"{side}: status events"], checkout)

        _run(["git", "checkout", mission_branch], repo)
        change(repo, "mission")
        _run(["git", "checkout", "main"], repo)
        branch_b = f"kitty/mission-{mission_slug}-lane-a"
        worktree_b = _lane_with_commit(repo, mission_slug, branch_b)
        change(worktree_b, "lane")

        report = attempt_auto_rebase(lane=_make_lane(), branch=branch_b, mission_branch=mission_branch, repo_root=repo, worktree_path=worktree_b)

        assert report.succeeded is True, report.halt_reason
        assert [getattr(item.resolution, "rule_id", None) for item in report.classifications] == ["R-STORED-STATUS-KEEP-TARGET-SIDE"]
        assert _run(["git", "diff", "--name-only", mission_branch, "HEAD"], worktree_b).stdout == ""
        assert (worktree_b / status_events_rel).exists() is (deleting_side == "lane")
        assert _run(["git", "status", "--porcelain"], worktree_b).stdout == ""

    def test_sparse_stored_status_conflict_takes_the_incoming_side(
        self,
        tmp_path: Path,
    ) -> None:
        repo = _init_repo(tmp_path)
        mission_slug = "1968-sparse-status"
        mission_branch = f"kitty/mission-{mission_slug}"
        branch_b = f"kitty/mission-{mission_slug}-lane-a"
        mission_dir = Path("kitty-specs") / mission_slug
        status_events_rel = mission_dir / "status.events.jsonl"
        status_json_rel = mission_dir / "status.json"
        base_event = _status_event(
            "01AAA000000000000000000001",
            at="2026-06-15T04:00:00Z",
            mission_slug=mission_slug,
            wp_id="WP01",
            from_lane="genesis",
            to_lane="planned",
        )
        mission_event = _status_event(
            "01BBB000000000000000000002",
            at="2026-06-15T04:01:00Z",
            mission_slug=mission_slug,
            wp_id="WP02",
            from_lane="genesis",
            to_lane="planned",
        )
        lane_event = _status_event(
            "01CCC000000000000000000003",
            at="2026-06-15T04:02:00Z",
            mission_slug=mission_slug,
            wp_id="WP03",
            from_lane="genesis",
            to_lane="planned",
        )

        _write_status_events(repo / status_events_rel, [base_event])
        (repo / status_json_rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / status_json_rel).write_text('{"event_count": 1}\n', encoding="utf-8")
        _run(["git", "add", str(mission_dir)], repo)
        _run(["git", "commit", "-m", "seed sparse status artifacts"], repo)

        _run(["git", "branch", mission_branch, "main"], repo)
        _run(["git", "checkout", mission_branch], repo)
        _write_status_events(repo / status_events_rel, [base_event, mission_event])
        (repo / status_json_rel).write_text('{"event_count": 2, "side": "mission"}\n', encoding="utf-8")
        _run(["git", "add", str(mission_dir)], repo)
        _run(["git", "commit", "-m", "mission: status artifacts"], repo)

        _run(["git", "checkout", "-b", branch_b, "main"], repo)
        _write_status_events(repo / status_events_rel, [base_event, lane_event])
        (repo / status_json_rel).write_text('{"event_count": 2, "side": "lane"}\n', encoding="utf-8")
        _run(["git", "add", str(mission_dir)], repo)
        _run(["git", "commit", "-m", "lane: status artifacts"], repo)
        _run(["git", "checkout", "main"], repo)

        worktree_b = repo / ".worktrees" / f"{mission_slug}-lane-a"
        worktree_b.parent.mkdir(parents=True, exist_ok=True)
        _run(["git", "worktree", "add", str(worktree_b), branch_b], repo)
        _run(["git", "config", "user.email", "test@spec-kitty"], worktree_b)
        _run(["git", "config", "user.name", "test"], worktree_b)
        _run(["git", "sparse-checkout", "init", "--no-cone"], worktree_b)
        _run(
            [
                "git",
                "sparse-checkout",
                "set",
                "--no-cone",
                "/*",
                f"!{status_events_rel.as_posix()}",
                f"!{status_json_rel.as_posix()}",
            ],
            worktree_b,
        )
        assert not (worktree_b / status_events_rel).exists()
        assert not (worktree_b / status_json_rel).exists()

        report = attempt_auto_rebase(
            lane=_make_lane(),
            branch=branch_b,
            mission_branch=mission_branch,
            repo_root=repo,
            worktree_path=worktree_b,
        )

        assert report.succeeded is True, report.halt_reason
        committed_status = json.loads(_run(["git", "show", f"HEAD:{status_json_rel.as_posix()}"], worktree_b).stdout)
        committed_events = [
            json.loads(line)
            for line in _run(
                ["git", "show", f"HEAD:{status_events_rel.as_posix()}"],
                worktree_b,
            ).stdout.splitlines()
        ]
        assert [event["event_id"] for event in committed_events] == ["01AAA000000000000000000001", "01BBB000000000000000000002"]
        assert committed_status == {"event_count": 2, "side": "mission"}, "a stored snapshot is never folded again"
        assert not (worktree_b / status_events_rel).exists()
        assert not (worktree_b / status_json_rel).exists()

    def test_status_events_conflict_leaves_the_unconflicted_status_json_alone(
        self,
        tmp_path: Path,
    ) -> None:
        repo = _init_repo(tmp_path)
        mission_slug = "1968-event-only"
        mission_branch = f"kitty/mission-{mission_slug}"
        branch_b = f"kitty/mission-{mission_slug}-lane-a"
        mission_dir = Path("kitty-specs") / mission_slug
        status_events_rel = mission_dir / "status.events.jsonl"
        status_json_rel = mission_dir / "status.json"
        base_event = _status_event(
            "01AAA000000000000000000001",
            at="2026-06-15T04:00:00Z",
            mission_slug=mission_slug,
            wp_id="WP01",
            from_lane="genesis",
            to_lane="planned",
        )
        mission_event = _status_event(
            "01BBB000000000000000000002",
            at="2026-06-15T04:01:00Z",
            mission_slug=mission_slug,
            wp_id="WP02",
            from_lane="genesis",
            to_lane="planned",
        )
        lane_event = _status_event(
            "01CCC000000000000000000003",
            at="2026-06-15T04:02:00Z",
            mission_slug=mission_slug,
            wp_id="WP03",
            from_lane="genesis",
            to_lane="planned",
        )

        _write_status_events(repo / status_events_rel, [base_event])
        (repo / status_json_rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / status_json_rel).write_text('{"event_count": 1}\n', encoding="utf-8")
        _run(["git", "add", str(mission_dir)], repo)
        _run(["git", "commit", "-m", "seed status artifacts"], repo)

        _run(["git", "branch", mission_branch, "main"], repo)
        _run(["git", "checkout", mission_branch], repo)
        _write_status_events(repo / status_events_rel, [base_event, mission_event])
        _run(["git", "add", str(status_events_rel)], repo)
        _run(["git", "commit", "-m", "mission: append event"], repo)

        _run(["git", "checkout", "-b", branch_b, "main"], repo)
        _write_status_events(repo / status_events_rel, [base_event, lane_event])
        _run(["git", "add", str(status_events_rel)], repo)
        _run(["git", "commit", "-m", "lane: append event"], repo)
        _run(["git", "checkout", "main"], repo)

        worktree_b = repo / ".worktrees" / f"{mission_slug}-lane-a"
        worktree_b.parent.mkdir(parents=True, exist_ok=True)
        _run(["git", "worktree", "add", str(worktree_b), branch_b], repo)
        _run(["git", "config", "user.email", "test@spec-kitty"], worktree_b)
        _run(["git", "config", "user.name", "test"], worktree_b)
        _run(["git", "sparse-checkout", "init", "--no-cone"], worktree_b)
        _run(
            [
                "git",
                "sparse-checkout",
                "set",
                "--no-cone",
                "/*",
                f"!{status_events_rel.as_posix()}",
                f"!{status_json_rel.as_posix()}",
            ],
            worktree_b,
        )
        assert not (worktree_b / status_events_rel).exists()
        assert not (worktree_b / status_json_rel).exists()

        report = attempt_auto_rebase(
            lane=_make_lane(),
            branch=branch_b,
            mission_branch=mission_branch,
            repo_root=repo,
            worktree_path=worktree_b,
        )

        assert report.succeeded is True, report.halt_reason
        rule_ids = [getattr(classification.resolution, "rule_id", None) for classification in report.classifications]
        assert rule_ids == ["R-STORED-STATUS-KEEP-TARGET-SIDE"]
        subject = _run(["git", "log", "-1", "--pretty=%s"], worktree_b).stdout.strip()
        assert subject.startswith("auto-rebase(lane=lane-a): 1 conflicts resolved")
        committed_status = json.loads(_run(["git", "show", f"HEAD:{status_json_rel.as_posix()}"], worktree_b).stdout)
        assert committed_status == {"event_count": 1}, "a stored snapshot is never folded again"
        assert not (worktree_b / status_events_rel).exists()
        assert not (worktree_b / status_json_rel).exists()

    def test_failed_sparse_auto_rebase_reapplies_sparse_checkout(
        self,
        tmp_path: Path,
    ) -> None:
        repo = _init_repo(tmp_path)
        mission_slug = "1968-sparse-failure"
        mission_branch = f"kitty/mission-{mission_slug}"
        branch_b = f"kitty/mission-{mission_slug}-lane-a"
        mission_dir = Path("kitty-specs") / mission_slug
        status_events_rel = mission_dir / "status.events.jsonl"
        status_json_rel = mission_dir / "status.json"
        base_event = _status_event(
            "01AAA000000000000000000001",
            at="2026-06-15T04:00:00Z",
            mission_slug=mission_slug,
            wp_id="WP01",
            from_lane="genesis",
            to_lane="planned",
        )

        _write_status_events(repo / status_events_rel, [base_event])
        (repo / status_json_rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / status_json_rel).write_text('{"event_count": 1}\n', encoding="utf-8")
        _run(["git", "add", str(mission_dir)], repo)
        _run(["git", "commit", "-m", "seed failure status artifacts"], repo)

        _run(["git", "branch", mission_branch, "main"], repo)
        _run(["git", "checkout", mission_branch], repo)
        _write_status_events(repo / status_events_rel, [base_event, _second_wp_event("01BBB000000000000000000002", mission_slug, "WP02")])
        (repo / "src").mkdir(exist_ok=True)
        (repo / "src" / "flags.py").write_text("ENABLED = False\n", encoding="utf-8")
        (repo / status_json_rel).write_text('{"event_count": 2, "side": "mission"}\n', encoding="utf-8")
        _run(["git", "add", str(mission_dir), "src/flags.py"], repo)
        _run(["git", "commit", "-m", "mission: status row and flag"], repo)

        _run(["git", "checkout", "-b", branch_b, "main"], repo)
        _write_status_events(repo / status_events_rel, [base_event, _second_wp_event("01CCC000000000000000000003", mission_slug, "WP03")])
        (repo / status_json_rel).write_text('{"event_count": 2, "side": "lane"}\n', encoding="utf-8")
        (repo / "src").mkdir(exist_ok=True)
        (repo / "src" / "flags.py").write_text("ENABLED = True\n", encoding="utf-8")
        _run(["git", "add", str(mission_dir), "src/flags.py"], repo)
        _run(["git", "commit", "-m", "lane: another row and the other flag"], repo)
        _run(["git", "checkout", "main"], repo)

        worktree_b = repo / ".worktrees" / f"{mission_slug}-lane-a"
        worktree_b.parent.mkdir(parents=True, exist_ok=True)
        _run(["git", "worktree", "add", str(worktree_b), branch_b], repo)
        _run(["git", "config", "user.email", "test@spec-kitty"], worktree_b)
        _run(["git", "config", "user.name", "test"], worktree_b)
        _run(["git", "sparse-checkout", "init", "--no-cone"], worktree_b)
        _run(
            [
                "git",
                "sparse-checkout",
                "set",
                "--no-cone",
                "/*",
                f"!{status_events_rel.as_posix()}",
                f"!{status_json_rel.as_posix()}",
            ],
            worktree_b,
        )
        assert not (worktree_b / status_events_rel).exists()
        assert not (worktree_b / status_json_rel).exists()

        report = attempt_auto_rebase(
            lane=_make_lane(),
            branch=branch_b,
            mission_branch=mission_branch,
            repo_root=repo,
            worktree_path=worktree_b,
        )

        assert report.succeeded is False
        assert report.halt_reason is not None
        assert "src/flags.py" in report.halt_reason
        assert not (worktree_b / status_events_rel).exists()
        assert not (worktree_b / status_json_rel).exists()

    @pytest.mark.parametrize("checkout_kind", ["plain", "sparse"])
    def test_clean_merge_leaves_stored_status_snapshots_byte_identical(
        self,
        tmp_path: Path,
        checkout_kind: str,
    ) -> None:
        """A clean merge rewrites no stored snapshot, the lane's own Mission's or another's.

        Another Mission that landed on the target meanwhile arrives in the merge with its
        committed ``status.json``. Rewriting it on the lane would change that Mission's archive,
        and the squash landing would carry the rewrite onto the target.
        """
        repo = _init_repo(tmp_path)
        mission_slug = "own-mission-01AAAAAA"
        other_slug = "other-landed-01BBBBBB"
        mission_branch = f"kitty/mission-{mission_slug}"
        own_dir = Path("kitty-specs") / mission_slug
        other_dir = Path("kitty-specs") / other_slug
        own_event = _status_event(
            "01AAA000000000000000000001",
            at="2026-06-15T04:00:00Z",
            mission_slug=mission_slug,
            wp_id="WP01",
            from_lane="genesis",
            to_lane="planned",
        )
        other_event = _status_event(
            "01BBB000000000000000000001",
            at="2026-06-15T04:00:00Z",
            mission_slug=other_slug,
            wp_id="WP01",
            from_lane="genesis",
            to_lane="planned",
        )

        _write_status_events(repo / own_dir / "status.events.jsonl", [own_event])
        (repo / own_dir / "status.json").write_text('{"event_count": 1}\n', encoding="utf-8")
        _run(["git", "add", str(own_dir)], repo)
        _run(["git", "commit", "-m", "seed own Mission status artifacts"], repo)

        _run(["git", "branch", mission_branch, "main"], repo)
        _run(["git", "checkout", mission_branch], repo)
        (repo / own_dir / "status.json").write_text("not-json\n", encoding="utf-8")
        # Another Mission lands with a snapshot the current reducer would write differently.
        _write_status_events(repo / other_dir / "status.events.jsonl", [other_event])
        other_snapshot = '{"event_count": 1, "mission_number": "", "mission_type": ""}\n'
        (repo / other_dir / "status.json").write_text(other_snapshot, encoding="utf-8")
        _run(["git", "add", str(own_dir), str(other_dir)], repo)
        _run(["git", "commit", "-m", "target: another Mission lands"], repo)
        _run(["git", "checkout", "main"], repo)

        branch_b = f"kitty/mission-{mission_slug}-lane-a"
        worktree_b = _open_test_lane(repo, mission_slug, "lane-a", branch_b, checkout_kind)
        _run(["git", "config", "user.email", "test@spec-kitty"], worktree_b)
        _run(["git", "config", "user.name", "test"], worktree_b)
        (worktree_b / "src").mkdir(exist_ok=True)
        (worktree_b / "src" / "lane-only.txt").write_text("lane\n", encoding="utf-8")
        _run(["git", "add", "src/lane-only.txt"], worktree_b)
        _run(["git", "commit", "-m", "lane: unrelated work"], worktree_b)

        report = attempt_auto_rebase(
            lane=_make_lane(),
            branch=branch_b,
            mission_branch=mission_branch,
            repo_root=repo,
            worktree_path=worktree_b,
            mission_slug=mission_slug,
        )

        assert report.succeeded is True, report.halt_reason
        other_status_rel = (other_dir / "status.json").as_posix()
        assert _run(["git", "show", f"HEAD:{other_status_rel}"], worktree_b).stdout == other_snapshot
        assert _run(["git", "diff", "--quiet", mission_branch, "HEAD", "--", str(other_dir)], worktree_b, check=False).returncode == 0
        assert _run(["git", "show", f"HEAD:{(own_dir / 'status.json').as_posix()}"], worktree_b).stdout == "not-json\n"
        assert report.classifications == ()
        assert _run(["git", "status", "--porcelain"], worktree_b).stdout == ""


class TestAutoRebaseSemanticConflict:
    """T045 — Negative: a semantic conflict falls through to Manual."""

    def test_semantic_conflict_halts_and_cleans_up(self, tmp_path: Path) -> None:
        repo = _init_repo(tmp_path)
        mission_slug = "009-demo"
        mission_branch = f"kitty/mission-{mission_slug}"

        # Add a code file that both sides will modify in incompatible ways.
        _run(["git", "branch", mission_branch, "main"], repo)
        _run(["git", "checkout", mission_branch], repo)
        (repo / "src").mkdir(parents=True, exist_ok=True)
        (repo / "src" / "flags.py").write_text("def enabled():\n    return False\n")
        _run(["git", "add", "src/flags.py"], repo)
        _run(["git", "commit", "-m", "mission: add flags"], repo)

        # Modify on mission branch.
        (repo / "src" / "flags.py").write_text("def enabled():\n    # Mission's preferred body\n    return False\n")
        _run(["git", "add", "src/flags.py"], repo)
        _run(["git", "commit", "-m", "mission: modify flags"], repo)
        _run(["git", "checkout", "main"], repo)

        # Lane branch makes a conflicting modification.
        branch_b = f"kitty/mission-{mission_slug}-lane-a"
        worktree_b = _make_lane_worktree(repo, mission_slug, "lane-a", branch_b)
        _run(["git", "config", "user.email", "test@spec-kitty"], worktree_b)
        _run(["git", "config", "user.name", "test"], worktree_b)
        (worktree_b / "src").mkdir(parents=True, exist_ok=True)
        (worktree_b / "src" / "flags.py").write_text("def enabled():\n    # Lane's preferred body\n    return True\n")
        _run(["git", "add", "src/flags.py"], worktree_b)
        _run(["git", "commit", "-m", "lane: modify flags"], worktree_b)

        lane = _make_lane()
        report = attempt_auto_rebase(
            lane=lane,
            branch=branch_b,
            mission_branch=mission_branch,
            repo_root=repo,
            worktree_path=worktree_b,
        )

        assert report.attempted is True
        assert report.succeeded is False
        assert report.halt_reason is not None
        # The default rule's reason mentions the unmatched path.
        assert "no classifier rule matched" in report.halt_reason or "src/flags.py" in report.halt_reason

        # Lane B worktree must be clean (merge --abort ran).
        status = _run(["git", "status", "--porcelain"], worktree_b)
        # No conflicted files; the merge was aborted.
        assert "UU " not in status.stdout
        # The lane branch tip must still be the pre-merge commit (no merge
        # commit landed).
        rev = _run(["git", "rev-parse", "HEAD"], worktree_b)
        assert rev.returncode == 0


def _patch_auto_rebase_run(
    monkeypatch: pytest.MonkeyPatch,
    *,
    reject_sparse: bool,
) -> list[list[str]]:
    """Wrap ``auto_rebase._run`` to record commands and simulate Git < 2.35.

    With ``reject_sparse=True`` every command carrying ``--sparse`` fails the
    way a pre-2.35 git answers it (``error: unknown option 'sparse'``); all
    other commands delegate to the real runner. Returns the recorded command
    list (mutated live, so assertions can read it after the call).
    """
    calls: list[list[str]] = []
    real_run: Callable[..., subprocess.CompletedProcess[str]] = auto_rebase._run

    def recording_run(
        cmd: list[str], cwd: Path, *, check: bool = False, env: dict[str, str] | None = None, stdin: str | None = None
    ) -> subprocess.CompletedProcess[str]:
        calls.append(list(cmd))
        if reject_sparse and "--sparse" in cmd:
            return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="error: unknown option `sparse'")
        return real_run(cmd, cwd, check=check, env=env, stdin=stdin)

    monkeypatch.setattr(auto_rebase, "_run", recording_run)
    return calls


class TestSparseFlagGating4202:
    """#4202 — ``--sparse`` staging flags belong to sparse checkouts only.

    ``git add --sparse`` / ``git rm --sparse`` require Git >= 2.35 and only
    make sense inside a sparse-checkout worktree. Passing them unconditionally
    aborted every lane auto-rebase status-artifact resolution
    (``LANE_AUTO_REBASE_FAILED``) on older Git,
    even for plain non-sparse worktrees.
    """

    def test_stage_non_sparse_worktree_uses_plain_git_add(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        repo = _init_repo(tmp_path)
        (repo / "notes.txt").write_text("hello\n", encoding="utf-8")
        calls = _patch_auto_rebase_run(monkeypatch, reject_sparse=True)

        ok, message = auto_rebase._stage_sparse(repo, "notes.txt")

        assert (ok, message) == (True, None)
        add_calls = [cmd for cmd in calls if cmd[:2] == ["git", "add"]]
        assert add_calls == [["git", "add", "notes.txt"]]
        assert not any("--sparse" in cmd for cmd in calls)

    def test_stage_sparse_worktree_keeps_sparse_flag(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        repo = _init_repo(tmp_path)
        _run(["git", "sparse-checkout", "init", "--no-cone"], repo)
        _run(["git", "sparse-checkout", "set", "--no-cone", "/*"], repo)
        (repo / "notes.txt").write_text("hello\n", encoding="utf-8")
        calls = _patch_auto_rebase_run(monkeypatch, reject_sparse=False)

        ok, message = auto_rebase._stage_sparse(repo, "notes.txt")

        assert (ok, message) == (True, None)
        add_calls = [cmd for cmd in calls if cmd[:2] == ["git", "add"]]
        assert add_calls == [["git", "add", "--sparse", "notes.txt"]]

    def test_stage_sparse_worktree_falls_back_when_git_rejects_sparse_flag(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        repo = _init_repo(tmp_path)
        _run(["git", "sparse-checkout", "init", "--no-cone"], repo)
        _run(["git", "sparse-checkout", "set", "--no-cone", "/*"], repo)
        (repo / "notes.txt").write_text("hello\n", encoding="utf-8")
        calls = _patch_auto_rebase_run(monkeypatch, reject_sparse=True)

        ok, message = auto_rebase._stage_sparse(repo, "notes.txt")

        assert (ok, message) == (True, None)
        add_calls = [cmd for cmd in calls if cmd[:2] == ["git", "add"]]
        assert add_calls == [
            ["git", "add", "--sparse", "notes.txt"],
            ["git", "add", "notes.txt"],
        ]

    def test_remove_non_sparse_worktree_uses_plain_git_rm(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        repo = _init_repo(tmp_path)
        (repo / "notes.txt").write_text("hello\n", encoding="utf-8")
        _run(["git", "add", "notes.txt"], repo)
        _run(["git", "commit", "-m", "seed notes"], repo)
        calls = _patch_auto_rebase_run(monkeypatch, reject_sparse=True)

        ok, message = auto_rebase._remove_sparse(repo, "notes.txt")

        assert (ok, message) == (True, None)
        rm_calls = [cmd for cmd in calls if cmd[:2] == ["git", "rm"]]
        assert rm_calls == [["git", "rm", "-f", "--ignore-unmatch", "notes.txt"]]
        assert not (repo / "notes.txt").exists()
        assert not any("--sparse" in cmd for cmd in calls)

    def test_remove_sparse_worktree_falls_back_when_git_rejects_sparse_flag(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        repo = _init_repo(tmp_path)
        _run(["git", "sparse-checkout", "init", "--no-cone"], repo)
        _run(["git", "sparse-checkout", "set", "--no-cone", "/*"], repo)
        (repo / "notes.txt").write_text("hello\n", encoding="utf-8")
        _run(["git", "add", "notes.txt"], repo)
        _run(["git", "commit", "-m", "seed notes"], repo)
        calls = _patch_auto_rebase_run(monkeypatch, reject_sparse=True)

        ok, message = auto_rebase._remove_sparse(repo, "notes.txt")

        assert (ok, message) == (True, None)
        rm_calls = [cmd for cmd in calls if cmd[:2] == ["git", "rm"]]
        assert rm_calls == [
            ["git", "rm", "-f", "--ignore-unmatch", "--sparse", "notes.txt"],
            ["git", "rm", "-f", "--ignore-unmatch", "notes.txt"],
        ]

    def test_stage_failure_is_surfaced_not_retried(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        repo = _init_repo(tmp_path)
        (repo / "notes.txt").write_text("hello\n", encoding="utf-8")
        calls: list[list[str]] = []
        real_run: Callable[..., subprocess.CompletedProcess[str]] = auto_rebase._run

        def failing_run(cmd: list[str], cwd: Path, *, check: bool = False) -> subprocess.CompletedProcess[str]:
            calls.append(list(cmd))
            if cmd[:2] == ["git", "add"]:
                return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="fatal: unable to stage")
            return real_run(cmd, cwd, check=check)

        monkeypatch.setattr(auto_rebase, "_run", failing_run)

        ok, message = auto_rebase._stage_sparse(repo, "notes.txt")

        assert ok is False
        assert message is not None
        assert "fatal: unable to stage" in message
        add_calls = [cmd for cmd in calls if cmd[:2] == ["git", "add"]]
        assert add_calls == [["git", "add", "notes.txt"]]

    def test_non_sparse_status_conflict_resolves_on_git_without_sparse_flag(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Field-report repro (#4202): a NON-sparse lane worktree whose git
        rejects ``--sparse`` must still resolve status conflicts, which aborted with
        ``LANE_AUTO_REBASE_FAILED`` before the gating fix."""
        repo = _init_repo(tmp_path)
        mission_slug = "4202-plain-worktree"
        mission_branch = f"kitty/mission-{mission_slug}"
        branch_b = f"kitty/mission-{mission_slug}-lane-a"
        mission_dir = Path("kitty-specs") / mission_slug
        status_events_rel = mission_dir / "status.events.jsonl"
        status_json_rel = mission_dir / "status.json"
        base_event = _status_event(
            "01AAA000000000000000000001",
            at="2026-06-15T04:00:00Z",
            mission_slug=mission_slug,
            wp_id="WP01",
            from_lane="genesis",
            to_lane="planned",
        )
        mission_event = _status_event(
            "01BBB000000000000000000002",
            at="2026-06-15T04:01:00Z",
            mission_slug=mission_slug,
            wp_id="WP02",
            from_lane="genesis",
            to_lane="planned",
        )
        lane_event = _status_event(
            "01CCC000000000000000000003",
            at="2026-06-15T04:02:00Z",
            mission_slug=mission_slug,
            wp_id="WP03",
            from_lane="genesis",
            to_lane="planned",
        )

        _write_status_events(repo / status_events_rel, [base_event])
        (repo / status_json_rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / status_json_rel).write_text('{"event_count": 1}\n', encoding="utf-8")
        _run(["git", "add", str(mission_dir)], repo)
        _run(["git", "commit", "-m", "seed status artifacts"], repo)

        _run(["git", "branch", mission_branch, "main"], repo)
        _run(["git", "checkout", mission_branch], repo)
        _write_status_events(repo / status_events_rel, [base_event, mission_event])
        _run(["git", "add", str(status_events_rel)], repo)
        _run(["git", "commit", "-m", "mission: append event"], repo)

        _run(["git", "checkout", "-b", branch_b, "main"], repo)
        _write_status_events(repo / status_events_rel, [base_event, lane_event])
        _run(["git", "add", str(status_events_rel)], repo)
        _run(["git", "commit", "-m", "lane: append event"], repo)
        _run(["git", "checkout", "main"], repo)

        worktree_b = repo / ".worktrees" / f"{mission_slug}-lane-a"
        worktree_b.parent.mkdir(parents=True, exist_ok=True)
        _run(["git", "worktree", "add", str(worktree_b), branch_b], repo)
        _run(["git", "config", "user.email", "test@spec-kitty"], worktree_b)
        _run(["git", "config", "user.name", "test"], worktree_b)

        calls = _patch_auto_rebase_run(monkeypatch, reject_sparse=True)
        report = attempt_auto_rebase(
            lane=_make_lane(),
            branch=branch_b,
            mission_branch=mission_branch,
            repo_root=repo,
            worktree_path=worktree_b,
        )

        assert report.succeeded is True, report.halt_reason
        assert not any("--sparse" in cmd for cmd in calls)
        rule_ids = [getattr(classification.resolution, "rule_id", None) for classification in report.classifications]
        assert rule_ids == ["R-STORED-STATUS-KEEP-TARGET-SIDE"]
        committed_status = json.loads(_run(["git", "show", f"HEAD:{status_json_rel.as_posix()}"], worktree_b).stdout)
        assert committed_status == {"event_count": 1}, "a stored snapshot is never folded again"


def _open_test_lane(repo: Path, mission_slug: str, lane_id: str, branch: str, checkout_kind: str) -> Path:
    """A plain ``git worktree add`` lane, or the real sparse lane checkout (``open_lane_checkout``)."""
    if checkout_kind == "plain":
        return _make_lane_worktree(repo, mission_slug, lane_id, branch)
    from specify_cli.lanes.lane_checkout import LaneCheckoutRequest, LaneCheckoutRoute, open_lane_checkout

    worktree = repo / ".worktrees" / f"{mission_slug}-{lane_id}"
    worktree.parent.mkdir(parents=True, exist_ok=True)
    opened = open_lane_checkout(
        LaneCheckoutRequest(
            repo_root=repo,
            mission_slug=mission_slug,
            mission_dir_name=mission_slug,
            lane_id=lane_id,
            branch=branch,
            worktree_path=worktree,
            create_branch_from="main",
            route=LaneCheckoutRoute.ALLOCATION_FRESH,
        )
    )
    own_status = worktree / "kitty-specs" / mission_slug / "status.json"
    assert not own_status.exists(), "the sparse lane checkout must exclude the own Mission's status files"
    return opened


def _lane_with_commit(repo: Path, mission_slug: str, branch: str) -> Path:
    worktree = _make_lane_worktree(repo, mission_slug, "lane-a", branch)
    _run(["git", "config", "user.email", "test@spec-kitty"], worktree)
    _run(["git", "config", "user.name", "test"], worktree)
    return worktree


def test_conflicted_other_mission_status_takes_the_incoming_mission_branch_bytes(tmp_path: Path) -> None:
    """#7887 conflict path: another Mission's conflicted status files keep the merged branch's bytes.

    A lane that an earlier auto-rebase polluted carries a rewritten copy of a landed Mission's
    ``status.json``; when that Mission changes again on the Mission branch the merge conflicts.
    The incoming side (stage 3, the Mission branch) wins verbatim: no union, never folded again.
    """
    repo = _init_repo(tmp_path)
    mission_slug = "own-mission-01AAAAAA"
    other_slug = "other-landed-01BBBBBB"
    mission_branch = f"kitty/mission-{mission_slug}"
    other_dir = Path("kitty-specs") / other_slug
    first = _status_event("01BBB000000000000000000001", at="2026-06-15T04:00:00Z", mission_slug=other_slug, wp_id="WP01", from_lane="genesis", to_lane="planned")
    second = _status_event("01BBB000000000000000000002", at="2026-06-15T05:00:00Z", mission_slug=other_slug, wp_id="WP01", from_lane="planned", to_lane="claimed")
    lane_only = _status_event(
        "01BBB000000000000000000003", at="2026-06-15T05:30:00Z", mission_slug=other_slug, wp_id="WP02", from_lane="genesis", to_lane="planned"
    )
    _write_status_events(repo / other_dir / "status.events.jsonl", [first])
    (repo / other_dir / "status.json").write_text('{"event_count": 1, "seed": true}\n', encoding="utf-8")
    _run(["git", "add", str(other_dir)], repo)
    _run(["git", "commit", "-m", "seed the other Mission"], repo)

    _run(["git", "branch", mission_branch, "main"], repo)
    _run(["git", "checkout", mission_branch], repo)
    _write_status_events(repo / other_dir / "status.events.jsonl", [first, second])
    incoming_events = (repo / other_dir / "status.events.jsonl").read_text(encoding="utf-8")
    incoming_snapshot = '{"event_count": 2, "landed": true}\n'
    (repo / other_dir / "status.json").write_text(incoming_snapshot, encoding="utf-8")
    _run(["git", "add", str(other_dir)], repo)
    _run(["git", "commit", "-m", "target: the other Mission changes again"], repo)
    _run(["git", "checkout", "main"], repo)

    branch_b = f"kitty/mission-{mission_slug}-lane-a"
    worktree_b = _lane_with_commit(repo, mission_slug, branch_b)
    # The polluted lane copy, as a pre-fix auto-rebase left it.
    _write_status_events(worktree_b / other_dir / "status.events.jsonl", [first, lane_only])
    (worktree_b / other_dir / "status.json").write_text('{"event_count": 1, "rewritten": true}\n', encoding="utf-8")
    _run(["git", "add", str(other_dir)], worktree_b)
    _run(["git", "commit", "-m", "lane: polluted copy of the other Mission"], worktree_b)

    report = attempt_auto_rebase(
        lane=_make_lane(),
        branch=branch_b,
        mission_branch=mission_branch,
        repo_root=repo,
        worktree_path=worktree_b,
        mission_slug=mission_slug,
    )

    assert report.succeeded is True, report.halt_reason
    assert _run(["git", "show", f"HEAD:{(other_dir / 'status.json').as_posix()}"], worktree_b).stdout == incoming_snapshot
    assert _run(["git", "show", f"HEAD:{(other_dir / 'status.events.jsonl').as_posix()}"], worktree_b).stdout == incoming_events
    assert _run(["git", "diff", "--quiet", mission_branch, "HEAD", "--", str(other_dir)], worktree_b, check=False).returncode == 0
    rules = {getattr(c.resolution, "rule_id", None) for c in report.classifications}
    assert rules == {"R-STORED-STATUS-KEEP-TARGET-SIDE"}
