"""Remove the runtime state the retired bundled dashboard left in a project (#5530).

The bundled dashboard (``spec-kitty dashboard``) was deleted. Stable 3.2.7 still
ships it, and a project that ran it holds two machine-written files this release
never reads: the daemon metadata file ``.kittify/.dashboard`` and the persisted
preflight banner ``.kittify/preflight-warning.json`` (never ignored, so git shows it).
``spec-kitty init`` on an existing project, and so ``spec-kitty upgrade``, removes
both (:func:`remove_retired_dashboard_state`).

A dashboard server started by 3.2.7 runs until it is stopped, and
``.kittify/.dashboard`` is the only record of its PID. Before that file goes, the
recorded process is stopped when its command line proves it is the dashboard
server of this project: 3.2.7 starts it with the project directory as an argument.
The record alone does not prove that, because a copied project carries the record
of the original. When it cannot be stopped (permission denied), the file is kept and a
warning names the PID and port, so the operator can stop it by hand.

Both are package-managed paths, removed through the ownership guard. A link is
never followed: a linked file, or a ``.kittify`` that is itself a link, is left alone.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import psutil

from specify_cli.asset_preservation import ManagedPathProver, guard_destructive_removal

__all__ = ["RetiredDashboardState", "remove_retired_dashboard_state"]

_DASHBOARD_META_RELPATH = ".kittify/.dashboard"
_RUNTIME_RELPATHS = (_DASHBOARD_META_RELPATH, ".kittify/preflight-warning.json")
_SERVER_MODULE = "specify_cli.dashboard"
_TERMINATE_TIMEOUT_S = 3.0


@dataclass
class RetiredDashboardState:
    """What one run did (or, on a dry run, would do) with the retired dashboard's runtime files."""

    changes: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def remove_retired_dashboard_state(project_path: Path, *, dry_run: bool = False) -> RetiredDashboardState:
    """Stop a recorded dashboard server and remove the retired dashboard's two runtime files.

    Idempotent: a project that holds neither file is left as it is and nothing is reported.
    """
    state = RetiredDashboardState()
    if (project_path / ".kittify").is_symlink():
        return state
    prover = ManagedPathProver(managed_relpaths=_RUNTIME_RELPATHS)
    for rel in _RUNTIME_RELPATHS:
        path = project_path / rel
        if path.is_symlink() or not path.is_file():
            continue
        if rel == _DASHBOARD_META_RELPATH:
            stopped, message = _stop_recorded_server(project_path, path, dry_run=dry_run)
            if message:
                (state.changes if stopped else state.warnings).append(message)
            if not stopped:
                continue
        try:
            guard_destructive_removal(path, project_path, prover=prover, dry_run=dry_run)
        except OSError as exc:
            state.errors.append(f"Failed to remove {rel}: {exc}")
            continue
        state.changes.append(f"{'Would remove' if dry_run else 'Removed'} {rel}, which the retired dashboard left behind")
    return state


def _recorded_pid(meta_path: Path) -> int | None:
    """Return the PID on line 4 of ``.kittify/.dashboard`` (URL, port, token, PID)."""
    try:
        lines = [line.strip() for line in meta_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    except (OSError, UnicodeDecodeError):
        return None
    if len(lines) < 4:
        return None
    try:
        pid = int(lines[3])
    except ValueError:
        return None
    return pid if pid > 0 else None


def _recorded_port(meta_path: Path) -> str:
    try:
        lines = [line.strip() for line in meta_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    except (OSError, UnicodeDecodeError):
        return "unknown"
    return lines[1] if len(lines) >= 2 else "unknown"


def _is_dashboard_of(project_path: Path, cmdline: list[str]) -> bool:
    """True when *cmdline* is the 3.2.7 dashboard server started for *project_path*."""
    return any(_SERVER_MODULE in part for part in cmdline) and str(project_path.resolve()) in cmdline


def _stop_recorded_server(project_path: Path, meta_path: Path, *, dry_run: bool) -> tuple[bool, str]:
    """Stop the dashboard server of *project_path* recorded in *meta_path*.

    Returns ``(may_remove_meta, message)``. The metadata file may go when no
    dashboard server of this project is running under the recorded PID (none
    recorded, process gone, or the PID belongs to another program or to another
    project's dashboard) or when the server was stopped. It stays when a running
    server could not be stopped.
    """
    pid = _recorded_pid(meta_path)
    if pid is None:
        return True, ""
    try:
        process = psutil.Process(pid)
        if not _is_dashboard_of(project_path, process.cmdline()):
            return True, ""
        if dry_run:
            return True, f"Would stop the running dashboard server (PID {pid})"
        process.terminate()
        try:
            process.wait(timeout=_TERMINATE_TIMEOUT_S)
        except psutil.TimeoutExpired:
            process.kill()
            process.wait(timeout=_TERMINATE_TIMEOUT_S)
    except psutil.NoSuchProcess:
        return True, ""
    except (psutil.AccessDenied, psutil.TimeoutExpired):
        return False, (
            f"A dashboard server from an older CLI may still be running (PID {pid}, port "
            f"{_recorded_port(meta_path)}) and could not be stopped; stop it by hand. "
            f"Kept {_DASHBOARD_META_RELPATH} as its only record."
        )
    return True, f"Stopped the running dashboard server (PID {pid})"
