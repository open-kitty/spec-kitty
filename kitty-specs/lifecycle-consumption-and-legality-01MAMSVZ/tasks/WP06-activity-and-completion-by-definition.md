---
work_package_id: WP06
title: Activity selection and step completion from the definition; no step id selects behaviour
dependencies:
- WP04
- WP05
requirement_refs:
- FR-005
- FR-003
- SC-001
- SC-002
- SC-003
planning_base_branch: main
merge_target_branch: main
branch_strategy: Planning artifacts for this mission were generated on main. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into main unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-lifecycle-consumption-and-legality-01MAMSVZ
base_commit: f314cf75c3164d3f3f54bf2f78e0e3cae3f13882
created_at: '2026-12-24T23:31:29.047166+00:00'
subtasks:
- WP06-T1
phase: S1
history:
- at: '2026-12-24T20:20:00Z'
  actor: claude
  action: Prompt generated via /spec-kitty.tasks
agent_profile: implementer-ivan
authoritative_surface: src/runtime/next/
create_intent:
- tests/next/test_definition_driven_steps.py
- docs/architecture/definition-driven-execution.md
execution_mode: code_change
owned_files:
- src/runtime/next/runtime_bridge.py
- src/runtime/next/runtime_bridge_cores.py
- src/runtime/next/runtime_bridge_guards.py
- src/runtime/next/runtime_bridge_io.py
- src/runtime/next/runtime_bridge_query.py
- src/runtime/next/runtime_bridge_decision_mapping.py
- src/runtime/next/decision.py
- src/runtime/next/prompt_builder.py
- src/runtime/next/next_invocation_lifecycle.py
- src/mission_runtime/resolution.py
- src/specify_cli/cli/commands/agent/workflow_cores.py
- src/specify_cli/cli/commands/agent/workflow_executor.py
- src/kernel/mission_runtime_shape.py
- tests/next/test_definition_driven_steps.py
- tests/kernel/test_mission_runtime_shape.py
- docs/architecture/definition-driven-execution.md
role: implementer
tags: []
task_type: implement
tracker_refs: []
---
# Work Package Prompt: WP06 – Activity selection and step completion from the definition; no step id selects behaviour

**Requirements:** FR-005, FR-003. **Depends on:** WP04, WP05.

## Objective

Under plan D3 and D4, `next` and the `agent action` verbs choose a WP's activity and decide step completion from the definition.

## Design (site map verified by the planning survey; replace each)

- **`kernel/mission_runtime_shape.py:15`** and its callers (`runtime_bridge_io.py:863,1285`; `mission_definition.py:301`): delete it. "Iterates WPs" now means the definition has a lifecycle, or `legacy_interpretation` returns one.
- **`runtime_bridge_decision_mapping.py`:**
  - `:63–73` `_is_wp_iteration_step` becomes "the step declares `work_package_moves`".
  - `:89–137` `_finalized_task_board_override_step` becomes `activity_board()`: for each WP, the first step in declaration order whose moves include an edge leaving its standing, excluding WPs held by another actor (D3).
- **`runtime_bridge_guards.py:46–180`** `_should_advance_wp_step` / `_wp_blocks_step` become: every WP's standing is in `step.completes_when`, and the chosen transition's guards pass (WP05). A step without `completes_when` gets no Core rule (D4).
- **`runtime_bridge_cores.py:692–697, 767, 787, 811`:** key on moves. Failure text names the `completes_when` states.
- **`runtime_bridge.py:243–319, 566, 1219, 1396, 1488, 1542`:** apply the same predicate. Analyze-before-implement (1219) becomes "the board's step is the first step that moves WPs".
- **`runtime_bridge_query.py:240, 265`:** use the selector's step and WP.
- **`runtime_bridge_io.py:952, 1296`:** remove the default `"implement"`; the check becomes moves-based.
- **`decision.py:537–637`:** a single branch. If the step declares moves, filter `activity_board()` to that step; otherwise use the definition step. `"done"→"accept"` becomes the definition's transition.
- **`prompt_builder.py:63, 166, 224, 333` (D5):**
  - a WP prompt is used when `wp_id is not None`;
  - WHEN DONE lists one `move-task` per declared move from the standing;
  - Core's review-specific text is removed.
- **`mission_runtime/resolution.py:101–117, 832–841, 1061–1078`:** `agent action implement/review` stay CLI verbs and resolve through D3.
- **`workflow_cores.py:111–151`** `render_isolation_banner(mode)` takes the step title; its callers are in `workflow_executor.py:1712, 2413`.
- **`next_invocation_lifecycle.py:150, 171`:** use `started.wp_id is not None`.
- **Residual:** `STEP_GUARDS` and `_ACCEPT_STEP_ID` (analyze/tasks/accept) are out of scope (D5, #8447). Leave a code comment naming the issue.
- **Signatures:** keep the names and signatures of `_should_advance_wp_step`, `_state_to_action` and `_finalized_task_board_override_step`, because about 20 test files patch them. Their bodies delegate.

## Docs

Write `docs/architecture/definition-driven-execution.md` for pack authors. It covers:
- the executor semantics (D3, D4);
- which builtins exist and what they check;
- what S1 refuses and why;
- that landing waits on Charter transition actions (umbrella C-010).

## Tests

**New journeys** in `tests/next/test_definition_driven_steps.py`, through `next` and `move-task`:
- #502 software-dev, single_branch and lanes_with_coord;
- the step-renamed definition (US2);
- the positive control: a move/edge removed is refused (SC-001);
- implement is not left while WPs are in progress (US1-4).

**Deleted:** `tests/kernel/test_mission_runtime_shape.py`, together with its subject. Register it in `tests/architectural/data/removed_tests.json` if that registry requires it.

**Kept as NFR-002 ratchets:** `tests/next/test_finalized_task_routing.py`, `test_next_dependency_wedge_5669.py`, `tests/runtime/next/test_advance_guard_*.py` and `test_runtime_bridge_cancel_provenance.py` (legacy path).

## Working rules

- First read the Mission's `spec.md` (C-001 to C-007), `plan.md` (decisions D1–D9) and the umbrella `kitty-specs/definition-driven-work-package-execution-01MAMCBB/` (`data-model.md`; `research.md` R-3/R-4/R-9).
- Purpose before proxy (CLAUDE.md, DIRECTIVE_056). Verify behaviour at public entry points. Don't write coverage-only tests or assert private structure. Use acceptance-test-first where it gives feedback, and report the real sequence.
- **Tests to run:** the tests you write or change, your blast radius, `make test-fast`, and the specific architectural gate files you touch. Never a whole-suite run. If you touch `tests/conftest.py`, `tests/_support/`, `pytest.ini` or `pyproject.toml`, tell the orchestrator so a full run is dispatched (C-003). Record commands and counts with `spec-kitty agent tasks add-history <WP> --note`.
- **Lint and typing:** `ruff check`, `ruff format --check` and `mypy` clean on touched files, with no new suppressions.
- **Escalation:** take anything you can't settle to the orchestrator. Operator decisions go through AskUserQuestion only. Never invent an obligation or a workaround.
