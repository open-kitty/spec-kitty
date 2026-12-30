"""#6715: ``move-task`` and ``accept`` refuse a hollow or self-reviewed lanes/coord work package.

Background (#6715, P0). On a ``coord`` Mission a work package claimed by ``claude`` through
``agent action implement``, with nothing committed to its owned file and its subtask ticked,
auto-walked ``in_progress -> for_review -> in_review -> approved`` on an unforced
``move-task --to approved --agent claude --note lgtm`` at exit 0: the lanes readiness gate counts
commits and the coord lane carries tool bookkeeping commits (the planning-artifact merge, "chore:
Start WP02 implementation", merges of the Mission branch). ``accept --lenient`` then passed too.

The move is now judged by the recorded lifecycle's guards (Open Packs v0.6.0:
``implementation-ready``, an owned-file change in the evidence window, and ``review-independent``:
roles differ, and profile or tool differs). Core's interim checks are retired for every
definition (Operator ruling, 28 Dec 2026).

* :func:`test_hollow_self_approval_is_refused_at_the_move` -- the issue's exact flow, coord and
  lanes; under coord the lane provably carries bookkeeping commits that do not count, and the
  guard refuses; under lanes nothing was committed and the readiness gate refuses first.
* :func:`test_a_non_owned_lane_commit_does_not_count` -- a commit outside the owned files defeats
  the commit count but not the evidence guard.
* :func:`test_self_approval_with_real_work_is_not_independent` -- a real owned commit approved by
  its own implementer is refused by ``review-independent`` (the implementer recorded as
  ``claude:claude-opus:implementer-ivan``, the approver as bare ``claude``: a profile recorded on one
  side only never separates); :func:`test_the_same_agent_under_another_profile_is_independent` --
  the same agent with a different ``--profile``, recorded on both sides, is another identity and
  is allowed (coord, lanes and single_branch).
* :func:`test_real_work_with_independent_review_moves_accepts_and_consolidates` -- the positive
  control with unforced moves end to end.

Drives the REAL CLI in an isolated HOME, reusing the WP01 fixture helpers.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from tests.integration.test_6715_consolidate_lane_evidence import (
    _Mission,
    _commit_owned,
    _commit_specs,
    _git,
    _sk,
    _workspace_for,
    lanes_of,
    on_target,
    setup_mission,
)

pytestmark = [pytest.mark.usefixtures("real_events"), pytest.mark.integration, pytest.mark.git_repo, pytest.mark.timeout(1200)]

_RESEARCH = "research/notes.md"
_IVAN = "claude:claude-opus:implementer-ivan"
#: How Open Packs v0.6.0's ``implementation-ready`` guard names a work package with no owned change.
_GUARD_IMPLEMENTATION_MISSING = "guard 'implementation-ready' fail: IMPLEMENTATION_MISSING: no change to WP02's owned_files"
#: How its ``review-independent`` guard names an approver not separated from the implementer.
_GUARD_NOT_SEPARATED = "guard 'review-independent' fail: The reviewer (role 'reviewer', tool 'claude') is not separated from the implementer"


def _out(proc: subprocess.CompletedProcess[str]) -> str:
    """The run's stdout and stderr with every whitespace run collapsed (the console wraps long lines)."""
    return " ".join((proc.stdout + proc.stderr).split())


def _move(mission: _Mission, wp: str, to: str, *extra: str) -> subprocess.CompletedProcess[str]:
    return _sk(mission, "agent", "tasks", "move-task", wp, "--to", to, "--note", "lgtm", "--mission", mission.slug, *extra)


def _claim(mission: _Mission, wp: str, subtask: str, agent: str, *, topology: str) -> None:
    """Claim through the canonical claim path on every topology (on single_branch it records the
    claim base the explicit ``for_review`` gate counts commits from)."""
    del topology  # every topology claims the same way
    _sk(mission, "agent", "action", "implement", wp, "--agent", agent, "--mission", mission.slug, check=True)
    _commit_specs(mission.repo)
    _sk(mission, "agent", "tasks", "mark-status", subtask, "--status", "done", "--mission", mission.slug)


def _planning_commit(mission: _Mission) -> str:
    return str(json.loads((mission.feature_dir / "lanes.json").read_text(encoding="utf-8"))["planning_commit_sha"])


def _accept(mission: _Mission, *extra: str) -> subprocess.CompletedProcess[str]:
    _sk(mission, "agent", "acceptance-verdict", "--mission", mission.slug, "--criterion", "FR-001", "--result", "pass", "--actor", "operator", "--evidence", "qa")
    _commit_specs(mission.repo)
    proc = _sk(mission, "accept", "--mission", mission.slug, "--json", "--lenient", *extra)
    _commit_specs(mission.repo)
    return proc


def _json_payload(proc: subprocess.CompletedProcess[str]) -> dict[str, object]:
    """The JSON object accept printed on stdout (a refusal is one line, a report is indented)."""
    try:
        payload: dict[str, object] = json.loads(proc.stdout)
    except ValueError:
        payload = json.loads(proc.stdout.strip().splitlines()[-1])
    return payload


@pytest.mark.parametrize("topology", ["coord", "lanes"])
def test_hollow_self_approval_is_refused_at_the_move(tmp_path: Path, topology: str) -> None:
    mission = setup_mission(tmp_path, topology)
    _claim(mission, "WP02", "T2", "claude", topology=topology)
    lane_commits = int(_git(_workspace_for(mission, "WP02"), "rev-list", "--count", f"{_planning_commit(mission)}..HEAD"))

    moved = _move(mission, "WP02", "approved", "--agent", "claude")

    assert moved.returncode != 0, f"a hollow self-approval must be refused at the move. output:\n{_out(moved)[-2000:]}"
    if topology == "coord":
        # The commit count the lanes readiness gate reads is non-zero here (tool bookkeeping), so
        # only the owned-file evidence guard can have refused the move (on its first guarded edge).
        assert lane_commits > 0, "fixture: the coord lane carries bookkeeping commits"
        assert _GUARD_IMPLEMENTATION_MISSING in _out(moved), _out(moved)[-2000:]
    else:
        # Nothing was committed beyond the Mission branch: the lanes readiness gate refuses before any guard.
        assert "No implementation commits on lane branch" in _out(moved), _out(moved)[-2000:]
    assert lanes_of(mission).get("WP02") != "approved"


@pytest.mark.parametrize("topology", ["coord", "lanes"])
def test_a_non_owned_lane_commit_does_not_count(tmp_path: Path, topology: str) -> None:
    mission = setup_mission(tmp_path, topology)
    _claim(mission, "WP02", "T2", "claude", topology=topology)
    _commit_owned(mission, "WP02", "src/unrelated.py")

    moved = _move(mission, "WP02", "approved", "--agent", "claude")

    assert moved.returncode != 0, _out(moved)[-2000:]
    assert _GUARD_IMPLEMENTATION_MISSING in _out(moved), _out(moved)[-2000:]
    assert lanes_of(mission).get("WP02") != "approved"


def _implement_and_submit_as_ivan(mission: _Mission, topology: str) -> None:
    """``implementer-ivan`` claims WP02, commits its owned file and hands it to review.

    The submission is the implementer's own act, so the approval judged next is the approver's
    alone: an approval walked up from ``in_progress`` would record the approver as the submitter
    too (the ``next`` edge is an implementer act), never separated from itself.
    """
    _claim(mission, "WP02", "T2", _IVAN, topology=topology)
    _commit_owned(mission, "WP02", "tools/check.sh")
    _commit_specs(mission.repo)
    submitted = _move(mission, "WP02", "for_review", "--agent", _IVAN)
    assert submitted.returncode == 0, _out(submitted)[-2000:]
    _commit_specs(mission.repo)


@pytest.mark.parametrize("topology", ["coord", "lanes", "single_branch"])
def test_self_approval_with_real_work_is_not_independent(tmp_path: Path, topology: str) -> None:
    mission = setup_mission(tmp_path, topology)
    _implement_and_submit_as_ivan(mission, topology)

    refused = _move(mission, "WP02", "approved", "--agent", "claude")

    assert refused.returncode != 0, f"an unforced self-approval must be refused. output:\n{_out(refused)[-2000:]}"
    assert _GUARD_NOT_SEPARATED in _out(refused), _out(refused)[-2000:]
    assert "IMPLEMENTATION_MISSING" not in _out(refused), "the owned commit is evidence"
    assert lanes_of(mission).get("WP02") != "approved"


@pytest.mark.parametrize("topology", ["coord", "lanes", "single_branch"])
def test_the_same_agent_under_another_profile_is_independent(tmp_path: Path, topology: str) -> None:
    """The same agent with a different ``--profile``, recorded on both sides, is another identity and is allowed.

    On its own Mission: the refused self-approval above records its review claim (a bare
    ``claude``, not separated from the implementer), and ``review-independent`` judges every
    reviewer since the last reset, so the allowed approval needs a history of its own.
    """
    mission = setup_mission(tmp_path, topology)
    _implement_and_submit_as_ivan(mission, topology)

    allowed = _move(mission, "WP02", "approved", "--agent", "claude", "--profile", "reviewer-renata")

    assert allowed.returncode == 0, f"the same agent with another profile, recorded on both sides, is another identity. output:\n{_out(allowed)[-2000:]}"
    assert lanes_of(mission).get("WP02") == "approved"


def _implement_and_review(mission: _Mission, wp: str, subtask: str, owned_path: str, *, bare_approval: bool = False) -> None:
    """Unforced: ``alice`` implements and commits, ``bob`` claims the review and approves.

    With *bare_approval* the approval out of ``in_review`` passes no ``--agent``: the executor
    records the review claimer (``bob``), a real reviewer.
    """
    slug = mission.slug
    _claim(mission, wp, subtask, "alice", topology="coord")
    _commit_owned(mission, wp, owned_path)
    _commit_specs(mission.repo)
    _sk(mission, "agent", "tasks", "move-task", wp, "--to", "for_review", "--agent", "alice", "--note", "done", "--mission", slug, check=True)
    _sk(mission, "agent", "action", "review", wp, "--agent", "bob", "--mission", slug, check=True)
    approver = () if bare_approval else ("--agent", "bob")
    _sk(mission, "agent", "tasks", "move-task", wp, "--to", "approved", *approver, "--note", "lgtm", "--mission", slug, check=True)
    _commit_specs(mission.repo)


@pytest.mark.parametrize("topology", ["coord", "lanes"])
def test_real_work_with_independent_review_moves_accepts_and_consolidates(tmp_path: Path, topology: str) -> None:
    mission = setup_mission(tmp_path, topology)
    _implement_and_review(mission, "WP01", "T1", "src/m1/real.py")
    _implement_and_review(mission, "WP02", "T2", "tools/check.sh")
    _implement_and_review(mission, "WP03", "T3", "src/m3/real.py")
    _implement_and_review(mission, "WP04", "T4", f"kitty-specs/{mission.slug}/{_RESEARCH}")

    accepted = _accept(mission)
    assert accepted.returncode == 0, _out(accepted)[-3000:]
    consolidated = _sk(mission, "consolidate", "--mission", mission.slug)

    assert consolidated.returncode == 0, _out(consolidated)[-3000:]
    assert all(lane == "done" for lane in lanes_of(mission).values()), lanes_of(mission)
    assert on_target(mission, "tools/check.sh")


# ---------------------------------------------------------------- placeholder approver (review cycle 1)


def test_a_bare_approval_after_a_real_review_claim_moves_accepts_and_consolidates(tmp_path: Path) -> None:
    """``agent action review --agent bob`` then a bare approval: the approval is recorded as ``bob``."""
    mission = setup_mission(tmp_path, "coord")
    _implement_and_review(mission, "WP01", "T1", "src/m1/real.py")
    _implement_and_review(mission, "WP02", "T2", "tools/check.sh", bare_approval=True)
    _implement_and_review(mission, "WP03", "T3", "src/m3/real.py")
    _implement_and_review(mission, "WP04", "T4", f"kitty-specs/{mission.slug}/{_RESEARCH}")

    accepted = _accept(mission)
    assert accepted.returncode == 0, _out(accepted)[-3000:]
    consolidated = _sk(mission, "consolidate", "--mission", mission.slug)

    assert consolidated.returncode == 0, _out(consolidated)[-3000:]
    assert all(lane == "done" for lane in lanes_of(mission).values()), lanes_of(mission)
