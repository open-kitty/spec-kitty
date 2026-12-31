"""#8825 item 1: a kept lane's remedy line reads as text, and for ``WORKTREE_TIP_MOVED`` its commands work.

The line used to read ``... Nothing was removed., then run: spec-kitty doctor workspaces --prune``:
a garbled join after every guard sentence, a "remedy" that repeated the problem, and a backstop that
removes nothing from a lane holding work that never reached the landing ref.

The commands are taken from the rendered report and run as printed, from the repository root, in a
repository with no remote. Real repositories; the process probe is injected.
"""

from __future__ import annotations

import re
import shlex
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from specify_cli.consolidation import lane_cleanup
from specify_cli.consolidation.lane_cleanup import BACKSTOP_COMMAND, GuardedLaneRemover, LaneCleanupReport, LaneRetention
from specify_cli.coordination.coherence import NothingIsResidue
from specify_cli.git.destructive_guard import PROCESS_PROOF_UNAVAILABLE, WORKTREE_TIP_MOVED
from specify_cli.workspace.process_probe import ProcessProbeResult
from tests.consolidation.test_lane_remover_guard_binding import _LANE_BRANCH, _at_pass, _commit, _git, _idle, _item, _unavailable
from tests.consolidation.test_lane_remover_guard_binding import landed as landed  # noqa: F401 -- pytest fixture

pytestmark = [pytest.mark.git_repo]


def _cleanup(root: Path, worktree: Path, tip: str, *, probe: Callable[[object], ProcessProbeResult] = _idle) -> LaneCleanupReport:
    remover = GuardedLaneRemover(root, context=NothingIsResidue(), probe=probe)
    return lane_cleanup.apply([_item(worktree, tip)], remover, landing=_at_pass(root), retention=LaneRetention())


def _run_as_printed(root: Path, command: str) -> str:
    ran = subprocess.run(shlex.split(command), cwd=root, capture_output=True, text=True, check=False)
    assert ran.returncode == 0, f"{command}\n{ran.stderr}"
    return ran.stdout


@pytest.mark.parametrize("moved_by", ["a later commit", "a detached worktree"])
def test_the_moved_lane_remedy_lists_what_the_worktree_holds_and_removes_the_lane(moved_by: str, landed: tuple[Path, Path, str]) -> None:
    root, worktree, tip = landed
    late = _commit(worktree, "late.py", "z = 3\n") if moved_by == "a later commit" else None
    if late is None:
        _git(worktree, "checkout", "-q", "--detach")

    report = _cleanup(root, worktree, tip)

    [kept] = report.kept
    assert kept.code == WORKTREE_TIP_MOVED, kept
    assert worktree.exists() and _git(root, "branch", "--list", _LANE_BRANCH) != "", "fixture: the guard kept the lane"
    block = "\n".join(report.render_lines())
    assert BACKSTOP_COMMAND not in block, "the prune backstop removes nothing from a lane that moved after its landing"
    assert report.to_json(root)[0]["command"] is None

    listing, *removal = re.findall(r"`([^`]+)`", block)
    listed = [line.split()[0] for line in _run_as_printed(root, listing).splitlines()]
    assert [(late or "").startswith(sha) for sha in listed] == ([True] if late else []), "the listing shows the later commit, and only it"
    assert removal, block
    for command in removal:
        _run_as_printed(root, command)
    assert not worktree.exists()
    assert _git(root, "branch", "--list", _LANE_BRANCH) == ""


def test_a_guard_sentence_and_its_follow_up_command_are_joined_as_two_sentences(landed: tuple[Path, Path, str]) -> None:
    """Every guard refusal ends ``Nothing was removed.``; the follow-up command used to follow as ``., then run:``."""
    root, worktree, tip = landed

    report = _cleanup(root, worktree, tip, probe=_unavailable)

    [kept] = report.kept
    assert kept.code == PROCESS_PROOF_UNAVAILABLE and kept.command == BACKSTOP_COMMAND, kept
    remedy_line = report.render_lines()[2]
    assert ".," not in remedy_line, remedy_line
    assert BACKSTOP_COMMAND in remedy_line, "positive control: the follow-up command is still printed on that line"
