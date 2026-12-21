"""The active codebase ships no machine-specific home path.

This file used to test the canonical prompt-driven command templates under
``packs/built-in/missions/mission-steps/software-dev/`` (WP06 / T026). Core no
longer ships or reads those templates (core-consumes-only-01MA3P9W, FR-002): a
Mission's prompts come from its recorded definition, whose cleanliness is the
pack author's (Open Packs) concern. The template tests and their always-on lift
were retired (``tests/architectural/data/removed_tests.json``); the codebase-wide
check below has a surviving subject and stays.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit, pytest.mark.fast]

_FORBIDDEN_HOME_LITERAL = "/Users/" + "robe" + "rt/"

_REPO_ROOT = Path(__file__).parent.parent.parent
_ACTIVE_CODEBASE_PATHS: tuple[Path, ...] = (
    _REPO_ROOT / "src",
    _REPO_ROOT / "tests",
    _REPO_ROOT / "docs",
    _REPO_ROOT / "architecture",
    _REPO_ROOT / "research",
    _REPO_ROOT / "AGENTS.md",
    _REPO_ROOT / "README.md",
    _REPO_ROOT / "CHANGELOG.md",
)


def _active_codebase_files() -> list[Path]:
    """Return text files from the active codebase surface.

    `kitty-specs/` is intentionally excluded because the user wants to preserve
    historical artifacts there.
    """
    files: list[Path] = []
    for path in _ACTIVE_CODEBASE_PATHS:
        if path.is_file():
            files.append(path)
            continue
        files.extend(
            candidate
            for candidate in path.rglob("*")
            if candidate.is_file() and "__pycache__" not in candidate.parts and candidate.suffix != ".pyc"
        )
    return files


def test_no_user_specific_home_literal_in_active_codebase() -> None:
    """The active codebase must never ship a forbidden user-specific home path."""
    offenders = [
        path.relative_to(_REPO_ROOT).as_posix()
        for path in _active_codebase_files()
        if _FORBIDDEN_HOME_LITERAL in path.read_text(encoding="utf-8", errors="ignore")
    ]
    assert offenders == [], "Found forbidden user-specific home path literal in active codebase files: " + ", ".join(offenders)
