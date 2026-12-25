"""Read the per-PR module matrix from ``.github/ci-module-registry.yml``.

What is left of the coverage-honesty engine after the shrink-only guards were
retired (Operator decision 2026-12-25: Sonar covers that ground; #8569): the
registry reader and the row-to-test-directory resolver, which
``tests/ci/test_corpus_blocking_home.py`` still uses.
"""

from __future__ import annotations

import functools
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
TESTS_ROOT = REPO_ROOT / "tests"
DEFAULT_REGISTRY_PATH = REPO_ROOT / ".github" / "ci-module-registry.yml"


@functools.cache
def load_registry(path: Path | None = None) -> dict[str, Any]:
    """Parse ``.github/ci-module-registry.yml`` (PyYAML)."""
    registry_path = path or DEFAULT_REGISTRY_PATH
    return dict(yaml.safe_load(registry_path.read_text(encoding="utf-8")))


def registry_rows(path: Path | None = None) -> list[dict[str, Any]]:
    """The ``modules[]`` rows — the single data source for the per-PR matrix."""
    return [dict(row) for row in load_registry(path)["modules"]]


def resolve_test_dirs(row: dict[str, Any]) -> list[Path]:
    """A row's test directories with **module-tests.yml precedence**.

    Explicit ``test_dirs`` when the row declares them, else the ``tests/{module}``
    default. Never ``_canonical_test_mirror`` (the phantom ``tests/agent_utils``
    the authority bug produced — research D8/FR-003).
    """
    explicit = row.get("test_dirs")
    if isinstance(explicit, list) and explicit:
        return [REPO_ROOT / str(test_dir) for test_dir in explicit]
    return [TESTS_ROOT / str(row["module"])]
