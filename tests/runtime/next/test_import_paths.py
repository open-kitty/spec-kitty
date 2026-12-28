"""Runtime package extraction import invariants."""

from __future__ import annotations

import importlib

import pytest


pytestmark = [pytest.mark.unit, pytest.mark.fast]


def test_runtime_next_is_canonical_decision_home() -> None:
    decision = importlib.import_module("runtime.next.decision")

    assert decision.Decision.__module__ == "runtime.next.decision"
