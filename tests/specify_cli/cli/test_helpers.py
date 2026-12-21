"""Integration tests for specify_cli.cli.helpers — T007.

Verifies that get_project_root_or_exit correctly resolves the main repo root
when called from a git worktree, exercising the real delegation chain through
the project_resolver shim → paths.locate_project_root (no mocking of the
resolver).
"""

from __future__ import annotations

import pytest

# The tests and helpers shared with this suite's always-on lift live once, in
# ``tests/architectural/_lifted_cli_project_root_resolution.py`` (#5015); importing a test is what makes pytest collect it here.
from tests.architectural._lifted_cli_project_root_resolution import (
    test_get_project_root_or_exit_succeeds_in_worktree as test_get_project_root_or_exit_succeeds_in_worktree,
)

pytestmark = [pytest.mark.unit, pytest.mark.fast]
