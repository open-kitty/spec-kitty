"""``specify_cli.services.custody``: Core's client of the undertaking custody contract (#8841).

Against ``tests/_support/custody_stub.py``, a stub that serves the contract's own examples. The subject is
Core's side of the boundary: which service it accepts, the requests it sends (the bearer token, the links
it follows, the pages) and what it makes of each answer and refusal. How refs are read is the service's,
assured by its own tests in ``execution-service/``.

The first test keeps the stub honest: every answer it gives is checked against the contract's schema.
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest
import yaml
from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

from specify_cli.services.custody import (
    CUSTODY_ADDRESS_ENV,
    CUSTODY_SERVICE,
    CustodyClient,
    CustodyError,
    connect,
)
from specify_cli.services.errors import ServiceRefusal, ServiceRefusalCode
from specify_cli.services.launch_protocol import API_PREFIX, ServiceEndpoint
from specify_cli.services.launcher import ServiceLauncher
from specify_cli.services.resolution import ResolvedBinary
from tests._support.custody_stub import CONTRACT_DIR, CustodyStub, addressed_custody_stub, contract_example

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

A_ID = "01J6XW9KABCDEFGHJKMNPQRSTV"
B_ID = "01J6ZZ00ABCDEFGHJKMNPQRSTV"
C_ID = "01J7AAAAABCDEFGHJKMNPQRSTV"
C_REF = "refs/heads/kitty/mission-charlie-01J7AAAA"
C_META = {"mission_id": C_ID, "mission_slug": "charlie-01J7AAAA", "mission_branch": "kitty/mission-charlie-01J7AAAA"}
_LIST = f"{API_PREFIX}/undertakings"


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main", str(root)], check=True, capture_output=True)
    return root


@pytest.fixture
def stub(repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[CustodyStub]:
    with addressed_custody_stub(repo, tmp_path, monkeypatch) as running:
        yield running


def _schema_validator(name: str) -> Draft202012Validator:
    """A validator of the contract's schema *name*, with every schema file it may refer to."""
    schemas = sorted((CONTRACT_DIR / "schemas").glob("*.yaml"))
    resources = [(path.as_uri(), Resource.from_contents(yaml.safe_load(path.read_text(encoding="utf-8")), default_specification=DRAFT202012)) for path in schemas]
    return Draft202012Validator({"$ref": (CONTRACT_DIR / "schemas" / f"{name}.yaml").as_uri()}, registry=Registry().with_resources(resources))


def test_the_stub_answers_in_the_contracts_form(stub: CustodyStub) -> None:
    """Every body the stub serves is valid against the contract's schema for that route."""
    stub.page_size = 1
    stub.hold(C_ID, "charlie-01J7AAAA", C_REF, C_META)
    stub.hold(C_ID, "charlie-01J7AAAA", "refs/remotes/origin/two-directories", C_META, twice=True)
    stub.hold(A_ID, "alpha-01J6XW9K", "refs/heads/one", {"mission_id": A_ID}, resolution="ambiguous")
    stub.incomplete_refs.append("refs/heads/damaged")
    stub.writes = True
    revision = stub.revision_of(C_REF)
    answers = {
        "Handshake": f"{API_PREFIX}/handshake",
        "Health": f"{API_PREFIX}/health",
        "ApiRoot": API_PREFIX,
        "UndertakingPage": _LIST,
        "UndertakingDetail": f"{_LIST}/{C_ID}",
        "ArtefactListing": f"{_LIST}/{C_ID}/artefacts?ref={C_REF}",
        "Problem": f"{_LIST}/01J7ZZZZZZZZZZZZZZZZZZZZZZ",
    }
    for schema, path in answers.items():
        _status, body, _media = stub.respond(path)
        errors = [error.message for error in _schema_validator(schema).iter_errors(json.loads(body))]
        assert errors == [], f"{schema} at {path}: {errors}"
    assert stub.respond(f"{_LIST}/{C_ID}/artefacts/content?artefact=meta.json&revision={revision}")[1] == json.dumps(C_META).encode()
    receipt = stub.record(f"{_LIST}/{C_ID}/revisions", json.dumps(contract_example("RevisionRequest.inline")).encode())
    assert receipt is not None and list(_schema_validator("RevisionReceipt").iter_errors(json.loads(receipt[1]))) == []
    for problem in ("Problem.token-invalid", "Problem.source-ambiguous", "Problem.draining"):
        assert list(_schema_validator("Problem").iter_errors(contract_example(problem))) == []


# -- the requests Core sends ---------------------------------------------------


def test_the_list_is_read_from_the_root_link_through_every_next_page(repo: Path, stub: CustodyStub) -> None:
    stub.page_size = 1
    for mission_id, handle in ((A_ID, "alpha"), (B_ID, "bravo"), (C_ID, "charlie")):
        stub.hold(mission_id, handle, f"refs/heads/kitty/mission-{handle}", {"mission_id": mission_id})
    stub.incomplete_refs.append("refs/heads/damaged")

    listing = connect(repo).undertakings()

    assert [item.undertaking_id for item in listing.items] == [C_ID, B_ID, A_ID]
    assert listing.incomplete_refs == ("refs/heads/damaged",)  # said on every page, reported once
    assert stub.data_requests() == [
        API_PREFIX,
        _LIST,  # the root's `undertakings` link, as given
        f"{_LIST}?pageSize=1&pageCursor={C_ID}",  # each page's `next` link, as given
        f"{_LIST}?pageSize=1&pageCursor={B_ID}",
    ]


def test_a_holders_record_is_read_by_following_its_links(repo: Path, stub: CustodyStub) -> None:
    stub.hold(C_ID, "charlie-01J7AAAA", C_REF, C_META)
    stub.hold(C_ID, "charlie-01J7AAAA", "refs/remotes/origin/main", {"mission_id": C_ID, "elsewhere": True})
    client = connect(repo)
    (summary,) = client.undertakings().items

    detail = client.undertaking(summary)
    record = client.record(detail.holders[0])

    assert [holder.ref for holder in detail.holders] == [C_REF, "refs/remotes/origin/main"]
    assert json.loads(record) == C_META  # as that holder holds it, not as another does
    assert stub.data_requests()[2:] == [
        f"{_LIST}/{C_ID}",
        f"{_LIST}/{C_ID}/artefacts?ref={C_REF}",
        f"{_LIST}/{C_ID}/artefacts/content?artefact=meta.json&revision={stub.revision_of(C_REF)}",
    ]


def test_unknown_members_and_relations_are_ignored(repo: Path, stub: CustodyStub) -> None:
    """A consumer of the contract tolerates what a later version adds."""
    stub.hold(C_ID, "charlie-01J7AAAA", C_REF, C_META)
    page = json.loads(stub.respond(_LIST)[1])
    page["laterMember"] = {"any": "thing"}
    page["items"][0]["laterMember"] = 1
    page["items"][0]["_links"]["later-relation"] = {"href": f"{API_PREFIX}/later"}
    stub.answer(_LIST, 200, page)

    listing = connect(repo).undertakings()

    assert [item.undertaking_id for item in listing.items] == [C_ID]


def test_an_ambiguous_undertaking_still_lists_its_holders(repo: Path, stub: CustodyStub) -> None:
    stub.hold(C_ID, "charlie-01J7AAAA", "refs/heads/one", C_META, resolution="ambiguous")
    stub.hold(C_ID, "charlie-01J7AAAA", "refs/heads/two", C_META, resolution="ambiguous")
    client = connect(repo)

    detail = client.undertaking(client.undertakings().items[0])

    assert [holder.ref for holder in detail.holders] == ["refs/heads/one", "refs/heads/two"]
    assert all(holder.artefacts for holder in detail.holders)


# -- refusals and broken answers -----------------------------------------------


def test_a_problem_is_raised_with_the_services_own_code(repo: Path, stub: CustodyStub) -> None:
    stub.answer(_LIST, 503, contract_example("Problem.draining"))

    with pytest.raises(CustodyError) as refused:
        connect(repo).undertakings()

    assert (refused.value.error_code, refused.value.status) == ("service_draining", 503)


@pytest.mark.parametrize(
    ("status", "body"),
    [
        (200, b"not json"),
        (200, b'["a list, not an object"]'),
        (200, b'{"items": "not a list", "incompleteRefs": []}'),
        (200, b'{"items": [{"undertakingId": 7}], "incompleteRefs": []}'),
        (500, b"<html>a proxy's page, not a problem</html>"),
    ],
)
def test_an_answer_outside_the_contract_is_named_not_guessed(repo: Path, stub: CustodyStub, status: int, body: bytes) -> None:
    stub.answer(_LIST, status, body)

    with pytest.raises(CustodyError) as refused:
        connect(repo).undertakings()

    assert refused.value.error_code == CustodyError.MALFORMED


@pytest.mark.parametrize("href", ["http://127.0.0.1:1/api/v1/undertakings", "//elsewhere/api/v1", "/etc/passwd", "/api/v1/undertakings\r\nHost: elsewhere"])
def test_a_link_that_leaves_the_api_is_not_followed(repo: Path, stub: CustodyStub, href: str) -> None:
    """The token goes along with every request, so a link is followed only under the API root."""
    root = contract_example("ApiRoot.root")
    root["_links"]["undertakings"]["href"] = href
    stub.answer(API_PREFIX, 200, root)

    with pytest.raises(CustodyError) as refused:
        connect(repo).undertakings()

    assert refused.value.error_code == CustodyError.MALFORMED
    assert stub.data_requests() == [API_PREFIX]


def test_pages_that_never_end_are_refused(repo: Path, stub: CustodyStub) -> None:
    page = json.loads(stub.respond(_LIST)[1])
    page["_links"]["next"] = {"href": _LIST}
    stub.answer(_LIST, 200, page)

    with pytest.raises(CustodyError) as refused:
        connect(repo).undertakings()

    assert refused.value.error_code == CustodyError.MALFORMED


def test_a_service_that_does_not_answer_in_time_is_unavailable() -> None:
    with socket.socket() as listening:  # accepts the connection, never answers
        listening.bind(("127.0.0.1", 0))
        listening.listen(1)
        endpoint = ServiceEndpoint("127.0.0.1", listening.getsockname()[1], "t" * 43, "i", 1, (1,), "", CUSTODY_SERVICE.contract, "", "")

        with pytest.raises(CustodyError) as refused:
            CustodyClient(endpoint, timeout=0.2).undertakings()

    assert refused.value.error_code == CustodyError.UNAVAILABLE
    assert endpoint.token not in str(refused.value)


# -- which service Core accepts ------------------------------------------------


def test_a_wrong_token_is_unavailable_and_the_token_is_not_repeated(repo: Path, stub: CustodyStub) -> None:
    token_file = Path(os.environ[CUSTODY_ADDRESS_ENV[1]])
    token_file.write_text("w" * 43, encoding="utf-8")

    with pytest.raises(CustodyError) as refused:
        connect(repo)

    assert refused.value.error_code == CustodyError.UNAVAILABLE
    assert "401" in str(refused.value)
    assert "w" * 43 not in str(refused.value) and stub.token not in str(refused.value)
    assert stub.requests == []  # nothing was asked of it past the refused handshake


def test_a_service_of_another_repository_is_not_used(repo: Path, stub: CustodyStub, tmp_path: Path) -> None:
    stub.root = tmp_path / "another"

    with pytest.raises(CustodyError, match="another repository") as refused:
        connect(repo)

    assert refused.value.error_code == CustodyError.UNAVAILABLE
    assert stub.data_requests() == []


def test_an_address_that_is_not_loopback_is_refused_by_name(repo: Path, stub: CustodyStub, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(CUSTODY_ADDRESS_ENV[0], "http://custody.example:8080")

    with pytest.raises(CustodyError, match="SPEC_KITTY_CUSTODY_URL") as refused:
        connect(repo)

    assert refused.value.error_code == CustodyError.UNAVAILABLE
    assert stub.requests == []


class _Starts:
    """The launcher's collaborators: a resolver that refuses for a named cause, counting the attempts to start."""

    def __init__(self, refusal: ServiceRefusal) -> None:
        self.refusal = refusal
        self.attempts = 0

    def resolve(self, service: str) -> ResolvedBinary:
        assert service == CUSTODY_SERVICE.service
        self.attempts += 1
        raise self.refusal


_NO_JAVA = ServiceRefusal(ServiceRefusalCode.UNSUPPORTED_PLATFORM, "no usable Java 25+ runtime", "install Java")


def test_when_none_runs_one_is_started_and_why_it_could_not_is_said(repo: Path) -> None:
    starts = _Starts(_NO_JAVA)

    with pytest.raises(CustodyError, match="no usable Java 25") as refused:
        connect(repo, env={}, launcher=ServiceLauncher(resolve=starts.resolve))

    assert refused.value.error_code == CustodyError.UNAVAILABLE
    assert refused.value.remedy == "install Java"
    assert starts.attempts == 1


def test_an_addressed_service_that_is_not_ready_is_not_used_nor_replaced_by_a_started_one(repo: Path, stub: CustodyStub) -> None:
    """The operator named a service: starting another would answer from one they did not choose."""
    stub.health = "draining"
    starts = _Starts(_NO_JAVA)

    with pytest.raises(CustodyError, match="not ready") as refused:
        connect(repo, launcher=ServiceLauncher(resolve=starts.resolve))

    assert refused.value.error_code == CustodyError.UNAVAILABLE
    assert starts.attempts == 0


def test_outside_a_repository_custody_is_unavailable(tmp_path: Path) -> None:
    with pytest.raises(CustodyError) as refused:
        connect(tmp_path, env={})

    assert refused.value.error_code == CustodyError.UNAVAILABLE


def _publish_endpoint(repo: Path, stub: CustodyStub, *, instance_id: str) -> None:
    """Write the endpoint file a running service publishes in its state directory (LAUNCH.md)."""
    state_dir = repo / ".git" / CUSTODY_SERVICE.state_directory
    state_dir.mkdir(mode=0o700)
    document = {
        "schema_version": 1,
        "host": "127.0.0.1",
        "port": int(stub.url.rsplit(":", 1)[1]),
        "token": stub.token,
        "instance_id": instance_id,
        "pid": os.getpid(),
        "protocol_versions": [1],
        "started_at": "2026-12-30T12:00:00+00:00",
        "contract": {"name": "undertaking-custody", "version": "0.4.0"},
        "working_drafts": False,
    }
    endpoint = state_dir / "endpoint.json"
    endpoint.write_text(json.dumps(document), encoding="utf-8")
    endpoint.chmod(0o600)


def test_a_service_running_for_this_repository_is_found_by_its_endpoint_file(repo: Path, stub: CustodyStub) -> None:
    stub.hold(C_ID, "charlie-01J7AAAA", C_REF, C_META)
    _publish_endpoint(repo, stub, instance_id=stub.instance_id)

    listing = connect(repo, env={}).undertakings()  # no address: the endpoint file alone

    assert [item.undertaking_id for item in listing.items] == [C_ID]


def test_an_endpoint_file_of_an_instance_that_is_gone_is_not_trusted(repo: Path, stub: CustodyStub) -> None:
    """Another process may answer on the port a crashed service left in its file."""
    _publish_endpoint(repo, stub, instance_id="01MB3BV7PYZ59XQNMA401XY3ZZ")

    starts = _Starts(_NO_JAVA)
    with pytest.raises(CustodyError) as refused:
        connect(repo, env={}, launcher=ServiceLauncher(resolve=starts.resolve))

    assert refused.value.error_code == CustodyError.UNAVAILABLE
    assert starts.attempts == 1  # a stale file: a service of this repository is started instead
    assert stub.data_requests() == []


@pytest.mark.skipif(os.name == "nt", reason="POSIX file modes")
def test_an_endpoint_file_others_can_read_is_refused_with_what_to_repair(repo: Path, stub: CustodyStub) -> None:
    """`service status` and `service stop` cannot help here, so the error names the folder itself."""
    _publish_endpoint(repo, stub, instance_id=stub.instance_id)
    state_dir = repo / ".git" / CUSTODY_SERVICE.state_directory
    (state_dir / "endpoint.json").chmod(0o644)

    with pytest.raises(CustodyError, match="SERVICE_ENDPOINT_EXPOSED") as refused:
        connect(repo, env={})

    assert refused.value.remedy is not None and str(state_dir) in refused.value.remedy
    assert stub.requests == []
