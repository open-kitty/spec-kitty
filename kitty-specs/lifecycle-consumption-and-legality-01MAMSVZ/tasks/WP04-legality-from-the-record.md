---
work_package_id: WP04
title: A WP's moves are the recorded lifecycle's edges whose guards pass; legacy Missions in one function
dependencies:
- WP01
- WP03
requirement_refs:
- FR-003
- NFR-002
planning_base_branch: main
merge_target_branch: main
branch_strategy: Planning artifacts for this mission were generated on main. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into main unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-lifecycle-consumption-and-legality-01MAMSVZ
base_commit: 716965c241f00a5ff6b4187d140b32ffad1a5b17
created_at: '2026-12-24T22:20:18.928823+00:00'
subtasks:
- WP04-T1
phase: S1
history:
- at: '2026-12-24T20:20:00Z'
  actor: claude
  action: Prompt generated via /spec-kitty.tasks
agent_profile: implementer-ivan
authoritative_surface: src/specify_cli/status/
create_intent:
- tests/status/test_recorded_lifecycle_legality.py
execution_mode: code_change
owned_files:
- src/specify_cli/status/wp_state.py
- src/specify_cli/status/transitions.py
- src/specify_cli/status/transition_pipeline.py
- src/specify_cli/status/bootstrap.py
- src/specify_cli/status/validate.py
- src/specify_cli/coordination/status_transition.py
- src/specify_cli/cli/commands/agent/tasks_transition_core.py
- src/specify_cli/lanes/recovery.py
- tests/status/test_recorded_lifecycle_legality.py
- tests/status/test_transitions.py
- tests/specify_cli/status/test_wp_state.py
- tests/status/test_bootstrap.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---
# Work Package Prompt: WP04 – A WP's moves are the recorded lifecycle's edges whose guards pass; legacy Missions in one function

**Requirements:** FR-003, NFR-002. **Depends on:** WP01, WP03.

## Objective

For a Mission with a recorded lifecycle, a move is legal only if all of these hold:
- the edge `(standing, to)` exists in the recorded lifecycle;
- WP03's `decide` passes over the edge's guard entries;
- Core's integrity checks pass (D2): genesis target, force needs an actor and a reason, `REVIEW_REF_REQUIRED_EDGES`, and `review_result` on every exit from `in_review`.

`force` is unchanged. A WP is seeded into `lifecycle.initial`.

## Design

- **Seam.** The seam is `coordination/status_transition.py:1717–1728` (single) and `:2091` (batch), going through `prepare_transition` to `validate_transition` (`transition_pipeline.py:445`). There are also probes at `tasks_transition_core.py:386` and `lanes/recovery.py:83`, and edge readers at `status/validate.py:55`, `review_roles.py:407,428` and `tasks_transition_core.py:753`.
- **Lifecycle read.** Read the recorded lifecycle once, beside the readiness read, and pass it through: `validate_transition(from, to, ctx, *, lifecycle)`. Make `lifecycle` a required keyword, so every caller decides explicitly.
- **Legacy.** `lifecycle_definition.legacy_interpretation(definition)` is the **one** function that names `implement` and `review`. For a record with no lifecycle, it returns:
  - an executable lifecycle equal to today's machine, derived from `wp_state`, so it is never copied;
  - today's guards;
  - implement `completes_when = [for_review, approved, done, canceled]`, matching `_wp_blocks_step`;
  - review's operator-provenance cancel rule as a predicate override, flagged for deletion by S4.

  Agree the signature with WP01, which uses it in `code_producing()`. `wp_state.py` keeps its classes for display; edge and guard decisions go only through this path.
- **Seeding.** Change `bootstrap.py:194` to `to_lane=lifecycle.initial`.

## Tests

- **New acceptance tests** at `move-task`, in `tests/status/test_recorded_lifecycle_legality.py`:
  - #502 software-dev accepts every incumbent move;
  - a definition with a move/edge pair removed refuses that move by name and writes nothing (the SC-001 control);
  - a failing guard refuses.
- **Kept as legacy ratchets:** `tests/status/test_transitions.py` and `tests/specify_cli/status/test_wp_state.py`, passing the legacy lifecycle explicitly. `fsm_parity_baseline.jsonl` stays.

## Working rules

- First read the Mission's `spec.md` (C-001 to C-007), `plan.md` (decisions D1–D9) and the umbrella `kitty-specs/definition-driven-work-package-execution-01MAMCBB/` (`data-model.md`; `research.md` R-3/R-4/R-9).
- Purpose before proxy (CLAUDE.md, DIRECTIVE_056). Verify behaviour at public entry points. Don't write coverage-only tests or assert private structure. Use acceptance-test-first where it gives feedback, and report the real sequence.
- **Tests to run:** the tests you write or change, your blast radius, `make test-fast`, and the specific architectural gate files you touch. Never a whole-suite run. If you touch `tests/conftest.py`, `tests/_support/`, `pytest.ini` or `pyproject.toml`, tell the orchestrator so a full run is dispatched (C-003). Record commands and counts with `spec-kitty agent tasks add-history <WP> --note`.
- **Lint and typing:** `ruff check`, `ruff format --check` and `mypy` clean on touched files, with no new suppressions.
- **Escalation:** take anything you can't settle to the orchestrator. Operator decisions go through AskUserQuestion only. Never invent an obligation or a workaround.
