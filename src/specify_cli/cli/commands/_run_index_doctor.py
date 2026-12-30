"""Leak-check doctor sibling for the run index (mission runindex-feature-runs-port).

Self-registering ``doctor run-index`` subcommand: scans the current project's
``.kittify/runtime/feature-runs.json`` for absolute ``run_dir`` values that are
not portable across a project copy/move, and reports each with a heal hint.
Reuses the exact classification the heal migration uses
(``runtime.next.run_index.absolute_run_dir_entries``), so "flagged by doctor" and
"fixed by migrate" never drift apart.

Registered via ``doctor.py``'s auto-discovery seam (any ``cli/commands/_*_doctor.py``
exposing ``register(app)``); mirrors ``_provenance_doctor.py``. Read-only — never
mutates state.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer

from runtime.next.run_index import FEATURE_RUNS_FILENAME, absolute_run_dir_entries
from specify_cli.core.paths import locate_project_root

from . import _doctor_shared
from ._doctor_shared import console

__all__ = ["register"]

#: No command rewrites the index (the release-candidate upgrade step that did is gone), so the
#: hint is the edit itself. The run store is always ``.kittify/runtime/runs/<run_id>``.
_HEAL_HINT = (
    f"edit .kittify/runtime/{FEATURE_RUNS_FILENAME}: replace each absolute run_dir with the portable form "
    ".kittify/runtime/runs/<run_id>, using that entry's own run_id (no command does this)"
)


def describe_leaks(project_path: Path) -> list[str]:
    """Human-readable description of every absolute-``run_dir`` leak (read-only)."""
    return [
        f"{FEATURE_RUNS_FILENAME}[{key}].run_dir={run_dir!r} (absolute; not portable across copy/move)" for key, run_dir in absolute_run_dir_entries(project_path)
    ]


def _run_index_audit(repo_root: Path, *, json_output: bool) -> None:
    """Entry point for ``doctor run-index``.

    Advisory (matches ``doctor provenance``): exits 1 when an absolute ``run_dir``
    leak is found so CI can gate on it if desired, but never mutates anything —
    healing is a hand edit of the index, which the hint describes.
    """
    leaks = describe_leaks(repo_root)

    if json_output:
        payload = {
            "leaks": leaks,
            "leak_count": len(leaks),
            "heal_hint": _HEAL_HINT if leaks else None,
        }
        console.print_json(json.dumps(payload, indent=2))
        raise typer.Exit(1 if leaks else 0)

    if not leaks:
        console.print("[green]Run index[/green]: no absolute run_dir leaks found.")
        raise typer.Exit(0)

    console.print(f"\n[bold yellow]Run-index finding(s)[/bold yellow] -- {len(leaks)} absolute run_dir(s)\n")
    for leak in leaks:
        console.print(f"  • [yellow]{leak}[/yellow]")
    console.print(f"\n  [dim]To heal a relocated run index,[/dim] {_HEAL_HINT}", soft_wrap=True)
    console.print()
    raise typer.Exit(1)


def register(app: typer.Typer) -> None:
    """Register the ``run-index`` subcommand onto *app* (doctor.py auto-discovery seam)."""

    @app.command(name="run-index")
    def run_index_command(
        json_output: Annotated[
            bool,
            typer.Option("--json", help="Machine-readable JSON output"),
        ] = False,
    ) -> None:
        """Flag absolute run_dir paths in the run index that break on copy/move (#5390).

        Scans .kittify/runtime/feature-runs.json for run_dir values stored as
        absolute paths (nonportable — a copied or moved project resolves the
        original folder's cursor). Read-only: it names the entries and the hand
        edit that repairs them; no command rewrites the index.

        Examples:
            spec-kitty doctor run-index
            spec-kitty doctor run-index --json
        """
        repo_root = _doctor_shared.resolve_project_root_or_exit(locate_project_root, json_output)
        _run_index_audit(repo_root, json_output=json_output)
