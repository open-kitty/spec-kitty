"""The Charter doubles keep the pinned contract: each call they take and each answer they give is one the real client has (DIRECTIVE_054).

``openkitty-charter-client`` is generated from Charter's published contract and pinned in ``uv.lock``, so its
method signatures and response models are that contract as Core reads it. The doubles answer only the fields
Core reads, so a field a double leaves out is not a fault here: Core reading it would fail the test that uses
the double. A method, an argument, a field or a value the contract does not have is a fault.
"""

from __future__ import annotations

import enum
import inspect
import types
import typing
from typing import Any

import pydantic
import pytest

import openkitty_charter_client as client

from specify_cli.core import charter_provider as cp
from tests.core.test_charter_provider import (
    _AssetsApi,
    _authored,
    _client_module,
    _Context,
    _guard_entry,
    _Item,
    _profile_read,
    _Ref,
    _Service,
    _skipped,
    _State,
    _with_profiles,
)

pytestmark = pytest.mark.unit


def _raw(value: Any) -> Any:
    """An enumeration member as the value it is served as (the doubles carry their own two-state enumeration)."""
    return value.value if isinstance(value, enum.Enum) else value


def _model_in(annotation: Any) -> type[pydantic.BaseModel] | None:
    """The one response model *annotation* names, inside ``Optional`` / ``Annotated``; ``None`` when it names none."""
    if isinstance(annotation, type) and issubclass(annotation, pydantic.BaseModel):
        return annotation
    return next((model for model in map(_model_in, typing.get_args(annotation)) if model is not None), None)


def _departures(value: Any, model: type[pydantic.BaseModel], where: str) -> list[str]:
    """Where *value*, an answer of a double, holds what *model* of the contract cannot."""
    if isinstance(value, model):
        return []  # built by the real model, which validated it
    found: list[str] = []
    names = [name for name in dir(value) if not name.startswith("_") and not callable(getattr(value, name))]
    for name in names:
        at, item = f"{where}.{name}", getattr(value, name)
        info = model.model_fields.get(name)
        if info is None:
            found.append(f"{at}: {model.__name__} has no such field")
            continue
        nested = _model_in(info.annotation)
        if nested is not None and item is not None:
            for index, entry in enumerate(item if isinstance(item, list) else [item]):
                found.extend(_departures(entry, nested, f"{at}[{index}]" if isinstance(item, list) else at))
            continue
        try:
            pydantic.TypeAdapter(typing.Annotated[info.annotation, name, *info.metadata]).validate_python(_raw(item))
        except pydantic.ValidationError as refused:
            found.append(f"{at}: {refused.errors()[0]['msg']}")
    return found


def _call_departures(double: type, method: str, *args: Any, **kwargs: Any) -> list[str]:
    """Call *method* on the double as Core does and name every way the call or its answer leaves the contract."""
    real = getattr(getattr(client, double.__name__.removeprefix("_")), method)
    inspect.signature(real).bind(None, *args, _request_timeout=cp.REQUEST_TIMEOUT, **kwargs)
    answer = getattr(double(None), method)(*args, _request_timeout=cp.REQUEST_TIMEOUT, **kwargs)
    returned = typing.get_type_hints(inspect.unwrap(real))["return"]
    # ``ApiResponse[T]`` carries the model as its generic argument; the plain methods return the model.
    envelope = getattr(returned, "__pydantic_generic_metadata__", {}).get("args")
    model = _model_in(envelope[0] if envelope else returned)
    assert model is not None, f"{method} answers no model"
    return _departures(answer.data if envelope else answer, model, method)


_LISTED: dict[str, Any] = {"kind": "mission_type", "state": "active", "page_size": 200}
_RICH = _Service(
    context=_Context(
        [_Item("DIRECTIVE_010"), _Item("x", state=_State.INACTIVE)], inapplicable=[_Ref("tactic", "tdd")], skipped=_skipped(_Ref("mission_type", "qa"))
    ),
    transitions={"plan": [_authored("end", guards=(_guard_entry(),))]},
    authority_source="ldap://directory.example/ou=deciders",
    pages=2,
)


@pytest.mark.parametrize("service", [_Service(), _RICH], ids=["default", "every-part-set"])
@pytest.mark.parametrize(
    ("api", "method", "args", "kwargs"),
    [
        ("ServiceApi", "get_service_info", (), {}),
        ("ActivationApi", "get_effective_action_context", ("proj", "checks", "specify"), {}),
        ("ActivationApi", "get_effective_consultation_context", ("proj",), {}),
        ("ActivationApi", "get_activation_with_http_info", ("proj",), {}),
        ("ActivationApi", "list_effective_artifacts_with_http_info", ("proj",), _LISTED),
        ("ActivationApi", "list_effective_artifacts_with_http_info", ("proj",), {**_LISTED, "page_cursor": "2"}),
        ("EffectiveMissionTypesApi", "get_effective_mission_type_with_http_info", ("proj", "checks"), {}),
        ("EffectiveMissionTypesApi", "get_effective_mission_step_with_http_info", ("proj", "checks", "specify"), {}),
        ("EffectiveMissionTypesApi", "get_effective_mission_step_with_http_info", ("proj", "checks", "plan"), {}),
        ("EffectiveMissionTypesApi", "get_effective_mission_step_with_http_info", ("proj", "checks", "retro"), {}),
        ("EffectiveMissionTypesApi", "get_effective_mission_skeleton_with_http_info", ("proj", "checks", "spec-template"), {}),
    ],
)
def test_each_read_of_the_client_double_is_one_the_contract_has(service: _Service, api: str, method: str, args: tuple[Any, ...], kwargs: dict[str, Any]) -> None:
    double = getattr(_client_module(service), api)

    assert _call_departures(double, method, *args, **kwargs) == []


def test_the_profile_read_of_the_double_is_one_the_contract_has() -> None:
    module = _with_profiles(_client_module(_Service()), _profile_read(_State.ACTIVE))

    assert _call_departures(module.EffectiveAgentProfilesApi, "get_effective_agent_profile_with_http_info", "proj", "python-pedro") == []


def test_the_asset_read_of_the_double_is_one_the_contract_has() -> None:
    assert _call_departures(_AssetsApi, "get_pack_asset_with_http_info", "xbase", "evidence-present") == []


@pytest.mark.parametrize(
    ("answer", "named"),
    [
        (types.SimpleNamespace(contract_versions="0.2.0"), "has no such field"),
        (types.SimpleNamespace(contract_version=2), "valid string"),
    ],
    ids=["renamed-field", "wrong-type"],
)
def test_an_answer_outside_the_contract_is_named(answer: Any, named: str) -> None:
    assert [named in departure for departure in _departures(answer, client.ServiceInfo, "info")] == [True]
