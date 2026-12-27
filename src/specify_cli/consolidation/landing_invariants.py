"""Negative invariants are judged on the tree that lands (#5464; ADR 2026-07-23-2 Amendment 2026-12-27).

``accept`` must run before ``consolidate`` (``ACCEPTANCE_NOT_RECORDED``, #8241), so no surface it can
read holds the code that will land: it records every negative invariant as judged at landing
(``acceptance.matrix.enforce_negative_invariants``). This step makes that judgement. It runs inside
the reconciliation gate, after the landing passed reconciliation and before its PASS is recorded,
so a violation exits 1 into the single rollback door (``executor._run_lane_based_consolidation_locked``)
and the landing is rolled back, with no teardown. Nothing is written to the matrix.
"""

from __future__ import annotations

import json
import tempfile
from dataclasses import dataclass
from pathlib import Path

from specify_cli.consolidation.run_state import _MergeRunState
from specify_cli.core.git_ops import run_command

_MATRIX_FILENAME = "acceptance-matrix.json"
#: Error code of the refusal; the message ends with it.
LANDING_INVARIANT_VIOLATED = "LANDING_INVARIANT_VIOLATED"


def _git(main_repo: Path, *args: str) -> tuple[int, str, str]:
    code, out, err = run_command(["git", *args], capture=True, check_return=False, cwd=main_repo)
    return int(code), str(out), str(err)


def _landed_invariant_count(main_repo: Path, landed_sha: str, matrix_rel: str) -> int:
    """How many negative invariants the landed matrix declares (0 when it has none or no matrix)."""
    code, out, _err = _git(main_repo, "show", f"{landed_sha}:{matrix_rel}")
    if code != 0:
        return 0
    try:
        data = json.loads(out)
    except json.JSONDecodeError:
        # Not a refusal: the full read below (``read_acceptance_matrix``) raises ``JSONDecodeError``, which
        # propagates out of the reconciliation gate, and the executor's rollback door rolls the landing
        # back on it (without ``LANDING_INVARIANT_VIOLATED``).
        return 1
    invariants = data.get("negative_invariants") if isinstance(data, dict) else None
    return len(invariants) if isinstance(invariants, list) else 0


@dataclass(frozen=True)
class LandingJudgement:
    """The verdict on the landed tree: ``refusal`` is the operator message when the landing must be refused."""

    held: tuple[str, ...] = ()
    refusal: str | None = None


def _refused(message: str) -> LandingJudgement:
    return LandingJudgement(refusal=f"{message} Error code: {LANDING_INVARIANT_VIOLATED}.")


def judge_negative_invariants_at_landing(run: _MergeRunState, landed_sha: str) -> LandingJudgement:
    """Judge every negative invariant of the Mission on the landed tree ``landed_sha``.

    The tree is a detached temporary worktree at ``landed_sha``, so a ``custom_command`` invariant
    runs on exactly the content that landed and on nothing else in the checkout. A Mission with no
    acceptance matrix, or none with negative invariants, is not checked (an empty judgement). The
    caller (the reconciliation gate) prints the verdict and exits 1 on a refusal.
    """
    from specify_cli.acceptance.post_consolidation import judge_invariants_at_landing

    try:
        mission_rel = run.target_feature_dir.relative_to(run.main_repo).as_posix()
    except ValueError:
        mission_rel = f"kitty-specs/{run.mission_slug}"
    if _landed_invariant_count(run.main_repo, landed_sha, f"{mission_rel}/{_MATRIX_FILENAME}") == 0:
        return LandingJudgement()
    with tempfile.TemporaryDirectory(prefix="spec-kitty-landing-") as scratch:
        tree = Path(scratch) / "tree"
        code, _out, err = _git(run.main_repo, "worktree", "add", "--detach", str(tree), landed_sha)
        if code != 0:
            return _refused(f"Could not check out the landed tree {landed_sha[:12]} to judge the Mission's negative invariants ({err.strip()}).")
        try:
            result = judge_invariants_at_landing(tree, tree / mission_rel, landing_ref=landed_sha, mission_slug=run.mission_slug)
        finally:
            _git(run.main_repo, "worktree", "remove", "--force", str(tree))
            _git(run.main_repo, "worktree", "prune")
    if result.violations:
        named = "; ".join(f"{v.invariant_id} ({v.result}): {v.evidence}" for v in result.violations)
        return _refused(
            f"The landed tree {landed_sha[:12]} of {run.mission_slug!r} violates its negative invariant(s): {named}. "
            "The landing is rolled back; remove the violation on the Mission's lane, have it approved again, then re-run consolidate."
        )
    return LandingJudgement(held=tuple(result.verified))
