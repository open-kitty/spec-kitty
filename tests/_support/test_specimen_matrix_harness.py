"""The specimen matrix harness runs on today's Core and reports, never crashes (spec FR-011, research R-8).

It asserts nothing about how far the specimen gets: that is what the harness
reports. It asserts that the report is well formed: every R-8 step appears in
order, the run stops at the first step that does not succeed, a refusal carries
the code Core named, and ``--json`` prints the same rows.
"""

from __future__ import annotations

import json
import re

import pytest

from tests._support import specimen_matrix

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

_CODE = re.compile(r"refused [A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+")


@pytest.fixture(scope="module")
def results() -> list[specimen_matrix.StepResult]:
    return specimen_matrix.run_matrix()


def test_every_step_is_reported_in_order(results: list[specimen_matrix.StepResult]) -> None:
    assert [r.step for r in results] == [step.name for step in specimen_matrix.matrix_steps()]
    assert {"supply", "create", "work packages", "challenged->investigating (back-edge)", "step: end"} <= {r.step for r in results}


def test_the_run_stops_at_the_first_step_that_does_not_succeed(results: list[specimen_matrix.StepResult]) -> None:
    outcomes = [r.result for r in results]
    first = next((i for i, outcome in enumerate(outcomes) if outcome != "ok"), len(outcomes))

    assert all(outcome == "ok" for outcome in outcomes[:first])
    assert all(outcome == "not reached" for outcome in outcomes[first + 1 :])


def test_a_refusal_carries_the_code_core_named(results: list[specimen_matrix.StepResult]) -> None:
    refused = [r for r in results if r.result.startswith("refused")]

    assert len(refused) <= 1
    for row in refused:
        assert _CODE.fullmatch(row.result), row
        assert not row.result.endswith("UNNAMED")


def test_json_output_reports_the_same_rows_and_the_first_refusal(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, results: list[specimen_matrix.StepResult]
) -> None:
    monkeypatch.setattr(specimen_matrix, "run_matrix", lambda: results)

    assert specimen_matrix.main(["--json"]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert [row["step"] for row in payload["steps"]] == [r.step for r in results]
    first = next((r for r in results if r.result.startswith("refused")), None)
    assert payload["first_refusal"] == (None if first is None else {"step": first.step, "command": first.command, "result": first.result})


def test_the_table_names_the_first_refusal(results: list[specimen_matrix.StepResult]) -> None:
    table = specimen_matrix.render_table(results)
    first = next((r for r in results if r.result.startswith("refused")), None)

    assert table.splitlines()[-1] == (f"first refusal: {first.step}: {first.result}" if first else "first refusal: none")
