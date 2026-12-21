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
    Cross-platform path primitives: the runtime STATE root, the ``is_windows``
    seam and the forward-slash tree-path seams. Core ships no packs (Mission
    core-consumes-only-01MA3P9W, FR-002), so the former built-in-pack-root
    resolution and its sibling-path walk are gone.
"""

__all__: list[str] = []
