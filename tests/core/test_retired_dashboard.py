"""What the converging step does with the retired dashboard's runtime state when it cannot act (#5530).

The command-level cases (a running server is stopped, another program on the recorded PID
or the dashboard of another project is left alone, a link is not followed) are in
``tests/init/test_init_converges_released_project.py``. Two here need a process this
user may not stop, and a dry run against a live server; a stand-in for ``psutil.Process``
gives both. The third holds a damaged record.
"""

from __future__ import annotations

import sys
from pathlib import Path

import psutil
import pytest

from specify_cli.core import retired_dashboard
from specify_cli.core.retired_dashboard import remove_retired_dashboard_state

pytestmark = pytest.mark.unit

_META = ".kittify/.dashboard"
_BANNER = ".kittify/preflight-warning.json"


class _FakeProcess:
    """Stands in for ``psutil.Process`` so a test controls what the PID looks like."""

    def __init__(self, project: Path, *, deny: bool = False) -> None:
        self._project = project
        self._deny = deny
        self.terminated = False

    def cmdline(self) -> list[str]:
        return [sys.executable, "-m", "specify_cli.dashboard._server_main", str(self._project.resolve()), "9237", "token"]

    def terminate(self) -> None:
        if self._deny:
            raise psutil.AccessDenied(pid=4242)
        self.terminated = True

    def wait(self, timeout: float) -> None:
        del timeout


def _project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, server: _FakeProcess) -> Path:
    """A project holding both files as 3.2.7 wrote them: URL, port, token and PID; and the banner."""
    (tmp_path / ".kittify").mkdir()
    (tmp_path / _META).write_text("http://127.0.0.1:9237\n9237\ntoken\n4242\n", encoding="utf-8")
    (tmp_path / _BANNER).write_text("{}", encoding="utf-8")
    monkeypatch.setattr(retired_dashboard.psutil, "Process", lambda pid: server)
    return tmp_path


def test_server_that_cannot_be_stopped_keeps_its_record_and_warns(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project = _project(tmp_path, monkeypatch, _FakeProcess(tmp_path, deny=True))

    state = remove_retired_dashboard_state(project)

    assert (project / _META).exists(), "the only record of the server's PID is kept"
    assert any("PID 4242, port 9237" in warning for warning in state.warnings)
    assert not (project / _BANNER).exists()
    assert not state.errors


def test_dry_run_names_the_server_it_would_stop_and_removes_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    server = _FakeProcess(tmp_path)
    project = _project(tmp_path, monkeypatch, server)

    state = remove_retired_dashboard_state(project, dry_run=True)

    assert not server.terminated
    assert (project / _META).exists() and (project / _BANNER).exists()
    assert "Would stop the running dashboard server (PID 4242)" in state.changes
    assert any(change.startswith(f"Would remove {_BANNER}") for change in state.changes)


def test_damaged_record_does_not_stop_the_upgrade(tmp_path: Path) -> None:
    """A negative PID names no process; psutil refuses it with an error that must not escape."""
    (tmp_path / ".kittify").mkdir()
    (tmp_path / _META).write_text("http://127.0.0.1:9237\n9237\ntoken\n-1\n", encoding="utf-8")

    state = remove_retired_dashboard_state(tmp_path)

    assert not (tmp_path / _META).exists()
    assert not state.warnings and not state.errors
