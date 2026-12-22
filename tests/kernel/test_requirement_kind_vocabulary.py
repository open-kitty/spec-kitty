"""The requirement-kind vocabulary matches Charter's MissionType contract (ADR-0092, #8389).

Charter's contract (rc.7) declares ``requirementKinds[].prefix`` as ``^[A-Z]{1,8}$`` and
``coverage`` as one of ``gated``, ``reported`` or ``untracked``. Core's definition reader
and requirement-ID grammar both read this one module, so a drift here is a drift from
the contract.
"""

from __future__ import annotations

import re

import pytest

from kernel.requirement_kind_vocabulary import REQUIREMENT_KIND_COVERAGES, REQUIREMENT_PREFIX_PATTERN

pytestmark = pytest.mark.fast


def test_coverages_are_exactly_the_contract_values() -> None:
    assert frozenset({"gated", "reported", "untracked"}) == REQUIREMENT_KIND_COVERAGES


@pytest.mark.parametrize("prefix", ["C", "FR", "RISK", "ABCDEFGH"])
def test_contract_prefixes_are_accepted(prefix: str) -> None:
    assert re.fullmatch(REQUIREMENT_PREFIX_PATTERN, prefix)


@pytest.mark.parametrize("prefix", ["", "fr", "Fr", "F1", "ABCDEFGHI", "F-R"])
def test_prefixes_outside_the_contract_are_refused(prefix: str) -> None:
    assert re.fullmatch(REQUIREMENT_PREFIX_PATTERN, prefix) is None
