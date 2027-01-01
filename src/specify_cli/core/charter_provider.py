"""Asking an established Charter: the one place Core talks to the governance provider.

Core consumes the client Charter generates and publishes for its contract
(``openkitty-charter-client``); it generates nothing itself. The client is
imported lazily, so a Core without it reports the provider as unavailable
(``CHARTER_CLIENT_MISSING``) and is otherwise unchanged.

Every read here is bounded: an explicit timeout per request and no transport
retries, so an unreachable provider becomes a named unavailability quickly
instead of a hang.

Core reads whatever service answers, released or not: no version is compared. What
decides is the answer. One the client cannot read, or one that says it is not
complete, is a contract mismatch (:func:`_reading_client`), and a
definition that carries a member Core does not record is refused by that member's
name (:data:`_MISSION_TYPE_MEMBERS`), because the client drops such a member without
an error and the Mission would then run on something else than Charter served. The
versions of both sides are named in those messages, for diagnosis only.

The provider's answers are mapped to Core's three situations without
interpretation: guidance it gives is delivered complete, with its provenance; an
explicit refusal or an authoritative "not in force" is a refusal; only the
absence of an answer is unavailability.

Core writes nothing to Charter here: establishment is Charter's (or a preset's),
not Core's.
"""

from __future__ import annotations

import base64
import ipaddress
import json
import os
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import yaml

from runtime.next._internal_runtime.schema import DEFAULT_EVENT
from runtime.next.lifecycle_definition import GUARD_SUFFIX, GUARDS_DIRNAME, LIFECYCLE_SUFFIX, LIFECYCLES_DIRNAME
from runtime.next.mission_definition import ASSET_SIDECAR_SUFFIX, ASSETS_DIRNAME, DEFINITION_SUFFIX, asset_reference
from runtime.next.transition_actions import action_problem
from specify_cli.core.governance_provider import (
    Answered,
    AuthoritySourceAnswered,
    Established,
    Guidance,
    NothingApplies,
    ProfileAnswered,
    ProviderRefused,
    Unavailable,
    UnavailableCode,
)

URL_ENV = "SPEC_KITTY_CHARTER_URL"
CREDENTIAL_PATH_ENV = "SPEC_KITTY_CHARTER_TOKEN_FILE"
#: (connect, read) seconds for every request.
REQUEST_TIMEOUT = (3.05, 30.0)

CONNECT_GUIDE = "docs/guides/how-to/governance/connect-to-a-charter-service.md"

MISSION_TYPE_NOT_IN_FORCE = "CHARTER_MISSION_TYPE_NOT_IN_FORCE"
#: An agent profile the activation does not put in force (FR-020): its read answers, but it does not govern.
AGENT_PROFILE_NOT_IN_FORCE = "CHARTER_AGENT_PROFILE_NOT_IN_FORCE"
DEFINITION_UNRECORDABLE = "CHARTER_DEFINITION_UNRECORDABLE"
#: A served guard's asset Charter does not serve whole (FR-006): the definition is not recorded without it.
GUARD_ASSET_UNAVAILABLE = "CHARTER_GUARD_ASSET_UNAVAILABLE"
MISSION_TYPE_KIND = "mission_type"
#: The header every pack read carries: the digest of the source it was answered from.
SOURCE_FINGERPRINT_HEADER = "Charter-Source-Fingerprint"
#: The largest page the contract allows for the effective list.
_PAGE_SIZE = 200
#: The ``schema_version`` written into a served lifecycle or guard. The contract serves both resolved and
#: without their document's version; schema 1 is the one ``lifecycle.schema.json`` and ``guard.schema.json``
#: publish, and the one the reader accepts.
_SERVED_DOCUMENT_SCHEMA = "1.0"

#: What the client answers for an enumeration value it does not know (``enumUnknownDefaultCase``).
_UNKNOWN_VALUE = "unknown_default_open_api"

#: The members of a served definition this Core reads, by their wire names, each with the members below it.
#: ``{}`` is a member read whole; ``None`` is where an entry came from, which is not recorded. The ``pack`` of a
#: guard, and a lifecycle's ``ref``, are read and not recorded either: the record names both by bare id.
#: Anything else served is refused by name, never dropped.
_Members = Mapping[str, Any]
_PLAIN: _Members = {}
_ARTIFACT_MEMBERS: _Members = {"artifactKey": _PLAIN, "artifactClass": _PLAIN, "pathPattern": _PLAIN, "blocking": _PLAIN, "templatePath": _PLAIN}
_INPUT_MEMBERS: _Members = {"artifactKey": _PLAIN, "pathPattern": _PLAIN, "blocking": _PLAIN}
_GUARD_ENTRY_MEMBERS: _Members = {"guard": _PLAIN, "pack": _PLAIN, "config": _PLAIN, "blocking": _PLAIN, "source": None}
_STEP_MEMBERS: _Members = {
    "id": _PLAIN,
    "title": _PLAIN,
    "description": _PLAIN,
    "role": _PLAIN,
    "modelTier": _PLAIN,
    "onDemand": _PLAIN,
    "prompt": _PLAIN,
    "guidelines": _PLAIN,
    "expectedInputArtifacts": _INPUT_MEMBERS,
    "expectedOutputArtifacts": _ARTIFACT_MEMBERS,
    "substeps": {
        "id": _PLAIN,
        "description": _PLAIN,
        "command": _PLAIN,
        "inputs": {"flag": _PLAIN, "source": _PLAIN, "optional": _PLAIN},
        "delegatesTo": {"kind": _PLAIN, "candidates": {"id": _PLAIN}},
        "guidance": _PLAIN,
    },
    "transitions": {"to": _PLAIN, "event": _PLAIN, "guards": _GUARD_ENTRY_MEMBERS, "implicit": _PLAIN},
    "workPackageMoves": {"from": _PLAIN, "to": _PLAIN},
    "completesWhen": {"workPackagesIn": _PLAIN},
}
_LIFECYCLE_MEMBERS: _Members = {
    "ref": _PLAIN,
    "pack": _PLAIN,
    "id": _PLAIN,
    "title": _PLAIN,
    "description": _PLAIN,
    "initial": _PLAIN,
    "states": {"id": _PLAIN, "title": _PLAIN, "description": _PLAIN, "terminal": _PLAIN, "outcome": _PLAIN, "incorporation": _PLAIN},
    "transitions": {
        "from": _PLAIN,
        "to": _PLAIN,
        "event": _PLAIN,
        "guards": _GUARD_ENTRY_MEMBERS,
        "actions": {
            "kind": _PLAIN,
            "executorAction": _PLAIN,
            "asset": {"pack": _PLAIN, "id": _PLAIN},
            "event": {"namespace": _PLAIN, "type": _PLAIN},
            "config": _PLAIN,
            "source": None,
        },
        "authority": _PLAIN,
    },
}
_SKELETON_MEMBERS: _Members = {
    "name": _PLAIN,
    "path": _PLAIN,
    "missionTypeId": _PLAIN,
    "encoding": _PLAIN,
    "content": _PLAIN,
    "sha256": _PLAIN,
    "size": _PLAIN,
}
_MISSION_TYPE_MEMBERS: _Members = {
    "id": _PLAIN,
    "schemaVersion": _PLAIN,
    "title": _PLAIN,
    "description": _PLAIN,
    "content": _PLAIN,
    "requiresSubstantiveSpec": _PLAIN,
    "pathConventions": {"workspace": _PLAIN, "tests": _PLAIN, "deliverables": _PLAIN, "documentation": _PLAIN, "data": _PLAIN},
    "expectedOutputArtifacts": _ARTIFACT_MEMBERS,
    "requirementKinds": {"prefix": _PLAIN, "term": _PLAIN, "coverage": _PLAIN},
    "workPackageLifecycle": _LIFECYCLE_MEMBERS,
    "guards": {
        "id": _PLAIN,
        "pack": _PLAIN,
        "title": _PLAIN,
        "description": _PLAIN,
        "interface": _PLAIN,
        "implementedBy": _PLAIN,
        "configSchema": _PLAIN,
        "limits": {"timeoutSeconds": _PLAIN, "network": _PLAIN},
        "onIndeterminate": _PLAIN,
    },
    "steps": _STEP_MEMBERS,
    "skeletons": _SKELETON_MEMBERS,
}
_ASSET_MEMBERS: _Members = {
    "id": _PLAIN,
    "mime": _PLAIN,
    "path": _PLAIN,
    "title": _PLAIN,
    "executable": {"runtime": _PLAIN, "minVersion": _PLAIN, "entry": _PLAIN, "args": _PLAIN},
}


# 408 and 429 say the provider cannot answer now; they are not its answer.
_NOT_ANSWERING_NOW = frozenset({408, 429})


class _NoAnswer(Exception):
    """No usable answer was obtained; carries the unavailability code."""

    def __init__(self, code: UnavailableCode, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail


class _Unrecordable(Exception):
    """The provider answered a definition Core will not write where it was asked to."""


class _AssetUnavailable(Exception):
    """A served guard's asset could not be fetched whole; the definition is not recorded without it."""


class _Refused(Exception):
    """The provider answered with an explicit refusal."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class RecordedDefinition:
    """A mission-type definition Charter supplied, written in the packs-contract layout."""

    directory: Path
    activation: str
    revision: str
    governance_fingerprint: str
    source_fingerprint: str
    pack_id: str
    #: The pack that holds the work-package lifecycle Charter resolved for the type; ``None`` when it declares none.
    lifecycle_pack: str | None = None


@dataclass(frozen=True)
class Unrecordable:
    """Charter answered with a definition Core does not record; ``code`` names why."""

    activation: str
    code: str
    detail: str


def consult(state: Established, *, mission_type: str | None, action: str | None) -> Guidance:
    """What applies to ``action`` of ``mission_type`` under the project's activation."""
    assert state.pointer is not None
    activation = state.pointer.activation_id
    try:
        session = _Session.open()
        if mission_type and action:
            return _action_guidance(session, activation, mission_type, action)
        return _project_guidance(session, activation)
    except _Refused as refusal:
        return ProviderRefused(activation, refusal.code, refusal.detail)
    except _NoAnswer as missing:
        return _unavailable(state, activation, missing)


def read_profile(state: Established, profile_id: str) -> ProfileAnswered | ProviderRefused | Unavailable:
    """The agent profile ``profile_id`` in force under the project's activation (FR-020).

    Charter's ``getEffectiveAgentProfile`` read
    (``GET /activations/{activation}/artifacts/agent_profile/{id}``); the profile's
    fields are passed through as served. A profile the activation does not put in
    force is a refusal, never shown as if it governed.
    """
    assert state.pointer is not None
    activation = state.pointer.activation_id
    try:
        session = _Session.open()
        api = session.module.EffectiveAgentProfilesApi(session.api_client)
        response = session.call(api.get_effective_agent_profile_with_http_info, activation, profile_id)
        read = response.data
        in_force = _value(read.state, f"the state of agent profile {profile_id!r}") == "active"
        profile = _member(response, "agentProfile")
    except _Refused as refusal:
        return ProviderRefused(activation, refusal.code, refusal.detail)
    except _NoAnswer as missing:
        return _unavailable(state, activation, missing)
    if not in_force:
        return ProviderRefused(activation, AGENT_PROFILE_NOT_IN_FORCE, f"agent profile {profile_id!r} is not in force under activation {activation}")
    # From the answer itself: the client's own model leaves out a field it does not know.
    return ProfileAnswered(read.activation_id, read.revision, read.governance_fingerprint, read.artifact_id, profile)


def obtain_definition(state: Established, mission_type: str, destination: Path) -> RecordedDefinition | ProviderRefused | Unavailable | Unrecordable:
    """Write the definition of ``mission_type`` the activation puts in force into ``destination``.

    The files land in the packs-contract layout Core's executor reads, so the
    Mission records this definition exactly as it records one a project supplies.
    """
    assert state.pointer is not None
    activation = state.pointer.activation_id
    try:
        session = _Session.open()
        return _write_definition(session, activation, mission_type, destination)
    except _Unrecordable as unsafe:
        return Unrecordable(activation, DEFINITION_UNRECORDABLE, str(unsafe))
    except _AssetUnavailable as missing_asset:
        return Unrecordable(activation, GUARD_ASSET_UNAVAILABLE, str(missing_asset))
    except _Refused as refusal:
        return ProviderRefused(activation, refusal.code, refusal.detail)
    except _NoAnswer as missing:
        return _unavailable(state, activation, missing)


@dataclass(frozen=True)
class OfferedMissionTypes:
    """The Mission Types an activation puts in force, as one consistent list read answered them."""

    activation: str
    revision: str
    governance_fingerprint: str
    #: ``(artifact_id, pack_id)`` of every Mission Type in force, in the order Charter lists them.
    types: tuple[tuple[str, str], ...]


def list_mission_types(state: Established) -> OfferedMissionTypes | ProviderRefused | Unavailable:
    """Every Mission Type the project's activation puts in force, read across every page.

    The same effective list read the definition read starts from (``_in_force``), under
    the same rule: every page must be answered at the revision and source of the first,
    or the list changed while it was read and nothing is answered.
    """
    assert state.pointer is not None
    activation = state.pointer.activation_id
    try:
        session = _Session.open()
        api = session.module.ActivationApi(session.api_client)
        pages = _effective_pages(session, api, activation)
        snapshot, page = next(pages)
        offered = [(item.artifact_id, item.pack_id) for item in page.items]
        for _, page in pages:
            offered.extend((item.artifact_id, item.pack_id) for item in page.items)
    except _Refused as refusal:
        return ProviderRefused(activation, refusal.code, refusal.detail)
    except _NoAnswer as missing:
        return _unavailable(state, activation, missing)
    return OfferedMissionTypes(activation, snapshot.revision, snapshot.governance_fingerprint, tuple(offered))


def read_authority_source(state: Established) -> AuthoritySourceAnswered | ProviderRefused | Unavailable:
    """The authority source the activation names (``getActivation``'s ``config.authoritySource``; FR-018).

    Served by ``getActivation`` only, not by ``listActivations``, and covered by the
    activation's revision. Charter never contacts the source, and neither does this
    read: it only names it.
    """
    assert state.pointer is not None
    activation = state.pointer.activation_id
    try:
        session = _Session.open()
        api = session.module.ActivationApi(session.api_client)
        response = session.call(api.get_activation_with_http_info, activation)
        read = response.data
        named = _member(response, "config").get("authoritySource")
        unread = _unread_members(named, {"uri": _PLAIN})
        if unread:
            raise _NoAnswer(UnavailableCode.CONTRACT_MISMATCH, f"the activation's authority source declares {', '.join(unread)}, which this Core does not read")
    except _Refused as refusal:
        return ProviderRefused(activation, refusal.code, refusal.detail)
    except _NoAnswer as missing:
        return _unavailable(state, activation, missing)
    source = read.config.authority_source
    return AuthoritySourceAnswered(read.activation_id, read.revision, source.uri if source is not None else None)


class _Session:
    """A client bound to the configured endpoint."""

    def __init__(self, api_client: Any, module: Any) -> None:
        self.api_client = api_client
        self.module = module

    @classmethod
    def open(cls) -> _Session:
        try:
            import openkitty_charter_client as module
        except ImportError as exc:
            raise _NoAnswer(UnavailableCode.CLIENT_MISSING, "the Charter client (openkitty-charter-client) is not installed") from exc
        url = os.environ.get(URL_ENV, "").strip()
        if not url:
            raise _NoAnswer(UnavailableCode.NOT_CONFIGURED, f"no Charter endpoint is configured ({URL_ENV} is not set)")
        # The client takes its proxy from the environment (``None``) and exempts no host by itself; "" is no proxy.
        proxy = "" if _on_this_machine(url) else None
        configuration = module.Configuration(host=url.rstrip("/") + "/api/v1", access_token=_token(), retries=False, proxy=proxy)
        return cls(_reading_client(module)(configuration), module)

    def call(self, operation: Any, *args: Any, **kwargs: Any) -> Any:
        """One bounded read: a refusal or unavailability is raised as its own kind, with its code.

        A 4xx is the reachable provider's answer and is a refusal, except the two
        statuses that say it cannot answer now (408, 429). A response the contract
        does not type is a contract mismatch. Any other exception is a defect in
        this caller, which is neither an answer nor unavailability, so it propagates.
        """
        import pydantic
        import urllib3

        exceptions = self.module.exceptions
        try:
            return operation(*args, _request_timeout=REQUEST_TIMEOUT, **kwargs)
        except exceptions.ApiException as exc:
            status = getattr(exc, "status", None) or 0
            code, detail = _problem(exc)
            if 400 <= status < 500 and status not in _NOT_ANSWERING_NOW:
                raise _Refused(f"CHARTER_{(code or 'REFUSED').upper()}", detail) from exc
            raise _NoAnswer(UnavailableCode.NO_ANSWER, f"HTTP {status}: {detail}") from exc
        except urllib3.exceptions.HTTPError as exc:  # connection refused, timeout, protocol error
            raise _NoAnswer(UnavailableCode.NO_ANSWER, f"{type(exc).__name__}: {exc}") from exc
        except pydantic.ValidationError as exc:
            raise _NoAnswer(UnavailableCode.CONTRACT_MISMATCH, f"the service answered outside its contract: {exc}") from exc


def _reading_client(module: Any) -> Any:
    """Charter's client, reporting an answer it cannot read, or an incomplete one, as a contract mismatch.

    The generated models raise whatever the unexpected shape leads them to, so each of those is
    caught here, where only the reading of an answer can raise it: the same exception from Core's
    own call stays a defect. Every answer that says how complete it is must say ``complete``;
    Charter serves no other today, and a part read as the whole would drop governance unnoticed.
    """

    class ReadingClient(module.ApiClient):  # type: ignore[misc]  # the client is imported lazily, so its class is not known here
        def response_deserialize(self, response_data: Any, response_types_map: Any = None) -> Any:
            try:
                response = super().response_deserialize(response_data, response_types_map)
            except (ValueError, TypeError, AttributeError, LookupError) as exc:
                expected = (response_types_map or {}).get(str(response_data.status), "")
                raise _NoAnswer(UnavailableCode.CONTRACT_MISMATCH, f"the service's {expected} answer is outside its contract: {exc}") from exc
            if response.data is None:
                raise _NoAnswer(UnavailableCode.CONTRACT_MISMATCH, "the service answered without content")
            completeness = getattr(response.data, "completeness", None)
            if completeness is not None and getattr(completeness, "value", completeness) != "complete":
                raise _NoAnswer(UnavailableCode.CONTRACT_MISMATCH, "the service did not say that its answer is complete, and this Core uses no part of one")
            return response

    return ReadingClient


def _on_this_machine(url: str) -> bool:
    """Whether *url* names a loopback host: a proxy could not reach it and would only receive the bearer token."""
    try:
        host = urlsplit(url).hostname or ""
        return host == "localhost" or ipaddress.ip_address(host).is_loopback
    except ValueError:  # a host name, or a URL the client itself will reject
        return False


def _token() -> str | None:
    path = os.environ.get(CREDENTIAL_PATH_ENV, "").strip()
    if not path:
        return None
    try:
        return Path(path).read_text(encoding="utf-8").strip() or None
    except OSError as exc:
        raise _NoAnswer(UnavailableCode.NOT_CONFIGURED, f"{CREDENTIAL_PATH_ENV} names {path}, which cannot be read: {exc}") from exc


def _unavailable(state: Established, activation: str, missing: _NoAnswer) -> Unavailable:
    """The unavailability, with both contracts named when the answer is outside the one this Core reads."""
    detail = f"{missing.detail} ({_contracts()})" if missing.code is UnavailableCode.CONTRACT_MISMATCH else missing.detail
    return Unavailable(activation, missing.code, detail, state.on_unavailable)


def _contracts() -> str:
    """The contract each side says it is on, to diagnose an answer Core cannot use; it never decides one.

    Asked only once such an answer was given. A service that does not say is named so.
    """
    try:
        session = _Session.open()
        served = str(session.call(session.module.ServiceApi(session.api_client).get_service_info).contract_version)
    except (_NoAnswer, _Refused):
        return f"the service does not say which contract it is on; see {CONNECT_GUIDE}"
    return f"the service is on contract {served}, the client on {session.module.__version__}; see {CONNECT_GUIDE}"


def _problem(exc: Any) -> tuple[str | None, str]:
    """The Problem's stable code and its detail, from an error answer."""
    import json

    body = getattr(exc, "body", None)
    try:
        problem = json.loads(body) if isinstance(body, str | bytes) and body else {}
    except ValueError:
        problem = {}
    if not isinstance(problem, dict):
        problem = {}
    detail = str(problem.get("detail") or problem.get("title") or getattr(exc, "reason", "") or "refused")
    code = problem.get("code")
    return (str(code) if code else None), detail


def _action_guidance(session: _Session, activation: str, mission_type: str, action: str) -> Guidance:
    api = session.module.ActivationApi(session.api_client)
    context = session.call(api.get_effective_action_context, activation, mission_type, action)
    if any(ref.kind == MISSION_TYPE_KIND and ref.artifact_id == mission_type for ref in context.skipped.mission_type_not_in_force):
        raise _Refused(MISSION_TYPE_NOT_IN_FORCE, f"mission type {mission_type!r} is not in force under activation {activation}")
    return _guidance(context, heading=f"{mission_type}/{action}")


def _project_guidance(session: _Session, activation: str) -> Guidance:
    api = session.module.ActivationApi(session.api_client)
    context = session.call(api.get_effective_consultation_context, activation)
    return _guidance(context, heading="this project")


def _guidance(context: Any, *, heading: str) -> Guidance:
    in_force = [item for item in context.artifacts if _value(item.state, f"the state of {item.artifact_id!r}") == "active"]
    if not in_force:
        return NothingApplies(context.activation_id, context.revision, context.governance_fingerprint)
    return Answered(
        context.activation_id, context.revision, context.governance_fingerprint, render_complete(in_force, heading=heading, inapplicable=context.inapplicable)
    )


def render_complete(items: Iterable[Any], *, heading: str, inapplicable: Iterable[Any] = ()) -> str:
    """Every item in force, one line each, and how many there are: nothing is cut silently.

    ``inapplicable`` is Charter's index of the items it marks inapplicable in the
    stated environment. Such an item is still in force (Charter's D4), so it stays in
    the list, marked.
    """
    listed = list(items)
    marked = {(_kind(ref.kind), ref.artifact_id) for ref in inapplicable}
    lines = []
    count = 0
    for item in listed:
        kind = _kind(item.kind)
        force = f" [{item.enforcement}]" if getattr(item, "enforcement", None) else ""
        through = f", through {item.applies_through}" if getattr(item, "applies_through", None) else ""
        note = ""
        if (kind, item.artifact_id) in marked:
            note = " - inapplicable in this environment"
            count += 1
        lines.append(f"- {kind} {item.artifact_id}{force} ({item.pack_id}{through}){note}")
    of_them = f", {count} of them marked inapplicable in this environment" if count else ""
    return "\n".join([f"{len(listed)} item(s) in force for {heading}{of_them}:", *lines])


def _value(served: Any, what: str) -> str:
    """A served enumeration value; one the client does not know decides nothing here, so it is a mismatch."""
    value = str(getattr(served, "value", served))
    if value == _UNKNOWN_VALUE:
        raise _NoAnswer(UnavailableCode.CONTRACT_MISMATCH, f"the service answered {what} with a value this client does not know")
    return value


def _kind(served: Any) -> str:
    """An item's kind as it is listed; an item of a kind the client does not know is still in force and stays listed."""
    value = str(getattr(served, "value", served))
    return "(a kind this client does not know)" if value == _UNKNOWN_VALUE else value


def _write_definition(session: _Session, activation: str, mission_type: str, destination: Path) -> RecordedDefinition:
    """Read the definition, establish the one revision every read was answered at, then write it.

    The mission-type reads carry no revision of their own; each carries the source
    fingerprint it was answered at. The in-force list read carries the revision, the
    governance fingerprint and the source fingerprint together. So the definition is
    recorded at the revision of that list read only when every definition read
    carries its source fingerprint and a closing list read finds the activation where
    the first one did; otherwise the inputs changed while they were read, and Charter
    is asked again on the next run. Nothing is written before that is established.
    """
    api = session.module.ActivationApi(session.api_client)
    snapshot, in_force = _in_force(session, api, activation, mission_type)
    if not in_force:
        raise _Refused(MISSION_TYPE_NOT_IN_FORCE, f"mission type {mission_type!r} is not in force under activation {activation}")
    types = session.module.EffectiveMissionTypesApi(session.api_client)
    envelope = snapshot.read(
        session, types.get_effective_mission_type_with_http_info, activation, mission_type, members=_MISSION_TYPE_MEMBERS, within="missionType"
    )
    definition = envelope.mission_type
    steps = [
        snapshot.read(session, types.get_effective_mission_step_with_http_info, activation, mission_type, summary.id, members=_STEP_MEMBERS)
        for summary in definition.steps
    ]
    skeletons = [
        snapshot.read(session, types.get_effective_mission_skeleton_with_http_info, activation, mission_type, _skeleton_name(s.path), members=_SKELETON_MEMBERS)
        for s in definition.skeletons
    ]
    closing, _ = _page(session, api, activation, page_size=1)
    if closing != snapshot:
        raise _NoAnswer(UnavailableCode.NO_ANSWER, f"activation {activation} changed while its {mission_type} definition was read; nothing was recorded, ask again")

    files = _Files()
    guards = _ServedGuards(definition.guards or (), files)
    _fetch_guard_assets(session, snapshot, definition.guards or (), files)
    record: dict[str, Any] = {
        "schema_version": definition.schema_version,
        "id": definition.id,
        "title": definition.title,
        "description": definition.description,
        "requires_substantive_spec": definition.requires_substantive_spec,
        "expected_output_artifacts": [_artifact(a) for a in definition.expected_output_artifacts],
        "steps": [_step(step, files, guards) for step in steps if not step.on_demand],
        "on_demand_steps": [_step(step, files, guards) for step in steps if step.on_demand],
    }
    # Recorded as served, so the frozen definition holds what Charter declared (ADR-0092); a type
    # that declares none omits the key, as ADR-0092 decision 3 writes it. Core's requirement IDs
    # do not read it yet (#8389).
    if definition.requirement_kinds:
        record["requirement_kinds"] = [_requirement_kind(kind) for kind in definition.requirement_kinds]
    if definition.content:
        record["content"] = definition.content
    if definition.path_conventions is not None:
        record["path_conventions"] = {k: v for k, v in definition.path_conventions.to_dict().items() if v is not None}
    # The resolved lifecycle and the guards are written as authored files in the layout a supplied
    # definition carries, so the one reader judges them as it judges a supplied copy and refuses by name
    # what this Core cannot run (GUARD_BUILTIN_UNKNOWN, ...). The served
    # edges already carry the type's added guards, so the record names the lifecycle and adds none.
    lifecycle = definition.work_package_lifecycle
    if lifecycle is not None:
        record["work_package_lifecycle"] = {"lifecycle": _lifecycle(lifecycle, files, guards)}
    for skeleton in skeletons:
        files.add(skeleton.path, _skeleton_bytes(skeleton), "a skeleton")
    files.add(f"{definition.id}{DEFINITION_SUFFIX}", yaml.safe_dump(record, sort_keys=False, allow_unicode=True).encode("utf-8"), "the definition")
    _write_within(destination, files.planned)
    return RecordedDefinition(
        destination,
        activation,
        snapshot.revision,
        snapshot.governance_fingerprint,
        snapshot.source_fingerprint,
        envelope.pack_id,
        lifecycle_pack=lifecycle.pack if lifecycle is not None else None,
    )


def _skeleton_bytes(skeleton: Any) -> bytes:
    if skeleton.encoding == "text":
        return bytes(skeleton.content.encode("utf-8"))
    try:
        return base64.b64decode(skeleton.content, validate=True)
    except ValueError as exc:
        raise _NoAnswer(UnavailableCode.CONTRACT_MISMATCH, f"the service answered skeleton {skeleton.path!r} in base64 that cannot be read: {exc}") from exc


@dataclass(frozen=True)
class _Snapshot:
    """What an activation-scoped list read says the answers were read at."""

    revision: str
    governance_fingerprint: str
    source_fingerprint: str

    def read(self, session: _Session, operation: Any, *args: Any, members: _Members | None = None, within: str | None = None) -> Any:
        """One definition read, accepted only at this snapshot's source fingerprint and with no member Core would drop.

        ``members`` are the ones Core records, judged on the answer itself (below its member
        ``within``, when given): the client's model has already left out what it does not know.
        """
        response = session.call(operation, *args)
        if _source_fingerprint(response) != self.source_fingerprint:
            raise _NoAnswer(UnavailableCode.NO_ANSWER, "Charter's packs changed while the definition was read; nothing was recorded, ask again")
        if members is not None:
            unread = _unread_members(_member(response, within) if within else _as_served(response), members)
            if unread:
                raise _Unrecordable(f"{'/'.join(args)} declares {', '.join(unread)}, which this Core does not record ({_contracts()})")
        return response.data


def _as_served(response: Any) -> dict[str, Any]:
    """The answer's own JSON object, with the members the client's model leaves out."""
    try:
        served = json.loads(response.raw_data)
    except ValueError as exc:  # the client decodes by the declared charset; JSON is UTF-8
        raise _NoAnswer(UnavailableCode.CONTRACT_MISMATCH, f"the service answered JSON that is not UTF-8: {exc}") from exc
    if not isinstance(served, dict):
        raise _NoAnswer(UnavailableCode.CONTRACT_MISMATCH, "the service answered something other than a JSON object")
    return served


def _member(response: Any, name: str) -> dict[str, Any]:
    """The object an answer carries under ``name``, as served; an answer without it is a mismatch."""
    found = _as_served(response).get(name)
    if not isinstance(found, dict):
        raise _NoAnswer(UnavailableCode.CONTRACT_MISMATCH, f"the service answered without {name!r}")
    return found


def _unread_members(served: Any, known: _Members | None, where: str = "") -> list[str]:
    """The path of every member of ``served`` that ``known`` does not hold.

    A null or an empty value says nothing, and a name starting with ``_`` is the answer's own (its links),
    so neither counts. ``False`` and ``0`` are statements: what they switch off is not known here.
    """
    if isinstance(served, list):
        return list(dict.fromkeys(path for item in served for path in _unread_members(item, known, where)))
    if not known or not isinstance(served, dict):
        return []
    unread: list[str] = []
    for name, value in served.items():
        if value in (None, "", [], {}) or name.startswith("_"):
            continue
        at = f"{where}.{name}" if where else name
        unread.extend(_unread_members(value, known[name], at) if name in known else [at])
    return unread


def _in_force(session: _Session, api: Any, activation: str, mission_type: str) -> tuple[_Snapshot, bool]:
    """Whether ``mission_type`` is in force, read across every page, and the snapshot it was read at."""
    pages = _effective_pages(session, api, activation)
    snapshot, page = next(pages)
    if any(item.artifact_id == mission_type for item in page.items):
        return snapshot, True
    for _, page in pages:
        if any(item.artifact_id == mission_type for item in page.items):
            return snapshot, True
    return snapshot, False


def _effective_pages(session: _Session, api: Any, activation: str) -> Iterator[tuple[_Snapshot, Any]]:
    """The effective Mission Type list, page by page, each with the first page's snapshot.

    The one paging rule (#8542): every page must be answered at the revision and source
    of the first, or the list changed while it was read and ``_NoAnswer`` is raised. A
    caller may stop early; no further page is then requested.
    """
    snapshot, page = _page(session, api, activation, page_size=_PAGE_SIZE)
    yield snapshot, page
    while page.page_info is not None and page.page_info.has_next_page:
        if not page.page_info.next_page_cursor:  # asking without one would answer the first page again, without end
            raise _NoAnswer(UnavailableCode.CONTRACT_MISMATCH, "the service announced a further page of mission types without its cursor")
        following, page = _page(session, api, activation, page_size=_PAGE_SIZE, page_cursor=page.page_info.next_page_cursor)
        if following != snapshot:
            raise _NoAnswer(UnavailableCode.NO_ANSWER, f"activation {activation} changed while its mission types were listed; ask again")
        yield snapshot, page


def _page(session: _Session, api: Any, activation: str, *, page_size: int, page_cursor: str | None = None) -> tuple[_Snapshot, Any]:
    cursor = {"page_cursor": page_cursor} if page_cursor else {}
    response = session.call(
        api.list_effective_artifacts_with_http_info,
        activation,
        kind=session.module.ActivatableKind(MISSION_TYPE_KIND),
        state=session.module.EffectiveArtifactState("active"),
        page_size=page_size,
        **cursor,
    )
    page = response.data
    return _Snapshot(page.revision, page.governance_fingerprint, _source_fingerprint(response)), page


def _source_fingerprint(response: Any) -> str:
    for name, value in (getattr(response, "headers", None) or {}).items():
        if name.lower() == SOURCE_FINGERPRINT_HEADER.lower():
            return str(value)
    raise _NoAnswer(UnavailableCode.CONTRACT_MISMATCH, f"the service answered a definition read without {SOURCE_FINGERPRINT_HEADER}")


def _write_within(destination: Path, files: dict[str, bytes]) -> None:
    """Write ``files`` under ``destination``, and nothing anywhere else.

    The names come from the provider's answer; which names a definition may hold is
    Charter's to decide, but where Core writes is Core's. A name that would land
    outside ``destination``, or that two of its files would share (one name the
    other's directory, or both the same file), refuses the whole definition before
    any file is written.
    """
    root = destination.resolve()
    targets: dict[Path, bytes] = {}
    for relative, data in files.items():
        target = (root / relative).resolve()
        if target == root or not target.is_relative_to(root):
            raise _Unrecordable(f"the definition names the file {relative!r}, which lies outside the directory Core records it in")
        if target in targets:
            raise _Unrecordable(f"the definition names the file {relative!r} twice")
        targets[target] = data
    for target in targets:
        clash = next((parent for parent in target.parents if parent in targets), None)
        if clash is not None:
            raise _Unrecordable(f"the definition names {clash.relative_to(root).as_posix()!r} both as a file and as a directory")
    for target, data in targets.items():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


def _skeleton_name(path: str) -> str:
    """A skeleton's one-segment name: its path under templates/, '~' as '~0', then '/' as '~1'."""
    relative = path.removeprefix("templates/")
    return relative.replace("~", "~0").replace("/", "~1")


def _requirement_kind(kind: Any) -> dict[str, str]:
    return {"prefix": kind.prefix, "term": kind.term, "coverage": _value(kind.coverage, f"the coverage of the requirement kind {kind.prefix!r}")}


def _artifact(artifact: Any) -> dict[str, Any]:
    entry: dict[str, Any] = {"artifact_key": artifact.artifact_key, "path_pattern": artifact.path_pattern, "blocking": artifact.blocking}
    if getattr(artifact, "artifact_class", None):
        entry["artifact_class"] = artifact.artifact_class
    if getattr(artifact, "template_path", None):
        entry["template_path"] = artifact.template_path
    return entry


class _Files:
    """The files a recorded definition is made of, each planned once.

    A step's prompt and guidelines live at paths derived from its id, a skeleton at
    its own path under templates/, the definition beside them. Charter keeps these
    apart and step ids unique (ADR-0044), so no answer is meant to replace another:
    two answers planned for one name would record something other than what was
    served, and the definition is refused instead.
    """

    def __init__(self) -> None:
        self.planned: dict[str, bytes] = {}
        self._source: dict[str, str] = {}

    def add(self, name: str, data: bytes, source: str) -> None:
        if name in self.planned:
            raise _Unrecordable(f"the definition supplies the file {name!r} twice ({self._source[name]} and {source})")
        self.planned[name] = data
        self._source[name] = source


class _ServedGuards:
    """The guards a type serves, each written once as ``guards/<id>.guard.yaml``, and the entries that name them.

    Every reference in the record is a bare id, the form a definition directory's
    own files take, so the reader's check that one id comes from one pack is
    answered by the files themselves: two served guards of one id are refused by
    :class:`_Files` as one file supplied twice. An entry naming a guard the type
    does not serve is an answer outside the contract, never recorded as a reference
    the reader would then fail to resolve.
    """

    def __init__(self, served: Iterable[Any], files: _Files) -> None:
        self._served: set[tuple[str, str]] = set()
        for guard in served:
            self._served.add((guard.id, guard.pack))
            files.add(
                f"{GUARDS_DIRNAME}/{guard.id}{GUARD_SUFFIX}",
                yaml.safe_dump(_guard(guard), sort_keys=False, allow_unicode=True).encode("utf-8"),
                f"guard {guard.id!r} of pack {guard.pack!r}",
            )

    def entries(self, served: Iterable[Any], where: str) -> list[dict[str, Any]]:
        """Served guard entries in their authored form: ``ref`` (the bare id), ``config`` when stated, ``blocking``."""
        authored: list[dict[str, Any]] = []
        for entry in served:
            if (entry.guard, entry.pack) not in self._served:
                raise _NoAnswer(
                    UnavailableCode.CONTRACT_MISMATCH,
                    f"the service answered {where} with the guard {entry.guard!r} of pack {entry.pack!r}, which the type's guards do not include",
                )
            item: dict[str, Any] = {"ref": entry.guard}
            if entry.config is not None:
                item["config"] = _json(entry.config, f"the config of the guard {entry.guard!r} on {where}")
            item["blocking"] = entry.blocking
            authored.append(item)
        return authored


def _fetch_guard_assets(session: _Session, snapshot: _Snapshot, served: Iterable[Any], files: _Files) -> None:
    """Fetch the asset each served ``asset:`` guard runs into the record's ``assets/``, under its digest (FR-007).

    Each asset is read from the guard's pack (``getPackAsset``, ``getPackAssetPayload``) and
    written as its sidecar and its payload. Each read is judged as a definition read is:
    one Charter does not answer is unavailable (ask again), one it refuses is its refusal,
    and one answered at another source fingerprint means the packs changed (ask again),
    each naming the guard and the asset. An asset served with no asset, no ``executable``,
    or an entry other than its own payload refuses the definition
    (:data:`GUARD_ASSET_UNAVAILABLE`): a copy without it would record a guard that cannot
    run. In every case nothing is written.
    Fetching grants nothing: whether the asset may run is the project's grant
    (:mod:`specify_cli.core.execution_grants`).
    """
    fetched: set[tuple[str, str]] = set()
    for guard in served:
        asset_id = asset_reference(str(guard.implemented_by))
        if asset_id is None or (guard.pack, asset_id) in fetched:
            continue
        fetched.add((guard.pack, asset_id))
        where = f"the guard {guard.id!r} runs the asset {asset_id!r} of pack {guard.pack!r}"
        try:
            descriptor, payload = _served_asset(session, snapshot, guard.pack, asset_id)
        except _AssetUnavailable as fault:
            raise _AssetUnavailable(f"{where}, which Charter did not serve whole: {fault}") from fault
        except _Refused as refusal:
            raise _Refused(refusal.code, f"{where}, which Charter refused: {refusal.detail}") from refusal
        except _NoAnswer as missing:
            raise _NoAnswer(missing.code, f"{where}: {missing.detail}") from missing
        files.add(
            f"{ASSETS_DIRNAME}/{descriptor['path']}{ASSET_SIDECAR_SUFFIX}",
            yaml.safe_dump(descriptor, sort_keys=False).encode("utf-8"),
            f"asset {asset_id!r}'s sidecar",
        )
        files.add(f"{ASSETS_DIRNAME}/{descriptor['path']}", payload, f"asset {asset_id!r}'s payload")


def _served_asset(session: _Session, snapshot: _Snapshot, pack: str, asset_id: str) -> tuple[dict[str, Any], bytes]:
    """The sidecar and payload of one asset of ``pack``, each read at the definition's source fingerprint.

    The fingerprint is checked before the asset's content is judged: an answer from
    packs that changed while the definition was read says nothing about the
    definition's asset. Raises ``_AssetUnavailable`` when the asset served cannot run as
    recorded; a refusal or no answer propagates as raised by the read.
    """
    api = session.module.AssetsApi(session.api_client)
    data = snapshot.read(session, api.get_pack_asset_with_http_info, pack, asset_id, members=_ASSET_MEMBERS, within="asset")
    asset = getattr(data, "asset", None)
    executable = getattr(asset, "executable", None)
    if asset is None:
        raise _AssetUnavailable("the asset read carries no asset")
    if executable is None:
        raise _AssetUnavailable("it declares no executable")
    if executable.entry != asset.path:
        raise _AssetUnavailable(f"its executable runs {executable.entry!r}, not its own payload {asset.path!r}")
    body = snapshot.read(session, api.get_pack_asset_payload_with_http_info, pack, asset_id)
    return _sidecar(asset, executable), bytes(body) if isinstance(body, bytes | bytearray) else str(body).encode("utf-8")


def _sidecar(asset: Any, executable: Any) -> dict[str, Any]:
    """An asset's sidecar as its pack authors it (``<path>.asset.yaml``, Charter ADR-0054 decision 5)."""
    run: dict[str, Any] = {"runtime": executable.runtime}
    if executable.min_version is not None:
        run["min_version"] = executable.min_version
    run["entry"] = executable.entry
    if executable.args:
        run["args"] = list(executable.args)
    document: dict[str, Any] = {"id": asset.id, "mime": asset.mime, "path": asset.path}
    if asset.title is not None:
        document["title"] = asset.title
    document["executable"] = run
    return document


def _guard(guard: Any) -> dict[str, Any]:
    """A served guard as its authored file (``guard.schema.json``); its asset is fetched by :func:`_fetch_guard_assets`."""
    document: dict[str, Any] = {"schema_version": _SERVED_DOCUMENT_SCHEMA, "id": guard.id, "title": guard.title}
    if guard.description:
        document["description"] = guard.description
    document["interface"] = guard.interface
    document["implemented_by"] = guard.implemented_by
    if guard.config_schema is not None:
        document["config_schema"] = _json(guard.config_schema, f"the config_schema of the guard {guard.id!r}")
    if guard.limits is not None:
        limits = {key: value for key, value in (("timeout_seconds", guard.limits.timeout_seconds), ("network", guard.limits.network)) if value is not None}
        if limits:
            document["limits"] = limits
    if guard.on_indeterminate is not None:
        document["on_indeterminate"] = guard.on_indeterminate
    return document


def _lifecycle(lifecycle: Any, files: _Files, guards: _ServedGuards) -> str:
    """Write the served lifecycle as ``lifecycles/<id>.lifecycle.yaml``; its bare id, which the record names.

    The served transitions are already expanded (one ``from`` each) and carry every
    guard entry that applies, the type's added guards included.
    """
    states = [_state(state) for state in lifecycle.states]
    transitions: list[dict[str, Any]] = []
    for transition in lifecycle.transitions:
        edge: dict[str, Any] = {"from": transition.var_from, "to": transition.to}
        if transition.event != DEFAULT_EVENT:
            edge["event"] = transition.event
        if transition.guards:
            edge["guard"] = guards.entries(transition.guards, f"the lifecycle edge {transition.var_from} -> {transition.to}")
        # The edge's on_transition actions are recorded as authored, never executed (FR-016).
        if transition.actions:
            edge["on_transition"] = [_action(action, f"the lifecycle edge {transition.var_from} -> {transition.to}") for action in transition.actions]
        # The kind of authority taking the edge requires (ADR-0097 decision 2), a role token; absent when undeclared.
        if transition.authority is not None:
            edge["authority"] = transition.authority
        transitions.append(edge)
    document: dict[str, Any] = {"schema_version": _SERVED_DOCUMENT_SCHEMA, "id": lifecycle.id, "title": lifecycle.title}
    if lifecycle.description:
        document["description"] = lifecycle.description
    document.update({"initial": lifecycle.initial, "states": states, "transitions": transitions})
    files.add(
        f"{LIFECYCLES_DIRNAME}/{lifecycle.id}{LIFECYCLE_SUFFIX}",
        yaml.safe_dump(document, sort_keys=False, allow_unicode=True).encode("utf-8"),
        f"the lifecycle {lifecycle.id!r} of pack {lifecycle.pack!r}",
    )
    return str(lifecycle.id)


def _state(state: Any) -> dict[str, Any]:
    """A served lifecycle state in its authored form."""
    authored: dict[str, Any] = {"id": state.id, "title": state.title}
    if state.description:
        authored["description"] = state.description
    if state.terminal:
        authored["terminal"] = True
    if state.outcome is not None:
        authored["outcome"] = state.outcome
    if state.incorporation is not None:
        authored["incorporation"] = _value(state.incorporation, f"the incorporation of state {state.id!r}")
    return authored


def _action(action: Any, where: str) -> dict[str, Any]:
    """A served ``MissionLifecycleAction`` in its authored ``on_transition`` form; a shape outside the contract is a mismatch.

    ``executor_action`` keeps its config at the entry; a ``run`` names its asset ``<pack>::asset:<id>``
    with the config inside it; an ``emit`` names its event ``{namespace, type}``. The reader judges the result.
    """
    entry = _served_action(action, where)
    problem = action_problem(entry)
    if problem is not None:
        raise _NoAnswer(UnavailableCode.CONTRACT_MISMATCH, f"the service answered an action on {where} the definition reader refuses: {problem}")
    return entry


#: The one member each action kind carries (``MissionLifecycleAction``: each branch requires its own and forbids the others).
_ACTION_MEMBERS: dict[str, str] = {"executor_action": "executor_action", "run": "asset", "emit": "event"}


def _served_action(action: Any, where: str) -> dict[str, Any]:
    """The authored form of a served action; a kind without its member, or with another kind's member, is a mismatch."""
    kind = getattr(action, "kind", None)
    present = {member for member in _ACTION_MEMBERS.values() if getattr(action, member, None) not in (None, "")}
    if kind not in _ACTION_MEMBERS or present != {_ACTION_MEMBERS[kind]}:
        raise _NoAnswer(
            UnavailableCode.CONTRACT_MISMATCH,
            f"the service answered an action of kind {kind!r} on {where} carrying {sorted(present) or 'no member'}; "
            f"the contract gives that kind exactly its own member",
        )
    config = _json(action.config, f"the config of an action on {where}") if getattr(action, "config", None) is not None else None
    if kind == "executor_action":
        entry: dict[str, Any] = {"executor_action": action.executor_action}
        if config is not None:
            entry["config"] = config
        return entry
    if kind == "run":
        run: dict[str, Any] = {"asset": f"{action.asset.pack}::asset:{action.asset.id}"}
        if config is not None:
            run["config"] = config
        return {"run": run}
    if config is not None:
        raise _NoAnswer(UnavailableCode.CONTRACT_MISMATCH, f"the service answered an emit action on {where} with a config, which an emit does not take")
    return {"emit": {"namespace": action.event.namespace, "type": action.event.type}}


def _json(text: str, what: str) -> Any:
    """A JSON text the contract serves (a guard entry's config, a guard's config_schema), parsed; the reader judges its shape."""
    try:
        return json.loads(text)
    except ValueError as exc:
        raise _NoAnswer(UnavailableCode.CONTRACT_MISMATCH, f"the service answered {what} as text that is not JSON: {exc}") from exc


def _step(step: Any, files: _Files, guards: _ServedGuards) -> dict[str, Any]:
    entry: dict[str, Any] = {"id": step.id, "title": step.title}
    if step.description:
        entry["description"] = step.description
    if step.role:
        entry["role"] = step.role
    if step.model_tier is not None:
        # Advisory (Charter ADR-0080 decision 12): carried as served, not interpreted, as the reader carries it locally.
        entry["model_tier"] = _value(step.model_tier, f"the model tier of step {step.id!r}")
    entry["prompt_path"] = f"steps/{step.id}.prompt.md"
    files.add(entry["prompt_path"], (step.prompt or "").encode("utf-8"), f"step {step.id!r}'s prompt")
    if step.guidelines is not None:
        entry["guidelines_path"] = f"steps/{step.id}.guidelines.md"
        files.add(entry["guidelines_path"], step.guidelines.encode("utf-8"), f"step {step.id!r}'s guidelines")
    if step.expected_input_artifacts:
        entry["expected_input_artifacts"] = [_artifact(a) for a in step.expected_input_artifacts]
    if step.expected_output_artifacts:
        entry["expected_output_artifacts"] = [_artifact(a) for a in step.expected_output_artifacts]
    if step.substeps:
        entry["substeps"] = [s.to_dict() for s in step.substeps]
    if step.transitions is None and not step.on_demand:
        # The contract serves every step of `steps` its effective transitions; without them the step
        # would run as a straight line whatever the author declared.
        raise _NoAnswer(UnavailableCode.CONTRACT_MISMATCH, f"the service answered step {step.id!r} without its transitions")
    # An implicit transition is the reader's own default and is left out, unless it carries a guard: that is
    # recorded so the reader refuses it, never dropped.
    authored = [_transition(transition, guards, step.id) for transition in step.transitions or () if not transition.implicit or transition.guards]
    if authored:
        entry["transitions"] = authored
    if step.work_package_moves:
        entry["work_package_moves"] = [{"transition": {"from": move.var_from, "to": move.to}} for move in step.work_package_moves]
    if step.completes_when is not None:
        entry["completes_when"] = {"work_packages_in": list(step.completes_when.work_packages_in)}
    return entry


def _transition(transition: Any, guards: _ServedGuards, step_id: str) -> dict[str, Any]:
    """A served step transition in its authored form: ``to``, ``event`` unless it is the default, ``guard``.

    Charter serves ``next`` for a transition that states no event (ADR-0050 decision 8),
    which the reader takes as the plain success. Its guard entries are written as
    authored (``ref``, ``config``, ``blocking``), so the reader runs the ones a step
    transition may carry and refuses the rest rather than taking the transition unguarded.
    """
    entry: dict[str, Any] = {"to": transition.to}
    if transition.event != DEFAULT_EVENT:
        entry["event"] = transition.event
    if transition.guards:
        entry["guard"] = guards.entries(transition.guards, f"step {step_id!r}'s transition to {transition.to!r}")
    return entry
