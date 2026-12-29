"""Import path kept for two shipped migrations only.

``m_4_0_0rc8_backfill_migration_ledger`` and ``m_4_0_0rc8_stamp_globalize_commands``
import these names from ``..metadata``. A shipped migration's bytes define its
``content_hash`` (ADR 2026-10-17-1), so their import line is not edited: this module
goes with them when the migration chain is deleted. Everything else imports
:mod:`specify_cli.core.project_metadata`.
"""

from __future__ import annotations

from specify_cli.core.project_metadata import _LEGACY_MIGRATION_ID_MAP, MigrationRecord, ProjectMetadata

__all__ = ["_LEGACY_MIGRATION_ID_MAP", "MigrationRecord", "ProjectMetadata"]
