"""Migration helpers for Spec Kitty canonical context architecture.

Provides the schema version gate (WP11) and the identity and lifecycle repair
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
from .normalize_mission_lifecycle import (
    NormalizeMissionLifecycleResult,
    normalize_repo as normalize_mission_lifecycle_repo,
)

# The per-mission event rebuild is exposed through the canonical
# ``mission_state.rebuild_mission_event_log`` entry (#1754); the underlying
# ``rebuild_state`` implementation is an internal detail and is not re-exported
# from this package.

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
    # lifecycle normalization
    "NormalizeMissionLifecycleResult",
    "normalize_mission_lifecycle_repo",
]
