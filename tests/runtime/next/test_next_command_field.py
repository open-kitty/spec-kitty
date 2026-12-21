"""The additive ``next_command`` (next-lifecycle-integrity WP01).

Covers T002 (the ``next_command`` / ``suppress_step_pairing`` fields threaded through
``step_or_blocked``) and T004 (``to_dict`` byte-identity). The T020 pending-decision prompt
cases were retired with the runtime decision-input mechanism (ruling (c), 20 December 2026).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from runtime.next import runtime_bridge as rb
from runtime.next.decision import Decision, DecisionKind
from runtime.next.runtime_bridge_cores import DecisionEnvelope, step_or_blocked

pytestmark = pytest.mark.fast

_BASE: dict[str, Any] = {
    "agent": "claude",
    "mission_slug": "demo-mission",
    "mission": "software-dev",
    "mission_state": "implement",
    "timestamp": "2026-11-12T09:00:00+00:00",
}


def _decision(kind: str, **fields: Any) -> Decision:
    return Decision(kind=kind, **_BASE, **fields)


def _envelope(kind: str, **fields: Any) -> DecisionEnvelope:
    return DecisionEnvelope(kind=kind, **_BASE, **fields)


# ---------------------------------------------------------------------------
# T002 -- next_command / suppress_step_pairing threaded through every branch
# ---------------------------------------------------------------------------

_EXTRA = {"next_command": "spec-kitty accept --mission demo-mission", "suppress_step_pairing": True}


@pytest.mark.parametrize(
    ("kind", "prompt", "prompt_exists", "fields", "expected_kind", "expected_reason"),
    [
        pytest.param(DecisionKind.blocked, None, False, {}, DecisionKind.blocked, None, id="blocked"),
        pytest.param(DecisionKind.terminal, None, False, {}, DecisionKind.terminal, None, id="terminal"),
        pytest.param(DecisionKind.query, None, False, {}, DecisionKind.query, None, id="query"),
        pytest.param(DecisionKind.step, "present", True, {}, DecisionKind.step, None, id="step"),
        pytest.param(DecisionKind.step, None, False, {"reason": "no_prompt_template"}, DecisionKind.blocked, None, id="step-without-prompt-degrades-to-blocked"),
        pytest.param(DecisionKind.step, "gone", True, {}, DecisionKind.blocked, "prompt_file_not_resolvable", id="step-whose-prompt-vanished-degrades-to-blocked"),
    ],
)
def test_every_branch_threads_new_fields(
    kind: str, prompt: str | None, prompt_exists: bool, fields: dict[str, Any], expected_kind: str, expected_reason: str | None, tmp_path: Path
) -> None:
    if prompt is not None:
        prompt_file = tmp_path / f"{prompt}.md"
        if prompt == "present":
            prompt_file.write_text("x", encoding="utf-8")
        fields = {**fields, "prompt_file": str(prompt_file)}
    decision = step_or_blocked(_envelope(kind, **fields, **_EXTRA), None, prompt_exists=lambda _p: prompt_exists)
    assert decision.kind == expected_kind
    if expected_reason is not None:
        assert decision.reason == expected_reason
    assert decision.next_command == _EXTRA["next_command"]
    assert decision.suppress_step_pairing is True


def test_new_fields_survive_with_remediation() -> None:
    decision = _decision(DecisionKind.blocked, **_EXTRA)
    attached = rb._with_remediation(decision, {"kind": "materialized_coordination_worktree", "path": "/x"})
    assert attached.next_command == _EXTRA["next_command"]
    assert attached.suppress_step_pairing is True
    assert attached.to_dict()["remediation"] == {"kind": "materialized_coordination_worktree", "path": "/x"}


# ---------------------------------------------------------------------------
# T004 -- to_dict byte-identity
# ---------------------------------------------------------------------------


def test_to_dict_without_next_command_is_unchanged() -> None:
    payload = _decision(DecisionKind.blocked, suppress_step_pairing=True).to_dict()
    assert "next_command" not in payload
    assert "suppress_step_pairing" not in payload
    baseline = _decision(DecisionKind.blocked).to_dict()
    assert json.dumps(payload, sort_keys=True) == json.dumps(baseline, sort_keys=True)


def test_to_dict_with_next_command_adds_exactly_one_key() -> None:
    baseline = _decision(DecisionKind.blocked).to_dict()
    payload = _decision(DecisionKind.blocked, next_command="spec-kitty consolidate --mission demo-mission", suppress_step_pairing=True).to_dict()
    assert set(payload) - set(baseline) == {"next_command"}
    assert set(baseline) <= set(payload)
    assert payload["next_command"] == "spec-kitty consolidate --mission demo-mission"
    assert "suppress_step_pairing" not in payload
