"""Who Core records as acting from this machine (#7907)."""

from __future__ import annotations

from pathlib import Path

import pytest

from specify_cli.bootstrap.env_file import load_operator_env_file
from specify_cli.core.local_operator import local_actor, local_operator

pytestmark = [pytest.mark.unit, pytest.mark.fast]


@pytest.fixture(autouse=True)
def _nobody_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("SPEC_KITTY_OPERATOR", "CLAUDE_CODE_ENTRYPOINT", "CODEX_CLI"):
        monkeypatch.delenv(name, raising=False)


@pytest.mark.parametrize(
    ("configured", "recorded"),
    [("", "operator"), ("  \t", "operator"), ("  Zoë\tvan  Dijk\n", "Zoë van Dijk"), ("team-member-7", "team-member-7")],
)
def test_the_configured_name_is_recorded_else_a_neutral_word(monkeypatch: pytest.MonkeyPatch, configured: str, recorded: str) -> None:
    monkeypatch.setenv("SPEC_KITTY_OPERATOR", configured)
    assert local_operator() == recorded


@pytest.mark.parametrize("unusable", ["migration:backfill", "claude:opus:impl", "Ann\x1b[31m"])
def test_a_name_that_would_read_as_something_else_is_reported_and_not_recorded(monkeypatch: pytest.MonkeyPatch, unusable: str) -> None:
    monkeypatch.setenv("SPEC_KITTY_OPERATOR", unusable)
    with pytest.warns(UserWarning, match="SPEC_KITTY_OPERATOR is not used"):
        assert local_operator() == "operator"


def test_a_recognised_agent_is_not_recorded_as_the_person(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SPEC_KITTY_OPERATOR", "Ann Example")
    assert local_actor() == "Ann Example"
    monkeypatch.setenv("CLAUDE_CODE_ENTRYPOINT", "cli")
    assert local_actor() == "claude"


def test_two_people_on_one_project_name_themselves_in_their_own_files(tmp_path: Path) -> None:
    """The project commits one pointer; each person's file, and a checkout's own override, give the name."""
    project = tmp_path / "project"
    (project / ".kittify").mkdir(parents=True)
    (project / ".kittify" / "config.yaml").write_text("env_file: ${SPEC_KITTY_HOME}/me.env\n", encoding="utf-8")
    names = {}
    for person in ("ann", "bo"):
        home = tmp_path / person
        home.mkdir()
        (home / "me.env").write_text(f"SPEC_KITTY_OPERATOR={person}\n", encoding="utf-8")
        environ = {"SPEC_KITTY_HOME": str(home)}
        load_operator_env_file(start=project, environ=environ)
        names[person] = environ["SPEC_KITTY_OPERATOR"]
    assert names == {"ann": "ann", "bo": "bo"}

    (project / ".kittify" / ".kitty.env").write_text("SPEC_KITTY_OPERATOR=Ann (client work)\n", encoding="utf-8")
    environ = {"SPEC_KITTY_HOME": str(tmp_path / "ann")}
    load_operator_env_file(start=project, environ=environ)
    assert environ["SPEC_KITTY_OPERATOR"] == "Ann (client work)"
