"""What Core does with a definition that holds more than it records, read with the real Charter client over HTTP.

The client leaves out a member it does not know without an error, so the loss shows only between the answer on
the wire and the recorded definition. These tests serve that wire answer from a local stub of Charter's
contract; nothing of Core's or of the client is replaced.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, get_args

import pydantic
import pytest

from openkitty_charter_client import models

from runtime.next.mission_definition import load_mission_definition
from specify_cli.core import charter_provider as cp
from specify_cli.core import governance_provider as gp

pytestmark = pytest.mark.unit

_DIGEST = "sha256:" + "a" * 64
_TYPE_PATH = "/activations/proj/artifacts/mission_type/checks"
_INPUT = {"artifactKey": "input.spec.main", "pathPattern": "in.md", "blocking": True}
_TRANSITION = {"to": "end", "event": "next", "guards": [], "implicit": True, "_links": {}}


def _answers() -> dict[str, Any]:
    """Each path under ``/api/v1`` and the JSON it answers (``bytes``: as they are): one Mission Type of one step."""
    artifact = {"artifactKey": "output.plan.main", "artifactClass": "output", "pathPattern": "plan.md", "blocking": True, "_links": {}}
    return {
        "/info": {
            "contractVersion": "0.4.0-SNAPSHOT",
            "packsContractVersion": "0.4.0-SNAPSHOT",
            "packSchemaVersions": [{"schema": "pack-descriptor", "schemaVersion": "2.0"}],
            "serviceVersion": "0.4.0-SNAPSHOT",
            "sourceFingerprint": _DIGEST,
            "_links": {},
        },
        "/activations/proj/artifacts": {
            "activationId": "proj", "revision": _DIGEST, "governanceFingerprint": _DIGEST, "completeness": "complete",
            "summary": {"active": 1, "inactive": 0, "excluded": 0, "required": 0, "locked": 0, "skipped": 0},
            "items": [
                {"kind": "mission_type", "artifactId": "checks", "packId": "foundation", "state": "active", "required": False,
                 "policy": "open", "reason": "selected", "_links": {}}
            ],
            "environment": [], "inapplicable": [], "pageInfo": {"hasNextPage": False, "nextPageCursor": None, "pageSize": 200}, "_links": {},
        },
        _TYPE_PATH: {
            "kind": "mission_type", "id": "checks", "packId": "foundation", "completeness": "complete", "_links": {},
            "missionType": {
                "id": "checks", "schemaVersion": "1.0", "title": "Checks", "description": "d", "requiresSubstantiveSpec": False,
                "expectedOutputArtifacts": [], "requirementKinds": [], "guards": [], "skeletons": [],
                "steps": [{"id": "plan", "title": "Plan", "onDemand": False, "transitions": [_TRANSITION], "_links": {}}],
            },
        },
        f"{_TYPE_PATH}/steps/plan": {
            "id": "plan", "title": "Plan", "onDemand": False, "prompt": "PROMPT", "expectedInputArtifacts": [],
            "expectedOutputArtifacts": [artifact], "substeps": [], "transitions": [_TRANSITION], "_links": {},
        },
    }  # fmt: skip


@pytest.fixture
def served(monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Any]]:
    """The stub's answers, by path; a test changes them before Core asks."""
    answers = _answers()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            body = answers.get(self.path.partition("?")[0].removeprefix("/api/v1"))
            self.send_response(200 if body is not None else 404)
            self.send_header("Content-Type", "application/json")
            self.send_header("Charter-Source-Fingerprint", _DIGEST)
            self.end_headers()
            self.wfile.write(
                body if isinstance(body, bytes) else json.dumps(body if body is not None else {"detail": f"no answer for {self.path}"}).encode("utf-8")
            )

        def log_message(self, format: str, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv(cp.URL_ENV, f"http://127.0.0.1:{server.server_port}")
    monkeypatch.delenv(cp.CREDENTIAL_PATH_ENV, raising=False)
    yield answers
    server.shutdown()
    server.server_close()


def _obtain(tmp_path: Path) -> Any:
    return cp.obtain_definition(gp.Established(pointer=gp.Pointer(activation_id="proj", revision="r1")), "checks", tmp_path / "def")


def _type(answers: dict[str, Any]) -> dict[str, Any]:
    found: dict[str, Any] = answers[_TYPE_PATH]["missionType"]
    return found


def _step(answers: dict[str, Any]) -> dict[str, Any]:
    found: dict[str, Any] = answers[f"{_TYPE_PATH}/steps/plan"]
    return found


def _spoil_skeleton(answers: dict[str, Any]) -> None:
    skeleton = {"name": "logo.png", "path": "templates/logo.png", "_links": {}}
    _type(answers)["skeletons"] = [skeleton]
    answers[f"{_TYPE_PATH}/skeletons/logo.png"] = {
        **skeleton, "missionTypeId": "checks", "encoding": "base64", "content": "iVBOR", "sha256": _DIGEST, "size": 4,
    }  # fmt: skip


def test_a_definition_from_an_unreleased_service_is_recorded(served: dict[str, Any], tmp_path: Path) -> None:
    # What is new but says nothing for this definition is no obstacle: an unset or empty member, a link, a field of the envelope.
    served[_TYPE_PATH]["aLaterEnvelopeField"] = "x"
    _step(served)["expectedOutputArtifacts"][0].update(base=None, _later={"href": "/x"})
    _type(served).update(aliases=[], note="", hints={})

    recorded = _obtain(tmp_path)

    assert isinstance(recorded, cp.RecordedDefinition), recorded
    assert load_mission_definition(recorded.directory).blocking_outputs("plan") == {"plan.md"}


@pytest.mark.parametrize(
    ("declare", "named"),
    [
        (lambda a: _step(a)["expectedOutputArtifacts"][0].update(base="project"), "checks/plan declares expectedOutputArtifacts.base,"),
        (lambda a: _step(a).update(aLaterField=False), "checks/plan declares aLaterField,"),
        (lambda a: _type(a).update(retention={"days": 3}), "checks declares retention,"),
        (lambda a: _type(a)["steps"][0].update(aLaterField=1), "checks declares steps.aLaterField,"),
        (
            lambda a: _step(a).update(expectedInputArtifacts=[{**_INPUT, "templatePath": "templates/x.md"}]),
            "checks/plan declares expectedInputArtifacts.templatePath,",
        ),
    ],
    ids=["nested", "false-is-a-statement", "type", "step-summary", "input"],
)
def test_a_member_core_does_not_record_refuses_the_definition_by_name(
    served: dict[str, Any], tmp_path: Path, declare: Callable[[dict[str, Any]], None], named: str
) -> None:
    declare(served)

    refused = _obtain(tmp_path)

    assert isinstance(refused, cp.Unrecordable), refused
    assert refused.code == cp.DEFINITION_UNRECORDABLE
    assert named in refused.detail
    assert "contract 0.4.0-SNAPSHOT" in refused.detail
    assert not (tmp_path / "def").exists()


_SKIPPED = (
    "skippedByScope",
    "skippedDeactivated",
    "unreachedBehindDeactivated",
    "skippedShared",
    "staleIds",
    "denyNotApplied",
    "overridden",
    "missionTypeNotInForce",
    "overrideNotApplied",
    "enhancedTargetNotInForce",
    "pinNotHeld",
    "requiredNotHeld",
    "requiredNotInForce",
)
_GOVERNED = gp.Established(pointer=gp.Pointer(activation_id="proj", revision="r1"))


@pytest.mark.parametrize(
    "spoil",
    [
        lambda a: _type(a).update(guards=3),
        lambda a: _type(a).update(_links=[], steps=None),
        lambda a: a[_TYPE_PATH].pop("missionType"),
        lambda a: a.update({_TYPE_PATH: b"null"}),
        lambda a: a.update({_TYPE_PATH: b"{not json"}),
        lambda a: a.update({_TYPE_PATH: b"\xff\xfe", "/info": b"{not json"}),
        lambda a: a[_TYPE_PATH].update(completeness="partial"),
        lambda a: a["/activations/proj/artifacts"].update(completeness="a-later-value"),
        lambda a: a["/activations/proj/artifacts"].update(items=[], pageInfo={"hasNextPage": True, "nextPageCursor": None, "pageSize": 200}),
        _spoil_skeleton,
    ],
    ids=["number-for-list", "null-for-list", "no-type", "null", "not-json", "not-text-nor-info", "partial", "later-completeness", "no-cursor", "bad-base64"],
)
def test_an_answer_that_cannot_be_read_whole_is_a_named_mismatch(served: dict[str, Any], tmp_path: Path, spoil: Callable[[dict[str, Any]], Any]) -> None:
    spoil(served)

    result = _obtain(tmp_path)

    assert isinstance(result, gp.Unavailable), result
    assert result.code is gp.UnavailableCode.CONTRACT_MISMATCH
    assert not (tmp_path / "def").exists()


def test_guidance_charter_says_is_partial_is_not_taken_as_nothing_applies(served: dict[str, Any]) -> None:
    empty = {"activationId": "proj", "revision": _DIGEST, "governanceFingerprint": _DIGEST, "artifacts": [], "enhancements": [], "tensions": [],
             "unadoptedRequirements": [], "environment": [], "inapplicable": [], "notListed": {"inForceElsewhere": 0, "inForce": 0, "items": []}, "consulted": [],
             "skipped": {name: [] for name in _SKIPPED}, "_links": {}}  # fmt: skip
    for completeness, answered in (("complete", gp.NothingApplies), ("partial", gp.Unavailable)):
        served["/activations/proj/context"] = {**empty, "completeness": completeness}

        assert isinstance(cp.consult(_GOVERNED, mission_type=None, action=None), answered), completeness


def test_an_authority_source_with_more_than_core_reads_is_not_read_as_if_it_had_not(served: dict[str, Any]) -> None:
    source = {"uri": "ldap://directory.example/ou=deciders"}
    served["/activations/proj"] = {
        "activationId": "proj", "revision": _DIGEST, "_links": {},
        "config": {"schemaVersion": 2, "packs": [{"packId": "foundation"}], "authoritySource": source},
    }  # fmt: skip
    assert isinstance(cp.read_authority_source(_GOVERNED), gp.AuthoritySourceAnswered)

    source["scope"] = "one-team"
    read = cp.read_authority_source(_GOVERNED)

    assert isinstance(read, gp.Unavailable) and "scope" in read.detail


def _everything(answers: dict[str, Any]) -> None:
    """Every member of the table the stub's type leaves out, each with a value found nowhere else."""
    origin = {"kind": "lifecycle", "pack": "origin-pack", "id": "origin-id", "_links": {}}
    entry = {"guard": "gate", "pack": "gpack", "blocking": False, "config": json.dumps({"entry-config": 1}), "source": origin, "_links": {}}
    output = {
        "artifactKey": "output.all.main",
        "artifactClass": "class-x",
        "pathPattern": "all.md",
        "blocking": True,
        "templatePath": "templates/all.md",
        "_links": {},
    }
    guard = {"id": "gate", "pack": "gpack", "title": "guard-title", "description": "guard-text", "interface": "guard/1", "implementedBy": "builtin:guard-impl",
             "configSchema": json.dumps({"schema-key": 1}), "limits": {"timeoutSeconds": 77, "network": True},
             "onIndeterminate": "guard-unsure", "_links": {}}  # fmt: skip
    first = {"id": "state-a", "title": "state-title", "description": "state-text", "terminal": False}
    last = {"id": "state-b", "title": "b", "terminal": True, "outcome": "outcome-x", "incorporation": "excluded"}
    land = {"kind": "executor_action", "executorAction": "land", "config": json.dumps({"action-config": 1}), "source": origin, "_links": {}}
    run = {"kind": "run", "asset": {"pack": "asset-pack", "id": "asset-id"}, "source": origin, "_links": {}}
    emit = {"kind": "emit", "event": {"namespace": "com.example", "type": "thing.happened.v1"}, "source": origin, "_links": {}}
    edge = {"from": "state-a", "to": "state-b", "event": "edge-event", "guards": [entry], "authority": "edge-authority", "actions": [land, run, emit]}
    lifecycle = {"ref": "lpack::life", "pack": "lpack", "id": "life", "title": "life-title", "description": "life-text", "initial": "state-a",
                 "states": [first, last],
                 "transitions": [edge], "_links": {}}  # fmt: skip
    conventions = {name: f"{name}-path" for name in ("workspace", "tests", "deliverables", "documentation", "data")}
    kinds = [{"prefix": "XR", "term": "term:x/requirement", "coverage": "gated"}]
    _type(answers).update(content="type-content", pathConventions=conventions, requirementKinds=kinds, expectedOutputArtifacts=[output], guards=[guard])
    _type(answers)["workPackageLifecycle"] = lifecycle
    substep = {"id": "sub-id", "description": "sub-text", "command": "sub-command", "inputs": [{"flag": "sub-flag", "source": "sub-source", "optional": True}],
               "delegatesTo": {"kind": "directive", "candidates": [{"id": "candidate-id", "_links": {}}]}, "guidance": "sub-guidance"}  # fmt: skip
    transition = {"to": "end", "event": "step-event", "guards": [entry], "implicit": False, "_links": {}}
    _step(answers).update(description="step-text", role="step-role", modelTier="low", guidelines="step-guidelines", expectedInputArtifacts=[_INPUT])
    _step(answers).update(expectedOutputArtifacts=[output], substeps=[substep], transitions=[transition])
    _step(answers).update(workPackageMoves=[{"from": "state-a", "to": "state-b"}], completesWhen={"workPackagesIn": ["state-b"]})


#: Read and not recorded, as the table says: the record names guards and lifecycles by bare id, says nowhere
#: what an entry came from, and leaves out ``next``, the event a transition has when it names none.
_NOT_RECORDED = {"gpack", "lpack", "lpack::life", "origin-pack", "origin-id", "next"}


def _stated(served: Any) -> Iterator[str]:
    """Every text and number an answer states, its links left out; of a JSON text, its key."""
    if isinstance(served, dict):
        for name, value in served.items():
            if not name.startswith("_"):
                yield from _stated(value)
    elif isinstance(served, list):
        for value in served:
            yield from _stated(value)
    elif served is not None and not isinstance(served, bool):
        yield next(iter(json.loads(served))) if str(served).startswith("{") else str(served)


def test_every_member_core_says_it_records_is_in_the_record(served: dict[str, Any], tmp_path: Path) -> None:
    _everything(served)

    recorded = _obtain(tmp_path)

    assert isinstance(recorded, cp.RecordedDefinition), recorded
    written = "\n".join(path.read_text(encoding="utf-8") for path in recorded.directory.rglob("*") if path.is_file())
    stated = {*_stated(_type(served)), *_stated(_step(served))}
    assert {value for value in stated if value not in written} == _NOT_RECORDED


def _model_in(annotation: Any) -> type[pydantic.BaseModel] | None:
    if isinstance(annotation, type) and issubclass(annotation, pydantic.BaseModel):
        return annotation
    return next((model for model in map(_model_in, get_args(annotation)) if model is not None), None)


def _not_held(model: type[pydantic.BaseModel], known: Any, where: str) -> list[str]:
    missing = []
    for field in model.model_fields.values():
        name = str(field.alias or "")
        name = name or next(n for n, f in model.model_fields.items() if f is field)
        if name.startswith("_"):
            continue
        if name not in known:
            missing.append(f"{where}.{name}")
            continue
        nested = _model_in(field.annotation)
        if nested is not None and known[name] is not None:
            missing.extend(_not_held(nested, known[name], f"{where}.{name}"))
    return missing


@pytest.mark.parametrize(
    ("model", "known"),
    [
        (models.MissionType, cp._MISSION_TYPE_MEMBERS),
        (models.MissionStep, cp._STEP_MEMBERS),
        (models.MissionSkeleton, cp._SKELETON_MEMBERS),
        (models.Asset, cp._ASSET_MEMBERS),
    ],
)
def test_core_records_every_member_of_the_contract_it_pins(model: type[pydantic.BaseModel], known: Any) -> None:
    # A new client pin that brings a member fails here, so Core learns to record it instead of refusing every definition that uses it.
    assert _not_held(model, known, model.__name__) == []
