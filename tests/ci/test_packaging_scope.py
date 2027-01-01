"""Prose and other-component optimizations cannot hide package inputs or uncertain changes."""

from pathlib import Path
import subprocess

import pytest

from scripts.ci.packaging_scope import checks_from_environment, requires_build, requires_checks, select_from_environment

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize(
    "paths",
    [
        ["src/kernel/clock.py"],
        ["hatch_build.py"],
        ["pyproject.toml"],
        ["uv.lock"],
        ["README.md"],
        ["LICENSE"],
        ["pins/read-service.source.yaml"],
        ["tests/conftest.py"],
        [".github/workflows/ci-quality.yml"],
        ["docs/changelog/CHANGELOG.md"],
        ["docs/../pyproject.toml"],
        [],
        ["docs/explanation.md", "src/probe.py"],
        ["docs/image.png"],
    ],
)
def test_all_shipping_or_uncertain_inputs_build(paths: list[str]) -> None:
    assert requires_build(paths, ROOT)


def test_non_input_documentation_prose_can_omit_wheel() -> None:
    assert not requires_build(["docs/development/example.md", "docs/reference/example.rst"], ROOT)


def test_a_readme_under_docs_is_not_the_declared_readme() -> None:
    assert not requires_build(["docs/README.md", "docs/development/README.md"], ROOT)
    assert requires_build(["README.md"], ROOT)


def _config(root: Path, extra: str = "") -> None:
    (root / "pyproject.toml").write_text(
        '[build-system]\nbuild-backend = "hatchling.build"\n[project]\nreadme = "README.md"\n[tool.hatch.build]\n' + extra,
        encoding="utf-8",
    )


def test_declared_and_symlinked_documentation_inputs_build(tmp_path: Path) -> None:
    _config(tmp_path)
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "intro.md").write_text("readme", encoding="utf-8")
    (tmp_path / "README.md").symlink_to("docs/intro.md")
    assert requires_build(["docs/intro.md"], tmp_path)
    assert not requires_build(["docs/other.md"], tmp_path)
    _config(tmp_path, '[tool.hatch.build.targets.wheel.force-include]\n"docs" = "package/docs"\n')
    assert requires_build(["docs/other.md"], tmp_path)


_WITH_A_BUILD_HOOK = '[build-system]\nbuild-backend = "hatchling.build"\n[project]\n[tool.hatch.build.hooks.custom]\npath = "hook.py"\n'


@pytest.mark.parametrize("config", ["", "[project]\n", "not toml", '[build-system]\nbuild-backend="other"\n', _WITH_A_BUILD_HOOK])
def test_bad_or_unknown_configuration_builds(tmp_path: Path, config: str) -> None:
    (tmp_path / "pyproject.toml").write_text(config, encoding="utf-8")
    assert requires_build(["docs/example.md"], tmp_path)


def test_git_diff_errors_and_non_pr_events_build(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EVENT_NAME", "push")
    assert select_from_environment(tmp_path)
    monkeypatch.setenv("EVENT_NAME", "pull_request")
    monkeypatch.setenv("BASE_SHA", "0" * 40)
    monkeypatch.setenv("HEAD_SHA", "b" * 40)
    assert select_from_environment(tmp_path)
    monkeypatch.setenv("BASE_SHA", "a" * 40)
    assert select_from_environment(tmp_path)  # not a git repository


def test_real_diff_positive_and_negative_controls(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _config(tmp_path)
    (tmp_path / "docs").mkdir()
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)

    def git(*args: str) -> str:
        return subprocess.check_output(["git", "-c", "user.name=CI", "-c", "user.email=ci@example.test", *args], cwd=tmp_path, text=True).strip()

    git("add", "pyproject.toml")
    git("commit", "-qm", "initial")
    base = git("rev-parse", "HEAD")
    monkeypatch.setenv("EVENT_NAME", "pull_request")
    monkeypatch.setenv("BASE_SHA", base)
    for path, expected in [("docs/explanation.md", False), ("README.md", True)]:
        (tmp_path / path).write_text("changed", encoding="utf-8")
        git("add", path)
        git("commit", "-qm", "update")
        monkeypatch.setenv("HEAD_SHA", git("rev-parse", "HEAD"))
        assert select_from_environment(tmp_path) is expected
    # Rename detection otherwise reports only docs/moved.md, hiding deletion
    # of the declared root readme from the selector.
    monkeypatch.setenv("BASE_SHA", git("rev-parse", "HEAD"))
    git("mv", "README.md", "docs/moved.md")
    git("commit", "-qm", "move a package input into documentation")
    monkeypatch.setenv("HEAD_SHA", git("rev-parse", "HEAD"))
    assert select_from_environment(tmp_path)


# --- Another component's files (the custody service under execution-service/) -----------------------

_CUSTODY = "execution-service/custody-core/src/main/java/org/openkitty/custody/Custody.java"


def test_a_change_inside_another_component_needs_no_python_work() -> None:
    assert not requires_build([_CUSTODY, "execution-service/README.md"], ROOT)
    assert not requires_checks([_CUSTODY, "execution-service/tools/custody"], ROOT)


def test_another_component_with_its_changelog_entry_builds_no_wheel_but_keeps_the_checks() -> None:
    paths = [_CUSTODY, "docs/changelog/unreleased/example.added.md"]
    assert not requires_build(paths, ROOT)
    assert requires_checks(paths, ROOT)  # the terminology guard and the fast gates read docs/


@pytest.mark.parametrize(
    "paths",
    [
        [_CUSTODY, "src/specify_cli/services/client.py"],
        [_CUSTODY, ".github/workflows/execution-service.yml"],
        ["execution-service/../pyproject.toml"],
        ["execution-service-other/file.txt"],
        ["docs/development/example.md"],
        [],
    ],
)
def test_anything_outside_the_other_component_keeps_the_python_checks(paths: list[str]) -> None:
    assert requires_checks(paths, ROOT)


_EXCLUDED = '[tool.hatch.build.targets.sdist]\nexclude = ["execution-service/**"]\n'


@pytest.mark.parametrize(
    ("extra", "another_component"),
    [
        (_EXCLUDED, True),
        ("", False),  # not declared out of the distribution
        ('[tool.hatch.build.targets.sdist]\nexclude = ["execution-service/docs/**"]\n', False),
        (_EXCLUDED + '[tool.hatch.build.targets.wheel.force-include]\n"execution-service/contracts" = "pkg/contracts"\n', False),
        (_EXCLUDED + '[tool.hatch.build.targets.wheel.force-include]\n"./execution-service/contracts" = "pkg/contracts"\n', False),
        (_EXCLUDED + '[tool.hatch.build.targets.wheel]\ninclude = ["execution-*/contracts/**"]\n', False),
        (_EXCLUDED + '[tool.uv.sources]\nclient = { path = "execution-service/client" }\n', False),
        (_EXCLUDED + '[tool.hatch.build.targets.wheel]\nexclude = ["*.png", "docs/**"]\n', True),  # unrelated patterns do not count
    ],
)
def test_a_tree_is_another_component_only_while_the_build_keeps_it_out(tmp_path: Path, extra: str, another_component: bool) -> None:
    _config(tmp_path, extra)
    assert requires_checks(["execution-service/build.gradle.kts"], tmp_path) is not another_component
    assert requires_build(["execution-service/build.gradle.kts"], tmp_path) is not another_component


def test_a_push_is_judged_by_its_changes_since_the_given_base(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _config(tmp_path, _EXCLUDED)
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)

    def git(*args: str) -> str:
        return subprocess.check_output(["git", "-c", "user.name=CI", "-c", "user.email=ci@example.test", *args], cwd=tmp_path, text=True).strip()

    def commit(path: str) -> str:
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text("changed", encoding="utf-8")
        git("add", path)
        git("commit", "-qm", path)
        return git("rev-parse", "HEAD")

    git("add", "pyproject.toml")
    git("commit", "-qm", "initial")
    base = git("rev-parse", "HEAD")
    monkeypatch.setenv("EVENT_NAME", "push")
    monkeypatch.setenv("BASE_SHA", base)
    monkeypatch.setenv("HEAD_SHA", commit("execution-service/settings.gradle.kts"))
    assert not select_from_environment(tmp_path)
    assert not checks_from_environment(tmp_path)
    # A dropped run's Python change still counts: the base is the last commit whose run was green.
    commit("src/probe.py")
    monkeypatch.setenv("HEAD_SHA", commit("execution-service/build.gradle.kts"))
    assert select_from_environment(tmp_path)
    assert checks_from_environment(tmp_path)
    # No base (no finished run found) and a merge-queue run both verify.
    monkeypatch.setenv("BASE_SHA", "")
    assert checks_from_environment(tmp_path)
    monkeypatch.setenv("BASE_SHA", base)
    monkeypatch.setenv("EVENT_NAME", "merge_group")
    assert select_from_environment(tmp_path)
    assert checks_from_environment(tmp_path)


def test_an_unusually_named_path_in_another_component_is_left_to_the_filename_gate() -> None:
    """That gate judges every tracked path's name; the scope must not skip it for a name it would refuse."""
    from tests.architectural.test_no_invalid_windows_filenames import SHELL_EXPANSION_TELLTALE_CHARS, WINDOWS_ILLEGAL_CHARS

    for char in (*WINDOWS_ILLEGAL_CHARS, *SHELL_EXPANSION_TELLTALE_CHARS):
        assert requires_checks([f"execution-service/docs/odd{char}name.md"], ROOT), char
    assert not requires_checks(["execution-service/docs/plain name-1.2_x+y@z.md", "execution-service/docs/caf\u00e9.md"], ROOT)
