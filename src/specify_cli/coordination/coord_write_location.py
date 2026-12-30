"""The coordination write location: establish it or refuse (mission coord-artifact-single-home-01M3V4BE, WP03).

The single answer to "where does a coordination-kind write go" for a coordination-routed Mission
(:func:`establish_coord_write_location`): the Mission directory in the coordination worktree,
materialized, or restored from the coordination branch, when it is not there yet. Work-package
status is not among those files: it lives in the Mission's ledger.

Every ``specify_cli`` submodule this module needs is imported inside the function that needs it, so
importing it never loads the status and coordination stack.
"""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path
from typing import NoReturn

from kernel.git import GitCommandError, tree_paths

from mission_runtime import (
    ActionContextError,
    Establishment,
    MissionArtifactKind,
    OwnedCheckout,
    OwnedRefusalCode,
    TopologySurface,
    WriteLocation,
    is_primary_artifact_kind,
    placement_seam,
    routes_through_coordination,
)
from specify_cli.core.constants import KITTY_SPECS_DIR

__all__ = [
    "CoordBranchUndeclaredAndAbsent",
    "establish_coord_write_location",
]

logger = logging.getLogger(__name__)

_COORD_BRANCH_UNDECLARED_AND_ABSENT_CODE = "COORD_BRANCH_UNDECLARED_AND_ABSENT"
_COORD_GIT_PROBE_FAILED_CODE = "COORD_GIT_PROBE_FAILED"


class CoordBranchUndeclaredAndAbsent(ActionContextError):
    """A coordination-routed topology declares no branch, and the deterministically-derived one does not exist either.

    Review cycle 2 (B1-residual, Decision ``plan.design.undeclared-coord-
    branch`` -- supersedes the plain "refuse" half of the cycle-1 B1 ruling):
    ``coordination_branch`` in ``meta.json`` is only a RECORD of the branch,
    never its source of truth -- ``CoordinationWorkspace`` / mission create
    mint it by ONE deterministic naming grammar
    (``lanes.branch_naming.coord_reconstruct_branch``). When the record is
    missing (a bootstrap window, a stale owned copy, or a caller/fixture that
    never persisted it) on a STORED topology that routes through coordination
    (``COORD`` / ``LANES_WITH_COORD``), silently degrading to the declared-
    PRIMARY write location is the exact fail-open the accessor's contract
    forbids -- so the name is derived and checked against git directly:

    - the derived branch EXISTS → the caller proceeds EXACTLY as if it had
      been declared (never raised, never reached here);
    - the derived branch does NOT exist (or no mid8 could even be resolved
      to derive one) → this refusal, BEFORE anything is written (I-SEED-4
      precedent).

    A coord-less / topology-less (legacy, un-backfilled) meta is UNCHANGED by
    this gate -- it still returns the declared-PRIMARY location (the historical
    control).
    """

    error_code = _COORD_BRANCH_UNDECLARED_AND_ABSENT_CODE

    def __init__(self, *, mission_slug: str, derived_branch: str | None) -> None:
        if derived_branch:
            detail = f"the deterministically-derived branch {derived_branch!r} does not exist in git either"
        else:
            detail = "no mid8 disambiguator could be resolved to even derive a candidate branch name"
        message = (
            f"mission {mission_slug!r} has a coordination-routed topology with no declared "
            f"'coordination_branch' in meta.json, and {detail}. Declare 'coordination_branch' "
            "in meta.json if that branch should exist, or run "
            "'spec-kitty migrate backfill-topology' to flatten this mission to a coord-less "
            "topology if it never had one."
        )
        super().__init__(self.error_code, message)
        self.mission_slug = mission_slug
        self.derived_branch = derived_branch


class _CoordGitProbeError(ActionContextError):
    """Git could not read the coordination branch, or could not restore from it.

    The branch is known to exist by then, so a git failure is an error, never "nothing there".
    """

    error_code = _COORD_GIT_PROBE_FAILED_CODE

    def __init__(self, message: str) -> None:
        super().__init__(self.error_code, message)


def _coord_tip_paths(repo_root: Path, coordination_branch: str, mission_dir_name: str) -> tuple[str, ...]:
    """The repository-relative coordination-kind files of the Mission directory at the coordination branch tip."""
    from specify_cli.coordination.coherence import is_coordination_kind_file

    prefix = f"{KITTY_SPECS_DIR}/{mission_dir_name}/"
    try:
        tip_paths = sorted(str(path) for path in tree_paths(repo_root, coordination_branch, pathspecs=(prefix,)))
    except GitCommandError as exc:
        raise _CoordGitProbeError(f"git ls-tree {coordination_branch} -- {prefix} failed: {exc}") from exc
    return tuple(path for path in tip_paths if path.startswith(prefix) and is_coordination_kind_file(path[len(prefix) :]))


def _open_mission_dir(repo_root: Path, coord_worktree: Path, coordination_branch: str, mission_dir_name: str) -> bool:
    """Make sure the Mission directory exists in *coord_worktree*; whether its files were restored from the branch tip.

    The branch carries no Mission directory until the Mission's first coordination artifact is
    committed, so an empty one is created then: git has nothing to check out. Running it again is a no-op.
    """
    mission_dir = coord_worktree / KITTY_SPECS_DIR / mission_dir_name
    if mission_dir.exists():
        return False
    paths = _coord_tip_paths(repo_root, coordination_branch, mission_dir_name)
    if paths:
        result = subprocess.run(
            ["git", "-C", str(coord_worktree), "checkout", coordination_branch, "--", *paths],
            check=False,
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            raise _CoordGitProbeError(f"git checkout {coordination_branch} -- {mission_dir_name} failed: {result.stderr.strip()}")
    mission_dir.mkdir(parents=True, exist_ok=True)
    return bool(paths)


def _primary_write_location(repo_root: Path, mission_slug: str, kind: MissionArtifactKind, owned: OwnedCheckout | None) -> WriteLocation:
    path = placement_seam(repo_root, mission_slug, owned=owned).read_dir(kind)
    checkout_root = owned.owned_root if owned is not None else repo_root
    return WriteLocation(
        path=path,
        surface_root=checkout_root,
        surface=TopologySurface.PRIMARY,
        coord_state_before=None,
        establishment=Establishment.NONE,
    )


def _coord_root(repo_root: Path, owned: OwnedCheckout | None) -> Path:
    """The root a Mission's coordination worktree lives under: ``owned.repository_root`` for an owned checkout.

    #8600: every probe of the coordination state must use this root too. Probing ``repo_root`` for an
    owned checkout read a workspace that had just been made as UNMATERIALIZED, so ``next`` refused.
    """
    return owned.repository_root if owned is not None else repo_root


def _resolve_coord_worktree_root(repo_root: Path, mission_slug: str, mid8: str, owned: OwnedCheckout | None) -> Path:
    from specify_cli.coordination.workspace import CoordinationWorkspace

    worktree: Path = CoordinationWorkspace.worktree_path(_coord_root(repo_root, owned), mission_slug, mid8)
    return worktree


def _establish_owned_coord_workspace(owned: OwnedCheckout, mission_slug: str, mid8: str) -> None:
    from runtime.next.runtime_bridge import _resolve_owned_coordination_workspace
    from specify_cli.coordination.workspace import CoordinationWorkspace

    _resolve_owned_coordination_workspace(CoordinationWorkspace, owned.repository_root, mission_slug, mid8)


def _materialize_for_write(
    repo_root: Path,
    mission_slug: str,
    mid8: str,
    coordination_branch: str,
    owned: OwnedCheckout | None,
) -> None:
    if owned is not None:
        try:
            _establish_owned_coord_workspace(owned, mission_slug, mid8)
        except Exception as exc:  # translated into the owned refusal code (C-001: no new error type)
            raise ActionContextError(
                OwnedRefusalCode.OWNED_COORDINATION_WORKSPACE_UNAVAILABLE.value,
                f"owned coordination workspace unavailable for mission {mission_slug!r}: {exc}",
            ) from exc
    else:
        from specify_cli.coordination.surface_resolver import materialize_coord_surface_for_write

        # Review cycle 2 (B1-residual): pass the ALREADY-resolved identity
        # (declared OR deterministically derived, Decision plan.design.
        # undeclared-coord-branch) explicitly rather than letting this call
        # re-derive it from meta.json a second, narrower way -- a re-derivation
        # that only sees a DECLARED branch would no-op for a genuinely
        # coordination-routed Mission whose branch is merely undeclared,
        # silently leaving the worktree UNMATERIALIZED.
        materialize_coord_surface_for_write(repo_root, mission_slug, coordination_branch=coordination_branch, mid8=mid8)


def _raise_coord_branch_deleted(
    repo_root: Path,
    mission_slug: str,
    mid8: str,
    coordination_branch: str,
    primary_candidate: Path,
) -> NoReturn:
    from specify_cli.coordination.surface_resolver import CoordinationBranchDeleted

    raise CoordinationBranchDeleted.for_mission(
        repo_root=repo_root,
        mission_slug=mission_slug,
        mid8=mid8,
        coordination_branch=coordination_branch,
        primary_candidate=primary_candidate,
    )


def _stored_topology_routes_through_coordination(meta: dict[str, object], owned: OwnedCheckout | None) -> bool:
    """Return whether this write should route through coordination, per the STORED topology.

    Review cycle 2 (B1-residual, Decision ``plan.design.undeclared-coord-
    branch``): the topology gate for an UNDECLARED ``coordination_branch`` is
    keyed on the ONE canonical predicate (:func:`routes_through_coordination`)
    over the STORED topology -- never on branch presence (SC-001, the retired
    inference B1-residual's root cause restated). The owned arm additionally
    consults ``owned.topology`` -- the fact's OWN minted topology, independent
    of whatever an (possibly stale/absent) owned meta copy says -- because a
    real owned coordination-routed Mission can mint its coordination branch
    without ever recording it in meta.json (the O8 shape, cycle-1 N1 comment).
    A topology-less / un-backfilled legacy meta (``stored_topology_from_meta``
    returns ``None``) is coord-LESS here -- the historical "declare nothing ->
    PRIMARY" control stays unchanged.
    """
    from specify_cli.missions._read_path_resolver import stored_topology_from_meta

    stored_topology = stored_topology_from_meta(meta)
    if stored_topology is not None and routes_through_coordination(stored_topology):
        return True
    return owned is not None and routes_through_coordination(owned.topology)


def _derive_branch_for_undeclared(
    repo_root: Path,
    mission_slug: str,
    meta: dict[str, object],
    mid8: str,
    owned: OwnedCheckout | None,
) -> str | None:
    """Resolve an UNDECLARED ``coordination_branch`` without ever degrading a coord-routed topology to PRIMARY.

    Review cycle 2 (B1-residual, Decision ``plan.design.undeclared-coord-
    branch`` -- supersedes the plain "refuse" half of the cycle-1 B1 ruling).
    ``meta.json``'s ``coordination_branch`` is only a RECORD; the branch itself
    is minted by the ONE deterministic naming grammar
    (:func:`~specify_cli.lanes.branch_naming.coord_reconstruct_branch`, the
    SAME naming :class:`~specify_cli.coordination.workspace.CoordinationWorkspace`
    uses). When the record is missing this derives the name a second way and
    checks git directly BEFORE ever falling back to PRIMARY.

    Returns:
        ``None`` when the stored topology is coord-LESS (legacy / topology-
        less meta, or a genuinely coord-less stored shape) -- the caller takes
        the historical "declare nothing -> PRIMARY" leg, UNCHANGED.

        The derived branch name when the topology routes through coordination
        AND that branch exists in git -- the caller proceeds EXACTLY as if it
        had been declared.

    Raises:
        CoordBranchUndeclaredAndAbsent: when the topology routes through
            coordination and the derived branch does not exist (or no mid8
            could even be resolved to derive one) -- NEVER degrades to
            PRIMARY for a coordination-routed topology.
    """
    if not _stored_topology_routes_through_coordination(meta, owned):
        return None
    if not mid8:
        raise CoordBranchUndeclaredAndAbsent(mission_slug=mission_slug, derived_branch=None)
    from specify_cli.coordination.surface_resolver import _coord_branch_exists
    from specify_cli.lanes.branch_naming import coord_reconstruct_branch

    # ``coord_reconstruct_branch`` is typed ``-> str`` but the
    # ``follow_imports=skip`` boundary on ``specify_cli.*`` widens it to
    # ``Any``; bind explicitly so the declared return narrows back (the same
    # pattern ``resolution.py``'s ``primary_dir: Path = resolve_planning_
    # read_dir(...)`` already uses for the same mypy-config artifact).
    derived_branch: str = coord_reconstruct_branch(mission_slug, mid8=mid8)
    if not _coord_branch_exists(repo_root, derived_branch):
        raise CoordBranchUndeclaredAndAbsent(mission_slug=mission_slug, derived_branch=derived_branch)
    return derived_branch


def establish_coord_write_location(
    repo_root: Path,
    mission_slug: str,
    kind: MissionArtifactKind,
    *,
    owned: OwnedCheckout | None = None,
) -> WriteLocation:
    """Resolve, materialize, restore or refuse the write location for a COORD write.

    See ``contracts/write-location-accessor.md``. Absorbs the coordination
    write gate (research D22): the old refusal for an ``UNMATERIALIZED``
    local-head coordination branch that already carries committed content is
    replaced by materializing and letting the state machine below decide.

    A non-owned caller may pass a lane worktree as ``repo_root``.
    :meth:`PlacementSeam.read_dir` re-anchors that checkout to the main
    repository. This function does the same before it composes the
    coordination worktree, so a lane caller cannot grow a second
    coordination home under the lane checkout.
    """
    if owned is None:
        from specify_cli.core.paths import get_main_repo_root

        repo_root = get_main_repo_root(repo_root)
    if is_primary_artifact_kind(kind):
        return _primary_write_location(repo_root, mission_slug, kind, owned)

    from specify_cli.coordination.surface_resolver import resolve_declared_mid8
    from specify_cli.missions._read_path_resolver import (
        CoordState,
        coord_feature_dir,
        probe_coord_state,
        read_primary_meta,
    )

    # <owned>-aware meta read (declared out-of-map fix, coord-artifact-single-
    # home-01M3V4BE WP09): ``read_primary_meta`` composes
    # ``repo_root/KITTY_SPECS_DIR/<slug>`` directly and is NOT owned-aware --
    # for an owned Mission, ``meta.json`` lives at ``owned.mission_dir`` (the
    # owned checkout P), never under the real repository root R. Reading the
    # wrong (empty) location silently found no ``coordination_branch``,
    # degrading EVERY owned coordination-kind write to the declared-PRIMARY
    # fallback regardless of the Mission's real (coordination-routed)
    # topology -- latent since this function shipped, surfaced by WP09's
    # migration of ``DecisionGitLog``'s owned arm onto this accessor (the
    # prior inline ladder had its OWN owned-aware identity read and never
    # reached this function for an owned caller at all). ``root_mission_dir``
    # (needed either way, below) IS the owned-aware primary dir
    # ``placement_seam`` already resolves correctly for both arms --
    # resolved once, here, and reused for the meta read on the owned arm
    # instead of a second, owned-blind resolution.
    root_mission_dir = placement_seam(repo_root, mission_slug, owned=owned).read_dir(MissionArtifactKind.PRIMARY_METADATA)
    if owned is not None:
        from specify_cli.core.paths import load_meta_fail_closed

        meta = load_meta_fail_closed(root_mission_dir) or {}
        if not meta.get("coordination_branch"):
            # Fallback (review cycle 1, B1): an owned fact's own PRIMARY dir
            # may legitimately carry no ``meta.json`` yet, or one that has not
            # been copied/kept in sync with the declaring repository-root
            # checkout (a bootstrap window, or a caller/fixture that never
            # populated the owned copy) -- while the REAL repository-root
            # checkout already declares ``coordination_branch`` for this
            # Mission. Silently treating the owned-aware miss as "this Mission
            # is coord-less" (the regression the owned-aware read above fixed
            # a different way introduced) is a fail-open the accessor's
            # contract forbids: a caller whose coordination workspace is
            # genuinely unavailable must see that refusal, not a quiet
            # PRIMARY write. Trying the repository-root meta.json ONLY when
            # the owned-aware read found nothing keeps the owned read
            # authoritative (an owned copy that DOES declare the branch is
            # never second-guessed) while still discovering a real
            # coordination-routed Mission whose owned copy is merely stale/
            # absent, so materialization (and its own failure propagation,
            # `test_owned_arm_translates_workspace_failure`) is still
            # attempted instead of degraded past.
            fallback_meta, _ = read_primary_meta(owned.repository_root, mission_slug)
            if fallback_meta.get("coordination_branch"):
                meta = fallback_meta
    else:
        meta, _declares_coordination = read_primary_meta(repo_root, mission_slug)
    raw_branch = meta.get("coordination_branch")
    coordination_branch = str(raw_branch) if raw_branch else None
    mid8 = resolve_declared_mid8(meta, mission_slug)
    if coordination_branch is None:
        coordination_branch = _derive_branch_for_undeclared(repo_root, mission_slug, meta, mid8, owned)
        if coordination_branch is None:
            return _primary_write_location(repo_root, mission_slug, kind, owned)
    mission_dir_name = coord_feature_dir(repo_root, mission_slug, mid8).name

    state = probe_coord_state(_coord_root(repo_root, owned), mission_slug, mid8, coordination_branch=coordination_branch)
    coord_worktree = _resolve_coord_worktree_root(repo_root, mission_slug, mid8, owned)

    def _coord_location(surface_root: Path, establishment: Establishment) -> WriteLocation:
        return WriteLocation(
            path=surface_root / KITTY_SPECS_DIR / mission_dir_name,
            surface_root=surface_root,
            surface=TopologySurface.COORD,
            coord_state_before=state,
            establishment=establishment,
        )

    if state is CoordState.DELETED:
        _raise_coord_branch_deleted(repo_root, mission_slug, mid8, coordination_branch, root_mission_dir)
    if state is CoordState.MATERIALIZED:
        return _coord_location(coord_worktree, Establishment.NONE)
    if state is CoordState.UNMATERIALIZED:
        # Raises on failure, so what follows runs only over a worktree on the coordination branch.
        _materialize_for_write(repo_root, mission_slug, mid8, coordination_branch, owned)
        coord_worktree = _resolve_coord_worktree_root(repo_root, mission_slug, mid8, owned)
        _open_mission_dir(repo_root, coord_worktree, coordination_branch, mission_dir_name)
        return _coord_location(coord_worktree, Establishment.WORKTREE_MATERIALIZED)
    # state is EMPTY: the worktree is there and the Mission directory is not.
    restored = _open_mission_dir(repo_root, coord_worktree, coordination_branch, mission_dir_name)
    if restored:
        logger.warning(
            "coordination Mission dir missing from worktree for mission %s (branch %s); restored from branch tip.",
            mission_slug,
            coordination_branch,
        )
    return _coord_location(coord_worktree, Establishment.RESTORED_FROM_BRANCH if restored else Establishment.NONE)
