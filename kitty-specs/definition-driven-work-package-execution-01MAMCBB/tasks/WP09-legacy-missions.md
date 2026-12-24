---
work_package_id: WP09
title: 'Missions recorded before this change: interpretation per ruling Q-L, and the derive-once migration'
dependencies: [WP07]
requirement_refs:
- NFR-004
- FR-012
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
authoritative_surface: src/specify_cli/upgrade/migrations/
create_intent:
- src/specify_cli/upgrade/migrations/m_4_0_0_definition_lifecycle_interpretation.py
- tests/specify_cli/upgrade/test_definition_lifecycle_interpretation.py
execution_mode: code_change
owned_files:
- src/specify_cli/upgrade/migrations/m_4_0_0_definition_lifecycle_interpretation.py
- src/specify_cli/upgrade/migrations/order_manifest.txt
- tests/specify_cli/upgrade/test_definition_lifecycle_interpretation.py
role: implementer
task_type: implement
---
# Work Package Prompt: WP09 – Missions recorded before this change: interpretation per ruling Q-L, and the derive-once migration

**Requirements:** NFR-004, FR-012. **Depends on:** WP07.

## Gate

WP07. Q-L is ruled: "Record by migration" (C-013).

## Objective

Missions recorded without a lifecycle keep running (NFR-004, #8501 ruling B), by migration (C-013):
- `spec-kitty upgrade` writes the foundation `work-package` lifecycle into each such Mission's record, once, as an authorised amendment with provenance. Reuse the `mission-type` record-amend mechanism, with `superseded_sha256`.
- Where it comes from: the user supplies the Open Packs definition, or Charter supplies it in a governed project.
- Without a source, `upgrade` refuses and names the pack (`foundation`), the Open Packs release that carries #502/#503, and the exact command.
- The migration is idempotent and recorded in the migration ledger.
- History is interpreted, never rewritten, and no decision facts are minted (D-7). A missing approval stamp stays a refusing gap, and the attestation route remains.
- Then delete WP04's `legacy_interpretation()` and the remaining lane-name readers (FR-012). Core keeps no frozen copy of the incumbent rules.

## Working rules (all WPs)

- Read the Mission's `spec.md` (constraints C-001 to C-012), `plan.md`, `research.md` (R-4, R-8, R-9 with decisions D-1 to D-13) and `data-model.md` before you start.
- Purpose before proxy (CLAUDE.md, DIRECTIVE_056). Verify behaviour at public entry points. Write no coverage-only tests, and assert no private structure.
- Use acceptance-test-first where it gives feedback. Report the real sequence of what you did.
- Run the tests you write or change, your blast radius and `make test-fast`, never the whole suite (`NO_FULL_HEAVY_SUITES_IN_MISSION`). Record the commands and counts in the WP history.
- `ruff check`, `ruff format --check` and `mypy` must be clean on the files you touch, with no new suppressions.
- Anything you cannot settle is a question for the orchestrator. The Operator is asked through AskUserQuestion only; never invent an obligation or a workaround.
