---
affected_files: []
cycle_number: 1
mission_slug: core-consumes-only-01MA3P9W
reproduction_command:
reviewed_at: '2026-12-19T10:42:13Z'
reviewer_agent: claude::reviewer-renata
wp_id: WP03
---

# WP03 review, cycle 1: changes requested (reviewer-renata)

I reviewed the range `ddbd31ed..cdcb124e` (the WP03 commits are 0edd2b63, b4be9ea4 and cdcb124e). Tests ran with the lane `.venv` and `SPEC_KITTY_TEST_DB_NAME=test_core_consumes_only_01MA3P9W_lane_a`.

I attributed each failure against the WP02 head (45b00bd3) and the base (37ebc756), each checked out in its own worktree and run with the same flags.

I used two isolation setups:
- Run A: the root conftest, an isolated HOME, and the local `wp04skip` plugin. The plugin drops the `migrate` registrar, which WP04's `kernel.activation_ledger_store` blocks.
- Run B: for `tests/specify_cli/**`, whose `conftest.py` is blocked by WP04's migration discovery, `--noconftest -p tests.conftest` plus an isolated HOME and XDG.

## What holds
- **FR-015.** `tests/invocation/test_record_only_dispatch.py` passes 3/3.
  - With `PYTHONPATH` pointing at the base `src`, it fails 2 of 3. The CLI cannot start once `charter` is refused: `runtime.next...schema` imports `charter.activation.pack_context`. That is the behavioural reason (dispatch needs the engine on base).
  - The import-hook non-vacuity test passes on both revisions.
- **FR-016.** `tests/review/test_interim_gate_binding_fr016.py` passes 2/2.
  - It covers a failing and a passing gate on one code-producing fixture, and a research Mission that is not gated.
  - The binding is the single interim constant and stays fail-open.
- **CLI tree.** I built the app in process without `migrate` and ran `--help` on all 219 paths: no failure.
  - The tree equals base − (`removed_commands.json` ∪ `removed_commands_post_t001.json`), with nothing missing and nothing extra, outside `migrate`.
  - Every post-T001 entry carries its ruling.
  - `removed_commands.json` is unchanged since WP01.
  - `workflow` is kept; `regen` and `glossary` are gone.
- **Command delivery.** `command_installer` renders only the CLI wrappers (`RENDERED_COMMANDS`). Nothing is copied from a pack.
  - The names that kept migrations import resolve: `CANONICAL_COMMANDS`, `InstallReport`, `InstallerError`, `is_legacy_rel_path`, `PreparedCommands`, `SUPPORTED_AGENTS`.
  - The seven ruled skills are in `RETIRED_CANONICAL_SKILL_NAMES`.
- **Dispatch, executor and retrospective.** Dispatch and the executor are record-only and keep no routing, registry or glossary observation. The retrospective deprecation text names no config key.
- **Glossary.** No `import glossary` remains in `src`. The package, command group, runner, `pyproject` package entry and CI registry rows are gone.
- **Retirements.** I sampled one entry from each of the ~50 reason groups among the 349 WP03 `removed_tests.json` entries. I found no surviving behaviour retired without coverage elsewhere, and the repaired tests assert guarantees.
- **Lint and format.** ruff, `ruff format --check --force-exclude` and C901 are clean on the 49 touched `src` files.
- **New suppressions.** The only new ones are two `PLC0415` and one `type: ignore[override]`, each with a rationale.
- **Commit attribution.** Present on all three commits.
- **`historical_skill_renders.json`.** The 8 appended digests are byte-accurate renders of the WP03 text at cdcb124e. Each pre-WP03 version (45b00bd3) was already recorded. They are not renders of earlier releases. They are consistent with the builder's "union of committed versions" rule, so nothing in the file is false.

## Issue 1 (MEDIUM): an always-on CI gate goes red because of this WP
`python scripts/generate_contextive_glossaries.py check` exits 1 on the lane and 0 on 45b00bd3. It fails with "Scope 'src/glossary' directory does not exist", because `.kittify/traceability/contextive-map.yaml` still maps `src/glossary`.

This check is the Contextive gate in `ci-router.yml` and is also run from the `Makefile`. Remove the scope. This is the one use of the retired `.contextive.yml` outside the glossary package.

## Issue 2 (MEDIUM): tests that passed on WP02 head are now red
`tests/next/test_workflow_sequence_runtime.py::test_unknown_workflow_id_in_meta_json_hard_fails` and `::test_project_override_workflow_id_drives_next_action` both fail with `ImportError: resolve_next_workflow_action`. WP03 removed that resolver as dead code.

They cover the removed resolver, which the round-5 and round-8 rulings declare dead. Retire them with an entry in `removed_tests.json`, as you did for `test_planner_resolve_workflow_raises_typed`.

## Issue 3 (MEDIUM): verification of surviving delivery behaviour is left red, not retargeted (T014)
These tests use a prompt-backed command as their fixture's control or expected file. WP03 no longer renders those commands, so the tests can no longer check behaviour that survives:
- `tests/specify_cli/runtime/test_old_root_leftovers.py` (8 tests): the doctor's old-root leftover listing. The control expects `~/.claude/commands/spec-kitty.specify.md`.
- `tests/specify_cli/runtime/test_claude_config_dir.py::test_switching_to_claude_config_dir_leaves_owned_home_copies_untouched`: expects `spec-kitty.plan.md`.
- `tests/specify_cli/runtime/test_startup_no_silent_agent_install.py::test_startup_refreshes_only_installed_configured_agents`: unlinks `spec-kitty.specify.md`.
- `tests/specify_cli/shims/test_generator.py::TestGenerateAllShims::test_correct_placeholder_per_agent` and `tests/specify_cli/shims/test_direct_commands.py::TestAgentSurfaces::test_codex_skills_have_direct_calls`: both expect `spec-kitty-implement/SKILL.md`.

Retarget each one to a rendered command (`status` or `consolidate`), as you did for the installer tests, and keep each control.

## Issue 4 (MEDIUM): the doctor cut leaves the safety registry naming removed subcommands
`src/specify_cli/compat/safety_modes.py` still registers `charter-packs` (removed by this WP) and `mission-type` (removed by WP01). `tests/specify_cli/cli/commands/test_doctor_cli_surface_golden.py::test_safety_registry_doctor_names_are_live_subcommands` fails, and so do the frozen-name, help-snapshot and option-contract cases for those two names.

Remove the names from the registry and update the golden set.

In the same triage, also deal with these:
- `tests/specify_cli/cli/commands/test_doctor_shim_reexports.py`: 6 cases assert re-exports of the deleted charter-pack and profile-health helpers. Retire them with reasons.
- `tests/specify_cli/cli/commands/test_doctor_skills.py::test_doctor_skills_json_error_schema_stable`: `pack_skills` was dropped, which is a stated loss. Update the expected schema.

## Issue 5 (LOW): residue in config
- `ruff.toml` `[lint.extend-per-file-ignores]` keeps entries for 8 files this WP deleted:
  - `src/specify_cli/invocation/router.py`
  - `tests/kernel/test_glossary_runner.py`
  - `tests/specify_cli/cli/commands/test_charter_lint.py`
  - `tests/specify_cli/cli/commands/unit/test_glossary_show.py`
  - `tests/specify_cli/invocation/test_executor_glossary.py`
  - `tests/specify_cli/invocation/test_router.py`
  - `tests/specify_cli/cli/commands/charter/test_charter_write_root_4785.py`
  - `tests/specify_cli/tool_surface/providers/test_agent_profiles.py`
- mypy reports a new `no-any-return` at `src/specify_cli/skills/command_installer.py:444`. Removing the prompt branch dropped the `skill_md: str` annotation, and `specify_cli.*` is `follow_imports=skip`. Annotate the variable.

## Escalated, not required of this WP (coordinator to rule)
- The shipped skill `spk-charter-glossary` (`src/specify_cli/assets/skills/spk-charter-glossary/references/*`) teaches `spec-kitty glossary list/conflicts/resolve`, which WP03 removed.
  - The round-3 ruling retired the seven skills that named removed commands. This skill became an eighth with the round-7 ruling.
  - Retire it or rewrite it: that is the Operator's call.
- Three shipped skills still name `agent retrospect synthesize`: `spec-kitty-program-orchestrate`, `spec-kitty-mission-review` and `spec-kitty-implement-review`. That command was removed before WP03. The removed-command scan of WP05 and WP09 would catch this.

## Not WP03 (attribution only)
The remaining reds in the blast set are red on WP02 head too, or their first error belongs to another WP:
- **WP04:** `MigrationDiscoveryError`, about 840 tests in Run A and Run B; `kernel.activation_ledger_store`.
- **WP02, or WP05's qualification:**
  - Fixtures still import `specify_cli.charter_runtime` or `tests.specify_cli.charter_preflight`: `tests/next/*` and `orchestrator_api/test_answer_decision`.
  - `_runtime_template_key`.
  - `MISSION_DEFINITION_NOT_FOUND` fixtures.
  - The `resolve_gate_bindings_for_transition` arity and `NO_CONTRACT` cases, the same failure as on WP02 head.
  - The retrospective YAML-precedence cases.
