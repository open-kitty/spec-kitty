---
work_package_id: WP03
title: 'Core evaluates the guards a definition names: the six builtins and guard/1 assets'
dependencies: [WP01]
requirement_refs:
- FR-004
- NFR-002
subtasks:
- T009
- T010
- T011
- T012
phase: S1 - Definition consumption and legality
assignee: ''
agent: claude
shell_pid: ''
history:
- at: '2026-12-24T17:40:00Z'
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
task_type: implement
---
# Work Package Prompt: WP03 – Core evaluates the guards a definition names: the six builtins and guard/1 assets

**Requirements:** FR-004, NFR-002. **Depends on:** WP01.

## Objective

One guard evaluator: `evaluate(guard, config, context) -> GuardOutcome{result: pass|fail|indeterminate, findings}`. It is pure with respect to the record, and it records nothing. Core records outcomes elsewhere (S2b). Asset guards run under Charter's guard/1 interface (ADR-0054 d.4 and d.7; spec C-007). Builtins are Core's own checks (ADR-0054 d.6), with semantics written once, here, free of lane names (decision D-2).

## Subtasks

- **T009 Context.** `GuardContext` carries:
  - the WP id and its standing (a state name, opaque);
  - its declared dependencies and their standings;
  - the edge `(from, to, event)`;
  - the move's actor;
  - the repository root and changed files;
  - access to the WP's existing records (`review_result`, `review_ref`, actors, `lane_head`).

  The context is built by the caller; the evaluator reads nothing else.
- **T010 Builtins.**
  - `transition-context-complete`: actor, workspace and reason are present, as today.
  - `implementation-ready`: commits beyond the WP's base that touch its owned files.
  - `spec-kitty-pre-review`: delegate to Core's existing pre-review gate. Verify that its implementation reads no lane name, and report any that it does.
  - `review-ref`: the move carries a review reference.
  - `review-approved`: a recorded review verdict of approval whose reviewer is independent of the WP's contributors (`status.actor_identities_independent`). This keeps `REVIEW_NOT_INDEPENDENT` for software-dev; ruling E-2 / C-011.
  - `dependency-ready`: in S1, today's predicate. Every declared dependency is approved or done, or canceled with operator provenance. Mark it in code as the S1 interim. The form free of lane names (an eligible admit in force, or a terminal state whose outcome the guard's `config` lists) lands with S2b, when admit facts exist in Events. Don't invent another predicate.
- **T011 guard/1 runner for assets.**
  - Run the recorded asset as a subprocess. Write one JSON object to stdin with the keys the ADR lists: mission type, step or lifecycle, `from`, `to`, the event as `on`, the WP id, repository root, changed files, and `config`.
    - The ADR's key names are unpublished (a Lab gap). Use the names the Crossroads specimen assets read (`repository_root`, `work_unit_id`, `config` and so on) and document them as Core's reading.
  - Exit 0 is pass, 1 fail, 2 indeterminate. Any other exit, a timeout (`limits.timeout_seconds`) or bad stdout counts as indeterminate.
  - Trust: run only assets from packs the project explicitly trusts (`.kittify/config.yaml` key `trusted_guard_packs`, defaulting to none). An untrusted asset is refused at load time, not treated as indeterminate (ADR-0054 d.7).
  - Sandbox: a read-only intent, no network where the platform allows it. State plainly in the docstring what is and isn't enforced on each OS.
  - `on_indeterminate` and `blocking` are applied by the caller's decision helper, `decide(outcomes) -> allowed, refusals`.
- **T012 Tests:** one per builtin with a positive and a negative case, the guard/1 exit-code and timeout contract with a real tiny script asset, and the trust refusal.

## Definition of done

- Each builtin and the asset runner are verified at `evaluate`.
- No lane names appear, except in the documented S1 interim of `dependency-ready`.

## Working rules (all WPs)

- Read the Mission's `spec.md` (constraints C-001 to C-012), `plan.md`, `research.md` (R-4, R-8, R-9 with decisions D-1 to D-13) and `data-model.md` before you start.
- Purpose before proxy (CLAUDE.md, DIRECTIVE_056). Verify behaviour at public entry points. Write no coverage-only tests, and assert no private structure.
- Use acceptance-test-first where it gives feedback. Report the real sequence of what you did.
- Run the tests you write or change, your blast radius and `make test-fast`, never the whole suite (`NO_FULL_HEAVY_SUITES_IN_MISSION`). Record the commands and counts in the WP history.
- `ruff check`, `ruff format --check` and `mypy` must be clean on the files you touch, with no new suppressions.
- Anything you cannot settle is a question for the orchestrator. The Operator is asked through AskUserQuestion only; never invent an obligation or a workaround.
