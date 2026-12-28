"""The launch shapes of the Events services (T092): ``specify_cli.services.launch_protocol``.

Pins the handshake and health answers, protocol negotiation per service (write major 2, read
major 1), the served-root identity and the fail-closed reader of ``endpoint.json``, then checks
the routes against the pinned ``contracts/service-launch`` bundle (its answer schemas and
examples), so a drift of the contract Core hand-reads is seen here. ``EndpointFile`` is not in the
released bundle (it is no route's answer): its keys are pinned from ``LAUNCHER.md`` below, and the
real services' files are read in ``tests/status/test_events_client_seams.py``.
"""

from __future__ import annotations

import hashlib
import json
import os
import stat
import threading
from pathlib import Path
from typing import Any

import jsonschema
import pytest
import yaml

from specify_cli.services import launch_protocol as lp
from tests.pinned_service_assets import contract_bundle_dir

pytestmark = [pytest.mark.unit, pytest.mark.fast]

POSIX_ONLY = pytest.mark.skipif(os.name == "nt", reason="POSIX permission bits")
TOKEN = "q" * 43
INSTANCE_ID = "01M5Z6N54A59R5FVKJRAGZNTVK"


def _endpoint_payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "schema_version": 1,
        "host": "127.0.0.1",
        "port": 48213,
        "token": TOKEN,
        "instance_id": INSTANCE_ID,
        "pid": 4242,
        "protocol_versions": [2],
        "started_at": "2026-10-27T18:00:00Z",
        "contract": {"name": "mission-write", "version": "13.0.0-rc.1"},
        "storage_dir": "/work/repo/kitty-events",
    }
    payload.update(overrides)
    return payload


def _write_endpoint(state_dir: Path, payload: dict[str, Any] | str, *, file_mode: int = 0o600, dir_mode: int = 0o700) -> Path:
    path = lp.endpoint_file_path(state_dir / "spec-kitty-write-service")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(payload if isinstance(payload, str) else json.dumps(payload), encoding="utf-8")
    path.chmod(file_mode)
    path.parent.chmod(dir_mode)
    return path


@pytest.mark.parametrize(
    ("shape", "wire"),
    [
        (lp.Handshake, {"protocolVersions": [], "serviceVersion": "x", "instanceId": INSTANCE_ID, "repositoryId": "a" * 64}),
        (lp.Handshake, {"protocolVersions": [2, 1], "serviceVersion": "x", "instanceId": INSTANCE_ID, "repositoryId": "a" * 64}),
        (lp.Handshake, {"protocolVersions": [1, 1], "serviceVersion": "x", "instanceId": INSTANCE_ID, "repositoryId": "a" * 64}),
        (lp.Handshake, "handshake"),
        (lp.Health, {"status": "asleep", "instanceId": INSTANCE_ID}),
        (lp.Health, None),
    ],
)
def test_launch_answers_refuse_a_wrong_field(shape: Any, wire: Any) -> None:
    with pytest.raises(lp.LaunchShapeError):
        shape.from_wire(wire)


def test_handshake_and_health_read_the_wire_shapes() -> None:
    handshake = lp.Handshake.from_wire({"protocolVersions": [1], "serviceVersion": "4.0.0", "instanceId": INSTANCE_ID, "repositoryId": "a" * 64})
    health = lp.Health.from_wire({"status": "ready", "instanceId": INSTANCE_ID})

    assert handshake.protocol_versions == (1,)
    assert health.status == "ready"


def test_negotiation_picks_the_highest_common_major() -> None:
    assert lp.negotiate_protocol_version((1, 2), lp.WRITE_SERVICE.protocol_versions) == 2
    assert lp.negotiate_protocol_version((1,), lp.READ_SERVICE.protocol_versions) == 1
    with pytest.raises(lp.LaunchShapeError):
        lp.negotiate_protocol_version((1,), lp.WRITE_SERVICE.protocol_versions)  # Events 13: write major 1 is gone


def test_repository_id_is_the_digest_of_the_resolved_root(tmp_path: Path) -> None:
    common = tmp_path / "repo"
    common.mkdir(parents=True)
    link = tmp_path / "link"
    link.symlink_to(common)

    expected = hashlib.sha256(common.resolve().as_posix().encode("utf-8")).hexdigest()  # noqa: TID251 -- the protocol identity digest, not a charter hash

    assert lp.repository_id(common) == expected
    assert lp.repository_id(link) == expected


# -- endpoint file ----------------------------------------------------------


def test_endpoint_file_lives_in_the_state_dir(tmp_path: Path) -> None:
    assert lp.endpoint_file_path(tmp_path / "spec-kitty-read-service") == tmp_path / "spec-kitty-read-service" / "endpoint.json"


@POSIX_ONLY
def test_a_well_formed_private_endpoint_file_reads(tmp_path: Path) -> None:
    endpoint = lp.read_endpoint_file(_write_endpoint(tmp_path, _endpoint_payload()))

    assert (endpoint.host, endpoint.port, endpoint.instance_id) == ("127.0.0.1", 48213, INSTANCE_ID)
    assert endpoint.protocol_versions == (2,)
    assert (endpoint.contract_name, endpoint.contract_version, endpoint.storage_dir) == ("mission-write", "13.0.0-rc.1", "/work/repo/kitty-events")
    assert endpoint.base_url == "http://127.0.0.1:48213/api/v1"
    assert TOKEN not in repr(endpoint)


def test_a_missing_endpoint_file_is_refused(tmp_path: Path) -> None:
    with pytest.raises(lp.EndpointFileError) as caught:
        lp.read_endpoint_file(lp.endpoint_file_path(tmp_path))

    assert caught.value.error_code == lp.EndpointRefusalCode.MISSING


@POSIX_ONLY
@pytest.mark.parametrize(
    ("payload", "code"),
    [
        pytest.param("{not json", lp.EndpointRefusalCode.MALFORMED, id="invalid-json"),
        pytest.param("[]", lp.EndpointRefusalCode.MALFORMED, id="not-an-object"),
        pytest.param(_endpoint_payload(schema_version=2), lp.EndpointRefusalCode.MALFORMED, id="schema-version"),
        pytest.param(_endpoint_payload(host="0.0.0.0"), lp.EndpointRefusalCode.NOT_LOOPBACK, id="all-interfaces"),
        pytest.param(_endpoint_payload(host="localhost"), lp.EndpointRefusalCode.NOT_LOOPBACK, id="hostname"),
        pytest.param(_endpoint_payload(port=0), lp.EndpointRefusalCode.MALFORMED, id="port-zero"),
        pytest.param(_endpoint_payload(port=70000), lp.EndpointRefusalCode.MALFORMED, id="port-range"),
        pytest.param(_endpoint_payload(token="short"), lp.EndpointRefusalCode.MALFORMED, id="short-token"),
        pytest.param(_endpoint_payload(token="q" * 42 + "/"), lp.EndpointRefusalCode.MALFORMED, id="token-alphabet"),
        pytest.param(_endpoint_payload(protocol_versions=[]), lp.EndpointRefusalCode.MALFORMED, id="no-versions"),
        pytest.param(_endpoint_payload(instance_id=""), lp.EndpointRefusalCode.MALFORMED, id="no-instance"),
        pytest.param(_endpoint_payload(contract=None), lp.EndpointRefusalCode.MALFORMED, id="no-contract"),
        pytest.param(_endpoint_payload(contract={"name": "mission-write"}), lp.EndpointRefusalCode.MALFORMED, id="contract-without-version"),
        pytest.param(_endpoint_payload(storage_dir=""), lp.EndpointRefusalCode.MALFORMED, id="no-storage-dir"),
        pytest.param(_endpoint_payload(token="q" * 44), lp.EndpointRefusalCode.MALFORMED, id="token-too-long"),
        pytest.param(_endpoint_payload(pid=0), lp.EndpointRefusalCode.MALFORMED, id="pid-zero"),
    ],
)
def test_a_malformed_endpoint_file_is_refused(tmp_path: Path, payload: dict[str, Any] | str, code: lp.EndpointRefusalCode) -> None:
    with pytest.raises(lp.EndpointFileError) as caught:
        lp.read_endpoint_file(_write_endpoint(tmp_path, payload))

    assert caught.value.error_code == code


@POSIX_ONLY
@pytest.mark.parametrize(("file_mode", "dir_mode"), [(0o640, 0o700), (0o604, 0o700), (0o600, 0o750), (0o600, 0o707)])
def test_an_exposed_endpoint_file_is_refused_without_naming_the_token(tmp_path: Path, file_mode: int, dir_mode: int) -> None:
    path = _write_endpoint(tmp_path, _endpoint_payload(), file_mode=file_mode, dir_mode=dir_mode)

    with pytest.raises(lp.EndpointFileError) as caught:
        lp.read_endpoint_file(path)

    assert caught.value.error_code == lp.EndpointRefusalCode.EXPOSED
    assert TOKEN not in str(caught.value)
    assert TOKEN not in json.dumps(caught.value.to_dict())


@POSIX_ONLY
def test_a_symlinked_endpoint_file_is_refused(tmp_path: Path) -> None:
    real = _write_endpoint(tmp_path / "real", _endpoint_payload())
    link = lp.endpoint_file_path(tmp_path / "linked" / "spec-kitty-write-service")
    link.parent.mkdir(parents=True)
    link.parent.chmod(0o700)
    link.symlink_to(real)

    with pytest.raises(lp.EndpointFileError) as caught:
        lp.read_endpoint_file(link)

    assert caught.value.error_code == lp.EndpointRefusalCode.EXPOSED
    assert stat.S_ISLNK(link.lstat().st_mode)


@POSIX_ONLY
def test_no_refusal_message_carries_the_token(tmp_path: Path) -> None:
    path = _write_endpoint(tmp_path, _endpoint_payload(host="10.0.0.1"))

    with pytest.raises(lp.EndpointFileError) as caught:
        lp.read_endpoint_file(path)

    assert TOKEN not in str(caught.value)


@POSIX_ONLY
@pytest.mark.parametrize(
    "payload",
    [
        pytest.param(_endpoint_payload(schema_version=True), id="schema-version-bool"),
        pytest.param(_endpoint_payload(schema_version=1.0), id="schema-version-float"),
        pytest.param(_endpoint_payload(protocol_versions=[2, 1]), id="versions-unsorted"),
        pytest.param(_endpoint_payload(protocol_versions=[1, 1]), id="versions-duplicate"),
    ],
)
def test_an_endpoint_file_with_a_loose_value_is_refused(tmp_path: Path, payload: dict[str, Any]) -> None:
    with pytest.raises(lp.EndpointFileError) as caught:
        lp.read_endpoint_file(_write_endpoint(tmp_path, payload))

    assert caught.value.error_code == lp.EndpointRefusalCode.MALFORMED


@POSIX_ONLY
def test_a_malformed_endpoint_refusal_chains_no_exception_that_holds_the_token(tmp_path: Path) -> None:
    path = _write_endpoint(tmp_path, json.dumps(_endpoint_payload()) + " trailing")

    with pytest.raises(lp.EndpointFileError) as caught:
        lp.read_endpoint_file(path)

    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@POSIX_ONLY
def test_an_endpoint_file_that_vanishes_before_it_is_opened_is_missing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = _write_endpoint(tmp_path, _endpoint_payload())

    def _gone(*_: Any, **__: Any) -> int:
        raise FileNotFoundError(str(path))

    monkeypatch.setattr(lp.os, "open", _gone)
    with pytest.raises(lp.EndpointFileError) as caught:
        lp.read_endpoint_file(path)

    assert caught.value.error_code == lp.EndpointRefusalCode.MISSING


@POSIX_ONLY
def test_an_unreadable_endpoint_file_is_a_named_refusal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = _write_endpoint(tmp_path, _endpoint_payload())

    def _denied(*_: Any, **__: Any) -> int:
        raise PermissionError(str(path))

    monkeypatch.setattr(lp.os, "open", _denied)
    with pytest.raises(lp.EndpointFileError) as caught:
        lp.read_endpoint_file(path)

    assert caught.value.error_code == lp.EndpointRefusalCode.MALFORMED


@POSIX_ONLY
def test_a_fifo_at_the_endpoint_path_is_refused_without_blocking(tmp_path: Path) -> None:
    path = lp.endpoint_file_path(tmp_path / "spec-kitty-write-service")
    path.parent.mkdir(parents=True)
    path.parent.chmod(0o700)
    os.mkfifo(path, 0o600)
    outcome: list[BaseException] = []

    def _read() -> None:
        try:
            lp.read_endpoint_file(path)
        except BaseException as exc:  # noqa: BLE001 -- the outcome is asserted on the main thread
            outcome.append(exc)

    reader = threading.Thread(target=_read, daemon=True)
    reader.start()
    reader.join(timeout=5)

    assert not reader.is_alive(), "read_endpoint_file blocked on a FIFO"
    assert len(outcome) == 1 and isinstance(outcome[0], lp.EndpointFileError)
    assert outcome[0].error_code == lp.EndpointRefusalCode.EXPOSED


@POSIX_ONLY
def test_a_malformed_endpoint_refusal_keeps_no_context_that_holds_the_token(tmp_path: Path) -> None:
    path = _write_endpoint(tmp_path, json.dumps(_endpoint_payload()) + " trailing")

    with pytest.raises(lp.EndpointFileError) as caught:
        lp.read_endpoint_file(path)

    assert caught.value.__context__ is None


@POSIX_ONLY
@pytest.mark.parametrize(
    "text",
    [
        pytest.param("[" * 65000, id="deep-nesting"),
        pytest.param('{"port": ' + "9" * 5000 + "}", id="huge-integer"),
    ],
)
def test_pathological_endpoint_content_is_a_named_refusal(tmp_path: Path, text: str) -> None:
    with pytest.raises(lp.EndpointFileError) as caught:
        lp.read_endpoint_file(_write_endpoint(tmp_path, text))

    assert caught.value.error_code == lp.EndpointRefusalCode.MALFORMED


# -- against the pinned contracts/service-launch --------------------------------------------------


def _bundle() -> dict[str, Any]:
    document: dict[str, Any] = yaml.safe_load((contract_bundle_dir("service-launch") / "openapi.yaml").read_text(encoding="utf-8"))
    return document


def _answer_schema(path: str, method: str, status: str) -> dict[str, Any]:
    """The inline schema of an answer in the pinned bundle (the bundle resolves every ``$ref``)."""
    schema: dict[str, Any] = _bundle()["paths"][path][method]["responses"][status]["content"]["application/json"]["schema"]
    return schema


def test_the_routes_and_their_examples_read_as_handshake_and_health() -> None:
    """The routes, their answer schemas and examples come from the pinned bundle; the hand-written shapes read them."""
    bundle = _bundle()
    assert bundle["servers"] == [{"url": lp.API_PREFIX}]
    assert {lp.HANDSHAKE_PATH, lp.HEALTH_PATH, lp.SHUTDOWN_PATH} == {lp.API_PREFIX + path for path in bundle["paths"]}
    handshake_schema = _answer_schema("/handshake", "get", "200")
    health_schema = _answer_schema("/health", "get", "200")
    for example in handshake_schema["examples"]:
        jsonschema.validate(example, handshake_schema)
        assert lp.Handshake.from_wire(example).instance_id == example["instanceId"]
    for example in health_schema["examples"]:
        assert lp.Health.from_wire(example).status in lp.HEALTH_STATUSES
    assert set(handshake_schema["required"]) == {"protocolVersions", "serviceVersion", "instanceId", "repositoryId"}
    assert set(health_schema["properties"]["status"]["enum"]) == lp.HEALTH_STATUSES


def test_the_shutdown_route_takes_the_write_protocol_header_only_as_the_write_service_does() -> None:
    parameters = _bundle()["paths"]["/shutdown"]["post"].get("parameters", [])
    assert [parameter["name"] for parameter in parameters] == [lp.WRITE_PROTOCOL_HEADER]
    assert parameters[0]["required"] is False  # the read service's /shutdown takes no header
    assert lp.WRITE_SERVICE.shutdown_carries_protocol and not lp.READ_SERVICE.shutdown_carries_protocol


def test_each_service_kind_names_its_contract_state_dir_and_protocol() -> None:
    assert (lp.WRITE_SERVICE.contract, lp.WRITE_SERVICE.state_directory, lp.WRITE_SERVICE.protocol_versions) == (
        "mission-write",
        "spec-kitty-write-service",
        (2,),
    )
    assert (lp.READ_SERVICE.contract, lp.READ_SERVICE.state_directory, lp.READ_SERVICE.protocol_versions) == (
        "mission-status",
        "spec-kitty-read-service",
        (1,),
    )


def test_the_launch_client_sends_the_pinned_path_constants_and_no_path_literal() -> None:
    """A route written with a literal, or with an unpinned constant, fails here (#6910): the client sends only these three."""
    import ast

    client_source = Path(lp.__file__).with_name("client.py")
    module = ast.parse(client_source.read_text(encoding="utf-8"))
    arguments = [
        argument
        for node in ast.walk(module)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in {"_get", "_request"}
        for argument in node.args
    ]
    constants = sorted(argument.id for argument in arguments if isinstance(argument, ast.Name) and argument.id.endswith("_PATH"))
    assert [argument for argument in arguments if isinstance(argument, ast.Constant) and isinstance(argument.value, str)] == []
    assert constants == ["HANDSHAKE_PATH", "HEALTH_PATH", "SHUTDOWN_PATH", "SHUTDOWN_PATH"]
    assert {getattr(lp, name) for name in constants} == {lp.API_PREFIX + path for path in _bundle()["paths"]}
