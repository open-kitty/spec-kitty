"""Deprecation helpers for legacy retrospective environment variables.

This module provides one-warn-per-process deprecation notices for
``SPEC_KITTY_RETROSPECTIVE`` and ``SPEC_KITTY_MODE``.

Background
----------
Both env vars are observed only (FR-015) and override nothing. Core reads no
retrospective setting of its own any more, from ``.kittify/config.yaml`` or
elsewhere (Operator round-7 ruling): whether and how a retrospective runs is
decided by governance or at the operator's discretion. The notice says so; it
names no configuration key to set instead, because none is read.

Suppression flag
----------------
Set ``SPEC_KITTY_NO_DEPRECATION_WARNINGS=1`` to suppress the Rich stderr notice.
This is useful for CI environments that already capture ``warnings.warn`` output
and don't want duplicate console noise.

**Important distinction**: ``SPEC_KITTY_NO_DEPRECATION_WARNINGS=1`` suppresses
ONLY the Rich stderr notice.  The Python ``DeprecationWarning`` issued via
``warnings.warn`` is **not** suppressed by this flag.  Test runners (pytest,
unittest) capture ``DeprecationWarning`` through the Python warnings machinery;
suppressing it there would hide real signal.

Process-global state
--------------------
``_EMITTED`` is a module-level set that tracks which variable names have already
triggered a warning in the current process.  This enforces the NFR-006 requirement
of one warning per process, not per command invocation.

Tests that exercise the deprecation pathway MUST reset ``_EMITTED`` between test
cases.  Use the provided ``reset_emitted_for_testing()`` helper in a pytest fixture
(see ``tests/retrospective/test_env_deprecation.py`` for the canonical pattern).

Governed decisions
------------------
- ``SPEC_KITTY_RETROSPECTIVE``  →  whether a retrospective runs
- ``SPEC_KITTY_MODE``           →  when a retrospective runs and what its failure does

Docs URL
--------
User-facing migration guidance lives at:
    ``docs/guides/use-retrospective-learning.md``
(written by WP07; referenced here as a relative path).
"""

from __future__ import annotations

import os
import warnings

# ---------------------------------------------------------------------------
# Process-global deprecation budget (NFR-006: one warning per process)
# ---------------------------------------------------------------------------

_EMITTED: set[str] = set()

# ---------------------------------------------------------------------------
# Public replacement-key mapping
# ---------------------------------------------------------------------------

#: Maps each deprecated env-var name to the decision it used to make, which
#: governance or the operator now makes (no Core configuration key replaces it).
GOVERNED_DECISIONS: dict[str, str] = {
    "SPEC_KITTY_RETROSPECTIVE": "whether a retrospective runs",
    "SPEC_KITTY_MODE": "when a retrospective runs and what its failure does",
}

#: User-facing docs URL (relative path; WP07 ensures this doc exists).
_DOCS_URL: str = "docs/guides/use-retrospective-learning.md"


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def warn_env_var_deprecated(
    var_name: str,
    decision: str,
    docs_url: str,
) -> None:
    """Emit a one-per-process deprecation warning for a legacy env var.

    Idempotent: the warning is emitted at most once per ``var_name`` per
    process, regardless of how many times the policy resolver runs.

    Two complementary channels are used:

    1. ``warnings.warn(..., DeprecationWarning, stacklevel=2)`` — captured by
       pytest, CI warning filters, and ``-W error::DeprecationWarning``.
    2. A Rich stderr notice (yellow ``DEPRECATED:`` prefix) — visible to
       operators running the CLI interactively.  Can be suppressed by setting
       ``SPEC_KITTY_NO_DEPRECATION_WARNINGS=1`` without silencing the Python
       warning.

    Args:
        var_name: The environment variable name being deprecated
            (e.g. ``"SPEC_KITTY_RETROSPECTIVE"``).
        decision: The decision the variable used to make
            (e.g. ``"whether a retrospective runs"``).
        docs_url: Relative path or URL for user-facing migration docs.
    """
    if var_name in _EMITTED:
        return
    _EMITTED.add(var_name)

    msg = f"{var_name} has no effect and will be removed. {_decided_by(decision)} Docs: {docs_url}"
    warnings.warn(msg, DeprecationWarning, stacklevel=2)
    _emit_rich_stderr_notice(var_name, decision, docs_url)


def _decided_by(decision: str) -> str:
    """Who decides what the variable used to decide (Operator round-7 ruling)."""
    return f"Governance or the operator decides {decision}; spec-kitty reads no setting for it."


def _emit_rich_stderr_notice(
    var_name: str,
    decision: str,
    docs_url: str,
) -> None:
    """Print a yellow DEPRECATED: notice to stderr via Rich.

    Returns early (without printing) when
    ``SPEC_KITTY_NO_DEPRECATION_WARNINGS=1`` is set.  This suppression flag
    affects ONLY this Rich stderr notice — the ``DeprecationWarning`` emitted
    via ``warnings.warn`` in the caller is not affected.

    Args:
        var_name: The env var being deprecated.
        decision: The decision the variable used to make.
        docs_url: Migration docs URL or relative path.
    """
    if os.environ.get("SPEC_KITTY_NO_DEPRECATION_WARNINGS") == "1":
        return

    # Route through the canonical console seam (#2635): stderr output belongs
    # to the shared ``err_console`` singleton, never an ad-hoc raw Console.
    from specify_cli.cli.console import err_console

    err_console.print(
        f"[yellow]DEPRECATED:[/yellow] {var_name} has no effect. {_decided_by(decision)} See {docs_url}"
    )


# ---------------------------------------------------------------------------
# Testing helper
# ---------------------------------------------------------------------------


def reset_emitted_for_testing() -> None:
    """Clear the ``_EMITTED`` set to allow re-emission in tests.

    This function is provided exclusively for use in test fixtures.  Production
    code MUST NOT call it.  The correct pattern is::

        @pytest.fixture(autouse=True)
        def reset_deprecation_state():
            from specify_cli.retrospective.deprecation import reset_emitted_for_testing
            reset_emitted_for_testing()
            yield
            reset_emitted_for_testing()
    """
    _EMITTED.clear()
