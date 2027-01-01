"""Conservative selection of Python package work; never a second code-test routing map.

Two questions about a change, both answered "yes" on any doubt:

- ``build-required``: can it change the wheel or its install? No only when every path is
  documentation prose that no build input names, or belongs to another component.
- ``checks-required``: can it change a Python check of this repository that reads Python inputs?
  No only when every path belongs to another component and is plainly named: the tracked-filename
  gate judges every path's name, so an unusual name is left to it. A check that reads the content
  of every tracked file (Ruff, the conflict-marker scan) is not covered by this answer and runs
  regardless.

Another component is a tree this repository hosts that is built, tested and released on its own
line (``OTHER_COMPONENT_ROOTS``): the custody service under ``execution-service/`` is a Gradle
project with its own workflow (``execution-service.yml``). A root counts only while
``pyproject.toml`` keeps it out of the source distribution and no other string in that file can
reach it.

Unknown paths, metadata references, missing diff bases and configuration errors request the real
work. The workflows still publish their stable checks either way.
"""

from __future__ import annotations

import fnmatch
import os
from pathlib import Path
import re
import subprocess
import tomllib
from collections.abc import Iterator
from typing import Any

_SHA = re.compile(r"[0-9a-fA-F]{40}\Z")
# A plainly named path. One Python gate judges the *names* of all tracked paths, another
# component's included (tests/architectural/test_no_invalid_windows_filenames.py: characters Windows
# or a shell-substitution leak would leave). A path outside this set is left to that gate.
_PLAIN_NAME = re.compile(r"[\w./+@ -]+\Z")

#: Trees built, tested and released on their own line. Each needs the matching ``<root>**`` entry in
#: ``[tool.hatch.build.targets.sdist].exclude``; without it the root is treated as Python input.
OTHER_COMPONENT_ROOTS = ("execution-service/",)


def _strings(value: Any) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, child in value.items():
            yield str(key)
            yield from _strings(child)
    elif isinstance(value, list):
        for child in value:
            yield from _strings(child)


def _references(path: str, declared: str, root: Path) -> bool:
    # Treat exclusions as possible inputs too: false-positive builds are safe.
    pattern = declared.lstrip("/")
    if fnmatch.fnmatchcase(path, pattern) or fnmatch.fnmatchcase(path, f"{pattern.rstrip('/')}/*"):
        return True
    if "/" not in declared and fnmatch.fnmatchcase(Path(path).name, pattern):
        # Hatch's unanchored basename patterns match at every depth.
        return not declared.startswith("/")
    candidate = root / pattern
    if candidate.is_symlink():
        return root / path == candidate.resolve()
    return False


def _build_config(root: Path) -> tuple[dict[str, Any], dict[str, Any]] | None:
    """The ``[project]`` and ``[tool.hatch.build]`` tables, or None when the build cannot be read."""
    try:
        config = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
        project = config["project"]
        build = config["tool"]["hatch"]["build"]
        # Unknown build backends or any build hook need their own input contract. The wheel has no
        # build hook since core stopped fetching packs (core-consumes-only FR-002 deleted hatch_build.py).
        if config["build-system"]["build-backend"] != "hatchling.build" or build.get("hooks"):
            return None
        if not isinstance(project, dict) or not isinstance(build, dict):
            return None
        return project, build
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _names_component(declared: str, name: str) -> bool:
    """Whether a configured string can reach a tree called *name*: by name, or by a leading glob."""
    if name in declared:
        return True
    first = declared.lstrip("./").split("/", 1)[0]
    # A leading wildcard segment ("execution-*/...", "*/contracts") can match the tree. A bare
    # "*.ext" pattern is a basename pattern, not a directory one.
    return any(char in first for char in "*?[") and "/" in declared and fnmatch.fnmatchcase(name, first)


def _other_component_roots(root: Path) -> tuple[str, ...]:
    """The roots ``pyproject.toml`` keeps out of the distribution and names nowhere else."""
    tables = _build_config(root)
    if tables is None:
        return ()
    _project, build = tables
    try:
        config = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
        excluded = build["targets"]["sdist"]["exclude"]
    except (OSError, ValueError, KeyError, TypeError):
        return ()
    if not isinstance(excluded, list):
        return ()
    # Every string of the whole file: a uv source, a tool path or a build include may reach the tree.
    declared = list(_strings(config))
    roots = []
    for component in OTHER_COMPONENT_ROOTS:
        exclusion = f"{component}**"
        # Exactly one mention: the exclusion itself. Anything else may pull the tree into Python work.
        mentions = [value for value in declared if _names_component(value, component.rstrip("/"))]
        if mentions == [exclusion] and exclusion in excluded:
            roots.append(component)
    return tuple(roots)


def _split(paths: list[str], root: Path) -> list[str] | None:
    """The paths left after another component's are taken out; None when a path cannot be trusted."""
    if not paths or any(".." in Path(path).parts for path in paths):
        return None
    roots = _other_component_roots(root)
    return [path for path in paths if not (path.startswith(roots) and _PLAIN_NAME.match(path))] if roots else list(paths)


def requires_checks(paths: list[str], root: Path) -> bool:
    """Prove a nonempty change lies wholly in another component, or ask for the Python checks."""
    rest = _split(paths, root)
    return rest is None or bool(rest)


def requires_build(paths: list[str], root: Path) -> bool:
    """Prove a nonempty change is outside the package's build inputs, or ask for the wheel."""
    rest = _split(paths, root)
    if rest is None:
        return True
    if any(not path.startswith("docs/") or Path(path).suffix not in {".md", ".rst"} for path in rest):
        return True
    tables = _build_config(root)
    if tables is None:
        return True
    project, build = tables
    readme = project.get("readme")
    if isinstance(readme, str):
        # One file path to the build backend, not a Hatch pattern: anchor it, so a namesake under docs/ is no input.
        project = {**project, "readme": f"/{readme.lstrip('/')}"}
    inputs = list(_strings(project)) + list(_strings(build))
    return any(_references(path, declared, root) for path in rest for declared in inputs)


def changed_paths(root: Path) -> list[str] | None:
    """The changed paths of a pull request or a push, or None when no diff can be trusted.

    A push gives its base in ``BASE_SHA`` as well: the last main commit whose run was green
    (``scripts/ci/push_base.py --success-only``), so a red, cancelled or dropped run's changes are still counted.
    Merge-queue and manual runs always verify.
    """
    base = os.environ.get("BASE_SHA", "")
    head = os.environ.get("HEAD_SHA", "")
    if os.environ.get("EVENT_NAME") not in {"pull_request", "push"} or not _SHA.fullmatch(base) or not _SHA.fullmatch(head):
        return None
    if set(base) == {"0"} or set(head) == {"0"}:
        return None
    try:
        diff = subprocess.run(
            ["git", "diff", "--no-renames", "--name-only", "-z", base, head, "--"],
            cwd=root,
            capture_output=True,
            check=True,
        )
        return [path.decode("utf-8") for path in diff.stdout.split(b"\0") if path]
    except (OSError, subprocess.CalledProcessError, UnicodeError):
        return None


def select_from_environment(root: Path) -> bool:
    """Whether the wheel is built and installed; any uncertain diff verifies one."""
    paths = changed_paths(root)
    return paths is None or requires_build(paths, root)


def checks_from_environment(root: Path) -> bool:
    """Whether this repository's Python checks run; any uncertain diff runs them."""
    paths = changed_paths(root)
    return paths is None or requires_checks(paths, root)


if __name__ == "__main__":
    build = select_from_environment(Path.cwd())
    checks = checks_from_environment(Path.cwd())
    with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
        output.write(f"build-required={str(build).lower()}\n")
        output.write(f"checks-required={str(checks).lower()}\n")
    print("wheel/install verification: " + ("required (inputs changed or uncertain)" if build else "not needed (no package input changed)"))
    print("Python checks: " + ("required (inputs changed or uncertain)" if checks else "not needed (the change lies wholly in another component)"))
