"""RetrospectivePolicy: the retrospective policy Core applies.

Public API:
    RetrospectivePolicy      — top-level policy dataclass (schema_version=1 contract)
    default_policy()         — factory returning built-in defaults
    resolve_policy()         — Core's default plus env observation, returns (policy, source_map)

Source-of-truth spec: kitty-specs/retrospective-default-policy-01KS049J/data-model.md
Archived contract:    kitty-specs/retrospective-default-policy-01KS049J/contracts/retrospective-policy.schema.json
                      (the Mission's historical record; it still lists ``permissions`` and
                      ``precedence``, which were removed on 23 Dec 2026 because nothing read them)

The policy is Core's default with no override (Mission core-consumes-only-01MA3P9W,
research R-11): the incumbent governance files that carried a ``retrospective``
block are not read, until a governance provider answers the policy.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal


from specify_cli.retrospective.deprecation import (
    _DOCS_URL,
    GOVERNED_DECISIONS,
    warn_env_var_deprecated,
)

_log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Permission + policy dataclasses (T001)
# ---------------------------------------------------------------------------


@dataclass
class RetrospectivePolicy:
    """Resolved, runtime-effective retrospective policy.

    Constructed by :func:`resolve_policy` or :func:`default_policy`.

    Fields match the archived ``retrospective-policy.schema.json``, less its
    ``permissions`` and ``precedence`` properties.
    """

    enabled: bool = True
    timing: Literal["post_completion", "before_completion"] = "post_completion"
    failure_policy: Literal["warn", "block"] = "warn"
    write_record: bool = True
    generate_proposals: bool = True
    apply_proposals: Literal["require_human", "low_risk_auto"] = "require_human"
    generator: Literal["python"] = "python"


# ---------------------------------------------------------------------------
# default_policy factory (T001)
# ---------------------------------------------------------------------------


def default_policy() -> RetrospectivePolicy:
    """Return a fresh :class:`RetrospectivePolicy` pre-loaded with built-in defaults.

    The built-in defaults are defined by FR-002:
    - ``enabled=True`` (opt-out must be explicit)
    - ``timing="post_completion"``
    - ``failure_policy="warn"`` (never blocks by default)
    - ``write_record=True``
    - ``generate_proposals=True``
    - ``apply_proposals="require_human"``
    """
    return RetrospectivePolicy(
        enabled=True,
        timing="post_completion",
        failure_policy="warn",
        write_record=True,
        generate_proposals=True,
        apply_proposals="require_human",
    )


def _default_source_map() -> dict[str, str]:
    """Return a source_map with every leaf key pointing to ``"<default>"``."""
    return {
        "enabled": "<default>",
        "timing": "<default>",
        "failure_policy": "<default>",
        "write_record": "<default>",
        "generate_proposals": "<default>",
        "apply_proposals": "<default>",
        "generator": "<default>",
    }


# ---------------------------------------------------------------------------
# resolve_policy
# ---------------------------------------------------------------------------


def resolve_policy(
    repo_root: Path,
    *,
    env: Mapping[str, str] | None = None,
) -> tuple[RetrospectivePolicy, dict[str, str]]:
    """Resolve the effective :class:`RetrospectivePolicy` for the given project.

    The policy is Core's built-in default (research R-11): the incumbent
    governance files that used to carry a ``retrospective`` block are no longer
    read, and nothing overrides the default until a governance provider answers
    it. ``repo_root`` names the project the policy is resolved for.

    Env-var observation (T005 / FR-015): ``SPEC_KITTY_RETROSPECTIVE`` and
    ``SPEC_KITTY_MODE`` are *observed* but NEVER override the policy; when
    present the source map records the variable, and a deprecation warning is
    emitted once per process.

    Returns:
        ``(policy, source_map)`` where ``source_map`` maps every leaf policy
        field to its source (``<default>`` or the observed variable).
    """
    del repo_root  # no project file overrides Core's default (R-11)
    effective_env: Mapping[str, str] = env if env is not None else os.environ
    policy = default_policy()
    source_map = _default_source_map()

    retro_env = effective_env.get("SPEC_KITTY_RETROSPECTIVE", "").strip()
    if retro_env:
        source_map["enabled"] = "<env:SPEC_KITTY_RETROSPECTIVE>"
        warn_env_var_deprecated("SPEC_KITTY_RETROSPECTIVE", GOVERNED_DECISIONS["SPEC_KITTY_RETROSPECTIVE"], _DOCS_URL)

    mode_env = effective_env.get("SPEC_KITTY_MODE", "").strip()
    if mode_env:
        source_map["timing"] = "<env:SPEC_KITTY_MODE>"
        source_map["failure_policy"] = "<env:SPEC_KITTY_MODE>"
        warn_env_var_deprecated("SPEC_KITTY_MODE", GOVERNED_DECISIONS["SPEC_KITTY_MODE"], _DOCS_URL)

    return policy, source_map
