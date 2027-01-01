"""The Windows suite's trigger reads the ``windows_ci`` marker itself, on a pull request and on a push.

The suite is the only home of the ``windows_ci`` tests. Its path filter lists some test files by
hand; the ``marked`` step of ``ci-windows.yml`` closes the rest, so the shipped shell is run here.
"""

from __future__ import annotations

import os
from pathlib import Path
import subprocess

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
# Built from parts: the Windows job finds its test files by this very text, and this file is not one.
_MARK = "@pytest.mark." + "windows_ci"
MARKER = f"import pytest\n\n\n{_MARK}\ndef test_it() -> None: ...\n"
PLAIN = "def test_it() -> None: ...\n"


def _changes_job() -> dict:
    workflow = yaml.safe_load((ROOT / ".github/workflows/ci-windows.yml").read_text(encoding="utf-8"))
    return workflow["jobs"]["changes"]


def _git(repo: Path, *args: str) -> str:
    return subprocess.check_output(["git", "-c", "user.name=CI", "-c", "user.email=ci@example.test", *args], cwd=repo, text=True).strip()


def _commit(repo: Path, path: str, text: str | None) -> str:
    target = repo / path
    if text is None:
        _git(repo, "rm", "-q", path)
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        _git(repo, "add", path)
    _git(repo, "commit", "-qm", path)
    return _git(repo, "rev-parse", "HEAD")


def _marked(repo: Path, base: str, head: str) -> str:
    script = next(step["run"] for step in _changes_job()["steps"] if step.get("id") == "marked")
    output = repo / "github-output"
    output.write_text("", encoding="utf-8")
    temp = repo.parent / "runner-temp"
    temp.mkdir(exist_ok=True)
    env = {**os.environ, "BASE_SHA": base, "HEAD_SHA": head, "GITHUB_OUTPUT": str(output), "RUNNER_TEMP": str(temp)}
    # The options GitHub gives a step with `shell: bash`: a failing pipe member fails the pipe.
    subprocess.run(["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", script], cwd=repo, env=env, check=True, capture_output=True)
    return output.read_text(encoding="utf-8").strip()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    _commit(root, "tests/unlisted/test_windows_thing.py", MARKER)
    _commit(root, "tests/unlisted/test_plain.py", PLAIN)
    return root


def test_a_changed_marked_test_file_runs_the_suite_although_no_filter_row_lists_it(repo: Path) -> None:
    base = _git(repo, "rev-parse", "HEAD")
    head = _commit(repo, "tests/unlisted/test_windows_thing.py", MARKER + "# edited\n")
    assert _marked(repo, base, head) == "changed=true"


@pytest.mark.parametrize(
    ("path", "text"),
    [
        ("tests/unlisted/test_large.py", MARKER + "# padding\n" * 40_000),  # far past a pipe buffer
        ("tests/unlisted/test_caf\u00e9 two.py", MARKER),
    ],
    ids=["large file", "non-ASCII name with a space"],
)
def test_a_new_marked_test_file_is_noticed_whatever_its_size_or_name(repo: Path, path: str, text: str) -> None:
    base = _git(repo, "rev-parse", "HEAD")
    assert _marked(repo, base, _commit(repo, path, text)) == "changed=true"


@pytest.mark.parametrize("after", [PLAIN, None], ids=["marker removed", "file deleted"])
def test_a_marked_test_that_loses_its_marker_or_is_deleted_still_counts(repo: Path, after: str | None) -> None:
    base = _git(repo, "rev-parse", "HEAD")
    head = _commit(repo, "tests/unlisted/test_windows_thing.py", after)
    assert _marked(repo, base, head) == "changed=true"


def test_unmarked_tests_and_other_trees_start_nothing(repo: Path) -> None:
    base = _git(repo, "rev-parse", "HEAD")
    _commit(repo, "tests/unlisted/test_plain.py", PLAIN + "# edited\n")
    _commit(repo, "execution-service/build.gradle.kts", "plugins {}\n")
    head = _commit(repo, "docs/guide.md", "prose\n")
    assert _marked(repo, base, head) == "changed=false"


@pytest.mark.parametrize("base", ["", "f" * 40], ids=["no base", "unknown base"])
def test_any_doubt_about_the_diff_runs_the_suite(repo: Path, base: str) -> None:
    assert _marked(repo, base, _git(repo, "rev-parse", "HEAD")) == "changed=true"


@pytest.mark.parametrize(
    ("full", "marked", "filtered", "expected"),
    [
        ("", "false", "false", "false"),
        ("", "false", "true", "true"),
        ("", "true", "false", "true"),
        ("true", "false", "false", "true"),  # a push with no green run to compare with
        ("false", "", "", ""),  # nothing decided: the job's `== 'true'` reads it as no
    ],
)
def test_marker_verdict_path_filter_and_missing_push_base_fold_into_the_one_output(full: str, marked: str, filtered: str, expected: str) -> None:
    from tests.ci._gh_expr import evaluate

    context = {
        "steps.push-base.outputs.full": full,
        "steps.marked.outputs.changed": marked,
        "steps.filter.outputs.windows_critical": filtered,
    }
    assert evaluate(_changes_job()["outputs"]["windows_critical"], context) == expected
