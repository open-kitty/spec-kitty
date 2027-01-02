"""A step's ``role`` is the authority leaving the step requires, decided at ``next`` (FR-017; Charter ADR-0097 decision 1).

A project supplies a Mission Type whose first step, ``frame``, declares ``role: operator`` and
whose second, ``decide``, declares none; the Mission is created and ``frame`` issued through the
real CLI. Leaving a step is then driven in-process through ``next``'s entry point
(``decide_next_via_runtime``), so a test-registered resolver can answer: Core ships none.

What is verified: under a resolver that answers "does not hold", leaving ``frame`` is refused
``AUTHORITY_NOT_HELD`` with the run left where it was (a later admitted ``next`` still leaves
``frame``); under a source no resolver can query, it proceeds as asserted with the notice
``AUTHORITY_SOURCE_UNAVAILABLE`` (Operator ruling "Never block for now", 26 Dec 2026); a step
that declares no role proceeds with no authority decided.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from runtime.next.runtime_bridge import decide_next_via_runtime
from specify_cli.core import authority
from specify_cli.core import charter_provider as cp
from tests._support.mission_layout import checkout_of
from tests._support.progression import progression_rows
from tests.core.test_charter_provider import _install, _Service

pytestmark = [pytest.mark.integration, pytest.mark.git_repo, pytest.mark.slow, pytest.mark.timeout(600), pytest.mark.usefixtures("real_events")]

_CLI = [sys.executable, "-m", "specify_cli"]
_TYPE = "settlement"
_SCHEME = "test-deciders"
_DEFINITION = f"""\
schema_version: '1.0'
id: {_TYPE}
title: Settlement
description: Frame a question under an operator's authority, decide it, and conclude.
steps:
- id: frame
  title: Frame
  role: operator
  prompt_path: steps/frame.prompt.md
- id: decide
  title: Decide
  prompt_path: steps/decide.prompt.md
- id: conclude
  title: Conclude
  prompt_path: steps/conclude.prompt.md
"""


class _Resolver:
    def __init__(self, answer: authority.Holding) -> None:
        self.answer = answer

    def holds(self, kind: str, actor: authority.Actor, source: authority.AuthoritySource) -> authority.Holding:
        return self.answer


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True)


def _run(repo: Path, env: dict[str, str], *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([*_CLI, *args], cwd=repo, env=env, capture_output=True, text=True, check=False)


def _json(text: str) -> dict[str, Any]:
    loaded: dict[str, Any] = json.JSONDecoder().raw_decode(text[text.index("{") :])[0]
    return loaded


@pytest.fixture
def framed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, str]:
    """A repository whose ``settlement`` Mission has ``frame`` issued; HOME isolated for both the CLI and this process."""
    repo = tmp_path / "repo"
    repo.mkdir()
    env = dict(os.environ)
    for key, name in (("HOME", "home"), ("XDG_CONFIG_HOME", "xc"), ("XDG_CACHE_HOME", "xcache"), ("XDG_DATA_HOME", "xd")):
        (tmp_path / name).mkdir()
        env[key] = str(tmp_path / name)
        monkeypatch.setenv(key, str(tmp_path / name))
    env.update(SPEC_KITTY_NO_UPGRADE_CHECK="1", SPEC_KITTY_NON_INTERACTIVE="1", COLUMNS="500", NO_COLOR="1")
    _git(repo, "init", "-q", "-b", "trunk")
    for key, value in (("user.name", "QA"), ("user.email", "qa@example.invalid"), ("commit.gpgsign", "false")):
        _git(repo, "config", key, value)
    (repo / ".kittify").mkdir()
    (repo / ".gitignore").write_text(".kittify/runtime/\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "root")
    source = tmp_path / "supply" / _TYPE
    (source / "steps").mkdir(parents=True)
    (source / f"{_TYPE}.mission-type.yaml").write_text(_DEFINITION, encoding="utf-8")
    for step in ("frame", "decide", "conclude"):
        (source / "steps" / f"{step}.prompt.md").write_text(f"# {step}\n\nDo this step.\n", encoding="utf-8")
    added = _run(repo, env, "mission-type", "add", str(source))
    assert added.returncode == 0, added.stdout + added.stderr
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "supply")
    created = _run(repo, env, "agent", "mission", "create", "settle", "--mission-type", _TYPE, "--json")
    assert created.returncode == 0, created.stdout + created.stderr
    slug = str(_json(created.stdout)["mission_slug"])
    _git(checkout_of(repo, slug), "add", "-A")
    _git(checkout_of(repo, slug), "commit", "-q", "--allow-empty", "-m", "create")
    issued = _run(repo, env, "next", "--agent", "claude", "--mission", slug, "--json", "--result", "success")
    assert issued.returncode == 0, issued.stdout + issued.stderr
    assert _json(issued.stdout)["step_id"] == "frame"
    monkeypatch.chdir(repo)
    return repo, slug


def _govern(repo: Path, monkeypatch: pytest.MonkeyPatch, source: str) -> None:
    pointer = repo / ".kittify" / "charter" / "charter-service.json"
    pointer.parent.mkdir(parents=True, exist_ok=True)
    pointer.write_text(json.dumps({"activation_id": "proj", "revision": "r1", "on_unavailable": "report"}), encoding="utf-8")
    monkeypatch.setenv(cp.URL_ENV, "http://127.0.0.1:18080")
    _install(monkeypatch, _Service(authority_source=source))


def _leave(repo: Path, slug: str) -> Any:
    return decide_next_via_runtime("claude", slug, "success", repo)


def test_leaving_a_step_whose_role_the_agent_does_not_hold_is_refused_and_nothing_is_advanced(framed: tuple[Path, str], monkeypatch: pytest.MonkeyPatch) -> None:
    repo, slug = framed
    _govern(repo, monkeypatch, f"{_SCHEME}:operators")

    with authority.resolver_registered(_SCHEME, _Resolver(authority.Holding.DOES_NOT_HOLD)):
        refused = _leave(repo, slug)
    with authority.resolver_registered(_SCHEME, _Resolver(authority.Holding.HOLDS)):
        admitted = _leave(repo, slug)

    assert (refused.kind, refused.error_code) == ("blocked", authority.AUTHORITY_NOT_HELD), refused.to_dict()
    assert "step 'frame'" in refused.reason and "'operator'" in refused.reason
    # The refused next wrote nothing: the run was still at ``frame``, so the admitted one leaves it.
    assert admitted.step_id == "decide", admitted.to_dict()
    assert admitted.to_dict()["authority"] == [{"kind": "operator", "basis": "verified", "source": f"{_SCHEME}:operators", "required_by": "step 'frame'"}]
    recorded = [payload.get("authority") for _kind, payload in progression_rows(repo, slug)]
    held = {"kind": "operator", "basis": "verified", "source": f"{_SCHEME}:operators"}
    assert recorded[-2:] == [held, held], "the rows that leave the step name the authority it was left under"


def test_leaving_a_step_under_a_source_no_resolver_can_query_proceeds_as_asserted_with_the_notice(
    framed: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, slug = framed
    _govern(repo, monkeypatch, "ldap://directory.example/ou=deciders")

    left = _leave(repo, slug)
    unroled = _leave(repo, slug)

    assert left.step_id == "decide", left.to_dict()
    (decision,) = left.to_dict()["authority"]
    assert (decision["kind"], decision["basis"], decision["notice"]["code"]) == ("operator", "asserted", authority.AUTHORITY_SOURCE_UNAVAILABLE)
    # ``decide`` declares no role: leaving it decides no authority.
    assert unroled.step_id == "conclude", unroled.to_dict()
    assert "authority" not in unroled.to_dict()
