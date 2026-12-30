"""How Core maps what an established Charter answers onto its three situations.

The Charter client is consumed, not owned, so it is replaced here by a small
module of the same surface. What is verified is Core's side of the boundary:
guidance is delivered complete with its provenance; an explicit refusal or an
authoritative "not in force" is a refusal; a contract mismatch, a transport
failure or a missing client is unavailability with its code; and a definition
Charter supplies is written so Core's executor reads it as it reads any other.
"""

from __future__ import annotations

from dataclasses import replace
import enum
import json
import sys
import types
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pydantic
import pytest
import urllib3

from openkitty_charter_client import models

from runtime.next.lifecycle_definition import (
    GuardNotApplicableToStepError,
    WorkPackageLifecycleMissingError,
)
from runtime.next.mission_definition import DEFINITION_SUFFIX, load_mission_definition, uncarried_assets
from specify_cli.core import charter_provider as cp
from specify_cli.core import governance_provider as gp

pytestmark = pytest.mark.unit


class _State(enum.Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"


@dataclass
class _Item:
    artifact_id: str
    kind: str = "directive"
    pack_id: str = "foundation"
    state: _State = _State.ACTIVE
    enforcement: str | None = "required"
    applies_through: str = "action"


@dataclass
class _Ref:
    kind: str
    artifact_id: str


@dataclass
class _Context:
    artifacts: list[_Item]
    activation_id: str = "proj"
    revision: str = "sha256:rev"
    governance_fingerprint: str = "fp1"
    inapplicable: list[Any] = field(default_factory=list)
    skipped: Any = field(default_factory=lambda: _skipped())


def _skipped(*not_in_force: _Ref) -> Any:
    """The answer's ``skipped`` report, naming the mission types that are not in force."""
    return types.SimpleNamespace(mission_type_not_in_force=list(not_in_force))


class _ApiException(Exception):
    def __init__(self, status: int, body: str = "") -> None:
        super().__init__(status)
        self.status = status
        self.body = body
        self.reason = "error"


@dataclass
class _Service:
    """What the fake service answers; each field is one read."""

    contract: str = "0.3.0"
    context: _Context | Exception = field(default_factory=lambda: _Context([_Item("DIRECTIVE_010"), _Item("tdd", kind="tactic", enforcement=None)]))
    mission_type_state: _State = _State.ACTIVE
    #: The revision each successive list read answers at; the last one repeats.
    listed_revisions: list[str] = field(default_factory=lambda: ["sha256:listed"])
    #: How many pages the in-force list takes; the mission type is on the last one.
    pages: int = 1
    source: str = "sha256:source"
    #: A definition read ("type", "step" or "skeleton") answered from another source.
    moved_source_at: str | None = None
    step_ids: tuple[str, ...] = ("specify", "plan", "retro")
    skeleton_path: str = "templates/spec-template.md"
    #: The requirement kinds the type declares (prefix, term, coverage).
    requirement_kinds: tuple[tuple[str, str, str], ...] = (
        ("FR", "term:spec-kitty-core/functional-requirement", "gated"),
        ("NFR", "term:spec-kitty-core/non-functional-requirement", "untracked"),
    )
    list_reads: int = 0
    #: The Mission Type the list puts in force (on its last page).
    in_force_id: str = "checks"
    #: The id the served definition carries; ``None`` serves the requested id (#8541).
    served_id: str | None = None
    #: The transitions each step serves (real client models); a step not named serves the implicit one.
    transitions: dict[str, list[Any] | None] = field(default_factory=dict)
    #: The work-package moves and completion condition each step serves.
    moves: dict[str, list[Any]] = field(default_factory=dict)
    completes: dict[str, Any] = field(default_factory=dict)
    #: The work-package lifecycle the type serves, and the guards it names.
    lifecycle: Any = None
    #: The advisory model tier each step serves (Charter ADR-0080).
    model_tiers: dict[str, Any] = field(default_factory=dict)
    guards: list[Any] = field(default_factory=list)
    #: The activation ``getActivation`` answers: its ``authoritySource`` uri (``None``: none named), or an error.
    authority_source: str | None | Exception = None


def _answer(service: _Service, read: str, data: Any) -> Any:
    source = "sha256:moved" if service.moved_source_at == read else service.source
    return types.SimpleNamespace(headers={"charter-source-fingerprint": source}, data=data)


class _EffectiveMissionTypesApi:
    """The mission-type reads: a definition of three steps (one on demand) and one skeleton."""

    service: _Service

    def __init__(self, client: object) -> None:
        pass

    def get_effective_mission_type_with_http_info(self, activation: str, mission_type: str, _request_timeout: object) -> Any:
        return _answer(self.service, "type", self._definition(mission_type))

    def get_effective_mission_step_with_http_info(self, activation: str, mission_type: str, step_id: str, _request_timeout: object) -> Any:
        return _answer(self.service, "step", self._step(step_id))

    def get_effective_mission_skeleton_with_http_info(self, activation: str, mission_type: str, name: str, _request_timeout: object) -> Any:
        return _answer(self.service, "skeleton", types.SimpleNamespace(path=self.service.skeleton_path, encoding="text", content="# Spec\n"))

    def _definition(self, mission_type: str) -> Any:
        artifact = lambda key, path, blocking, template=None: types.SimpleNamespace(  # noqa: E731
            artifact_key=key, path_pattern=path, blocking=blocking, artifact_class="output", template_path=template
        )
        steps = [types.SimpleNamespace(id=step_id) for step_id in self.service.step_ids]
        definition = types.SimpleNamespace(
            id=self.service.served_id or mission_type, schema_version="1.0", title="Checks", description="d", content=None,
            requires_substantive_spec=True, path_conventions=None, expected_output_artifacts=[artifact("output.report", "report.md", False)],
            steps=steps, skeletons=[types.SimpleNamespace(path=self.service.skeleton_path)],
            requirement_kinds=[types.SimpleNamespace(prefix=p, term=t, coverage=c) for p, t, c in self.service.requirement_kinds],
            work_package_lifecycle=self.service.lifecycle, guards=self.service.guards,
        )  # fmt: skip
        return types.SimpleNamespace(mission_type=definition, pack_id="foundation")

    def _step(self, step_id: str) -> Any:
        artifact = lambda key, path, template=None: types.SimpleNamespace(  # noqa: E731
            artifact_key=key, path_pattern=path, blocking=True, artifact_class="output", template_path=template
        )
        outputs = {"specify": [artifact("input.spec.main", "spec.md", "templates/spec-template.md")], "plan": [artifact("output.plan.main", "plan.md")]}
        return types.SimpleNamespace(
            id=step_id, title=step_id.title(), description=None, role=None, on_demand=step_id == "retro",
            prompt=f"PROMPT-{step_id}", guidelines="GUIDE" if step_id == "specify" else None,
            expected_input_artifacts=[], expected_output_artifacts=outputs.get(step_id, []), substeps=[],
            transitions=None if step_id == "retro" else self.service.transitions.get(step_id, [_implicit(self.service.step_ids, step_id)]),
            work_package_moves=self.service.moves.get(step_id), completes_when=self.service.completes.get(step_id),
            model_tier=self.service.model_tiers.get(step_id),
        )  # fmt: skip


def _implicit(step_ids: tuple[str, ...], step_id: str) -> Any:
    """The one transition Charter serves for a step that authors none (ADR-0050 decision 9)."""
    listed = [s for s in step_ids if s != "retro"]
    index = listed.index(step_id)
    return models.MissionStepTransition(to=listed[index + 1] if index + 1 < len(listed) else "end", event="next", guards=[], implicit=True)


def _authored(to: str, event: str = "next", guards: tuple[Any, ...] = ()) -> Any:
    return models.MissionStepTransition(to=to, event=event, guards=list(guards), implicit=False)


def _guard_entry(source_kind: str = "mission_type") -> Any:
    return models.MissionGuardEntry(
        guard="evidence-present", pack="xbase", blocking=True, source=models.MissionGuardSource(kind=source_kind, pack="xdefs", id="checks")
    )


def _client_module(service: _Service, version: str = "0.3.0") -> types.ModuleType:
    module = types.ModuleType("openkitty_charter_client")
    module.__version__ = version  # type: ignore[attr-defined]
    module.exceptions = types.SimpleNamespace(ApiException=_ApiException)  # type: ignore[attr-defined]

    def answer(value: Any) -> Any:
        if isinstance(value, Exception):
            raise value
        return value

    class Configuration:
        def __init__(self, host: str, access_token: str | None, retries: object, proxy: str | None = None) -> None:
            assert retries is False, "transport retries stay off"
            self.host = host

    class ApiClient:
        def __init__(self, configuration: Configuration) -> None:
            self.configuration = configuration

    class ServiceApi:
        def __init__(self, client: ApiClient) -> None:
            pass

        def get_service_info(self, _request_timeout: object) -> Any:
            assert _request_timeout == cp.REQUEST_TIMEOUT
            return types.SimpleNamespace(contract_version=service.contract)

    class ActivationApi:
        def __init__(self, client: ApiClient) -> None:
            pass

        def get_effective_action_context(self, activation: str, mission_type: str, action: str, _request_timeout: object) -> Any:
            return answer(service.context)

        def get_effective_consultation_context(self, activation: str, _request_timeout: object) -> Any:
            return answer(service.context)

        def get_activation(self, activation: str, _request_timeout: object) -> Any:
            answer(service.authority_source)
            document: dict[str, Any] = {
                "activationId": activation, "revision": "sha256:" + "a" * 64,
                "config": {"schemaVersion": 2, "packs": [{"packId": "foundation"}]}, "_links": {},
            }  # fmt: skip
            if service.authority_source is not None:
                document["config"]["authoritySource"] = {"uri": service.authority_source}
            from openkitty_charter_client.models.activation import Activation

            return Activation.from_dict(document)

        def list_effective_artifacts_with_http_info(
            self, activation: str, *, kind: str, state: str, page_size: int, _request_timeout: object, page_cursor: str | None = None
        ) -> Any:
            assert (kind, state) == ("mission_type", "active")
            revision = service.listed_revisions[min(service.list_reads, len(service.listed_revisions) - 1)]
            service.list_reads += 1
            number = int(page_cursor or 1)
            last = number >= service.pages
            active = last and service.mission_type_state is _State.ACTIVE
            page = types.SimpleNamespace(
                revision=revision, governance_fingerprint="fp-listed",
                items=[types.SimpleNamespace(artifact_id=service.in_force_id if active else f"other-{number}", pack_id="foundation")],
                page_info=types.SimpleNamespace(has_next_page=not last, next_page_cursor=None if last else str(number + 1)),
            )  # fmt: skip
            return types.SimpleNamespace(headers={"Charter-Source-Fingerprint": service.source}, data=page)

    for cls in (Configuration, ApiClient, ServiceApi, ActivationApi):
        setattr(module, cls.__name__, cls)
    module.EffectiveMissionTypesApi = type("EffectiveMissionTypesApi", (_EffectiveMissionTypesApi,), {"service": service})  # type: ignore[attr-defined]
    module.ActivatableKind = str  # type: ignore[attr-defined]
    module.EffectiveArtifactState = str  # type: ignore[attr-defined]
    return module


@pytest.fixture
def established(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> gp.Established:
    monkeypatch.setenv(cp.URL_ENV, "http://127.0.0.1:18080")
    return gp.Established(pointer=gp.Pointer(activation_id="proj", revision="r1", on_unavailable="report"))


def _install(monkeypatch: pytest.MonkeyPatch, service: _Service, version: str = "0.3.0") -> None:
    monkeypatch.setitem(sys.modules, "openkitty_charter_client", _client_module(service, version))


def test_guidance_is_delivered_complete_with_its_provenance(established: gp.Established, monkeypatch: pytest.MonkeyPatch) -> None:
    _install(monkeypatch, _Service())

    guidance = cp.consult(established, mission_type="software-dev", action="implement")

    assert isinstance(guidance, gp.Answered)
    assert (guidance.revision, guidance.governance_fingerprint) == ("sha256:rev", "fp1")
    assert guidance.text.splitlines() == [
        "2 item(s) in force for software-dev/implement:",
        "- directive DIRECTIVE_010 [required] (foundation, through action)",
        "- tactic tdd (foundation, through action)",
    ]


def test_an_item_marked_inapplicable_stays_listed_and_is_marked(established: gp.Established, monkeypatch: pytest.MonkeyPatch) -> None:
    # Charter's index of inapplicable items points into artifacts: they stay in force and in the list (D4).
    context = _Context([_Item("DIRECTIVE_010"), _Item("tdd", kind="tactic", enforcement=None)], inapplicable=[_Ref("tactic", "tdd")])
    _install(monkeypatch, _Service(context=context))

    guidance = cp.consult(established, mission_type="software-dev", action="implement")

    assert isinstance(guidance, gp.Answered)
    assert guidance.text.splitlines() == [
        "2 item(s) in force for software-dev/implement, 1 of them marked inapplicable in this environment:",
        "- directive DIRECTIVE_010 [required] (foundation, through action)",
        "- tactic tdd (foundation, through action) - inapplicable in this environment",
    ]


def test_nothing_in_force_is_an_authoritative_nothing_applies(established: gp.Established, monkeypatch: pytest.MonkeyPatch) -> None:
    _install(monkeypatch, _Service(context=_Context([_Item("x", state=_State.INACTIVE)])))

    assert isinstance(cp.consult(established, mission_type="software-dev", action="implement"), gp.NothingApplies)


def test_a_mission_type_not_in_force_is_a_refusal_not_unavailability(established: gp.Established, monkeypatch: pytest.MonkeyPatch) -> None:
    _install(monkeypatch, _Service(context=_Context([], skipped=_skipped(_Ref("mission_type", "qa")))))

    guidance = cp.consult(established, mission_type="qa", action="implement")

    assert isinstance(guidance, gp.ProviderRefused)
    assert guidance.code == cp.MISSION_TYPE_NOT_IN_FORCE


def test_an_error_answer_keeps_the_providers_code(established: gp.Established, monkeypatch: pytest.MonkeyPatch) -> None:
    _install(monkeypatch, _Service(context=_ApiException(404, '{"title": "Not found", "detail": "no such activation", "code": "activation_not_found"}')))

    guidance = cp.consult(established, mission_type="software-dev", action="implement")

    assert guidance == gp.ProviderRefused("proj", "CHARTER_ACTIVATION_NOT_FOUND", "no such activation")


def _malformed_answer() -> pydantic.ValidationError:
    try:
        pydantic.TypeAdapter(int).validate_python("not a number")
    except pydantic.ValidationError as exc:
        return exc
    raise AssertionError("expected a validation error")


@pytest.mark.parametrize("status", [401, 403, 409, 422])
def test_every_other_error_answer_from_a_reachable_provider_is_a_refusal(established: gp.Established, monkeypatch: pytest.MonkeyPatch, status: int) -> None:
    _install(monkeypatch, _Service(context=_ApiException(status, "{}")))

    guidance = cp.consult(established, mission_type="software-dev", action="implement")

    assert guidance == gp.ProviderRefused("proj", "CHARTER_REFUSED", "error")


@pytest.mark.parametrize(
    "failure",
    [_ApiException(503, "{}"), _ApiException(429, "{}"), _ApiException(408, "{}"), urllib3.exceptions.ProtocolError("Connection aborted.")],
    ids=["server-error", "rate-limited", "request-timeout", "transport"],
)
def test_no_answer_is_unavailability(established: gp.Established, monkeypatch: pytest.MonkeyPatch, failure: Exception) -> None:
    _install(monkeypatch, _Service(context=failure))

    guidance = cp.consult(established, mission_type="software-dev", action="implement")

    assert isinstance(guidance, gp.Unavailable)
    assert guidance.code is gp.UnavailableCode.NO_ANSWER
    assert guidance.on_unavailable == "report"


def test_an_answer_outside_the_contract_is_a_contract_mismatch(established: gp.Established, monkeypatch: pytest.MonkeyPatch) -> None:
    _install(monkeypatch, _Service(context=_malformed_answer()))

    guidance = cp.consult(established, mission_type="software-dev", action="implement")

    assert isinstance(guidance, gp.Unavailable)
    assert guidance.code is gp.UnavailableCode.CONTRACT_MISMATCH


def test_a_defect_in_the_caller_is_neither_an_answer_nor_unavailability(established: gp.Established, monkeypatch: pytest.MonkeyPatch) -> None:
    _install(monkeypatch, _Service(context=TypeError("unexpected keyword argument")))

    with pytest.raises(TypeError, match="unexpected keyword argument"):
        cp.consult(established, mission_type="software-dev", action="implement")


def test_a_service_on_another_contract_is_not_read(established: gp.Established, monkeypatch: pytest.MonkeyPatch) -> None:
    _install(monkeypatch, _Service(contract="0.2.0", context=AssertionError("read after a failed handshake")))

    guidance = cp.consult(established, mission_type="software-dev", action="implement")

    assert isinstance(guidance, gp.Unavailable)
    assert guidance.code is gp.UnavailableCode.CONTRACT_MISMATCH


@pytest.mark.parametrize("served", ["0.3.0-rc.1", "0.3.1-rc.1"])
def test_a_prerelease_contract_on_the_same_minor_is_not_read(established: gp.Established, monkeypatch: pytest.MonkeyPatch, served: str) -> None:
    # A prerelease is outside Charter's promise that a patch release never breaks the contract
    # (0.2.0 added a lifecycle state's incorporation after 0.2.0-rc.13).
    _install(monkeypatch, _Service(contract=served, context=AssertionError("read after a failed handshake")))

    guidance = cp.consult(established, mission_type="software-dev", action="implement")

    assert isinstance(guidance, gp.Unavailable)
    assert guidance.code is gp.UnavailableCode.CONTRACT_MISMATCH
    assert served in guidance.detail
    assert "reads contract 0.3.0 " in guidance.detail


@pytest.mark.parametrize("served", ["0.3.0", "0.3.7"])
def test_every_final_release_of_the_clients_minor_is_read(established: gp.Established, monkeypatch: pytest.MonkeyPatch, served: str) -> None:
    _install(monkeypatch, _Service(contract=served))

    guidance = cp.consult(established, mission_type="software-dev", action="implement")

    assert not isinstance(guidance, gp.Unavailable)


@pytest.mark.parametrize("served", ["0.2.0", "0.4.0", "1.0.0", "not-a-version"])
def test_another_minor_or_major_is_not_read(established: gp.Established, monkeypatch: pytest.MonkeyPatch, served: str) -> None:
    _install(monkeypatch, _Service(contract=served, context=AssertionError("read after a failed handshake")))

    guidance = cp.consult(established, mission_type="software-dev", action="implement")

    assert isinstance(guidance, gp.Unavailable)
    assert guidance.code is gp.UnavailableCode.CONTRACT_MISMATCH


def test_no_endpoint_is_unavailability_not_absence(established: gp.Established, monkeypatch: pytest.MonkeyPatch) -> None:
    _install(monkeypatch, _Service())
    monkeypatch.delenv(cp.URL_ENV)

    guidance = cp.consult(established, mission_type=None, action=None)

    assert isinstance(guidance, gp.Unavailable)
    assert guidance.code is gp.UnavailableCode.NOT_CONFIGURED


def test_without_the_client_the_provider_is_unavailable(established: gp.Established, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "openkitty_charter_client", None)

    guidance = cp.consult(established, mission_type=None, action=None)

    assert isinstance(guidance, gp.Unavailable)
    assert guidance.code is gp.UnavailableCode.CLIENT_MISSING


def test_a_supplied_definition_reads_as_the_executor_reads_any(established: gp.Established, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _install(monkeypatch, _Service())

    recorded = cp.obtain_definition(established, "checks", tmp_path / "def")

    assert isinstance(recorded, cp.RecordedDefinition)
    assert (recorded.activation, recorded.pack_id) == ("proj", "foundation")
    definition = load_mission_definition(recorded.directory)
    assert [step.id for step in definition.steps] == ["specify", "plan"]
    assert [step.id for step in definition.on_demand_steps] == ["retro"]
    assert definition.step("specify").prompt == "PROMPT-specify"
    assert definition.step("specify").guidelines == "GUIDE"
    assert definition.blocking_outputs("plan") == {"plan.md"}
    assert definition.spec_template().read_text(encoding="utf-8") == "# Spec\n"


@pytest.mark.parametrize(
    "declared",
    [
        (("FR", "term:spec-kitty-core/functional-requirement", "gated"), ("NFR", "term:spec-kitty-core/non-functional-requirement", "untracked")),
        (),
    ],
    ids=["declared", "none"],
)
def test_the_recorded_definition_carries_the_requirement_kinds_charter_serves(
    established: gp.Established, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, declared: tuple[tuple[str, str, str], ...]
) -> None:
    # Charter ADR-0092: the type declares its kinds; none declared means none, never a default set.
    _install(monkeypatch, _Service(requirement_kinds=declared))

    recorded = cp.obtain_definition(established, "checks", tmp_path / "def")

    assert isinstance(recorded, cp.RecordedDefinition)
    definition = load_mission_definition(recorded.directory)
    assert [(kind.prefix, kind.term, kind.coverage) for kind in definition.requirement_kinds] == list(declared)
    # A type that declares none records no key at all (ADR-0092 decision 3), never an empty list.
    recorded_text = "".join(path.read_text(encoding="utf-8") for path in recorded.directory.iterdir() if path.is_file())
    assert ("requirement_kinds" in recorded_text) == bool(declared)


def test_the_recorded_definition_keeps_the_step_transitions_charter_serves(established: gp.Established, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    # #8524: a back-edge Charter serves is the decision the author made; recorded, it runs as authored.
    transitions = {"plan": [_authored("specify", "more_evidence"), _authored("end")]}
    _install(monkeypatch, _Service(transitions=transitions))

    recorded = cp.obtain_definition(established, "checks", tmp_path / "def")

    assert isinstance(recorded, cp.RecordedDefinition)
    definition = load_mission_definition(recorded.directory)
    assert [(t.to, t.event) for t in definition.transitions_from("plan")] == [("specify", "more_evidence"), ("end", None)]
    # A step that authors none is served its implicit transition; it is recorded as authored, with none.
    assert [(t.to, t.event) for t in definition.transitions_from("specify")] == [("plan", None)]
    assert "transitions" not in next(s for s in _recorded(recorded)["steps"] if s["id"] == "specify")


def test_a_step_served_without_its_transitions_is_a_contract_mismatch(established: gp.Established, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    # The contract serves every step of `steps` its transitions; recording none would run it as a straight line.
    _install(monkeypatch, _Service(transitions={"plan": None}))

    result = cp.obtain_definition(established, "checks", tmp_path / "def")

    assert isinstance(result, gp.Unavailable)
    assert result.code is gp.UnavailableCode.CONTRACT_MISMATCH
    assert not (tmp_path / "def").exists()


def test_the_advisory_model_tier_is_carried_as_served(established: gp.Established, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    # Operator ruling 2026-12-24: model_tier is carried on both routes, never dropped and never refused.
    _install(monkeypatch, _Service(model_tiers={"plan": models.CostTier.LOW}))

    recorded = cp.obtain_definition(established, "checks", tmp_path / "def")

    assert isinstance(recorded, cp.RecordedDefinition)
    load_mission_definition(recorded.directory)
    steps = {step["id"]: step for step in _recorded(recorded)["steps"]}
    assert steps["plan"]["model_tier"] == "low"
    assert "model_tier" not in steps["specify"]


def _recorded(recorded: cp.RecordedDefinition) -> dict[str, Any]:
    import yaml

    return yaml.safe_load((recorded.directory / f"checks{DEFINITION_SUFFIX}").read_text(encoding="utf-8"))


def _lifecycle() -> Any:
    """research-inquiry's lifecycle as Charter serves it: states Events 12 cannot record (spec C-005)."""
    state = lambda sid, terminal=False: models.MissionLifecycleState(id=sid, title=sid, terminal=terminal)  # noqa: E731
    return models.MissionWorkPackageLifecycle(
        ref="research-inquiry", pack="xbase", id="research-inquiry", title="Inquiry", initial="proposed",
        states=[state("proposed"), state("investigating"), state("accepted", terminal=True)],
        transitions=[models.MissionLifecycleTransition(var_from="proposed", to="investigating", event="next", guards=[], actions=[])],
    )  # fmt: skip


#: The Open Packs foundation pack WP01 pins as a test fact: its work-package lifecycle and guards, as authored.
_FOUNDATION = Path(__file__).resolve().parents[1] / "next" / "fixtures" / "lifecycles" / "foundation"


def _served_entry(ref: str, pack: str = "foundation", config: dict[str, Any] | None = None, blocking: bool = True) -> Any:
    source = models.MissionGuardSource(kind="lifecycle", pack=pack, id="work-package")
    return models.MissionGuardEntry(guard=ref, pack=pack, config=json.dumps(config) if config is not None else None, blocking=blocking, source=source)


def _served_guard(document: dict[str, Any], pack: str = "foundation") -> Any:
    """A guard file as Charter serves it: its config schema as JSON text."""
    served = {key: value for key, value in document.items() if key not in ("schema_version", "config_schema", "implemented_by", "on_indeterminate")}
    served.update(pack=pack, implementedBy=document["implemented_by"], _links={})
    if "config_schema" in document:
        served["configSchema"] = json.dumps(document["config_schema"])
    if "on_indeterminate" in document:
        served["onIndeterminate"] = document["on_indeterminate"]
    return models.MissionGuard.from_dict(served)


def _served_foundation() -> dict[str, Any]:
    """The foundation work-package lifecycle and its guards as Charter rc.12 resolves them: every edge expanded."""
    import yaml

    authored = yaml.safe_load((_FOUNDATION / "lifecycles" / "work-package.lifecycle.yaml").read_text(encoding="utf-8"))
    transitions = [
        models.MissionLifecycleTransition(
            var_from=source,
            to=item["to"],
            event=item.get("event", "next"),
            guards=[_served_entry(entry["ref"], config=entry.get("config")) for entry in item.get("guard", [])],
            actions=[],
            authority=item.get("authority"),
        )
        for item in authored["transitions"]
        for source in ([item["from"]] if isinstance(item["from"], str) else item["from"])
    ]
    states = [
        models.MissionLifecycleState(id=state["id"], title=state["title"], description=state.get("description"), terminal=state.get("terminal", False))
        for state in authored["states"]
    ]
    lifecycle = models.MissionWorkPackageLifecycle(
        ref="work-package", pack="foundation", id="work-package", title=authored["title"], description=authored["description"],
        initial=authored["initial"], states=states, transitions=transitions,
    )  # fmt: skip
    guards = [_served_guard(yaml.safe_load(path.read_text(encoding="utf-8"))) for path in sorted((_FOUNDATION / "guards").glob("*.guard.yaml"))]
    return {"lifecycle": lifecycle, "guards": guards}


def _authored_foundation(tmp_path: Path) -> Any:
    """The same lifecycle read by the one reader from the pack's own files: what the served copy must reload as."""
    import shutil

    directory = tmp_path / "authored" / "software-dev"
    shutil.copytree(_FOUNDATION / "missions" / "software-dev", directory)
    shutil.copytree(_FOUNDATION / "lifecycles", directory / "lifecycles")
    shutil.copytree(_FOUNDATION / "guards", directory / "guards")
    return load_mission_definition(directory)


def _served_foundation_state(state_id: str, change: Callable[[Any], Any]) -> dict[str, Any]:
    """The served foundation lifecycle with one state changed."""
    foundation = _served_foundation()
    states = [change(state) if state.id == state_id else state for state in foundation["lifecycle"].states]
    foundation["lifecycle"] = foundation["lifecycle"].model_copy(update={"states": states})
    return foundation


def test_a_states_declared_exclusion_from_incorporation_is_recorded(established: gp.Established, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    excluding = lambda state: models.MissionLifecycleState.from_dict({**state.to_dict(), "incorporation": "excluded"})  # noqa: E731
    _install(monkeypatch, _Service(**_served_foundation_state("canceled", excluding)))

    recorded = cp.obtain_definition(established, "checks", tmp_path / "def")

    assert isinstance(recorded, cp.RecordedDefinition)
    lifecycle = load_mission_definition(recorded.directory).lifecycle
    assert lifecycle is not None
    assert {state.id for state in lifecycle.states if state.excludes_incorporation} == {"canceled"}


def test_a_state_field_core_does_not_know_is_refused_not_dropped(established: gp.Established, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    class Later(models.MissionLifecycleState):
        """The state of a later contract, with a field this Core was not written for."""

        retention: str = "keep"

    _install(monkeypatch, _Service(**_served_foundation_state("canceled", lambda state: Later(**dict(state)))))

    refused = cp.obtain_definition(established, "checks", tmp_path / "def")

    assert isinstance(refused, cp.Unrecordable)
    assert refused.code == cp.DEFINITION_UNRECORDABLE
    assert "'canceled'" in refused.detail and "retention" in refused.detail
    assert not (tmp_path / "def").exists()


def test_a_served_lifecycle_and_its_guards_are_recorded_and_reload_as_served(established: gp.Established, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    # FR-001: the record is self-contained. Charter's resolved lifecycle and guards are written as authored
    # files, and the one reader loads them exactly as it loads the pack's own copy.
    review_ref = models.MissionStepTransition(to="end", event="next", guards=[_served_entry("review-ref")], implicit=False)
    served = _Service(
        **_served_foundation(),
        moves={"plan": [models.MissionWorkPackageMove(var_from="planned", to="claimed")]},
        completes={"plan": models.MissionCompletesWhen(work_packages_in=["for_review", "in_review"])},
        transitions={"plan": [review_ref]},
    )
    _install(monkeypatch, served)

    recorded = cp.obtain_definition(established, "checks", tmp_path / "def")

    assert isinstance(recorded, cp.RecordedDefinition)
    assert recorded.lifecycle_pack == "foundation"
    definition = load_mission_definition(recorded.directory)
    authored = _authored_foundation(tmp_path)
    assert definition.lifecycle is not None and authored.lifecycle is not None
    assert replace(definition.lifecycle, steps=()) == replace(authored.lifecycle, steps=())
    plan = definition.step("plan")
    assert plan is not None
    assert (plan.work_package_moves, plan.completes_when) == ((("planned", "claimed"),), ("for_review", "in_review"))
    assert [(t.to, [g.ref for g in t.guards]) for t in plan.transitions] == [("end", ["review-ref"])]
    # One consistent form: every reference in the record is a bare id, and the lifecycle adds no guard of its own.
    assert _recorded(recorded)["work_package_lifecycle"] == {"lifecycle": "work-package"}
    assert {path.name for path in (recorded.directory / "guards").iterdir()} == {path.name for path in (_FOUNDATION / "guards").iterdir()}


def test_a_served_guard_config_is_recorded_as_its_authored_tree(established: gp.Established, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    # The contract carries a config and a config schema as JSON text; the record holds the trees, and the reader checks one against the other.
    foundation = _served_foundation()
    schema = {"type": "object", "properties": {"minimum": {"type": "integer"}}, "additionalProperties": False}
    foundation["guards"] = [
        _served_guard({**g.to_dict(), "implemented_by": g.implemented_by, "config_schema": schema}) if g.id == "implementation-ready" else g
        for g in foundation["guards"]
    ]
    for transition in foundation["lifecycle"].transitions:
        if (transition.var_from, transition.to) == ("in_progress", "for_review"):
            transition.guards[0] = _served_entry("implementation-ready", config={"minimum": 2}, blocking=False)
    _install(monkeypatch, _Service(**foundation))

    recorded = cp.obtain_definition(established, "checks", tmp_path / "def")

    assert isinstance(recorded, cp.RecordedDefinition)
    lifecycle = load_mission_definition(recorded.directory).lifecycle
    assert lifecycle is not None
    entry = lifecycle.edges[("in_progress", "for_review")].guards[0]
    assert (entry.ref, dict(entry.config), entry.blocking) == ("implementation-ready", {"minimum": 2}, False)
    assert lifecycle.guards["implementation-ready"].config_schema == schema


def _asset_guard(guard_id: str) -> Any:
    return _served_guard({"id": guard_id, "title": guard_id, "interface": "guard/1", "implemented_by": f"asset:{guard_id}.py"}, pack="xbase")


def _builtin_guard(guard_id: str) -> Any:
    return _served_guard({"id": guard_id, "title": guard_id, "interface": "guard/1", "implemented_by": f"builtin:{guard_id}"}, pack="xbase")


@pytest.mark.parametrize(
    ("served", "refusal", "named"),
    [
        ({"moves": {"plan": [models.MissionWorkPackageMove(var_from="proposed", to="investigating")]}}, WorkPackageLifecycleMissingError, "'work_package_moves'"),
        ({"completes": {"plan": models.MissionCompletesWhen(work_packages_in=["accepted"])}}, WorkPackageLifecycleMissingError, "'completes_when'"),
        (
            {
                "transitions": {"plan": [models.MissionStepTransition(to="end", event="next", guards=[_served_entry("dependency-ready", "xbase")], implicit=True)]},
                "guards": [_builtin_guard("dependency-ready")],
            },
            GuardNotApplicableToStepError,
            "'dependency-ready'",
        ),
    ],
    ids=["moves", "completes-when", "implicit-transition-guard"],
)
def test_what_core_cannot_execute_is_refused_by_name_as_local_supply_is(
    established: gp.Established, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, served: dict[str, Any], refusal: type[Exception], named: str
) -> None:
    # #8524, FR-002: never record a different definition from the one Charter put in force. The recorded copy
    # carries what was served, so the one reader refuses it with the code a locally supplied copy gets.
    _install(monkeypatch, _Service(**served))

    recorded = cp.obtain_definition(established, "checks", tmp_path / "def")

    assert isinstance(recorded, cp.RecordedDefinition)
    with pytest.raises(refusal, match=named) as refused:
        load_mission_definition(recorded.directory)
    # A governed project cannot supply a definition locally, so no refusal on this route points there.
    assert "mission-type add" not in str(refused.value)


class _AssetsApi:
    """The pack asset reads, answering what ``answers`` names for the asset read and the payload read (and ``<read>_fingerprint``)."""

    answers: dict[str, Any] = {}

    def __init__(self, client: object) -> None:
        pass

    def _answer(self, read: str, default: Any) -> Any:
        value = self.answers.get(read, default)
        if isinstance(value, Exception):
            raise value
        fingerprint = self.answers.get(f"{read}_fingerprint", "sha256:source")
        return types.SimpleNamespace(headers={"Charter-Source-Fingerprint": fingerprint}, data=value)

    def get_pack_asset_with_http_info(self, pack: str, asset_id: str, _request_timeout: object) -> Any:
        return self._answer("asset", types.SimpleNamespace(asset=_served_asset(asset_id, entry=asset_id)))

    def get_pack_asset_payload_with_http_info(self, pack: str, asset_id: str, _request_timeout: object) -> Any:
        return self._answer("payload", b"print('ok')\n")


def _install_assets(monkeypatch: pytest.MonkeyPatch, service: _Service, answers: dict[str, Any]) -> None:
    module = _client_module(service)
    module.AssetsApi = type("AssetsApi", (_AssetsApi,), {"answers": answers})  # type: ignore[attr-defined]  # a bare ModuleType stub
    monkeypatch.setitem(sys.modules, "openkitty_charter_client", module)


def _served_asset(asset_id: str, *, entry: str | None) -> Any:
    """An asset read's ``asset``, shaped as the client's model (whose id grammar this guard's ``asset:<id>.py`` does not meet)."""
    executable = None if entry is None else types.SimpleNamespace(runtime="python", min_version="3.11", entry=entry, args=[])
    return types.SimpleNamespace(id=asset_id, mime="text/x-python", path=asset_id, title=None, executable=executable)


def _unrunnable(entry: str | None) -> Any:
    return types.SimpleNamespace(asset=_served_asset("evidence-present.py", entry=entry))


def _asset_service() -> _Service:
    return _Service(transitions={"plan": [_authored("end", guards=(_guard_entry(),))]}, guards=[_asset_guard("evidence-present")])


def _names_the_guard_and_asset(detail: str) -> bool:
    return "'evidence-present'" in detail and "'evidence-present.py'" in detail and "'xbase'" in detail


@pytest.mark.parametrize(
    ("answers", "cause"),
    [
        ({"asset": types.SimpleNamespace(asset=None)}, "the asset read carries no asset"),
        ({"asset": _unrunnable(None)}, "it declares no executable"),
        ({"asset": _unrunnable("other.py")}, "runs 'other.py', not its own payload"),
    ],
    ids=["no-asset", "no-executable", "foreign-entry"],
)
def test_a_served_asset_guard_whose_asset_cannot_run_as_served_refuses_the_definition_by_name_and_writes_nothing(
    established: gp.Established, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, answers: dict[str, Any], cause: str
) -> None:
    # FR-006: a missing asset is unavailable and refuses. Recording the definition without it would leave a guard
    # that never runs, which a guard's ``on_indeterminate: pass`` would then admit at the move.
    _install_assets(monkeypatch, _asset_service(), answers)
    destination = tmp_path / "def"

    refused = cp.obtain_definition(established, "checks", destination)

    assert isinstance(refused, cp.Unrecordable)
    assert refused.code == cp.GUARD_ASSET_UNAVAILABLE == "CHARTER_GUARD_ASSET_UNAVAILABLE"
    assert _names_the_guard_and_asset(refused.detail)
    assert cause in refused.detail
    assert not destination.exists() or not any(destination.iterdir())


@pytest.mark.parametrize(
    "answers",
    [
        {"asset": _ApiException(503, "down")},
        {"asset": urllib3.exceptions.ProtocolError("Connection aborted.")},
        {"payload": _ApiException(503, "down")},
    ],
    ids=["asset-503", "asset-unreachable", "payload-503"],
)
def test_an_asset_read_charter_does_not_answer_is_unavailable_so_the_create_asks_again(
    established: gp.Established, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, answers: dict[str, Any]
) -> None:
    # A transient no-answer on the asset reads is what it is on the definition reads: ask again, not a content fault.
    _install_assets(monkeypatch, _asset_service(), answers)
    destination = tmp_path / "def"

    result = cp.obtain_definition(established, "checks", destination)

    assert isinstance(result, gp.Unavailable)
    assert result.code is gp.UnavailableCode.NO_ANSWER
    assert _names_the_guard_and_asset(result.detail)
    assert not destination.exists() or not any(destination.iterdir())


@pytest.mark.parametrize("read", ["asset", "payload"])
def test_an_asset_read_charter_refuses_is_its_refusal_as_a_definition_read_refusal_is(
    established: gp.Established, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, read: str
) -> None:
    _install_assets(monkeypatch, _asset_service(), {read: _ApiException(404, json.dumps({"code": "artifact_not_found", "detail": "no such asset"}))})
    destination = tmp_path / "def"

    result = cp.obtain_definition(established, "checks", destination)

    assert isinstance(result, gp.ProviderRefused)
    assert result.code == "CHARTER_ARTIFACT_NOT_FOUND"
    assert _names_the_guard_and_asset(result.detail) and "no such asset" in result.detail
    assert not destination.exists() or not any(destination.iterdir())


def test_an_asset_read_at_another_source_fingerprint_asks_again_before_its_content_is_judged(
    established: gp.Established, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # The packs changed between the definition read and the asset read: what the asset read says is not the
    # definition's asset, so its missing executable is not reported as the definition's fault.
    _install_assets(monkeypatch, _asset_service(), {"asset": _unrunnable(None), "asset_fingerprint": "sha256:changed"})
    destination = tmp_path / "def"

    result = cp.obtain_definition(established, "checks", destination)

    assert isinstance(result, gp.Unavailable)
    assert result.code is gp.UnavailableCode.NO_ANSWER
    assert "packs changed" in result.detail
    assert not destination.exists() or not any(destination.iterdir())


def test_a_served_asset_guard_whose_asset_is_served_whole_is_recorded_with_it(established: gp.Established, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _install_assets(monkeypatch, _asset_service(), {})

    recorded = cp.obtain_definition(established, "checks", tmp_path / "def")

    assert isinstance(recorded, cp.RecordedDefinition)
    definition = load_mission_definition(recorded.directory)
    assert definition.guards["evidence-present"].asset == "evidence-present.py"
    assert not uncarried_assets(definition)


def test_a_guard_entry_naming_a_guard_the_type_does_not_serve_is_a_contract_mismatch(
    established: gp.Established, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # Recorded, the reference would resolve to no file; the answer is incomplete, and nothing is written.
    _install(monkeypatch, _Service(transitions={"plan": [_authored("end", guards=(_guard_entry(),))]}))

    result = cp.obtain_definition(established, "checks", tmp_path / "def")

    assert isinstance(result, gp.Unavailable)
    assert result.code is gp.UnavailableCode.CONTRACT_MISMATCH
    assert "'evidence-present'" in result.detail
    assert not (tmp_path / "def").exists()


def test_two_served_guards_of_one_id_are_not_recorded(established: gp.Established, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    # The record names guards by bare id, one file each; which of two packs' guards is meant could not be told.
    foundation = _served_foundation()
    foundation["guards"].append(_builtin_guard("review-ref"))
    _install(monkeypatch, _Service(**foundation))

    result = cp.obtain_definition(established, "checks", tmp_path / "def")

    assert isinstance(result, cp.Unrecordable)
    assert "review-ref" in result.detail
    assert not (tmp_path / "def").exists()


def test_a_definition_not_in_force_is_refused(established: gp.Established, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _install(monkeypatch, _Service(mission_type_state=_State.INACTIVE))

    result = cp.obtain_definition(established, "checks", tmp_path / "def")

    assert isinstance(result, gp.ProviderRefused)
    assert result.code == cp.MISSION_TYPE_NOT_IN_FORCE
    assert not (tmp_path / "def").exists()


def test_the_recorded_revision_is_the_one_the_definition_was_read_at(established: gp.Established, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The revision comes from the in-force read made with the definition reads, not from another read."""
    _install(monkeypatch, _Service(context=_Context([], revision="sha256:a-later-consultation")))

    recorded = cp.obtain_definition(established, "checks", tmp_path / "def")

    assert isinstance(recorded, cp.RecordedDefinition)
    assert (recorded.revision, recorded.governance_fingerprint, recorded.source_fingerprint) == ("sha256:listed", "fp-listed", "sha256:source")


def test_a_mission_type_on_a_later_page_is_in_force(established: gp.Established, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _install(monkeypatch, _Service(pages=3))

    assert isinstance(cp.obtain_definition(established, "checks", tmp_path / "def"), cp.RecordedDefinition)


@pytest.mark.parametrize(
    "service",
    [_Service(listed_revisions=["sha256:listed", "sha256:changed"]), _Service(moved_source_at="step"), _Service(moved_source_at="skeleton")],
    ids=["activation-changed", "packs-changed-at-a-step", "packs-changed-at-a-skeleton"],
)
def test_a_definition_read_across_a_change_is_not_recorded(established: gp.Established, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, service: _Service) -> None:
    _install(monkeypatch, service)

    result = cp.obtain_definition(established, "checks", tmp_path / "def")

    assert isinstance(result, gp.Unavailable)
    assert result.code is gp.UnavailableCode.NO_ANSWER
    assert not (tmp_path / "def").exists()


def test_a_skeleton_named_like_a_step_prompt_is_recorded_beside_it(established: gp.Established, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    # Charter keeps a type's step prompts (steps/<id>.prompt.md, derived) and its skeletons (under templates/) apart
    # (ADR-0044), so a skeleton is never a replacement for a prompt; one whose name echoes a prompt's is simply recorded.
    destination = tmp_path / "def"
    _install(monkeypatch, _Service(skeleton_path="templates/steps/specify.prompt.md"))

    result = cp.obtain_definition(established, "checks", destination)

    assert isinstance(result, cp.RecordedDefinition)
    assert (destination / "steps" / "specify.prompt.md").read_text(encoding="utf-8") == "PROMPT-specify"
    assert (destination / "templates" / "steps" / "specify.prompt.md").read_text(encoding="utf-8") == "# Spec\n"


@pytest.mark.parametrize(
    "service",
    [
        _Service(skeleton_path="templates/../../escaped.md"),
        _Service(skeleton_path="/srv/charter/escaped.md"),
        _Service(step_ids=("specify", "../../escaped")),
        _Service(skeleton_path="steps"),
        _Service(skeleton_path="steps/./specify.prompt.md"),
        _Service(skeleton_path="steps/specify.prompt.md"),
        _Service(step_ids=("specify", "plan", "plan")),
    ],
    ids=[
        "skeleton-climbs-out",
        "skeleton-absolute",
        "step-climbs-out",
        "skeleton-is-the-steps-directory",
        "skeleton-is-a-step-prompt-spelled-apart",
        "skeleton-is-a-step-prompt",
        "step-id-twice",
    ],
)
def test_core_writes_only_inside_the_definition_directory(established: gp.Established, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, service: _Service) -> None:
    destination = tmp_path / "scratch" / "def"
    _install(monkeypatch, service)

    result = cp.obtain_definition(established, "checks", destination)

    assert isinstance(result, cp.Unrecordable)
    assert result.code == cp.DEFINITION_UNRECORDABLE
    assert [path for path in tmp_path.rglob("*") if path.is_file()] == []


# ---------------------------------------------------------------------------
# WP08 T045 (FR-020): the agent profile in force, through getEffectiveAgentProfile
# ---------------------------------------------------------------------------


def _with_profiles(module: types.ModuleType, read: Any) -> types.ModuleType:
    class EffectiveAgentProfilesApi:
        def __init__(self, client: object) -> None:
            pass

        def get_effective_agent_profile(self, activation: str, profile_id: str, _request_timeout: object) -> Any:
            assert _request_timeout == cp.REQUEST_TIMEOUT
            if isinstance(read, Exception):
                raise read
            return read

    module.__dict__["EffectiveAgentProfilesApi"] = EffectiveAgentProfilesApi
    return module


def _profile_read(state: _State) -> Any:
    profile = {"profileId": "python-pedro", "name": "Python Pedro", "role": "implementer"}
    return types.SimpleNamespace(
        activation_id="proj",
        revision="sha256:rev",
        governance_fingerprint="fp1",
        artifact_id="python-pedro",
        state=state,
        agent_profile=types.SimpleNamespace(to_dict=lambda: dict(profile)),
    )


def test_a_profile_in_force_is_passed_through_as_served(established: gp.Established, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "openkitty_charter_client", _with_profiles(_client_module(_Service()), _profile_read(_State.ACTIVE)))

    read = cp.read_profile(established, "python-pedro")

    assert isinstance(read, gp.ProfileAnswered)
    assert (read.activation, read.revision, read.profile_id) == ("proj", "sha256:rev", "python-pedro")
    assert read.profile["role"] == "implementer"


def test_a_profile_not_in_force_is_a_refusal(established: gp.Established, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "openkitty_charter_client", _with_profiles(_client_module(_Service()), _profile_read(_State.INACTIVE)))

    read = cp.read_profile(established, "python-pedro")

    assert isinstance(read, gp.ProviderRefused) and read.code == cp.AGENT_PROFILE_NOT_IN_FORCE


def test_an_unknown_profile_keeps_the_providers_code(established: gp.Established, monkeypatch: pytest.MonkeyPatch) -> None:
    problem = _ApiException(404, '{"code": "artifact_not_found", "detail": "no agent_profile python-pedro"}')
    monkeypatch.setitem(sys.modules, "openkitty_charter_client", _with_profiles(_client_module(_Service()), problem))

    read = cp.read_profile(established, "python-pedro")

    assert isinstance(read, gp.ProviderRefused) and read.code == "CHARTER_ARTIFACT_NOT_FOUND"


def test_a_profile_read_without_an_answer_is_unavailability(established: gp.Established, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "openkitty_charter_client", _with_profiles(_client_module(_Service()), urllib3.exceptions.NewConnectionError(None, "refused")))

    read = cp.read_profile(established, "python-pedro")

    assert isinstance(read, gp.Unavailable) and read.code is gp.UnavailableCode.NO_ANSWER


def test_the_offered_mission_types_are_read_across_every_page(established: gp.Established, monkeypatch: pytest.MonkeyPatch) -> None:
    _install(monkeypatch, _Service(pages=2))

    offered = cp.list_mission_types(established)

    assert isinstance(offered, cp.OfferedMissionTypes)
    assert offered.types == (("other-1", "foundation"), ("checks", "foundation"))
    assert (offered.activation, offered.revision, offered.governance_fingerprint) == ("proj", "sha256:listed", "fp-listed")


def test_an_offering_that_changes_while_it_is_listed_is_not_answered(established: gp.Established, monkeypatch: pytest.MonkeyPatch) -> None:
    _install(monkeypatch, _Service(pages=2, listed_revisions=["sha256:first", "sha256:second"]))

    offered = cp.list_mission_types(established)

    assert isinstance(offered, gp.Unavailable) and offered.code is gp.UnavailableCode.NO_ANSWER


def test_an_offering_without_an_endpoint_is_unavailability(established: gp.Established, monkeypatch: pytest.MonkeyPatch) -> None:
    _install(monkeypatch, _Service())
    monkeypatch.delenv(cp.URL_ENV)

    offered = cp.list_mission_types(established)

    assert isinstance(offered, gp.Unavailable) and offered.code is gp.UnavailableCode.NOT_CONFIGURED


# -- authority (Charter rc.12; ADR-0097, FR-017, FR-018) -----------------------------------


def test_a_served_edge_authority_is_recorded_and_reloads_as_authored(established: gp.Established, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import shutil

    import yaml

    foundation = _served_foundation()
    into_blocked = [t for t in foundation["lifecycle"].transitions if t.to == "blocked"]
    transitions = [t.model_copy(update={"authority": "operator"}) if t.to == "blocked" else t for t in foundation["lifecycle"].transitions]
    foundation["lifecycle"] = foundation["lifecycle"].model_copy(update={"transitions": transitions})
    _install(monkeypatch, _Service(**foundation))

    recorded = cp.obtain_definition(established, "checks", tmp_path / "def")

    assert isinstance(recorded, cp.RecordedDefinition)
    served = load_mission_definition(recorded.directory).lifecycle
    authored_dir = tmp_path / "authored" / "software-dev"
    shutil.copytree(_FOUNDATION / "missions" / "software-dev", authored_dir)
    shutil.copytree(_FOUNDATION / "lifecycles", authored_dir / "lifecycles")
    shutil.copytree(_FOUNDATION / "guards", authored_dir / "guards")
    lifecycle_file = authored_dir / "lifecycles" / "work-package.lifecycle.yaml"
    document = yaml.safe_load(lifecycle_file.read_text(encoding="utf-8"))
    next(item for item in document["transitions"] if item["to"] == "blocked")["authority"] = "operator"
    lifecycle_file.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")
    authored = load_mission_definition(authored_dir).lifecycle
    assert served is not None and authored is not None
    assert len(into_blocked) > 1
    assert {edge: e.authority for edge, e in served.edges.items() if e.authority} == {(t.var_from, "blocked"): "operator" for t in into_blocked}
    assert replace(served, steps=()) == replace(authored, steps=())


@pytest.mark.parametrize("uri", ["ldap://directory.example/ou=deciders", None], ids=["named", "none-named"])
def test_the_activation_authority_source_is_read_through_the_provider(established: gp.Established, monkeypatch: pytest.MonkeyPatch, uri: str | None) -> None:
    _install(monkeypatch, _Service(authority_source=uri))

    read = cp.read_authority_source(established)

    assert isinstance(read, gp.AuthoritySourceAnswered)
    assert (read.activation, read.uri) == ("proj", uri)


def test_an_unreadable_activation_is_unavailable_not_no_source(established: gp.Established, monkeypatch: pytest.MonkeyPatch) -> None:
    _install(monkeypatch, _Service(authority_source=urllib3.exceptions.ProtocolError("connection refused")))

    read = cp.read_authority_source(established)

    assert isinstance(read, gp.Unavailable)
    assert read.code is gp.UnavailableCode.NO_ANSWER
