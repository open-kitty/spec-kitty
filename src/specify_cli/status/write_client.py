"""The write seam: the only caller of the Events write service's ledger routes (T029, Option C).

Core reaches the write service (``contracts/mission-write``, protocol major 2) only through the
generated client ``openkitty_events_mission_write_client``, and only from here. The rows are the
generated request models (their builders live with the writers: WP06 for work-package rows, WP15
for Mission-level rows); this seam sends them, minted ids come back, and every refusal becomes one
named Core outcome. Nothing in Core names a ledger path: a Mission is addressed by ``mission_id``.

**Idempotency** (Core owner, 26 Dec 2026, after the Events idempotency spike). The caller mints one
``Idempotency-Key`` per logical write and passes it in; a write without one is a Core defect and is
refused here, before anything is sent. The same key and the same rows go out on every retry of that
logical write, so the service recognises a retry before its continuity checks: an equal retry is
answered with the first ids, a write cut short is completed with only its missing rows.

**Sent-At** is required on every write: the time of *this* attempt, RFC 3339 in the ``at`` form
(``+00:00``). The service keeps the first attempt's value for rows a retry finds stored.

**Activation-Id** names the project a row belongs to (spec-kitty-events#461): the Charter activation of a
connected project, sent on every write and on no repair. It is read once per logical write, before
anything is sent, and nothing can add it to a row afterwards, so a project whose pointer cannot be read
is refused (``CHARTER_POINTER_UNREADABLE``, Operator ruling 2026-12-29). A project without Charter sends none.

**Retries** are bounded and only where the contract makes them safe: a lost response (the transport
failed, whether or not the service recorded the write), ``SERVICE_BUSY`` (after ``Retry-After``),
``SERVICE_DRAINING`` (re-read ``endpoint.json``: another instance may serve now) and
``WRITE_TOKEN_INVALID`` (re-read ``endpoint.json`` once). A rejection is never retried: the record
moved on, so the caller re-reads and decides again.

**Refusals** route on ``code`` and, for ``TRANSITION_REJECTED``, ``reason`` -- never on the HTTP
status alone. Both enums are open (``x-enum-open``): a code or reason Core does not know becomes a
named fallback that carries the raw value.
"""

from __future__ import annotations

import enum
import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, TypeVar

import urllib3

from kernel.clock import now_utc

from specify_cli.core.errors import StructuredError
from specify_cli.services.launch_protocol import WRITE_SERVICE, ServiceEndpoint

if TYPE_CHECKING:
    from openkitty_events_mission_write_client import (
        AnnotationRow,
        MissionRowsRequest,
        OperationalFactRow,
        StatusLogRepairAck,
        StatusLogRepairRequest,
        TransitionBatch,
        TransitionUnitRequest,
    )

__all__ = ["CoreWriteCode", "EventsWriteClient", "StatusWriteRefused", "sent_at_now"]

#: The protocol major Core speaks with the write service (Events 13); major 1 is refused there.
WRITE_PROTOCOL_MAJOR: int = WRITE_SERVICE.protocol_versions[-1]
#: How many times one logical write is sent at most (the first attempt and its retries).
MAX_ATTEMPTS = 4
#: The longest ``Retry-After`` this seam honours before it gives up on a busy service.
MAX_RETRY_AFTER_S = 10.0
_DEFAULT_RETRY_AFTER_S = 1.0
#: Per-request timeouts (connect, read): the service acknowledges a durable write, so reads get time.
REQUEST_TIMEOUT_S = (3.05, 30.0)

#: The command that shows whether a write whose answer was lost was recorded, by the rows it wrote.
_CHECK_WORK_PACKAGES = "spec-kitty agent tasks status"
_CHECK_MISSION_ROWS = "spec-kitty events tail --once --log mission --mission {mission_id}"

T = TypeVar("T")
EndpointProvider = Callable[[], ServiceEndpoint]
#: Answers the Charter activation id a write names its project by, ``None`` for a project without Charter.
ActivationProvider = Callable[[], str | None]


class CoreWriteCode(enum.StrEnum):
    """The named Core outcome of each write refusal (the contract's ``WriteRefusalCode`` and reasons)."""

    #: ``TRANSITION_REJECTED`` / ``stale_from_lane``: the work package's state moved since the caller read it.
    STATE_MOVED = "STATUS_STATE_MOVED"
    #: ``TRANSITION_REJECTED`` / ``stale_from_step``: the Mission's recorded position moved.
    MISSION_STEP_MOVED = "MISSION_STEP_MOVED"
    #: ``TRANSITION_REJECTED`` / ``stale_previous_event``: the Mission ledger's last row is not the one expected.
    MISSION_ROW_MOVED = "MISSION_ROW_MOVED"
    #: ``TRANSITION_REJECTED`` with a reason Core does not know (open enum): still a rejection, never retried.
    TRANSITION_REJECTED = "STATUS_TRANSITION_REJECTED"
    #: ``LEDGER_UNPARSEABLE``: a ledger line needs repair by hand; a re-read or a retry changes nothing.
    LEDGER_UNPARSEABLE = "STATUS_LEDGER_UNPARSEABLE"
    #: ``MISSION_NOT_FOUND``: the storage holds no ledger of the Mission.
    LEDGER_NOT_FOUND = "MISSION_LEDGER_NOT_FOUND"
    STATUS_LOCK_HELD = "STATUS_LOCK_HELD"
    IDEMPOTENCY_KEY_REUSED = "IDEMPOTENCY_KEY_REUSED"
    PERSISTENCE_FAILED = "STATUS_EVENT_PERSISTENCE_VERIFICATION_FAILED"
    #: ``REQUEST_MALFORMED`` / ``REQUEST_REFUSED`` / ``REQUEST_TOO_LARGE`` / ``PROTOCOL_VERSION_UNSUPPORTED``:
    #: Core sent something the contract refuses -- a Core defect, never retried. The raw code is kept.
    REQUEST_REFUSED = "EVENTS_REQUEST_REFUSED"
    #: ``SERVICE_FAULT``: an Events defect, not a verdict on the write (#440).
    SERVICE_FAULT = "EVENTS_SERVICE_FAULT"
    #: ``SERVICE_BUSY`` / ``SERVICE_DRAINING`` / ``WRITE_TOKEN_INVALID`` still answered after the bounded retries.
    SERVICE_UNAVAILABLE = "EVENTS_SERVICE_UNAVAILABLE"
    #: The service could not be reached (or kept losing the response) after the bounded retries.
    SERVICE_UNREACHABLE = "EVENTS_SERVICE_UNREACHABLE"
    #: A code Core does not know (open enum), carried as written.
    UNKNOWN_REFUSAL = "EVENTS_WRITE_REFUSAL_UNKNOWN"
    #: A write call without an idempotency key: a Core defect, refused before sending.
    KEY_MISSING = "STATUS_WRITE_IDEMPOTENCY_KEY_MISSING"
    #: The project's Charter pointer exists but names no usable activation: refused before sending.
    POINTER_UNREADABLE = "CHARTER_POINTER_UNREADABLE"


_REASON_CODE: dict[str, CoreWriteCode] = {
    "stale_from_lane": CoreWriteCode.STATE_MOVED,
    "stale_from_step": CoreWriteCode.MISSION_STEP_MOVED,
    "stale_previous_event": CoreWriteCode.MISSION_ROW_MOVED,
}
_CODE: dict[str, CoreWriteCode] = {
    "LEDGER_UNPARSEABLE": CoreWriteCode.LEDGER_UNPARSEABLE,
    "MISSION_NOT_FOUND": CoreWriteCode.LEDGER_NOT_FOUND,
    "STATUS_LOCK_HELD": CoreWriteCode.STATUS_LOCK_HELD,
    "IDEMPOTENCY_KEY_REUSED": CoreWriteCode.IDEMPOTENCY_KEY_REUSED,
    "STATUS_EVENT_PERSISTENCE_VERIFICATION_FAILED": CoreWriteCode.PERSISTENCE_FAILED,
    "REQUEST_MALFORMED": CoreWriteCode.REQUEST_REFUSED,
    "REQUEST_REFUSED": CoreWriteCode.REQUEST_REFUSED,
    "REQUEST_TOO_LARGE": CoreWriteCode.REQUEST_REFUSED,
    "PROTOCOL_VERSION_UNSUPPORTED": CoreWriteCode.REQUEST_REFUSED,
    "SERVICE_FAULT": CoreWriteCode.SERVICE_FAULT,
}
_TRANSITION_REJECTED = "TRANSITION_REJECTED"
_SERVICE_BUSY = "SERVICE_BUSY"
_SERVICE_DRAINING = "SERVICE_DRAINING"
_TOKEN_INVALID = "WRITE_TOKEN_INVALID"  # noqa: S105 -- a refusal code name, not a credential
_REREAD_ENDPOINT = frozenset({_SERVICE_DRAINING, _TOKEN_INVALID})


class StatusWriteRefused(StructuredError):
    """A write the service refused (or Core could not complete), as one named Core outcome.

    ``code`` is the :class:`CoreWriteCode`; ``events_code`` and ``reason`` are the contract's values as
    the service sent them (``None`` when nothing was answered). ``outcome_unknown`` is true when a request
    went out and no answer came back: the write may be recorded. The message never carries the token.
    """

    def __init__(
        self,
        code: CoreWriteCode,
        message: str,
        *,
        events_code: str | None = None,
        reason: str | None = None,
        status: int | None = None,
        outcome_unknown: bool = False,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.error_code = code.value
        self.events_code = events_code
        self.reason = reason
        self.status = status
        self.outcome_unknown = outcome_unknown

    def __str__(self) -> str:
        return f"{self.args[0]}\nError code: {self.error_code}."


def sent_at_now() -> str:
    """The ``Sent-At`` of an attempt made now: RFC 3339, UTC as ``+00:00`` (the form of ``at``)."""
    return now_utc().isoformat(timespec="microseconds")


@dataclass(frozen=True)
class _Problem:
    """The parts of a refusal body Core routes on (``WriteRefusal``: code, reason, status, detail)."""

    status: int
    code: str | None
    reason: str | None
    detail: str | None
    retry_after: float | None


def _retry_after(headers: Any) -> float | None:
    raw = headers.get("Retry-After") if headers is not None else None
    try:
        return max(0.0, float(raw)) if raw is not None else None
    except ValueError:
        return None


def _problem(exc: Any) -> _Problem:
    """Read the refusal body of a generated-client ``ApiException``; a body outside the contract keeps only the status."""
    body: Any = None
    try:
        body = json.loads(exc.body) if isinstance(exc.body, str | bytes) and exc.body else None
    except ValueError:
        body = None
    fields = body if isinstance(body, dict) else {}

    def text(name: str) -> str | None:
        value = fields.get(name)
        return value if isinstance(value, str) else None

    return _Problem(int(exc.status or 0), text("code"), text("reason"), text("detail"), _retry_after(exc.headers))


def _refusal(problem: _Problem, what: str) -> StatusWriteRefused:
    """The named Core outcome of a refusal no retry can change."""
    code = problem.code
    if code == _TRANSITION_REJECTED:
        core = _REASON_CODE.get(problem.reason or "", CoreWriteCode.TRANSITION_REJECTED)
        message = f"{what} was rejected ({problem.reason or 'no reason'}): the record moved on; re-read it and decide again"
    elif code in _CODE:
        core = _CODE[code]
        message = f"{what} was refused with {code}"
    elif code == _TOKEN_INVALID:
        core = CoreWriteCode.SERVICE_UNAVAILABLE
        message = f"{what} was still refused with {code} after endpoint.json was read again"
    elif code in _REREAD_ENDPOINT or code == _SERVICE_BUSY:
        core = CoreWriteCode.SERVICE_UNAVAILABLE
        message = f"{what} was still refused with {code} after {MAX_ATTEMPTS} attempts"
    else:
        core = CoreWriteCode.UNKNOWN_REFUSAL
        message = f"{what} was refused with a code this Core does not know: {code!r} (HTTP {problem.status})"
    if problem.detail:
        message = f"{message}: {problem.detail}"
    if core is CoreWriteCode.PERSISTENCE_FAILED:
        # The usual cause: an interrupted write left an incomplete last row, which no read reports.
        message = f"{message} Run `spec-kitty agent status doctor --mission <slug> --fix` to repair an incomplete last row, then try again."
    return StatusWriteRefused(core, message, events_code=code, reason=problem.reason, status=problem.status)


class EventsWriteClient:
    """The write seam, bound to the write service an endpoint provider names.

    *endpoint* is called for the endpoint to use, and again when the service is draining or the token
    was refused (both mean: read ``endpoint.json`` again); the default for the CLI is
    ``lambda: specify_cli.services.launcher.write_endpoint_for(repo_root)``. *activation* answers the
    project's Charter activation id, or raises :class:`StatusWriteRefused`; it has no default, because a
    row written without its id can never be given one. *recorded* is given the
    endpoint that acknowledged a write, after each one. *sleep* is injectable for tests.
    """

    def __init__(
        self,
        endpoint: EndpointProvider,
        *,
        activation: ActivationProvider,
        sleep: Callable[[float], None] = time.sleep,
        sent_at: Callable[[], str] = sent_at_now,
        recorded: Callable[[ServiceEndpoint], None] = lambda _endpoint: None,
    ) -> None:
        self._endpoint_provider = endpoint
        self._activation = activation
        self._sleep = sleep
        self._sent_at = sent_at
        self._recorded = recorded
        self._api: Any = None

    # -- the routes ---------------------------------------------------------------------------------

    def record_transition_unit(self, mission_id: str, unit: TransitionUnitRequest, *, idempotency_key: str) -> tuple[str, ...]:
        """One work-package transition (and its annotation): the minted ``event_id`` of each row, in row order."""
        ack = self._write(
            "the transition",
            idempotency_key,
            lambda api, sent_at, activation_id: api.work_packages.record_work_package_transition(
                mission_id, WRITE_PROTOCOL_MAJOR, sent_at, unit, idempotency_key=idempotency_key, activation_id=activation_id, _request_timeout=REQUEST_TIMEOUT_S
            ),
        )
        return tuple(ack.event_ids)

    def record_transition_batch(self, mission_id: str, batch: TransitionBatch, *, idempotency_key: str) -> tuple[tuple[str, ...], ...]:
        """Several transition units written together: one tuple of minted ids per unit, in request order."""
        ack = self._write(
            "the transition batch",
            idempotency_key,
            lambda api, sent_at, activation_id: api.work_packages.record_work_package_transition_batch(
                mission_id, WRITE_PROTOCOL_MAJOR, sent_at, batch, idempotency_key=idempotency_key, activation_id=activation_id, _request_timeout=REQUEST_TIMEOUT_S
            ),
        )
        return tuple(tuple(unit.event_ids) for unit in ack.units)

    def record_annotation(self, mission_id: str, row: AnnotationRow, *, idempotency_key: str) -> tuple[str, ...]:
        """One inner-state annotation of a work package."""
        ack = self._write(
            "the annotation",
            idempotency_key,
            lambda api, sent_at, activation_id: api.work_packages.record_inner_state_annotation(
                mission_id, WRITE_PROTOCOL_MAJOR, sent_at, row, idempotency_key=idempotency_key, activation_id=activation_id, _request_timeout=REQUEST_TIMEOUT_S
            ),
        )
        return tuple(ack.event_ids)

    def record_operational_fact(self, mission_id: str, row: OperationalFactRow, *, idempotency_key: str) -> tuple[str, ...]:
        """One operational fact of a work package."""
        ack = self._write(
            "the operational fact",
            idempotency_key,
            lambda api, sent_at, activation_id: api.work_packages.record_operational_fact(
                mission_id, WRITE_PROTOCOL_MAJOR, sent_at, row, idempotency_key=idempotency_key, activation_id=activation_id, _request_timeout=REQUEST_TIMEOUT_S
            ),
        )
        return tuple(ack.event_ids)

    def record_mission_rows(self, mission_id: str, request: MissionRowsRequest, *, idempotency_key: str) -> tuple[str, ...]:
        """Mission-level rows (their ``expectedPreviousEventId``, when set, travels in *request*)."""
        ack = self._write(
            "the Mission rows",
            idempotency_key,
            lambda api, sent_at, activation_id: api.missions.record_mission_rows(
                mission_id, WRITE_PROTOCOL_MAJOR, sent_at, request, idempotency_key=idempotency_key, activation_id=activation_id, _request_timeout=REQUEST_TIMEOUT_S
            ),
            _CHECK_MISSION_ROWS.format(mission_id=mission_id),
        )
        return tuple(ack.event_ids)

    def repair_status_log(self, mission_id: str, request: StatusLogRepairRequest) -> StatusLogRepairAck:
        """Quarantine a torn tail of one of the Mission's ledgers (the route takes no idempotency key: a repair is idempotent)."""
        ack: StatusLogRepairAck = self._send(
            "the status-log repair",
            lambda api, _sent_at: api.work_packages.repair_status_log(mission_id, WRITE_PROTOCOL_MAJOR, request, _request_timeout=REQUEST_TIMEOUT_S),
        )
        return ack

    # -- one logical write --------------------------------------------------------------------------

    def _write(self, what: str, idempotency_key: str, call: Callable[[Any, str, str | None], T], check: str = _CHECK_WORK_PACKAGES) -> T:
        if not isinstance(idempotency_key, str) or not idempotency_key.strip():
            raise StatusWriteRefused(CoreWriteCode.KEY_MISSING, f"{what} was not sent: every write carries one Idempotency-Key per logical write")
        activation_id = self._activation()
        return self._send(what, lambda api, sent_at: call(api, sent_at, activation_id), check)

    def _send(self, what: str, call: Callable[[Any, str], T], check: str = _CHECK_WORK_PACKAGES) -> T:
        """Send *call* until it is acknowledged, a refusal no retry can change arrives, or the attempts run out."""
        import openkitty_events_mission_write_client as client

        last_transport: str | None = None
        sent = False
        token_reread = False
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                apis = self._apis()
                acknowledged = call(apis, self._sent_at())
                self._recorded(apis.endpoint)
                return acknowledged
            except client.ApiException as exc:
                problem = _problem(exc)
                # A refused token is answered by reading endpoint.json once; a second refusal is the outcome.
                retry_token = problem.code == _TOKEN_INVALID and not token_reread
                if attempt == MAX_ATTEMPTS or (problem.code == _TOKEN_INVALID and not retry_token) or not self._before_retry(problem):
                    raise _refusal(problem, what) from None
                token_reread = token_reread or retry_token
            except urllib3.exceptions.HTTPError as exc:
                # A lost response: the request may or may not have been recorded. The same key and rows
                # are safe to resend; the service recognises the retry before its continuity checks.
                last_transport = type(exc).__name__
                sent = sent or not isinstance(exc, urllib3.exceptions.ConnectTimeoutError | urllib3.exceptions.NewConnectionError)
        outcome = f"It may already be recorded: check with `{check}` before you try again." if sent else "No connection was made, so nothing was sent."
        raise StatusWriteRefused(
            CoreWriteCode.SERVICE_UNREACHABLE,
            f"{what} got no answer from the write service after {MAX_ATTEMPTS} attempts ({last_transport}). {outcome}",
            outcome_unknown=sent,
        )

    def _before_retry(self, problem: _Problem) -> bool:
        """Prepare a retry the contract allows for *problem*; ``False`` when it allows none."""
        if problem.code == _SERVICE_BUSY:
            delay = problem.retry_after if problem.retry_after is not None else _DEFAULT_RETRY_AFTER_S
            if delay > MAX_RETRY_AFTER_S:
                return False
            self._sleep(delay)
            return True
        if problem.code in _REREAD_ENDPOINT:
            self._api = None  # read endpoint.json again: another instance, or a new token
            return True
        return False

    def _apis(self) -> Any:
        if self._api is None:
            self._api = _Apis(self._endpoint_provider())
        return self._api


class _Apis:
    """The generated client's two API groups, bound to one endpoint (bearer token, no client-side retries)."""

    def __init__(self, endpoint: ServiceEndpoint) -> None:
        import openkitty_events_mission_write_client as client

        self.endpoint = endpoint
        # proxy="": the client would otherwise send this loopback request, token included, to the environment's HTTP proxy.
        configuration = client.Configuration(host=endpoint.base_url, access_token=endpoint.token, retries=False, proxy="")
        api_client = client.ApiClient(configuration)
        self.work_packages = client.WorkPackagesApi(api_client)
        self.missions = client.MissionsApi(api_client)
