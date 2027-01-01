"""Core as a consumer of the undertaking custody service (#8841).

The custody service (``execution-service/``, contract ``undertaking-custody``) answers which undertakings
(today: Missions, by ``mission_id``) the refs of a repository hold, which refs hold each, and what an
artefact says as a ref holds it. This module is Core's whole view of that contract:

* :func:`connect` finds a service for a repository and checks it before anything is asked of it;
* :class:`CustodyClient` reads through the contract, and records a revision through it: it starts at the
  API root and follows the ``_links`` of each answer, never building a path from parts;
* :class:`CustodyError` is the one error, carrying a stable code: the problem ``code`` the service
  answered, or one of the codes of this module.

**How a service is reached**, in this order:

1. *Addressed*: ``SPEC_KITTY_CUSTODY_URL`` and ``SPEC_KITTY_CUSTODY_TOKEN_FILE``, as for the Events
   services (:mod:`specify_cli.services.addressed`): a loopback root and a file holding the bearer token.
2. *Running for this repository*: the endpoint file of the state directory the launch contract names,
   ``<git common dir>/spec-kitty-custody-service/endpoint.json``
   (``execution-service/contracts/undertaking-custody/LAUNCH.md``), whoever started it.
3. *Started now*: the launcher (:mod:`specify_cli.services.launcher`) starts the pinned build and leaves
   it running, so the next command reuses it; it stops itself after its idle time.

Any of them is used only when its handshake names this repository (``repositoryId`` is the digest of the
repository's main working tree, so a service of another repository is never read as this one's), speaks
a launch protocol major Core speaks, and its health is ``ready``. When none can be had (no pinned build,
no Java 25 runtime for the jar, a start that failed) the outcome is :attr:`CustodyError.UNAVAILABLE` with
the reason and a remedy. There is no fallback: Core never reads the refs itself instead (LAUNCH.md,
"Readiness"). Nothing is looked up or started until a caller asks, so a command that needs no custody
needs neither the service nor Java.

**Writes are opt-in.** A service Core starts can write only when ``SPEC_KITTY_CUSTODY_WRITES`` is ``1``
(:func:`writes_enabled`), and then only to branches Core's own protection policy does not protect
(:func:`write_options`). A service that is already running keeps the posture it was started with.

The transport is the loopback sender of :mod:`specify_cli.services.client`; requests carry the bearer
token, and only a revision to record carries a body. The token is never logged, printed or put in a message. Answers are read as a
consumer reads them: unknown members and link relations are ignored, and a relation may be absent.
"""

from __future__ import annotations

import json
import os
import re
import urllib.parse
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from specify_cli.core.errors import StructuredError
from specify_cli.services.addressed import AddressedServiceRefused, addressed_endpoint
from specify_cli.services.client import ServiceClient, ServiceUnreachable, exchange
from specify_cli.services.launch_protocol import (
    API_PREFIX,
    CUSTODY_SERVICE,
    EndpointFileError,
    LaunchShapeError,
    ServiceEndpoint,
    negotiate_protocol_version,
    repository_id,
)

if TYPE_CHECKING:
    from specify_cli.services.launcher import ServiceLauncher
    from specify_cli.services.policies import ServiceLayout

__all__ = [
    "CUSTODY_ADDRESS_ENV",
    "CUSTODY_SERVICE",
    "STOP_COMMAND",
    "WRITES_ENV",
    "Artefact",
    "CustodyClient",
    "CustodyError",
    "DocumentChange",
    "Holder",
    "RevisionAuthor",
    "RevisionDraft",
    "RevisionReceipt",
    "UndertakingDetail",
    "UndertakingListing",
    "UndertakingSummary",
    "connect",
    "write_options",
    "writes_enabled",
]

#: The URL and token-file variables of an addressed custody service.
CUSTODY_ADDRESS_ENV = ("SPEC_KITTY_CUSTODY_URL", "SPEC_KITTY_CUSTODY_TOKEN_FILE")

#: The opt-in to record through the service; honoured only as exactly ``"1"``.
WRITES_ENV = "SPEC_KITTY_CUSTODY_WRITES"

#: One read may scan every ref of a large repository; bounded like Core's Charter reads.
DEFAULT_TIMEOUT_S = 30.0
#: The contract serves artefacts up to 2 MiB; a JSON answer of a large repository stays far below this.
_MAX_BODY_BYTES = 4 * 1024 * 1024
#: A page holds at least one undertaking, so this bounds a listing no repository reaches.
_MAX_PAGES = 100_000
_GET = "GET"
_POST = "POST"
# The contract's Link.href: an absolute path under the server prefix. Anything else could name another
# host, and the token goes along. No whitespace or control character (a request line must not be split).
_HREF = re.compile(rf"{re.escape(API_PREFIX)}(?:[/?][!-~]*)?")
_LINKS = "_links"
_META_ARTEFACT = "meta.json"
#: The problem codes that are about the one record asked for, not about the service.
_RECORD_PROBLEM_CODES = frozenset(
    {
        "artefact_not_text",
        "artefact_too_large",
        "content_inaccessible",
        "artefact_not_found",
        "undertaking_not_found",
        "ref_not_found",
        "revision_unavailable",
    }
)
_BY_HANDLE = "undertakings-by-handle"
_HANDLE_VARIABLE = "{?handle}"
_RECORD_REVISION = "record-revision"
STOP_COMMAND = "spec-kitty service stop --service custody-service"


class CustodyError(StructuredError):
    """The custody service could not be used, or did not answer a read.

    ``error_code`` is stable: the problem ``code`` the service answered (``token_invalid``,
    ``undertaking_source_ambiguous``, ``service_draining``, ...), :attr:`UNAVAILABLE` when no verified
    service answers, :attr:`MALFORMED` when an answer is outside the contract, or :attr:`NOT_SERVED`
    when the service's answers link to no record to read. ``status`` is the HTTP
    status of a problem; ``remedy`` says what to do, when the cause has an answer. ``sent`` is true
    when a revision was sent and no answer a caller can rely on came back: it may have been recorded.
    No message carries the token.
    """

    #: No verified service: none could be reached or started, it is another repository's, or it does not answer.
    UNAVAILABLE = "CUSTODY_SERVICE_UNAVAILABLE"
    #: The service answered outside its contract.
    MALFORMED = "CUSTODY_ANSWER_MALFORMED"
    #: The answers are in the contract, and link to no record of this undertaking at this holder.
    NOT_SERVED = "CUSTODY_RECORD_NOT_SERVED"
    #: The service that answers does not accept a revision on that branch (started read-only, or the branch is protected there).
    NOT_WRITABLE = "CUSTODY_NOT_WRITABLE"

    def __init__(self, code: str, message: str, *, status: int | None = None, remedy: str | None = None, sent: bool = False) -> None:
        super().__init__(message)
        self.error_code = code
        self.status = status
        self.remedy = remedy
        self.sent = sent

    @property
    def concerns_record(self) -> bool:
        """Whether only the record asked for could not be read; ``False`` when the service itself failed."""
        return self.error_code == self.NOT_SERVED or self.error_code in _RECORD_PROBLEM_CODES


@dataclass(frozen=True)
class Holder:
    """A branch whose tip holds the undertaking. ``artefacts`` is absent when the branch holds the identity twice."""

    ref: str
    artefacts: str | None


@dataclass(frozen=True)
class UndertakingSummary:
    """One undertaking of the list: its identity, its handle, and the link to its detail."""

    undertaking_id: str
    handle: str
    detail: str


@dataclass(frozen=True)
class UndertakingDetail:
    """One undertaking with every branch that holds it (also when the service cannot choose between them)."""

    undertaking_id: str
    handle: str
    holders: tuple[Holder, ...]


@dataclass(frozen=True)
class UndertakingListing:
    """Every undertaking the refs hold, and the refs the service could not read in full.

    An undertaking only an incomplete ref holds is missing from ``items``.
    """

    items: tuple[UndertakingSummary, ...]
    incomplete_refs: tuple[str, ...]


@dataclass(frozen=True)
class Artefact:
    """One authored artefact as a source holds it. ``content`` is absent when the service does not serve it."""

    artefact_id: str
    content: str | None


@dataclass(frozen=True)
class RevisionAuthor:
    """Who a revision is recorded for; the service verifies no identity."""

    name: str
    email: str


@dataclass(frozen=True)
class DocumentChange:
    """One artefact's whole new text."""

    artefact_id: str
    content: str


@dataclass(frozen=True)
class RevisionDraft:
    """A revision to record: the branch, its tip as the caller read it, and the whole new texts."""

    ref: str
    expected_revision: str
    message: str
    author: RevisionAuthor
    changes: tuple[DocumentChange, ...]

    def to_wire(self) -> dict[str, Any]:
        return {
            "ref": self.ref,
            "expectedRevision": self.expected_revision,
            "message": self.message,
            "author": {"name": self.author.name, "email": self.author.email},
            "changes": [{"artefact": change.artefact_id, "content": change.content} for change in self.changes],
        }


@dataclass(frozen=True)
class RevisionReceipt:
    """A recorded revision, and ``(artefact, outcome)`` for every checkout that holds the branch."""

    revision: str
    outcomes: tuple[tuple[str, str], ...]


def _malformed(what: str, why: str) -> CustodyError:
    return CustodyError(CustodyError.MALFORMED, f"{what} answered outside the custody contract: {why}")


def _member(document: Mapping[str, Any], name: str, kind: type, what: str) -> Any:
    value = document.get(name)
    if not isinstance(value, kind):
        raise _malformed(what, f"member {name!r} is missing or not of the contract's type")
    return value


def _link(document: Mapping[str, Any], relation: str) -> str | None:
    """The href of *relation*, or ``None`` when the resource does not carry it (a templated link is not followed)."""
    links = document.get(_LINKS)
    link = links.get(relation) if isinstance(links, Mapping) else None
    if not isinstance(link, Mapping) or link.get("templated") is True:
        return None
    href = link.get("href")
    return href if isinstance(href, str) else None


def _required_link(document: Mapping[str, Any], relation: str, what: str) -> str:
    href = _link(document, relation)
    if href is None:
        raise _malformed(what, f"it carries no {relation!r} link")
    return href


def _summary(wire: Any, what: str) -> UndertakingSummary:
    if not isinstance(wire, Mapping):
        raise _malformed(what, "an item is not a JSON object")
    return UndertakingSummary(
        undertaking_id=_member(wire, "undertakingId", str, what),
        handle=_member(wire, "handle", str, what),
        detail=_required_link(wire, "self", what),
    )


def _holder(wire: Any, what: str) -> Holder:
    if not isinstance(wire, Mapping):
        raise _malformed(what, "a holder is not a JSON object")
    return Holder(
        ref=_member(wire, "ref", str, what),
        artefacts=_link(wire, "artefacts"),
    )


def _json(body: bytes, what: str) -> Mapping[str, Any]:
    try:
        document: Any = json.loads(body.decode("utf-8"))
    except (ValueError, RecursionError):
        document = None
    if not isinstance(document, Mapping):
        raise _malformed(what, "the body is not a JSON object")
    return document


def _problem(status: int, body: bytes, what: str) -> CustodyError:
    """The error of a non-2xx answer: the problem's own code."""
    try:
        problem = _json(body, what)
    except CustodyError:
        problem = {}
    code = problem.get("code")
    if not isinstance(code, str) or not code:
        return CustodyError(CustodyError.MALFORMED, f"{what} answered {status} without a problem the custody contract defines", status=status)
    detail = problem.get("detail")
    said = f": {detail}" if isinstance(detail, str) and detail else ""
    return CustodyError(code, f"{what} answered {status} {code}{said}", status=status)


class CustodyClient:
    """One verified custody service, asked by following the links of its answers."""

    def __init__(self, endpoint: ServiceEndpoint, *, timeout: float = DEFAULT_TIMEOUT_S, addressed: bool = False) -> None:
        self._endpoint = endpoint
        self._addressed = addressed
        self._timeout = timeout

    def _get(self, href: str) -> bytes:
        return self._send(_GET, href, {"Accept": "application/json, */*"})

    def _send(self, method: str, href: str, headers: Mapping[str, str], body: bytes | None = None) -> bytes:
        what = f"{method} {href.split('?', 1)[0]}"
        if not _HREF.fullmatch(href):
            raise CustodyError(CustodyError.MALFORMED, "the custody service gave a link that is not a path under its API root; it was not followed")
        try:
            status, answer = exchange(self._endpoint, method, href, headers, timeout=self._timeout, max_body_bytes=_MAX_BODY_BYTES, body=body)
        except ServiceUnreachable as exc:
            raise CustodyError(CustodyError.UNAVAILABLE, f"the custody service did not answer: {exc}") from None
        if len(answer) > _MAX_BODY_BYTES:
            raise _malformed(what, "the body is larger than Core reads")
        if not 200 <= status < 300:
            raise _problem(status, answer, what)
        return answer

    def _document(self, href: str) -> Mapping[str, Any]:
        return _json(self._get(href), f"{_GET} {href.split('?', 1)[0]}")

    def undertakings(self) -> UndertakingListing:
        """Every undertaking the repository's refs hold: the root's ``undertakings`` link, then each ``next``."""
        href: str | None = _required_link(self._document(API_PREFIX), "undertakings", f"{_GET} {API_PREFIX}")
        items: list[UndertakingSummary] = []
        incomplete: dict[str, None] = {}
        followed: set[str] = set()
        while href is not None:
            if href in followed or len(followed) >= _MAX_PAGES:
                raise _malformed("the undertakings list", "its pages do not end")
            followed.add(href)
            what = "the undertakings list"
            page = self._document(href)
            for wire in _member(page, "items", list, what):
                items.append(_summary(wire, what))
            for ref in _member(page, "incompleteRefs", list, what):
                if not isinstance(ref, str):
                    raise _malformed(what, "an incomplete ref is not a string")
                incomplete[ref] = None
            href = _link(page, "next")
        return UndertakingListing(items=tuple(items), incomplete_refs=tuple(incomplete))

    def undertaking(self, summary: UndertakingSummary) -> UndertakingDetail:
        """The undertaking with its holders: the summary's ``self`` link."""
        what = "an undertaking"
        wire = self._document(summary.detail)
        return UndertakingDetail(
            undertaking_id=_member(wire, "undertakingId", str, what),
            handle=_member(wire, "handle", str, what),
            holders=tuple(_holder(holder, what) for holder in _member(wire, "holders", list, what)),
        )

    def artefacts(self, holder: Holder) -> tuple[Artefact, ...]:
        """The undertaking's artefacts as *holder* holds them: its ``artefacts`` link."""
        what = "an artefact listing"
        if holder.artefacts is None:
            raise CustodyError(CustodyError.NOT_SERVED, f"{holder.ref} links to no artefacts: it holds the undertaking in more than one directory")
        listed: list[Artefact] = []
        for wire in _member(self._document(holder.artefacts), "artefacts", list, what):
            if not isinstance(wire, Mapping):
                raise _malformed(what, "an artefact is not a JSON object")
            listed.append(
                Artefact(
                    artefact_id=_member(wire, "artefactId", str, what),
                    content=_link(wire, "content"),
                )
            )
        return tuple(listed)

    def content(self, artefact: Artefact) -> bytes:
        """The bytes of *artefact* at the source its listing was read at: its ``content`` link."""
        if artefact.content is None:
            raise CustodyError(CustodyError.NOT_SERVED, f"{artefact.artefact_id} links to no content: the service does not serve it")
        return self._get(artefact.content)

    def record(self, holder: Holder) -> bytes:
        """The undertaking's own record (a Mission's ``meta.json``) as *holder* holds it."""
        for artefact in self.artefacts(holder):
            if artefact.artefact_id == _META_ARTEFACT:
                return self.content(artefact)
        raise CustodyError(CustodyError.NOT_SERVED, f"{holder.ref} lists no {_META_ARTEFACT} for the undertaking it holds")

    # -- recording a revision --------------------------------------------------

    def record_revision(self, undertaking_id: str, draft: RevisionDraft) -> RevisionReceipt:
        """Record *draft* for the undertaking, at the ``record-revision`` address its listing on that branch gives.

        The service refuses a branch that is no longer at ``draft.expected_revision`` and never retries.
        """
        root = self._document(API_PREFIX)
        href = self._record_address(root, undertaking_id, draft.ref)
        body = json.dumps(draft.to_wire(), ensure_ascii=False).encode("utf-8")
        what = "a recorded revision"
        try:
            answer = self._send(_POST, href, {"Accept": "application/json", "Content-Type": "application/json"}, body)
            receipt = _json(answer, what)
            outcomes = [
                (_member(entry, "artefactId", str, what), _member(entry, "outcome", str, what))
                for place in _member(receipt, "workingPlaces", list, what)
                for entry in _member(place, "artefacts", list, what)
            ]
            return RevisionReceipt(revision=_member(receipt, "revision", str, what), outcomes=tuple(outcomes))
        except CustodyError as exc:
            # A problem the service answered means nothing was written, except a failure of its own (500).
            # 503 is an answer too: it is draining and accepted nothing.
            answered = exc.status is not None and (exc.status < 500 or exc.status == 503) and exc.error_code != CustodyError.MALFORMED
            if answered:
                raise
            raise CustodyError(exc.error_code, str(exc.args[0]), status=exc.status, sent=True) from None

    def _by_identity(self, root: Mapping[str, Any], undertaking_id: str) -> UndertakingSummary:
        links = root.get(_LINKS)
        link = links.get(_BY_HANDLE) if isinstance(links, Mapping) else None
        template = link.get("href") if isinstance(link, Mapping) else None
        if not isinstance(template, str) or not template.endswith(_HANDLE_VARIABLE):
            raise _malformed("the API root", f"it carries no {_BY_HANDLE!r} link this client can fill in")
        what = "the undertakings of a handle"
        page = self._document(f"{template.removesuffix(_HANDLE_VARIABLE)}?handle={urllib.parse.quote(undertaking_id, safe='')}")
        for wire in _member(page, "items", list, what):
            summary = _summary(wire, what)
            if summary.undertaking_id == undertaking_id:
                return summary
        raise CustodyError("undertaking_not_found", f"no branch of this repository holds the Mission {undertaking_id}")

    def _restart_remedy(self, own_service: str) -> str:
        """How a service gets other options: Core stops and starts its own; an addressed one is its owner's."""
        if not self._addressed:
            return own_service
        url, token = CUSTODY_ADDRESS_ENV
        return f"restart the service {url} names with the options it needs (`--writes`), or unset {url} and {token} to use this repository's own service"

    def _record_address(self, root: Mapping[str, Any], undertaking_id: str, ref: str) -> str:
        """The ``record-revision`` link of the undertaking as *ref* holds it, or why there is none."""
        capabilities = root.get("capabilities")
        if not isinstance(capabilities, Mapping) or capabilities.get("writes") is not True:
            raise CustodyError(
                CustodyError.NOT_WRITABLE,
                "the custody service was started without writing",
                remedy=self._restart_remedy(f"stop it with `{STOP_COMMAND}` and run this command again with {WRITES_ENV}=1, so it is started with writing"),
            )
        holder = next((holder for holder in self.undertaking(self._by_identity(root, undertaking_id)).holders if holder.ref == ref), None)
        if holder is None:
            raise CustodyError("undertaking_not_found", f"{ref} does not hold the Mission {undertaking_id}")
        if holder.artefacts is None:
            raise CustodyError(CustodyError.NOT_WRITABLE, f"{ref} holds the Mission in more than one directory")
        href = _link(self._document(holder.artefacts), _RECORD_REVISION)
        if href is None:
            raise CustodyError(
                CustodyError.NOT_WRITABLE,
                f"the running custody service protects {ref}",
                remedy=self._restart_remedy(f"if {ref} is no longer protected for Spec Kitty, stop the service with `{STOP_COMMAND}` and run this command again"),
            )
        return href


def _unavailable(why: str, *, remedy: str | None = None) -> CustodyError:
    return CustodyError(CustodyError.UNAVAILABLE, why, remedy=remedy)


def writes_enabled(env: Mapping[str, str] | None = None) -> bool:
    """Whether the operator asked Core to record documents through the service (:data:`WRITES_ENV`)."""
    return (os.environ if env is None else env).get(WRITES_ENV) == "1"


def write_options(root: Path) -> tuple[str, ...]:
    """The options a service that may write is started with: Core's protected branches, and nothing protected beside them.

    LAUNCH.md, "Start": with ``--write-default-branch`` the launcher names every protected branch itself.
    Without it the service refuses every write in a repository whose default branch no remote names. A
    configured name that is no branch name can protect no branch and is left out (the service refuses it).
    """
    from kernel.git import GitCommandError, run_git
    from specify_cli.git.protection_policy import ProtectionConfigError, ProtectionPolicy

    options = ["--writes", "--write-default-branch"]
    try:
        for branch in sorted(ProtectionPolicy.resolve(root).protected_branches):
            ref = f"refs/heads/{branch}"
            if run_git(root, "check-ref-format", ref, check=False).returncode == 0:
                options += ["--protected-ref", ref]
    except (ProtectionConfigError, GitCommandError) as exc:
        raise _unavailable(f"no custody service that may write is started while this repository's protected branches cannot be read: {exc}") from exc
    return tuple(options)


def _launched_endpoint(repo_root: Path, layout: ServiceLayout, env: Mapping[str, str] | None, launcher: ServiceLauncher | None) -> ServiceEndpoint:
    """The verified endpoint of this repository's service, started when none runs, or the named reason there is none."""
    from specify_cli.services.errors import ServiceRefusal
    from specify_cli.services.launcher import ServiceLauncher

    try:
        chosen = launcher or ServiceLauncher(serve_options=(lambda: write_options(layout.root)) if writes_enabled(env) else None)
        return chosen.ensure(CUSTODY_SERVICE.service, repo_root)
    except ServiceRefusal as refusal:
        raise _unavailable(f"no custody service could be used or started for this repository: {refusal.message} ({refusal.code})", remedy=refusal.remedy) from None
    except EndpointFileError as exc:
        directory = layout.git_common_dir / CUSTODY_SERVICE.state_directory
        remedy = f"make {directory} and the files in it readable by you only, or end the service that wrote them and remove that folder (it holds no history)"
        raise _unavailable(f"the endpoint file of this repository's custody service cannot be used: {exc} ({exc.error_code})", remedy=remedy) from None


def _verify_addressed(endpoint: ServiceEndpoint, root: Path) -> None:
    """Handshake and health of an addressed service: this repository's service, a protocol major Core speaks, and ready."""
    launch = ServiceClient(endpoint, CUSTODY_SERVICE)
    try:
        handshake = launch.handshake()
        negotiate_protocol_version(handshake.protocol_versions, CUSTODY_SERVICE.protocol_versions)
        health = launch.health()
    except (ServiceUnreachable, LaunchShapeError) as exc:
        raise _unavailable(f"the custody service cannot be used: {exc}") from None
    if handshake.repository_id != repository_id(root):
        raise _unavailable("the custody service that answers serves another repository, not this one")
    if health.status != "ready" or health.instance_id != handshake.instance_id:
        raise _unavailable(f"the custody service is not ready (health: {health.status})")


def connect(repo_root: Path, env: Mapping[str, str] | None = None, *, launcher: ServiceLauncher | None = None) -> CustodyClient:
    """A client of the verified custody service of the repository holding *repo_root*, started when none runs.

    An addressed service is used as it is and never launched. Raises :class:`CustodyError` with
    :attr:`CustodyError.UNAVAILABLE`, the reason and, where there is one, the remedy.
    """
    from kernel.git import GitCommandError
    from kernel.git_topology import GitTopologyError
    from specify_cli.services.launcher import service_layout

    try:
        layout = service_layout(repo_root)
    except (GitTopologyError, GitCommandError, OSError) as exc:
        raise _unavailable(f"the repository of {repo_root} could not be read ({type(exc).__name__})") from None
    try:
        addressed = addressed_endpoint(CUSTODY_SERVICE, os.environ if env is None else env, variables=CUSTODY_ADDRESS_ENV)
    except AddressedServiceRefused as exc:
        raise _unavailable(f"the addressed custody service cannot be used: {exc.args[0]}") from None
    if addressed is None:
        return CustodyClient(_launched_endpoint(repo_root, layout, env, launcher))
    _verify_addressed(addressed, layout.root)
    return CustodyClient(addressed, addressed=True)
