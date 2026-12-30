"""Where a coordination-kind write goes, for every state of the coordination surface.

``contracts/write-location-accessor.md``: the Mission directory in the coordination worktree, which is
materialized or restored from the coordination branch when it is not there; or a refusal, before anything is
written. Work-package status is not among those files: it lives in the Mission's ledger.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from mission_runtime import ActionContextError, Establishment, MissionArtifactKind, MissionTopology, OwnedCheckout, TopologySurface, placement_seam
from specify_cli.coordination import coord_write_location
from specify_cli.coordination.commit_router import CommitRouterResult, commit_for_mission
from specify_cli.coordination.coord_write_location import CoordBranchUndeclaredAndAbsent, establish_coord_write_location
from specify_cli.coordination.surface_resolver import CoordinationBranchDeleted, CoordinationWorktreeUnmaterialized
from specify_cli.git.protection_policy import ProtectionPolicy
from specify_cli.missions._read_path_resolver import CoordState, probe_coord_state
from tests._factories.coord_mission import COORD_TOPOLOGIES, CoordMission, make_coord_mission, make_prefix_coord_mission
from tests._owned_fixtures import mint_test_fact

pytestmark = [pytest.mark.fast]

#: A coordination-kind artifact that is a file: its placement is what the accessor answers for.
_KIND = MissionArtifactKind.ISSUE_MATRIX
_ARTIFACT = "issue-matrix.md"
_CONTENT = "| issue | verdict |\n"


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout


def _rev(repo: Path, ref: str) -> str:
    return _git(repo, "rev-parse", ref).strip()


def _refs(coord: CoordMission) -> tuple[str, str]:
    return _rev(coord.repo_root, coord.target_branch), _rev(coord.repo_root, coord.coordination_branch)


def _state(coord: CoordMission) -> CoordState:
    return probe_coord_state(coord.repo_root, coord.mission_dir_name, coord.mid8, coordination_branch=coord.coordination_branch)


def _commit_artifact_on_coordination(coord: CoordMission) -> None:
    """Give the coordination branch the Mission directory, as the Mission's first coordination artifact does."""
    coord.coord_mission_dir.mkdir(parents=True, exist_ok=True)
    (coord.coord_mission_dir / _ARTIFACT).write_text(_CONTENT, encoding="utf-8")
    _git(coord.coord_worktree_path, "add", "kitty-specs")
    _git(coord.coord_worktree_path, "commit", "-m", "chore(fixture): issue matrix")


# ---------------------------------------------------------------------------
# State matrix
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("topology", COORD_TOPOLOGIES)
def test_empty_surface_gets_its_mission_dir_while_read_dir_keeps_the_empty_fallback(tmp_path: Path, topology: MissionTopology) -> None:
    """Nothing is on the coordination branch yet: the write gets an empty Mission dir there, and no commit is made."""
    coord = make_prefix_coord_mission(tmp_path, topology, worktree="empty")
    assert placement_seam(coord.repo_root, coord.mission_dir_name).read_dir(_KIND) == coord.root_mission_dir
    refs = _refs(coord)

    location = establish_coord_write_location(coord.repo_root, coord.mission_dir_name, _KIND, owned=None)

    assert location.path == coord.coord_mission_dir
    assert location.surface is TopologySurface.COORD
    assert location.coord_state_before is CoordState.EMPTY
    assert location.establishment is Establishment.NONE
    assert list(location.path.iterdir()) == []
    assert _refs(coord) == refs


@pytest.mark.parametrize("topology", COORD_TOPOLOGIES)
def test_materialized_is_side_effect_free(tmp_path: Path, topology: MissionTopology) -> None:
    coord = make_coord_mission(tmp_path, topology, materialized=True)
    before_target, before_branch = _refs(coord)

    location = establish_coord_write_location(coord.repo_root, coord.mission_dir_name, _KIND, owned=None)

    assert location.establishment is Establishment.NONE
    assert location.coord_state_before is CoordState.MATERIALIZED
    after_target, after_branch = _refs(coord)
    assert (before_target, before_branch) == (after_target, after_branch)


@pytest.mark.parametrize("topology", COORD_TOPOLOGIES)
def test_unmaterialized_local_head_materializes(tmp_path: Path, topology: MissionTopology) -> None:
    coord = make_prefix_coord_mission(tmp_path, topology, worktree="absent")

    location = establish_coord_write_location(coord.repo_root, coord.mission_dir_name, _KIND, owned=None)

    assert location.path == coord.coord_mission_dir
    assert location.path.is_dir()
    assert location.establishment is Establishment.WORKTREE_MATERIALIZED
    assert location.coord_state_before is CoordState.UNMATERIALIZED


def test_unmaterialized_worktree_comes_back_with_the_branch_content(tmp_path: Path) -> None:
    coord = make_prefix_coord_mission(tmp_path, MissionTopology.COORD, worktree="empty")
    _commit_artifact_on_coordination(coord)
    _git(coord.repo_root, "worktree", "remove", "--force", str(coord.coord_worktree_path))

    location = establish_coord_write_location(coord.repo_root, coord.mission_dir_name, _KIND, owned=None)

    assert location.establishment is Establishment.WORKTREE_MATERIALIZED
    assert (location.path / _ARTIFACT).read_text(encoding="utf-8") == _CONTENT


@pytest.mark.parametrize("topology", COORD_TOPOLOGIES)
def test_remote_only_branch_refuses_and_writes_nothing(tmp_path: Path, topology: MissionTopology) -> None:
    coord = make_prefix_coord_mission(tmp_path, topology, remote_only=True)

    with pytest.raises(CoordinationWorktreeUnmaterialized):
        establish_coord_write_location(coord.repo_root, coord.mission_dir_name, _KIND, owned=None)

    assert not coord.coord_worktree_path.exists()


@pytest.mark.parametrize("topology", COORD_TOPOLOGIES)
def test_deleted_branch_refuses(tmp_path: Path, topology: MissionTopology) -> None:
    coord = make_prefix_coord_mission(tmp_path, topology, branch_deleted=True)

    with pytest.raises(CoordinationBranchDeleted):
        establish_coord_write_location(coord.repo_root, coord.mission_dir_name, _KIND, owned=None)


@pytest.mark.parametrize("topology", COORD_TOPOLOGIES)
def test_mission_dir_missing_from_the_worktree_is_restored_from_the_branch_with_a_warning(
    tmp_path: Path, topology: MissionTopology, caplog: pytest.LogCaptureFixture
) -> None:
    coord = make_prefix_coord_mission(tmp_path, topology, worktree="empty")
    _commit_artifact_on_coordination(coord)
    shutil.rmtree(coord.coord_mission_dir)
    assert _state(coord) is CoordState.EMPTY
    refs = _refs(coord)

    with caplog.at_level("WARNING"):
        location = establish_coord_write_location(coord.repo_root, coord.mission_dir_name, _KIND, owned=None)

    assert location.establishment is Establishment.RESTORED_FROM_BRANCH
    assert (coord.coord_mission_dir / _ARTIFACT).read_text(encoding="utf-8") == _CONTENT
    assert any("missing from worktree" in record.message for record in caplog.records)
    assert _refs(coord) == refs


def test_second_call_never_restores_over_what_was_written_since(tmp_path: Path) -> None:
    coord = make_prefix_coord_mission(tmp_path, MissionTopology.COORD, worktree="empty")
    _commit_artifact_on_coordination(coord)
    shutil.rmtree(coord.coord_mission_dir)
    location = establish_coord_write_location(coord.repo_root, coord.mission_dir_name, _KIND, owned=None)
    (location.path / _ARTIFACT).write_text("edited\n", encoding="utf-8")

    second = establish_coord_write_location(coord.repo_root, coord.mission_dir_name, _KIND, owned=None)

    assert second.establishment is Establishment.NONE
    assert (second.path / _ARTIFACT).read_text(encoding="utf-8") == "edited\n"


@pytest.mark.parametrize("topology", [MissionTopology.LANES, MissionTopology.SINGLE_BRANCH])
def test_coordless_topology_is_primary_and_side_effect_free(tmp_path: Path, topology: MissionTopology) -> None:
    from specify_cli.core.mission_creation import create_mission_core
    from tests._factories import provision_test_charter
    from tests._support.git_template import clone_template

    repo = clone_template(tmp_path / "repo")
    provision_test_charter(repo)
    subprocess.run(["git", "-C", str(repo), "add", ".kittify"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-m", "chore(fixture): provision charter"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "checkout", "-b", "topic"], check=True, capture_output=True)
    create_mission_core(repo, "flat", topology=topology, target_branch="topic", allow_worktree_context=True, mission="software-dev")

    before = subprocess.run(["git", "-C", str(repo), "status", "--porcelain"], capture_output=True, text=True, check=True).stdout

    location = establish_coord_write_location(repo, "flat", _KIND, owned=None)

    assert location.surface is TopologySurface.PRIMARY
    assert location.establishment is Establishment.NONE
    assert location.coord_state_before is None
    after = subprocess.run(["git", "-C", str(repo), "status", "--porcelain"], capture_output=True, text=True, check=True).stdout
    assert before == after


def test_primary_kind_returns_primary_location_defensively(tmp_path: Path) -> None:
    coord = make_coord_mission(tmp_path, MissionTopology.COORD)

    location = establish_coord_write_location(coord.repo_root, coord.mission_dir_name, MissionArtifactKind.SPEC, owned=None)

    assert location.surface is TopologySurface.PRIMARY
    assert location.establishment is Establishment.NONE
    assert location.path == coord.root_mission_dir


# ---------------------------------------------------------------------------
# The owned arm
# ---------------------------------------------------------------------------


def test_owned_arm_translates_workspace_failure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    coord = make_prefix_coord_mission(tmp_path, MissionTopology.COORD, worktree="absent")
    owned_root = tmp_path / "owned-checkout"
    owned_mission_dir = owned_root / "kitty-specs" / coord.mission_dir_name
    owned_mission_dir.mkdir(parents=True)
    owned = mint_test_fact(
        repository_root=coord.repo_root,
        owned_root=owned_root,
        mission_dir=owned_mission_dir,
        mission_slug=coord.mission_dir_name,
        write_branch=coord.target_branch,
        topology=MissionTopology.COORD,
    )

    def _boom(owned_arg: object, mission_slug: str, mid8: str) -> None:
        raise RuntimeError("workspace unavailable")

    monkeypatch.setattr(coord_write_location, "_establish_owned_coord_workspace", _boom)

    with pytest.raises(ActionContextError) as excinfo:
        establish_coord_write_location(coord.repo_root, coord.mission_dir_name, _KIND, owned=owned)
    assert excinfo.value.code == "OWNED_COORDINATION_WORKSPACE_UNAVAILABLE"


def _owned_coord_checkout(tmp_path: Path, topology: MissionTopology = MissionTopology.COORD) -> tuple[CoordMission, Path, OwnedCheckout]:
    """A coordination Mission with an owned checkout: a real second worktree on the target branch."""
    coord = make_prefix_coord_mission(tmp_path, topology, worktree="empty")
    owned_root = tmp_path / "owned-checkout"
    subprocess.run(["git", "-C", str(coord.repo_root), "checkout", "--detach", "-q"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(coord.repo_root), "worktree", "add", "-q", str(owned_root), coord.target_branch], check=True, capture_output=True)
    owned = mint_test_fact(
        repository_root=coord.repo_root,
        owned_root=owned_root,
        mission_dir=owned_root / "kitty-specs" / coord.mission_dir_name,
        mission_slug=coord.mission_dir_name,
        write_branch=coord.target_branch,
        topology=topology,
    )
    return coord, owned_root, owned


def _show(repo: Path, ref: str, relpath: str) -> str:
    return subprocess.run(["git", "-C", str(repo), "show", f"{ref}:{relpath}"], capture_output=True, text=True, check=True).stdout


def _move_repository_root_before_the_mission(coord: CoordMission, owned: OwnedCheckout) -> None:
    """Put the repository-root checkout on a commit before the Mission, so only the owned checkout carries its ``meta.json``."""
    subprocess.run(["git", "-C", str(coord.repo_root), "clean", "-fdq", "--", "kitty-specs"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(coord.repo_root), "checkout", "--detach", "-q", "--force", coord.creation_base_sha], check=True, capture_output=True)
    assert not (coord.repo_root / "kitty-specs" / coord.mission_dir_name / "meta.json").exists()
    assert (owned.mission_dir / "meta.json").exists()


def _owned_commit(coord: CoordMission, owned: OwnedCheckout, path: Path, kind: MissionArtifactKind) -> CommitRouterResult:
    return commit_for_mission(
        coord.repo_root,
        coord.mission_dir_name,
        (path,),
        f"test({coord.mission_dir_name}): {kind.value}",
        ProtectionPolicy.resolve_for_owned(owned, coord.mission_dir_name),
        kind=kind,
        owned=owned,
    )


@pytest.mark.parametrize(("kind", "filename"), [(MissionArtifactKind.SPEC, "spec.md"), (MissionArtifactKind.FINALIZED_EXECUTION_PLAN, "plan.md")])
@pytest.mark.parametrize("topology", COORD_TOPOLOGIES)
def test_owned_primary_kind_of_a_coordination_mission_commits_on_the_owned_write_branch(
    tmp_path: Path, topology: MissionTopology, kind: MissionArtifactKind, filename: str
) -> None:
    """#8617: only a coordination-kind artifact leaves the owned checkout.

    A planning artifact of an owned coordination Mission stays on the owned write
    branch, committed in the owned checkout. Without the
    ``placement.ref != owned.write_branch`` half of
    ``_owned_routes_through_coordination`` it would reach coordination staging and
    raise ``PrimaryKindReachedCoordStagingError``.
    """
    coord, owned_root, owned = _owned_coord_checkout(tmp_path, topology)
    coordination_tip = _rev(coord.repo_root, coord.coordination_branch)
    artifact = owned.mission_dir / filename
    artifact.write_text(f"# owned {kind.value}\n", encoding="utf-8")

    result = _owned_commit(coord, owned, artifact, kind)

    assert result.status == "committed", result.diagnostic
    assert [(s.surface, s.branch, s.status) for s in result.surfaces] == [("primary", owned.write_branch, "committed")]
    assert result.commit_hash == _rev(owned_root, "HEAD") == _rev(coord.repo_root, owned.write_branch)
    assert _show(owned_root, owned.write_branch, f"kitty-specs/{coord.mission_dir_name}/{filename}") == f"# owned {kind.value}\n"
    assert _rev(coord.repo_root, coord.coordination_branch) == coordination_tip


def test_owned_checkout_commits_coordination_records_it_names_in_its_own_tree(tmp_path: Path) -> None:
    """#8617: a coordination-kind path named in the owned checkout commits on the coordination branch, and says so.

    The owned checkout is never under the repository root, so its paths are staged relative to the owned
    checkout. The repository-root checkout sits on a commit before the Mission existed (as it does on
    ``main`` while the Mission's work is on its topic branch), so only the owned checkout carries the
    Mission's ``meta.json`` and a resolution that ignored it is refused.
    """
    coord, owned_root, owned = _owned_coord_checkout(tmp_path)
    _move_repository_root_before_the_mission(coord, owned)
    write_branch_tip = _rev(owned_root, "HEAD")
    matrix = owned.mission_dir / _ARTIFACT
    matrix.write_text(_CONTENT, encoding="utf-8")

    result = _owned_commit(coord, owned, matrix, _KIND)

    assert result.status == "committed", result.surfaces
    assert [(s.surface, s.branch, s.status) for s in result.surfaces] == [("coordination", coord.coordination_branch, "committed")]
    assert result.commit_hash == _rev(coord.repo_root, coord.coordination_branch)
    assert _show(coord.repo_root, coord.coordination_branch, f"kitty-specs/{coord.mission_dir_name}/{_ARTIFACT}") == _CONTENT
    assert _rev(owned_root, "HEAD") == write_branch_tip


def test_owned_write_location_finds_the_workspace_it_materialized(tmp_path: Path) -> None:
    """#8600: an owned checkout's coordination workspace lives under ``owned.repository_root``.

    ``next`` run from the owned checkout passes that checkout as ``repo_root``. The resolver then
    materialized the workspace under the repository root but probed under ``repo_root``, read it as
    UNMATERIALIZED and raised ``unexpected coord state after materialization``, which ``next``
    reported as blocked.
    """
    coord = make_prefix_coord_mission(tmp_path, MissionTopology.COORD, worktree="absent")
    owned_root = tmp_path / "owned-checkout"
    subprocess.run(["git", "-C", str(coord.repo_root), "worktree", "add", "-q", "-b", "owned-8600", str(owned_root)], check=True, capture_output=True)
    owned_mission_dir = owned_root / "kitty-specs" / coord.mission_dir_name
    owned_mission_dir.mkdir(parents=True, exist_ok=True)
    owned = mint_test_fact(
        repository_root=coord.repo_root,
        owned_root=owned_root,
        mission_dir=owned_mission_dir,
        mission_slug=coord.mission_dir_name,
        write_branch="owned-8600",
        topology=MissionTopology.COORD,
    )

    location = establish_coord_write_location(owned_root, coord.mission_dir_name, _KIND, owned=owned)

    assert location.surface_root.resolve().is_relative_to(coord.repo_root.resolve()), location
    assert location.path.is_dir(), location


# ---------------------------------------------------------------------------
# An undeclared coordination branch on a coordination-routed topology
# (Decision plan.design.undeclared-coord-branch): it is derived, never read as PRIMARY.
# ---------------------------------------------------------------------------


def _strip_coordination_branch_keep_topology(meta_path: Path) -> None:
    meta = json.loads(meta_path.read_text())
    assert meta.get("topology"), "fixture precondition: topology must survive the strip"
    del meta["coordination_branch"]
    meta_path.write_text(json.dumps(meta))


def _strip_topology_and_branch(meta_path: Path) -> None:
    meta = json.loads(meta_path.read_text())
    meta.pop("topology", None)
    meta.pop("coordination_branch", None)
    meta_path.write_text(json.dumps(meta))


def _add_owned_worktree_on_target(coord: CoordMission, owned_root: Path) -> None:
    subprocess.run(["git", "-C", str(coord.repo_root), "checkout", "--detach", "-q"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(coord.repo_root), "worktree", "add", "-q", str(owned_root), coord.target_branch], check=True, capture_output=True)


@pytest.mark.parametrize("topology", COORD_TOPOLOGIES)
def test_undeclared_branch_derives_and_proceeds_non_owned(tmp_path: Path, topology: MissionTopology) -> None:
    """Non-owned: stored topology routes through coordination, the declared
    branch is absent, but the DERIVED canonical branch still exists in git --
    proceed exactly as if it had been declared (never PRIMARY)."""
    coord = make_prefix_coord_mission(tmp_path, topology, worktree="absent")
    _strip_coordination_branch_keep_topology(coord.root_mission_dir / "meta.json")

    location = establish_coord_write_location(coord.repo_root, coord.mission_dir_name, _KIND, owned=None)

    assert location.surface is TopologySurface.COORD


@pytest.mark.parametrize("topology", COORD_TOPOLOGIES)
def test_undeclared_branch_refuses_when_derived_branch_absent_non_owned(tmp_path: Path, topology: MissionTopology) -> None:
    """Non-owned: the derived branch does not exist in git either ->
    CoordBranchUndeclaredAndAbsent, NEVER a silent PRIMARY degrade."""
    coord = make_prefix_coord_mission(tmp_path, topology, branch_deleted=True)
    _strip_coordination_branch_keep_topology(coord.root_mission_dir / "meta.json")

    with pytest.raises(CoordBranchUndeclaredAndAbsent) as excinfo:
        establish_coord_write_location(coord.repo_root, coord.mission_dir_name, _KIND, owned=None)
    assert excinfo.value.code == "COORD_BRANCH_UNDECLARED_AND_ABSENT"
    assert excinfo.value.derived_branch == coord.coordination_branch


@pytest.mark.parametrize("topology", COORD_TOPOLOGIES)
def test_undeclared_branch_derives_and_proceeds_owned(tmp_path: Path, topology: MissionTopology) -> None:
    """Owned: BOTH the owned copy and the repository-root fallback lack
    coordination_branch (a genuinely-undeclared Mission post-B1-fallback);
    the derived branch exists -> proceed exactly as if declared."""
    coord = make_prefix_coord_mission(tmp_path, topology, worktree="absent")
    _strip_coordination_branch_keep_topology(coord.root_mission_dir / "meta.json")
    owned_root = tmp_path / "owned-checkout"
    _add_owned_worktree_on_target(coord, owned_root)
    _strip_coordination_branch_keep_topology(owned_root / "kitty-specs" / coord.mission_dir_name / "meta.json")
    owned = mint_test_fact(
        repository_root=coord.repo_root,
        owned_root=owned_root,
        mission_dir=owned_root / "kitty-specs" / coord.mission_dir_name,
        mission_slug=coord.mission_dir_name,
        write_branch=coord.target_branch,
        topology=topology,
    )

    location = establish_coord_write_location(coord.repo_root, coord.mission_dir_name, _KIND, owned=owned)

    assert location.surface is TopologySurface.COORD


@pytest.mark.parametrize("topology", COORD_TOPOLOGIES)
def test_undeclared_branch_refuses_when_derived_branch_absent_owned(tmp_path: Path, topology: MissionTopology) -> None:
    coord = make_prefix_coord_mission(tmp_path, topology, branch_deleted=True)
    _strip_coordination_branch_keep_topology(coord.root_mission_dir / "meta.json")
    owned_root = tmp_path / "owned-checkout"
    _add_owned_worktree_on_target(coord, owned_root)
    _strip_coordination_branch_keep_topology(owned_root / "kitty-specs" / coord.mission_dir_name / "meta.json")
    owned = mint_test_fact(
        repository_root=coord.repo_root,
        owned_root=owned_root,
        mission_dir=owned_root / "kitty-specs" / coord.mission_dir_name,
        mission_slug=coord.mission_dir_name,
        write_branch=coord.target_branch,
        topology=topology,
    )

    with pytest.raises(CoordBranchUndeclaredAndAbsent) as excinfo:
        establish_coord_write_location(coord.repo_root, coord.mission_dir_name, _KIND, owned=owned)
    assert excinfo.value.code == "COORD_BRANCH_UNDECLARED_AND_ABSENT"
    assert excinfo.value.derived_branch == coord.coordination_branch


def test_topology_less_legacy_meta_still_returns_primary_control(tmp_path: Path) -> None:
    """Positive control: a legacy / un-backfilled meta (no ``topology``, no
    ``coordination_branch``) is coord-LESS -- unaffected by the new gate;
    PRIMARY stays the historical answer."""
    coord = make_prefix_coord_mission(tmp_path, MissionTopology.COORD, worktree="absent")
    _strip_topology_and_branch(coord.root_mission_dir / "meta.json")

    location = establish_coord_write_location(coord.repo_root, coord.mission_dir_name, _KIND, owned=None)

    assert location.surface is TopologySurface.PRIMARY


def test_undeclared_branch_refuses_when_mid8_unresolvable(tmp_path: Path) -> None:
    """Edge case: topology routes through coordination, branch undeclared,
    and no mid8 disambiguator can even be resolved (bare slug, no mid8/
    mission_id in meta) -- still refuses, never degrades to PRIMARY."""
    coord = make_prefix_coord_mission(tmp_path, MissionTopology.COORD, worktree="absent")
    meta_path = coord.root_mission_dir / "meta.json"
    meta = json.loads(meta_path.read_text())
    del meta["coordination_branch"]
    meta.pop("mid8", None)
    meta.pop("mission_id", None)
    meta_path.write_text(json.dumps(meta))

    with pytest.raises(CoordBranchUndeclaredAndAbsent) as excinfo:
        establish_coord_write_location(coord.repo_root, coord.mission_slug, _KIND, owned=None)
    assert excinfo.value.derived_branch is None


@pytest.mark.parametrize("case", ["owned_meta_missing", "owned_meta_topologyless"])
@pytest.mark.parametrize("topology", COORD_TOPOLOGIES)
def test_owned_topology_clause_resolves_coordination_when_meta_topology_is_unavailable(tmp_path: Path, topology: MissionTopology, case: str) -> None:
    """``owned.topology`` alone (never the owned meta copy's own ``topology``
    field, which this test strips/removes) must still route an owned
    coordination-routed Mission to the coordination surface, not PRIMARY."""
    coord = make_prefix_coord_mission(tmp_path, topology, worktree="absent")
    _strip_coordination_branch_keep_topology(coord.root_mission_dir / "meta.json")
    owned_root = tmp_path / "owned-checkout"
    _add_owned_worktree_on_target(coord, owned_root)
    owned_meta_path = owned_root / "kitty-specs" / coord.mission_dir_name / "meta.json"
    if case == "owned_meta_missing":
        owned_meta_path.unlink()
    else:
        assert case == "owned_meta_topologyless"
        meta = json.loads(owned_meta_path.read_text())
        meta.pop("coordination_branch", None)
        meta.pop("topology", None)
        owned_meta_path.write_text(json.dumps(meta))
    owned = mint_test_fact(
        repository_root=coord.repo_root,
        owned_root=owned_root,
        mission_dir=owned_root / "kitty-specs" / coord.mission_dir_name,
        mission_slug=coord.mission_dir_name,
        write_branch=coord.target_branch,
        topology=topology,
    )

    location = establish_coord_write_location(coord.repo_root, coord.mission_dir_name, _KIND, owned=owned)

    assert location.surface is TopologySurface.COORD


@pytest.mark.parametrize("topology", COORD_TOPOLOGIES)
def test_owned_topology_clause_refuses_when_meta_topology_and_derived_branch_are_both_absent(tmp_path: Path, topology: MissionTopology) -> None:
    """The absent-branch twin of the test above: owned meta missing AND the
    derived branch deleted from git -> CoordBranchUndeclaredAndAbsent, still
    reached only because ``owned.topology`` (not the meta copy) carries the
    coordination-routed verdict."""
    coord = make_prefix_coord_mission(tmp_path, topology, branch_deleted=True)
    _strip_coordination_branch_keep_topology(coord.root_mission_dir / "meta.json")
    owned_root = tmp_path / "owned-checkout"
    _add_owned_worktree_on_target(coord, owned_root)
    (owned_root / "kitty-specs" / coord.mission_dir_name / "meta.json").unlink()
    owned = mint_test_fact(
        repository_root=coord.repo_root,
        owned_root=owned_root,
        mission_dir=owned_root / "kitty-specs" / coord.mission_dir_name,
        mission_slug=coord.mission_dir_name,
        write_branch=coord.target_branch,
        topology=topology,
    )

    with pytest.raises(CoordBranchUndeclaredAndAbsent) as excinfo:
        establish_coord_write_location(coord.repo_root, coord.mission_dir_name, _KIND, owned=owned)
    assert excinfo.value.code == "COORD_BRANCH_UNDECLARED_AND_ABSENT"
