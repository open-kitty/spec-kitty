"""Start, reuse, health-check, recover and stop the services of a repository (#6590, #434, T024).

The binding contract is spec-kitty-events ``contracts/service-launch/LAUNCHER.md`` (#434, #442), for
both services, the write service (``mission-write``) and the read service (``mission-status``):

* **start** -- ``<binary> serve --root <main working tree> --state-dir <gcd>/<service state dir>
  --storage-dir <gcd>/spec-kitty-ledgers/kitty-events [--idle-timeout <s>]``, detached, ``stdin`` from the
  null device, ``stdout``/``stderr`` appended to ``<state dir>/service.log``. The root is the first
  entry of ``git worktree list --porcelain``, so every checkout of the repository names the same root,
  state directories and storage; both services get the same ``--storage-dir``;
* **ready** -- ``endpoint.json`` passes ``read_endpoint_file``, then ``GET /api/v1/handshake`` reports
  ``repositoryId == sha256(realpath(root))``, a protocol major the CLI speaks with that service and the
  endpoint's ``instanceId``, then ``GET /api/v1/health`` reads ``ready`` for that same instance; the
  endpoint must also name the ledger contract and release the pin names
  (``SERVICE_CONTRACT_MISMATCH``) and the shared storage directory (``SERVICE_STORAGE_MISMATCH``);
* **exit codes** -- 0 with the lock held by another starter means "read ``endpoint.json``"; 3 is
  ``STATE_DIR_ROOT_MISMATCH``, surfaced by name; 1 and 2 are ``SERVICE_UNHEALTHY`` naming the code;
* **stop** -- ``POST /api/v1/shutdown`` (the write service with its protocol header), then, when the
  process is still alive after the stop budget (10 s) *and* still answers as the endpoint's instance,
  SIGTERM on POSIX or TerminateProcess on Windows.

:meth:`ServiceLauncher.ensure` (and :func:`write_endpoint_for` / :func:`read_endpoint_for`) returns
only an endpoint that passed the ready check, or raises: a
:class:`~specify_cli.services.errors.ServiceRefusal`, or an
:class:`~specify_cli.services.launch_protocol.EndpointFileError` other than "missing" (exposed, not
loopback, malformed), passed through unchanged: those are security refusals and are never repaired.
Launching stays here, apart from talking to the ledgers (Option C): the status seams take the
endpoint and build their generated client from it.

An ``OSError`` while starting is a refusal, never a traceback: a directory or log the launcher cannot
create or open is ``SERVICE_UNHEALTHY`` with a remedy naming the directory, and a spawn that fails
(no exec bit, a ``noexec`` mount) is ``SERVICE_BINARY_MISSING`` naming the path and the cause. A
``MALFORMED`` endpoint read while the started service comes up is "not ready yet" until the start
budget runs out (a reader on Windows can see the file mid-replace).

The launcher never writes ``endpoint.json``, ``binding.json`` or ``service.lock``: the service owns
them and its lock decides which of several concurrent starters serves the repository. The launcher
creates the state directory owner-only when it is missing (never changing an existing one), appends
to ``service.log``, and signals only a process that just proved it is the endpoint's instance (pid
reuse) or its own child, through the child's handle.
"""

from __future__ import annotations

import contextlib
import enum
import functools
import math
import os
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any, Protocol

import psutil

from kernel.clock import now_utc_iso, parse_iso
from kernel.git.read_cache import Depends, cached_git_read
from kernel.git_topology import git_common_dir
from kernel.paths import is_windows
from kernel.service_pin import tag_version
from specify_cli.git.worktree_listing import worktree_entries
from specify_cli.services.client import DEFAULT_TIMEOUT_S, ServiceClient, ServiceUnreachable
from specify_cli.services.errors import ServiceRefusal, ServiceRefusalCode, remedy_for
from specify_cli.services.launch_protocol import (
    READ_SERVICE,
    WRITE_SERVICE,
    EndpointFileError,
    EndpointRefusalCode,
    Handshake,
    LaunchShapeError,
    ServiceEndpoint,
    endpoint_file_path,
    negotiate_protocol_version,
    read_endpoint_file,
    repository_id,
)
from specify_cli.services.ledger_worktree import ensure_ledger_worktree
from specify_cli.services.policies import ServiceLayout, ServicePolicy, policy_for
from specify_cli.services.resolution import ResolvedBinary, find_pin, load_pin, no_pin_refusal, resolve_binary, verify_before_exec

__all__ = ["ServiceLauncher", "StopOutcome", "read_endpoint_for", "service_layout", "write_endpoint_for"]

SERVICE_LOG = "service.log"
START_TIMEOUT_ENV = "SPEC_KITTY_SERVICE_START_TIMEOUT"
DEFAULT_START_TIMEOUT_S = 15.0
#: Floor of the start window ``stop`` uses when proving a pid is the published instance. The
#: budget configured at stop time may be shorter than the one the service was started with.
MIN_PROOF_START_WINDOW_S = 300.0
POLL_INTERVAL_S = 0.05
STOP_TIMEOUT_S = 10.0
#: How long a discarded child of this launcher gets to exit after terminate, before kill.
_DISCARD_WAIT_S = 5.0
_READY = "ready"
_OWNER_ONLY_DIRECTORY = 0o700
_OWNER_ONLY_FILE = 0o600
_DIGEST_PREFIX = 12
#: Rounding slack between a process's creation time and the ``started_at`` it published (second precision).
_CREATE_TIME_SLACK_S = 2.0

Resolver = Callable[[str], ResolvedBinary]
Spawner = Callable[[Sequence[str], IO[bytes]], "subprocess.Popen[bytes]"]


class StopOutcome(enum.StrEnum):
    """What :meth:`ServiceLauncher.stop` did."""

    STOPPED = "stopped"
    NOT_RUNNING = "not_running"
    FORCED = "forced"
    #: The published process is alive but could not be proven to be the instance: it was not signalled.
    UNCONFIRMED = "unconfirmed"


def start_timeout_from_env(env: Mapping[str, str]) -> float:
    """The start budget: ``SPEC_KITTY_SERVICE_START_TIMEOUT`` seconds when it is a positive finite number, else 15 s."""
    raw = env.get(START_TIMEOUT_ENV)
    if not raw:
        return DEFAULT_START_TIMEOUT_S
    try:
        value = float(raw)
    except ValueError:
        return DEFAULT_START_TIMEOUT_S
    return value if math.isfinite(value) and value > 0 else DEFAULT_START_TIMEOUT_S


def detach_options(*, windows: bool) -> dict[str, Any]:
    """``Popen`` keyword arguments that let the service outlive the CLI (research R-5)."""
    if windows:
        # getattr with the documented values: the constants exist only in a Windows build of ``subprocess``.
        detached = getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
        new_group = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
        no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        return {"creationflags": detached | new_group | no_window}
    return {"start_new_session": True}


#: JVM option variables the JVM reads on its own: ambient values would change the verified jar's behaviour.
JVM_OPTION_ENV_VARS = ("JAVA_TOOL_OPTIONS", "JDK_JAVA_OPTIONS", "_JAVA_OPTIONS")
_JAR_FLAG = "-jar"


def with_jvm_options(argv_prefix: Sequence[str], options: Sequence[str]) -> list[str]:
    """*argv_prefix* with *options* before ``-jar``; unchanged for a native build, which takes none."""
    if _JAR_FLAG not in argv_prefix[1:2]:
        return list(argv_prefix)
    return [argv_prefix[0], *options, *argv_prefix[1:]]


def spawn_env(argv: Sequence[str]) -> dict[str, str] | None:
    """The child environment: ``None`` (inherit) for a native build, the process env minus the JVM option variables for ``java -jar``."""
    if _JAR_FLAG not in argv[1:]:
        return None
    return {name: value for name, value in os.environ.items() if name not in JVM_OPTION_ENV_VARS}


def spawn_detached(argv: Sequence[str], log: IO[bytes]) -> subprocess.Popen[bytes]:
    """Start *argv* detached, ``stdin`` from the null device and both output streams into *log*.

    A ``java -jar`` launch drops the ambient JVM option variables (:data:`JVM_OPTION_ENV_VARS`).
    The service runs from the filesystem root: it outlives the CLI, so it must not hold (or need)
    the directory the CLI happened to be started in.
    """
    return subprocess.Popen(
        list(argv),
        cwd=Path(sys.executable).anchor,
        env=spawn_env(argv),
        stdin=subprocess.DEVNULL,
        stdout=log,
        stderr=log,
        close_fds=True,
        **detach_options(windows=is_windows()),
    )


def pid_alive(pid: int) -> bool:
    """Whether *pid* names a running process (a zombie awaiting its parent counts as exited)."""
    if pid <= 0:
        return False
    try:
        return psutil.Process(pid).status() != psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return False
    except psutil.AccessDenied:
        return True


def terminate_pid(pid: int) -> None:
    """SIGTERM on POSIX, TerminateProcess on Windows; a process that is already gone is not an error."""
    with contextlib.suppress(psutil.NoSuchProcess):
        psutil.Process(pid).terminate()


def process_create_time(pid: int) -> float | None:
    """When *pid* was created (epoch seconds), or ``None`` when there is no such process to read."""
    if pid <= 0:
        return None
    try:
        return psutil.Process(pid).create_time()
    except psutil.Error:
        return None


def _epoch(stamp: str) -> float | None:
    """*stamp* (ISO 8601 with an offset) as epoch seconds; ``None`` for a malformed or naive stamp."""
    try:
        moment = parse_iso(stamp)
    except ValueError:
        return None
    return None if moment.tzinfo is None else moment.timestamp()


class CreationProof(enum.Enum):
    """What the creation time of the published pid proves about it (FR-008, beyond the pid)."""

    #: Created when the published instance started: it is the instance.
    MATCHES = "matches"
    #: Created after the published instance started: the pid was reused by another process.
    REUSED = "reused"
    #: Nothing readable, or created long before the instance's start window: proves neither way.
    UNPROVEN = "unproven"


def proof_window(configured: float) -> float:
    """The start window used to prove an instance: the configured budget, never below :data:`MIN_PROOF_START_WINDOW_S`."""
    return max(configured, MIN_PROOF_START_WINDOW_S)


def creation_proof(endpoint: ServiceEndpoint, *, start_window: float) -> CreationProof:
    """Compare the creation time of the process *endpoint* names with the ``started_at`` it published.

    A service publishes ``started_at`` after its process was created and before the start budget ran
    out; a reused pid belongs to a process created later. Anything unreadable proves nothing.
    """
    created = process_create_time(endpoint.pid)
    published = _epoch(endpoint.started_at)
    if created is None or published is None:
        return CreationProof.UNPROVEN
    lead = published - created
    if lead < -_CREATE_TIME_SLACK_S:
        return CreationProof.REUSED
    if lead <= start_window + _CREATE_TIME_SLACK_S:
        return CreationProof.MATCHES
    return CreationProof.UNPROVEN


#: Exit codes of ``serve`` (LAUNCHER.md, "Exit codes"): 0 is "another instance holds the lock".
_EXIT_STATE_DIR_ROOT_MISMATCH = 3
PinVersion = Callable[[str], str]


def service_layout(repo_root: Path) -> ServiceLayout:
    """The root and git common dir of the repository holding *repo_root*, the same from every checkout.

    The root is the first ``worktree`` entry of ``git worktree list --porcelain`` (LAUNCHER.md, "Start"),
    never the top level of the linked worktree Core runs in.
    """
    common = git_common_dir(Path(repo_root))  # first: outside a repository this is the named NotAGitRepositoryError

    def main_checkout() -> Path:
        entries = worktree_entries(Path(repo_root))
        return entries[0].path if entries else Path(repo_root)

    # Which checkout is the main one changes only with the config or the worktree files, which the cache checks.
    root = cached_git_read(Path(repo_root), ("service-main-checkout", str(repo_root)), main_checkout, depends=Depends(checkouts=True))
    return ServiceLayout(root=root.resolve(), git_common_dir=common)


def pinned_contract_version(service: str) -> str:
    """The release of the ledger contract the pinned build of *service* serves (the pin's tag version).

    Events moves its contracts in lockstep with its release (13.0.0 on), so ``v13.0.0-rc.1`` serves
    ``13.0.0-rc.1``. A missing or invalid pin is the resolver's own ``SERVICE_PIN_INVALID`` refusal.
    """
    path = find_pin(service)
    if path is None:
        raise no_pin_refusal(service)
    pin = load_pin(path)
    version = tag_version(pin.tag)
    if version is None:  # load_pin validated the tag; kept for the type checker
        raise ServiceRefusal(
            ServiceRefusalCode.PIN_INVALID, f"the pin of {service} names no release tag", remedy_for(ServiceRefusalCode.PIN_INVALID, variant="malformed")
        )
    return version


def _log_path(state_dir: Path) -> Path:
    return state_dir / SERVICE_LOG


def _unconfirmed_message(service: str, pid: int, state_dir: Path) -> str:
    return (
        f"the {service} process {pid} is still alive but could not be proven to be the published instance,"
        f" so it was not signalled; check that process and end it by hand if it is the stuck service"
        f" (its log is {_log_path(state_dir)})"
    )


def _warn_stderr(message: str) -> None:
    print(message, file=sys.stderr)


def _default_resolve(service: str) -> ResolvedBinary:
    return resolve_binary(service)


def _ensure_directory(state_dir: Path) -> Path:
    """The state directory, created owner-only when missing; an existing one is never changed."""
    with contextlib.suppress(FileExistsError):
        state_dir.mkdir(mode=_OWNER_ONLY_DIRECTORY)
    return state_dir


def _open_log(path: Path) -> IO[bytes]:
    """Open the log for appending; ``O_NOFOLLOW`` (where the platform has it) refuses a symlink planted in its place."""
    flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    descriptor = os.open(path, flags, _OWNER_ONLY_FILE)
    return os.fdopen(descriptor, "ab")


def _state_dir_refusal(service: str, directory: Path, exc: OSError) -> ServiceRefusal:
    """The state directory or its log could not be prepared (read-only or full ``.git``, a planted symlink)."""
    return ServiceRefusal(
        ServiceRefusalCode.UNHEALTHY,
        f"cannot prepare {directory} to start the {service} ({_os_cause(exc)})",
        remedy_for(ServiceRefusalCode.UNHEALTHY, variant="state_dir", directory=directory),
    )


def _spawn_refusal(service: str, argv: Sequence[str], resolved: ResolvedBinary, exc: OSError) -> ServiceRefusal:
    """The verified binary (or the Java runtime for a jar) could not be executed."""
    program = argv[0]
    via = "" if Path(program) == resolved.path else f" through {program}"
    return ServiceRefusal(
        ServiceRefusalCode.BINARY_MISSING,
        f"cannot run {resolved.path}{via} for the {service} ({_os_cause(exc)})",
        remedy_for(ServiceRefusalCode.BINARY_MISSING, variant="spawn", service=service, program=program),
    )


def _os_cause(exc: OSError) -> str:
    return f"{type(exc).__name__}: {exc.strerror}" if exc.strerror else type(exc).__name__


def _start_line(service: str, resolved: ResolvedBinary) -> bytes:
    kind = "pinned" if resolved.pinned else "UNPINNED"
    line = f"{now_utc_iso()} spec-kitty: starting {service} from {resolved.path} (sha256 {resolved.sha256[:_DIGEST_PREFIX]}, {kind})\n"
    return line.encode("utf-8")


def _mismatch(service: str, message: str) -> ServiceRefusal:
    return ServiceRefusal(ServiceRefusalCode.VERSION_MISMATCH, message, remedy_for(ServiceRefusalCode.VERSION_MISMATCH, service=service))


def _check_identity(handshake: Handshake, policy: ServicePolicy, layout: ServiceLayout) -> None:
    """Refuse a service of another root, or one that speaks no protocol major of this CLI for that service."""
    if handshake.repository_id != repository_id(layout.root):
        raise _mismatch(policy.service, f"a {policy.service} serving another root answered at the endpoint of {layout.root}")
    try:
        negotiate_protocol_version(handshake.protocol_versions, policy.kind.protocol_versions)
    except LaunchShapeError as exc:
        raise _mismatch(policy.service, str(exc)) from None


def _check_contract_name(endpoint: ServiceEndpoint, policy: ServicePolicy) -> None:
    """A service without a ledger: its contract by name; the handshake already settled the protocol major."""
    if endpoint.contract_name != policy.kind.contract:
        raise ServiceRefusal(
            ServiceRefusalCode.CONTRACT_MISMATCH,
            f"the endpoint file of the {policy.service} names the contract {endpoint.contract_name!r}, not {policy.kind.contract!r}",
            remedy_for(ServiceRefusalCode.CONTRACT_MISMATCH, service=policy.service),
        )


def _check_served(endpoint: ServiceEndpoint, policy: ServicePolicy, layout: ServiceLayout, contract_version: str | None) -> None:
    """The verified instance serves the contract the pin names and the one storage directory both Events services share.

    *contract_version* is ``None`` for a service that keeps no ledger: a running build of any release
    that speaks the protocol major is used, and there is no storage directory to compare.
    """
    if contract_version is None:
        _check_contract_name(endpoint, policy)
        return
    expected = (policy.kind.contract, contract_version)
    if (endpoint.contract_name, endpoint.contract_version) != expected:
        raise ServiceRefusal(
            ServiceRefusalCode.CONTRACT_MISMATCH,
            f"the running {policy.service} serves {endpoint.contract_name} {endpoint.contract_version}; this CLI pins {expected[0]} {expected[1]}",
            remedy_for(ServiceRefusalCode.CONTRACT_MISMATCH, service=policy.service),
        )
    storage = layout.storage_dir.resolve().as_posix()
    if endpoint.storage_dir != storage:
        raise ServiceRefusal(
            ServiceRefusalCode.STORAGE_MISMATCH,
            f"the running {policy.service} serves the storage directory {endpoint.storage_dir}, not {storage}",
            remedy_for(ServiceRefusalCode.STORAGE_MISMATCH, service=policy.service, storage_dir=storage),
        )


def _read_endpoint(target: _Target) -> ServiceEndpoint | None:
    """The published endpoint, ``None`` when there is none; every other endpoint refusal propagates unchanged."""
    try:
        return read_endpoint_file(endpoint_file_path(target.state_dir), stores=target.policy.kind.ledger)
    except EndpointFileError as exc:
        if exc.error_code == EndpointRefusalCode.MISSING.value:
            return None
        raise


class _Child(Protocol):
    """The part of ``subprocess.Popen`` the discard uses."""

    def poll(self) -> int | None: ...

    def terminate(self) -> None: ...

    def kill(self) -> None: ...

    def wait(self, timeout: float | None = None) -> int: ...


def _lock_holder(target: _Target) -> int | None:
    """The live pid the published endpoint names, or ``None`` (no readable endpoint, or its process is gone)."""
    try:
        endpoint = _read_endpoint(target)
    except EndpointFileError:
        return None  # an untrusted file names no holder; the refusal itself stays UNHEALTHY
    if endpoint is None or not pid_alive(endpoint.pid):
        return None
    pid: int = endpoint.pid
    return pid


def _discard(process: _Child) -> None:
    """Stop a child this launcher spawned. Its own handle names it, so no pid can have been reused."""
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=_DISCARD_WAIT_S)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


@dataclass(frozen=True)
class _Target:
    """One service of one repository: its policy, the repository layout and its state directory."""

    policy: ServicePolicy
    layout: ServiceLayout

    @property
    def service(self) -> str:
        return self.policy.service

    @property
    def state_dir(self) -> Path:
        return self.policy.state_dir(self.layout)


class ServiceLauncher:
    """Hands out a verified, healthy endpoint of a service, starting it when needed.

    Every collaborator is injectable for tests: ``resolve`` (default: :func:`resolve_binary`),
    ``spawn`` (default: :func:`spawn_detached`), ``pin_version`` (default: the pinned contract
    release, :func:`pinned_contract_version`), ``clock`` and ``sleep``, and ``warn``, which receives
    the resolver's warning (the unpinned developer opt-in) on every start. ``start_timeout`` defaults
    to ``SPEC_KITTY_SERVICE_START_TIMEOUT`` or 15 s (NFR-002); ``idle_timeout``, when given, is passed
    to the service as ``--idle-timeout``. ``serve_options`` gives further options of the one service
    this launcher is made for; it is asked only when a service is started, never for one that is reused.
    """

    def __init__(
        self,
        *,
        resolve: Resolver | None = None,
        spawn: Spawner | None = None,
        pin_version: PinVersion | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        start_timeout: float | None = None,
        poll_interval: float = POLL_INTERVAL_S,
        stop_timeout: float = STOP_TIMEOUT_S,
        idle_timeout: int | None = None,
        serve_options: Callable[[], Sequence[str]] | None = None,
        client_timeout: float = DEFAULT_TIMEOUT_S,
        warn: Callable[[str], None] | None = None,
    ) -> None:
        self._resolve = _default_resolve if resolve is None else resolve
        self._spawn = spawn_detached if spawn is None else spawn
        # The pin ships with the installed package: one launcher (one CLI invocation) reads it once per service.
        # A refused pin raises and is not kept. The endpoint itself is still verified on every `ensure`.
        self._pin_version = functools.cache(pinned_contract_version if pin_version is None else pin_version)
        self._clock = clock
        self._sleep = sleep
        self._start_timeout = start_timeout_from_env(os.environ) if start_timeout is None else start_timeout
        self._poll_interval = poll_interval
        self._stop_timeout = stop_timeout
        self._idle_timeout = idle_timeout
        self._serve_options = serve_options
        self._client_timeout = client_timeout
        self._warn = _warn_stderr if warn is None else warn

    # -- public surface ------------------------------------------------------------------------

    def ensure(self, service: str, repo_root: Path) -> ServiceEndpoint:
        """A healthy, identity-checked endpoint of *service* for the repository of *repo_root*, or a refusal."""
        target = _Target(policy_for(service), service_layout(repo_root))
        # Only a ledger service must match its pin, so only there is the pin read before a running one is reused.
        contract_version = self._pin_version(service) if target.policy.kind.ledger else None
        endpoint = self._reusable(target)
        if endpoint is not None:
            _check_served(endpoint, target.policy, target.layout, contract_version)
            return endpoint
        return self._start(target, contract_version)

    def stop(self, service: str, repo_root: Path) -> StopOutcome:
        """Stop the running instance of *service* for the repository of *repo_root* (FR-009)."""
        target = _Target(policy_for(service), service_layout(repo_root))
        endpoint = _read_endpoint(target)
        if endpoint is None:
            return StopOutcome.NOT_RUNNING
        client = self._client(endpoint, target.policy)
        if self._answers_as(client, endpoint):
            # The answer to /api/v1/shutdown does not decide the outcome; liveness and identity below do.
            with contextlib.suppress(ServiceUnreachable):
                client.shutdown()
            if self._wait_for_exit(endpoint.pid):
                return StopOutcome.STOPPED
        elif not pid_alive(endpoint.pid):
            return StopOutcome.NOT_RUNNING  # a stale file naming a process that is gone
        return self._force_if_proven(target, client, endpoint)

    def _force_if_proven(self, target: _Target, client: ServiceClient, endpoint: ServiceEndpoint) -> StopOutcome:
        """Terminate the live published pid only once it is proven to be the instance; else report it unconfirmed.

        Proof is a handshake answering as the endpoint's instance, or a process creation time that
        matches the endpoint's ``started_at``; a pid alone is never enough (pid reuse). A process
        created after the instance started is proven to be another process reusing the pid: the
        instance is gone, so the outcome is ``NOT_RUNNING`` and nothing invites ending that process.
        """
        if not self._answers_as(client, endpoint):
            proof = creation_proof(endpoint, start_window=proof_window(self._start_timeout))
            if proof is CreationProof.REUSED:
                return StopOutcome.NOT_RUNNING
            if proof is CreationProof.UNPROVEN:
                self._warn(_unconfirmed_message(target.service, endpoint.pid, target.state_dir))
                return StopOutcome.UNCONFIRMED
        terminate_pid(endpoint.pid)
        if self._wait_for_exit(endpoint.pid):
            return StopOutcome.FORCED
        self._warn(_unconfirmed_message(target.service, endpoint.pid, target.state_dir))
        return StopOutcome.UNCONFIRMED

    # -- phases ----------------------------------------------------------------------------------

    def _client(self, endpoint: ServiceEndpoint, policy: ServicePolicy) -> ServiceClient:
        return ServiceClient(endpoint, policy.kind, timeout=self._client_timeout)

    def _reusable(self, target: _Target) -> ServiceEndpoint | None:
        """The published endpoint when it passes the ready check; ``None`` when absent or stale."""
        endpoint = _read_endpoint(target)
        if endpoint is None:
            return None
        return self._verified(endpoint, target)

    def _verified(self, endpoint: ServiceEndpoint, target: _Target) -> ServiceEndpoint | None:
        """*endpoint* when its service is this repository's, speaks our protocol and is ready; ``None`` when stale."""
        client = self._client(endpoint, target.policy)
        try:
            handshake = client.handshake()
            if handshake.instance_id != endpoint.instance_id:
                return None  # another instance answers at a published port: the file is stale
            _check_identity(handshake, target.policy, target.layout)
            health = client.health()
        except ServiceUnreachable:
            return None
        if health.status != _READY or health.instance_id != endpoint.instance_id:
            return None
        return endpoint

    def _start(self, target: _Target, contract_version: str | None) -> ServiceEndpoint:
        resolved = self._resolve(target.service)
        if target.policy.kind.ledger:
            ensure_ledger_worktree(target.layout.root, target.layout.git_common_dir)
        argv = [
            *with_jvm_options(resolved.argv_prefix, target.policy.jvm_options),
            *target.policy.start_args(target.layout),
            *(self._serve_options() if self._serve_options is not None else ()),
            *self._idle_args(),
        ]
        with self._prepared_log(target, resolved) as log:
            if resolved.warning:
                self._warn(resolved.warning)
            verify_before_exec(target.service, resolved)
            try:
                process = self._spawn(argv, log)
            except OSError as exc:  # no exec bit, a noexec mount, a vanished file, a foreign binary format
                raise _spawn_refusal(target.service, argv, resolved, exc) from exc
        return self._await_ready(target, process, contract_version)

    @staticmethod
    def _prepared_log(target: _Target, resolved: ResolvedBinary) -> IO[bytes]:
        """The state directory and the open log, with the start line written; an ``OSError`` is a refusal."""
        directory = target.state_dir
        try:
            log = _open_log(_ensure_directory(directory) / SERVICE_LOG)
        except OSError as exc:
            raise _state_dir_refusal(target.service, directory, exc) from exc
        try:
            log.write(_start_line(target.service, resolved))
            log.flush()
        except OSError as exc:
            log.close()
            raise _state_dir_refusal(target.service, directory, exc) from exc
        return log

    def _idle_args(self) -> list[str]:
        return [] if self._idle_timeout is None else ["--idle-timeout", str(self._idle_timeout)]

    def _await_ready(self, target: _Target, process: subprocess.Popen[bytes], contract_version: str | None) -> ServiceEndpoint:
        """Poll until a verified endpoint that serves the pinned contract and storage is published, or stop *process* and refuse.

        A contract or storage mismatch of the endpoint found also stops the child this launcher just spawned.

        A ``MALFORMED`` endpoint read is "not ready yet" until the deadline (on Windows a reader can
        catch the file while the service replaces it), and is raised if it is still malformed then.
        ``EXPOSED`` and ``NOT_LOOPBACK`` stay fatal at once: those are security refusals.
        """
        deadline = self._clock() + self._start_timeout
        try:
            while True:
                endpoint, malformed = self._poll_endpoint(target)
                if endpoint is not None:
                    _check_served(endpoint, target.policy, target.layout, contract_version)
                    return endpoint  # ours, or a concurrent starter's whose lock won
                self._refuse_if_failed(target, process)
                if self._clock() >= deadline:
                    if malformed is not None:
                        raise malformed
                    raise self._unhealthy(target, self._timeout_reason(process.poll(), target))
                self._sleep(self._poll_interval)
        except (ServiceRefusal, EndpointFileError):
            _discard(process)
            raise

    def _poll_endpoint(self, target: _Target) -> tuple[ServiceEndpoint | None, EndpointFileError | None]:
        """One ready check: ``(endpoint, None)``, ``(None, None)`` when not ready, ``(None, error)`` for a malformed read."""
        try:
            return self._reusable(target), None
        except EndpointFileError as exc:
            if exc.error_code != EndpointRefusalCode.MALFORMED.value:
                raise
            return None, exc

    def _refuse_if_failed(self, target: _Target, process: subprocess.Popen[bytes]) -> None:
        """Refuse at once when the child failed; exit code 0 means another instance holds the lock."""
        code = process.poll()
        if code == _EXIT_STATE_DIR_ROOT_MISMATCH:
            ledger = target.policy.kind.ledger
            bound_to = "the other service, another root or storage directory, or by an older build" if ledger else "another service or another root"
            raise ServiceRefusal(
                ServiceRefusalCode.STATE_DIR_ROOT_MISMATCH,
                f"the {target.service} refused its state directory {target.state_dir}: it is bound to {bound_to}"
                f" (exit {code}; its log is {_log_path(target.state_dir)})",
                remedy_for(
                    ServiceRefusalCode.STATE_DIR_ROOT_MISMATCH,
                    variant=None if ledger else "no_ledger",
                    service=target.service,
                    state_dir=target.state_dir,
                    storage_dir=target.layout.storage_dir,
                ),
            )
        if code not in (None, 0):
            raise self._unhealthy(target, f"exited with code {code} before it was ready")

    def _timeout_reason(self, exit_code: int | None, target: _Target) -> str:
        """Why the start budget ran out, naming a live instance that holds the lock when there is one."""
        reason = f"did not become ready within {self._start_timeout:g} s"
        if exit_code != 0:
            return reason
        holder = _lock_holder(target)
        if holder is None:
            return f"{reason}: the started process exited because another instance holds the lock"
        return f"{reason}: another instance (pid {holder}) holds the lock and is draining or not ready"

    @staticmethod
    def _unhealthy(target: _Target, why: str) -> ServiceRefusal:
        return ServiceRefusal(
            ServiceRefusalCode.UNHEALTHY,
            f"the {target.service} {why}; its log is {_log_path(target.state_dir)}",
            remedy_for(ServiceRefusalCode.UNHEALTHY, service=target.service, state_dir=target.state_dir),
        )

    def _answers_as(self, client: ServiceClient, endpoint: ServiceEndpoint) -> bool:
        """Whether the service at *endpoint* still answers as the endpoint's own instance."""
        try:
            answered: str = client.handshake().instance_id
        except ServiceUnreachable:
            return False
        expected: str = endpoint.instance_id
        return answered == expected

    def _wait_for_exit(self, pid: int) -> bool:
        deadline = self._clock() + self._stop_timeout
        while self._clock() < deadline:
            if not pid_alive(pid):
                return True
            self._sleep(self._poll_interval)
        return not pid_alive(pid)


def write_endpoint_for(repo_root: Path, *, launcher: ServiceLauncher | None = None) -> ServiceEndpoint:
    """The write service's verified endpoint (base URL, token) for the repository of *repo_root*, started when needed."""
    return (launcher or ServiceLauncher()).ensure(WRITE_SERVICE.service, repo_root)


def read_endpoint_for(repo_root: Path, *, launcher: ServiceLauncher | None = None) -> ServiceEndpoint:
    """The read service's verified endpoint (base URL, token) for the repository of *repo_root*, started when needed."""
    return (launcher or ServiceLauncher()).ensure(READ_SERVICE.service, repo_root)
