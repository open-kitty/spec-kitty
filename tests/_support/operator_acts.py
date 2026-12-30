"""An operator's act about a work package, recorded in a test Mission's ledger as Core records it."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ulid import ULID

from specify_cli.status import InnerStateChanged, WPInnerStateDelta
from tests._support.status_seed import seed_status_events

#: What Core records for an operator while no authority source is named.
ASSERTED = {"kind": "operator", "basis": "asserted"}


def attestation(wp_id: str, *, event_id: str | None = None, lane_head: str | None = None, **changes: Any) -> InnerStateChanged:
    """The canceled-superseded attestation of *wp_id*; *changes* replace members of the record."""
    record: dict[str, Any] = {
        "event_id": event_id or str(ULID()),
        "wp_id": wp_id,
        "at": "2026-12-30T00:00:00+00:00",
        "actor": "operator",
        "delta": WPInnerStateDelta(note="checked"),
        "policy_metadata": {"attestation": "canceled_superseded", **({"lane_head": lane_head} if lane_head else {})},
        "authority": ASSERTED,
    }
    return InnerStateChanged(**{**record, **changes})


def attest_superseded(feature_dir: Path, wp_id: str, *, lane_head: str | None = None) -> None:
    """Record the attestation of *wp_id* in the ledger of the Mission in *feature_dir*."""
    seed_status_events(feature_dir, [attestation(wp_id, lane_head=lane_head)])
