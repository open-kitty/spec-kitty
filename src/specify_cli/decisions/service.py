"""Decision Moment service layer — open/resolve/defer/cancel orchestration.

Public API:
    open_decision(repo_root, mission_slug, *, ...)  -> DecisionOpenResponse
    resolve_decision(repo_root, mission_slug, decision_id, *, ...) -> DecisionTerminalResponse
    defer_decision(repo_root, mission_slug, decision_id, *, ...)   -> DecisionTerminalResponse
    cancel_decision(repo_root, mission_slug, decision_id, *, ...)  -> DecisionTerminalResponse

Also exports:
    DecisionError(Exception) — structured error with ``code`` and ``details``
    (defined in ``models``; the decisions lock is owned by ``lock``).

mission_id resolution:
    Reads ``<repo_root>/kitty-specs/<mission_slug>/meta.json`` → ``mission_id`` field.
    Raises ``DecisionError(MISSION_NOT_FOUND)`` if meta.json is missing or has no
    ``mission_id``.
"""

from __future__ import annotations

from mission_runtime import MissionArtifactKind, OwnedCheckout, placement_seam
from collections.abc import Callable
from pathlib import Path
import ulid as _ulid_mod

from kernel.clock import datetime, now_utc
from kernel.guarded_read import read_guarded
from specify_cli.decisions import emit as _emit
from specify_cli.decisions import index_fold as _index_fold
from specify_cli.decisions import lock as _lock
from specify_cli.decisions import store as _store
from specify_cli.decisions.models import (
    ActorType,
    DecisionError,
    DecisionErrorCode,
    DecisionIndex,
    DecisionOpenResponse,
    DecisionStatus,
    DecisionTerminalResponse,
    IndexEntry,
    OriginFlow,
)
from specify_cli.core.errors import StructuredError
from specify_cli.core.paths import MissionMetaReadError, load_meta_fail_closed

__all__ = [
    "DecisionError",
    "open_decision",
    "resolve_decision",
    "defer_decision",
    "cancel_decision",
]


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _mint_decision_id() -> str:
    """Mint a new ULID-based decision_id."""
    return str(_ulid_mod.ULID())


def _runtime_lock_ignore_state(owned: OwnedCheckout) -> tuple[Path, bool]:
    """Validate the exact local ignore destination and observe its effective rule."""
    import subprocess

    from kernel.git import status_entries

    lock = _lock.lock_path(owned.mission_dir)
    ignore = lock.parent / ".gitignore"
    owned.files([lock, ignore])
    for path in (lock, ignore):
        current = path
        while current != owned.owned_root:
            if current.is_symlink():
                raise ValueError(f"Runtime lock repair refuses symlink: {current}")
            if current == path and current.exists() and not current.is_file():
                raise ValueError(f"Runtime lock repair requires a regular file: {current}")
            if current != path and current.exists() and not current.is_dir():
                raise ValueError(f"Runtime lock repair requires a directory: {current}")
            current = current.parent
    relative_ignore = str(ignore.relative_to(owned.owned_root))
    if status_entries(owned.owned_root, pathspecs=(relative_ignore,), untracked="all", ignored=True):
        raise ValueError("Runtime lock repair refuses preexisting changes or staging on .gitignore")
    ignored = subprocess.run(
        ["git", "check-ignore", "--no-index", "--quiet", "--", str(lock.relative_to(owned.owned_root))],
        cwd=owned.owned_root,
        capture_output=True,
    )
    if ignored.returncode not in (0, 1):
        raise RuntimeError("Runtime lock repair could not inspect effective ignore rules")
    from specify_cli.gitignore_manager import read_gitignore_text

    content = read_gitignore_text(ignore)
    exact_owner_rule = content is not None and f"/{_lock.LOCK_FILENAME}" in content.splitlines()
    return ignore, ignored.returncode == 0 and exact_owner_rule


def _read_ignore_bytes(ignore: Path) -> bytes:
    """Read the mission-local ignore file through the guarded-read seam."""
    return read_guarded(ignore, lambda raw: raw if isinstance(raw, bytes) else raw.encode("utf-8"), mode="bytes")


def _ensure_runtime_lock_ignore(owned: OwnedCheckout) -> tuple[Path, bytes | None, bytes]:
    """Provision only the exact owner rule, retaining authored local ignore text."""
    from specify_cli.gitignore_manager import GitignoreManager

    ignore, ignored = _runtime_lock_ignore_state(owned)
    before = _read_ignore_bytes(ignore) if ignore.exists() else None
    if not ignored:
        ignore.parent.mkdir(parents=True, exist_ok=True)
        GitignoreManager(ignore.parent).ensure_entries([f"/{_lock.LOCK_FILENAME}"], force_append=True)
    return ignore, before, _read_ignore_bytes(ignore) if ignore.exists() else b""


def _restore_runtime_lock_ignore(ignore: Path, before: bytes | None, written: bytes) -> None:
    """Restore only our unchanged ignore delta after a precommit refusal."""
    if ignore.exists() and not ignore.is_symlink() and _read_ignore_bytes(ignore) == written:
        if before is None:
            ignore.unlink()
        else:
            ignore.write_bytes(before)


_TERMINAL_STATUSES = {
    DecisionStatus.RESOLVED,
    DecisionStatus.DEFERRED,
    DecisionStatus.CANCELED,
}


def _is_terminal(status: DecisionStatus) -> bool:
    return status in _TERMINAL_STATUSES


def _is_allowed_terminal_reopen(
    current_status: DecisionStatus,
    target_status: DecisionStatus,
) -> bool:
    """Return True for terminal states that may be explicitly closed later.

    Delegates to :func:`specify_cli.decisions.index_fold.is_allowed_terminal_reopen`
    -- the single transition-rule authority (#4919) shared with the
    read-side fold, so the write path and the reconciler can never drift into
    two independent answers for "which terminal-to-terminal reopen is legal".
    """
    return _index_fold.is_allowed_terminal_reopen(current_status, target_status)


def _primary_metadata_dir(repo_root: Path, mission_slug: str, *, owned: OwnedCheckout | None = None) -> Path:
    """Return the PRIMARY-partition dir that carries ``meta.json``.

    Routed through ``placement_seam(...).read_dir(PRIMARY_METADATA)`` — a
    PRIMARY-partition kind that short-circuits to the PRIMARY checkout before
    any coord probe (``resolution.py:886``, ``artifacts.py:169``) and so can
    never resolve to a materialised coordination worktree. Mirrors the
    canonical pattern every other ``meta.json`` reader in this codebase uses
    (``status/aggregate.py``, ``merge/executor.py``, ``merge/resolve.py``,
    ``runtime/next/runtime_bridge.py``, etc.) rather than a bespoke walk.
    """
    return placement_seam(repo_root, mission_slug, owned=owned).read_dir(MissionArtifactKind.PRIMARY_METADATA)


def _resolve_mission_id(repo_root: Path, mission_slug: str, *, owned: OwnedCheckout | None = None) -> str:
    """Read mission_id from kitty-specs/<slug>/meta.json.

    Raises:
        DecisionError(MISSION_NOT_FOUND): if meta.json is missing or has no mission_id.
    """
    # #4966 (FR-003/FR-005/NFR-003): ``meta.json`` is a PRIMARY-partition
    # artifact — it is written by ``mission create`` and only ever lives on
    # the PRIMARY checkout (``resolution.py:886``, ``artifacts.py:169``). A
    # MATERIALIZED coord worktree does NOT carry a ``meta.json`` copy: it is a
    # STATUS-ONLY husk holding ``status.events.jsonl`` / ``status.json`` "and
    # nothing else" (``coordination/coherence.py:168``). Resolving this read
    # through a COORD-partition ``STATUS_STATE`` resolution (as an earlier
    # revision of this module did) locates that husk instead and permanently
    # misses ``meta.json`` — the split-brain that blocked THIS mission's own
    # ``decision open`` (tracer-tooling-friction.md). Route through the
    # dedicated ``PRIMARY_METADATA`` resolution instead, so this read agrees
    # with the SAME PRIMARY partition ``acceptance/__init__.py::
    # _has_blocking_clarification_marker`` already reads
    # (``load_index(file_path.parent)``). The decisions LEDGER directory
    # itself (``decisions/index.json`` / ``DM-<id>.md``) is PRIMARY-routed
    # via ``_ledger_dir`` — only this identity read moves.
    feature_dir = _primary_metadata_dir(repo_root, mission_slug, owned=owned)
    # FR-005 / post-#2091 + FR-007 / #3162: this site hard-fails on a missing
    # meta.json (DecisionError(MISSION_NOT_FOUND)) -- allow_missing=True would
    # MASK that guard and silently re-introduce the removed legacy tolerance.
    # Routed through the ONE fail-closed reader: a missing file returns None
    # (same MISSION_NOT_FOUND diagnostic as before), and a corrupt/unreadable
    # one raises the typed MissionMetaReadError, wrapped here into the same
    # MISSION_NOT_FOUND DecisionError the pre-#2091 local try/except produced.
    try:
        meta = load_meta_fail_closed(feature_dir)
    except MissionMetaReadError as exc:
        # The fail-closed reader wraps both a JSON syntax error and a
        # read/decode (OSError) failure into MissionMetaReadError -- the same
        # two failure modes the pre-#2091 local try/except caught as ValueError.
        raise DecisionError(
            code=DecisionErrorCode.MISSION_NOT_FOUND,
            details={"mission_slug": mission_slug},
            message=f"Failed to read meta.json for mission {mission_slug!r}: {exc}",
        ) from exc
    if meta is None:
        raise DecisionError(
            code=DecisionErrorCode.MISSION_NOT_FOUND,
            details={"mission_slug": mission_slug},
            message=f"meta.json not found for mission {mission_slug!r}",
        )
    mission_id = meta.get("mission_id")
    if not mission_id:
        raise DecisionError(
            code=DecisionErrorCode.MISSION_NOT_FOUND,
            details={"mission_slug": mission_slug},
            message=f"meta.json for {mission_slug!r} has no mission_id field",
        )
    return str(mission_id)


def _require_ledger(repo_root: Path, mission_slug: str, *, owned: OwnedCheckout | None = None) -> None:
    """Refuse ``MISSION_LEDGER_NOT_FOUND`` or ``CHARTER_POINTER_UNREADABLE`` before any local write (NFR-001: a refusal leaves nothing written).

    The row write refuses such a Mission or project too, but it runs after the index and the artifact are saved.
    """
    from specify_cli.status import require_mission_ledger, require_project_activation  # deferred: the cold-import status boundary (#1461), as in ``emit``

    require_mission_ledger(repo_root, _resolve_mission_id(repo_root, mission_slug, owned=owned))
    require_project_activation(repo_root)


def _ledger_dir(repo_root: Path, mission_slug: str, *, owned: OwnedCheckout | None = None) -> Path:
    """Return the PRIMARY-partition dir holding the decision ledger content.

    #4966 AC-D2 (WP03 residual, closing the gap ``15971a5ef6``'s meta.json
    fix left open): the decisions LEDGER (``decisions/index.json`` /
    ``DM-<id>.md``) must live in the SAME PRIMARY-partition dir
    ``acceptance/__init__.py::_has_blocking_clarification_marker`` reads
    (``load_index(file_path.parent)``, where ``file_path`` is one of the
    PRIMARY planning artifacts ``_planning_read_dir`` resolves via the
    ``SPEC`` kind). Previously this resolved through a COORD-partition
    ``STATUS_STATE`` read (a helper since removed, #6766), so a
    deferred->resolved decision's ledger
    CONTENT never reached the dir ``accept`` reads from on a materialised
    coord husk -- a split-brain that left ``accept`` permanently blocked on a
    resolved clarification marker. Asks the seam for the ledger's OWN kind,
    ``DECISION_LEDGER`` -- a ``_PRIMARY_ARTIFACT_KINDS`` member (the same
    partition ``PRIMARY_METADATA``, which :func:`_resolve_mission_id` uses,
    belongs to), resolving to the identical ``kitty-specs/<mission_slug>/``
    root -- so identity read and ledger content read agree on ONE partition
    while the ledger no longer borrows the metadata kind's name.

    ``cli/commands/_decisions_doctor.py`` and ``cli/commands/decision.py``
    both import this function, so a repair and a forward write lock the same
    sidecar ``index.json.lock`` (see :func:`specify_cli.decisions.lock.lock_path`) and a
    concurrent open/resolve cannot race a repair.
    """
    ledger_dir: Path = placement_seam(repo_root, mission_slug, owned=owned).read_dir(MissionArtifactKind.DECISION_LEDGER)
    if owned is not None:
        decisions_dir = ledger_dir / "decisions"
        # follow_links=True: this is a boundary screen that decides where the
        # ledger paths LEAD, so a ledger entry symlinked out of the mission is
        # refused. Default files() keeps a link leaf (#5671), which would admit
        # such an escape on the read path (list/resolve), so the screen must
        # resolve the final component here.
        owned.files(
            [decisions_dir, decisions_dir / "index.json", _lock.lock_path(ledger_dir), *decisions_dir.glob("DM-*.md")],
            follow_links=True,
        )
    return ledger_dir


def _send_opening(
    repo_root: Path,
    mission_slug: str,
    *,
    entry: IndexEntry,
    owned: OwnedCheckout | None = None,
) -> str | None:
    """(Re-)send the ``DecisionPointOpened`` row of an already-persisted *entry*.

    The row is one keyed write built from the entry alone
    (:mod:`specify_cli.decisions.emit`), so the service answers a re-send of a
    landed opening with that row's id and appends nothing, and records a
    missing one once (an open interrupted after its index append). Core does
    not read the ledger to tell the two apart.

    Returns the row's ``event_id``, or ``None`` when the entry predates the
    persisted opening actor (a legacy entry the row cannot be rebuilt from).

    Raises:
        StructuredError: refused by name (``MISSION_LEDGER_NOT_FOUND``, or the write client's
            outcome); nothing was written.
        DecisionError(EVENT_REPAIR_FAILED): the write failed otherwise.
    """
    if entry.opened_by is None:
        return None
    try:
        return _emit.emit_decision_opened(repo_root, mission_slug, decision_id=entry.decision_id, entry=entry, actor=entry.opened_by, owned=owned)
    except StructuredError:
        raise  # a refusal by name (e.g. MISSION_LEDGER_NOT_FOUND): nothing was written
    except Exception as exc:
        raise DecisionError(
            code=DecisionErrorCode.EVENT_REPAIR_FAILED,
            details={"decision_id": entry.decision_id, "mission_slug": mission_slug},
            message=f"Failed to record the opening of decision {entry.decision_id!r}: {exc}",
        ) from exc


def _finish_interrupted_open(
    repo_root: Path,
    mission_slug: str,
    mission_dir: Path,
    *,
    entry: IndexEntry,
    owned: OwnedCheckout | None = None,
) -> tuple[str | None, Path]:
    """Finish an identical open: re-write a missing artifact, then re-send the opening.

    An open cut off after its index append can lack ``DM-<id>.md``, the
    ``DecisionPointOpened`` row, or both. The artifact is local, so it is
    re-written when absent; the row is re-sent as the same keyed write
    (:func:`_send_opening`). Must run under the decisions lock.

    Returns ``(event_id, artifact_path)``.

    Raises:
        DecisionError(EVENT_REPAIR_FAILED): the artifact rewrite or the row write failed; a later retry heals.
    """
    artifact = _store.artifact_path(mission_dir, entry.decision_id)
    if not artifact.exists():
        try:
            artifact = _store.write_artifact(mission_dir, entry)
        except Exception as exc:
            raise DecisionError(
                code=DecisionErrorCode.EVENT_REPAIR_FAILED,
                details={"decision_id": entry.decision_id, "mission_slug": mission_slug},
                message=f"Failed to re-write the artifact for decision {entry.decision_id!r}: {exc}",
            ) from exc
    return _send_opening(repo_root, mission_slug, entry=entry, owned=owned), artifact


def _send_opening_before_terminal(
    repo_root: Path,
    mission_slug: str,
    mission_dir: Path,
    decision_id: str,
    *,
    owned: OwnedCheckout | None = None,
) -> None:
    """Re-send a decision's opening before its terminal row (#4848 squad fold S3).

    An open interrupted after its index append leaves the decision without its
    opening row; a resolve / defer / cancel then records it first, so the
    ledger holds the opening before the close. Runs under the terminal call's
    decisions-lock hold, before the index save, so a failed write leaves the
    index untouched. A landed opening is answered without a second row (the
    write is keyed, :func:`_send_opening`); it runs before the conflict check,
    as before.

    Skipped when the decision is not in the index (the terminal call reports
    ``NOT_FOUND``) or when its opening actor was never persisted.

    Raises:
        DecisionError(EVENT_REPAIR_FAILED): the row write failed.
    """
    index = _store.load_index(mission_dir)
    entry = next((e for e in index.entries if e.decision_id == decision_id), None)
    if entry is not None:
        _send_opening(repo_root, mission_slug, entry=entry, owned=owned)


def _send_terminal(
    repo_root: Path,
    mission_slug: str,
    *,
    mission_dir: Path,
    entry: IndexEntry,
    actor: str,
    owned: OwnedCheckout | None = None,
) -> str:
    """Bring the artifact of a closed *entry* up to date and send the row that closes it; the row's ``event_id``.

    The artifact is re-written only when it is missing or differs from the entry.

    The row is one keyed write built from the entry, so an idempotent retry of
    a terminal call (the index already holds the outcome) re-sends it: the
    service answers a landed row with its id and records a missing one once (a
    call interrupted after the index save). Must run under the decisions lock.

    Raises:
        DecisionError(EVENT_REPAIR_FAILED): the artifact write or the row write failed; the index is
            already saved and a retry of the same call heals.
    """
    try:
        artifact = _store.artifact_path(mission_dir, entry.decision_id)
        if not artifact.exists() or read_guarded(artifact, str) != _store._render_artifact(entry):
            _store.write_artifact(mission_dir, entry)
        return _emit.emit_decision_resolved(repo_root, mission_slug, decision_id=entry.decision_id, entry=entry, actor=actor, owned=owned)
    except StructuredError:
        raise  # a refusal by name: nothing was written
    except Exception as exc:
        raise DecisionError(
            code=DecisionErrorCode.EVENT_REPAIR_FAILED,
            details={"decision_id": entry.decision_id, "mission_slug": mission_slug},
            message=f"Failed to record the terminal row of decision {entry.decision_id!r}: {exc}",
        ) from exc


def _open_locked(
    mission_dir: Path,
    *,
    origin_flow: OriginFlow,
    step_id: str | None,
    slot_key: str | None,
    input_key: str,
    question: str,
    options: tuple[str, ...],
    actor: str,
    actor_type: ActorType,
    mission_id: str,
    mission_slug: str,
    decision_id: str | None,
) -> tuple[IndexEntry | None, IndexEntry | None, bool]:
    """Dedup lookup and, when nothing matches, mint + append. The CALLER holds the decisions lock.

    Returns ``(existing_entry, new_entry, is_new)``: exactly one of
    ``existing_entry``/``new_entry`` is non-``None``, selected by ``is_new``.
    Entry construction routes through
    :func:`specify_cli.decisions.index_fold.build_opened_entry` -- the same
    assembler the reconciler's fold consumes (T008, "one canonical
    constructor, no second interpretation").
    """
    index = _store.load_index(mission_dir)
    existing = _store.find_by_logical_key(
        index,
        origin_flow,
        step_id,
        slot_key,
        input_key,
    )
    if existing is not None:
        return existing, None, False

    minted_id = decision_id if decision_id is not None else _mint_decision_id()
    entry = _index_fold.build_opened_entry(
        decision_id=minted_id,
        origin_flow=origin_flow,
        step_id=step_id,
        slot_key=slot_key,
        input_key=input_key,
        question=question,
        options=options,
        created_at=now_utc(),
        opened_by=actor,
        opened_by_type=actor_type,
        mission_id=mission_id,
        mission_slug=mission_slug,
    )
    _store.append_entry(mission_dir, entry)
    return None, entry, True


def _record_open_locked(
    repo_root: Path,
    mission_slug: str,
    mission_dir: Path,
    *,
    origin_flow: OriginFlow,
    step_id: str | None,
    slot_key: str | None,
    input_key: str,
    question: str,
    options: tuple[str, ...],
    actor: str,
    actor_type: ActorType,
    mission_id: str,
    decision_id: str | None,
    owned: OwnedCheckout | None,
) -> tuple[IndexEntry, bool, str | None, Path]:
    """Record an open, or finish an interrupted one. The CALLER holds the decisions lock.

    A fresh open appends the index entry, writes the artifact and appends the
    ``DecisionPointOpened`` row; an identical open of a non-terminal entry
    runs :func:`_finish_interrupted_open`, which re-writes a missing artifact
    and re-sends the row as the same keyed write. Both run inside the caller's
    single hold of ``decisions/index.json.lock`` (FR-001/FR-002, the open half
    of #4848), so a concurrent identical open waits and then finds the entry.

    Returns ``(entry, idempotent, event_id, artifact_path)``.

    Raises:
        DecisionError(ALREADY_CLOSED): the matching entry is terminal.
        DecisionError(EVENT_REPAIR_FAILED): an idempotent retry could not
            re-write the artifact or re-send the opening.
    """
    existing, entry, is_new = _open_locked(
        mission_dir,
        origin_flow=origin_flow,
        step_id=step_id,
        slot_key=slot_key,
        input_key=input_key,
        question=question,
        options=options,
        actor=actor,
        actor_type=actor_type,
        mission_id=mission_id,
        mission_slug=mission_slug,
        decision_id=decision_id,
    )
    if not is_new:
        assert existing is not None  # narrows for mypy: is_new=False implies existing
        if _is_terminal(existing.status):
            raise DecisionError(
                code=DecisionErrorCode.ALREADY_CLOSED,
                details={
                    "decision_id": existing.decision_id,
                    "status": existing.status.value,
                },
                message=(f"Decision {existing.decision_id!r} is already in terminal state {existing.status.value!r}"),
            )
        event_id, artifact_path = _finish_interrupted_open(repo_root, mission_slug, mission_dir, entry=existing, owned=owned)
        return existing, True, event_id, artifact_path

    assert entry is not None  # narrows for mypy: is_new=True implies entry
    artifact = _store.write_artifact(mission_dir, entry)
    event_id = _emit.emit_decision_opened(repo_root, mission_slug, decision_id=entry.decision_id, entry=entry, actor=actor, owned=owned)
    return entry, False, event_id, artifact


# ---------------------------------------------------------------------------
# open_decision
# ---------------------------------------------------------------------------


def open_decision(
    repo_root: Path,
    mission_slug: str,
    *,
    origin_flow: OriginFlow,
    input_key: str,
    question: str,
    options: tuple[str, ...] = (),
    step_id: str | None = None,
    slot_key: str | None = None,
    actor: str,
    actor_type: ActorType = ActorType.HUMAN,
    dry_run: bool = False,
    decision_id: str | None = None,
    on_minted: Callable[[str], None] | None = None,
    owned: OwnedCheckout | None = None,
) -> DecisionOpenResponse:
    """Open a new decision or return idempotently if already open.

    Args:
        repo_root:    Repository root (parent of kitty-specs/).
        mission_slug: The mission slug.
        origin_flow:  Which CLI flow is creating this decision.
        input_key:    The specific input this decision governs.
        question:     Human-readable question text.
        options:      Ordered tuple of candidate answers.
        step_id:      Interview step identifier (supply step_id OR slot_key).
        slot_key:     Slot key (used when step_id is not available).
        actor:        Identity of the opening actor.
        actor_type:   Whether that actor is a person or an agent. Kept in the index entry, so
                      a later re-send of the opening says the same (#8870).
        dry_run:      If True, validate and look up without writing.
        decision_id:  Pre-minted ULID to use as the decision_id.  If None, a
                      new ULID is minted inside this function.
        on_minted:    Optional callback invoked with the recoverable
                      decision_id after an existing open decision is found or a
                      fresh open has been persisted. Machine callers should
                      prefer the returned response; if a process exits before
                      receiving it, rerun the same logical open command to
                      recover the same idempotent decision_id.

    Returns:
        DecisionOpenResponse

    Raises:
        DecisionError(MISSING_STEP_OR_SLOT): if both step_id and slot_key are None.
        DecisionError(ALREADY_CLOSED): if a matching entry exists in terminal state.
        DecisionError(MISSION_NOT_FOUND): if meta.json is missing or invalid.
    """
    if step_id is None and slot_key is None:
        raise DecisionError(
            code=DecisionErrorCode.MISSING_STEP_OR_SLOT,
            message="Either step_id or slot_key must be provided",
        )

    mission_id = _resolve_mission_id(repo_root, mission_slug, owned=owned)
    # Refuse before any write when the Mission records no Mission Type: the
    # opened event must carry the Mission's own type, and none is assumed.
    _emit.recorded_mission_type(repo_root, mission_slug, owned=owned)
    # #4966 AC-D2: the ledger dir is PRIMARY-partition-resolved (see ``_ledger_dir``).
    mission_dir = _ledger_dir(repo_root, mission_slug, owned=owned)

    if dry_run:
        if on_minted is not None:
            on_minted("DRY_RUN")
        return DecisionOpenResponse(
            decision_id="DRY_RUN",
            idempotent=False,
            mission_id=mission_id,
            artifact_path="",
            event_id=None,
        )

    _require_ledger(repo_root, mission_slug, owned=owned)

    # T010 (D4/FR-004) and #4848 (open half, FR-001/FR-002): ONE hold of the
    # ledger-dir sidecar lock covers the dedup lookup, the index append, the
    # artifact write and the opening row -- or, for an identical open, the
    # artifact check and the keyed re-send of the row. A concurrent identical
    # open waits here and then finds the entry, so a decision is opened once.
    # The wait is unbounded (``lock.OPEN_WAIT_S``): a second open of a
    # different decision queues behind the holder instead of failing.
    # ``on_minted`` runs after the lock is released.
    with _lock.decisions_lock(
        _lock.lock_path(mission_dir),
        timeout_s=_lock.OPEN_WAIT_S,
        mission_slug=mission_slug,
        decision_id=decision_id,
    ):
        entry, idempotent, event_id, artifact = _record_open_locked(
            repo_root,
            mission_slug,
            mission_dir,
            origin_flow=origin_flow,
            step_id=step_id,
            slot_key=slot_key,
            input_key=input_key,
            question=question,
            options=options,
            actor=actor,
            actor_type=actor_type,
            mission_id=mission_id,
            decision_id=decision_id,
            owned=owned,
        )

    if on_minted is not None:
        on_minted(entry.decision_id)

    return DecisionOpenResponse(
        decision_id=entry.decision_id,
        idempotent=idempotent,
        mission_id=mission_id,
        artifact_path=str(artifact),
        event_id=event_id,
    )


def _apply_terminal_locked(
    mission_dir: Path,
    decision_id: str,
    *,
    target_status: DecisionStatus,
    final_answer: str | None,
    other_answer: bool,
    rationale: str | None,
    summary_json: dict[str, str] | None,
    resolved_by: str | None,
    resolved_at: datetime,
) -> tuple[IndexEntry, bool]:
    """RMW critical section for resolve/defer/cancel. The CALLER holds the decisions lock.

    Runs load -> find -> idempotency/conflict check -> mutate -> save. The
    caller (:func:`_terminal_command`) takes the SAME sidecar lock
    ``open_decision`` uses (D4/FR-004) and keeps it across the artifact write
    and the terminal event as well (FR-007, #5681).

    Returns ``(entry, idempotent)``. Raises :class:`DecisionError`
    (``NOT_FOUND`` / ``TERMINAL_CONFLICT``).
    """
    index = _store.load_index(mission_dir)
    entry = next(
        (e for e in index.entries if e.decision_id == decision_id),
        None,
    )
    if entry is None:
        raise DecisionError(
            code=DecisionErrorCode.NOT_FOUND,
            details={"decision_id": decision_id},
            message=f"Decision {decision_id!r} not found in index",
        )

    if _is_terminal(entry.status) and not _is_allowed_terminal_reopen(
        entry.status,
        target_status,
    ):
        # Already terminal — check for idempotency or conflict
        if entry.status == target_status:
            # Same outcome — check payload identity
            payload_matches = entry.final_answer == final_answer and entry.other_answer == other_answer and entry.rationale == rationale
            if payload_matches:
                return entry, True
        # Different outcome or different payload — conflict
        raise DecisionError(
            code=DecisionErrorCode.TERMINAL_CONFLICT,
            details={
                "decision_id": decision_id,
                "existing_status": entry.status.value,
                "requested_status": target_status.value,
            },
            message=(f"Decision {decision_id!r} is already in terminal state {entry.status.value!r}; cannot transition to {target_status.value!r}"),
        )

    # Apply the terminal transition via the SAME assembler the
    # reconciler's fold uses (T008, "one canonical mapping").
    updated_entry = _index_fold.apply_terminal(
        entry,
        status=target_status,
        final_answer=final_answer,
        other_answer=other_answer,
        rationale=rationale,
        resolved_at=resolved_at,
        resolved_by=resolved_by,
        summary_json=summary_json,
    )
    new_entries = tuple(updated_entry if e.decision_id == decision_id else e for e in index.entries)
    new_index = DecisionIndex(
        version=index.version,
        mission_id=index.mission_id,
        entries=new_entries,
    )
    _store.save_index(mission_dir, new_index)
    return updated_entry, False


# ---------------------------------------------------------------------------
# _terminal_command — shared logic for resolve/defer/cancel
# ---------------------------------------------------------------------------


def _terminal_command(
    repo_root: Path,
    mission_slug: str,
    decision_id: str,
    *,
    target_status: DecisionStatus,
    terminal_outcome: str,
    final_answer: str | None = None,
    other_answer: bool = False,
    rationale: str | None = None,
    summary_json: dict[str, str] | None = None,
    resolved_by: str | None = None,
    actor: str,
    dry_run: bool = False,
    owned: OwnedCheckout | None = None,
) -> DecisionTerminalResponse:
    """Shared implementation for resolve, defer, and cancel.

    One hold of the ledger-dir sidecar lock (``decisions/index.json.lock``)
    covers the index save, the artifact write and the terminal row (FR-007,
    #5681, the terminal half of #4848; ``open_decision`` holds the same lock
    the same way for the open half). A waiter that cannot get it within
    ``lock.ACQUIRE_TIMEOUT_S`` fails closed with ``DecisionError(LOCK_TIMEOUT)``
    and writes nothing.

    Before the index save, the decision's opening is re-sent
    (:func:`_send_opening_before_terminal`): a keyed write, so a landed opening
    gets no second row and an opening an interrupted open never sent is
    recorded before the close.

    The closer recorded in the index is ``resolved_by``, else *actor*, so a
    retry by another actor rebuilds the same row.

    An idempotent retry (the index already holds this outcome and payload)
    re-writes the artifact and re-sends the terminal row as the same keyed
    write (:func:`_send_terminal`): a row an earlier call sent is answered with
    its id, and one an interrupted call never sent is recorded once.

    Raises:
        DecisionError(NOT_FOUND): if decision_id is not in the index.
        DecisionError(TERMINAL_CONFLICT): if already terminal with different payload.
        DecisionError(LOCK_TIMEOUT): the decisions lock could not be acquired
            within ``lock.ACQUIRE_TIMEOUT_S``; nothing was written.
        DecisionError(EVENT_REPAIR_FAILED): the opening could not be recorded,
            or an idempotent retry could not write the artifact or the terminal row.
    """
    # The terminal row names the Mission's recorded type: refuse an untyped Mission first, before
    # a dry run answers (as ``open_decision`` does).
    _emit.recorded_mission_type(repo_root, mission_slug, owned=owned)
    if dry_run:
        return _terminal_response(decision_id, target_status, terminal_outcome, idempotent=False, event_id=None)

    _require_ledger(repo_root, mission_slug, owned=owned)
    # #4966 AC-D2: the ledger dir is PRIMARY-partition-resolved (see ``_ledger_dir``).
    mission_dir = _ledger_dir(repo_root, mission_slug, owned=owned)
    with _lock.decisions_lock(
        _lock.lock_path(mission_dir),
        timeout_s=_lock.ACQUIRE_TIMEOUT_S,
        mission_slug=mission_slug,
        decision_id=decision_id,
    ):
        _send_opening_before_terminal(repo_root, mission_slug, mission_dir, decision_id, owned=owned)
        updated_entry, idempotent = _apply_terminal_locked(
            mission_dir,
            decision_id,
            target_status=target_status,
            final_answer=final_answer,
            other_answer=other_answer,
            rationale=rationale,
            summary_json=summary_json,
            resolved_by=resolved_by or actor,
            resolved_at=now_utc(),
        )
        if idempotent:
            event_id = _send_terminal(repo_root, mission_slug, mission_dir=mission_dir, entry=updated_entry, actor=actor, owned=owned)
        else:
            _store.write_artifact(mission_dir, updated_entry)
            event_id = _emit.emit_decision_resolved(repo_root, mission_slug, decision_id=decision_id, entry=updated_entry, actor=actor, owned=owned)

    return _terminal_response(decision_id, target_status, terminal_outcome, idempotent=idempotent, event_id=event_id)


def _terminal_response(
    decision_id: str,
    target_status: DecisionStatus,
    terminal_outcome: str,
    *,
    idempotent: bool,
    event_id: str | None,
) -> DecisionTerminalResponse:
    return DecisionTerminalResponse(
        decision_id=decision_id,
        status=target_status,
        terminal_outcome=terminal_outcome,
        idempotent=idempotent,
        event_id=event_id,
    )


# ---------------------------------------------------------------------------
# resolve_decision / defer_decision / cancel_decision
# ---------------------------------------------------------------------------


def resolve_decision(
    repo_root: Path,
    mission_slug: str,
    decision_id: str,
    *,
    final_answer: str,
    other_answer: bool = False,
    rationale: str | None = None,
    summary_json: dict[str, str] | None = None,
    resolved_by: str | None = None,
    actor: str,
    dry_run: bool = False,
    owned: OwnedCheckout | None = None,
) -> DecisionTerminalResponse:
    """Resolve a decision with a concrete answer.

    Args:
        repo_root:    Repository root (parent of kitty-specs/).
        mission_slug: The mission slug.
        decision_id:  The ULID identifier of the decision to resolve.
        final_answer: The chosen answer text (required, non-empty).
        other_answer: True if the answer is "other" (write-in).
        rationale:    Optional explanation of the choice.
        summary_json: Optional provenance payload; persisted as C-005 requires.
                      Expected shape: ``{"text": <str>, "source": <SummarySource.value>}``.
        resolved_by:  Identity of the resolver (falls back to actor).
        actor:        Identity of the acting agent.
        dry_run:      If True, validate without writing.

    Returns:
        DecisionTerminalResponse

    Raises:
        DecisionError(MISSING_STEP_OR_SLOT): if ``final_answer`` is empty or
            whitespace-only. Rejected here, in the service the host CLI's
            ``cmd_resolve`` (``cli/commands/decision.py``) calls, rather than
            per caller the way the analogous ``rationale`` emptiness check
            (duplicated per-caller for defer/cancel) is.
    """
    if not final_answer.strip():
        raise DecisionError(
            code=DecisionErrorCode.MISSING_STEP_OR_SLOT,
            details={"field": "final_answer"},
            message="final_answer must be a non-empty string",
        )
    return _terminal_command(
        repo_root,
        mission_slug,
        decision_id,
        target_status=DecisionStatus.RESOLVED,
        terminal_outcome="resolved",
        final_answer=final_answer,
        other_answer=other_answer,
        rationale=rationale,
        summary_json=summary_json,
        resolved_by=resolved_by,
        actor=actor,
        dry_run=dry_run,
        owned=owned,
    )


def defer_decision(
    repo_root: Path,
    mission_slug: str,
    decision_id: str,
    *,
    rationale: str,
    resolved_by: str | None = None,
    actor: str,
    dry_run: bool = False,
    owned: OwnedCheckout | None = None,
) -> DecisionTerminalResponse:
    """Defer a decision for later resolution.

    Args:
        repo_root:    Repository root (parent of kitty-specs/).
        mission_slug: The mission slug.
        decision_id:  The ULID identifier of the decision to defer.
        rationale:    Explanation of why it's being deferred (required).
        resolved_by:  Identity of the deferring party (falls back to actor).
        actor:        Identity of the acting agent.
        dry_run:      If True, validate without writing.

    Returns:
        DecisionTerminalResponse
    """
    return _terminal_command(
        repo_root,
        mission_slug,
        decision_id,
        target_status=DecisionStatus.DEFERRED,
        terminal_outcome="deferred",
        rationale=rationale,
        resolved_by=resolved_by,
        actor=actor,
        dry_run=dry_run,
        owned=owned,
    )


def cancel_decision(
    repo_root: Path,
    mission_slug: str,
    decision_id: str,
    *,
    rationale: str,
    resolved_by: str | None = None,
    actor: str,
    dry_run: bool = False,
    owned: OwnedCheckout | None = None,
) -> DecisionTerminalResponse:
    """Cancel a decision (deemed no longer relevant).

    Args:
        repo_root:    Repository root (parent of kitty-specs/).
        mission_slug: The mission slug.
        decision_id:  The ULID identifier of the decision to cancel.
        rationale:    Explanation of why it's being canceled (required).
        resolved_by:  Identity of the canceling party (falls back to actor).
        actor:        Identity of the acting agent.
        dry_run:      If True, validate without writing.

    Returns:
        DecisionTerminalResponse
    """
    return _terminal_command(
        repo_root,
        mission_slug,
        decision_id,
        target_status=DecisionStatus.CANCELED,
        terminal_outcome="canceled",
        rationale=rationale,
        resolved_by=resolved_by,
        actor=actor,
        dry_run=dry_run,
        owned=owned,
    )
