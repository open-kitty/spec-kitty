"""How each service Core starts is launched (#6590, #434, T024).

One :class:`ServicePolicy` per launchable service: its launch shape (state directory, contract,
protocol majors; :class:`~specify_cli.services.launch_protocol.ServiceKind`) and the arguments of
its start command, exactly as spec-kitty-events ``contracts/service-launch/LAUNCHER.md`` gives them:

``<binary> serve --root <main working tree> --state-dir <git common dir>/<state directory>
--storage-dir <git common dir>/spec-kitty-ledgers/kitty-events [--idle-timeout <seconds>]``

The custody service's command is the same without ``--storage-dir``, which it does not have
(``execution-service/contracts/undertaking-custody/LAUNCH.md``), and with the heap bound that contract
recommends when it runs as a jar.

Both Events services are launchable, bounded by the repository's main working tree (ADR
2026-10-29-1 Amendment 2026-12-25 superseded D-6, which kept the read service unlaunched). Each has
its own state directory, a sibling under the git common dir, and Core passes the **same**
``--storage-dir`` to both, so the read service serves what the write service wrote. Core holds no
launch policy for Charter: a governed project reaches an established Charter through its pointer,
and Charter's own installation provisions and runs it (Mission core-consumes-only-01MA3P9W,
Operator ruling of 2026-12-18).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

from specify_cli.services.launch_protocol import CUSTODY_SERVICE, READ_SERVICE, STORAGE_DIRECTORY, WRITE_SERVICE, ServiceKind
from specify_cli.services.ledger_worktree import LEDGER_WORKTREE

__all__ = ["ServiceLayout", "ServicePolicy", "is_launchable", "policy_for"]

_SERVE = "serve"


@dataclass(frozen=True)
class ServiceLayout:
    """Where one repository's services live: the root they serve, the git common dir and the shared storage."""

    root: Path
    git_common_dir: Path

    @property
    def ledger_worktree(self) -> Path:
        """The worktree of the ledger branch (:mod:`specify_cli.services.ledger_worktree`)."""
        return self.git_common_dir / LEDGER_WORKTREE

    @property
    def storage_dir(self) -> Path:
        """``kitty-events`` in the ledger worktree: the one storage directory both services are started on."""
        return self.ledger_worktree / STORAGE_DIRECTORY


@dataclass(frozen=True)
class ServicePolicy:
    """The launch shape of one service and its start arguments."""

    kind: ServiceKind
    #: Options for the Java runtime when the service runs as a jar, before ``-jar``.
    jvm_options: tuple[str, ...] = ()

    @property
    def service(self) -> str:
        return self.kind.service

    def state_dir(self, layout: ServiceLayout) -> Path:
        """``<git common dir>/<state directory>``: this service's own lock, endpoint file, binding and log."""
        return layout.git_common_dir / self.kind.state_directory

    def start_args(self, layout: ServiceLayout) -> list[str]:
        """``serve --root --state-dir`` and, for a ledger service, ``--storage-dir`` (LAUNCHER.md, "Start"); the launcher appends ``--idle-timeout``."""
        args = [_SERVE, "--root", str(layout.root), "--state-dir", str(self.state_dir(layout))]
        return [*args, "--storage-dir", str(layout.storage_dir)] if self.kind.ledger else args


#: LAUNCH.md, "Start": measured to serve a repository of about 970 undertakings and 590 branches.
_CUSTODY_JVM_OPTIONS = ("-Xmx256m",)
_POLICIES: Mapping[str, ServicePolicy] = MappingProxyType(
    {
        policy.service: policy
        for policy in (ServicePolicy(WRITE_SERVICE), ServicePolicy(READ_SERVICE), ServicePolicy(CUSTODY_SERVICE, jvm_options=_CUSTODY_JVM_OPTIONS))
    }
)


def policy_for(service: str) -> ServicePolicy:
    """The policy of *service*; an unknown name (Charter included) is a ``ValueError``: the CLI never launches it."""
    try:
        return _POLICIES[service]
    except KeyError:
        raise ValueError(f"the CLI does not launch {service!r}; it launches {sorted(_POLICIES)}") from None


def is_launchable(service: str) -> bool:
    """Whether the CLI starts *service* (the two Events services and the custody service); a known service with no launch policy (Charter) is never started."""
    return service in _POLICIES
