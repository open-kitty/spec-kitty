"""Live-duplicate detection over existing ``kitty-specs/`` scaffolds.

Moved verbatim from ``mission_creation.py`` (#5634). ``mission_creation`` re-exports
every name defined here. A call to a name tests patch on ``mission_creation``, or to a
function another ``mission_creation*`` module owns, goes through a lazy in-function
``from specify_cli.core import mission_creation as _mc`` import (never at module scope).
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from kernel.git import GitCommandError, tracked_paths
from specify_cli.core.constants import KITTY_SPECS_DIR
from specify_cli.core.mission_creation_decisions import (
    candidate_name_matches,
    is_abandoned,
    is_same_mission_type,
)
from specify_cli.core.paths import (
    MissionMetaReadError,
    load_meta_fail_closed,
)
from specify_cli.lanes.branch_naming import (
    strip_numeric_prefix,
)
from specify_cli.core.mission_creation_errors import MissionAlreadyExistsError


#: What a create commits beside the Mission's records.
_SCAFFOLD_TASK_FILES = frozenset({("tasks", "README.md"), ("tasks", ".gitkeep")})


def _list_mission_scaffolds(repo_root: Path) -> frozenset[str]:
    """Return the mission directory names currently under ``kitty-specs/``.

    Mirrors :func:`_list_coordination_branches`: diffing this before vs after a
    create identifies exactly the scaffold an aborted run wrote, never a
    pre-existing mission. A missing ``kitty-specs/`` yields an empty set.
    """
    specs_root = repo_root / KITTY_SPECS_DIR
    try:
        return frozenset(entry.name for entry in specs_root.iterdir() if entry.is_dir())
    except OSError:
        return frozenset()


def _existing_mission_dir(repo_root: Path, name: str) -> Path:
    """Where Mission *name*'s files are: its own worktree when that holds them (#7909), else ``kitty-specs/`` of *repo_root*."""
    from specify_cli.missions._read_path_resolver import default_mission_topic_dir

    in_root = repo_root / KITTY_SPECS_DIR / name
    try:
        held: Path | None = default_mission_topic_dir(repo_root, in_root)
    except MissionMetaReadError:
        from specify_cli.lanes.branch_naming import coord_worktree_path_for_dir

        return Path(coord_worktree_path_for_dir(repo_root, name)) / KITTY_SPECS_DIR / name
    return held if held is not None else in_root


def _minted_mission_branch_is_live(repo_root: Path, meta: dict[str, object]) -> bool:
    """True when *meta* records a minted ``mission_branch`` that exists in *repo_root* (#5726)."""
    from specify_cli.core import mission_creation as _mc

    mission_branch = meta.get("mission_branch")
    if not isinstance(mission_branch, str) or not mission_branch:
        return False
    return bool(_mc._local_branch_exists(repo_root, mission_branch))


def _has_committed_documents(feature_dir: Path) -> bool:
    """Whether git tracks anything in the Mission's directory beside what the create itself put there."""
    from specify_cli.coordination.custody_recorder import mission_records_among

    try:
        tracked = [Path(*name.parts) for name in tracked_paths(feature_dir)]
    except GitCommandError:
        return True  # not established: treated as work, so the guard refuses
    return any(not mission_records_among([path]) and path.parts[-2:] not in _SCAFFOLD_TASK_FILES for path in tracked)


def _prior_mission_is_abandoned(
    repo_root: Path,
    feature_dir: Path,
    meta: dict[str, object] | None = None,
    protected_mint_applies: Callable[[], bool] | None = None,
) -> bool:
    """Classify a same-key prior mission as abandoned (#4033 research.md D-2).

    Abandoned = discarded (``meta["discarded_at"]`` stamped by
    ``mission close --discard``), OR cancelled by an operator, OR canceled (every recorded work package sits in the
    ``CANCELED`` lane), OR genesis / no lifecycle progress -- the status
    event log carries zero work-package transitions AND no document (a spec,
    or whatever its Mission Type calls its papers) was ever committed to git, i.e. the prior mission was never actually worked, so a
    re-create should just succeed with no flag (FR-003).

    The genesis facet requires BOTH signals together, not either alone: a
    prior mission with a committed spec but no work packages yet (still in
    the specify/plan phase) is real, live work -- exactly the #4033 repro
    (a same-key create run twice back to back) -- and must still be refused,
    while a bare, never-touched scaffold (spec.md left uncommitted, no WP
    ever seeded) is the common "gave up and re-ran" case and must auto-allow.
    One narrowing (#5726): when THIS create would run the protected mint
    (*protected_mint_applies*, resolved only when it decides), a prior whose
    *meta* records a minted ``mission_branch`` that still exists is LIVE. Its
    scaffold is committed on that branch, and the mint would otherwise refuse
    on the prior's own untracked ``spec.md`` with a mid8-dependent code; the
    re-run refuses MISSION_ALREADY_EXISTS instead. A re-create that does not
    mint (for example one made on the prior's mission branch) keeps FR-003.

    Fail closed (C-002): any status-log read failure means abandonment
    cannot be established, so this returns ``False`` (treated as LIVE) and
    the guard refuses rather than silently allowing a duplicate.
    """
    from specify_cli.status import StoreError, cancelled_mission_refusal, ends_unlanded, materialize_snapshot, recorded_standing

    if meta is not None and meta.get("discarded_at"):
        return True  # `mission close --discard` stamped the mission: explicitly abandoned

    try:
        if cancelled_mission_refusal(feature_dir) is not None:
            return True
        snapshot = materialize_snapshot(feature_dir)
    except StoreError:
        return False

    standings = [recorded_standing(row) for row in snapshot.work_packages.values()]
    all_given_up = bool(standings) and all(standing is not None and ends_unlanded(standing) for standing in standings)
    verdict = is_abandoned(all_given_up=all_given_up, event_count=snapshot.event_count, spec_tracked=None)
    if verdict is None:
        # genesis candidate: committed documents decide, probed only now.
        spec_tracked = _has_committed_documents(feature_dir)
        branch_live = (
            meta is not None
            and protected_mint_applies is not None
            and not spec_tracked
            and _minted_mission_branch_is_live(repo_root, meta)
            and protected_mint_applies()
        )
        verdict = is_abandoned(
            all_given_up=all_given_up,
            event_count=snapshot.event_count,
            spec_tracked=spec_tracked,
            mission_branch_live=branch_live,
        )
    return verdict is True


def _find_live_duplicate_mission(
    repo_root: Path,
    *,
    mission_slug: str,
    mission_type: str,
    protected_mint_applies: Callable[[], bool] | None = None,
) -> tuple[str, str] | None:
    """Find a live same-key prior mission, if any (#4033 idempotency guard).

    Duplicate key = same base ``mission_slug`` (mid8 stripped, FR-001) AND
    same ``mission_type`` read from the candidate's ``meta.json``. A
    ``research`` and a ``software-dev`` mission sharing a name are not a
    duplicate (edge case in spec.md).

    Returns ``(dir_name, mid8)`` for the first live match, or ``None`` when
    no same-key prior mission exists or every one is abandoned (see
    :func:`_prior_mission_is_abandoned`, which receives
    *protected_mint_applies*).

    Fail closed (C-002): a same-slug candidate whose ``meta.json`` is
    missing or corrupt is treated as LIVE -- its type/abandonment cannot be
    established, so refusing is the safe default. An explicit
    ``--allow-duplicate`` always overrides this guard regardless.
    """
    from specify_cli.missions._read_path_resolver import coord_worktree_mission_names

    base_slug = strip_numeric_prefix(mission_slug)

    for name in sorted({*_list_mission_scaffolds(repo_root), *coord_worktree_mission_names(repo_root)}):
        matches, candidate_mid8 = candidate_name_matches(name, base_slug)
        if not matches:
            continue
        candidate_dir = _existing_mission_dir(repo_root, name)

        try:
            candidate_meta = load_meta_fail_closed(candidate_dir)
        except MissionMetaReadError:
            return (name, candidate_mid8)  # fail closed: unreadable meta.json
        if candidate_meta is None:
            return (name, candidate_mid8)  # fail closed: missing meta.json

        if not is_same_mission_type(candidate_meta, mission_type):
            continue  # different mission_type: not a duplicate key

        if not candidate_mid8:
            candidate_mid8 = str(candidate_meta.get("mid8") or "")

        if _prior_mission_is_abandoned(repo_root, candidate_dir, candidate_meta, protected_mint_applies):
            continue  # abandoned prior: auto-allow (FR-003), no flag needed

        return (name, candidate_mid8)

    return None


def _refuse_live_duplicate(
    write_root: Path,
    mission_slug: str,
    mission: str,
    allow_duplicate: bool,
    protected_mint_applies: Callable[[], bool] | None = None,
) -> None:
    """Idempotency guard (#4033, FR-001..004, C-001, C-002).

    Section 2.5 of the pre-decomposition body (T051): refuse a same-key (same
    base ``mission_slug`` AND same ``mission_type``) LIVE prior mission HERE
    -- before any scaffold/branch write (NFR-002: no orphan scaffold on
    refusal). "Live" excludes abandoned priors (canceled, genesis / no
    lifecycle progress and no document committed, see
    :func:`_prior_mission_is_abandoned`), so the common gave-up-and-re-ran
    path just works with no flag (FR-003). *protected_mint_applies* (#5726)
    says whether this create will run the protected mint; see
    :func:`_prior_mission_is_abandoned`.
    """
    if allow_duplicate:
        return
    duplicate = _find_live_duplicate_mission(
        write_root,
        mission_slug=mission_slug,
        mission_type=mission,
        protected_mint_applies=protected_mint_applies,
    )
    if duplicate is None:
        return
    duplicate_dir_name, duplicate_mid8 = duplicate
    raise MissionAlreadyExistsError(
        f"A mission named '{strip_numeric_prefix(mission_slug)}' already exists and is not "
        f"abandoned: {duplicate_dir_name} (mid8 {duplicate_mid8}). It records type '{mission}', "
        "or a type that cannot be established (none recorded, or an unreadable meta.json). "
        "Refusing to silently create a duplicate (#4033).\n\n"
        "Running this create again helps only when the prior mission was never worked: "
        "nothing recorded for a work package and no document committed. To give it up, run "
        f'`spec-kitty mission cancel {duplicate_dir_name} --reason "..."` and create again.\n\n'
        "To deliberately create a second mission with the same name, "
        "pass --allow-duplicate (create_mission_core(allow_duplicate=True)"
        " for programmatic callers)."
    )
