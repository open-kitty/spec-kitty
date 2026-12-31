"""The command that commits a Mission's uncommitted decision ledger (#8804).

``agent decision open`` and ``resolve`` write ``kitty-specs/<mission>/decisions/`` and
commit nothing: the ledger is committed by ``spec-commit`` and ``accept`` only (ADR
``2026-10-01-3``). A gate that refuses on a dirty checkout before ``accept`` therefore
meets the ledger as real dirt. When the ledger is all it refuses on, the gate names the
command that commits it instead of the generic "commit or stash" advice: stashing a
record the Mission needs is wrong, and the performer cannot guess the committer.

This module only builds the text. Who commits the ledger is unchanged.
"""

from __future__ import annotations

import shlex
from collections.abc import Iterable
from pathlib import Path

from kernel.paths import to_posix

__all__ = ["decision_ledger_commit_line"]

#: The commit message the printed command carries; the performer may change it.
_MESSAGE = "Record decisions"


def _files(path: str, checkout: Path) -> list[str]:
    """The files *path* names: itself, or every file under a collapsed ``dir/`` status entry."""
    if not path.endswith("/"):
        return [path]
    directory = checkout / path
    if not directory.is_dir():
        return []
    return sorted(to_posix(item.relative_to(checkout)) for item in directory.rglob("*") if item.is_file())


def decision_ledger_commit_line(paths: Iterable[str], *, checkout: Path, mission_slug: str) -> str | None:
    """The ``spec-kitty spec-commit`` line that commits *paths*, or ``None``.

    *paths* are a gate's refusing paths, relative to *checkout*, as ``git status``
    lists them (a wholly untracked directory is one ``dir/`` entry). The line is
    returned only when every one of them is a decision-ledger file of
    *mission_slug*; any other path, another Mission's ledger included, returns
    ``None`` so the gate keeps its own advice. The decision service's runtime lock
    is never named: it stays untracked by design (#5925).
    """
    from mission_runtime import MissionArtifactKind, kind_for_mission_file

    from specify_cli.coordination.coherence import is_decisions_runtime_lock

    ledger: list[str] = []
    for path in paths:
        files = _files(to_posix(path), checkout)
        if not files:
            return None
        for file in files:
            if is_decisions_runtime_lock(file):
                continue
            if kind_for_mission_file(file, mission_slug=mission_slug) is not MissionArtifactKind.DECISION_LEDGER:
                return None
            if file not in ledger:
                ledger.append(file)
    if not ledger:
        return None
    quoted = " ".join(shlex.quote(file) for file in ledger)
    return f'spec-kitty spec-commit --mission {shlex.quote(mission_slug)} -m "{_MESSAGE}" {quoted}'
