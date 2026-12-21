---
affected_files: []
cycle_number: 2
mission_slug: core-consumes-only-01MA3P9W
reproduction_command:
reviewed_at: '2026-12-19T13:06:22Z'
reviewer_agent: claude::reviewer-renata
wp_id: WP03
---

# WP03 review, cycle 2: changes requested (reviewer-renata)

**Range:** `ddbd31ed..af9459e1`; cycle 2 is commit af9459e1.

**How tests ran:** each run was targeted at the areas this cycle touched and run twice, once on the lane and once on WP02 head 45b00bd3, with the same flags in both:
- lane `.venv`
- isolated HOME/XDG
- the local `wp04skip` plugin
- `tests/specify_cli/**` ran with `--noconftest -p tests.conftest`, because its own conftest is blocked by WP04

## All five cycle-1 issues are fixed (each verified first-hand)
1. **Contextive check:** `generate_contextive_glossaries.py check` exits 0.
2. **Workflow-sequence tests:** `tests/next/test_workflow_sequence_runtime.py` is retired with an entry in `removed_tests.json`.
3. **Retargeted controls:** the tests now use `status` or `consolidate`.
   - These pass: old-root leftovers (9), `shims/test_generator` (78), `shims/test_direct_commands` (28), antigravity migration (55), and the rendered-command cases of the hyphen-names migration.
   - The startup-refresh red belongs to WP09, per the coordinator.
4. **Doctor surface:** `compat/safety_modes.py` no longer lists `charter-packs` or `mission-type`.
   - These pass: `test_doctor_cli_surface_golden` (51), `test_doctor_shim_reexports` (8) and `test_doctor_skills` (33).
5. **Config residue:**
   - No `ruff.toml` entry is left for files WP03 deleted.
   - `command_installer.py` is mypy-clean.
   - All 7 remaining mypy errors in WP03's touched src files were already there on WP02 head. They are WP04's `upgrade/assessment.py` and untyped-import `no-any-return`s.

## Also verified
- **FR-015 and FR-016:** 3/3 and 2/2 still pass.
- **CLI tree:**
  - All 219 `--help` paths start.
  - The tree equals base minus both removed lists, outside `migrate`.
- **Lint:** ruff and `ruff format --check --force-exclude` are clean on the touched src and test files.
- **Round 9 (eighth skill):** `spk-charter-glossary` is gone from assets and listed in `RETIRED_CANONICAL_SKILL_NAMES`.
  - No shipped asset still names a command from `removed_commands.json` or `removed_commands_post_t001.json`. I scanned for every removed path, with and without the `spec-kitty` prefix.
  - The rewording keeps the round-7 qualification: the README says skills are put in force by the governance provider, not by Spec Kitty.
- **Render history:** the 11 appended digests are exactly the af9459e1 renders of the 10 edited files. Every cdcb124e digest is kept, and none is dropped.

## Issue 1 (MEDIUM): a negative case of kept behaviour was retired, not repaired
`tests/specify_cli/next/test_workflow_registry.py::test_unknown_workflow_id_hard_fails_with_available_list` is retired as "Core ships no workflows".

The guarantee it checked survives with the kept `spec-kitty workflow` (Operator round 8): an unknown workflow id raises `UnknownWorkflowError` and does not fall back silently. The raise is in `resolve_workflow_path` in `runtime/next/_internal_runtime/workflow_registry.py`.

No remaining test asserts that raise:
- `test_workflow_guard` covers only the id-mismatch path.
- `test_valid_workflow_id_slug_accepted` accepts any exception.

**Fix:** repair the test rather than retire it. Request an unknown, valid slug with a project override directory present, and assert that `UnknownWorkflowError` names the id and the available project workflows. Then remove its entry from `removed_tests.json`.

## Issue 2 (LOW): two files that test removed commands were not triaged
Both files now collect, because WP03 fixed the app build, and then fail.

1. `tests/specify_cli/cli/commands/unit/test_doctor_charter_packs_integrity.py` (3 tests) tests `doctor charter-packs`.
   - That command is a pinned removal; its sibling `test_doctor_charter_packs*.py` files were retired in this cycle.
2. `tests/specify_cli/cli/commands/unit/test_charter.py` (7 tests) tests the `charter interview` decision-moment calls.
   - It imports `charter.activation.interview`, and `charter interview` is removed.

**Fix:** retire both with reasons.

## Escalated, not required of WP03 (coordinator to rule)
- **Shipped skills point agents at the deleted package and at incumbent governance paths.** These are not removed commands, so they fall outside the round-3 and round-9 rule:
  - `spk-charter-spdd-reasons/references/reasons-canvas-workflow.md:62` tells agents to `from charter.offering.spdd_reasons.activation import is_spdd_reasons_active`.
  - Its fallback reads `activated_*` keys from `.kittify/config.yaml` / `charter.yaml`, which is local governance resolution (ADR-0007).
  - Line 54 suggests "running the charter interview".
  - `spec-kitty-runtime-review/SKILL.md:32,63` says the review criteria come "from charter.offering".
  - These should be rewritten (provider or native guidance), handed to WP11, or the SPDD skill retired. That decision is yours or the Operator's.

## Not WP03 (attribution)
The other reds in these runs are either red on WP02 head too, or in files that failed collection there; their first error belongs to other work:
- **WP04:** `MigrationDiscoveryError`, which affects `init` and the clone upgrade.
- **WP02 or WP05:**
  - Fixtures still import the deleted `specify_cli.charter_runtime`. These are in `tests/next/*`, `tests/runtime/test_analyze_step` and `tests/specify_cli/next/test_next_invocation_lifecycle_seam`.
  - `test_cli_boundary_mission_types` fails on the new output shape of `mission_type.py`, which WP02 changed (0c7d2366).
  - `test_wp03_no_selector_exit2` patches a removed `mission_type` attribute.
  - `MISSION_DEFINITION_NOT_FOUND` fixtures.
- **WP09:** `test_startup_refreshes_only_installed_configured_agents`, per the coordinator's ruling.
