"""#8161: ``accept --mode pr --merge-commit`` on a coordination-topology Mission, through the real CLI.

The #8149 residual: ``accept`` records the landing in the middle of its own run (birth-cutover
stamp, then the PR-merge record, then the residual commit), so once the Mission reads as landed the
residual commit could route its coordination-side files somewhere nothing integrates, or refuse and
leave them dirty. This pins what actually happens on the supported journey:

* a default Mission targeting ``main`` settles to ``lanes_with_coord`` (three work packages), so its
  coordination branch is the Mission branch, held by the coordination worktree;
* its lanes are merged into the Mission branch and the Mission branch into ``main`` by a pull
  request merge commit, with no ``consolidate``;
* ``accept --mode pr --merge-commit <sha>`` exits 0, leaves every checkout clean, commits its records
  (``meta.json`` with the landing) on the Mission branch and none on ``main``, and names
  ``spec-kitty consolidate`` as the route;
* that ``consolidate`` lands them: ``main`` then carries the acceptance and the landing record.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from tests._support.mission_definition import supply_mission_types
from tests._support.status_seed import recorded_facts
from tests.integration.test_6715_consolidate_lane_evidence import _CLI, _commit_specs, _env, _git, _Mission, _sk, _wp_file, drive

pytestmark = [pytest.mark.usefixtures("real_events"), pytest.mark.integration, pytest.mark.git_repo, pytest.mark.timeout(1500)]

_WPS = ("WP01", "WP02", "WP03")
_LANES = ("lane-a", "lane-b", "lane-c")


def _setup(tmp_path: Path, wps: tuple[str, ...] = _WPS) -> _Mission:
    env = _env(tmp_path)
    env.pop("SPEC_KITTY_ALLOW_PROTECTED_BRANCH_COMMITS", None)
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    for key, value in (("user.name", "QA"), ("user.email", "qa@example.invalid"), ("commit.gpgsign", "false")):
        _git(repo, "config", key, value)
    _sk((repo, env), "init", "--ai", "claude", "--non-interactive", check=True)
    supply_mission_types(repo)  # FR-003: the project supplies its Mission definition
    (repo / "src").mkdir(exist_ok=True)
    (repo / "src" / "shared.py").write_text("A = 1\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "init")
    created = _sk(
        (repo, env),
        *("agent", "mission", "create", "fx", "--mission-type", "software-dev", "--branch-strategy", "already-confirmed"),
        *("--target-branch", "main", "--friendly-name", "fx", "--purpose-tldr", "fx", "--purpose-context", "QA fixture.", "--json"),
        check=True,
    )
    slug = json.loads(created.stdout)["mission_slug"]
    feature_dir = repo / "kitty-specs" / slug
    (feature_dir / "spec.md").write_text("# Spec\n\n## Requirements\n\n- **FR-001**: things work.\n", encoding="utf-8")
    (feature_dir / "plan.md").write_text("# Plan\n\nModules.\n", encoding="utf-8")
    (feature_dir / "tasks").mkdir(exist_ok=True)
    tasks = "# Tasks\n\n"
    for index, wp in enumerate(wps, start=1):
        tasks += f"## Work Package {wp}: {wp}\n\n**Dependencies**: None\n\nRequirement refs: FR-001\n\n- [ ] T{index} do\n\n"
        (feature_dir / "tasks" / f"{wp}-m{index}.md").write_text(_wp_file(wp, f"T{index}", f"src/m{index}/**"), encoding="utf-8")
    (feature_dir / "tasks.md").write_text(tasks, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "planning")
    _sk(_Mission(repo, env, slug, feature_dir), "agent", "mission", "finalize-tasks", "--mission", slug, "--json", check=True)
    (tmp_path / "analysis.md").write_text("# Analysis\n\nNo blocking findings.\n", encoding="utf-8")
    _sk(_Mission(repo, env, slug, feature_dir), "agent", "mission", "record-analysis", "--mission", slug, "--input-file", str(tmp_path / "analysis.md"))
    _commit_specs(repo)
    if len(wps) == 1:
        assert json.loads((feature_dir / "meta.json").read_text(encoding="utf-8"))["topology"] == "single_branch"
        return _Mission(repo, env, slug, feature_dir)
    coordination_dir = repo / ".worktrees" / f"{slug}-coord" / "kitty-specs" / slug
    assert json.loads((coordination_dir / "meta.json").read_text(encoding="utf-8"))["topology"] == "lanes_with_coord"
    return _Mission(repo, env, slug, coordination_dir)


def _meta_on(repo: Path, ref: str, slug: str) -> dict[str, object]:
    shown = subprocess.run(["git", "show", f"{ref}:kitty-specs/{slug}/meta.json"], cwd=repo, capture_output=True, text=True)
    return json.loads(shown.stdout) if shown.returncode == 0 else {}


def _approved(tmp_path: Path) -> tuple[_Mission, Path, str]:
    """A Mission whose three approved lanes are on its Mission branch; its coordination worktree and that branch."""
    mission = _setup(tmp_path)
    for index, wp in enumerate(_WPS, start=1):
        drive(mission, wp, f"T{index}", implementer="alice", reviewer="bob", owned_path=f"src/m{index}/real.py")
    _sk(
        mission,
        *("agent", "acceptance-verdict", "--mission", mission.slug, "--criterion", "FR-001", "--result", "pass"),
        *("--actor", "operator", "--evidence", "qa"),
        check=True,
    )
    _commit_specs(mission.repo)

    coordination = mission.repo / ".worktrees" / f"{mission.slug}-coord"
    mission_branch = _git(coordination, "rev-parse", "--abbrev-ref", "HEAD")
    for lane in _LANES:
        _git(coordination, "merge", "-q", "--no-ff", f"{mission_branch}-{lane}", "-m", f"merge {lane}")
    return mission, coordination, mission_branch


def _accept(mission: _Mission, landing: str) -> dict[str, list[str]]:
    accepted = subprocess.run(
        [*_CLI, "accept", "--mission", mission.slug, "--mode", "pr", "--merge-commit", landing, "--attest-first-landing-commit", "--lenient", "--json"],
        cwd=mission.repo,
        env=mission.env,
        capture_output=True,
        text=True,
        timeout=600,
    )
    assert accepted.returncode == 0, accepted.stdout[-3000:] + accepted.stderr[-3000:]
    payload: dict[str, list[str]] = json.loads(accepted.stdout)
    return payload


def _landed(mission: _Mission) -> set[str]:
    """The work packages the ledger records as landed: a landing on ``main``, and the move it performed taken into done."""
    feature_dir = mission.repo / "kitty-specs" / mission.slug
    landed = {fact["wp_id"] for fact in recorded_facts(feature_dir, "landing") if fact["target"] == "main"}
    taken = {fact["wp_id"] for fact in recorded_facts(feature_dir, "progression_outcome") if (fact["result"], fact["transition"]["to"]) == ("taken", "done")}
    assert landed == taken
    return landed


def test_accept_pr_merge_commit_on_a_coordination_mission_commits_where_consolidate_lands_it(tmp_path: Path) -> None:
    mission, coordination, mission_branch = _approved(tmp_path)
    _git(mission.repo, "merge", "-q", "--no-ff", mission_branch, "-m", "Merge pull request: mission")
    landing = _git(mission.repo, "rev-parse", "HEAD")

    payload = _accept(mission, landing)
    assert any("not recorded as landed yet" in note for note in payload["notes"]), payload["notes"]
    assert any("PR merge recorded" in note for note in payload["notes"]), payload["notes"]
    assert any(f"spec-kitty consolidate --mission {mission.slug}" in line for line in payload["instructions"]), payload["instructions"]
    assert _git(mission.repo, "status", "--porcelain") == ""
    assert _git(coordination, "status", "--porcelain") == ""
    assert _git(mission.repo, "rev-parse", "main") == landing, "accept commits nothing on main"
    on_mission_branch = _meta_on(mission.repo, mission_branch, mission.slug)
    assert on_mission_branch.get("baseline_merge_commit") and on_mission_branch.get("accepted_at"), on_mission_branch

    consolidated = _sk(mission, "consolidate", "--mission", mission.slug)
    assert consolidated.returncode == 0, (consolidated.stdout + consolidated.stderr)[-3000:]
    on_main = _meta_on(mission.repo, "main", mission.slug)
    assert on_main.get("accepted_at") == on_mission_branch["accepted_at"], on_main
    assert on_main.get("baseline_merge_commit") and on_main.get("merged_at"), on_main
    assert _git(mission.repo, "status", "--porcelain") == ""
    assert _landed(mission) == set(_WPS)


def _drop_wp01_from(checkout: Path) -> None:
    _git(checkout, "rm", "-q", "src/m1/real.py")
    _git(checkout, "commit", "-q", "-m", "drop WP01's file")


def _refused_landing(mission: _Mission, landing: str) -> str:
    """``consolidate``'s output, once it has refused and left the target and the work packages where they were."""
    consolidated = _sk(mission, "consolidate", "--mission", mission.slug)
    output = consolidated.stdout + consolidated.stderr
    assert consolidated.returncode != 0, output[-3000:]
    assert _git(mission.repo, "rev-parse", "main") == landing
    assert _landed(mission) == set()
    return output


def test_a_merge_commit_landing_that_lost_approved_work_is_not_recorded(tmp_path: Path) -> None:
    """#8680 landing review: the lanes are ancestors of the target, which does not hold what WP01 made."""
    mission, coordination, mission_branch = _approved(tmp_path)
    _drop_wp01_from(coordination)
    _git(mission.repo, "merge", "-q", "--no-ff", mission_branch, "-m", "Merge pull request: mission")
    landing = _git(mission.repo, "rev-parse", "HEAD")

    _accept(mission, landing)
    output = _refused_landing(mission, landing)
    assert "APPROVED_CONTENT_MISSING" in output and "src/m1/real.py" in output, output[-3000:]


@pytest.mark.parametrize("later", ["nothing", "edited", "reverted"])
def test_a_single_branch_merge_commit_landing_is_recorded_only_while_the_target_holds_the_work(tmp_path: Path, later: str) -> None:
    """The Mission branch still holds WP01's file, so only the target can show that it was reverted there; a later edit is no loss."""
    mission = _setup(tmp_path, ("WP01",))
    drive(mission, "WP01", "T1", implementer="alice", reviewer="bob", owned_path="src/m1/real.py")
    _sk(
        mission,
        *("agent", "acceptance-verdict", "--mission", mission.slug, "--criterion", "FR-001", "--result", "pass"),
        *("--actor", "operator", "--evidence", "qa"),
        check=True,
    )
    _commit_specs(mission.repo)
    mission_branch = _git(mission.repo, "rev-parse", "--abbrev-ref", "HEAD")
    _git(mission.repo, "checkout", "-q", "main")
    _git(mission.repo, "merge", "-q", "--no-ff", mission_branch, "-m", "Merge pull request: mission")
    landing = _git(mission.repo, "rev-parse", "HEAD")
    if later == "reverted":
        _drop_wp01_from(mission.repo)
    if later == "edited":
        (mission.repo / "src" / "m1" / "real.py").write_text("EDITED = True\n", encoding="utf-8")
        _git(mission.repo, "commit", "-qam", "someone else's later change")
    target = _git(mission.repo, "rev-parse", "HEAD")
    _git(mission.repo, "checkout", "-q", mission_branch)

    _accept(mission, landing)
    if later == "reverted":
        output = _refused_landing(mission, target)
        assert "APPROVED_CONTENT_MISSING" in output and "src/m1/real.py" in output, output[-3000:]
        return
    consolidated = _sk(mission, "consolidate", "--mission", mission.slug)
    assert consolidated.returncode == 0, (consolidated.stdout + consolidated.stderr)[-3000:]
    assert _landed(mission) == {"WP01"}


@pytest.mark.parametrize("squash", [False, True], ids=["merge_commit", "squash"])
def test_a_pushed_mission_branch_keeps_its_lanes_until_consolidate_records_the_landing(tmp_path: Path, squash: bool) -> None:
    """#8680 landing review: ``accept`` used to remove the lanes the pushed head carries, and ``consolidate`` then refused."""
    mission, _coordination, mission_branch = _approved(tmp_path)
    _git(tmp_path, "init", "-q", "--bare", str(tmp_path / "origin.git"))
    _git(mission.repo, "remote", "add", "origin", str(tmp_path / "origin.git"))
    _git(mission.repo, "push", "-q", "origin", "main", mission_branch)
    if squash:
        _git(mission.repo, "merge", "-q", "--squash", mission_branch)
        _git(mission.repo, "commit", "-q", "-m", "Mission (squashed pull request)")
    else:
        _git(mission.repo, "merge", "-q", "--no-ff", mission_branch, "-m", "Merge pull request: mission")
    landing = _git(mission.repo, "rev-parse", "HEAD")
    _git(mission.repo, "push", "-q", "origin", "main")

    _accept(mission, landing)
    _accept(mission, landing)  # a re-run reads the landing the first one recorded, and still keeps them
    lanes = {f"{mission_branch}-{lane}" for lane in _LANES}
    assert lanes <= set(_git(mission.repo, "for-each-ref", "--format=%(refname:short)", "refs/heads").splitlines())

    consolidated = _sk(mission, "consolidate", "--mission", mission.slug)
    assert consolidated.returncode == 0, (consolidated.stdout + consolidated.stderr)[-3000:]
    assert _landed(mission) == set(_WPS)
    assert not lanes & set(_git(mission.repo, "for-each-ref", "--format=%(refname:short)", "refs/heads").splitlines())


def test_a_squash_landing_whose_branches_were_deleted_is_recorded_by_the_documented_route(tmp_path: Path) -> None:
    """The guide's way back (#8538): recreate the branches, then ``accept`` and ``consolidate``."""
    mission, _coordination, mission_branch = _approved(tmp_path)
    head = _git(mission.repo, "rev-parse", mission_branch)
    _git(mission.repo, "merge", "-q", "--squash", mission_branch)
    _git(mission.repo, "commit", "-q", "-m", "Mission (squashed pull request)")
    landing = _git(mission.repo, "rev-parse", "HEAD")
    for line in _git(mission.repo, "worktree", "list", "--porcelain").splitlines():
        if line.startswith("worktree ") and "/.worktrees/" in line:
            _git(mission.repo, "worktree", "remove", "--force", line.removeprefix("worktree "))
    _git(mission.repo, "branch", "-D", mission_branch, *(f"{mission_branch}-{lane}" for lane in _LANES))

    _git(mission.repo, "branch", mission_branch, head)
    rows = [json.loads(line) for line in _git(mission.repo, "show", f"{mission_branch}:kitty-specs/{mission.slug}/status.events.jsonl").splitlines()]
    approved_at = {row["wp_id"]: row["policy_metadata"]["lane_head"] for row in rows if row.get("to_lane") == "approved"}
    for wp, lane in zip(_WPS, _LANES, strict=True):
        _git(mission.repo, "branch", f"{mission_branch}-{lane}", approved_at[wp])
    _sk(mission, "doctor", "coordination", "--mission", mission.slug, "--fix")  # exits 1: a squash leaves the branches diverged

    _accept(mission, landing)
    consolidated = _sk(mission, "consolidate", "--mission", mission.slug)
    assert consolidated.returncode == 0, (consolidated.stdout + consolidated.stderr)[-3000:]
    assert _landed(mission) == set(_WPS)
