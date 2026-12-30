"""Self-tests for the shared coordination-Mission fixtures: each builder keeps producing its documented shape."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any, Literal

import pytest

from mission_runtime import MissionTopology
from specify_cli.git.protection_policy import ProtectionPolicy
from specify_cli.missions._read_path_resolver import CoordState, probe_coord_state
from tests._factories.coord_mission import (
    COORD_TOPOLOGIES,
    CoordMission,
    ForkFixture,
    coord_tree_has,
    commits_touching,
    event_ids,
    index_entry_ids,
    lamports,
    make_coord_mission,
    make_fork_fixture,
    make_prefix_coord_mission,
)


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout.strip()


def _is_ancestor(repo: Path, ancestor_sha: str, descendant_ref: str) -> bool:
    result = subprocess.run(
        ["git", "-C", str(repo), "merge-base", "--is-ancestor", ancestor_sha, descendant_ref],
        capture_output=True,
        text=True,
        check=False,
    )
    return result.returncode == 0


# ---------------------------------------------------------------------------
# make_coord_mission, every via x topology
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.git_repo
@pytest.mark.parametrize("via", ["core", "cli_topology", "cli_pr_bound"])
@pytest.mark.parametrize("topology", COORD_TOPOLOGIES, ids=lambda t: t.value)
def test_make_coord_mission_records_requested_topology(
    tmp_path: Path,
    topology: MissionTopology,
    via: Literal["core", "cli_topology", "cli_pr_bound"],
) -> None:
    coord = make_coord_mission(tmp_path, topology, via=via, slug="viacheck")

    assert coord.topology is topology
    assert _git(coord.repo_root, "rev-parse", "--verify", coord.coordination_branch)
    assert _is_ancestor(coord.repo_root, coord.creation_base_sha, coord.target_branch)


@pytest.mark.integration
@pytest.mark.git_repo
def test_make_coord_mission_materialized_true_reaches_materialized(tmp_path: Path) -> None:
    coord = make_coord_mission(tmp_path, MissionTopology.COORD, materialized=True)

    state = probe_coord_state(
        coord.repo_root,
        coord.mission_dir_name,
        coord.mid8,
        coordination_branch=coord.coordination_branch,
    )
    assert state is CoordState.MATERIALIZED
    assert coord.coord_mission_dir.exists()


@pytest.mark.integration
@pytest.mark.git_repo
def test_make_coord_mission_unknown_via_raises(tmp_path: Path) -> None:
    # L1: pass the bad value through an Any-typed local rather than a
    # `# type: ignore` -- the branch is deliberately outside the `via`
    # Literal, to exercise the runtime fail-closed else-branch a
    # type-correct caller can never reach statically.
    bogus_via: Any = "bogus"
    with pytest.raises(ValueError, match="Unknown via"):
        make_coord_mission(tmp_path, MissionTopology.COORD, via=bogus_via)


# ---------------------------------------------------------------------------
# M2 -- protected_primary protects the Primary Branch (main), consistently
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.git_repo
@pytest.mark.parametrize("via", ["core", "cli_topology", "cli_pr_bound"])
def test_make_coord_mission_protected_primary_protects_main_for_every_via(tmp_path: Path, via: Literal["core", "cli_topology", "cli_pr_bound"]) -> None:
    coord = make_coord_mission(tmp_path, MissionTopology.COORD, via=via, protected_primary=True)

    policy = ProtectionPolicy.resolve(coord.repo_root)
    assert policy.is_protected("main"), f"via={via} did not protect the Primary Branch"


@pytest.mark.integration
@pytest.mark.git_repo
def test_make_coord_mission_default_writes_no_protection_config(tmp_path: Path) -> None:
    """Without protected_primary, the fixture itself never writes a ``protection``
    key -- it is production's own fail-safe default (``{main, master}``) that
    protects ``main`` regardless, not something this fixture configured. A
    literal ``is_protected("main") is False`` assertion would be FALSE here
    even on a correct fixture, since that default applies with zero config.
    """
    coord = make_coord_mission(tmp_path, MissionTopology.COORD)

    config_path = coord.repo_root / ".kittify" / "config.yaml"
    # The provisioner seeds activation into the activation ledger, so config.yaml may not exist.
    config_text = config_path.read_text(encoding="utf-8") if config_path.exists() else ""
    assert "protection" not in config_text


# ---------------------------------------------------------------------------
# make_prefix_coord_mission, every variant
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.git_repo
@pytest.mark.parametrize("worktree", ["absent", "empty"])
def test_make_prefix_coord_mission_worktree_variants(tmp_path: Path, worktree: Literal["absent", "empty"]) -> None:
    coord = make_prefix_coord_mission(tmp_path, MissionTopology.COORD, worktree=worktree)

    expected = CoordState.UNMATERIALIZED if worktree == "absent" else CoordState.EMPTY
    state = probe_coord_state(
        coord.repo_root,
        coord.mission_dir_name,
        coord.mid8,
        coordination_branch=coord.coordination_branch,
    )
    assert state is expected
    mission_dir_path = f"kitty-specs/{coord.mission_dir_name}"
    assert coord_tree_has(coord.repo_root, coord.target_branch, f"{mission_dir_path}/meta.json")
    assert not coord_tree_has(coord.repo_root, coord.coordination_branch, mission_dir_path)


@pytest.mark.integration
@pytest.mark.git_repo
def test_make_prefix_coord_mission_remote_only(tmp_path: Path) -> None:
    coord = make_prefix_coord_mission(tmp_path, MissionTopology.COORD, remote_only=True)

    state = probe_coord_state(
        coord.repo_root,
        coord.mission_dir_name,
        coord.mid8,
        coordination_branch=coord.coordination_branch,
    )
    assert state is CoordState.UNMATERIALIZED
    # Local head is gone; only the remote-tracking ref remains.
    local_heads = _git(coord.repo_root, "branch", "--list", coord.coordination_branch)
    assert local_heads == ""


@pytest.mark.integration
@pytest.mark.git_repo
def test_make_prefix_coord_mission_branch_deleted(tmp_path: Path) -> None:
    coord = make_prefix_coord_mission(tmp_path, MissionTopology.COORD, branch_deleted=True)

    state = probe_coord_state(
        coord.repo_root,
        coord.mission_dir_name,
        coord.mid8,
        coordination_branch=coord.coordination_branch,
    )
    assert state is CoordState.DELETED


@pytest.mark.integration
@pytest.mark.git_repo
@pytest.mark.parametrize("topology", COORD_TOPOLOGIES, ids=lambda t: t.value)
def test_make_prefix_coord_mission_both_topologies(tmp_path: Path, topology: MissionTopology) -> None:
    coord = make_prefix_coord_mission(tmp_path, topology)
    assert coord.topology is topology


# ---------------------------------------------------------------------------
# Decision records on the coordination branch
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.git_repo
def test_fork_fixture_both_committed(tmp_path: Path) -> None:
    fixture = make_fork_fixture(tmp_path, "both_committed", MissionTopology.COORD)

    relpath = f"kitty-specs/{fixture.mission_dir_name}/decisions.events.jsonl"
    root_ids = event_ids((fixture.repo_root, fixture.target_branch, relpath))
    coord_ids = event_ids((fixture.repo_root, fixture.coordination_branch, relpath))
    assert root_ids and coord_ids
    assert not set(root_ids) & set(coord_ids)
    assert relpath not in _git(fixture.repo_root, "status", "--porcelain")
    assert relpath not in _git(fixture.coord_worktree_path, "status", "--porcelain")


@pytest.mark.integration
@pytest.mark.git_repo
def test_fork_fixture_ledger_only_on_coordination(tmp_path: Path) -> None:
    fixture = make_fork_fixture(tmp_path, "ledger_only_on_coordination", MissionTopology.COORD)

    assert not (fixture.root_mission_dir / "decisions").exists()
    decisions_path = f"kitty-specs/{fixture.mission_dir_name}/decisions"
    assert coord_tree_has(fixture.repo_root, fixture.coordination_branch, decisions_path)
    index_path = f"{decisions_path}/index.json"
    coord_ids = index_entry_ids((fixture.repo_root, fixture.coordination_branch, index_path))
    assert fixture.decision_ids_coord[0] in coord_ids

    # Downstream note: `_read_source` returns "" both for a missing path and
    # for a bad ref, so a wrong ref would make this negative pass without
    # testing anything. Assert the ref resolves FIRST.
    assert _git(fixture.repo_root, "rev-parse", "--verify", fixture.target_branch)
    target_ids = index_entry_ids((fixture.repo_root, fixture.target_branch, index_path))
    assert target_ids == set()


@pytest.mark.integration
@pytest.mark.git_repo
def test_make_fork_fixture_unknown_shape_raises(tmp_path: Path) -> None:
    # L1: Any-typed local for the deliberately-ill-typed call (see
    # test_make_coord_mission_unknown_via_raises for the same pattern).
    bogus_shape: Any = "bogus-shape"
    with pytest.raises(ValueError, match="Unknown fork fixture shape"):
        make_fork_fixture(tmp_path, bogus_shape)


# ---------------------------------------------------------------------------
# T010 -- pure probe tests on a tiny hand-made repo
# ---------------------------------------------------------------------------


@pytest.fixture
def tiny_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "tiny"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "t@test.com"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "T"], cwd=repo, check=True)
    (repo / "README.md").write_text("seed\n", encoding="utf-8")
    subprocess.run(["git", "add", "README.md"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "seed"], cwd=repo, check=True)
    return repo


@pytest.mark.fast
@pytest.mark.unit
def test_commits_touching_empty_when_path_never_changed(tiny_repo: Path) -> None:
    assert commits_touching(tiny_repo, "HEAD", "never-existed.txt") == []


@pytest.mark.fast
@pytest.mark.unit
def test_commits_touching_non_empty_when_path_changed(tiny_repo: Path) -> None:
    (tiny_repo / "touched.txt").write_text("x\n", encoding="utf-8")
    subprocess.run(["git", "add", "touched.txt"], cwd=tiny_repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "touch"], cwd=tiny_repo, check=True)

    shas = commits_touching(tiny_repo, "HEAD", "touched.txt")
    assert len(shas) == 1


@pytest.mark.fast
@pytest.mark.unit
def test_coord_tree_has_true_and_false(tiny_repo: Path) -> None:
    assert coord_tree_has(tiny_repo, "main", "README.md")
    assert not coord_tree_has(tiny_repo, "main", "does-not-exist.md")


@pytest.mark.fast
@pytest.mark.unit
def test_event_ids_and_lamports_tolerate_missing_fields(tmp_path: Path) -> None:
    jsonl = tmp_path / "events.jsonl"
    jsonl.write_text(
        '{"event_id": "A", "lamport_clock": 2}\n{"event_id": "B", "payload": {"event_lamport": 5}}\n{"event_id": "C"}\n',
        encoding="utf-8",
    )

    assert event_ids(jsonl) == ("A", "B", "C")
    assert lamports(jsonl) == (2, 5, None)


@pytest.mark.fast
@pytest.mark.unit
def test_event_ids_absent_file_returns_empty_tuple(tmp_path: Path) -> None:
    assert event_ids(tmp_path / "missing.jsonl") == ()
    assert index_entry_ids(tmp_path / "missing-index.json") == set()


# ---------------------------------------------------------------------------
# T011 -- pytest fixture smoke tests (no clash with existing fixtures in this dir)
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.git_repo
def test_coord_mission_fixture_both_topologies_parametrized(coord_mission: CoordMission) -> None:
    assert coord_mission.topology in COORD_TOPOLOGIES
    assert coord_mission.coordination_branch


@pytest.mark.integration
@pytest.mark.git_repo
def test_prefix_coord_mission_fixture_default_is_empty(prefix_coord_mission: CoordMission) -> None:
    state = probe_coord_state(
        prefix_coord_mission.repo_root,
        prefix_coord_mission.mission_dir_name,
        prefix_coord_mission.mid8,
        coordination_branch=prefix_coord_mission.coordination_branch,
    )
    assert state is CoordState.EMPTY


@pytest.mark.integration
@pytest.mark.git_repo
@pytest.mark.parametrize("prefix_coord_mission", [{"worktree": "absent"}], indirect=True)
def test_prefix_coord_mission_fixture_indirect_override(
    prefix_coord_mission: CoordMission,
) -> None:
    state = probe_coord_state(
        prefix_coord_mission.repo_root,
        prefix_coord_mission.mission_dir_name,
        prefix_coord_mission.mid8,
        coordination_branch=prefix_coord_mission.coordination_branch,
    )
    assert state is CoordState.UNMATERIALIZED


@pytest.mark.integration
@pytest.mark.git_repo
@pytest.mark.parametrize("fork_fixture", ["both_committed"], indirect=True)
def test_fork_fixture_indirect_shape(fork_fixture: ForkFixture) -> None:
    assert fork_fixture.decision_ids_root
    assert fork_fixture.decision_ids_coord
