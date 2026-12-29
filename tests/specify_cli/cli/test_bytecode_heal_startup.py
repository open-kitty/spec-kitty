"""#4124 regression: a corrupt ``.pyc`` of a module app assembly imports must not crash CLI startup.

Field symptom (Windows training machine, 2026-09-09): an interrupted
``uv tool install`` left a truncated ``base.cpython-*.pyc``; every
``spec-kitty`` command, ``dashboard`` included, died at app assembly with
``AttributeError: 'bytes' object has no attribute 'co_filename'`` /
``ValueError: bad marshal data`` before any command ran, because
``cli/commands/upgrade.py`` then imported the migration chain at module level.

The regression runs against an isolated copy of ``src/`` (PYTHONPATH-first,
so it shadows the editable install) so the shared checkout's ``__pycache__``
is never corrupted for parallel workers.
"""

from __future__ import annotations

import pytest

# The test lives once, in ``tests/architectural/_lifted_cli_bytecode_heal_startup.py`` (#5015);
# importing it is what makes pytest collect it here.
from tests.architectural._lifted_cli_bytecode_heal_startup import (
    test_corrupt_startup_pyc_does_not_crash_startup as test_corrupt_startup_pyc_does_not_crash_startup,
)

pytestmark = [pytest.mark.integration, pytest.mark.non_sandbox, pytest.mark.regression]
