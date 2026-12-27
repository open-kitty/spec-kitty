"""#5464: consolidate judges every negative invariant on the tree that landed.

Drives :func:`judge_negative_invariants_at_landing` against a real git repository whose committed
acceptance matrix records a stale ``confirmed_absent`` (what ``accept`` or a hand edit could
leave): the recorded result is never trusted, only the landed tree decides.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from specify_cli.consolidation.landing_invariants import LANDING_INVARIANT_VIOLATED, LandingJudgement, judge_negative_invariants_at_landing

pytestmark = [pytest.mark.git_repo]

_SLUG = "landing-demo"


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


def _landed(tmp_path: Path, *, code: str, invariants: list[dict[str, object]], matrix_text: str | None = None) -> tuple[SimpleNamespace, str]:
    repo = tmp_path / "repo"
    (repo / "src" / "a").mkdir(parents=True)
    _git(repo.parent, "init", "-q", "-b", "main", str(repo))
    for key, value in (("user.email", "t@example.invalid"), ("user.name", "T"), ("commit.gpgsign", "false")):
        _git(repo, "config", key, value)
    (repo / "src" / "a" / "mod.py").write_text(code, encoding="utf-8")
    mission = repo / "kitty-specs" / _SLUG
    mission.mkdir(parents=True)
    if matrix_text is None:
        matrix_text = json.dumps({"mission_slug": _SLUG, "criteria": [], "negative_invariants": invariants})
    (mission / "acceptance-matrix.json").write_text(matrix_text, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "landed")
    run = SimpleNamespace(main_repo=repo, target_feature_dir=mission, mission_slug=_SLUG)
    return run, _git(repo, "rev-parse", "HEAD")


def _invariant(**overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "invariant_id": "NI-001",
        "description": "no FORBIDDEN_EVAL under src/",
        "verification_method": "grep_absence",
        "verification_command": "FORBIDDEN_EVAL",
        "scope": "src",
        # A stale or hand-set result: the landing must not trust it.
        "result": "confirmed_absent",
        "evidence": "trust me",
    }
    row.update(overrides)
    return row


def test_an_invariant_that_holds_on_the_landed_tree_lets_the_landing_stand(tmp_path: Path) -> None:
    run, sha = _landed(tmp_path, code="def run(x):\n    return x\n", invariants=[_invariant()])

    judgement = judge_negative_invariants_at_landing(run, sha)  # type: ignore[arg-type]

    assert judgement.refusal is None
    assert judgement.held == ("NI-001",)
    assert "spec-kitty-landing-" not in _git(run.main_repo, "worktree", "list"), "the scratch worktree is removed"


def test_a_violated_invariant_refuses_the_landing_whatever_the_matrix_records(tmp_path: Path) -> None:
    run, sha = _landed(tmp_path, code="def run(x):\n    return FORBIDDEN_EVAL(x)\n", invariants=[_invariant()])

    judgement = judge_negative_invariants_at_landing(run, sha)  # type: ignore[arg-type]

    assert judgement.refusal is not None
    assert "NI-001 (still_present)" in judgement.refusal and LANDING_INVARIANT_VIOLATED in judgement.refusal
    assert "spec-kitty-landing-" not in _git(run.main_repo, "worktree", "list")


def test_an_invariant_the_landing_cannot_judge_refuses(tmp_path: Path) -> None:
    run, sha = _landed(tmp_path, code="x = 1\n", invariants=[_invariant(verification_method="route_check", verification_command=None)])

    judgement = judge_negative_invariants_at_landing(run, sha)  # type: ignore[arg-type]

    assert judgement.refusal is not None and "NI-001 (pending)" in judgement.refusal


def test_a_mission_with_no_negative_invariants_is_not_checked_out(tmp_path: Path) -> None:
    run, sha = _landed(tmp_path, code="x = 1\n", invariants=[])

    assert judge_negative_invariants_at_landing(run, sha) == LandingJudgement()  # type: ignore[arg-type]
    assert len(_git(run.main_repo, "worktree", "list").splitlines()) == 1


def test_a_malformed_landed_matrix_raises_into_the_rollback_door(tmp_path: Path) -> None:
    # Not a LANDING_INVARIANT_VIOLATED refusal: the read raises, and the executor rolls the landing back on it.
    run, sha = _landed(tmp_path, code="x = 1\n", invariants=[], matrix_text='{"negative_invariants": [')

    with pytest.raises(json.JSONDecodeError):
        judge_negative_invariants_at_landing(run, sha)  # type: ignore[arg-type]
    assert "spec-kitty-landing-" not in _git(run.main_repo, "worktree", "list"), "the scratch worktree is removed"
