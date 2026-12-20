---
work_package_id: WP07
title: Closed-world definitions and declared capabilities
dependencies:
- WP06
requirement_refs:
- FR-013
- FR-014
- FR-016
- NFR-003
planning_base_branch: feat/core-consumes-only
merge_target_branch: feat/core-consumes-only
branch_strategy: Planning artifacts for this mission were generated on feat/core-consumes-only. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/core-consumes-only unless the human explicitly redirects the landing branch.
subtasks:
- T027
- T028
- T029
phase: Phase 2 - Replacement
history:
- at: '2026-12-18T05:46:43Z'
  actor: system
  action: Prompt generated via /spec-kitty.tasks
agent_profile: python-pedro
authoritative_surface: src/specify_cli/review/gate_bindings.py
create_intent:
- tests/review/test_interim_gate_binding.py
execution_mode: code_change
model: ''
owned_files:
- src/specify_cli/review/gate_bindings.py
- tests/next/test_mission_definition.py
- tests/review/test_interim_gate_binding.py
- tests/_support/fixtures/open_packs/**
- src/runtime/next/runtime_bridge_cores.py
- src/runtime/next/runtime_bridge_composition.py
- src/specify_cli/mission.py
- src/specify_cli/design/context.py
- src/specify_cli/analysis_inputs.py
- src/specify_cli/runtime/resolver.py
- src/specify_cli/core/mission_creation_scaffold.py
- src/specify_cli/core/commit_recipe.py
- src/specify_cli/cli/commands/agent/mission_setup_plan.py
- src/specify_cli/cli/commands/agent/tasks_parsing_validation.py
- src/specify_cli/cli/commands/agent/mission_check_prerequisites.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP07 – Closed-world definitions and declared capabilities

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile specified in the frontmatter, and behave according to its guidance before parsing the rest of this prompt.

- **Profile**: `python-pedro`
- **Role**: `implementer`
- **Agent/tool**: `claude`

Then load the action context yourself: `spec-kitty charter context --action implement --profile python-pedro`. Read the referenced sources directly; this prompt points at them, it does not reproduce them.

---

## ⚠️ IMPORTANT: Review Feedback

- **Has review feedback?** Check the `review_ref` field in the event log (`spec-kitty agent tasks status`).
- Address every feedback item before your work is complete; record progress with `spec-kitty agent tasks add-history <WPID> --note "..."`.

---

## Objectives & Success Criteria

- Definitions are executed as written or refused; capabilities come from what they declare; the interim gate keys on the declared capability.

## Context & Constraints

- Spec: `kitty-specs/core-consumes-only-01MA3P9W/spec.md` (requirements this WP serves are listed in its frontmatter `requirement_refs` after finalize).
- Plan: `plan.md` (Implementation Concern Map), `research.md` (R-01..R-11), `data-model.md`, `contracts/cli-surface.md`, `quickstart.md`, `occurrence_map.yaml` (this Mission is a bulk edit: every `charter` import you touch is classified there; record per-file outcomes in your commit messages).
- Squad dispositions: `research/post-spec-squad.md`.
- Direction: Wayfinder ADR-0007 (Core executes and consumes; no local resolution, layering, default or fallback; three provider situations); Wayfinder PR #74 proposal §9 (deletion first). Read them yourself; do not rely on this summary.
- Constraint C-003: build nothing that only keeps the incumbent working. Phase 1 (WP01–WP05) is the cut: WP01 deletes the package, WP02–WP04 make the tree import and run again by removing Core's use of it (answering "none", the provider, or the recorded definition), WP05 qualifies the cut. The tree may be red between WP01 and WP05 (spec Assumptions; RC9 is the instrument). Phase 2 (WP06–WP11) adds replacement behaviour on the qualified tree.
- Constraint C-002: PRs #8333 and #8334 stay untouched; if you edit a file #8334 also edits, keep the provider interface (`core/governance_provider.py` public functions) stable.
- Test policy: `make test-fast`, the owning subsystems' test directories, and the specific architectural gate files you touch (CLAUDE.md "Test policy"). Every refusal or absence assertion is paired with a positive control on the same fixture (tactic `acceptance-criteria-non-vacuity`). ruff, mypy and `make format-check-files` clean; no new suppressions; complexity <= 15.
- Ownership: phase-1 WPs are codebase-wide (they reach every importer, including tests, CI and scripts); phase-2 WPs stay inside `owned_files`, and a small out-of-map edit needs a one-line rationale in the commit message.

## Branch Strategy

- **Strategy**: lane-based execution; `finalize-tasks` computes lanes from the declared dependencies.
- **Planning base branch**: `feat/core-consumes-only`
- **Merge target branch**: `feat/core-consumes-only`
- Prepare the workspace only with `spec-kitty agent action implement WP07 --mission core-consumes-only-01MA3P9W --agent <name>`; never hand-pick a base branch.

**Dependencies**: WP06 (a claim gate: they must be approved or done).

## Subtasks & Detailed Guidance

### Subtask T027 – Closed-world reader

Purpose: FR-013. Refuse any key not executed, top level and step level (`MISSION_DEFINITION_UNSUPPORTED_FIELD` naming it); `substeps` carried as written; provenance file accepted; the executed/carried sets documented in the module docstring. Tests: every Open Packs type at the pinned revision (foundation software-dev, research, plan; writing documentation; qa — pinned copies committed under `tests/_support/fixtures/open_packs/`) loads; `work_package_lifecycle` and `zz_unrecognised` at top level and step level each refuse.

### Subtask T028 – Declared capabilities

Purpose: FR-014, research R-10. `MissionDefinition.code_producing` from declared work-package steps; `requires_substantive_spec` as declared. Tests: software-dev keeps the implementation-commit prerequisite; a new id declaring the same steps behaves the same; a `software-dev` id with those steps removed is not code-producing; research is not.

### Subtask T029 – Gate binding on the declared capability

Purpose: FR-016. Switch `review/gate_bindings.py`'s predicate from today's software-dev to `code_producing`; tests: failing gate blocks, passing allows, gate tool missing → move proceeds (fail-open), research not gated.

## Implementation Guidance

Edits `mission_definition.py` after WP06 (out of this WP's map by design: WP06 owns the file; record it).

## Pre-implement squad remediations (2026-12-18)

Sources: `analysis-report.md` and `research/post-spec-squad.md` §6. These bind; where they differ from the subtasks above, they win.

- **Capability readers (ownership corrected after analyze v2):** the readers of the capability fields outside the deleted package are owned here (see `owned_files`). Readers owned elsewhere: `runtime/next/mission_definition.py` and `cli/commands/mission_type.py` (WP06), `runtime/next/prompt_builder.py` and `cli/commands/agent/workflow_executor.py` (WP08); edit those only as an out-of-map edit with a one-line rationale. Re-check with `grep -rln "requires_substantive_spec\|implementation_commit\|code_producing" src`.
- **FR-014 inverse case (retained evidence check):** a `software-dev` id whose work-package steps are removed is not code-producing; show this failing on the base revision (the WP05-approved tip of `feat/core-consumes-only`, recorded by SHA) for the behavioural reason: the base keys on the id.
- **Command tree:** re-run WP05's T022(b) check after this WP.
- **Tests to run:** `tests/next/test_mission_definition.py`, `tests/review/test_interim_gate_binding.py`, `tests/next/`, `tests/review/`, and the test files of every module touched.
- **NFR-003:** `MISSION_DEFINITION_UNSUPPORTED_FIELD` and the duplicate code are added to the definition error family and shown in `--json`.

- **Missing definition is not "not code-producing" (Operator ruling, round 5).** When deriving `code_producing` (FR-014, FR-016), a Mission with no recorded definition refuses `MISSION_DEFINITION_NOT_FOUND` (as WP02's review readiness does); FR-016's interim gate stays fail-open only for the gate's own failure to run.

- **Clock:** `kernel.clock.now_epoch` is retired on main (#8365); use `now_utc().timestamp()` in new code.

## Planning refresh (2026-12-19, handover)

- **Override tier, retired (ruling (b), 20 December 2026):** retire the template override tier: the resolver reads only the recorded definition, with no reading of `.kittify/overrides/missions/<type>/templates/` and no precedence machinery. Never delete or rewrite files under `.kittify/overrides/`. Keep rendering that does not depend on the override layer (a recorded definition's templates, agent command rendering); if a rendering path is ambiguous, stop and list it for the coordinator. Record removed behaviour in `removed_commands_post_t001.json` (`removed_behaviours`) and retired tests in `removed_tests.json`, citing ruling (b). Add no replacement override mechanism (G).
- **Override residue found in WP05 (20 December 2026):** two surviving readers of `.kittify/overrides/` remain on the lane: `config --show-origin` still names `.kittify/overrides/templates` as a source (test `test_a_project_override_is_named_as_the_source`), and the workflow registry (`workflow_registry.py`, about line 213) still searches `.kittify/overrides/workflows`. Treat both under ruling (b): retire the override reading and its test with a `removed_tests.json` record, or, if one is not override-tier behaviour, stop and list it for the coordinator.
- **Operator answer (20 December 2026, given directly in the coordinating session): step guards "Key guards on step ids".** The `next` runtime's step guards (tasks, analysis, requirement checks; `runtime_bridge_cores._GUARD_TABLES`, `runtime_bridge.py`, `runtime_bridge_query.py` `MISSION_TYPE_SOFTWARE_DEV`) apply when the recorded definition declares the step they belong to, as `code_producing` does; the Mission Type id table goes, so a new id declaring software-dev's steps gets the same guards and a software-dev id without them gets none (FR-014). Out-of-map files are in scope for this.
- **Coordinator decisions (20 December 2026):** (1) `workflow_registry.py` reading `.kittify/overrides/workflows` is storage for project-authored workflows behind the kept `spec-kitty workflow` command (round 8), not override precedence; it stays, recorded as such. (2) A malformed recorded definition at the interim gate stays as WP03 pinned it, provided review readiness already refuses that Mission on the same transition (an existing mechanism protects it); show that with a test, otherwise list it for the coordinator.
- **Operator answers (20 December 2026, given directly in the coordinating session), completing "Key guards on step ids":** (1) guard default "Declared blocking outputs": a step with no guard of its own checks the blocking outputs its recorded definition declares for it and passes when there are none; the per-family fallbacks (research/documentation fail-closed, software-dev pass-all, `UnregisteredMissionFamilyError`) go, and `_GUARD_TABLES` becomes a table keyed on step id. (2) "Move both to declared steps": artifact-only acceptance applies to any definition that declares no work-package steps (not the `plan` id), and the requirement-reference format check follows what the definition declares, not the `research` id; if the contract cannot express it, request the field from Open Packs (ADR-0006 §1) and list it rather than invent one.
- **Operator confirmation (20 December 2026, relayed by the dispatcher): "Accept: both apply."** Declared blocking outputs are always checked, in addition to any step guard, and are the fallback when a step has no guard of its own.
- **Coordinator decisions after review cycle 1 (20 December 2026):** (1) the interim gate refuses any `MissionDefinitionError` for the recorded definition (missing, malformed, unsupported field) even with `--force`, because `--force` skips review readiness; it stays fail-open only when the gate tooling itself cannot run (round 5). This replaces the earlier decision to keep the WP03 fail-open on a malformed definition. (2) Stated consequence of keying guards on step id: any definition declaring a step named `validate`, `publish`, `audit` or `design` gets those steps' guards.
- **Attributed reds from WP05:** `tests/tasks/test_planning_workflow_integration.py` (3, out of matrix): setup-plan reads a project `.kittify/templates/plan-template.md`, the override tier. Bring them to the recorded-definition behaviour or retire them under ruling (b).
- **From WP05 T048 (ruling (c)):** a definition that still declares `requires_inputs`, `audit_steps` or `raci` loads silently today (extra keys ignored). T027's closed-world reader refuses them (`MISSION_DEFINITION_UNSUPPORTED_FIELD`), which closes this; test it with one of those keys. The three unused fixture missions `tests/fixtures/missions/{erp-integration,missing-retrospective,reserved-shadow}` declare retired keys: delete them if still unused, or bring them to the closed world.

## Definition of Done

- [ ] FR-013, FR-014, FR-016 tests pass with controls.
- [ ] New codes shown in human and `--json` output.

## Risks

- Open Packs adding a lifecycle reference will make 4.0 refuse those types: stated consequence (research R-07).

## Reviewer Guidance

Check the arbitrary-key case and the inverse capability case are present.

## Activity Log

- 2026-12-18T05:46:43Z – system – Prompt created.
- 2026-12-20T17:00:00Z – claude::python-pedro – T027–T029 implemented on lane-a (d821551689, b23b4de9ff, ba2bf528cc, 58b9215313, f3c27512db). T027: closed-world reader refuses MISSION_DEFINITION_UNSUPPORTED_FIELD at top and step level (substeps carried, provenance.yaml accepted); all 6 pinned Open Packs types load; unused fixture missions deleted. T028/T029: code_producing and the interim gate read the recorded definition; a missing definition refuses MISSION_DEFINITION_NOT_FOUND (round 5), an unreadable one keeps the fail-open degrade (listed for the coordinator). Ruling (b): resolver override tier, `config --show-origin` override source and the accept "Last resort" override advice retired with records; nothing under .kittify/overrides is touched. Stopped on: workflow registry store (.kittify/overrides/workflows) and type-id-keyed guard tables; see the report. Not moved to for_review.
- 2026-12-20T18:30:00Z – claude::python-pedro – Follow-up to the coordinator's answers (19587a5e2b), lane-a d2126c4de8, 998915e0cb. (2) workflow_registry.py is kept unchanged: `.kittify/overrides/workflows` is the storage for project-authored workflows behind the kept `spec-kitty workflow` command (round 8), not override precedence. (3) A malformed recorded definition: the interim gate keeps WP03's fail-open because review readiness refuses the same in_progress->for_review move first (test drives move-task: refused, nothing recorded; control with readiness stubbed: recorded). (1) Step guards: the finalized-board behaviour of `next` (never-rewind gate, front phase, finished-board command; runtime_bridge.py ~803/~1109, runtime_bridge_query.py:500) now follows the declared work-package steps. The `_GUARD_TABLES` part is stopped: the family-level defaults (fail-closed "No guard registered for <family> action", software-dev's pass default, the custom-type blocking-outputs default) and the `accept` step have no single owning step; listed in the report.
- 2026-12-20T20:00:00Z – claude::python-pedro – Operator answers applied on lane-a (c83fb185ad, dad4fe2680, 8098034881). Step guards: `_GUARD_TABLES` replaced by `STEP_GUARDS` keyed on step id (hyphen/underscore normalised in `guard_step_key`); implement/review take the work-package guard where the run or recorded definition declares the work-package steps; a step with no guard checks its declared blocking outputs and passes when there are none; the per-family fallbacks and `UnregisteredMissionFamilyError` are removed (15 retired tests recorded). Artifact-only acceptance now applies to any definition declaring no work-package steps (was the `plan` id). The research requirement-reference format is left keyed on the `research` id: the definition contract cannot express requirement kinds (stopped; see report).
- 2026-12-20T21:00:00Z – claude::python-pedro – Interim limitation against FR-014: the requirement-reference kinds (DR/AR/QR) stay keyed on the `research` id until Core consumes Charter's requirement system (open-kitty/spec-kitty-charter#826); related: open-kitty/open-packs#443. Sites: `requirement_mapping/grammar.py` (`_kinds_for`, `parse`, `find_all`, `declared_shape_patterns`, `malformed_declared_lead`, `classify`; comment added at `_kinds_for`), `runtime/next/runtime_bridge_cores.py` (`_iter_requirement_refs`, `_classify_wp_refs`), `cli/commands/agent/mission_finalize_validation.py:81`, `cli/commands/agent/mission_setup_plan.py:427`, `missions/_substantive.py` (219, 247, 250, 576, 795). Acceptance triage (fbc6271b26): `tests/acceptance/test_first_run_path.py` had 11 reds at the lane tip (green on base 09c76ee62f). 9 were WP06-caused (explicit supply: the tutorial fixtures ran `init` with no definition) and now pass `init --mission-type <pinned software-dev>` as a real first run does; 2 (codex `init`) were WP03-caused (Core no longer renders `spec-kitty-plan`) and now require every command Core renders. No assertion weakened, none retired. No other tests/acceptance file is red; tests/acceptance: 126 passed.
- 2026-12-20T23:30:00Z – claude::python-pedro – Review cycle 1 fixes on lane-a (fa33b3fc95, 40fc453dc6, 28a18d6c3a). (1) `next --result` no longer raises on an unreadable recorded definition: the never-rewind gate defers every MissionDefinitionError to the run start, which renders a `blocked` decision carrying the definition's code (error_code, and the code leads the human reason); the board front phase answers an existing run the same way (tests/next/test_unreadable_definition_next.py, red on the previous tip). (2) A step's declared blocking outputs apply beside its own guard, less those the guard already checks (`GUARD_COVERS`): the pinned qa `review` again waits for `qa-traceability.yaml` and `test-report.md`; software-dev unchanged (2048 compared cases, 0 differences; every declared output is covered). (3) The interim gate refuses any MissionDefinitionError (malformed, unsupported field) with its code, even under `--force`; fail-open only for the gate's own failure to run. WP03's warn-and-proceed test changed expectation (recorded in removed_tests.json). Stated consequence (finding 6): guards are keyed on step id, so any definition declaring a step named `validate`, `publish`, `audit` or `design` (or any other guarded id) gets that step's guard, e.g. `audit-report.md`, `release.md`, `gap-analysis.md`, `plan.md`. Stated limit (finding 3): keys inside `expected_*_artifacts` entries are not closed-world; FR-013's scope is the top and step levels; no change. Finding 4 (query mode wraps definition codes in QUERY_MODE_VALIDATION_FAILED) is pre-existing and left as is.
- 2026-12-21T01:00:00Z – claude::python-pedro – Review cycle 2 fix on lane-a (d45d7586eb). (1) `GUARD_COVERS` now holds exactly what each step's own guard checks (`tasks_outline` {wps.yaml}, `tasks_packages` {tasks/WP*.md}, `tasks_finalize` and composed `tasks` {tasks.md, tasks/WP*.md}; composed `tasks` follows its `legacy_step_id`), so a declared blocking output a guard does not check is reported (the reviewer's probes are tests). A new test fails each covered pattern alone against its guard; the membership-only test is retired (recorded). Software-dev comparison: vs the previous tip 2048 cases, 0 differences; vs WP07's start 320 differences, all from the coordinator-ordered rules (hyphenated on-demand ids now get the tasks guards; `implement`/`review` with no run and no definition declaring work-package steps no longer get the work-package guard). (2) Research `gathering`: on base 09c76ee62f it passed with `source-register.csv` present (the packaged manifest named that tag); at WP07's start 3f29b26ff8 and the previous tip it could never pass, because the guard checked a tag no recorded definition declares (a regression of this Mission's switch to recorded definitions, before WP07). Fixed: the guard checks only the documented-source count; the register is checked at the path the definition declares (`research/source-register.csv`), with a test that it passes once the file exists and fails without it.
