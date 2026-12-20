"""How each pinned service is launched, and which ones the CLI may launch at all (#6590, WP04 T018).

One :class:`ServicePolicy` per service names its scope (one instance per git
common dir, or per worktree), whether the CLI may start it, and the arguments
of its start command. The arguments follow the accepted launch contract
(``kitty-specs/pinned-service-binaries-01M64N66/contracts/launch-contract.md``)
exactly; no flag is invented here.

Only the write service is launchable today, and the read service is never
launched by the CLI (ADR 2026-10-29-1 D-6, spec C-007). Core holds no launch
policy for Charter: a governed project reaches an established Charter through
its pointer, and Charter's own installation provisions and runs it (Mission
core-consumes-only-01MA3P9W, Operator ruling of 2026-12-18; a Core- or
aggregator-managed start stays a possible future arrangement, not built here).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Literal

__all__ = ["ServicePolicy", "is_launchable", "policy_for"]

ServiceScope = Literal["git_common_dir"]
_SERVE = "serve"
_NOT_LAUNCHABLE_RULE = "ADR 2026-10-29-1 D-6"


@dataclass(frozen=True)
class ServicePolicy:
    """The launch shape of one service: its scope, whether the CLI starts it, and its start arguments."""

    service: str
    scope: ServiceScope
    launchable: bool
    start_args: Callable[[Path], list[str]]

    def require_launchable(self) -> None:
        """Raise ``ValueError`` for a service the CLI never starts: calling the launcher for it is a programming error."""
        if not self.launchable:
            raise ValueError(f"the CLI does not launch {self.service} ({_NOT_LAUNCHABLE_RULE})")


def _write_service_args(git_common_dir: Path) -> list[str]:
    return [_SERVE, "--git-common-dir", str(git_common_dir)]


def _read_service_args(_scope: Path) -> list[str]:
    raise ValueError(f"the CLI never launches read-service ({_NOT_LAUNCHABLE_RULE})")


WRITE_SERVICE = ServicePolicy(service="write-service", scope="git_common_dir", launchable=True, start_args=_write_service_args)
#: Pinned for CI conformance only; the CLI never launches it (C-007).
READ_SERVICE = ServicePolicy(service="read-service", scope="git_common_dir", launchable=False, start_args=_read_service_args)

_POLICIES: Mapping[str, ServicePolicy] = MappingProxyType({policy.service: policy for policy in (WRITE_SERVICE, READ_SERVICE)})


def policy_for(service: str) -> ServicePolicy:
    """The policy of *service*; an unknown name is a ``ValueError``."""
    try:
        return _POLICIES[service]
    except KeyError:
        raise ValueError(f"no launch policy for service {service!r}; known: {sorted(_POLICIES)}") from None


def is_launchable(service: str) -> bool:
    """Whether the CLI starts *service*; a known service with no launch policy (Charter) is never started."""
    policy = _POLICIES.get(service)
    return policy is not None and policy.launchable
