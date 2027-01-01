"""The push base: the newest main commit whose run finished and that the commit under test descends from."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.ci import push_base
from scripts.ci.push_base import resolve_base

pytestmark = pytest.mark.fast

HEAD = "h" * 40


def _run(sha: str, conclusion: str) -> dict[str, str]:
    return {"head_sha": sha, "conclusion": conclusion}


def test_a_cancelled_or_skipped_run_is_passed_over_for_the_last_finished_one() -> None:
    """The changes of cancelled and dropped runs are then inside the newest run's diff."""
    runs = [_run("c" * 40, "cancelled"), _run("s" * 40, "skipped"), _run("r" * 40, "failure"), _run("g" * 40, "success")]
    assert resolve_base(runs, HEAD, lambda sha: True) == "r" * 40


def test_a_run_on_a_commit_that_is_not_an_ancestor_is_ignored() -> None:
    runs = [_run("x" * 40, "success"), _run("g" * 40, "success")]
    assert resolve_base(runs, HEAD, lambda sha: sha == "g" * 40) == "g" * 40


def test_a_run_on_the_commit_under_test_is_not_its_own_base() -> None:
    """A re-run would otherwise diff against itself and select nothing."""
    assert resolve_base([_run(HEAD, "success"), _run("g" * 40, "success")], HEAD, lambda sha: True) == "g" * 40


def test_no_finished_ancestor_run_means_no_base() -> None:
    """The caller then selects everything (fail-closed)."""
    assert resolve_base([_run("c" * 40, "cancelled")], HEAD, lambda sha: True) is None
    assert resolve_base([], HEAD, lambda sha: True) is None


@pytest.mark.parametrize(
    ("conclusions", "flags", "written"),
    [
        (("failure", "success"), ["--success-only"], "base=" + "1" * 40 + "\nfull=false\n"),
        (("failure",), ["--success-only"], "base=\nfull=true\n"),
        (("failure", "success"), [], "base=" + "0" * 40 + "\nfull=false\n"),
    ],
)
def test_a_caller_that_skips_work_builds_only_on_a_green_run(
    conclusions: tuple[str, ...], flags: list[str], written: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A red run proves nothing about its commit: with ``--success-only`` it is passed over, so its changes stay in the diff."""
    answer = {"workflow_runs": [_run(str(index) * 40, conclusion) for index, conclusion in enumerate(conclusions)], "status": "ahead"}
    monkeypatch.setattr(push_base, "_gh_json", lambda path: answer)
    output = tmp_path / "output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))

    assert push_base.main(["--workflow", "ci-windows.yml", "--head", HEAD, "--repo", "o/r", *flags]) == 0

    assert output.read_text(encoding="utf-8") == written
