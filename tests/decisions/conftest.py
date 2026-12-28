"""Decision tests record their Missions' rows through predetermined, contract-conformant acknowledgements (WP15).

The decisions service writes each decision row to the Events services; here the Mission is setup, so the
seams answer from :func:`~tests._support.ledger_harness.predetermined_ledger`. A test reads what Core sent
through the ``decision_ledger`` fixture (the same ledger, also when a wider autouse binds it).
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from tests._support.decision_rows import ledger_for_missions
from tests._support.ledger_harness import PredeterminedLedger, predetermined_ledger  # noqa: F401 -- pytest fixture re-export


@pytest.fixture(autouse=True)
def decision_ledger(predetermined_ledger: PredeterminedLedger) -> Iterator[PredeterminedLedger]:  # noqa: F811 -- the imported fixture, requested by name
    """The predetermined ledger every decision write of the test goes to; Missions made by ``decision_mission`` have started it."""
    with ledger_for_missions(predetermined_ledger):
        yield predetermined_ledger
