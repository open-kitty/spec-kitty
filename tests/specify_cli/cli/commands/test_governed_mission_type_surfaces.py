"""In a governed project, every Mission Type surface takes the definition from Charter or refuses (Afterimage R2).

Commission Q6 and the Operator's rulings of 24 December 2026: ``mission-type list`` and
``show`` present what the Charter activation puts in force, ``add`` refuses,
``record`` records what Charter supplies (a local path is refused), and ``design-context`` before creation reads the definition create would
record. When Charter refuses or cannot answer, the operation refuses with its code and
nothing is written. The commands run for real; only the Charter client is the double of
``tests/core/test_charter_provider.py`` (it is consumed, not owned).
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
import typer
import yaml
from typer.testing import CliRunner

from runtime.next.mission_definition import FROZEN_DEFINITION_DIRNAME, PROVENANCE_FILE, frozen_definition, load_mission_definition
from specify_cli import app as cli_app
from specify_cli.core import charter_provider as cp
from specify_cli.core.governance_provider import POINTER_PATH, Established, provider_state
from specify_cli.design.context import DesignContextError, build_design_context
from tests._support.mission_definition import PINNED_DEFINITIONS, record_mission_type
from tests.core.test_charter_provider import _install, _Service
from tests.runtime._next_mission_scaffold import commit_all, scaffold_software_dev

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

_SLUG = "042-governed-salvage"
_TYPE = "software-dev"


def _tree(directory: Path) -> dict[str, bytes]:
    """Every file under ``directory`` (``.git`` aside) and its bytes."""
    return {
        path.relative_to(directory).as_posix(): path.read_bytes()
        for path in sorted(directory.rglob("*"))
        if path.is_file() and ".git" not in path.relative_to(directory).parts
    }


def _govern(repo: Path, monkeypatch: pytest.MonkeyPatch, *, answering: bool = True, served_id: str | None = None) -> None:
    """Make ``repo`` governed through activation ``proj``; ``answering=False`` leaves no endpoint configured.

    ``served_id`` makes Charter serve a definition carrying another Mission Type's id.
    """
    (repo / POINTER_PATH).parent.mkdir(parents=True, exist_ok=True)
    (repo / POINTER_PATH).write_text(json.dumps({"activation_id": "proj", "revision": "r1"}), encoding="utf-8")
    _install(monkeypatch, _Service(in_force_id=_TYPE, served_id=served_id))
    if answering:
        monkeypatch.setenv(cp.URL_ENV, "http://127.0.0.1:18080")
    else:
        monkeypatch.delenv(cp.URL_ENV, raising=False)


def _local_copy(repo: Path) -> Path:
    """A local definition of the same type that differs from Charter's: governed surfaces must not show or use it."""
    local = repo / ".kittify" / "mission-types" / _TYPE
    local.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(PINNED_DEFINITIONS / _TYPE, local)
    return local


def _run(repo: Path, monkeypatch: pytest.MonkeyPatch, *args: str) -> tuple[int, dict[str, object]]:
    monkeypatch.chdir(repo)
    outcome = CliRunner().invoke(cli_app, ["mission-type", *args, "--json"])
    assert outcome.exception is None or isinstance(outcome.exception, SystemExit), outcome.output
    payload: dict[str, object] = json.loads(outcome.output[outcome.output.find("{") :])
    return outcome.exit_code, payload


def _error_code(payload: dict[str, object]) -> object:
    error = payload.get("error")
    return error.get("code") if isinstance(error, dict) else payload.get("error_code")


_PROGRESSION = "mission-events.jsonl"


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A committed software-dev Mission that records no definition (salvage after an upgrade), with a progression record."""
    repo = scaffold_software_dev(tmp_path / "repo", _SLUG)
    mission_dir = repo / "kitty-specs" / _SLUG
    shutil.rmtree(mission_dir / FROZEN_DEFINITION_DIRNAME)
    progression = mission_dir / _PROGRESSION
    if not progression.exists():
        progression.write_text(json.dumps({"type": "MissionNextInvoked", "mission_slug": _SLUG}) + "\n", encoding="utf-8")
    commit_all(repo, "a Mission without a recorded definition")
    return repo


def _assert_untouched(repo: Path, before: dict[str, bytes], progression: bytes, digest: str | None) -> None:
    """A refused write leaves the progression record, the recorded definition and its digest, and every other file, as they were."""
    mission_dir = repo / "kitty-specs" / _SLUG
    assert (mission_dir / _PROGRESSION).read_bytes() == progression
    recorded = frozen_definition(mission_dir) if (mission_dir / FROZEN_DEFINITION_DIRNAME).exists() else None
    assert (recorded.digest if recorded is not None else None) == digest
    assert _tree(repo) == before


# --- list / show / add -------------------------------------------------------------------------


def test_list_presents_what_charter_puts_in_force_not_the_local_store(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _local_copy(repo)
    (repo / ".kittify" / "mission-types" / "local-only").mkdir()
    _govern(repo, monkeypatch)

    code, payload = _run(repo, monkeypatch, "list")

    assert code == 0, payload
    assert payload["mission_types"] == [{"id": _TYPE, "title": None, "error": None, "pack": "foundation"}]
    assert payload["governance"] == {"source": "charter", "activation": "proj", "revision": "sha256:listed", "governance_fingerprint": "fp-listed"}


def test_list_refuses_when_charter_cannot_answer_and_shows_nothing_local(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _local_copy(repo)
    _govern(repo, monkeypatch, answering=False)

    code, payload = _run(repo, monkeypatch, "list")

    assert code == 1
    assert _error_code(payload) == "CHARTER_NOT_CONFIGURED"
    assert "mission_types" not in payload


def test_show_presents_charters_definition_not_the_local_copy(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _local_copy(repo)
    _govern(repo, monkeypatch)

    code, payload = _run(repo, monkeypatch, "show", _TYPE)

    assert code == 0, payload
    assert payload["steps"] == ["specify", "plan"] and payload["on_demand_steps"] == ["retro"]
    assert payload["path"] is None
    assert payload["governance"] == {"source": "charter", "activation": "proj", "revision": "sha256:listed", "pack": "foundation"}


def test_show_refuses_a_type_charter_does_not_put_in_force(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _local_copy(repo)
    _govern(repo, monkeypatch)

    code, payload = _run(repo, monkeypatch, "show", "research")

    assert code == 1
    assert _error_code(payload) == cp.MISSION_TYPE_NOT_IN_FORCE


def test_add_refuses_in_a_governed_project_and_writes_nothing(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _govern(repo, monkeypatch)
    before = _tree(repo)

    code, payload = _run(repo, monkeypatch, "add", str(PINNED_DEFINITIONS / _TYPE))

    assert code == 1
    assert _error_code(payload) == "MISSION_DEFINITION_GOVERNED"
    message = str(payload["error"])
    assert "register the pack that holds it with Charter" in message and "put it in force in activation proj" in message
    assert _tree(repo) == before


def test_add_is_unchanged_without_a_provider(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    code, payload = _run(repo, monkeypatch, "add", str(PINNED_DEFINITIONS / _TYPE))

    assert code == 0, payload
    assert (repo / ".kittify" / "mission-types" / _TYPE).is_dir()


# --- record ------------------------------------------------------------------------------------


def test_record_records_the_definition_charter_supplies(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _local_copy(repo)
    _govern(repo, monkeypatch)

    code, payload = _run(repo, monkeypatch, "record", _SLUG)

    assert code == 0, payload
    mission_dir = repo / "kitty-specs" / _SLUG
    definition = frozen_definition(mission_dir)
    assert definition is not None
    assert [step.id for step in definition.steps] == ["specify", "plan"]
    provenance = yaml.safe_load((mission_dir / FROZEN_DEFINITION_DIRNAME / PROVENANCE_FILE).read_text(encoding="utf-8"))
    assert provenance["source"] == "charter"
    assert (provenance["activation"], provenance["revision"], provenance["pack"]) == ("proj", "sha256:listed", "foundation")
    assert provenance["recorded_after_creation"] is True
    assert provenance["sha256"] == definition.digest


def test_record_refuses_a_local_path_in_a_governed_project(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _govern(repo, monkeypatch)
    before = _tree(repo)
    progression = (repo / "kitty-specs" / _SLUG / _PROGRESSION).read_bytes()

    code, payload = _run(repo, monkeypatch, "record", _SLUG, str(PINNED_DEFINITIONS / _TYPE))

    assert code == 1
    assert _error_code(payload) == "MISSION_DEFINITION_GOVERNED"
    _assert_untouched(repo, before, progression, None)


def test_record_refuses_when_charter_cannot_answer_and_records_nothing(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The research's run C R10: an unreachable provider used to let a local definition into the Mission, exit 0."""
    _govern(repo, monkeypatch, answering=False)
    before = _tree(repo)
    progression = (repo / "kitty-specs" / _SLUG / _PROGRESSION).read_bytes()

    code, payload = _run(repo, monkeypatch, "record", _SLUG)

    assert code == 1
    assert _error_code(payload) == "CHARTER_NOT_CONFIGURED"
    _assert_untouched(repo, before, progression, None)


def test_record_needs_the_type_for_a_mission_whose_meta_names_none(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    meta_path = repo / "kitty-specs" / _SLUG / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta.pop("mission_type", None)
    meta_path.write_text(json.dumps(meta), encoding="utf-8")
    _govern(repo, monkeypatch)
    before = _tree(repo)
    progression = (repo / "kitty-specs" / _SLUG / _PROGRESSION).read_bytes()

    code, payload = _run(repo, monkeypatch, "record", _SLUG)

    assert code == 1
    assert _error_code(payload) == "MISSION_TYPE_NOT_CHOSEN"
    _assert_untouched(repo, before, progression, None)

    code, payload = _run(repo, monkeypatch, "record", _SLUG, "--mission-type", _TYPE)

    assert code == 0, payload
    assert frozen_definition(repo / "kitty-specs" / _SLUG) is not None


#: The provenance ``agent mission create`` records from the test double's Charter (pack and source it serves).
def test_record_without_a_path_is_refused_without_a_provider(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    before = _tree(repo)
    progression = (repo / "kitty-specs" / _SLUG / _PROGRESSION).read_bytes()

    code, payload = _run(repo, monkeypatch, "record", _SLUG)

    assert code == 1
    assert _error_code(payload) == "MISSION_DEFINITION_SOURCE_REQUIRED"
    _assert_untouched(repo, before, progression, None)


# --- design-context ----------------------------------------------------------------------------


def test_design_context_before_creation_reads_the_definition_create_would_record(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _local_copy(repo)
    _govern(repo, monkeypatch)

    context = build_design_context(repo, None, "specify", _TYPE)

    assert context["action_sequence"] == ["specify", "plan"]
    assert context["mission_types"] == [_TYPE]
    # The digest equals the one ``agent mission create`` records from the same provider read.
    state = provider_state(repo)
    assert isinstance(state, Established)
    served = cp.obtain_definition(state, _TYPE, repo.parent / "served")
    assert isinstance(served, cp.RecordedDefinition)
    assert context["definition_digest"] == load_mission_definition(served.directory).digest


def test_design_context_before_creation_refuses_when_charter_cannot_answer(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _local_copy(repo)
    _govern(repo, monkeypatch, answering=False)

    with pytest.raises(DesignContextError) as refused:
        build_design_context(repo, None, "specify", _TYPE)

    assert refused.value.code == "CHARTER_NOT_CONFIGURED"


def test_design_context_of_a_mission_in_flight_continues_under_its_recorded_definition(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Ruling B (#8501): an existing Mission is never refused for want of Charter's definition."""
    mission_dir = repo / "kitty-specs" / _SLUG
    record_mission_type(mission_dir, _TYPE)
    commit_all(repo, "a recorded definition")
    recorded = frozen_definition(mission_dir)
    _govern(repo, monkeypatch, answering=False)
    (repo / POINTER_PATH).write_text(json.dumps({"activation_id": "proj", "revision": "r1", "on_unavailable": "report"}), encoding="utf-8")

    context = build_design_context(repo, _SLUG, "specify")

    assert recorded is not None and context["definition_digest"] == recorded.digest
    assert context["governance"]["governance_gap"]["code"] == "CHARTER_NOT_CONFIGURED"


# --- remediation that names the record command ---------------------------------------------------


@pytest.mark.parametrize("governed", [True, False], ids=["governed", "ungoverned"])
def test_setup_plan_names_the_record_command_the_project_accepts(repo: Path, monkeypatch: pytest.MonkeyPatch, governed: bool) -> None:
    """In a governed project the printed command carries no path, which record would refuse."""
    from specify_cli.cli.commands.agent.mission_setup_plan import _requirement_kinds_gap_remediation
    from specify_cli.missions._substantive import GAP_NO_DEFINITION

    _local_copy(repo)
    if governed:
        _govern(repo, monkeypatch)

    _, salvage = _requirement_kinds_gap_remediation(GAP_NO_DEFINITION, _SLUG, _TYPE, repo)

    path = "" if governed else f" .kittify/mission-types/{_TYPE}"
    assert salvage[0] == f"spec-kitty mission-type record {_SLUG}{path}"


# --- init --mission-type ---------------------------------------------------------------------------


@pytest.mark.parametrize("governed", [True, False], ids=["governed", "ungoverned"])
def test_init_refuses_a_local_definition_in_a_governed_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, governed: bool) -> None:
    """Before init writes anything: governed, ``--mission-type <path>`` refuses and points to pack activation."""
    import io

    from rich.console import Console

    from specify_cli.cli.commands import init as init_mod

    project = tmp_path / "project"
    project.mkdir()
    if governed:
        _govern(project, monkeypatch)
    out = io.StringIO()
    monkeypatch.setattr(init_mod, "_console", Console(file=out, width=400))
    before = _tree(project)

    if governed:
        with pytest.raises(typer.Exit) as refused:
            init_mod._check_requested_mission_types([PINNED_DEFINITIONS / _TYPE], initialized=False, project_path=project)
        assert refused.value.exit_code == 1
        assert "MISSION_DEFINITION_GOVERNED" in out.getvalue() and "register the pack" in out.getvalue()
    else:
        init_mod._check_requested_mission_types([PINNED_DEFINITIONS / _TYPE], initialized=False, project_path=project)
    assert _tree(project) == before


# --- migrate backfill-mission-type ---------------------------------------------------------------


@pytest.mark.parametrize("governed", [True, False], ids=["governed", "ungoverned"])
def test_backfill_does_not_count_the_local_store_as_backing_in_a_governed_project(repo: Path, monkeypatch: pytest.MonkeyPatch, governed: bool) -> None:
    """Governed: a local copy backs nothing, so a legacy Mission is left for `record`; ungoverned: unchanged."""
    from specify_cli.migration.backfill_mission_type import RecordedDefinitions, backfill_mission_mission_type

    mission_dir = repo / "kitty-specs" / _SLUG
    meta = json.loads((mission_dir / "meta.json").read_text(encoding="utf-8"))
    meta.pop("mission_type", None)
    meta["mission"] = _TYPE  # the legacy field
    (mission_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    _local_copy(repo)
    if governed:
        _govern(repo, monkeypatch)
    before = (mission_dir / "meta.json").read_bytes()

    result = backfill_mission_mission_type(mission_dir, definitions=RecordedDefinitions(repo))

    if governed:
        assert result.action == "needs_manual_resolution"
        assert f"spec-kitty mission-type record {_SLUG} --mission-type {_TYPE}" in str(result.reason)
        assert (mission_dir / "meta.json").read_bytes() == before
    else:
        assert result.action == "wrote", result
        assert json.loads((mission_dir / "meta.json").read_text(encoding="utf-8"))["mission_type"] == _TYPE


@pytest.mark.parametrize("governed", [True, False], ids=["governed", "ungoverned"])
def test_remediation_hints_print_the_record_command_the_project_accepts(repo: Path, monkeypatch: pytest.MonkeyPatch, governed: bool) -> None:
    """Governed: no path (record would refuse one); an untyped Mission also needs --mission-type. Ungoverned: unchanged."""
    from specify_cli.cli.commands.agent.tasks_parsing_validation import _unrecorded_definition_refusal
    from specify_cli.migration.mission_state import mission_type_indeterminate_route
    from specify_cli.upgrade.incumbent_notice import collect_notice

    if governed:
        _govern(repo, monkeypatch)
    mission_dir = repo / "kitty-specs" / _SLUG

    readiness = _unrecorded_definition_refusal(mission_dir, _SLUG, repo)
    route = mission_type_indeterminate_route(repo, _SLUG)
    notice = collect_notice(repo, crosses_release=False, include_generated=False)

    assert readiness is not None
    if governed:
        assert readiness[-1] == f"Record one with: spec-kitty mission-type record {_SLUG}"
        assert f"`spec-kitty mission-type record {_SLUG} --mission-type <id>`" in route
        assert notice.record_command == "spec-kitty mission-type record <mission>"
    else:
        assert readiness[-1] == f"Record one with: spec-kitty mission-type record {_SLUG} <definition>"
        assert f"`spec-kitty mission-type record {_SLUG} <definition>`" in route
        assert notice.record_command == "spec-kitty mission-type record <mission> <definition>"


# --- one read: a definition served under another id is refused everywhere (#8541) ----------------


def test_show_refuses_a_definition_charter_served_under_another_id(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _govern(repo, monkeypatch, served_id="research")

    code, payload = _run(repo, monkeypatch, "show", _TYPE)

    assert code == 1
    assert _error_code(payload) == "MISSION_DEFINITION_ID_MISMATCH"


def test_design_context_refuses_a_definition_charter_served_under_another_id(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _govern(repo, monkeypatch, served_id="research")

    with pytest.raises(DesignContextError) as refused:
        build_design_context(repo, None, "specify", _TYPE)

    assert refused.value.code == "MISSION_DEFINITION_ID_MISMATCH"


def test_record_refuses_a_definition_charter_served_under_another_id_and_records_nothing(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _govern(repo, monkeypatch, served_id="research")
    before = _tree(repo)
    progression = (repo / "kitty-specs" / _SLUG / _PROGRESSION).read_bytes()

    code, payload = _run(repo, monkeypatch, "record", _SLUG)

    assert code == 1
    assert _error_code(payload) == "MISSION_DEFINITION_ID_MISMATCH"
    _assert_untouched(repo, before, progression, None)
