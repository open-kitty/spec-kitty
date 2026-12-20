"""Occurrence-map field-path granularity (WP02, FR-002/C-005/SC-011).

``exceptions[]`` matches by *path glob* alone. Mission B2's exemptions are
*field*-scoped, and the two do not line up: many of its GOVERNANCE
files also carry MIGRATE entries, and most RAW_MATERIAL files do too
(#5367). No file-level cut separates the MIGRATE occurrences from the
GOVERNANCE + RAW ones, so the guardrail could not express its own mission.

This module is the ATDD contract (charter C-011 / mission C-006): its first
commit was RED against the schema/code as they stood before this WP — a
field-scoped exception did not validate and did not change ``assess_file``'s
verdict. It is GREEN once the schema, loader, admissibility check, and
diff-compliance honouring land.

The SC-011 demonstration against B2's real exemption set (``TestB2RealExemptionSet``,
measured with ``scripts/doctrine/inline_reference_inventory.py`` over the shipped
doctrine corpus) was retired with that corpus by mission core-consumes-only-01MA3P9W
(FR-002): Core no longer ships the doctrine tree the inventory measured.
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pytest
from ruamel.yaml import YAML

from specify_cli.bulk_edit.diff_check import assess_file, check_diff_compliance
from specify_cli.bulk_edit.occurrence_map import (
    FieldPathException,
    OccurrenceMap,
    check_admissibility,
    load_occurrence_map,
    validate_against_schema,
    validate_occurrence_map,
)

pytestmark = [pytest.mark.unit, pytest.mark.fast]

_REPO_ROOT = Path(__file__).resolve().parents[3]

# A real, already-committed, schema-clean legacy map (C-OMAP-1 proof must be
# against a committed map, not a fixture — see the WP prompt's binding note).
_LEGACY_MAP_DIR = (
    _REPO_ROOT
    / "kitty-specs"
    / "charter-ownership-consolidation-and-neutrality-hardening-01KPD880"
)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

ALL_EIGHT_CATEGORIES = {
    "code_symbols": {"action": "rename"},
    "import_paths": {"action": "rename"},
    "filesystem_paths": {"action": "manual_review"},
    "serialized_keys": {"action": "manual_review"},
    "cli_commands": {"action": "do_not_change"},
    "user_facing_strings": {"action": "rename_if_user_visible"},
    "tests_fixtures": {"action": "rename"},
    "logs_telemetry": {"action": "do_not_change"},
}


def _map_data(exceptions: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {
        "target": {"term": "oldName", "operation": "rename"},
        "categories": copy.deepcopy(ALL_EIGHT_CATEGORIES),
        "exceptions": exceptions if exceptions is not None else [],
    }


def _write(feature_dir: Path, content: dict[str, Any]) -> Path:
    yaml = YAML()
    path = feature_dir / "occurrence_map.yaml"
    with open(path, "w") as fh:
        yaml.dump(content, fh)
    return path


def _make_map(
    exceptions: list[dict[str, Any]] | None = None,
    field_path_exceptions: list[FieldPathException] | None = None,
) -> OccurrenceMap:
    raw = _map_data(exceptions)
    return OccurrenceMap(
        target_term="oldName",
        target_replacement=None,
        target_operation="rename",
        categories=raw["categories"],
        exceptions=raw["exceptions"],
        status=None,
        raw=raw,
        field_path_exceptions=field_path_exceptions or [],
    )


# ---------------------------------------------------------------------------
# Schema — a field-path exception must validate, and stay well-formed
# ---------------------------------------------------------------------------


class TestFieldPathExceptionSchema:
    def test_field_path_exception_validates_against_schema(self) -> None:
        data = _map_data(
            [
                {
                    "path": "src/charter/offering/agent_profiles/built-in/*.agent.yaml",
                    "field_path": "directive-references",
                    "action": "do_not_change",
                    "reason": "Governance seed field, never migrated",
                }
            ]
        )
        result = validate_against_schema(data)
        assert result.valid, result.errors

    def test_field_path_must_be_non_empty_string(self) -> None:
        data = _map_data(
            [
                {
                    "path": "src/x.yaml",
                    "field_path": "",
                    "action": "do_not_change",
                }
            ]
        )
        result = validate_against_schema(data)
        assert not result.valid

    def test_field_path_exception_still_requires_path_and_action(self) -> None:
        data = _map_data([{"field_path": "directive-references"}])
        result = validate_against_schema(data)
        assert not result.valid

    def test_field_path_exception_rejects_unknown_keys(self) -> None:
        """``additionalProperties: false`` discipline must survive the extension."""
        data = _map_data(
            [
                {
                    "path": "src/x.yaml",
                    "field_path": "a.b",
                    "action": "do_not_change",
                    "unexpected_key": "nope",
                }
            ]
        )
        result = validate_against_schema(data)
        assert not result.valid


# ---------------------------------------------------------------------------
# Loader + hand-rolled validation
# ---------------------------------------------------------------------------


class TestFieldPathExceptionLoading:
    def test_field_path_exceptions_are_parsed(self, tmp_path: Path) -> None:
        data = _map_data(
            [
                {
                    "path": "profiles/*.yaml",
                    "field_path": "directive-references",
                    "action": "do_not_change",
                    "reason": "seeds governance closure",
                }
            ]
        )
        _write(tmp_path, data)
        omap = load_occurrence_map(tmp_path)
        assert omap is not None

        assert omap.field_path_exceptions == [
            FieldPathException(
                path="profiles/*.yaml",
                field_path="directive-references",
                action="do_not_change",
                reason="seeds governance closure",
            )
        ]

    def test_whole_file_exceptions_are_not_parsed_as_field_path(
        self, tmp_path: Path
    ) -> None:
        data = _map_data(
            [{"path": "**/migrations/*.py", "action": "do_not_change"}]
        )
        _write(tmp_path, data)
        omap = load_occurrence_map(tmp_path)
        assert omap is not None

        assert omap.field_path_exceptions == []
        # Legacy whole-file exception is still present in the raw list.
        assert omap.exceptions == [
            {"path": "**/migrations/*.py", "action": "do_not_change"}
        ]

    def test_absent_exceptions_block_yields_no_field_path_exceptions(
        self, tmp_path: Path
    ) -> None:
        data = _map_data(None)
        del data["exceptions"]
        _write(tmp_path, data)
        omap = load_occurrence_map(tmp_path)
        assert omap is not None
        assert omap.field_path_exceptions == []

    def test_validate_occurrence_map_accepts_valid_field_path_exception(
        self, tmp_path: Path
    ) -> None:
        data = _map_data(
            [
                {
                    "path": "profiles/*.yaml",
                    "field_path": "directive-references",
                    "action": "do_not_change",
                }
            ]
        )
        _write(tmp_path, data)
        omap = load_occurrence_map(tmp_path)
        assert omap is not None

        result = validate_occurrence_map(omap)
        assert result.valid, result.errors

    def test_validate_occurrence_map_flags_blank_field_path(
        self, tmp_path: Path
    ) -> None:
        data = _map_data([{"path": "x.yaml", "field_path": "   ", "action": "do_not_change"}])
        _write(tmp_path, data)
        omap = load_occurrence_map(tmp_path)
        assert omap is not None

        result = validate_occurrence_map(omap)
        assert not result.valid
        assert any("field_path" in e for e in result.errors)

    def test_check_admissibility_still_requires_all_standard_categories(
        self, tmp_path: Path
    ) -> None:
        """WP01 binding constraint: standard-category totality must survive
        the extension unchanged, even when field-path exceptions are present.
        """
        data = _map_data(
            [
                {
                    "path": "profiles/*.yaml",
                    "field_path": "directive-references",
                    "action": "do_not_change",
                }
            ]
        )
        del data["categories"]["logs_telemetry"]
        _write(tmp_path, data)
        omap = load_occurrence_map(tmp_path)
        assert omap is not None

        result = check_admissibility(omap)
        assert not result.valid
        assert any("logs_telemetry" in e for e in result.errors)


# ---------------------------------------------------------------------------
# C-OMAP-1 — a real, committed legacy map validates EXACTLY as before
# ---------------------------------------------------------------------------


class TestBackwardCompatibilityAgainstACommittedMap:
    def test_committed_legacy_map_still_loads_and_validates(self) -> None:
        omap = load_occurrence_map(_LEGACY_MAP_DIR)
        assert omap is not None

        hand_rolled = validate_occurrence_map(omap)
        schema = validate_against_schema(omap.raw)
        admissibility = check_admissibility(omap)

        assert hand_rolled.valid, hand_rolled.errors
        assert schema.valid, schema.errors
        assert admissibility.valid, admissibility.errors
        # No field-path exceptions: this map predates WP02 and uses only the
        # legacy path-glob form.
        assert omap.field_path_exceptions == []
        assert len(omap.exceptions) > 0


# ---------------------------------------------------------------------------
# diff_check.py — field-path exceptions do not force a whole-file verdict
# ---------------------------------------------------------------------------


class TestDiffCheckHonoursFieldPathExceptions:
    def test_field_path_exception_does_not_block_the_whole_file(self) -> None:
        omap = _make_map(
            field_path_exceptions=[
                FieldPathException(
                    path="profiles/a.agent.yaml",
                    field_path="directive-references",
                    action="do_not_change",
                    reason="governance seed",
                )
            ]
        )

        assessment = assess_file("profiles/a.agent.yaml", omap)

        # Classified normally by its category (serialized_keys -> manual_review
        # in this fixture) — NOT force-blocked by the field-scoped exception.
        assert assessment.violation is False
        assert assessment.category == "serialized_keys"
        assert assessment.action == "manual_review"
        assert assessment.field_path_pins == ("directive-references",)

    def test_multiple_field_path_exceptions_on_one_file_all_pin(self) -> None:
        omap = _make_map(
            field_path_exceptions=[
                FieldPathException(
                    path="profiles/*.yaml",
                    field_path="directive-references",
                    action="do_not_change",
                ),
                FieldPathException(
                    path="profiles/*.yaml",
                    field_path="context-sources.tactics",
                    action="do_not_change",
                ),
            ]
        )

        assessment = assess_file("profiles/a.yaml", omap)

        assert assessment.field_path_pins == (
            "context-sources.tactics",
            "directive-references",
        )

    def test_legacy_whole_file_do_not_change_exception_still_blocks(self) -> None:
        """Regression: a NON-field-scoped exception must still behave exactly
        as before — full-file override, not merely a pin.
        """
        omap = _make_map(
            exceptions=[
                {"path": "**/migrations/*.py", "action": "do_not_change"}
            ]
        )

        assessment = assess_file("src/app/migrations/0001_init.py", omap)

        assert assessment.violation is True
        assert assessment.source == "exception"
        assert assessment.field_path_pins == ()

    def test_field_path_exception_produces_a_targeted_warning(self) -> None:
        omap = _make_map(
            field_path_exceptions=[
                FieldPathException(
                    path="profiles/a.agent.yaml",
                    field_path="directive-references",
                    action="do_not_change",
                )
            ]
        )

        result = check_diff_compliance(["profiles/a.agent.yaml"], omap)

        assert result.passed is True
        assert any(
            "directive-references" in w and "profiles/a.agent.yaml" in w
            for w in result.warnings
        ), result.warnings
