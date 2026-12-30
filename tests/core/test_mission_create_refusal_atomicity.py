"""A refused Mission create leaves every repository it could touch exactly as it found it.

One parametrized test over the create refusals: each cell arranges a real
repository (real refs, real worktrees, real config, no patches), reads
:func:`observe_state` for every repository in reach, makes the refused call and
reads it again. Branches, worktrees, HEAD and ``git status`` per checkout, the
Mission directories, the status logs and the commits each branch gained must be
unchanged. The refusal itself is identified by its exception type and, where it
carries one, its error code; its wording is pinned elsewhere.

Cells whose refusal is today only asserted to raise (detached HEAD, owned-root
mismatch, worktree context, invalid slug) and cells asserted only in part (no
scaffold, or the branch only) are the reason this test exists; a few cells that
already have a full check elsewhere ride along because they cost one line each.

The last two tests are not a refusal but a failure: a real ``pre-commit`` hook
rejects the scaffold commit after the Mission branch was minted. The restored
checkout and the deleted minted branch are pinned; that nothing at all is left
behind is the red-first ``p0_repro`` of open P0 #8646 (the scaffold stays, naming
the deleted branch).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from mission_runtime import MissionTopology
from specify_cli.core.mission_creation import (
    MissionAlreadyExistsError,
    MissionCreationError,
    MissionCreationResult,
    ProtectedMintRefusedError,
    ScaffoldCommitFailedError,
    _create_mission_core_failure_atomic,
    create_mission_core,
)
from specify_cli.core.owned_mission import resolve_owned_create_root
from specify_cli.git.protection_policy import ProtectionConfigError
from specify_cli.lanes.branch_naming import mission_branch_name
from specify_cli.meta_keys import TopologySource
from tests._factories import provision_test_charter
from tests.core._mission_create_repo import (
    PRIMARY_BRANCH,
    branch_tips,
    build_repo,
    commit_kittify,
    git,
    observe_state,
)

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

_MISSION_TYPE = "software-dev"
_PROTECTED = (PRIMARY_BRANCH,)
_FIXED_MISSION_ID = "01ARZ3NDEKTSV4RRFFQ69G5FAV"


@dataclass(frozen=True)
class Arranged:
    """A refused create ready to run: the call, the repositories in reach, the expected refusal."""

    call: Callable[[], MissionCreationResult]
    repos: tuple[Path, ...]
    raises: type[Exception] = MissionCreationError
    error_code: str | None = None
    detail: str | None = None


@dataclass(frozen=True)
class Cell:
    id: str
    arrange: Callable[[Path, pytest.MonkeyPatch], Arranged]
    marks: tuple[pytest.MarkDecorator, ...] = field(default=())


def _core(repo: Path, slug: str, topology: MissionTopology, **kwargs: Any) -> Callable[[], MissionCreationResult]:
    kwargs.setdefault("allow_worktree_context", True)
    return lambda: create_mission_core(repo, slug, topology=topology, mission=_MISSION_TYPE, **kwargs)


def _protected_main(root: Path) -> Path:
    return build_repo(root, target=PRIMARY_BRANCH, protected=_PROTECTED)


# --- refusals asserted elsewhere only to raise --------------------------------------------


def _detached_head(root: Path, _mp: pytest.MonkeyPatch) -> Arranged:
    repo = build_repo(root)
    git(repo, "checkout", "--detach")
    return Arranged(_core(repo, "atomic-detached", MissionTopology.LANES), (repo,), detail="detached HEAD")


def _owned_root_mismatch(root: Path, _mp: pytest.MonkeyPatch) -> Arranged:
    repo = build_repo(root)
    owned_path = root / "owned"
    git(repo, "worktree", "add", str(owned_path), "-b", "owned-topic")
    owned = resolve_owned_create_root(repo.resolve(), owned_path)
    other = build_repo(root / "other")
    call = _core(other, "atomic-owned-mismatch", MissionTopology.SINGLE_BRANCH, owned_create_root=owned)
    return Arranged(call, (repo, other), detail="repository root mismatch")


def _worktree_context(root: Path, monkeypatch: pytest.MonkeyPatch) -> Arranged:
    repo = build_repo(root)
    linked = root / "linked"
    git(repo, "worktree", "add", str(linked), "-b", "linked-topic")
    monkeypatch.chdir(linked)
    call = _core(repo, "atomic-worktree-context", MissionTopology.LANES, allow_worktree_context=False)
    return Arranged(call, (repo,))


def _invalid_slug(root: Path, _mp: pytest.MonkeyPatch) -> Arranged:
    repo = build_repo(root)
    return Arranged(_core(repo, "Not_Kebab", MissionTopology.LANES), (repo,), detail="kebab-case")


# --- refusals asserted elsewhere in part --------------------------------------------------


def _write_checkout_dirty(root: Path, _mp: pytest.MonkeyPatch) -> Arranged:
    repo = _protected_main(root)
    (repo / "stray.txt").write_text("operator work\n", encoding="utf-8")
    call = _core(repo, "atomic-dirty", MissionTopology.SINGLE_BRANCH)
    return Arranged(call, (repo,), raises=ProtectedMintRefusedError, error_code="WRITE_CHECKOUT_DIRTY")


def _mission_branch_exists(root: Path, _mp: pytest.MonkeyPatch) -> Arranged:
    repo = _protected_main(root)
    slug = "atomic-branch-exists"
    git(repo, "branch", mission_branch_name(slug, mission_id=_FIXED_MISSION_ID), PRIMARY_BRANCH)

    def call() -> MissionCreationResult:
        # The private identity input fixes the minted name so the collision can be planted (no patch).
        return _create_mission_core_failure_atomic(
            repo,
            slug,
            _mission_id=_FIXED_MISSION_ID,
            topology=MissionTopology.SINGLE_BRANCH,
            allow_worktree_context=True,
            mission=_MISSION_TYPE,
        )

    return Arranged(call, (repo,), raises=ProtectedMintRefusedError, error_code="MISSION_BRANCH_EXISTS")


def _protected_target_without_commit(root: Path, _mp: pytest.MonkeyPatch) -> Arranged:
    repo = build_repo(root, protected=(PRIMARY_BRANCH, "release"))
    call = _core(repo, "atomic-no-commit", MissionTopology.SINGLE_BRANCH, target_branch="release")
    return Arranged(call, (repo,), raises=ProtectedMintRefusedError, detail="has no commit")


def _lanes_protected_target(root: Path, _mp: pytest.MonkeyPatch) -> Arranged:
    repo = _protected_main(root)
    call = _core(repo, "atomic-lanes-protected", MissionTopology.LANES, target_branch=PRIMARY_BRANCH)
    return Arranged(call, (repo,), error_code="LANES_PROTECTED_TARGET_REFUSED")


def _unborn_head(root: Path, _mp: pytest.MonkeyPatch) -> Arranged:
    repo = root / "repo"
    repo.mkdir(parents=True)
    git(repo, "init", "-b", PRIMARY_BRANCH)
    provision_test_charter(repo)
    return Arranged(_core(repo, "atomic-unborn", MissionTopology.LANES), (repo,), detail="no commits yet")


def _commit_to_target(topology: MissionTopology) -> Callable[[Path, pytest.MonkeyPatch], Arranged]:
    def arrange(root: Path, _mp: pytest.MonkeyPatch) -> Arranged:
        repo = build_repo(root)
        call = _core(repo, f"atomic-ctt-{topology.value.replace('_', '-')}", topology, commit_to_target=True)
        return Arranged(call, (repo,), detail="single_branch")

    return arrange


# --- refusals with a full check elsewhere (cheap to include) ------------------------------


def _live_duplicate(root: Path, _mp: pytest.MonkeyPatch) -> Arranged:
    repo = build_repo(root)
    slug = "atomic-duplicate"
    first = create_mission_core(repo, slug, topology=MissionTopology.LANES, allow_worktree_context=True, mission=_MISSION_TYPE)
    git(repo, "add", str(first.feature_dir / "spec.md"))
    git(repo, "commit", "-m", "chore(fixture): commit the prior spec")
    return Arranged(_core(repo, slug, MissionTopology.LANES), (repo,), raises=MissionAlreadyExistsError)


def _protection_config_invalid_yaml(root: Path, _mp: pytest.MonkeyPatch) -> Arranged:
    repo = build_repo(root)
    config = repo / ".kittify" / "config.yaml"
    config.write_text((config.read_text(encoding="utf-8") if config.exists() else "") + "\nprotection: [unclosed\n", encoding="utf-8")
    commit_kittify(repo, "chore(fixture): break the config")
    return Arranged(_core(repo, "atomic-bad-config", MissionTopology.SINGLE_BRANCH), (repo,), raises=ProtectionConfigError)


_CELLS = (
    Cell("detached_head", _detached_head),
    Cell("owned_root_mismatch", _owned_root_mismatch),
    Cell("worktree_context_without_allow_flag", _worktree_context),
    Cell("invalid_slug", _invalid_slug),
    Cell("write_checkout_dirty", _write_checkout_dirty),
    Cell("mission_branch_exists", _mission_branch_exists),
    Cell("protected_target_without_commit", _protected_target_without_commit),
    Cell("lanes_protected_target", _lanes_protected_target),
    Cell("unborn_head", _unborn_head),
    Cell("commit_to_target_with_lanes", _commit_to_target(MissionTopology.LANES)),
    Cell("commit_to_target_with_coord", _commit_to_target(MissionTopology.COORD)),
    Cell("mission_already_exists", _live_duplicate),
    Cell("protection_config_invalid_yaml", _protection_config_invalid_yaml),
)


@pytest.mark.parametrize("cell", [pytest.param(c, id=c.id, marks=c.marks) for c in _CELLS])
def test_a_refused_create_leaves_every_repository_in_reach_unchanged(cell: Cell, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    arranged = cell.arrange(tmp_path, monkeypatch)
    tips = {repo: branch_tips(repo) for repo in arranged.repos}
    before = {repo: observe_state(repo, base_tips=tips[repo]) for repo in arranged.repos}

    with pytest.raises(arranged.raises) as refused:
        arranged.call()

    if arranged.error_code is not None:
        assert getattr(refused.value, "error_code", None) == arranged.error_code
    if arranged.detail is not None:
        assert arranged.detail in str(refused.value)
    for repo in arranged.repos:
        assert observe_state(repo, base_tips=tips[repo]) == before[repo], f"{repo.name} changed"


# --- a create that fails after the protected mint (a real hook, not a refusal) ------------


def _add_rejecting_hook(repo: Path) -> Path:
    """Give *repo* a real ``pre-commit`` hook that rejects every commit (no patch)."""
    hooks = Path(git(repo, "rev-parse", "--git-path", "hooks").strip())
    hook = (hooks if hooks.is_absolute() else repo / hooks) / "pre-commit"
    hook.parent.mkdir(parents=True, exist_ok=True)
    hook.write_text("#!/bin/sh\necho 'fixture hook: commit refused' >&2\nexit 1\n", encoding="utf-8")
    hook.chmod(0o755)
    return repo


def _hook_rejected_mint(repo: Path, **create_kwargs: Any) -> tuple[dict[str, str], dict[str, Any]]:
    _add_rejecting_hook(repo)
    tips = branch_tips(repo)
    before = observe_state(repo, base_tips=tips)
    with pytest.raises(ScaffoldCommitFailedError, match="fixture hook: commit refused"):
        _core(repo, "atomic-hook-mint", MissionTopology.SINGLE_BRANCH, **create_kwargs)()
    return tips, before


def test_a_hook_rejected_protected_mint_restores_the_checkout_and_deletes_the_minted_branch(tmp_path: Path) -> None:
    """What holds today: back on the target at its tip, the minted Mission branch gone."""
    repo = _protected_main(tmp_path)
    tips, before = _hook_rejected_mint(repo)

    after = observe_state(repo, base_tips=tips)
    assert after["branches"] == before["branches"] == [PRIMARY_BRANCH]
    assert after["head"] == before["head"]
    assert after["worktrees"] == before["worktrees"]
    assert after["new_commits"] == {}


@pytest.mark.p0_repro(issue=8646)
@pytest.mark.parametrize(
    ("build", "create_kwargs"),
    [
        pytest.param(_protected_main, {}, id="protected_target"),
        # What ``agent mission create`` without ``--topology`` passes, on an unprotected topic branch.
        pytest.param(build_repo, {"topology_source": TopologySource.DEFAULT}, id="default_create_unprotected"),
    ],
)
def test_a_hook_rejected_mint_leaves_nothing_behind(build: Callable[[Path], Path], create_kwargs: dict[str, Any], tmp_path: Path) -> None:
    """Intentional red-first P0 reproduction of #8646; it fails until the bug is fixed.

    The rollback deletes the minted Mission branch but leaves the untracked
    scaffold whose ``meta.json`` names it.
    """
    repo = build(tmp_path)
    tips, before = _hook_rejected_mint(repo, **create_kwargs)

    assert observe_state(repo, base_tips=tips) == before
