"""The no-implementation attestation value, pinned by its literal string (#6715).

Its flag is removed and none is recorded any more, but records already in a status log are still
read by this value, so they are never taken for a review approval. The assertion compares against a
literal, never against the module constant itself.
"""

from __future__ import annotations

import pytest

from specify_cli.consolidation import wp_evidence

pytestmark = [pytest.mark.unit, pytest.mark.fast]


def test_the_attestation_value_keeps_its_literal_value() -> None:
    assert wp_evidence.NO_IMPLEMENTATION == "no_implementation"
