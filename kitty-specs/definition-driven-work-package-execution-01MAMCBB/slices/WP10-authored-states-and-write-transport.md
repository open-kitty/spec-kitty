---
work_package_id: WP10
title: Authored state names in the record and the Events write transport
dependencies: [WP06]
requirement_refs:
- FR-010
subtasks: []
phase: S5 - Events 13
assignee: ''
agent: claude
shell_pid: ''
history:
- at: '2026-12-24T17:50:00Z'
  actor: claude
  action: Outline generated via /spec-kitty.tasks; subtasks are detailed when its gate opens
agent_profile: implementer-ivan
authoritative_surface: src/specify_cli/services/
create_intent:
- pins/write-service.source.yaml
- tests/services/test_write_transport.py
execution_mode: code_change
owned_files:
- src/specify_cli/services/client.py
- src/specify_cli/status/write_service_protocol.py
- src/specify_cli/status/store.py
- pins/write-service.source.yaml
- tests/services/test_write_transport.py
role: implementer
task_type: implement
---
# Work Package Prompt: WP10 – Authored state names in the record and the Events write transport

**Requirements:** FR-010. **Depends on:** WP06.

## Gate

All of the following must hold:
- spec-kitty-events 13.0.0 (#378 merged as a0e23a2, not yet released) and the recorder-only service release are both released.
- The read service no longer folds `definition` rows under the 12.x rules (Events #386).
- **Every reader Core relies on is on 13**: the Events services and SaaS (Operator decision, 24 Dec 2026). A 12.x reader ignores `definition` and would fold a referenced row with an incumbent state name under the old rules.
- The Operator confirms the bump and the write-service pin (C-002).

## Objective

- Rows carry the `definition` reference and authored state names. The shape is agreed with the Events 13 session: opaque `definition_ref` = Mission Type id, `revision` = `sha256:<digest>`, `from_lane: null` for the first row.
- WP01's `LIFECYCLE_STATES_NOT_RECORDABLE` refusal is lifted.
- The write transport behind the EventBridge (#6195) uses Core's `write_service_protocol` shapes.
- The write-service pin is vendored with attestation.
- Fresh-clone reconstruction is verified.
- Correct CLAUDE.md's out-of-date note on the write-service pin (Operator instruction).

The edits to `pyproject.toml` and `uv.lock` for the bump are out-of-map, with a rationale.

## Working rules (all WPs)

- Read the Mission's `spec.md` (constraints C-001 to C-012), `plan.md`, `research.md` (R-4, R-8, R-9 with decisions D-1 to D-13) and `data-model.md` before you start.
- Purpose before proxy (CLAUDE.md, DIRECTIVE_056). Verify behaviour at public entry points. Write no coverage-only tests, and assert no private structure.
- Use acceptance-test-first where it gives feedback. Report the real sequence of what you did.
- Run the tests you write or change, your blast radius and `make test-fast`, never the whole suite (`NO_FULL_HEAVY_SUITES_IN_MISSION`). Record the commands and counts in the WP history.
- `ruff check`, `ruff format --check` and `mypy` must be clean on the files you touch, with no new suppressions.
- Anything you cannot settle is a question for the orchestrator. The Operator is asked through AskUserQuestion only; never invent an obligation or a workaround.
