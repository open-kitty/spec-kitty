"""The Mission write lock (#5819).

A Mission's ledger and its planning files are written by several actors in
parallel. This module is the single way a writer takes the lock that
serialises those writes.

* :func:`mission_lock_key` is the ONE key every per-Mission lock door takes: the
  Mission directory name, or the coordination directory name ``<slug>-<mid8>`` for a
  coordination-routed Mission, so the primary and coordination directories of one
  Mission lock one file (mission-writer-followups plan D1, A1-A4).
* :func:`mission_write_lock` is :func:`~specify_cli.status.locking.feature_status_lock`
  keyed on :func:`mission_lock_key`, re-entrant per thread.
* :func:`locked_rewrite_text` is a locked read-modify-write whose transform
  never sees a stale read.

Design: ``kitty-specs/concurrent-mission-writers-01M4BT23/plan.md`` (D1 and
amendments A1-A3).
"""

from __future__ import annotations

import logging
import os
import threading
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from kernel.atomic import atomic_write
from specify_cli.core.constants import KITTY_SPECS_DIR
from specify_cli.lanes.branch_naming import MissionLockKeyUnresolved, coordination_lock_dir_name, mission_lock_dir_name
from specify_cli.mission_metadata import load_meta_or_empty
from specify_cli.missions._read_path_resolver import literal_primary_meta
from specify_cli.status.locking import (
    BOUNDED_STATUS_LOCK_TIMEOUT_SECONDS,
    feature_status_lock,
)
from specify_cli.workspace.root_resolver import resolve_status_lock_root

__all__ = [
    "MISSION_WRITE_LOCK_TIMEOUT_SECONDS",
    "locked_rewrite_text",
    "mission_lock_key",
    "registered_hold",
    "transaction_lock_key",
    "mission_write_lock",
]

logger = logging.getLogger(__name__)

#: Default bound for a Mission write lock take (reuses the shared 10 s bound; plan A1).
MISSION_WRITE_LOCK_TIMEOUT_SECONDS: float = BOUNDED_STATUS_LOCK_TIMEOUT_SECONDS

_held_state = threading.local()


def _held_keys() -> dict[tuple[str, str], str]:
    """Per-thread map ``(lock root, directory name) -> lock key`` of the Mission locks this thread holds."""
    held: dict[tuple[str, str], str] | None = getattr(_held_state, "keys", None)
    if held is None:
        held = {}
        _held_state.keys = held
    return held


def _is_coordination_routed(meta: Mapping[str, object]) -> bool:
    branch = meta.get("coordination_branch")
    return isinstance(branch, str) and bool(branch.strip())


def _optional_text(value: object) -> str | None:
    return value if isinstance(value, str) and value else None


def _lock_name_from_meta(meta: Mapping[str, object], primary_name: str) -> str | None:
    """The coordination lock key *meta* records, or ``None`` when the Mission is not coordination-routed."""
    if not _is_coordination_routed(meta):
        return None
    return coordination_lock_dir_name(
        _optional_text(meta.get("mission_slug")) or primary_name,
        mission_id=_optional_text(meta.get("mission_id")),
        mid8=_optional_text(meta.get("mid8")),
        coordination_branch=str(meta["coordination_branch"]).strip(),
    )


def _lock_name_for_ad_hoc_dir(feature_dir: Path) -> str:
    """A directory outside ``kitty-specs/``: its own ``meta.json`` is the only record there is."""
    return _lock_name_from_meta(load_meta_or_empty(feature_dir), feature_dir.name) or feature_dir.name


def _primary_meta(root: Path, name: str) -> Mapping[str, object]:
    """The canonical primary ``meta.json`` of *name* under *root*.

    A *root* whose ``.git`` is a directory (a repository root checkout, e.g. the ``repository_root`` an
    owned-checkout caller passes) is read directly: it cannot be a lane worktree, and that caller must not
    resolve a main repo root. Any other root goes through the read-path resolver's primary-directory leaf,
    which follows a worktree's ``.git`` pointer to the main checkout (plan A4). When the main checkout records
    nothing for *name* (an owned linked worktree whose Mission exists only in its own checkout), the
    checkout's own copy is the only record there is, so the transaction and every door read the same one.
    """
    if not _is_single_segment(name):
        return {}
    # ``load_meta_or_empty`` / ``literal_primary_meta`` widen to ``Any`` (``follow_imports=skip``); bind them.
    own: Mapping[str, object] = load_meta_or_empty(root / KITTY_SPECS_DIR / name)
    if (root / ".git").is_dir():
        return own
    canonical: Mapping[str, object] = literal_primary_meta(root, name)
    return canonical or own


def _is_single_segment(name: str) -> bool:
    return name not in {"", ".", ".."} and Path(name).name == name


def _lock_name_for_dir(feature_dir: Path, root: Path) -> str:
    """The lock key of the Mission whose primary or coordination directory is *feature_dir*.

    The primary ``meta.json`` is read through the read-path resolver's primary-directory leaf, which resolves a
    worktree's ``.git`` pointer to the main checkout, so a lane worktree's copy never decides (plan A4). A coordination
    directory is named by the key itself, so a directory whose canonical
    primary ``meta.json`` does not route through coordination is keyed on its own name.
    """
    name = feature_dir.name
    if feature_dir.parent.name != KITTY_SPECS_DIR:
        return _lock_name_for_ad_hoc_dir(feature_dir)
    return _lock_name_from_meta(_primary_meta(root, name), name) or name


def transaction_lock_key(repo_root: Path, mission_slug: str, mid8: str) -> str:
    """The Mission write-lock key ``BookkeepingTransaction`` takes: the door's routing decision, not its own.

    When the canonical primary ``meta.json`` of ``kitty-specs/<mission_slug>/`` exists the key is
    the one :func:`mission_lock_key` returns for that directory (the coordination name only for a
    coordination-routed Mission, the directory name otherwise), so the transaction and every
    door can never diverge (plan A1). When the slug names no recorded Mission, *mid8* composes the
    coordination directory name (the bare slug without one, never ``<slug>-``).
    """
    meta = _primary_meta(repo_root, mission_slug)
    if not meta:
        return mission_lock_dir_name(mission_slug, mid8=mid8)
    return _lock_name_from_meta(meta, mission_slug) or mission_slug


def mission_lock_key(feature_dir: Path, *, repo_root: Path | None = None, ignore_held: bool = False) -> str:
    """The lock key of the Mission that owns *feature_dir*: one key for every directory of one Mission.

    Pure and Git-free. A coordination-routed Mission (``coordination_branch`` recorded in
    its canonical primary ``meta.json``, never a lane worktree's copy) is keyed on its
    coordination directory name ``<slug>-<mid8>``, whichever of its directories is passed:
    the primary directory (``060-test``) and the coordination directory
    (``060-test-01COORD0``) resolve one key, the one ``BookkeepingTransaction`` takes. Every
    other Mission is keyed on ``feature_dir.name``.

    While the calling thread holds a Mission lock, a nested call for the same Mission returns
    the held key, so a writer that changes ``coordination_branch`` or ``mid8`` inside the hold
    never takes a second lock. *ignore_held* skips that lookup and returns the key the Mission's
    ``meta.json`` records **now**; it exists for :func:`extend_mission_write_lock_to_moved_key`
    alone (#5974), the one caller that must see a key a meta write moved inside its own hold.

    Raises:
        MissionLockKeyUnresolved: the Mission is coordination-routed but no mid8 resolves.
    """
    root = resolve_status_lock_root(feature_dir, repo_root)
    held = None if ignore_held else _held_keys().get((os.path.realpath(root), feature_dir.name))
    if held is not None:
        return held
    return _lock_name_for_dir(feature_dir, root)


@contextmanager
def registered_hold(root: Path, directory_name: str, key: str) -> Iterator[None]:
    """Record that this thread holds *key* for *directory_name* (and for a directory named *key*) until exit."""
    held = _held_keys()
    slots = [(os.path.realpath(root), directory_name), (os.path.realpath(root), key)]
    previous = {slot: held.get(slot) for slot in slots}
    for slot in slots:
        held.setdefault(slot, key)
    try:
        yield
    finally:
        for slot, before in previous.items():
            if before is None:
                held.pop(slot, None)
            else:
                held[slot] = before


_MID8_SUFFIX_LENGTH = 9  # "-" plus the eight-character mid8


def _primary_alias(root: Path, key: str) -> str | None:
    """The primary directory name whose Mission is keyed *key*, when *key* is a coordination name (plan A4).

    A hold taken through the coordination-named directory (``mission_write_lock_dir``) must also be found by a
    nested lock taken through the primary directory after the Mission's meta changed inside the hold.
    """
    if len(key) <= _MID8_SUFFIX_LENGTH or key[-_MID8_SUFFIX_LENGTH] != "-":
        return None
    candidate = key[:-_MID8_SUFFIX_LENGTH]
    return candidate if _lock_name_from_meta(_primary_meta(root, candidate), candidate) == key else None


@contextmanager
def mission_write_lock(
    feature_dir: Path,
    *,
    repo_root: Path | None = None,
    timeout: float = MISSION_WRITE_LOCK_TIMEOUT_SECONDS,
    fallback_to_dir_name: bool = False,
    birth: bool = False,
) -> Iterator[Path]:
    """Hold the Mission write lock for *feature_dir*; re-entrant per thread.

    The lock is keyed on :func:`mission_lock_key` under the git common dir of the
    canonical repo root, so every writer of the same Mission converges on one lock file,
    whichever of the Mission's directories it holds. The key is resolved before the lock
    is entered. A timeout raises
    :class:`~specify_cli.status.locking.FeatureStatusLockTimeoutError`.

    *fallback_to_dir_name* is for the migration/upgrade writers that repair legacy metadata a key
    cannot be read from: a coordination-routed Mission that records no resolvable mid8 is locked
    on ``feature_dir.name`` instead of raising
    :class:`~specify_cli.lanes.branch_naming.MissionLockKeyUnresolved`. Every other caller keeps
    the fail-closed default. The complete list of callers that set it:

    * ``migration/backfill_identity.py``: ``backfill_mission``
    * ``migration/backfill_topology.py``: ``_stamp_topology`` writer, ``restamp_single_branch_with_code_lanes``
    * ``migration/backfill_mission_type.py``: ``backfill_mission_mission_type``
    * ``migration/backfill_merged_at.py``: ``_stamp`` (the pre-#4090 ``merged_at`` backfill, #7433)
    * ``migration/mission_state.py``: ``_repair_meta_phase``
    * ``upgrade/feature_meta.py``: ``write_feature_meta``
    * ``upgrade/migrations/m_0_13_8_target_branch.py``: ``TargetBranchMigration.apply``
    * ``upgrade/migrations/m_2_0_6_consistency_sweep.py``: the meta, work-package and ``tasks.md`` repairs
    * ``mission_metadata.py``: ``flatten_coordination_metadata`` (it heals a Mission whose coordination key cannot be read)

    *birth* is for the create's ``meta.json`` birth write only: the Mission records no ``meta.json`` yet,
    so there is nothing to read a key from and nothing to resolve. The key is the directory name (what a
    create from the repository root always resolved), so an owned checkout's create never re-derives the
    repository root from its own path (#5988).

    The birth key is ``feature_dir.name`` and it serializes pre-meta writers only (the create itself and
    writers of the same directory name). It converges with the ``<slug>-<mid8>`` key that post-birth
    writers read from ``meta.json`` only because create directories embed the mid8 in their name; no
    mid8 is known here without reading metadata, so the key is not cross-checked.
    """
    root = resolve_status_lock_root(feature_dir, repo_root)
    alias: str | None = None
    try:
        key = feature_dir.name if birth else mission_lock_key(feature_dir, repo_root=root)
    except MissionLockKeyUnresolved:
        if not fallback_to_dir_name:
            raise
        key = feature_dir.name
    if not birth and feature_dir.name == key:
        alias = _primary_alias(root, key)
    with (
        feature_status_lock(root, key, timeout=timeout) as held,
        registered_hold(root, feature_dir.name, key),
        registered_hold(root, alias or feature_dir.name, key),
    ):
        yield held


def locked_rewrite_text(
    path: Path,
    transform: Callable[[str | None], str],
    *,
    feature_dir: Path,
    repo_root: Path | None = None,
    timeout: float = MISSION_WRITE_LOCK_TIMEOUT_SECONDS,
    encoding: str = "utf-8",
) -> str:
    """Rewrite *path* as ``transform(current_text)`` under the Mission write lock.

    ``current_text`` is ``None`` when the file is missing. The file is replaced
    atomically and only when the text changed. Returns the resulting text.
    """
    with mission_write_lock(feature_dir, repo_root=repo_root, timeout=timeout):
        current = path.read_text(encoding=encoding) if path.exists() else None
        updated = transform(current)
        if updated != current:
            atomic_write(path, updated.encode(encoding))
        return updated
