"""Service refusals: the fail-closed error vocabulary of the service launcher (#6590, FR-005).

Every way the CLI declines to run a service binary is a :class:`ServiceRefusal`
carrying a stable :class:`ServiceRefusalCode`, a message saying what is wrong
and a remedy saying what to do. Remedies come from one table
(:data:`_REMEDIES`) so the wording lives in one place. Nothing here ever
carries a token, a digest or an environment dump: callers pass only file
names, paths, target names and environment-variable *names*.

The ``SERVICE_ENDPOINT_*`` codes
(``specify_cli.services.launch_protocol.EndpointFileError``) are not
redefined here; they pass through unchanged.
"""

from __future__ import annotations

import enum
from collections.abc import Mapping
from types import MappingProxyType
from typing import Any

from kernel import paths as _paths
from kernel.service_artifacts import ASSET_DIR_ENV, SERVICE_BINARY_DIGEST_MISMATCH, SERVICE_BINARY_MISSING
from kernel.service_pin import SERVICE_PIN_INVALID
from specify_cli.core.errors import StructuredError

__all__ = ["ServiceRefusal", "ServiceRefusalCode", "remedy_for"]

#: Both name the service: without ``--service`` the commands act on the write service only.
_FETCH_COMMAND = "`spec-kitty service fetch --service {service}`"
_STOP_COMMAND = "`spec-kitty service stop --service {service}`"


class ServiceRefusalCode(enum.StrEnum):
    """The stable codes of a service refusal (``data-model.md``, ServiceRefusal).

    The codes the kernel already owns are imported, never redefined.
    """

    BINARY_MISSING = SERVICE_BINARY_MISSING
    DIGEST_MISMATCH = SERVICE_BINARY_DIGEST_MISMATCH
    UNSUPPORTED_PLATFORM = "SERVICE_UNSUPPORTED_PLATFORM"
    UNHEALTHY = "SERVICE_UNHEALTHY"
    VERSION_MISMATCH = "SERVICE_VERSION_MISMATCH"
    PIN_INVALID = SERVICE_PIN_INVALID
    #: The state directory is bound to the other service, or to another root or storage directory, or by an older
    #: build: the service exited 3 (LAUNCHER.md, "The binding of a state directory"). Surfaced by its contract name.
    STATE_DIR_ROOT_MISMATCH = "STATE_DIR_ROOT_MISMATCH"
    #: A running service serves another storage directory than the one Core starts both services on.
    STORAGE_MISMATCH = "SERVICE_STORAGE_MISMATCH"
    #: Git could not make the worktree that holds the ledgers (:mod:`specify_cli.services.ledger_worktree`).
    LEDGER_WORKTREE_UNAVAILABLE = "LEDGER_WORKTREE_UNAVAILABLE"
    #: A running service serves another ledger contract, or another release of it, than the pin names.
    CONTRACT_MISMATCH = "SERVICE_CONTRACT_MISMATCH"


#: Remedy templates keyed by ``(code, variant)``; ``None`` is the default variant.
_REMEDIES: Mapping[tuple[ServiceRefusalCode, str | None], str] = MappingProxyType(
    {
        (ServiceRefusalCode.BINARY_MISSING, None): f"run {_FETCH_COMMAND} while online, or set {ASSET_DIR_ENV} to a directory holding {{asset}}",
        (ServiceRefusalCode.BINARY_MISSING, "explicit"): "point {env_var} at an existing file, or unset it to use the pinned build",
        (ServiceRefusalCode.BINARY_MISSING, "cache"): ("make the service cache {cache} writable (free space, fix its permissions), or {writable_cache_hint}"),
        (ServiceRefusalCode.BINARY_MISSING, "spawn"): (
            "check that {program} can be executed: it needs its exec permission, and its file system must not be mounted noexec"
            f" ({{exec_cache_hint}}, then run {_FETCH_COMMAND})"
        ),
        (ServiceRefusalCode.DIGEST_MISMATCH, None): (
            f"delete {{path}} and run {_FETCH_COMMAND}; if it persists, the release or your mirror does not match the pin"
        ),
        (ServiceRefusalCode.DIGEST_MISMATCH, "asset_dir"): (
            f"replace or remove {{path}} in {ASSET_DIR_ENV} with the pinned release asset (check it against the release's SHA256SUMS);"
            f" or, online, run {_FETCH_COMMAND} without that file"
        ),
        (ServiceRefusalCode.DIGEST_MISMATCH, "explicit"): "point {env_var} at the pinned build for this host, or unset it to use the pinned download",
        (ServiceRefusalCode.UNSUPPORTED_PLATFORM, None): "install a Java 25 runtime (JAVA_HOME) to use the pinned jar, or run on one of: {targets}",
        (ServiceRefusalCode.UNSUPPORTED_PLATFORM, "jar_only"): (
            "install a Java 25 (or later) runtime and name it with JAVA_HOME, or put its `java` on PATH: this service runs on Java on every host"
        ),
        (ServiceRefusalCode.UNSUPPORTED_PLATFORM, "no_jar"): "run on one of: {targets}; this spec-kitty pins no build for any other host",
        (ServiceRefusalCode.UNHEALTHY, None): f"see {{state_dir}}/service.log; then {_STOP_COMMAND} and retry",
        (ServiceRefusalCode.UNHEALTHY, "state_dir"): (
            "make {directory} writable (the service keeps its endpoint and log there; a read-only or full git directory cannot host it),"
            " and remove a symlink named service.log there; then retry"
        ),
        (ServiceRefusalCode.VERSION_MISMATCH, None): f"upgrade spec-kitty or stop the running service ({_STOP_COMMAND})",
        (ServiceRefusalCode.STATE_DIR_ROOT_MISMATCH, None): (
            "remove the stale state directory {state_dir} (stop the service it names first with"
            f" {_STOP_COMMAND}), then retry. Ledgers of an earlier build, in kitty-events/ of the repository root, are not moved:"
            " to keep them, stop both services and move that folder's contents into {storage_dir} first"
        ),
        (ServiceRefusalCode.STATE_DIR_ROOT_MISMATCH, "no_ledger"): (
            f"stop the service that directory names with {_STOP_COMMAND}, remove {{state_dir}} (it holds no history) and retry"
        ),
        (ServiceRefusalCode.STORAGE_MISMATCH, None): f"stop the running service with {_STOP_COMMAND} and retry, so it is started on {{storage_dir}}",
        (ServiceRefusalCode.LEDGER_WORKTREE_UNAVAILABLE, None): (
            "check that no other worktree has {branch} checked out (`git worktree list`) and that {worktree} can be written and is not"
            " already a folder of something else; then retry"
        ),
        (ServiceRefusalCode.LEDGER_WORKTREE_UNAVAILABLE, "forgotten"): (
            "do not delete that folder, it can hold history that was not committed. Stop the services"
            " (`spec-kitty service stop --service write-service` and `--service read-service`), move the folder elsewhere and retry;"
            " when history is missing then, copy the moved folder's kitty-events/ over {storage}"
        ),
        (ServiceRefusalCode.CONTRACT_MISMATCH, None): f"stop the running service with {_STOP_COMMAND} and retry, so the pinned build is started",
        (ServiceRefusalCode.PIN_INVALID, None): (
            "this spec-kitty version has no pin for {service} yet; to run a build of your own, name it with {env_var} and set SPEC_KITTY_SERVICE_UNPINNED=1"
        ),
        (ServiceRefusalCode.PIN_INVALID, "built_here"): (
            "no build of {service} is released yet: in a checkout of open-kitty/spec-kitty, with a Java 25 JDK, run"
            " `execution-service/tools/install-local.sh`, set {env_var} to the jar it names after `installed:` and set SPEC_KITTY_SERVICE_UNPINNED=1"
        ),
        (ServiceRefusalCode.PIN_INVALID, "malformed"): "re-run `spec-kitty service vendor`",
    }
)


def _cache_relocation_hint(*, exec_capable: bool) -> str:
    """How to relocate the per-user service cache on this platform (#6488).

    ``XDG_CACHE_HOME`` moves it only where the per-user authority honours XDG
    variables (Linux and macOS); on Windows the cache follows the
    ``%LOCALAPPDATA%`` folder, which no environment variable relocates.
    """
    if _paths.is_windows():
        target = "an exec-capable file system" if exec_capable else "writable storage"
        return f"on Windows the cache follows %LOCALAPPDATA%, so relocate that folder to {target}"
    target = "a directory on an exec-capable file system" if exec_capable else "a writable directory"
    return f"set XDG_CACHE_HOME to {target}"


def remedy_for(code: ServiceRefusalCode, *, variant: str | None = None, **fields: object) -> str:
    """The remedy text of *code* (and *variant*), with *fields* filled in.

    Unknown variants fall back to the code's default remedy, so a refusal always
    carries one. The cache-relocation hints are filled in here -- platform-correct
    since #6488 -- whenever a template references them.
    """
    template = _REMEDIES.get((code, variant), _REMEDIES[(code, None)])
    fields.setdefault("writable_cache_hint", _cache_relocation_hint(exec_capable=False))
    fields.setdefault("exec_cache_hint", _cache_relocation_hint(exec_capable=True))
    return template.format(**fields)


class ServiceRefusal(StructuredError):
    """The CLI refuses to run a service binary; ``code`` says why, ``remedy`` what to do."""

    def __init__(self, code: ServiceRefusalCode, message: str, remedy: str) -> None:
        super().__init__(message)
        self.code = code
        self.error_code = code.value
        self.message = message
        self.remedy = remedy

    def __str__(self) -> str:
        return f"{self.message}\nRemedy: {self.remedy}\nError code: {self.code}."

    def to_dict(self) -> dict[str, Any]:
        """The JSON envelope: the code, the bare message and the remedy."""
        return {"error_code": self.error_code, "message": self.message, "remedy": self.remedy}
