---
work_package_id: WP07
title: Consolidation's integrity guarantees decided from operational facts, not lane names
dependencies: [WP06]
requirement_refs:
- FR-008
subtasks: []
phase: S4 - Consolidation and acceptance
assignee: ''
agent: claude
shell_pid: ''
history:
- at: '2026-12-24T17:50:00Z'
  actor: claude
  action: Outline generated via /spec-kitty.tasks; subtasks are detailed when its gate opens
agent_profile: implementer-ivan
authoritative_surface: src/specify_cli/consolidation/
create_intent:
- tests/consolidation/test_fact_based_bound.py
execution_mode: code_change
owned_files:
- src/specify_cli/consolidation/approved_bound.py
- src/specify_cli/consolidation/write_branch_bound.py
- src/specify_cli/consolidation/wp_evidence.py
- src/specify_cli/consolidation/wp_attribution.py
- src/specify_cli/consolidation/reconciliation_claim.py
- src/specify_cli/consolidation/done_bookkeeping.py
- src/specify_cli/status/wp_window_selector.py
- tests/consolidation/test_fact_based_bound.py
role: implementer
task_type: implement
---
# Work Package Prompt: WP07 – Consolidation's integrity guarantees decided from operational facts, not lane names

**Requirements:** FR-008. **Depends on:** WP06.

## Gate

WP06, so the facts exist in Events.

## Objective

Re-express each guarantee over the facts (data-model §4; decisions D-3 to D-6):
- the approved claim is bounded by the newest **eligible** admit's `content_sha`;
- default-deny on shared lanes, so the mixed-lane closed world, line attribution and canceled-dependency checks carry over;
- windows key on contributions, and the review range runs from the first unadmitted commit;
- independence comes only from authored guards;
- the landing is recorded as a fact. Progression happens only through a declared transition action (C-010, which waits on Charter: until then consolidation advances no WP, C-008).

Keep the refusal codes where their guarantee is kept. List any renames for the release notes.

## Ratchet

The existing consolidation refusal corpus passes unchanged for software-dev (SC-003). The opposed-lens attacks F1 to F9 (research R-9) each have a test that fails before this WP.

## Working rules (all WPs)

- Read the Mission's `spec.md` (constraints C-001 to C-012), `plan.md`, `research.md` (R-4, R-8, R-9 with decisions D-1 to D-13) and `data-model.md` before you start.
- Purpose before proxy (CLAUDE.md, DIRECTIVE_056). Verify behaviour at public entry points. Write no coverage-only tests, and assert no private structure.
- Use acceptance-test-first where it gives feedback. Report the real sequence of what you did.
- Run the tests you write or change, your blast radius and `make test-fast`, never the whole suite (`NO_FULL_HEAVY_SUITES_IN_MISSION`). Record the commands and counts in the WP history.
- `ruff check`, `ruff format --check` and `mypy` must be clean on the files you touch, with no new suppressions.
- Anything you cannot settle is a question for the orchestrator. The Operator is asked through AskUserQuestion only; never invent an obligation or a workaround.
