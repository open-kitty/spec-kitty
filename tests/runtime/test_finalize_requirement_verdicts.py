"""``finalize-tasks`` judges every requirement reference of a work package, one by one.

Mission ``requirement-id-grammar-01M3NRCA`` / WP04 / T020 / T023, through the production
entry point (``finalize-tasks --validate-only``): each rejected reference names its reason
(``malformed`` / ``unknown_spec_id`` / ``foreign_qualified``) and never un-maps a valid one
beside it. ``spec-kitty next`` read the same mapping a second time at the ``tasks`` steps by
their names; that copy is gone (#8447), and this is the one gate no work package passes
unmapped.

#3519 (part 2) / #2991, US6, SC-007, FR-016.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import cast
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from specify_cli.cli.commands.agent.mission import app
from specify_cli.coordination.commit_router import CommitRouterResult
from specify_cli.core.checkout_identity import CheckoutIdentity
from tests._support.mission_definition import pinned_with_work_packages, record_mission_type, write_definition
from tests._support.requirement_kinds import declare, with_requirement_kinds
from tests._support.status_seed import start_ledger

pytestmark = [pytest.mark.git_repo]

runner = CliRunner()

#: Declares FR-001, a SUFFIXED FR-006a, and one Success Criterion --
#: mirrors ``tests/specify_cli/cli/commands/agent/test_finalize_requirement_
#: id_grammar.py``'s ``_SPEC_FIXTURE`` shape, trimmed to what this parity
#: repro needs (copied, not imported -- this file owns its own fixture).
_SPEC_FIXTURE = """# Test Spec

## Functional Requirements

| ID | Requirement | Acceptance Criteria | Status |
| --- | --- | --- | --- |
| FR-001 | First requirement. | Covered by a WP. | proposed |
| FR-006a | A suffixed requirement. | Covered by a WP. | proposed |

## Success Criteria

- **SC-001**: First success criterion.
"""


_MISSION_ID = "01KREQ00000000000000000001"


def _write_wp_frontmatter(tasks_dir: Path, wp_id: str, refs: list[str]) -> None:
    """One WP file, ``requirement_refs`` authored directly in frontmatter (T011's
    PRIMARY source). Distinct ``owned_files``/``authoritative_surface`` per WP
    keeps the ownership-overlap gate from firing on inferred-default globs
    (pattern copied from ``test_finalize_requirement_id_grammar.py::_seed_mission``)."""
    refs_yaml = " []" if not refs else "\n" + "\n".join(f"  - {ref}" for ref in refs)
    owned_glob = f"src/{wp_id.lower()}/**"
    (tasks_dir / f"{wp_id}-test.md").write_text(
        f'---\nwork_package_id: "{wp_id}"\ntitle: "Test {wp_id}"\nrequirement_refs:{refs_yaml}\ndependencies: []\n'
        f'execution_mode: "code_change"\nowned_files:\n  - "{owned_glob}"\nauthoritative_surface: "{owned_glob}"\n---\n\n# {wp_id}\n',
        encoding="utf-8",
    )


def _tasks_md_section(wp_id: str, *, label_refs: list[str] | None) -> str:
    """A ``## WPxx`` heading, with an optional ``Requirement Refs:`` label
    line -- the ONE fallback shape both ``mission_parsing.py``'s
    ``_parse_requirement_refs_from_tasks_md`` and the runtime cores' own
    parse family accept (C-008: label-line form only, not heading+bullet)."""
    lines = [f"## {wp_id}", ""]
    if label_refs:
        lines.append(f"Requirement Refs: {', '.join(label_refs)}")
        lines.append("")
    return "\n".join(lines)


def _seed_fixture(tmp_path: Path, wp_refs: dict[str, list[str]], *, variant: str) -> Path:
    """Build a mission dir with ``spec.md`` + one WP file per ``wp_refs`` entry.

    ``variant`` is ``"frontmatter"`` (refs authored directly in WP
    frontmatter; tasks.md carries no label line) or ``"tasks_md"``
    (frontmatter refs are explicitly empty -- ``[]`` -- and the SAME refs
    are authored as a tasks.md ``Requirement Refs:`` label line instead;
    no ``wps.yaml`` exists in either variant, so this is genuinely the
    legacy fallback path for ``"tasks_md"``).
    """
    feature_dir = tmp_path / "kitty-specs" / "001-test"
    tasks_dir = feature_dir / "tasks"
    tasks_dir.mkdir(parents=True)
    (feature_dir / "spec.md").write_text(_SPEC_FIXTURE, encoding="utf-8")

    sections: list[str] = []
    for wp_id, refs in wp_refs.items():
        frontmatter_refs = refs if variant == "frontmatter" else []
        label_refs = refs if variant == "tasks_md" else None
        _write_wp_frontmatter(tasks_dir, wp_id, frontmatter_refs)
        sections.append(_tasks_md_section(wp_id, label_refs=label_refs))
    (feature_dir / "tasks.md").write_text("# Tasks\n\n" + "\n".join(sections), encoding="utf-8")
    (feature_dir / "meta.json").write_text(json.dumps({"mission_id": _MISSION_ID, "mission_slug": "001-test"}), encoding="utf-8")
    record_mission_type(feature_dir, "software-dev")
    start_ledger(feature_dir)
    return feature_dir


def _invoke_finalize_validate_only(tmp_path: Path, feature_dir: Path):
    """Invoke the real ``finalize-tasks --validate-only`` typer command.

    Patch set copied from ``test_finalize_requirement_id_grammar.py::
    _invoke_finalize`` (the only existing CliRunner finalize harness that
    already exercises ``--validate-only`` successfully without a real git
    repository)."""
    with (
        patch(
            "specify_cli.cli.commands.agent.mission.locate_project_root",
            return_value=tmp_path,
        ),
        patch(
            "specify_cli.cli.commands.agent.mission._find_feature_directory",
            return_value=feature_dir,
        ),
        patch(
            "specify_cli.cli.commands.agent.mission._show_branch_context",
            return_value=(None, "main"),
        ),
        patch(
            "specify_cli.cli.commands.agent.mission_finalize.resolve_checkout_identity",
            side_effect=lambda _cwd, intent: CheckoutIdentity(
                invoking_root=tmp_path,
                canonical_target=tmp_path,
                is_owner=True,
                intent=intent,
            ),
        ),
        patch(
            "specify_cli.coordination.commit_router.commit_for_mission",
            return_value=CommitRouterResult(status="committed", placement_ref="main", commit_hash="a" * 40),
        ),
        patch(
            "specify_cli.cli.commands.agent.mission.run_command",
            return_value=(0, "a" * 40, ""),
        ),
    ):
        return runner.invoke(
            app,
            ["finalize-tasks", "--json", "--target-branch", "main", "--validate-only"],
        )


def _last_json(stdout: str) -> dict[str, object]:
    json_lines = [line for line in stdout.splitlines() if line.strip().startswith("{")]
    assert json_lines, f"Expected JSON output, got: {stdout!r}"
    return json.loads(json_lines[-1])


def _rejected_refs(payload: dict[str, object], wp_id: str) -> list[dict[str, str]]:
    """Typed view of ``payload["rejected_requirement_refs"][wp_id]``.

    ``_last_json`` types as ``dict[str, object]`` (arbitrary JSON), so every
    assertion site over a nested key needs one narrowing point instead of a
    per-assertion ``# type: ignore``.
    """
    rejected = payload["rejected_requirement_refs"]
    assert isinstance(rejected, dict)
    refs = rejected[wp_id]
    assert isinstance(refs, list)
    return cast("list[dict[str, str]]", refs)


def _str_list(payload: dict[str, object], key: str) -> list[str]:
    """Typed view of a top-level ``payload[key]`` known to be a string list."""
    value = payload[key]
    assert isinstance(value, list)
    return cast("list[str]", value)


# ---------------------------------------------------------------------------
# 1/2. Accepting case + the undeclared-SC-009 positive control, both variants.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("variant", ["frontmatter", "tasks_md"])
def test_every_declared_kind_and_suffix_is_accepted(tmp_path: Path, variant: str) -> None:
    """``SC-001`` and the suffixed ``FR-006a`` are read from frontmatter and from ``tasks.md`` alike."""
    feature_dir = _seed_fixture(tmp_path, {"WP01": ["FR-001", "SC-001"], "WP02": ["FR-006a"]}, variant=variant)

    finalize_result = _invoke_finalize_validate_only(tmp_path, feature_dir)

    assert finalize_result.exit_code == 0, finalize_result.stdout


@pytest.mark.parametrize("variant", ["frontmatter", "tasks_md"])
def test_a_research_missions_own_kinds_are_accepted(tmp_path: Path, variant: str) -> None:
    # #8389: research declares DR, AR and QR only; its C-001 row below is not a requirement ID.
    feature_dir = _seed_fixture(tmp_path, {"WP01": ["DR-001", "AR-001", "QR-001"]}, variant=variant)
    (feature_dir / "meta.json").write_text(json.dumps({"mission_id": _MISSION_ID, "mission_slug": "001-test", "mission_type": "research"}))
    shutil.rmtree(feature_dir / "mission-type")
    record_mission_type(feature_dir, "research", source=pinned_with_work_packages(tmp_path / "research", "research"))
    (feature_dir / "spec.md").write_text(
        "# Research\n\n## Research Requirements\n\n"
        "- **DR-001**: Collect records.\n- **AR-001**: Analyze records.\n"
        "- **QR-001**: Check evidence.\n- **C-001**: Retain consent.\n"
    )
    result = _invoke_finalize_validate_only(tmp_path, feature_dir)
    assert result.exit_code == 0, result.stdout


@pytest.mark.parametrize("variant", ["frontmatter", "tasks_md"])
def test_an_undeclared_id_is_refused_by_name(tmp_path: Path, variant: str) -> None:
    feature_dir = _seed_fixture(tmp_path, {"WP01": ["FR-001", "SC-001"], "WP02": ["FR-006a", "SC-009"]}, variant=variant)

    finalize_result = _invoke_finalize_validate_only(tmp_path, feature_dir)

    assert finalize_result.exit_code == 1
    payload = _last_json(finalize_result.stdout)
    assert {"ref": "SC-009", "reason": "unknown_spec_id"} in _rejected_refs(payload, "WP02")


# ---------------------------------------------------------------------------
# 3. Malformed (frontmatter variant only).
# ---------------------------------------------------------------------------


def test_a_malformed_ref_is_refused_without_unmapping_its_sibling(tmp_path: Path) -> None:
    feature_dir = _seed_fixture(tmp_path, {"WP01": ["FR-001", "SC-001", "C-007-mission"], "WP02": ["FR-006a"]}, variant="frontmatter")

    finalize_result = _invoke_finalize_validate_only(tmp_path, feature_dir)

    assert finalize_result.exit_code == 1
    payload = _last_json(finalize_result.stdout)
    assert _rejected_refs(payload, "WP01") == [{"ref": "C-007-mission", "reason": "malformed"}]
    assert "FR-001" not in _str_list(payload, "unmapped_functional_requirements")


# ---------------------------------------------------------------------------
# 4. Foreign (frontmatter variant only).
# ---------------------------------------------------------------------------


def test_another_missions_id_is_reported_and_accepted(tmp_path: Path) -> None:
    """A qualified citation never fails the gate; the citation itself is
    still reported (as ``foreign_qualified``) rather than silently dropped."""
    feature_dir = _seed_fixture(
        tmp_path,
        {"WP01": ["FR-001", "SC-001", "other-mission-01KAAAAA#FR-013"], "WP02": ["FR-006a"]},
        variant="frontmatter",
    )

    finalize_result = _invoke_finalize_validate_only(tmp_path, feature_dir)

    assert finalize_result.exit_code == 0, finalize_result.stdout
    payload = _last_json(finalize_result.stdout)
    assert _rejected_refs(payload, "WP01") == [{"ref": "other-mission-01KAAAAA#FR-013", "reason": "foreign_qualified"}]


# ---------------------------------------------------------------------------
# 5. Foreign-only WP is "missing" (Decision Moment
#    01M3NYFZ1P6QBD2DX4DVDA323W), frontmatter variant only.
# ---------------------------------------------------------------------------


def test_a_wp_citing_only_another_missions_id_is_missing(tmp_path: Path) -> None:
    """A WP whose only ref is a foreign-qualified citation is 'missing'
    (a citation of another mission's id traces nothing here),
    and the citation is never reported as a failing/unknown reason."""
    feature_dir = _seed_fixture(
        tmp_path,
        {"WP01": ["FR-001", "FR-006a", "SC-001"], "WP02": ["other-mission-01KAAAAA#FR-013"]},
        variant="frontmatter",
    )

    finalize_result = _invoke_finalize_validate_only(tmp_path, feature_dir)

    assert finalize_result.exit_code == 1
    payload = _last_json(finalize_result.stdout)
    assert "WP02" in _str_list(payload, "missing_requirement_refs_wps")
    assert payload.get("unknown_requirement_refs", {}) == {}


def test_a_mission_type_without_requirement_kinds_is_finalized_without_a_specification(tmp_path: Path) -> None:
    """No kind declared: there is nothing to trace, so no ``spec.md`` is asked for and no work package is unmapped."""
    feature_dir = _seed_fixture(tmp_path, {"WP01": []}, variant="frontmatter")
    source = write_definition(tmp_path / "supply" / "museum", "museum", ["build", "review"], work_packages=True)
    with_requirement_kinds(source, declare())
    shutil.rmtree(feature_dir / "mission-type")
    record_mission_type(feature_dir, "museum", source=source)
    (feature_dir / "meta.json").write_text(json.dumps({"mission_id": _MISSION_ID, "mission_slug": "001-test", "mission_type": "museum"}), encoding="utf-8")
    (feature_dir / "spec.md").unlink()

    result = _invoke_finalize_validate_only(tmp_path, feature_dir)

    assert result.exit_code == 0, result.stdout
