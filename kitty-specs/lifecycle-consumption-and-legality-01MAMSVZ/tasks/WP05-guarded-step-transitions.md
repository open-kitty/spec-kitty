---
work_package_id: WP05
title: Guarded Mission-level step transitions; the transition taken is recorded
dependencies:
- WP01
- WP03
requirement_refs:
- FR-005
- FR-006
planning_base_branch: main
merge_target_branch: main
branch_strategy: Planning artifacts for this mission were generated on main. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into main unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-lifecycle-consumption-and-legality-01MAMSVZ
base_commit: 716965c241f00a5ff6b4187d140b32ffad1a5b17
created_at: '2026-12-24T22:20:18.916466+00:00'
subtasks:
- WP05-T1
phase: S1
history:
- at: '2026-12-24T20:20:00Z'
  actor: claude
  action: Prompt generated via /spec-kitty.tasks
agent_profile: implementer-ivan
authoritative_surface: src/runtime/next/_internal_runtime/
create_intent:
- tests/next/test_guarded_step_transitions.py
execution_mode: code_change
owned_files:
- src/runtime/next/_internal_runtime/schema.py
- src/runtime/next/_internal_runtime/engine.py
- src/runtime/next/runtime_bridge_engine.py
- src/runtime/next/progression_record.py
- tests/next/test_guarded_step_transitions.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---
# Work Package Prompt: WP05 – Guarded Mission-level step transitions; the transition taken is recorded

**Requirements:** FR-005, FR-006. **Depends on:** WP01, WP03.

## Objective

A step's transitions may carry guards. Among the transitions on the reported event (none means `next`, per #8529), exactly one whose guards pass is taken. If none passes, or more than one does, Core refuses by name, and nothing is written.

## Design

- **Guards in the schema.** `_internal_runtime/schema.py:162`: `PromptTransition` gains `guards`.
- **Choosing a transition.**
  - `engine.py:87` `select_transition` takes an injected `choose(transitions) -> PromptTransition | Refusal`. The bridge, `runtime_bridge_engine.py`, implements it with WP03's evaluator.
  - `engine.py:583` `check_reported_event` uses the same chooser.
- **Recording (D1).** `progression_record.py` / `engine._advance_rows` (:684) records the transition taken (from step, to step, event) in the existing `mission_next` shapes. Those models are `extra="forbid"`, so guard outcomes are **not** recorded; they wait for spec-kitty-events #393.
- **Guard inputs.** For step guards, `GuardInputs` carries the step context. Of the six builtins, only `transition-context-complete` and `review-ref` make sense at step level. Any other builtin on a step transition is refused at load by WP01 with a named code; coordinate that with WP01.

## Tests

At `next`:
- a guarded branch is chosen by its guards;
- an ambiguous pair (both pass) and an empty set (none pass) are refused with nothing written;
- the transition taken appears in `mission-events.jsonl`;
- an unguarded `next` behaves as on main.

## Working rules

- First read the Mission's `spec.md` (C-001 to C-007), `plan.md` (decisions D1–D9) and the umbrella `kitty-specs/definition-driven-work-package-execution-01MAMCBB/` (`data-model.md`; `research.md` R-3/R-4/R-9).
- Purpose before proxy (CLAUDE.md, DIRECTIVE_056). Verify behaviour at public entry points. Don't write coverage-only tests or assert private structure. Use acceptance-test-first where it gives feedback, and report the real sequence.
- **Tests to run:** the tests you write or change, your blast radius, `make test-fast`, and the specific architectural gate files you touch. Never a whole-suite run. If you touch `tests/conftest.py`, `tests/_support/`, `pytest.ini` or `pyproject.toml`, tell the orchestrator so a full run is dispatched (C-003). Record commands and counts with `spec-kitty agent tasks add-history <WP> --note`.
- **Lint and typing:** `ruff check`, `ruff format --check` and `mypy` clean on touched files, with no new suppressions.
- **Escalation:** take anything you can't settle to the orchestrator. Operator decisions go through AskUserQuestion only. Never invent an obligation or a workaround.
