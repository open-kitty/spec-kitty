"""Migration helpers for Spec Kitty canonical context architecture.

Provides the schema version gate (WP11) and the identity repair
helpers behind ``spec-kitty migrate``.
"""

# WP11: schema version gate
from .schema_version import (
    REQUIRED_SCHEMA_VERSION,
    SCHEMA_CAPABILITIES,
    CompatibilityResult,
    CompatibilityStatus,
    check_compatibility,
    get_project_schema_version,
)
from .gate import check_schema_version

# WP12: migration helpers
from .backfill_identity import backfill_wp_ids

__all__ = [
    # schema version (WP11)
    "REQUIRED_SCHEMA_VERSION",
    "SCHEMA_CAPABILITIES",
    "CompatibilityResult",
    "CompatibilityStatus",
    "check_compatibility",
    "get_project_schema_version",
    "check_schema_version",
    # identity backfill (WP12)
    "backfill_wp_ids",
]
