"""Migration 4.0.0rc10: install the mission-events.jsonl append-only union merge driver.

Sibling of ``m_4_0_0rc5_decision_index_merge_driver.py``: it registers
``spec-kitty-mission-events`` (``.gitattributes`` entry and local git config) for
already-initialized clones, the way those migrations registered their own drivers.

A Mission's ``mission-events.jsonl`` is its committed progression record (Architect
ruling A of 23 Dec 2026, Crossroads Undertaking II). Two clones or lanes that each
append to it conflicted at the end of the file; under the Operator's ruling of the
same day ("Add a merge driver") they union both sides' rows instead, and the record's
reader refuses a union that holds more than one run. The reconciliation semantics live
in the driver command (``consolidation/drivers.py::run_mission_events_driver``).

``target_version`` is the installed package version (``4.0.0rc10``), never above it.
"""

from __future__ import annotations

from ..registry import MigrationRegistry
from ._merge_driver_seeding import DriverSpec, MergeDriverSeedingMigration

_DRIVERS: tuple[DriverSpec, ...] = (
    DriverSpec(
        config_key="spec-kitty-mission-events",
        name="Spec Kitty mission events append-only union merge",
        command="spec-kitty merge-driver-mission-events %O %A %B",
        pattern="kitty-specs/**/mission-events.jsonl",
    ),
)


@MigrationRegistry.register
class MissionEventsMergeDriverMigration(MergeDriverSeedingMigration):
    """Install the git merge driver for mission-events.jsonl (Crossroads II)."""

    migration_id = "4.0.0rc10_mission_events_merge_driver"
    description = "Install an append-only union git merge driver for mission-events.jsonl"
    target_version = "4.0.0rc10"
    drivers = _DRIVERS
    dry_run_summary = "Would install the mission-events.jsonl merge driver and .gitattributes entry"
