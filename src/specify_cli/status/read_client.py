"""The read seam: the only caller of the Events read service's ledger routes (T029, Option C).

Core reads status only as the projections the read service serves (``contracts/mission-status``),
through the generated client ``openkitty_events_mission_status_client``, and only from here. It
re-folds nothing: it pages what is served and names what goes wrong.

* :meth:`EventsReadClient.mission_overview` -- ``MissionOverview`` with ``workPackages``;
* :meth:`EventsReadClient.mission_ids` -- the id of every Mission the service holds a ledger of;
* :meth:`EventsReadClient.work_package` -- one ``WorkPackageState``;
* :meth:`EventsReadClient.wp_history` -- every served work-package record in record order
  (``event_id``), one Mission or one work package, with the anomalies;
* :meth:`EventsReadClient.mission_history` -- the Mission-level rows, with the anomalies.

History pages through the **opaque** cursor the service issues: ``next`` is passed back as ``after``
unchanged until it is null; Core never builds a cursor from an ``event_id``. Every id is taken as
given. Records that share an ``event_id`` are served as one record (JCS-equal duplicates) or as none
(a conflicting identity, reported as an anomaly): this applies the contract's stated rule, it is no fold.

A refusal is never read as emptiness: a ``404`` is never an empty overview, zero work packages or an
empty history. Where the Mission has no ledger it is ``MISSION_LEDGER_NOT_FOUND`` on every accessor.
The two work-package routes (:meth:`EventsReadClient.work_package`, :meth:`EventsReadClient.wp_history`
with a ``wp_id``) answer the same ``404 not_found`` when the ledger exists but holds no line of that
work package; the seam tells the cases apart by the overview (``getMission`` answers 404 only when there
is no ledger) and raises ``STATUS_WP_NOT_RECORDED`` for the second: a refusal (:class:`StatusReadRefused`),
not a typed empty value, so a caller that asks for a work package's state always gets one or a named
refusal. ``409 ledger_unparseable`` is ``STATUS_LEDGER_UNPARSEABLE`` with the count of unparseable lines
the overview reports, or no count (unknown) when the refused read was the overview itself. Codes and
anomaly reasons are open enums: one Core does not know is carried by its own name.

One overview is read per Mission per seam instance (the seam lives for one CLI invocation);
:meth:`EventsReadClient.forget` drops it after a write.
"""

from __future__ import annotations

import enum
import functools
import json
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, TypeVar

import urllib3

from specify_cli.core.errors import StructuredError
from specify_cli.services.launch_protocol import ServiceEndpoint
from specify_cli.status.store import StoreError

if TYPE_CHECKING:
    from openkitty_events_mission_status_client import (
        FoldAnomaly,
        MissionHistoryItem,
        MissionOverview,
        WorkPackageHistoryItem,
        WorkPackageState,
    )

__all__ = ["Anomaly", "CoreReadCode", "EventsReadClient", "History", "StatusReadRefused", "anomaly_name"]

#: Per-request timeouts (connect, read).
REQUEST_TIMEOUT_S = (3.05, 30.0)
#: The page size history asks for (the contract's maximum is the service's to enforce).
HISTORY_PAGE_LIMIT = 500
#: The page size the Mission listing asks for (the contract's maximum).
MISSION_PAGE_SIZE = 200
#: The Core name of the one anomaly reason it interprets (FR-036): a transition that did not continue the state held.
DISCONTINUOUS = "STATUS_LOG_DISCONTINUOUS"

#: The ways on from ``MISSION_LEDGER_NOT_FOUND``, said wherever a read or write is refused for it.
NO_LEDGER_REMEDY = (
    "If an earlier Spec Kitty release made this Mission, finish it with Spec Kitty 3.2.7, or start it again with `spec-kitty agent mission create`. "
    "If this release made it, its history is not in this clone: publish the branch kitty/ledgers from where the Mission was made, "
    "run `git fetch` here, stop the services (`spec-kitty service stop --service write-service` and `--service read-service`) and retry. "
    "A clone with Mission history of its own first merges that branch in the folder .git/spec-kitty-ledgers. Or use the Events service it was made with."
)

T = TypeVar("T")
EndpointProvider = Callable[[], ServiceEndpoint]


class CoreReadCode(enum.StrEnum):
    """The named Core outcome of each read refusal (the contract's ``ReadRefusalCode``)."""

    #: ``not_found`` (404) where the Mission has no ledger (the overview answers 404 too).
    LEDGER_NOT_FOUND = "MISSION_LEDGER_NOT_FOUND"
    #: ``not_found`` (404) on a work-package route while the Mission's ledger exists: no line of that work package.
    WP_NOT_RECORDED = "STATUS_WP_NOT_RECORDED"
    #: ``ledger_unparseable`` (409): a ledger line needs repair by hand; the count comes with it.
    LEDGER_UNPARSEABLE = "STATUS_LEDGER_UNPARSEABLE"
    #: ``ledger_unreadable`` (500): the ledger exists and could not be read.
    LEDGER_UNREADABLE = "STATUS_LEDGER_UNREADABLE"
    #: ``mission_dir_unreadable`` (500): the Mission's folder in the storage cannot be searched.
    MISSION_DIR_UNREADABLE = "STATUS_MISSION_DIR_UNREADABLE"
    #: ``internal_error`` (500): a defect of the service.
    SERVICE_FAULT = "EVENTS_SERVICE_FAULT"
    #: A cursor or request the service refused (``invalid_history_cursor``, ``invalid_page_cursor``, ...): a Core defect.
    REQUEST_REFUSED = "EVENTS_REQUEST_REFUSED"
    #: ``token_invalid`` still answered after ``endpoint.json`` was read again.
    SERVICE_UNAVAILABLE = "EVENTS_SERVICE_UNAVAILABLE"
    #: The read service could not be reached.
    SERVICE_UNREACHABLE = "EVENTS_SERVICE_UNREACHABLE"
    #: A code Core does not know (open enum), carried as written.
    UNKNOWN_REFUSAL = "EVENTS_READ_REFUSAL_UNKNOWN"


_CODE: dict[str, CoreReadCode] = {
    "not_found": CoreReadCode.LEDGER_NOT_FOUND,
    "ledger_unparseable": CoreReadCode.LEDGER_UNPARSEABLE,
    "ledger_unreadable": CoreReadCode.LEDGER_UNREADABLE,
    "mission_dir_unreadable": CoreReadCode.MISSION_DIR_UNREADABLE,
    "internal_error": CoreReadCode.SERVICE_FAULT,
    "invalid_history_cursor": CoreReadCode.REQUEST_REFUSED,
    "invalid_page_cursor": CoreReadCode.REQUEST_REFUSED,
    "invalid_stream_cursor": CoreReadCode.REQUEST_REFUSED,
    "cursor_without_mission": CoreReadCode.REQUEST_REFUSED,
    "request_refused": CoreReadCode.REQUEST_REFUSED,
    "token_invalid": CoreReadCode.SERVICE_UNAVAILABLE,
}
#: The ``ledger`` value of an overview whose work-package ledger was read (``LedgerState``).
_LEDGER_READ = "read"
_TOKEN_INVALID = "token_invalid"  # noqa: S105 -- a refusal code name, not a credential


class _Route(enum.Enum):
    """Which kind of route a read used: it decides what a 404 or a 409 means."""

    OVERVIEW = "overview"
    WORK_PACKAGE = "work_package"
    MISSION = "mission"


class StatusReadRefused(StructuredError, StoreError):
    """A read the service refused, as one named Core outcome; ``unparseable_lines`` is set for ``STATUS_LEDGER_UNPARSEABLE``."""

    def __init__(
        self, code: CoreReadCode, message: str, *, events_code: str | None = None, status: int | None = None, unparseable_lines: int | None = None
    ) -> None:
        super().__init__(message)
        self.code = code
        self.error_code = code.value
        self.events_code = events_code
        self.status = status
        self.unparseable_lines = unparseable_lines

    def __str__(self) -> str:
        return f"{self.args[0]}\nError code: {self.error_code}."


@dataclass(frozen=True)
class Anomaly:
    """One anomaly the service reports, never refuses: its Core name, the raw reason and the fields it carries."""

    name: str
    reason: str
    event_id: str
    wp_id: str | None
    state_held: str | None
    path: str | None
    value: str | None


def anomaly_name(reason: str) -> str:
    """The Core name of an anomaly reason: ``STATUS_LOG_DISCONTINUOUS`` for ``discontinuous``, every other reason by its own name."""
    return DISCONTINUOUS if reason == "discontinuous" else reason


def _anomaly(raw: FoldAnomaly) -> Anomaly:
    reason = raw.reason.value if isinstance(raw.reason, enum.Enum) else str(raw.reason)
    return Anomaly(anomaly_name(reason), reason, raw.event_id, raw.wp_id, raw.state_held, raw.path, raw.value)


@dataclass(frozen=True)
class History:
    """Every served record of a history, in record order, with every anomaly the pages reported."""

    rows: tuple[Any, ...]
    anomalies: tuple[Anomaly, ...]


@dataclass(frozen=True)
class _Problem:
    status: int
    code: str | None
    detail: str | None


def _problem(exc: Any) -> _Problem:
    body: Any = None
    try:
        body = json.loads(exc.body) if isinstance(exc.body, str | bytes) and exc.body else None
    except ValueError:
        body = None
    fields = body if isinstance(body, dict) else {}
    code, detail = fields.get("code"), fields.get("detail")
    return _Problem(int(exc.status or 0), code if isinstance(code, str) else None, detail if isinstance(detail, str) else None)


def _call_page(page: Callable[[Any, str | None], Any], after: str | None, api: Any) -> Any:
    """One page of a history, from the cursor *after* (``None``: the first page)."""
    return page(api, after)


def _list_page(api: Any, cursor: str | None) -> Any:
    """One page of the Mission listing, from *cursor* (``None``: the first page)."""
    return api.list_missions(page_size=MISSION_PAGE_SIZE, page_cursor=cursor, _request_timeout=REQUEST_TIMEOUT_S)


def require_read_ledger(overview: MissionOverview, mission_id: str) -> None:
    """Refuse an overview whose work-package ledger the service could not read.

    The service answers for a damaged or unreadable ledger with 200, names the state in ``ledger`` and
    leaves the work packages out. Read as it stands, that is a Mission with no work packages.
    """
    state = str(getattr(overview.ledger, "value", overview.ledger))
    if state == _LEDGER_READ:
        return
    what = f"the status of Mission {mission_id}"
    if state != "unparseable":
        raise StatusReadRefused(CoreReadCode.LEDGER_UNREADABLE, f"{what} could not be read: the service reports its ledger as {state!r}")
    count = overview.unparseable_lines
    raise StatusReadRefused(
        CoreReadCode.LEDGER_UNPARSEABLE,
        f"{what} could not be read: its ledger (kitty-events/{mission_id}/status.events.jsonl) holds {count or 'some'} unparseable line(s); "
        "repair them by hand (a merge can leave its conflict markers there)",
        unparseable_lines=count,
    )


class EventsReadClient:
    """The read seam, bound to the read service an endpoint provider names.

    *endpoint* is called for the endpoint to use, and once more after ``token_invalid``; the default
    for the CLI is ``lambda: specify_cli.services.launcher.read_endpoint_for(repo_root)``.
    """

    def __init__(self, endpoint: EndpointProvider) -> None:
        self._endpoint_provider = endpoint
        self._api: Any = None
        self._overviews: dict[str, MissionOverview] = {}

    # -- accessors ----------------------------------------------------------------------------------

    def mission_overview(self, mission_id: str) -> MissionOverview:
        """The Mission's overview with each work package's state (read once per seam instance)."""
        if mission_id not in self._overviews:
            self._overviews[mission_id] = self._read(
                mission_id,
                f"the overview of Mission {mission_id}",
                lambda api: api.get_mission(mission_id, _request_timeout=REQUEST_TIMEOUT_S),
                route=_Route.OVERVIEW,
            )
        return self._overviews[mission_id]

    def mission_ids(self) -> tuple[str, ...]:
        """The id of every Mission whose ledgers the service holds, paged to the end."""
        ids: list[str] = []
        cursor: str | None = None
        while True:
            served = self._read("", "the list of Missions", functools.partial(_call_page, _list_page, cursor))
            ids.extend(overview.mission_id for overview in served.items)
            if not served.page_info.has_next_page:
                return tuple(ids)
            cursor = served.page_info.next_page_cursor

    def forget(self, mission_id: str) -> None:
        """Drop the cached overview of *mission_id* (after a write to it)."""
        self._overviews.pop(mission_id, None)

    def work_package(self, mission_id: str, wp_id: str) -> WorkPackageState:
        """One work package's state; ``STATUS_WP_NOT_RECORDED`` when the Mission's ledger holds no line of it."""
        state: WorkPackageState = self._read(
            mission_id,
            f"work package {wp_id} of Mission {mission_id}",
            lambda api: api.get_work_package(mission_id, wp_id, _request_timeout=REQUEST_TIMEOUT_S),
            route=_Route.WORK_PACKAGE,
            wp_id=wp_id,
        )
        return state

    def wp_history(self, mission_id: str, wp_id: str | None = None) -> History:
        """Every served work-package record of the Mission (or of *wp_id*), in record order, paged to the end.

        With *wp_id*, a ledger that holds no line of it is ``STATUS_WP_NOT_RECORDED``, never an empty history.
        """
        what = f"the work-package history of Mission {mission_id}" + (f" ({wp_id})" if wp_id else "")

        def page(api: Any, after: str | None) -> Any:
            if wp_id is None:
                return api.get_work_packages_history(mission_id, after=after, limit=HISTORY_PAGE_LIMIT, _request_timeout=REQUEST_TIMEOUT_S)
            return api.get_work_package_history(mission_id, wp_id, after=after, limit=HISTORY_PAGE_LIMIT, _request_timeout=REQUEST_TIMEOUT_S)

        return self._history(mission_id, what, page, route=_Route.WORK_PACKAGE if wp_id else _Route.MISSION, wp_id=wp_id)

    def mission_history(self, mission_id: str, event_types: Sequence[str] = (), order: str = "asc", limit: int | None = None) -> History:
        """The Mission-level rows, optionally filtered by event type; *limit* bounds the rows returned (``None``: every row)."""
        what = f"the Mission-level history of Mission {mission_id}"

        def page(api: Any, after: str | None) -> Any:
            return api.get_mission_history(
                mission_id, event_type=list(event_types) or None, order=order, after=after, limit=HISTORY_PAGE_LIMIT, _request_timeout=REQUEST_TIMEOUT_S
            )

        history = self._history(mission_id, what, page)
        return history if limit is None else History(history.rows[:limit], history.anomalies)

    # -- paging and refusals ------------------------------------------------------------------------

    def _history(self, mission_id: str, what: str, page: Callable[[Any, str | None], Any], *, route: _Route = _Route.MISSION, wp_id: str | None = None) -> History:
        rows: list[WorkPackageHistoryItem | MissionHistoryItem] = []
        anomalies: list[Anomaly] = []
        for served in self._pages(mission_id, what, page, route=route, wp_id=wp_id):
            rows.extend(served.rows)
            anomalies.extend(_anomaly(raw) for raw in served.anomalies)
        return History(tuple(rows), tuple(anomalies))

    def _pages(self, mission_id: str, what: str, page: Callable[[Any, str | None], Any], *, route: _Route, wp_id: str | None) -> Iterator[Any]:
        after: str | None = None
        while True:
            served = self._read(mission_id, what, functools.partial(_call_page, page, after), route=route, wp_id=wp_id)
            yield served
            after = served.next
            if after is None:
                return

    def _read(self, mission_id: str, what: str, call: Callable[[Any], T], *, route: _Route = _Route.MISSION, wp_id: str | None = None) -> T:
        import openkitty_events_mission_status_client as client

        for attempt in (1, 2):
            try:
                return call(self._missions())
            except client.ApiException as exc:
                problem = _problem(exc)
                if problem.code == _TOKEN_INVALID and attempt == 1:
                    self._api = None  # read endpoint.json again
                    continue
                raise self._refusal(mission_id, what, problem, route=route, wp_id=wp_id) from None
            except urllib3.exceptions.HTTPError as exc:
                raise StatusReadRefused(
                    CoreReadCode.SERVICE_UNREACHABLE, f"{what} could not be read: the read service did not answer ({type(exc).__name__})"
                ) from None
        raise AssertionError("unreachable: the second attempt returns or raises")  # pragma: no cover

    def _refusal(self, mission_id: str, what: str, problem: _Problem, *, route: _Route, wp_id: str | None) -> StatusReadRefused:
        code = _CODE.get(problem.code or "", CoreReadCode.UNKNOWN_REFUSAL)
        message = f"{what} was refused with {problem.code!r} (HTTP {problem.status})"
        if code is CoreReadCode.LEDGER_NOT_FOUND and route is _Route.WORK_PACKAGE and self._ledger_exists(mission_id):
            code = CoreReadCode.WP_NOT_RECORDED
            message = f"{what}: the Mission's ledger holds no line of work package {wp_id}"
        elif code is CoreReadCode.LEDGER_NOT_FOUND:
            return StatusReadRefused(
                code,
                f"Mission {mission_id} has no ledger in the Events services, so it has no status to read. {NO_LEDGER_REMEDY}",
                events_code=problem.code,
                status=problem.status,
            )
        if problem.detail:
            message = f"{message}: {problem.detail}"
        # The count comes from the overview; when the overview itself was refused, it is unknown (never a second read).
        count = self._unparseable_lines(mission_id) if code is CoreReadCode.LEDGER_UNPARSEABLE and route is not _Route.OVERVIEW else None
        if count is not None:
            message = f"{message} ({count} unparseable line(s); repair them by hand)"
        return StatusReadRefused(code, message, events_code=problem.code, status=problem.status, unparseable_lines=count)

    def _ledger_exists(self, mission_id: str) -> bool:
        """Whether the Mission has a ledger: the overview answers 404 only when it has none.

        Any other refusal of the overview is raised as itself: the seam cannot tell the two 404s apart then.
        """
        try:
            self.mission_overview(mission_id)
        except StatusReadRefused as refusal:
            if refusal.code is CoreReadCode.LEDGER_NOT_FOUND:
                return False
            raise
        return True

    def _unparseable_lines(self, mission_id: str) -> int | None:
        """How many unparseable lines the Mission's ledgers hold, as the overview reports them (the 409 body names none)."""
        try:
            overview = self.mission_overview(mission_id)
        except StatusReadRefused:
            return None
        counts = [count for count in (overview.unparseable_lines, overview.mission_ledger_unparseable_lines) if count is not None]
        return sum(counts) if counts else None

    def _missions(self) -> Any:
        if self._api is None:
            import openkitty_events_mission_status_client as client

            endpoint = self._endpoint_provider()
            # proxy="": the client would otherwise send this loopback request, token included, to the environment's HTTP proxy.
            configuration = client.Configuration(host=endpoint.base_url, access_token=endpoint.token, retries=False, proxy="")
            self._api = client.MissionsApi(client.ApiClient(configuration))
        return self._api
