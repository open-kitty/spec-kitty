"""Kernel — shared utilities and primitive types with no first-party imports.

This package contains primitives shared by ``specify_cli`` and ``charter``
(including the ``charter.offering`` package).  It has **no imports from any
of those packages**, keeping the dependency direction clean. It is not
dependency-free: some modules import third-party packages (``ruamel.yaml``,
``platformdirs``, ``re2``) that ``spec-kitty-cli`` declares.

    kernel  <-  charter
    kernel  <-  specify_cli

Modules
-------
atomic
    Atomic file-write utility (write-to-temp-then-rename).
clock
    The single door to wall-clock time: the injectable ``Clock`` protocol
    (``SystemClock``/``FrozenClock``/``DEFAULT_CLOCK``), the producer family
    (``now_utc_iso``, ``now_utc_stamp``, ``now_utc_compact_stamp``,
    ``now_utc_seconds``, ``now_utc``, ``now_epoch``), parse/format helpers
    (``parse_iso``, ``parse_stamp``, ``format_stamp``, ``from_epoch``), and
    minimal datetime type re-exports. Distinct from any Lamport logical
    clock. See ``kitty-specs/kernel-clock-single-door``.
paths
    Path resolution utilities: ``get_kittify_home()``, the ``PACKS_ROOT``-aware
    built-in-pack-root primitive ``get_built_in_pack_root()``, and the
    single-door ``get_package_asset_root()`` that resolves
    ``<built-in-pack-root>/missions`` through it (FR-005, DR-1). These are the
    canonical implementations; ``specify_cli.runtime.home.get_package_asset_root``
    is a thin delegate to this authority, not a second resolver. The
    ``BUILT_IN_PACK_SIBLING_PATTERN`` / ``MISSION_ASSETS_SIBLING_PATTERN``
    shape constants are exported here so downstream layers (e.g.
    ``charter.offering.pack_paths``) reuse one owned pattern instead of forking it.
"""

from kernel.paths import (
    BUILT_IN_PACK_SIBLING_PATTERN,
    MISSION_ASSETS_SIBLING_PATTERN,
    get_built_in_pack_root,
)

__all__: list[str] = [
    "BUILT_IN_PACK_SIBLING_PATTERN",
    "MISSION_ASSETS_SIBLING_PATTERN",
    "get_built_in_pack_root",
]

