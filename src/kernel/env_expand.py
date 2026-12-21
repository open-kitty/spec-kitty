"""Kernel env-var / tilde expansion seam -- the single ``${VAR}``/``$VAR`` +
``~`` expansion authority at the base of the dependency stack (D2 / PPC-2,
PPC-3; contracts/env-expander.md C-EXP-1..5).

One pure transform, one raising policy
--------------------------------------
:func:`expand_raw_template` is the pure, NEVER-raising transform: expand
``${VAR}``/``$VAR`` tokens, then ``~``. When ``environ`` is ``None`` this is
byte-identical to the pre-existing ``os.path.expanduser(os.path.expandvars(raw))``
idiom (real process environment, real platform ``expandvars``/``expanduser``
semantics -- including Windows' ``%VAR%`` form, which the shared ``$``-token
detector below does not itself recognise but ``os.path.expandvars`` still
honours). When ``environ`` is supplied, substitution is sourced from that
mapping instead, via the shared ``${VAR}``/``$VAR`` detector -- ``%VAR%`` is
not honoured in that branch, since it sits outside the detector's ASCII
``$``-token scope.

:func:`expand_env_template` composes the pure transform with the token
detector: any ``${VAR}``/``$VAR`` token that survives expansion raises
:class:`UnresolvedEnvTokenError` naming the token. Callers that need a default
for a token supply it through ``environ`` (``SPEC_KITTY_HOME`` is supplied that
way by the ``.kitty.env`` loader).

The former default-injection registry, whose only entry filled
``${SPEC_KITTY_PACKS_ROOT}`` from the built-in pack root, and the shared
detectors exported for the deleted ``charter.offering.drg.org_pack_config``
went with the pack machinery (Mission core-consumes-only-01MA3P9W, FR-002).

Uses only the stdlib. Only the upward direction is gated (no import of ``charter``, ``specify_cli`` or higher layers, for all of
``src/kernel``, by ``tests/architectural/test_kernel_no_charter_offering_import.py``
and the layer rules, C-EXP-5); a new third-party import here is not.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping

__all__ = [
    "UnresolvedEnvTokenError",
    "expand_env_template",
    "expand_raw_template",
]

#: ``re.ASCII`` is required, not cosmetic: ``os.path.expandvars`` (via
#: ``posixpath``/``ntpath``) recognizes only ASCII variable-name characters
#: internally. Without this flag ``\w`` would match Unicode word characters
#: too, so this detector could report a longer/different token than the one
#: ``expandvars`` actually considered for non-ASCII input.
_ENV_VAR_TOKEN_RE = re.compile(r"\$\{[^}]+\}|\$[A-Za-z_]\w*", re.ASCII)


class UnresolvedEnvTokenError(ValueError):
    """Raised when a ``${VAR}``/``$VAR`` token survives expansion.

    Only raised by :func:`expand_env_template`; never by
    :func:`expand_raw_template` (the pure, non-raising transform).
    """

    def __init__(self, token: str, raw: str) -> None:
        self.token = token
        self.raw = raw
        super().__init__(
            f"Unresolved environment variable token {token!r} in template {raw!r}."
        )


def _token_var_name(token: str) -> str:
    """Return the bare variable name inside a ``${VAR}``/``$VAR`` token."""
    return token[2:-1] if token.startswith("${") else token[1:]


def _find_unresolved_token(expanded: str) -> str | None:
    """Return the first surviving ``${VAR}``/``$VAR`` token in ``expanded``, if any."""
    match = _ENV_VAR_TOKEN_RE.search(expanded)
    return match.group(0) if match else None


def _substitute_tokens(raw: str, environ: Mapping[str, str]) -> str:
    """Replace every ``${VAR}``/``$VAR`` token found in ``environ``; leave the rest verbatim."""

    def _replace(match: re.Match[str]) -> str:
        token = match.group(0)
        value = environ.get(_token_var_name(token))
        return token if value is None else value

    return _ENV_VAR_TOKEN_RE.sub(_replace, raw)


def expand_raw_template(raw: str, environ: Mapping[str, str] | None = None) -> str:
    """Pure ``${VAR}``/``$VAR`` + ``~`` expansion. Never raises.

    When ``environ`` is ``None`` (the default) this delegates directly to
    ``os.path.expanduser(os.path.expandvars(raw))``: the real process
    environment and the real platform-specific expansion semantics.
    When ``environ`` is supplied, ``${VAR}``/``$VAR`` substitution is sourced
    from that mapping via the shared detector instead of the real process
    environment (for callers -- e.g. a future ``.kitty.env``-aware loader --
    that need to expand against a merged/synthetic environment without
    mutating ``os.environ``); tilde expansion still uses the real
    ``os.path.expanduser`` in both branches.
    """
    if environ is None:
        return os.path.expanduser(os.path.expandvars(raw))
    return os.path.expanduser(_substitute_tokens(raw, environ))


def expand_env_template(raw: str, *, environ: Mapping[str, str] | None = None) -> str:
    """Expand ``raw``; refuse when a ``${VAR}``/``$VAR`` token survives.

    :func:`expand_raw_template` does the transform (see its docstring for the
    ``environ`` semantics).

    Raises:
        UnresolvedEnvTokenError: when a token survives the transform.
    """
    expanded = expand_raw_template(raw, environ)
    token = _find_unresolved_token(expanded)
    if token is None:
        return expanded
    raise UnresolvedEnvTokenError(token, raw)
