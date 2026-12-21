"""``spec-kitty charter context``: what the command reports for each governance-provider situation.

The situations themselves are covered in ``test_governance_provider.py``; these
tests cover the command's contract on top of them: a provider's guidance is
printed and exits 0, every other situation names its code and exits 1, ``--json``
carries the same outcome with the activation it came from, and nothing local is
shown in place of a provider.
"""

from __future__ import annotations

import json
import sys
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from specify_cli.cli.commands.charter import app
from specify_cli.core import governance_provider as gp

pytestmark = [pytest.mark.unit]

_POINTER = {"activation_id": "proj", "revision": "r1", "arrangement": "prepared"}


@pytest.fixture()
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    subprocess.run(["git", "init", "-q", "-b", "main", str(tmp_path)], check=True)
    (tmp_path / ".kittify").mkdir()
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _establish(project: Path) -> None:
    path = project / gp.POINTER_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(_POINTER), encoding="utf-8")


def _context(*extra: str) -> tuple[int, str]:
    result = CliRunner().invoke(app, ["context", *extra], terminal_width=400)
    return result.exit_code, result.output


def test_without_a_provider_nothing_local_is_shown(project: Path) -> None:
    charter = project / ".kittify" / "charter" / "charter.md"
    charter.parent.mkdir(parents=True)
    charter.write_text("# Local charter\n\nDIRECTIVE_LOCAL_ONLY\n", encoding="utf-8")

    code, output = _context("--action", "implement", "--json")

    assert code == 1
    payload = json.loads(output)
    assert payload["code"] == gp.NOT_ESTABLISHED_CODE and payload["success"] is False
    assert "DIRECTIVE_LOCAL_ONLY" not in output


def test_an_established_provider_that_cannot_be_asked_names_its_code(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _establish(project)
    monkeypatch.setitem(sys.modules, "openkitty_charter_client", None)  # the client is not installed, whatever this environment has

    code, output = _context("--action", "implement")

    assert code == 1
    assert f"Error ({gp.UnavailableCode.CLIENT_MISSING.value})" in output
    assert "Charter activation proj" in output


def test_the_providers_answer_is_printed_with_its_provenance(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _establish(project)
    monkeypatch.setattr(gp, "_ask", lambda state, **_: gp.Answered("proj", "r1", "fp", "- directive D1 [required]"))

    code, output = _context("--action", "implement", "--json")

    assert code == 0, output
    payload = json.loads(output)
    assert payload["success"] is True and "code" not in payload
    assert (payload["activation"], payload["revision"]) == ("proj", "r1")
    assert "directive D1" in payload["text"]


def test_an_explicit_refusal_is_reported_with_the_providers_code(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _establish(project)
    monkeypatch.setattr(gp, "_ask", lambda state, **_: gp.ProviderRefused("proj", "CHARTER_REFUSED", "mission type not in force"))

    code, output = _context("--action", "implement")

    assert code == 1
    assert "Error (CHARTER_REFUSED)" in output


def test_an_action_or_a_selector_is_required(project: Path) -> None:
    code, output = _context()

    assert code == 1
    assert "--action is required" in output
