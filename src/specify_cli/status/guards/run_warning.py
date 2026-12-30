"""Telling the user that a pack's code is about to run (ADR 2026-12-28-1, Decision 7).

The permission for that code to run is a file in the repository, so whoever checks out a
branch gets the permission with it. Core therefore names what it is about to run, and the
file that allows it, on stderr, every time and before the process starts. It is a warning:
it asks nothing and refuses nothing, and stdout (a command's ``--json`` output included)
is untouched.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from specify_cli.core.execution_grants import ExecutionGrant
    from specify_cli.status.guards.asset_runner import AssetExecutable


def warn_pack_code_runs(what: str, item: str, executable: AssetExecutable, grant: ExecutionGrant) -> None:
    """Name on stderr the pack code about to run: *what* (a guard, a run action) *item* is, its script and its grant.

    Every value quoted here is read from the repository, so each is shown as its ``repr``:
    a control character or a newline in one cannot hide or forge a line of the warning.
    """
    from runtime.next.mission_definition import PROVENANCE_FILE  # noqa: PLC0415 -- it imports the status package while it loads

    script = executable.assets_dir / executable.entry
    record = executable.assets_dir.parent / PROVENANCE_FILE
    print(
        f"Warning: Spec Kitty is about to run code from pack {grant.pack!r} with your privileges (your files, your network).\n"
        f"  Script: {_shown(script)} ({what} {item!r})\n"
        f"  Allowed by: {_shown(record)}, a file in this repository that records the permission as given by {grant.actor!r} at {grant.at!r}.\n"
        "  Anyone who can commit to the repository can add such a permission. If you do not trust this branch, review both files.",
        file=sys.stderr,
        flush=True,
    )


def _shown(path: Path) -> str:
    return repr(path.as_posix())


__all__ = ["warn_pack_code_runs"]
