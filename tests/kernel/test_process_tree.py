"""The bounded child process (``kernel.process_tree.run_bounded``), observed through real processes.

These run a real interpreter: the guarantees are about real process groups and pipes.
"""

from __future__ import annotations

import os
import sys
import textwrap
import time
import types
from collections.abc import Sequence
from pathlib import Path

import pytest

from kernel.process_tree import BoundedResult, run_bounded

pytestmark = pytest.mark.integration

_POSIX_ONLY = pytest.mark.skipif(os.name == "nt", reason="observes a POSIX process group by PID")


def _script(tmp_path: Path, body: str) -> list[str]:
    path = tmp_path / "child.py"
    path.write_text(textwrap.dedent(body), encoding="utf-8")
    return [sys.executable, str(path)]


def _run(command: list[str], tmp_path: Path, *, timeout_s: float = 10.0, stdout_cap: int = 1024, stdin: bytes = b"") -> BoundedResult:
    return run_bounded(command, stdin_bytes=stdin, cwd=tmp_path, env=dict(os.environ), timeout_s=timeout_s, stdout_cap=stdout_cap)


def _alive(pid: int) -> bool:
    stat = Path(f"/proc/{pid}/stat")
    if stat.exists():
        # A killed orphan can linger as a zombie until its new parent reaps it; it is not running.
        try:
            return stat.read_text().rsplit(")", 1)[1].split()[0] != "Z"
        except (OSError, IndexError):
            return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _wait_gone(pid: int, bound_s: float = 3.0) -> bool:
    deadline = time.monotonic() + bound_s
    while time.monotonic() < deadline:
        if not _alive(pid):
            return True
        time.sleep(0.05)
    return not _alive(pid)


_SPAWN_GRANDCHILD = """\
import subprocess, sys, time
grandchild = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
(__import__("pathlib").Path("grandchild.pid")).write_text(str(grandchild.pid))
"""


def test_stdin_reaches_the_child_and_a_nonzero_exit_passes_through(tmp_path: Path) -> None:
    command = _script(tmp_path, "import sys\nsys.stdout.write(sys.stdin.read().upper())\nsys.exit(3)\n")

    result = _run(command, tmp_path, stdin=b"hello")

    assert result.returncode == 3
    assert result.stdout == b"HELLO"
    assert not result.timed_out and not result.truncated


def _assert_timeout_is_bounded(tmp_path: Path) -> None:
    command = _script(tmp_path, "import time\ntime.sleep(60)\n")

    result = _run(command, tmp_path, timeout_s=1.0)

    assert result.timed_out is True
    assert result.returncode is None
    assert result.elapsed_s < 3.0


def test_a_timeout_stops_the_child_within_the_bound(tmp_path: Path) -> None:
    _assert_timeout_is_bounded(tmp_path)


@pytest.mark.windows_ci
def test_a_timeout_stops_the_child_within_the_bound_on_windows(tmp_path: Path) -> None:
    """The same bound through ``CREATE_NEW_PROCESS_GROUP`` and ``taskkill /T``."""
    _assert_timeout_is_bounded(tmp_path)


@_POSIX_ONLY
def test_a_timeout_kills_a_grandchild_that_holds_stdout(tmp_path: Path) -> None:
    command = _script(tmp_path, _SPAWN_GRANDCHILD + "time.sleep(60)\n")

    result = _run(command, tmp_path, timeout_s=1.0)

    assert result.timed_out is True
    assert result.elapsed_s < 3.0
    assert _wait_gone(int((tmp_path / "grandchild.pid").read_text()))


@_POSIX_ONLY
def test_a_grandchild_left_holding_stdout_after_exit_neither_blocks_nor_survives(tmp_path: Path) -> None:
    command = _script(tmp_path, _SPAWN_GRANDCHILD + "print('done', flush=True)\n")

    result = _run(command, tmp_path, timeout_s=10.0)

    assert result.returncode == 0
    assert result.stdout.strip() == b"done"
    assert result.elapsed_s < 3.0
    assert _wait_gone(int((tmp_path / "grandchild.pid").read_text()))


def test_output_over_the_cap_stops_the_child_and_keeps_only_the_cap(tmp_path: Path) -> None:
    command = _script(tmp_path, "import sys, time\nsys.stdout.write('x' * 10000)\nsys.stdout.flush()\ntime.sleep(60)\n")

    result = _run(command, tmp_path, timeout_s=10.0, stdout_cap=100)

    assert result.truncated is True
    assert result.timed_out is False
    assert result.returncode is None
    assert result.stdout == b"x" * 100
    assert result.elapsed_s < 5.0


def test_output_at_the_cap_is_not_truncated(tmp_path: Path) -> None:
    command = _script(tmp_path, "import sys\nsys.stdout.write('y' * 100)\n")

    result = _run(command, tmp_path, stdout_cap=100)

    assert result.truncated is False
    assert result.returncode == 0
    assert result.stdout == b"y" * 100


def test_a_child_that_never_reads_stdin_does_not_block_the_caller(tmp_path: Path) -> None:
    command = _script(tmp_path, "print('ignored stdin')\n")

    result = _run(command, tmp_path, stdin=b"z" * (1024 * 1024))

    assert result.returncode == 0
    assert result.stdout.strip() == b"ignored stdin"


_STUBBORN_WITH_ESCAPED_GRANDCHILD = """\
import signal, subprocess, sys, time
signal.signal(signal.SIGTERM, signal.SIG_IGN)
# start_new_session puts the grandchild outside the group: the group kill cannot reach it, and it
# keeps stdout and stderr open.
subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], start_new_session=True)
time.sleep(60)
"""


@_POSIX_ONLY
def test_the_worst_case_stays_inside_the_limit_plus_two_seconds(tmp_path: Path) -> None:
    """A child that ignores TERM, and a grandchild out of the group holding both pipes (NFR-002)."""
    command = _script(tmp_path, _STUBBORN_WITH_ESCAPED_GRANDCHILD)
    started = time.monotonic()

    result = _run(command, tmp_path, timeout_s=1.0)

    assert result.timed_out is True
    assert time.monotonic() - started < 3.0


# --- Windows tree kill: the command line, observed by patching (no Windows here) -----------------
#
# These prove what ``signal_process_tree`` asks Windows to do: ``taskkill /T /F`` on every request,
# and the fallback when taskkill fails. They cannot prove on Linux that taskkill then ends a real
# grandchild: the ``windows_ci`` timeout tests run a real taskkill on Windows, but on a child with no
# grandchild, and the grandchild tests above are POSIX only.


class _Child:
    pid = 4242

    def __init__(self, *, alive: bool = True) -> None:
        self.alive = alive
        self.calls: list[str] = []

    def poll(self) -> int | None:
        return None if self.alive else 0

    def terminate(self) -> None:
        self.calls.append("terminate")

    def kill(self) -> None:
        self.calls.append("kill")


def _patched_windows(monkeypatch: pytest.MonkeyPatch, returncode: int) -> list[tuple[str, ...]]:
    import subprocess

    import kernel.process_tree as process_tree

    commands: list[tuple[str, ...]] = []

    def fake_run(command: Sequence[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        commands.append(tuple(command))
        return subprocess.CompletedProcess(command, returncode=returncode, stdout="", stderr="")

    # The module's own ``os`` and ``subprocess`` are replaced, not the real modules: pytest itself must
    # keep running on POSIX ``os`` while the code under test sees Windows.
    monkeypatch.setattr(process_tree, "os", types.SimpleNamespace(name="nt"))
    monkeypatch.setattr(process_tree, "subprocess", types.SimpleNamespace(run=fake_run))
    return commands


@pytest.mark.unit
@pytest.mark.fast
@pytest.mark.parametrize("force", [False, True], ids=["term", "kill"])
def test_on_windows_every_tree_signal_is_a_forced_tree_kill(monkeypatch: pytest.MonkeyPatch, force: bool) -> None:
    # A console child ignores the polite ``taskkill /T`` (WM_CLOSE). The fallback then killed only the
    # child, orphaning its grandchildren, which the later ``/T /F`` no longer reached through it.
    from kernel.process_tree import signal_process_tree

    commands = _patched_windows(monkeypatch, returncode=0)
    child = _Child()

    signal_process_tree(child, force=force)

    assert commands == [("taskkill", "/PID", "4242", "/T", "/F")]
    assert child.calls == []


@pytest.mark.unit
@pytest.mark.fast
@pytest.mark.parametrize("force", [False, True], ids=["term", "kill"])
def test_on_windows_a_failed_tree_kill_kills_a_child_still_alive_and_spares_one_already_gone(monkeypatch: pytest.MonkeyPatch, force: bool) -> None:
    from kernel.process_tree import signal_process_tree

    _patched_windows(monkeypatch, returncode=128)
    alive, gone = _Child(), _Child(alive=False)

    signal_process_tree(alive, force=force)
    signal_process_tree(gone, force=force)

    assert alive.calls == ["kill"]
    assert gone.calls == []
