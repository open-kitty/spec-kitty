"""In a governed project, every Mission Type surface takes the definition from Charter or refuses (Afterimage R2).

Commission Q6 and the Operator's rulings of 24 December 2026: ``mission-type list`` and
``show`` present what the Charter activation puts in force, ``add`` refuses,
``record`` and ``--amend-requirement-kinds`` record what Charter supplies (a local path
is refused), and ``design-context`` before creation reads the definition create would
record. When Charter refuses or cannot answer, the operation refuses with its code and
nothing is written. The commands run for real; only the Charter client is the double of
``tests/core/test_charter_provider.py`` (it is consumed, not owned).
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from runtime.next.mission_definition import FROZEN_DEFINITION_DIRNAME, PROVENANCE_FILE, frozen_definition, load_mission_definition
from specify_cli import app as cli_app
from specify_cli.core import charter_provider as cp
from specify_cli.core.governance_provider import POINTER_PATH, Established, provider_state
from specify_cli.design.context import DesignContextError, build_design_context
from tests._support.mission_definition import PINNED_DEFINITIONS, record_mission_type
from tests._support.requirement_kinds import with_requirement_kinds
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


def _govern(repo: Path, monkeypatch: pytest.MonkeyPatch, *, answering: bool = True) -> None:
    """Make ``repo`` governed through activation ``proj``; ``answering=False`` leaves no endpoint configured."""
    (repo / POINTER_PATH).parent.mkdir(parents=True, exist_ok=True)
    (repo / POINTER_PATH).write_text(json.dumps({"activation_id": "proj", "revision": "r1"}), encoding="utf-8")
    _install(monkeypatch, _Service(in_force_id=_TYPE))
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


# --- record / amend ----------------------------------------------------------------------------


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
_CHARTER_PROVENANCE = {
    "source": "charter",
    "activation": "proj",
    "revision": "sha256:listed",
    "governance_fingerprint": "fp-listed",
    "source_fingerprint": "sha256:source",
    "pack": "foundation",
}


def _recorded_without_kinds(repo: Path, tmp_path: Path, provenance: dict[str, str] | None = None) -> Path:
    """Record a definition without requirement_kinds into the Mission, as an earlier release did.

    ``provenance`` is what that release recorded; by default a project-supplied (local) definition.
    """
    from runtime.next.mission_definition import freeze_definition

    from specify_cli.requirement_mapping import RequirementKinds

    source = tmp_path / "pre-rc7" / _TYPE
    shutil.copytree(PINNED_DEFINITIONS / _TYPE, source)
    with_requirement_kinds(source, RequirementKinds())
    mission_dir = repo / "kitty-specs" / _SLUG
    if provenance is None:
        record_mission_type(mission_dir, _TYPE, source=source)
    else:
        freeze_definition(load_mission_definition(source), mission_dir, provenance)
    commit_all(repo, "a definition recorded before requirement kinds")
    return mission_dir


def test_amend_recovers_the_kinds_of_the_definition_the_mission_was_created_under(repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Case 1: recorded from Charter, and Charter serves the same pack from the same source: the kinds are recovered."""
    mission_dir = _recorded_without_kinds(repo, tmp_path, _CHARTER_PROVENANCE)
    _govern(repo, monkeypatch)

    code, payload = _run(repo, monkeypatch, "record", _SLUG, "--amend-requirement-kinds")

    assert code == 0, payload
    definition = load_mission_definition(mission_dir / FROZEN_DEFINITION_DIRNAME)
    assert {kind.prefix for kind in definition.requirement_kinds} == {"FR", "NFR"}
    provenance = yaml.safe_load((mission_dir / FROZEN_DEFINITION_DIRNAME / PROVENANCE_FILE).read_text(encoding="utf-8"))
    assert provenance["requirement_kinds_source"] == "Charter activation proj (revision sha256:listed)"
    assert (provenance["pack"], provenance["source_fingerprint"]) == ("foundation", "sha256:source")


@pytest.mark.parametrize(
    ("provenance", "answering"),
    [
        ({**_CHARTER_PROVENANCE, "source_fingerprint": "sha256:earlier"}, True),
        ({**_CHARTER_PROVENANCE, "pack": "another-pack"}, True),
        (None, True),
        (None, False),
    ],
    ids=["revised-since", "another-pack", "local-provenance", "local-provenance-charter-down"],
)
def test_an_amendment_that_would_introduce_kinds_is_refused_and_writes_nothing(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, provenance: dict[str, str] | None, answering: bool
) -> None:
    """Cases 2 and 3: a revised definition, or one of local or unknown provenance, is not amended from Charter.

    A local provenance is refused before Charter is asked, so it refuses the same way when Charter is down.
    """
    mission_dir = _recorded_without_kinds(repo, tmp_path, provenance)
    digest = frozen_definition(mission_dir).digest  # type: ignore[union-attr]
    _govern(repo, monkeypatch, answering=answering)
    before = _tree(repo)
    progression = (mission_dir / _PROGRESSION).read_bytes()

    code, payload = _run(repo, monkeypatch, "record", _SLUG, "--amend-requirement-kinds")

    assert code == 1
    assert _error_code(payload) == "AMEND_PROVENANCE_NOT_ESTABLISHED"
    _assert_untouched(repo, before, progression, digest)


@pytest.mark.parametrize("supplied_path", [False, True], ids=["charter-unavailable", "local-path"])
def test_a_refused_amendment_leaves_the_recorded_definition_and_its_digest_untouched(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, supplied_path: bool
) -> None:
    """Q4 and #8497: a refused write leaves the record, its digest and the progression record (mission-events.jsonl) as they were."""
    mission_dir = _recorded_without_kinds(repo, tmp_path, _CHARTER_PROVENANCE)
    digest = frozen_definition(mission_dir).digest  # type: ignore[union-attr]
    _govern(repo, monkeypatch, answering=supplied_path)
    before = _tree(repo)
    progression = (repo / "kitty-specs" / _SLUG / _PROGRESSION).read_bytes()
    args = ["record", _SLUG, *([str(PINNED_DEFINITIONS / _TYPE)] if supplied_path else []), "--amend-requirement-kinds"]

    code, payload = _run(repo, monkeypatch, *args)

    assert code == 1
    assert _error_code(payload) == ("MISSION_DEFINITION_GOVERNED" if supplied_path else "CHARTER_NOT_CONFIGURED")
    _assert_untouched(repo, before, progression, digest)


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
    from specify_cli.missions._substantive import GAP_KINDS_NOT_RECORDED, GAP_NO_DEFINITION

    _local_copy(repo)
    if governed:
        _govern(repo, monkeypatch)

    _, salvage = _requirement_kinds_gap_remediation(GAP_NO_DEFINITION, _SLUG, _TYPE, repo)
    _, amend = _requirement_kinds_gap_remediation(GAP_KINDS_NOT_RECORDED, _SLUG, _TYPE, repo)

    path = "" if governed else f" .kittify/mission-types/{_TYPE}"
    assert salvage[0] == f"spec-kitty mission-type record {_SLUG}{path}"
    assert amend[0] == f"spec-kitty mission-type record {_SLUG}{path} --amend-requirement-kinds"
