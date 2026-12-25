---
work_package_id: WP03
title: Core evaluates the six contract builtins; decide() applies blocking and on_indeterminate
dependencies:
- WP01
requirement_refs:
- FR-004
planning_base_branch: main
merge_target_branch: main
branch_strategy: Planning artifacts for this mission were generated on main. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into main unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-lifecycle-consumption-and-legality-01MAMSVZ
base_commit: d89cd8c48bce57b4300fb865a38d71739f031a3a
created_at: '2026-12-24T21:56:09.435348+00:00'
subtasks:
- WP03-T1
phase: S1
history:
- at: '2026-12-24T20:20:00Z'
  actor: claude
  action: Prompt generated via /spec-kitty.tasks
agent_profile: implementer-ivan
authoritative_surface: src/specify_cli/status/guards/
create_intent:
- src/specify_cli/status/guards/__init__.py
- tests/status/guards/__init__.py
execution_mode: code_change
owned_files:
- src/specify_cli/status/guards/**
- tests/status/guards/**
role: implementer
tags: []
task_type: implement
tracker_refs: []
---
# Work Package Prompt: WP03 – Core evaluates the six contract builtins; decide() applies blocking and on_indeterminate

**Requirements:** FR-004. **Depends on:** WP01.

## Objective

`evaluate(entry, definition, inputs) -> GuardOutcome{result: pass|fail|indeterminate, findings}`. It is pure, and the guard records nothing.

`decide(outcomes) -> (allowed, refusals)` applies `blocking` and `on_indeterminate`. An absent `on_indeterminate` means block.

## Design

**Today** (verified): guards live in `WPState.guard_for` (`wp_state.py:420–608`), `GuardContext` (`status/models.py:1047`) is built at `transition_pipeline.py:445`, and readiness is computed at `coordination/status_transition.py:1717`.

**`context.py`:** `GuardInputs`, built by the caller from what `prepare_transition` already has:
- wp_id, standing, `edge(from,to,event)`, actor;
- workspace_context, reason, review_ref, evidence, review_result;
- subtasks_complete, implementation_evidence_present, dependency_readiness, pre_review_verdict;
- repo_root, mission_type, step.

**`builtins.py`.** Each builtin keeps today's predicate, so behaviour is preserved (US1):
- `transition-context-complete`: an actor; a workspace on start; a reason on reset (:421/:451/:507).
- `dependency-ready`: `readiness.satisfied`, fail-open on `None` as at :428. This is the S1 interim.
- `implementation-ready`: `subtasks_complete and implementation_evidence_present` (:492–503).
- `review-approved`: `_check_in_review_approval` / `_check_reviewer_approval` (:688–713). Today's predicate only. **No independence check at the move** (C-007).
- `review-ref`: `has_review_ref` (:90).
- `spec-kitty-pre-review`: the verdict the shell gate already produced (`tasks_move_task_gates.py:1646`).

No builtin reads a role or a lane name, except what today's predicates already compare.

## Tests

For each builtin, at `evaluate`, a positive and a negative case, plus `decide` for blocking, non-blocking and indeterminate.

## Working rules

- First read the Mission's `spec.md` (C-001 to C-007), `plan.md` (decisions D1–D9) and the umbrella `kitty-specs/definition-driven-work-package-execution-01MAMCBB/` (`data-model.md`; `research.md` R-3/R-4/R-9).
- Purpose before proxy (CLAUDE.md, DIRECTIVE_056). Verify behaviour at public entry points. Don't write coverage-only tests or assert private structure. Use acceptance-test-first where it gives feedback, and report the real sequence.
- **Tests to run:** the tests you write or change, your blast radius, `make test-fast`, and the specific architectural gate files you touch. Never a whole-suite run. If you touch `tests/conftest.py`, `tests/_support/`, `pytest.ini` or `pyproject.toml`, tell the orchestrator so a full run is dispatched (C-003). Record commands and counts with `spec-kitty agent tasks add-history <WP> --note`.
- **Lint and typing:** `ruff check`, `ruff format --check` and `mypy` clean on touched files, with no new suppressions.
- **Escalation:** take anything you can't settle to the orchestrator. Operator decisions go through AskUserQuestion only. Never invent an obligation or a workaround.
