"""The decisions lock: one owner for its path, its waits and its refusal (#6763).

Every holder of the decisions lock goes through this module: the decision
write path (``decisions/service.py``: open, resolve, defer, cancel), the
reconciler (``doctor decisions --repair`` and its coordination-only ledger
copy), an owned ``next``'s ordered commit and ``agent decision
repair-runtime-lock``. None of them takes ``kernel.locks.machine_file_lock`` on
the sidecar itself, and none of them builds its own timeout message.

The refusal contract
--------------------
A wait that runs out raises :class:`~specify_cli.decisions.models.DecisionError`
built by :func:`lock_timeout_error`, and only that:

* **code** -- ``DECISION_LOCK_TIMEOUT`` (:attr:`DecisionErrorCode.LOCK_TIMEOUT`);
* **message** -- names the wait and the lock file, says another decision
  command holds it, that nothing was written under this lock, and to retry
  ("under this lock" keeps it true for an owned ``next``, whose advancement is
  already recorded before the commit takes the lock);
* **details** -- ``decision_id``, ``mission_slug``, ``lock_path`` and
  ``timeout_seconds``;
* **retryability** -- always retryable: the critical section never ran, so the
  same call can be made again. The code itself is the retryability signal;
  no envelope carries a separate ``retryable`` flag. :func:`is_lock_timeout` is
  the one predicate a
  caller uses to recognise it; a caller renders it in its own envelope and lets
  every other :class:`DecisionError` propagate unchanged.

Only the ACQUIRE is translated. An exception raised inside the held section
propagates as it is.

Lock order
----------
Every holder takes the one ledger-dir sidecar lock (:func:`decisions_lock`;
#4848, #5925, #6628). A decision row is written to the Events services inside
the writer's critical section; the service orders the Mission's ledger, so no
lock on an event log is taken (the event-log anchor of #6765 left with the
local log).
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path

from kernel.locks import LockAcquireTimeout, machine_file_lock
from specify_cli.decisions import store as _store
from specify_cli.decisions.models import DecisionError, DecisionErrorCode

#: ``lock_timeout_error`` is this module's own building block (every refusal is
#: raised from here), so it stays out of the export list; the tests import it to
#: pin the contract.
__all__ = [
    "ACQUIRE_TIMEOUT_S",
    "LOCK_FILENAME",
    "OPEN_WAIT_S",
    "RETRY_REMEDY",
    "decisions_lock",
    "is_lock_timeout",
    "lock_path",
]

#: The sidecar lock-only file guarding the decisions index RMW. Never the
#: payload path (``index.json`` itself): ``kernel.locks`` G1 wants a DEDICATED
#: lock-only path.
LOCK_FILENAME = "index.json.lock"

#: #7498: the clone-local exclusion that keeps the lock out of ``git status`` in
#: every checkout role. It lives in the COMMON-dir ``info/exclude`` (git honours
#: it for the repository root checkout and every linked worktree, and it is never
#: committed); ``**/`` matches any monorepo depth, like
#: ``coordination.coherence.is_decisions_runtime_lock``'s ``(?:^|/)`` anchor.
_EXCLUDE_PATTERN = f"**/kitty-specs/*/decisions/{LOCK_FILENAME}"

#: Bounded wait matching the NFR-002 10 s hold ceiling, used by every holder
#: except an open: a stuck holder fails loudly with :func:`lock_timeout_error`
#: rather than hanging the caller. Read at call time (``_lock.ACQUIRE_TIMEOUT_S``)
#: so a test can pin it for every holder at once.
ACQUIRE_TIMEOUT_S: float | None = 10.0

#: The refusal's closing remedy. A caller whose retry is unsafe (an owned
#: ``next`` whose advancement is already recorded) strips it and states its own.
RETRY_REMEDY = "; retry the command."

#: #4848 (operator ruling): an open waits WITHOUT a bound. The holder of the
#: decisions lock may be inside its opening row's write (and that write's
#: retries), so a bounded wait would fail an unrelated open of a different
#: decision. The lock is the only one a decision writer takes, so no wait can
#: close a cycle.
OPEN_WAIT_S: float | None = None


def lock_path(ledger_dir: Path) -> Path:
    """Return the sidecar lock path guarding ``decisions/index.json``.

    ``ledger_dir`` is the PRIMARY-partition dir ``service._ledger_dir`` resolves
    (#4966 AC-D2); every holder passes that same dir, so they all lock the same
    file.
    """
    return Path(_store.decisions_dir(ledger_dir) / LOCK_FILENAME)


def lock_timeout_error(
    held_lock: Path,
    *,
    timeout_s: float | None,
    mission_slug: str | None,
    decision_id: str | None,
) -> DecisionError:
    """Build THE decisions-lock refusal (see the module docstring's contract).

    ``mission_slug`` and ``decision_id`` are carried into ``details`` verbatim
    and may be ``None`` (``doctor decisions --repair`` and an owned ``next``
    have no decision id). ``timeout_s`` is ``None`` only for an unbounded wait,
    which cannot time out; the message still renders.
    """
    waited = "an unbounded wait" if timeout_s is None else f"{timeout_s:g}s"
    return DecisionError(
        code=DecisionErrorCode.LOCK_TIMEOUT,
        details={
            "decision_id": decision_id,
            "mission_slug": mission_slug,
            "lock_path": str(held_lock),
            "timeout_seconds": timeout_s,
        },
        message=(
            f"Timed out after {waited} waiting for the decisions lock {str(held_lock)!r}; "
            f"another decision command is holding it. Nothing was written under this lock{RETRY_REMEDY}"
        ),
    )


def is_lock_timeout(exc: BaseException) -> bool:
    """True when *exc* is the retryable decisions-lock refusal, and nothing else."""
    return isinstance(exc, DecisionError) and exc.code is DecisionErrorCode.LOCK_TIMEOUT


def _ensure_runtime_lock_excluded(held_lock: Path) -> None:
    """Make sure git never lists the runtime lock as an untracked change (#7498, FR-008).

    Best effort, and never a refusal: the lock exists BY DESIGN (release truncates,
    never unlinks: kernel ``locks`` G3), and the commit helper's refusal to stage it
    (``git.commit_helpers.safe_commit``) is the guarantee that no branch tracks it.
    An exclude cannot hide a lock some branch already tracks; that one is repaired by
    ``agent decision repair-runtime-lock``.
    """
    from kernel.git_topology import GitTopologyError
    from specify_cli.core.git_ops import exclude_from_git_index

    anchor = next((parent for parent in held_lock.parents if parent.is_dir()), None)
    if anchor is None:
        return
    try:
        # Outside a git repository the helper finds no exclude file and does nothing.
        # One read of ``info/exclude`` per acquire; only a missing line is appended,
        # so a clone is written once (NFR-002).
        exclude_from_git_index(anchor, [_EXCLUDE_PATTERN])
    except (GitTopologyError, OSError):
        return


@contextmanager
def decisions_lock(
    held_lock: Path,
    *,
    timeout_s: float | None,
    mission_slug: str | None,
    decision_id: str | None,
) -> Iterator[None]:
    """Hold the ledger-dir sidecar lock; a timed-out wait raises :func:`lock_timeout_error`.

    ``timeout_s=None`` waits without a bound. A timeout leaves nothing written,
    since the caller's critical section never ran.

    Before the first acquire in a clone, the lock is excluded from git (#7498).
    """
    _ensure_runtime_lock_excluded(held_lock)
    with ExitStack() as stack:
        try:
            stack.enter_context(machine_file_lock(held_lock, blocking=True, timeout_s=timeout_s))
        except LockAcquireTimeout as exc:
            raise lock_timeout_error(held_lock, timeout_s=timeout_s, mission_slug=mission_slug, decision_id=decision_id) from exc
        yield
