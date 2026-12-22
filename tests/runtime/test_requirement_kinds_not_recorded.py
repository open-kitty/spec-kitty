"""setup-plan refuses a Mission whose spec gate cannot run, and the way forward (#8446, Operator ruling 2026-12-22).

A Mission recorded before Charter rc.7 / Open Packs v0.3.0 carries a definition with no
``requirement_kinds``; a Mission from an earlier release records no definition at all.
``setup-plan`` refuses both with ``REQUIREMENT_KINDS_NOT_RECORDED`` and prints the
command that unblocks it: ``mission-type record <mission> <path>`` for the second,
``mission-type record <mission> <path> --amend-requirement-kinds`` for the first. The
amendment copies only the supplied definition's ``requirement_kinds`` into the record.
"""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml
from typer.testing import CliRunner

from specify_cli import app as cli_app
from specify_cli.cli.commands.agent import mission as mission_mod
from specify_cli.missions._substantive import GAP_KINDS_NOT_RECORDED, GAP_TYPE_GATES_NO_KIND, requirement_kinds_gap
from specify_cli.requirement_mapping import RequirementKinds
from tests._support.mission_definition import PINNED_DEFINITIONS, record_mission_type
from tests._support.requirement_kinds import declare, with_requirement_kinds
from tests.runtime._next_mission_scaffold import commit_all, scaffold_software_dev

pytestmark = [pytest.mark.git_repo]

_SLUG = "042-parity-oracle"
_NFR_ONLY = "# Spec\n\n## Requirements\n\n| NFR-001 | Latency | p95 under 300ms. |\n"
_FR_ROW = "# Spec\n\n## Requirements\n\n| FR-001 | Export | Operators can export the ledger as CSV. |\n"


def _definition(tmp_path: Path, mission_type: str, kinds: RequirementKinds | None) -> Path:
    """A copy of the pinned ``mission_type``; with ``kinds=None`` it carries no ``requirement_kinds`` key (pre-rc.7)."""
    (tmp_path / "definitions").mkdir(exist_ok=True)
    directory = Path(tempfile.mkdtemp(dir=tmp_path / "definitions")) / mission_type
    shutil.copytree(PINNED_DEFINITIONS / mission_type, directory)
    return with_requirement_kinds(directory, kinds if kinds is not None else RequirementKinds())


def _mission(tmp_path: Path, spec: str, *, record: Path | None, recorded: bool = True) -> tuple[Path, Path]:
    """A committed software-dev Mission recording ``record`` (or no definition when ``recorded`` is False)."""
    repo = scaffold_software_dev(tmp_path / "repo", _SLUG)
    mission_dir = repo / "kitty-specs" / _SLUG
    shutil.rmtree(mission_dir / "mission-type")
    if recorded:
        record_mission_type(mission_dir, "software-dev", source=record)
    (mission_dir / "spec.md").write_text(spec, encoding="utf-8")
    commit_all(repo, "a Mission and its spec")
    return repo, mission_dir


def _setup_plan(repo: Path, mission_dir: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, object]:
    """The real ``setup-plan`` command, with the git preflight and branch context stubbed (synthetic main)."""
    monkeypatch.setenv("SPEC_KITTY_ALLOW_PROTECTED_BRANCH_COMMITS", "1")
    with (
        patch.object(mission_mod, "locate_project_root", return_value=repo),
        patch.object(mission_mod, "_enforce_git_preflight"),
        patch.object(mission_mod, "_find_feature_directory", return_value=mission_dir),
        patch.object(mission_mod, "_show_branch_context", return_value=("main", "main")),
        patch.object(mission_mod, "get_current_branch", return_value="main"),
        patch.object(mission_mod, "_resolve_feature_target_branch", return_value="main"),
    ):
        result = CliRunner().invoke(mission_mod.app, ["setup-plan", "--json", "--mission", _SLUG], catch_exceptions=False)
    output = result.output.strip()
    payload: dict[str, object] = json.loads(output[output.find("{") : output.rfind("}") + 1])
    return payload


def _record(repo: Path, monkeypatch: pytest.MonkeyPatch, *args: str) -> tuple[int, dict[str, object]]:
    monkeypatch.chdir(repo)
    outcome = CliRunner().invoke(cli_app, ["mission-type", "record", _SLUG, *args, "--json"])
    assert outcome.exception is None or isinstance(outcome.exception, SystemExit), outcome.output
    payload: dict[str, object] = json.loads(outcome.output[outcome.output.find("{") :])
    return outcome.exit_code, payload


def _tree(directory: Path) -> dict[str, bytes]:
    return {path.relative_to(directory).as_posix(): path.read_bytes() for path in sorted(directory.rglob("*")) if path.is_file()}


def test_setup_plan_refuses_a_mission_recorded_before_requirement_kinds_with_the_amend_command(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, mission_dir = _mission(tmp_path, _FR_ROW, record=_definition(tmp_path, "software-dev", None))

    payload = _setup_plan(repo, mission_dir, monkeypatch)

    assert payload["error_code"] == "REQUIREMENT_KINDS_NOT_RECORDED"
    assert payload["requirement_kinds_gap"] == GAP_KINDS_NOT_RECORDED
    remediation = payload["remediation"]
    assert isinstance(remediation, list)
    assert remediation[0].startswith(f"spec-kitty mission-type record {_SLUG} ")
    assert remediation[0].endswith(" --amend-requirement-kinds")
    assert remediation[1] == f"spec-kitty agent mission setup-plan --mission {_SLUG} --json"
    assert "before requirement kinds existed" in str(payload["error"])


def test_setup_plan_refuses_a_mission_with_no_recorded_definition_naming_the_salvage_command(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, mission_dir = _mission(tmp_path, _FR_ROW, record=None, recorded=False)

    payload = _setup_plan(repo, mission_dir, monkeypatch)

    assert payload["error_code"] == "REQUIREMENT_KINDS_NOT_RECORDED"
    remediation = payload["remediation"]
    assert isinstance(remediation, list)
    assert remediation[0].startswith(f"spec-kitty mission-type record {_SLUG} ")
    assert "--amend-requirement-kinds" not in remediation[0]
    assert "records no Mission Type definition" in str(payload["error"])


def test_amend_copies_only_the_requirement_kinds_and_then_the_gated_rule_applies(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, mission_dir = _mission(tmp_path, _NFR_ONLY, record=_definition(tmp_path, "software-dev", None))
    record = mission_dir / "mission-type"
    before = _tree(record)
    old_provenance = yaml.safe_load((record / "provenance.yaml").read_text(encoding="utf-8"))

    code, payload = _record(repo, monkeypatch, str(PINNED_DEFINITIONS / "software-dev"), "--amend-requirement-kinds")

    assert code == 0, payload
    assert payload["requirement_kinds_amended"] is True
    after = _tree(record)
    assert set(after) == set(before)
    for name, content in before.items():
        if name == "provenance.yaml":
            continue
        if name.endswith(".mission-type.yaml"):
            # The recorded bytes stay as recorded; only the requirement_kinds block follows them.
            assert after[name].startswith(content)
            appended = yaml.safe_load(after[name][len(content) :])
            assert list(appended) == ["requirement_kinds"]
        else:
            assert after[name] == content, name
    provenance = yaml.safe_load((record / "provenance.yaml").read_text(encoding="utf-8"))
    assert provenance["superseded_sha256"] == old_provenance["sha256"]
    assert provenance["sha256"] != old_provenance["sha256"]
    assert provenance["requirement_kinds_source"] == str(PINNED_DEFINITIONS / "software-dev")
    assert provenance["requirement_kinds_amended_at"] and provenance["requirement_kinds_source_sha256"]
    assert {key: value for key, value in provenance.items() if key in old_provenance and key != "sha256"} == {
        key: value for key, value in old_provenance.items() if key != "sha256"
    }
    assert RequirementKinds.for_mission(mission_dir).gated == frozenset({"FR"})

    # The refusal clears, and the gated substance rule applies: an NFR-only spec is not substantive.
    commit_all(repo, "amended record")
    payload = _setup_plan(repo, mission_dir, monkeypatch)
    assert payload.get("error_code") == "SPEC_NOT_SUBSTANTIVE_OR_UNCOMMITTED", payload
    assert "(FR)" in str(payload["blocked_reason"])

    (mission_dir / "spec.md").write_text(_FR_ROW, encoding="utf-8")
    commit_all(repo, "an FR row")
    payload = _setup_plan(repo, mission_dir, monkeypatch)
    assert payload.get("error_code") not in {"SPEC_NOT_SUBSTANTIVE_OR_UNCOMMITTED", "REQUIREMENT_KINDS_NOT_RECORDED"}, payload


@pytest.mark.parametrize(
    ("recorded_kinds", "source_type", "source_kinds", "code"),
    [
        ("declared", "software-dev", "pinned", "REQUIREMENT_KINDS_ALREADY_RECORDED"),
        (None, "research", "pinned", "MISSION_DEFINITION_ID_MISMATCH"),
        (None, "software-dev", "no-gated", "AMEND_DECLARES_NO_GATED_KIND"),
        (None, "software-dev", "absent", "AMEND_DECLARES_NO_GATED_KIND"),
    ],
    ids=["kinds-already-declared", "another-mission-type", "source-gates-no-kind", "source-declares-no-kinds"],
)
def test_an_amendment_that_would_replace_or_not_unblock_is_refused_and_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, recorded_kinds: str | None, source_type: str, source_kinds: str, code: str
) -> None:
    recorded = PINNED_DEFINITIONS / "software-dev" if recorded_kinds == "declared" else _definition(tmp_path, "software-dev", None)
    repo, mission_dir = _mission(tmp_path, _FR_ROW, record=recorded)
    before = _tree(mission_dir / "mission-type")
    if source_kinds == "pinned":
        source = PINNED_DEFINITIONS / source_type
    elif source_kinds == "no-gated":
        source = _definition(tmp_path, source_type, declare(("FR", "untracked"), ("SC", "reported")))
    else:
        source = _definition(tmp_path, source_type, None)

    exit_code, payload = _record(repo, monkeypatch, str(source), "--amend-requirement-kinds")

    assert exit_code == 1
    error = payload["error"]
    assert isinstance(error, dict) and error["code"] == code, payload
    assert _tree(mission_dir / "mission-type") == before


@pytest.mark.parametrize("mission_type", ["plan", "documentation"])
def test_a_type_that_does_not_require_a_substantive_spec_has_no_gap_without_kinds(tmp_path: Path, mission_type: str) -> None:
    """plan and documentation, even as recorded before requirement kinds existed, are never refused."""
    mission_dir = tmp_path / mission_type
    mission_dir.mkdir()
    record_mission_type(mission_dir, mission_type, source=_definition(tmp_path, mission_type, None))
    assert requirement_kinds_gap(mission_dir) is None


def test_a_current_type_that_requires_a_substantive_spec_but_gates_no_kind_needs_a_pack_fix(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = _definition(tmp_path, "software-dev", declare(("FR", "untracked"), ("SC", "reported")))
    repo, mission_dir = _mission(tmp_path, _FR_ROW, record=source)
    assert requirement_kinds_gap(mission_dir) == GAP_TYPE_GATES_NO_KIND

    payload = _setup_plan(repo, mission_dir, monkeypatch)

    assert payload["error_code"] == "REQUIREMENT_KINDS_NOT_RECORDED"
    assert payload["remediation"] == []
    assert "The type itself must declare a gated kind" in str(payload["error"])
