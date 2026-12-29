"""The ``status.json`` audit shape registry knows every key a stored snapshot can carry (#6111).

Nothing writes ``status.json`` any more, but earlier releases stored ``StatusSnapshot``'s fields, so
``doctor mission-state --audit`` must not report Spec Kitty's own keys as ``UNKNOWN_SHAPE``. The
``meta.json`` side carries the same guard in ``test_shape_registry_writer_parity.py``.
"""

from __future__ import annotations

from dataclasses import fields

import pytest

from specify_cli.audit.shape_registry import KNOWN_TOP_LEVEL_KEYS_BY_ARTIFACT
from specify_cli.status.models import StatusSnapshot

pytestmark = [pytest.mark.fast]


def test_every_snapshot_writer_key_is_a_known_audit_key() -> None:
    """Snapshot writer keys ⊆ audit known keys — the anti-drift invariant."""
    audit_keys = KNOWN_TOP_LEVEL_KEYS_BY_ARTIFACT["status.json"]
    writer_keys = frozenset(field_.name for field_ in fields(StatusSnapshot))
    missing = writer_keys - audit_keys
    assert missing == set(), f"status.json writer keys missing from the audit shape registry (would be reported as UNKNOWN_SHAPE): {sorted(missing)}"
