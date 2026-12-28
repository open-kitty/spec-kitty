"""A bounded child process: launched in its own group or session, killed as a tree, reaped within a bound.

One implementation, shared by the pre-review gate (``specify_cli.review.pre_review_gate``) and the
asset-guard runner (``specify_cli.status.guards.asset_runner``).

- :func:`launch_process_group` starts a child in a new session on POSIX
  (``start_new_session=True``) or a new process group on Windows (``CREATE_NEW_PROCESS_GROUP``).
- :func:`signal_process_tree` signals that child's whole tree: ``killpg`` TERM or KILL on POSIX,
  ``taskkill /T /F`` on Windows, where no TERM reaches a console tree. It never signals a process outside
  the child's group.
- :func:`terminate_and_reap` asks the tree to stop, escalates after a grace period and reaps the
  child, never waiting unboundedly on a pipe a grandchild that left the group still holds.
- :func:`run_bounded` runs one command to completion or to its deadline with bytes on stdin and
  capped output, and reports what happened as a :class:`BoundedResult`.

A grandchild that leaves the group itself (it calls ``setsid``) is out of reach of a group kill;
this module bounds the caller's wait on it, and does not claim to kill it. Two further limits apply
on Windows: ``taskkill /T`` walks parent PIDs from a live child, so a grandchild whose parent has
already exited cannot be reached; and once the child has exited by itself, killing "what is left of
the group" does nothing there.
"""

from __future__ import annotations

import contextlib
import os
import signal
import subprocess
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any, AnyStr, Protocol

#: How long a tree gets to stop after TERM before KILL, and to be reaped after KILL.
_DEFAULT_GRACE_S = 0.5


class _Signalable(Protocol):
    pid: int

    def poll(self) -> int | None: ...

    def terminate(self) -> None: ...

    def kill(self) -> None: ...


TreeKill = Callable[[Sequence[str]], "subprocess.CompletedProcess[str]"]
SignalTree = Callable[..., None]
ProcessWait = Callable[["subprocess.Popen[AnyStr]", float], tuple[AnyStr, AnyStr]]


def run_windows_taskkill(command: Sequence[str]) -> subprocess.CompletedProcess[str]:
    """Invoke Windows' tree-aware process terminator without a shell."""
    return subprocess.run(command, capture_output=True, text=True, check=False)


def _group_options(platform: str) -> dict[str, Any]:
    if platform == "nt":
        return {"creationflags": getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)}
    return {"start_new_session": True}


def launch_process_group(
    command: Sequence[str],
    *,
    cwd: Path,
    env: Mapping[str, str],
    text: bool = True,
    stdin: int | None = None,
    platform: str | None = None,
) -> subprocess.Popen[Any]:
    """Start *command* (no shell) in its own session (POSIX) or process group (Windows), stdout and stderr piped."""
    return subprocess.Popen(
        command,
        cwd=str(cwd),
        env=env,
        stdin=stdin,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=text,
        **_group_options(platform or os.name),
    )


def signal_process_tree(
    process: _Signalable,
    *,
    force: bool,
    platform: str | None = None,
    windows_tree_kill: TreeKill = run_windows_taskkill,
) -> None:
    """Signal the process group created for *process*: TERM, or KILL when *force* (POSIX).

    On Windows every request is ``taskkill /T /F``. Windows has no TERM a console child heeds: a
    ``taskkill /T`` without ``/F`` asks its windows to close, which a console process ignores, and the
    fallback then ended only the child, orphaning its grandchildren where a later ``/T /F``, which
    walks the tree from the child, no longer reached them. So the first request ends the tree.
    """
    platform = platform or os.name
    if platform == "nt":
        result = windows_tree_kill(["taskkill", "/PID", str(process.pid), "/T", "/F"])
        if result.returncode != 0 and process.poll() is None:
            # taskkill can race a child that is exiting by itself. If it fails while the child
            # is still alive, at least kill that child; never widen to other host processes.
            process.kill()
        return
    try:
        os.killpg(process.pid, signal.SIGKILL if force else signal.SIGTERM)
    except (OSError, ProcessLookupError):
        (process.kill if force else process.terminate)()


def terminate_and_reap(
    process: subprocess.Popen[AnyStr],
    *,
    wait: ProcessWait[AnyStr],
    empty: AnyStr,
    grace_s: float = _DEFAULT_GRACE_S,
    signal_tree: SignalTree = signal_process_tree,
) -> tuple[AnyStr, AnyStr]:
    """Ask *process*'s tree to stop, escalate to KILL after *grace_s*, and reap the child.

    On Windows both steps are the forced tree kill (``taskkill /T /F``), so the first grace is only the reap wait and the second taskkill is a no-op.

    Returns whatever ``wait`` drained, or ``(empty, empty)`` when a grandchild that left the
    group keeps the pipes open: the dead child is then reaped by PID instead of draining forever.
    """
    signal_tree(process, force=False)
    try:
        return wait(process, grace_s)
    except subprocess.TimeoutExpired:
        signal_tree(process, force=True)
        try:
            return process.communicate(timeout=grace_s)
        except subprocess.TimeoutExpired:
            with contextlib.suppress(Exception):
                process.wait(timeout=grace_s)
            return empty, empty


@dataclass(frozen=True)
class BoundedResult:
    """What :func:`run_bounded` observed.

    ``returncode`` is ``None`` when the child was stopped (timeout or output over the cap) before it
    exited by itself. ``truncated`` means stdout exceeded the cap; ``stdout`` then holds the first
    ``stdout_cap`` bytes only.
    """

    returncode: int | None
    stdout: bytes
    stderr: bytes
    timed_out: bool
    truncated: bool
    elapsed_s: float


class _CappedReader(threading.Thread):
    """Read one pipe until EOF, keeping at most ``cap`` bytes; signal ``overflow`` past the cap."""

    def __init__(self, pipe: IO[bytes], cap: int, overflow: threading.Event | None) -> None:
        super().__init__(daemon=True)
        self._pipe = pipe
        self._cap = cap
        self._overflow = overflow
        self._chunks: list[bytes] = []
        self._size = 0
        self.truncated = False

    def run(self) -> None:
        with contextlib.suppress(OSError, ValueError):
            while chunk := os.read(self._pipe.fileno(), 65536):
                room = self._cap - self._size
                if len(chunk) > room:
                    self._chunks.append(chunk[: max(room, 0)])
                    self._size = self._cap
                    self.truncated = True
                    if self._overflow is not None:
                        self._overflow.set()
                        return
                    continue
                self._chunks.append(chunk)
                self._size += len(chunk)

    def data(self) -> bytes:
        return b"".join(self._chunks)


def _feed(pipe: IO[bytes] | None, data: bytes) -> None:
    if pipe is None:
        return
    with contextlib.suppress(OSError, ValueError):
        pipe.write(data)
    with contextlib.suppress(OSError, ValueError):
        pipe.close()


def _wait_for_exit_or_event(process: subprocess.Popen[bytes], deadline: float, event: threading.Event) -> bool:
    """Wait until *process* exits, *event* is set or *deadline* passes; True when the child exited."""
    while True:
        remaining = deadline - time.monotonic()
        if event.is_set():
            return process.poll() is not None
        if remaining <= 0:
            return process.poll() is not None
        try:
            process.wait(timeout=min(0.05, remaining))
            return True
        except subprocess.TimeoutExpired:
            continue


def _stop_tree(process: subprocess.Popen[bytes], grace_s: float, signal_tree: SignalTree) -> None:
    """TERM the tree, KILL it after *grace_s*, and reap the child within another *grace_s*.

    On Windows both steps are the forced tree kill (``taskkill /T /F``), so the first grace is only the reap wait and the second taskkill is a no-op.
    """
    if process.poll() is None:
        signal_tree(process, force=False)
        with contextlib.suppress(subprocess.TimeoutExpired):
            process.wait(timeout=grace_s)
    # KILL what is left of the group even when the child itself is gone: a grandchild in the
    # group may still hold the pipes.
    with contextlib.suppress(Exception):
        signal_tree(process, force=True)
    with contextlib.suppress(Exception):
        process.wait(timeout=grace_s)


def run_bounded(
    command: Sequence[str],
    *,
    stdin_bytes: bytes,
    cwd: Path,
    env: Mapping[str, str],
    timeout_s: float,
    stdout_cap: int,
    stderr_cap: int = 64 * 1024,
    grace_s: float = _DEFAULT_GRACE_S,
    signal_tree: SignalTree = signal_process_tree,
) -> BoundedResult:
    """Run *command* (no shell) in its own group with *stdin_bytes* on stdin, for at most *timeout_s*.

    stdout is read up to *stdout_cap* bytes; more than that stops the tree at once (``truncated``).
    At the deadline the tree is stopped (``timed_out``). After the child exits, anything left in
    its group is killed, so a grandchild holding the pipe cannot keep the caller waiting.

    Worst case, the call returns within ``timeout_s + 3 * grace_s`` plus thread scheduling: one
    grace after TERM, one after KILL, and one shared by both pipe readers (a grandchild that left
    the group can hold the pipes open). At the default grace of 0.5 s that is the limit plus 1.5 s.
    On Windows both steps are the forced tree kill (``taskkill /T /F``), so the first grace is only the reap wait and the second taskkill is a no-op.
    """
    started = time.monotonic()
    deadline = started + timeout_s
    process = launch_process_group(command, cwd=cwd, env=env, text=False, stdin=subprocess.PIPE)
    overflow = threading.Event()
    if process.stdout is None or process.stderr is None:
        raise RuntimeError("launch_process_group did not pipe stdout and stderr")
    out = _CappedReader(process.stdout, stdout_cap, overflow)
    err = _CappedReader(process.stderr, stderr_cap, None)
    feeder = threading.Thread(target=_feed, args=(process.stdin, stdin_bytes), daemon=True)
    for thread in (out, err, feeder):
        thread.start()
    try:
        exited = _wait_for_exit_or_event(process, deadline, overflow)
        if exited:
            # Drain what the child wrote, then clear its group so a lingering member cannot hold the pipe.
            out.join(timeout=max(0.0, min(grace_s, deadline - time.monotonic())))
            _stop_tree(process, grace_s, signal_tree)
        else:
            _stop_tree(process, grace_s, signal_tree)
    except BaseException:
        _stop_tree(process, grace_s, signal_tree)
        raise
    # Both readers share one deadline, so a pipe an escaped grandchild holds costs one grace, not two.
    readers_deadline = time.monotonic() + grace_s
    for thread in (out, err):
        thread.join(timeout=max(0.0, readers_deadline - time.monotonic()))
    timed_out = not exited and not out.truncated
    return BoundedResult(
        returncode=process.returncode if exited else None,
        stdout=out.data(),
        stderr=err.data(),
        timed_out=timed_out,
        truncated=out.truncated,
        elapsed_s=time.monotonic() - started,
    )


__all__ = [
    "BoundedResult",
    "launch_process_group",
    "run_bounded",
    "run_windows_taskkill",
    "signal_process_tree",
    "terminate_and_reap",
]
