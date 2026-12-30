"""Status/coordination source-of-truth boundary.

This module is the explicit contract layer for rc34-adjacent mission state
surfaces:

* status reads: primary checkout, coordination worktree, or coordination branch
  ref read via one ``git cat-file --batch`` without worktree creation; the ref
  reader is typed (:class:`RefRead`): an absent file on a readable ref is an
  empty history, a missing or unreadable ref raises
  :class:`StatusSurfaceRefUnreadable` (FR-004, ADR 2026-11-06-2);
* move-task/review handoff: read-only transactional snapshots use the same
  target as transactional writes.

The key rule is visibility at the call site: callers choose a read source by
name. Status rows are written by the Events write service, not from here; this
module only refuses a status write aimed at a lane checkout.

A repository-root-labelled (``StatusReadSource.WRITE_CHECKOUT``) contract may
additionally carry the validated ``owned`` ownership fact (WP06, FR-013/FR-014).
Classification of whether such a contract's path targets a coordination worktree
is delegated entirely to
:func:`specify_cli.coordination.surface_resolver.primary_read_targets_coord_worktree`,
which consults the fact before path shape. There is deliberately no
``StatusReadSource`` member for an owned read (C-002).
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar

# The ONE status read-source enum (review cycle 1, N6): the read door's declared sources. A
# ``primary_checkout`` contract reads ``WRITE_CHECKOUT``, a ``coordination_worktree`` contract
# ``COORD_WORKTREE`` and a ``coordination_branch_ref`` contract ``COORD_BRANCH_REF``.
from specify_cli.status import StatusReadSource

if TYPE_CHECKING:
    from mission_runtime import OwnedCheckout

    from specify_cli.status import (
        CurrentWpState,
        EventStream,
        StatusSnapshot,
        StatusEvent,
    )


class StatusContractError(TypeError):
    """Raised when a read-only contract is used for mutation or vice versa."""


STATUS_WRITE_TARGETS_LANE_CHECKOUT = "STATUS_WRITE_TARGETS_LANE_CHECKOUT"
"""Error code of :class:`StatusWriteTargetsLaneCheckout` (``contracts/error-codes.yaml``, FR-041)."""


class StatusWriteTargetsLaneCheckout(StatusContractError):
    """A status write whose target lies inside a registered lane checkout (FR-041).

    A lane checkout never shows the Mission's status files and a lane never
    changes them (ADR 2026-07-29-1, restated ruling 3). The worktree registry
    classifies the target (a linked checkout on a lane branch), never the
    ``.worktrees/`` path shape, so a lane checkout placed anywhere refuses.
    """

    error_code: str = STATUS_WRITE_TARGETS_LANE_CHECKOUT

    def __init__(self, *, target: Path, checkout: Path, branch: str) -> None:
        self.target = target
        self.checkout = checkout
        self.branch = branch
        super().__init__(
            f"Refusing a status write into {target}: it lies inside the lane checkout {checkout} (branch {branch}). "
            "A lane never changes the Mission's status files; status is written on the resolved status surface "
            f"(the coordination worktree, or the write checkout). Error code: {STATUS_WRITE_TARGETS_LANE_CHECKOUT}."
        )


def refuse_status_write_into_lane_checkout(target: Path) -> None:
    """Raise :class:`StatusWriteTargetsLaneCheckout` when *target* lies in a registered lane checkout.

    Raises:
        StatusWriteTargetsLaneCheckout: the registry places *target* in a lane checkout.
        WorktreeRegistryUnavailable: the registry cannot be read (fail closed).
    """
    from specify_cli.lanes.lane_checkout import lane_checkout_containing  # noqa: PLC0415 -- cold path, avoids a lanes<->coordination import cycle

    lane = lane_checkout_containing(target)
    if lane is not None and lane.branch is not None:
        raise StatusWriteTargetsLaneCheckout(target=target, checkout=lane.path, branch=lane.branch)


def _validate_read_labels(contract: EventLogReadContract) -> None:
    """Fold the duplicated ``WRITE_CHECKOUT`` / ``COORD_WORKTREE``
    read-guard blocks that :func:`read_event_log` and :func:`read_event_stream_log`
    used to repeat (WP06 campsite; behaviour-preserving). Classification is
    delegated entirely to
    :func:`specify_cli.coordination.surface_resolver.primary_read_targets_coord_worktree`,
    which consults ``contract.owned`` (the validated fact, when present)
    before path shape. A ``COORD_WORKTREE`` contract has no ``owned``
    field, so it always classifies by shape alone -- unchanged (FR-014).
    """
    from specify_cli.coordination.surface_resolver import (  # noqa: PLC0415 -- cold path
        primary_read_targets_coord_worktree,
    )

    owned = contract.owned if contract.source == StatusReadSource.WRITE_CHECKOUT else None
    targets_coord = primary_read_targets_coord_worktree(contract.feature_dir, owned=owned)
    if contract.source == StatusReadSource.WRITE_CHECKOUT and targets_coord:
        raise StatusContractError("primary_checkout reads must not target coordination worktree paths")
    if contract.source == StatusReadSource.COORD_WORKTREE and not targets_coord:
        raise StatusContractError("coordination_worktree reads require a coordination worktree path")


@dataclass(frozen=True)
class EventLogReadContract:
    """Read-only event-log contract.

    ``feature_dir`` is the source directory for filesystem-backed reads. For a
    branch-ref read it names the mission directory inside the ref path, while
    ``parser_feature_dir`` points at the primary checkout for legacy
    slug-to-mission-id resolution.

    ``owned`` is the validated :class:`~mission_runtime.OwnedCheckout` fact
    for a ``WRITE_CHECKOUT`` contract whose path lives under an owned
    checkout (WP06). It is the LAST field so positional construction stays
    compatible, and it is ``None`` for every non-owned caller and for every
    other source (a coordination-labelled contract never carries a fact —
    see :func:`_validate_read_labels`).
    """

    source: StatusReadSource
    feature_dir: Path
    repo_root: Path | None = None
    destination_ref: str | None = None
    parser_feature_dir: Path | None = None
    owned: OwnedCheckout | None = None

    @classmethod
    def primary_checkout(cls, feature_dir: Path, *, owned: OwnedCheckout | None = None) -> EventLogReadContract:
        return cls(source=StatusReadSource.WRITE_CHECKOUT, feature_dir=feature_dir, owned=owned)

    @classmethod
    def coordination_worktree(cls, feature_dir: Path) -> EventLogReadContract:
        return cls(source=StatusReadSource.COORD_WORKTREE, feature_dir=feature_dir)

    @classmethod
    def coordination_branch_ref(
        cls,
        *,
        repo_root: Path,
        destination_ref: str,
        feature_dir: Path,
        parser_feature_dir: Path,
    ) -> EventLogReadContract:
        return cls(
            source=StatusReadSource.COORD_BRANCH_REF,
            feature_dir=feature_dir,
            repo_root=repo_root,
            destination_ref=destination_ref,
            parser_feature_dir=parser_feature_dir,
        )


STATUS_SURFACE_REF_UNREADABLE = "STATUS_SURFACE_REF_UNREADABLE"
"""Error code of :class:`StatusSurfaceRefUnreadable` (``contracts/error-codes.yaml``)."""


_BATCH_MISSING_MARKERS = (b"missing", b"ambiguous")


class StatusSurfaceRefUnreadable(RuntimeError):
    """A status read sourced from a ref hit a missing or unreadable ref or object, or git failed.

    Never read as an empty history (FR-004): a broken ref is not genesis. Carries a
    stable ``error_code`` so callers route without string parsing.
    """

    error_code: str = STATUS_SURFACE_REF_UNREADABLE

    def __init__(self, *, repo_root: Path, ref: str, path: str, detail: str) -> None:
        self.repo_root = repo_root
        self.ref = ref
        self.path = path
        self.detail = detail
        super().__init__(
            f"Cannot read {path} from ref {ref!r} in {repo_root}: {detail}. "
            f"A status history is never assumed empty when its ref cannot be read. "
            f"Error code: {STATUS_SURFACE_REF_UNREADABLE}."
        )


@dataclass(frozen=True)
class RefRead:
    """Typed result of a ref read: ``ABSENT`` or ``PRESENT(data)`` (data model §2).

    ``ABSENT`` means the ref resolved to a commit whose tree has no file at the
    path; readers map it to an empty history.
    """

    data: bytes | None = None
    ABSENT: ClassVar[RefRead]

    @property
    def absent(self) -> bool:
        return self.data is None

    @classmethod
    def present(cls, data: bytes) -> RefRead:
        return cls(data=data)


RefRead.ABSENT = RefRead()


def _split_batch_entry(output: bytes) -> tuple[bytes, bytes | None, bytes]:
    """Split one ``git cat-file --batch`` entry off *output*: ``(type, body, rest)``.

    ``body`` is ``None`` for a ``missing`` / ``ambiguous`` entry, whose ``type`` is
    that marker. Raises ``ValueError`` on truncated output.
    """
    newline = output.find(b"\n")
    if newline < 0:
        raise ValueError("truncated cat-file header")
    fields = output[:newline].split()
    if not fields:
        raise ValueError("empty cat-file header")
    if fields[-1] in _BATCH_MISSING_MARKERS:
        return fields[-1], None, output[newline + 1 :]
    if len(fields) != 3:
        raise ValueError(f"unexpected cat-file header {output[:newline]!r}")
    size = int(fields[2])
    start = newline + 1
    if len(output) < start + size:
        raise ValueError("truncated cat-file body")
    return fields[1], output[start : start + size], output[start + size + 1 :]


def _run_cat_file_batch(repo_root: Path, request: bytes, *, ref: str, path: str) -> bytes:
    """Run one batched object read; any failure to run git raises the typed error."""
    try:
        result = subprocess.run(
            ["git", "-C", str(repo_root), "cat-file", "--batch"],
            input=request,
            check=False,
            capture_output=True,
        )
    except OSError as exc:
        raise StatusSurfaceRefUnreadable(repo_root=repo_root, ref=ref, path=path, detail=str(exc)) from exc
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", errors="replace").strip() or f"git exit {result.returncode}"
        raise StatusSurfaceRefUnreadable(repo_root=repo_root, ref=ref, path=path, detail=detail)
    return result.stdout


def read_status_ref(repo_root: Path, ref: str, path: str) -> RefRead:
    """Read *path* at *ref* with ONE ``git cat-file --batch`` subprocess (NFR-001).

    The ref and path travel on stdin, never in argv, so a ``-``-prefixed name can
    never be read as an option. The first request resolves ``<ref>^{commit}``,
    the second ``<ref>:<path>``:

    * the commit does not resolve (missing ref, missing object, ambiguous name)
      or git fails -> :class:`StatusSurfaceRefUnreadable`;
    * the commit resolves but the tree has no such path -> :attr:`RefRead.ABSENT`;
    * the path is a blob -> ``RefRead.present(<bytes>)``; anything else raises.

    A coordination branch that the resolver already classifies as deleted keeps
    raising ``CoordinationBranchDeleted`` there, before this reader runs.
    """
    request = f"{ref}^{{commit}}\n{ref}:{path}\n".encode()
    output = _run_cat_file_batch(repo_root, request, ref=ref, path=path)
    try:
        commit_type, _commit, rest = _split_batch_entry(output)
        if commit_type != b"commit":
            detail = f"ref does not resolve to a commit ({commit_type.decode(errors='replace')})"
            raise StatusSurfaceRefUnreadable(repo_root=repo_root, ref=ref, path=path, detail=detail)
        file_type, body, _rest = _split_batch_entry(rest)
    except ValueError as exc:
        raise StatusSurfaceRefUnreadable(repo_root=repo_root, ref=ref, path=path, detail=str(exc)) from exc
    if body is None:
        if file_type == b"missing":
            return RefRead.ABSENT
        raise StatusSurfaceRefUnreadable(repo_root=repo_root, ref=ref, path=path, detail=f"path is {file_type.decode(errors='replace')}")
    if file_type != b"blob":
        raise StatusSurfaceRefUnreadable(repo_root=repo_root, ref=ref, path=path, detail=f"path is a {file_type.decode(errors='replace')}, not a file")
    return RefRead.present(body)


def _ledger_dir(contract: EventLogReadContract) -> Path:
    """The Mission directory that names the ledger *contract* reads, whatever surface it declares."""
    if not isinstance(contract, EventLogReadContract):
        raise StatusContractError("a status read requires EventLogReadContract")
    if contract.source in {StatusReadSource.WRITE_CHECKOUT, StatusReadSource.COORD_WORKTREE}:
        _validate_read_labels(contract)
        return contract.feature_dir
    if contract.source == StatusReadSource.COORD_BRANCH_REF:
        return contract.parser_feature_dir or contract.feature_dir
    raise StatusContractError(f"unsupported status read source: {contract.source}")


def read_event_log(contract: EventLogReadContract) -> list[StatusEvent]:
    """The Mission's transitions, for the surface *contract* declares."""
    from specify_cli.status import read_events  # noqa: PLC0415

    return read_events(_ledger_dir(contract))


def read_event_stream_log(contract: EventLogReadContract) -> EventStream:
    """The Mission's transitions and annotations, for the surface *contract* declares."""
    from specify_cli.status import read_event_stream  # noqa: PLC0415

    return read_event_stream(_ledger_dir(contract))


def read_status_snapshot(contract: EventLogReadContract) -> StatusSnapshot:
    """The Mission's current status, for the surface *contract* declares."""
    from specify_cli.status import materialize_snapshot  # noqa: PLC0415

    return materialize_snapshot(_ledger_dir(contract))


def current_wp_state(
    snapshot: StatusSnapshot,
    wp_id: str,
) -> CurrentWpState:
    """The lane, actor and role *snapshot* holds for *wp_id*; one that never moved is at ``Lane.GENESIS`` (FR-008).

    The role is its own served slot, never split off the compound actor string (#2861).
    """
    from specify_cli.status import (  # noqa: PLC0415
        CurrentWpState,
        Lane,
        actor_identity_str,
        is_discontinued,
    )

    state = snapshot.work_packages.get(wp_id)
    if not state:
        return CurrentWpState(Lane.GENESIS, None, None)
    try:
        lane = Lane(str(state.get("lane", Lane.GENESIS)))
    except ValueError:
        lane = Lane.GENESIS

    actor = state.get("actor")
    actor_key = actor_identity_str(actor) if actor is not None else ""
    role = state.get("role")
    return CurrentWpState(lane, actor_key or None, role, discontinued=is_discontinued(state))


__all__ = [
    "current_wp_state",
    "read_status_snapshot",
    "EventLogReadContract",
    "read_event_log",
    "read_event_stream_log",
    "refuse_status_write_into_lane_checkout",
]
