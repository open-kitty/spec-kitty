"""The shared migration-seed predicate (#6722).

A migration seed records ``{"tool": "migration:<id>", "role": "system",
"profile": null, "model": null}`` instead of a bare string. The writers that
minted such seeds are retired, but their rows stay in users' logs, so the seed
predicate stays shape-blind (FR-009): an actor is recognised as a migration seed
in its old string form and in its structured form.
"""

from __future__ import annotations

import pytest

from specify_cli.status.actor import build_system_actor
from specify_cli.status.models import is_migration_actor

pytestmark = [pytest.mark.fast]

_RUNTIME_IDENTITY = "migration:backfill_runtime_state"


def test_shared_prefix_predicate_is_shape_blind() -> None:
    assert is_migration_actor(_RUNTIME_IDENTITY) is True
    assert is_migration_actor(build_system_actor(_RUNTIME_IDENTITY)) is True
