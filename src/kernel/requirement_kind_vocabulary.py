"""The vocabulary of a declared requirement kind (Charter ADR-0092; single source).

The Mission Type definition reader (``runtime.next.mission_definition``) checks a
declared ``requirement_kinds`` entry against it, and the requirement-ID grammar and
``specify_cli.requirement_mapping.kinds`` read the same words, so the reader and
its consumers cannot disagree about what a prefix or a coverage is.
"""

from __future__ import annotations

__all__ = [
    "COVERAGE_GATED",
    "COVERAGE_REPORTED",
    "COVERAGE_UNTRACKED",
    "REQUIREMENT_KIND_COVERAGES",
    "REQUIREMENT_PREFIX_PATTERN",
]

#: Every declared ID of the kind must be mapped to a work package.
COVERAGE_GATED = "gated"
#: Declared IDs are counted and shown, never blocking.
COVERAGE_REPORTED = "reported"
#: Declared IDs are citable, with no coverage expectation.
COVERAGE_UNTRACKED = "untracked"
REQUIREMENT_KIND_COVERAGES: frozenset[str] = frozenset({COVERAGE_GATED, COVERAGE_REPORTED, COVERAGE_UNTRACKED})

#: A requirement-kind prefix: 1 to 8 capital letters (an RE2- and ``re``-compatible pattern).
REQUIREMENT_PREFIX_PATTERN = r"[A-Z]{1,8}"
