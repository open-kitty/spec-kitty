"""``mission create`` makes a default Mission in a worktree of its own and leaves the user's checkout alone (#7909, #7974).

The journeys run real commands in subprocesses on the real Events services; the fault tests run the
create core in process, where a step can be made to fail.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from kernel.git.read_cache import git_read_cache_scope
from mission_runtime import MissionTopology
from specify_cli.core.mission_creation import create_mission_core
from specify_cli.core.mission_creation_errors import MissionCreationResult
from specify_cli.meta_keys import TopologySource
from specify_cli.missions._read_path_resolver import default_mission_topic_dir
from tests._support.default_mission_journey import Journey, git, start_project
from tests.specify_cli.cli.commands.agent.test_finalize_topology_settlement import init_repo

pytestmark = [pytest.mark.integration, pytest.mark.git_repo, pytest.mark.non_sandbox]


def _root_state(root: Path) -> tuple[str, ...]:
    """Branch, commit, staged and unstaged edits, untracked files and every file under ``kitty-specs/``."""
    in_specs = sorted(str(path) for path in (root / "kitty-specs").rglob("*")) if (root / "kitty-specs").exists() else []
    return (
        git(root, "branch", "--show-current"),
        git(root, "rev-parse", "HEAD"),
        git(root, "diff", "--cached"),
        git(root, "diff"),
        git(root, "status", "--porcelain", "-uall"),
        *in_specs,
    )


def _work_in_progress(root: Path) -> tuple[str, ...]:
    """The user is mid-work on a branch of their own: a staged edit, an unstaged one and a new file."""
    git(root, "checkout", "-q", "-b", "feat/user")
    (root / "src" / "shared.py").write_text("A = 2\n", encoding="utf-8")
    git(root, "add", "src/shared.py")
    (root / "src" / "shared.py").write_text("A = 3\n", encoding="utf-8")
    (root / "src" / "new.py").write_text("N = 1\n", encoding="utf-8")
    return _root_state(root)


def _create(project: Journey, name: str, *extra: str) -> subprocess.CompletedProcess[str]:
    return project.sk(
        *("agent", "mission", "create", name, "--mission-type", "software-dev", "--branch-strategy", "already-confirmed"),
        *("--friendly-name", name, "--purpose-tldr", name, "--purpose-context", "QA fixture."),
        *extra,
    )


def _created(project: Journey, name: str, *extra: str) -> dict[str, object]:
    done = _create(project, name, "--json", *extra)
    assert done.returncode == 0, done.stdout + done.stderr
    payload: dict[str, object] = json.loads(done.stdout)
    return payload


@pytest.fixture
def project(tmp_path: Path) -> Journey:
    return start_project(tmp_path)


def test_create_leaves_a_checkout_with_work_in_progress_exactly_as_it_was(project: Journey) -> None:
    before = _work_in_progress(project.repo)

    payload = _created(project, "fx", "--target-branch", "main")

    slug, branch = str(payload["mission_slug"]), str(payload["mission_branch"])
    worktree = project.repo / ".worktrees" / f"{slug}-coord"
    assert _root_state(project.repo) == before
    assert Path(str(payload["mission_checkout"])) == worktree
    assert git(worktree, "branch", "--show-current") == branch
    assert git(worktree, "rev-parse", "HEAD~1") == git(project.repo, "rev-parse", "main"), "the branch is cut at the target's tip, not at the user's branch"
    assert Path(str(payload["feature_dir"])) == worktree / "kitty-specs" / slug
    meta = json.loads((worktree / "kitty-specs" / slug / "meta.json").read_text(encoding="utf-8"))
    assert "create_return_branch" not in meta
    assert (meta["topology"], meta["topology_settled"], meta["target_branch"]) == ("single_branch", False, "main")


def test_the_commands_say_where_the_mission_is_and_that_its_branch_is_right(project: Journey) -> None:
    created = _created(project, "fx", "--target-branch", "main")
    slug = str(created["mission_slug"])

    setup = project.sk("agent", "mission", "setup-plan", "--mission", slug, "--json")
    checked = project.sk("agent", "mission", "check-prerequisites", "--mission", slug, "--json")

    for payload in (created, *(json.loads(done.stdout) for done in (setup, checked))):
        assert payload["current_branch"] == "main", "the branch the user is on, never the Mission's"
        assert payload["branch_matches_target"] is True
        assert payload["mission_checkout"] == created["mission_checkout"]
        assert f"The Mission's files are in {created['mission_checkout']}" in payload["branch_strategy_summary"]


def test_the_printed_result_says_the_checkout_stays_put(project: Journey) -> None:
    done = _create(project, "fx", "--target-branch", "main")

    assert done.returncode == 0, done.stdout + done.stderr
    assert "Your checkout stays on main" in done.stdout and "Switched checkout" not in done.stdout


def test_a_second_mission_starts_and_proceeds_beside_the_first(project: Journey) -> None:
    """#7974: two sessions in one repository root checkout each have a Mission, and neither moves the other."""
    before = _work_in_progress(project.repo)
    first = _created(project, "first", "--target-branch", "main")
    first_worktree = Path(str(first["mission_checkout"]))
    (first_worktree / "kitty-specs" / str(first["mission_slug"]) / "spec.md").write_text("# half-written\n", encoding="utf-8")
    first_state = git(first_worktree, "rev-parse", "HEAD"), git(first_worktree, "status", "--porcelain")

    second = _created(project, "second", "--target-branch", "main")
    asked = project.sk("agent", "mission", "setup-plan", "--mission", str(second["mission_slug"]), "--json")

    assert json.loads(asked.stdout)["mission_checkout"] == second["mission_checkout"] != first["mission_checkout"]
    assert (git(first_worktree, "rev-parse", "HEAD"), git(first_worktree, "status", "--porcelain")) == first_state
    assert _root_state(project.repo) == before


def test_explicit_single_branch_works_in_the_users_checkout(project: Journey) -> None:
    git(project.repo, "checkout", "-q", "-b", "feat/user")

    payload = _created(project, "fx", "--target-branch", "feat/user", "--topology", "single_branch")

    assert "mission_checkout" not in payload
    assert (project.repo / "kitty-specs" / str(payload["mission_slug"]) / "meta.json").is_file()
    assert not (project.repo / ".worktrees").exists()


def _core(root: Path) -> MissionCreationResult:
    return create_mission_core(
        root,
        "probe",
        friendly_name="Probe",
        purpose_tldr="Deliver the probe.",
        purpose_context="This mission exercises a create that fails part-way.",
        topology=MissionTopology.SINGLE_BRANCH,
        topology_source=TopologySource.DEFAULT,
        mission="software-dev",
    )


@pytest.mark.parametrize(
    "step",
    [
        "specify_cli.coordination.workspace.CoordinationWorkspace.resolve",
        "specify_cli.core.mission_creation._scaffold_mission_dir",
        "specify_cli.core.mission_creation._write_create_meta",
        "specify_cli.core.mission_creation._commit_create_scaffold",
        "specify_cli.core.mission_creation._emit_create_events",
    ],
)
def test_a_create_that_fails_part_way_leaves_nothing_and_can_be_repeated(tmp_path: Path, step: str) -> None:
    root = init_repo(tmp_path)
    (root / "a.txt").write_text("the user's new file\n", encoding="utf-8")
    before = _root_state(root), git(root, "branch"), git(root, "worktree", "list")

    with patch(step, side_effect=RuntimeError("disk full")), pytest.raises(Exception, match="disk full"):
        _core(root)

    assert (_root_state(root), git(root, "branch"), git(root, "worktree", "list")) == before
    assert list((root / ".worktrees").glob("*")) == []

    again = _core(root)
    assert again.feature_dir.is_dir() and again.feature_dir.is_relative_to(root / ".worktrees")


@pytest.mark.parametrize("step", ["_mint_mission_id", "_commit_create_scaffold"])
def test_a_failed_create_leaves_what_others_did_meanwhile(tmp_path: Path, step: str) -> None:
    root = init_repo(tmp_path)

    def someone_works_then_it_fails(*_args: object, **_kwargs: object) -> None:
        git(root, "branch", "kitty/mission-other-01KAAAAA")
        (root / "a.txt").write_text("the user's work\n", encoding="utf-8")
        git(root, "add", "a.txt")
        git(root, "commit", "-qm", "the user's commit")
        (root / "b.txt").write_text("staged\n", encoding="utf-8")
        git(root, "add", "b.txt")
        raise RuntimeError("disk full")

    with patch(f"specify_cli.core.mission_creation.{step}", side_effect=someone_works_then_it_fails), pytest.raises(Exception, match="disk full"):
        _core(root)

    assert git(root, "log", "-1", "--format=%s") == "the user's commit"
    assert git(root, "diff", "--cached", "--name-only") == "b.txt"
    assert git(root, "branch", "--list", "kitty/mission-*").strip() == "kitty/mission-other-01KAAAAA"


def test_a_failed_create_says_so_when_its_worktree_could_not_be_removed(tmp_path: Path) -> None:
    root = init_repo(tmp_path)
    with (
        patch("specify_cli.core.mission_creation._commit_create_scaffold", side_effect=RuntimeError("disk full")),
        patch("specify_cli.core.mission_creation_rollback.guarded_worktree_remove", side_effect=OSError("busy")),
        pytest.raises(Exception, match="disk full") as failed,
    ):
        _core(root)

    (worktree,) = (root / ".worktrees").iterdir()
    assert f"git worktree remove --force --force {worktree}" in str(failed.value)


def test_finding_the_mission_again_in_one_command_asks_git_nothing_new(tmp_path: Path) -> None:
    """A command looks the Mission's folder up hundreds of times; each lookup used to cost three git processes."""
    root = init_repo(tmp_path)
    created = _core(root)
    composed = root / "kitty-specs" / created.mission_slug

    with git_read_cache_scope():
        assert default_mission_topic_dir(root, composed) == created.feature_dir
        with patch("subprocess.Popen", side_effect=AssertionError("a second lookup started a process")):
            assert default_mission_topic_dir(root, composed) == created.feature_dir
        # A landing recorded on the target in the meantime is still seen.
        meta = json.loads((created.feature_dir / "meta.json").read_text(encoding="utf-8")) | {"merged_at": "2027-01-02T00:00:00+00:00", "merged_commit": "a" * 40}
        composed.mkdir(parents=True)
        (composed / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
        git(root, "add", "kitty-specs")
        git(root, "commit", "-qm", "record the landing")
        (composed / "meta.json").unlink()
        assert default_mission_topic_dir(root, composed) is None


def test_the_same_name_is_refused_while_the_first_mission_is_in_its_worktree(tmp_path: Path) -> None:
    root = init_repo(tmp_path)
    first = _core(root)
    (first.feature_dir / "spec.md").write_text("# Spec\n\nReal content.\n", encoding="utf-8")
    git(first.feature_dir, "add", "spec.md")
    git(first.feature_dir, "commit", "-qm", "spec")
    before = git(root, "branch"), git(root, "worktree", "list")

    with pytest.raises(Exception, match=first.mission_slug):
        _core(root)

    assert (git(root, "branch"), git(root, "worktree", "list")) == before


def test_a_project_whose_only_missions_are_in_their_own_worktrees_still_lists_them(project: Journey) -> None:
    """Git keeps no empty ``kitty-specs/``, so a first Mission leaves the root without one until it lands."""
    assert not (project.repo / "kitty-specs").exists()
    slug = str(_created(project, "only")["mission_slug"])

    sole = project.sk("agent", "mission", "setup-plan", "--json")
    assert json.loads(sole.stdout)["error_code"] == "SPEC_NOT_SUBSTANTIVE_OR_UNCOMMITTED", sole.stdout
    assert project.sk("agent", "tasks", "status").returncode == 0
    audit = json.loads(project.sk("doctor", "identity", "--json", check=True).stdout)
    assert [mission["slug"] for mission in audit["missions"]] == [slug], audit
    assert slug in project.sk("doctor", "topology", check=True).stdout

    second = str(_created(project, "second")["mission_slug"])
    both = json.loads(project.sk("agent", "mission", "check-prerequisites", "--json").stdout)
    assert both["available_missions"] == [slug, second], both


def test_discarding_a_mission_with_uncommitted_files_names_them_and_removes_nothing(project: Journey) -> None:
    slug = str(_created(project, "oops")["mission_slug"])
    own = project.repo / ".worktrees" / f"{slug}-coord"

    refused = project.sk("mission", "close", "--mission", slug, "--discard", "--force")

    said = " ".join((refused.stdout + refused.stderr).split())
    assert refused.returncode == 1 and "spec.md" in said and "run the same command again" in said, said
    assert "consolidate" not in said
    assert own.is_dir()
    (own / "kitty-specs" / slug / "spec.md").unlink()
    discarded = project.sk("mission", "close", "--mission", slug, "--discard", "--force")
    assert discarded.returncode == 0 and not own.exists(), discarded.stdout + discarded.stderr
