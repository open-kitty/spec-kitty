"""A Mission's event log, ``<feature_dir>/mission-events.jsonl``: its name and its commit.

The log holds the Mission's progression record, appended by
:mod:`runtime.next.progression_record`. ``next`` commits it where it is
written (:func:`commit_event_row`).

The provisional ``emit_event`` writer that appended ``MissionNextInvoked``
rows here is retired: the Events 13 contract has no variant for that row
(Operator ruling, Decision Moment 01MASGC7MC7G20RYWWD1AMAYW4). Rows already
in a log are left as they are; the progression reader skips them.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

from kernel.paths import to_posix

if TYPE_CHECKING:
    from runtime.next.next_invocation_lifecycle import MissionEventLogWrite


MISSION_EVENTS_FILE = "mission-events.jsonl"


def is_mission_event_log_path(path: str | Path) -> bool:
    """True for a Mission's own event log, ``kitty-specs/<mission>/mission-events.jsonl`` (depth-exact).

    The one structural recognition of this file. It is tool-written and
    append-only, never authored by an implementer. It is deliberately NOT an
    artifact kind and NOT residue for the dirty gates: it has live readers, so
    an uncommitted copy stays real dirt (#5669). Callers that use this predicate
    decide something narrower; for example, the lane guard tolerates the copy a
    lane inherits from its coordination branch, where ``next`` commits it (#5938).
    A file of the same name anywhere else (``src/app/mission-events.jsonl``,
    ``kitty-specs/<m>/research/mission-events.jsonl``) does not match.
    """
    parts = PurePosixPath(to_posix(path)).parts
    return len(parts) == 3 and parts[0] == "kitty-specs" and parts[2] == MISSION_EVENTS_FILE


def commit_mission_event_log(repo_root: Path, mission_slug: str, log_path: Path, surface_root: Path, extra_paths: tuple[Path, ...] = ()) -> str | None:
    """Commit a Mission's event log where it was appended, staging that one file only (#5938).

    ``spec-kitty next`` appends progression rows to the coordination worktree's copy
    of the log; nothing else ever committed it, so ``consolidate`` refused to tear
    the worktree down (``MERGE_UNSAFE_WORKTREE_DIRTY``). The #5669 ruling keeps
    the log real dirt for every gate, so the writer commits it instead of any
    gate exempting it. Only ``log_path`` is staged, so an operator's own edit in
    that checkout stays uncommitted (#5905). The target comes from the placement
    seam for the log's kind (``STATUS_STATE``), the same shape as the status
    door's coordination commit.

    Best-effort, like the row itself: an already-committed row is a no-op, and a
    refused or failed commit is returned as a one-line warning for the caller
    to surface, never raised. The one exception is a
    :class:`~specify_cli.git.commit_helpers.SafeCommitRecoveryFailed` that names an
    orphan stash: that ref holds the operator's staged changes, so it propagates;
    callers go through :func:`commit_event_row`, which always surfaces it.
    """
    import subprocess

    from mission_runtime import MissionArtifactKind, resolve_placement_only
    from specify_cli.core.commit_guard import GuardCapability
    from specify_cli.git.commit_helpers import (
        SafeCommitEmptyChangeset,
        SafeCommitRecoveryFailed,
        SafeCommitStagedTreeUnchanged,
        safe_commit,
    )

    try:
        safe_commit(
            repo_root=repo_root,
            worktree_root=surface_root,
            target=resolve_placement_only(repo_root, mission_slug, kind=MissionArtifactKind.STATUS_STATE),
            message=f"chore(next): record next invocation for {mission_slug}",
            paths=(log_path, *extra_paths),
            capability=GuardCapability.STANDARD,
        )
    except (SafeCommitEmptyChangeset, SafeCommitStagedTreeUnchanged):
        return None
    except SafeCommitRecoveryFailed as exc:
        if exc.orphan_stash_ref:
            raise
        return f"could not commit {log_path} ({type(exc).__name__}: {exc}); commit it before consolidate."
    except (RuntimeError, OSError, subprocess.CalledProcessError) as exc:
        return f"could not commit {log_path} ({type(exc).__name__}: {exc}); commit it before consolidate."
    return None


def mission_event_log_commit_refusal(repo_root: Path, mission_slug: str, log_path: Path, surface_root: Path) -> str | None:
    """Why the Mission's event log could not be committed where it is written, asked before writing; ``None`` when it can.

    The commit door's own preflight (:func:`specify_cli.git.commit_helpers.preflight_commit`),
    on the target and checkout :func:`commit_mission_event_log` commits to, with the
    same capability: a branch the protected-branch policy refuses for this Mission
    is named here, so a progression is refused before anything is written instead
    of being recorded where it can never be committed (Operator ruling of 23 Dec
    2026). Nothing is mutated and no policy is bypassed.
    """
    from mission_runtime import MissionArtifactKind, resolve_placement_only
    from specify_cli.core.commit_guard import GuardCapability
    from specify_cli.git.commit_helpers import SafeCommitError, preflight_commit

    try:
        target = resolve_placement_only(repo_root, mission_slug, kind=MissionArtifactKind.STATUS_STATE)
        preflight_commit(
            repo_root=repo_root,
            worktree_root=surface_root,
            target=target,
            message=f"chore(next): record next invocation for {mission_slug}",
            paths=(log_path,),
            capability=GuardCapability.STANDARD,
        )
    except SafeCommitError as exc:
        return f"{type(exc).__name__}: {exc}"
    return None


def has_uncommitted_progression(log_path: Path, surface_root: Path) -> bool:
    """Whether ``log_path`` holds progression rows (the Events ``mission_next`` types) its checkout has not committed.

    An earlier advance wrote them and its commit failed. Compares the working file
    with its committed copy (``HEAD:<path>``); a row of any other type does
    not count. A committed copy that cannot be read while the file exists counts every
    row as pending: it is never read as "nothing to commit".
    """
    import subprocess

    from spec_kitty_events.mission_next import MISSION_NEXT_EVENT_TYPES

    if not log_path.is_file():
        return False
    try:
        relative = log_path.resolve().relative_to(surface_root.resolve()).as_posix()
    except ValueError:
        return True
    shown = subprocess.run(["git", "show", f"HEAD:{relative}"], cwd=surface_root, capture_output=True, text=True, check=False)
    committed = set(shown.stdout.splitlines()) if shown.returncode == 0 else set()
    for line in log_path.read_text(encoding="utf-8").splitlines():
        if line in committed:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(row, dict) and row.get("type") in MISSION_NEXT_EVENT_TYPES:
            return True
    return False


#: Files the end of a run writes beside the Mission's event log (the retrospective record; its row is in the ledger).
_END_OF_RUN_FILES = ("retrospective.yaml",)


def end_of_run_paths(log_path: Path, surface_root: Path) -> tuple[Path, ...]:
    """The files beside ``log_path`` that reaching a run's end changed and nothing committed yet.

    Reaching the definition's end writes the retrospective record into the Mission
    directory (its ``RetrospectiveCaptured`` row goes to the Mission's ledger);
    committing it with the log keeps the checkout clean for the next command (``accept``).
    """
    from kernel.git.listing import status_entries

    mission_dir = log_path.parent
    candidates = [mission_dir / name for name in _END_OF_RUN_FILES if (mission_dir / name).is_file()]
    if not candidates:
        return ()
    try:
        relative = {path.resolve().relative_to(surface_root.resolve()).as_posix(): path for path in candidates}
    except ValueError:
        return ()
    changed = {str(entry.path) for entry in status_entries(surface_root, pathspecs=tuple(relative), untracked="all")}
    return tuple(path for rel, path in relative.items() if rel in changed)


def commit_event_row(
    repo_root: Path,
    mission_slug: str,
    event_row: MissionEventLogWrite,
    *,
    warn: Callable[[str], None],
    required: bool = False,
    extra_paths: tuple[Path, ...] = (),
) -> bool:
    """Commit the Mission's event log where ``next`` wrote it and hand every message the operator needs to ``warn``.

    ``extra_paths`` are other files of the same Mission directory the same call wrote
    (the end of a run's retrospective record), committed with the log.

    ``required``: the log also holds rows of the Mission's progression record that
    this call appended (Architect ruling of 23 Dec 2026). A refused or failed
    commit is then always handed to ``warn``, and ``False`` is returned so the
    caller fails instead of reporting a progression that is not durable (Operator
    ruling of 23 Dec 2026: a working-copy row is not Mission history). Returns
    ``True`` when the log is committed (or held nothing new).

    A refused commit blocks ``consolidate`` only for the coordination worktree's
    copy, so it is surfaced only there; a refusal in the repository root checkout
    (e.g. a protected target) stays quiet because the claim gate already exempts
    this Mission's log. A failed staging restore is surfaced for every checkout:
    the operator's staged changes sit in an orphan stash that only this message
    names (the shape of ``init``'s recovery note).
    """
    from specify_cli.git.commit_helpers import SafeCommitRecoveryFailed

    try:
        warning = commit_mission_event_log(repo_root, mission_slug, event_row.log_path, event_row.surface_root, extra_paths)
    except SafeCommitRecoveryFailed as exc:
        landed = f"Commit {exc.commit_sha} did land." if exc.commit_sha else "No commit landed."
        stash = (
            f" Your staged changes were stashed at {exc.orphan_stash_ref!r}; restore them with `git stash pop --index {exc.orphan_stash_ref}`."
            if exc.orphan_stash_ref
            else ""
        )
        warn(f"committing {event_row.log_path} could not restore your staging: {exc}. {landed}{stash}")
        return not required
    if warning is not None and (event_row.in_coordination_worktree or required):
        warn(warning)
    return warning is None or not required
