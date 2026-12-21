---
work_package_id: WP10
title: 'In-flight Missions, the upgrade notice and the consolidated migration'
dependencies:
- WP06
- WP09
requirement_refs:
- FR-006
- FR-008
- FR-009
- FR-010
- FR-011
- NFR-003
- SC-006
planning_base_branch: feat/core-consumes-only
merge_target_branch: feat/core-consumes-only
branch_strategy: Planning artifacts for this mission were generated on feat/core-consumes-only. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/core-consumes-only unless the human explicitly redirects the landing branch.
subtasks:
- T037
- T038
- T039
- T044
phase: Phase 2 - Replacement
history:
- at: '2026-12-18T05:46:43Z'
  actor: system
  action: Prompt generated via /spec-kitty.tasks
agent_profile: python-pedro
authoritative_surface: src/specify_cli/upgrade/
create_intent:
- src/specify_cli/upgrade/in_flight.py
- src/specify_cli/upgrade/incumbent_notice.py
- src/specify_cli/upgrade/migrations/m_4_0_0_remove_pack_rendered_commands.py
- tests/specify_cli/upgrade/test_consolidated_migration.py
- src/specify_cli/cli/commands/mission_type_record.py
- tests/specify_cli/upgrade/test_in_flight.py
- tests/specify_cli/upgrade/test_incumbent_notice.py
execution_mode: code_change
model: ''
owned_files:
- src/specify_cli/upgrade/in_flight.py
- src/specify_cli/upgrade/incumbent_notice.py
- src/specify_cli/upgrade/migrations/m_4_0_0_remove_pack_rendered_commands.py
- src/specify_cli/cli/commands/mission_type_record.py
- tests/specify_cli/upgrade/test_in_flight.py
- tests/specify_cli/upgrade/test_incumbent_notice.py
- tests/specify_cli/upgrade/test_consolidated_migration.py
- pyproject.toml
- uv.lock
- src/specify_cli/cli/commands/upgrade.py
- src/specify_cli/upgrade/migrations/order_manifest.txt
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP10 – In-flight Missions, the upgrade notice and the consolidated migration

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

- `upgrade` reports the incumbent governance paths that exist, informationally (T044, FR-008).
- Work in progress is never stranded silently; salvage records a late definition marked as such; the consolidated migration carries only needed effects.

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
- Prepare the workspace only with `spec-kitty agent action implement WP10 --mission core-consumes-only-01MA3P9W --agent <name>`; never hand-pick a base branch.

**Dependencies**: WP06, WP09 (a claim gate: they must be approved or done).

## Subtasks & Detailed Guidance

### Subtask T037 – In-flight detection and the upgrade stop

Purpose: FR-009, research R-09. Unfinished (landing not recorded, not every WP done/canceled) Missions with no recorded definition stop `upgrade` with `UPGRADE_IN_FLIGHT_MISSIONS` unless `--in-flight wait|salvage`. Control: a project whose only earlier Missions are finished upgrades without asking.

### Subtask T038 – `mission-type record` (salvage)

Purpose: FR-010. Records a supplied definition into an unfinished Mission with `recorded_after_creation: true`; refuses `MISSION_ALREADY_RECORDED` and `SALVAGE_STEP_NOT_IN_DEFINITION`. Test: `next` refuses before, continues after.

### Subtask T039 – Consolidated 4.0.0 migration

Purpose: FR-006, FR-011. Only if a needed effect remains: remove pack-rendered copies of removed commands (rc9 fixture with such copies is left with none). Never touches incumbent governance paths. If no effect remains, record that in the ADR amendment instead.

### Subtask T044 – Incumbent governance paths notice in `upgrade`

Purpose: FR-008 as rewritten (Operator, round 4). During `upgrade`, report which incumbent governance paths exist (the fixed list in `data-model.md`, by existence only), that they will no longer be consumed, and the re-authoring and Charter establishment route, pointing to `docs/how-to/core-consumes-only.md` (WP11), which distinguishes reusable Open Packs contributions from project-local packs. Human output and `--json` (`incumbent_governance_paths`).
- Informational only: no stop, no prompt, no confirmation, no exit-code change, no persisted acknowledgement state.
- No content inspection, no comparison with any `init` seed, no inference of applicability.
- Files byte-identical after the upgrade.
- Tests: a fixture with `.kittify/charter/charter.md` and `.kittify/charter-packs/` lists exactly those; the control without them lists nothing; a second run lists them again; every file is unchanged; the base revision (the WP05-approved tip of the Mission branch, named by SHA in the WP history) prints no such notice.

## Implementation Guidance

Register the new command and the manifest entry with one-line out-of-map edits (recorded).

## Pre-implement squad remediations (2026-12-18)

Sources: `analysis-report.md` and `research/post-spec-squad.md` §6. These bind; where they differ from the subtasks above, they win.

- **Version (Operator ruling 2026-12-18, overriding the charter's no-version-numbers rule for this Mission):** set `pyproject.toml` to `4.0.0`; the consolidated migration targets `4.0.0` (the registry treats the installed version as an upper bound, so `4.0.0rc10` would never select it). Add the order-manifest entry. The bump also covers `uv.lock` (CI runs `uv lock --check`; regenerate with `uv lock`) and `scripts/release/validate_release.py` if it checks the version (out-of-map edit with rationale if so). **Companion retired (Operator decision 2026-12-19, Core docs session's PR):** the `spec-kitty-services` extra, `packages/spec-kitty-services` and their version-lock test are being removed; do not edit them. If that PR has landed, rebase on it and touch nothing of the companion. If it is still open when WP10 runs, keep the companion in lock-step for now (bump the `services` extra pin and `packages/spec-kitty-services/pyproject.toml` to 4.0.0 so `tests/cross_cutting/packaging/test_companion_version_lock.py` stays green, and run that test), and say so in the WP history; the retirement PR then removes them.
- **`upgrade --in-flight`** edits `cli/commands/upgrade.py` (WP04's file; WP04 is done before this WP). Append `{path: "upgrade", option: "--in-flight", wp: WP10}` and `{path: "mission-type record", wp: WP10}` to `added_commands.json` (out-of-map edit of WP06's file; one-line rationale), and re-run WP05's T022(b) check.
- **Ownership proof (charter, User Customization Preservation):** T039 removes a generated command copy only when the command-skills manifest proves Core generated it; a user-authored command in the same directory is kept, with a control fixture.
- **Ordering edge case:** a project with incumbent governance paths and in-flight Missions: `upgrade` prints the T044 notice and applies the in-flight stop (FR-009); the notice itself never stops anything.
- **No provisioning:** the consolidated migration and `upgrade` provision and register no pack (Operator's installer ruling: Charter's).
- **Tests to run:** `tests/specify_cli/upgrade/test_in_flight.py`, `test_incumbent_notice.py`, `test_consolidated_migration.py`, `tests/specify_cli/upgrade/`, `tests/architectural/test_migration_order_manifest.py`, and the test files of every module touched.
- **NFR-003:** `UPGRADE_IN_FLIGHT_MISSIONS`, `SALVAGE_STEP_NOT_IN_DEFINITION`, `MISSION_ALREADY_RECORDED` live in the upgrade module and show in `--json`.

- **Clock:** `kernel.clock.now_epoch` is retired on main (#8365); use `now_utc().timestamp()` in new code.

## Planning refresh (2026-12-19, handover)

- **T039 dotted copies:** as WP09: dotted command-skill copies of commands Core no longer renders are kept with a warning unless the manifest or a recorded hash proves Core generated them; no retirement by name.
- **Agent-profile files** `.claude/agents/*.md` / `.codex/agents/*.toml` lose their gitignore entries and show as untracked after upgrade: retire them with recorded-hash proof alongside FR-011's command copies, else keep them with a warning.
- **Override tree (ruling (b), 20 December 2026):** the consolidated migration does NOT carry the stale-fork cleanup of the retired `4.0.0rc8_retire_stale_mission_template_forks`; nothing under `.kittify/overrides/` is deleted or rewritten. The upgrade notice (human and JSON, as FR-008's) lists files under `.kittify/overrides/missions/<type>/templates/` (and other override files the runtime no longer reads) as no longer consumed and points to the re-authoring route in WP11's how-to. The parked fingerprint test entry in `removed_tests.json` becomes `retired`, citing ruling (b).
- **Companion:** #8366 (companion retirement) is merged on main; the lane takes main only at the closeout rebase, so touch nothing of the companion; its version-lock test disappears at that rebase.
- **Ruling (c):** the upgrade notice names the withdrawn decision-input mechanism (`requires_inputs`/audit steps in custom runtime missions, `next --answer`, `orchestrator-api answer-decision`) and the orchestrator-api contract's major version change, for users of custom Mission Types.
- **From WP05 T048:** `src/specify_cli/__init__.py` `_JSON_VALUE_OPTIONS` still lists the retired `--answer`; remove it with the 4.0.0 version bump (an `__init__.py` change needs the bump and a changelog fragment).
- **A3:** acquire, pin or bundle no service artefact; leave the Events library use alone.
- **Round 12 (2):** the consolidated migration keeps WP04's behaviour: an edited copy of a retired skill or dropped guide is kept and reported as a warning, exit 0.

## Planning refresh (2026-12-20, RC9 integrity inputs)

Source: Operator/Architect disposition of 20 December 2026 ("Forward Bearings — Operational and architectural dispositions", relayed verbatim by the dispatcher), §5: the five surviving RC9 integrity concern classes are investigation and qualification inputs, not additional Work Packages; consequential surviving defects and scope decisions are escalated; no RC9 patch release, new legacy governance machinery or retrospective compliance mechanism.

- **Class 1, historical overwritten governance material.** The FR-008 notice (human and JSON) gains one fixed caveat line: rc-era tools could overwrite these files; check git history (and `.kittify/backups/`) to recover earlier content. Static text only: no content inspection, comparison or persisted state (round-4 ruling stands). WP11 writes the recovery guidance it points to.
- **Class 2, historical `.kittify/doctrine` path.** It is not in the notice's incumbent-paths list (data-model.md); only the retired rc6 cutover migration referenced it. Qualify the 3.2.7–rc5 → 4.0.0 upgrade journey with a fixture holding `.kittify/doctrine/**`: if the path exists there and is no longer consumed, add it to the notice list (files byte-identical after); if it cannot occur on a supported upgrade, record that in the ADR amendment. Fix the notice's accuracy either way.
- **Class 3, orphaned projected skills, profiles and SPDD skills.** Establish ownership per surface (command copies, agent-profile files, pack/SPDD skills under the skills manifest). **Operator answer (20 December 2026, given directly in the coordinating session): "Remove proven, keep rest".** Remove only copies the projection manifest proves were generated and whose recorded hash is unchanged; list every other copy in the notice, untouched. A surface with no ownership record is reported, never deleted.
- **Class 4, configuration fingerprint recheck window (#4893).** Investigate whether the integrity guarantee survives: show that the consolidated migration and upgrade do not write `.kittify/config.yaml` inside the recheck window, or that the window is unreachable after the retirement. If the guarantee belonged to retired machinery, record it as retired with its reason (removed_tests.json / ADR amendment); a surviving defect is escalated.

- **Found in the WP09 review (21 December 2026):** on a real rc9 project, `upgrade` removes the `.gitignore` entries for `.claude/agents/*.md` and `.codex/agents/*.toml` while the agent-profile files rc9 generated stay on disk, so they show as untracked. Under the Operator's "Remove proven, keep rest", the consolidated migration removes the profile copies the projection manifest proves generated and unchanged, and lists the rest in the notice; make sure the `.gitignore` entries are removed only together with (or after) the proven copies, so no generated file is left showing as untracked, and test it from the rc9 fixture.
- **Version bump:** the declared install-diff pins for command files carry the CLI version marker; the 4.0.0 bump re-pins them (`tests/specify_cli/assets/golden/declared_diffs.json`).
- **WP09 review LOWs for the closeout remediation:** `command_installer.py:483` comment (consolidate starts at rc5, merge before it); `_CLI_WRAPPER_DESCRIPTIONS`/`_CLI_WRAPPER_COMMANDS` duplicate `shims/generator.py` strings (one authority preferred).

## Definition of Done

- [ ] FR-009, FR-010, FR-006 (consolidated) tests pass with controls.
- [ ] `pyproject.toml` at 4.0.0 and the migration selected on an rc9 fixture.
- [ ] User-authored command kept beside removed generated copies.
- [ ] T044 notice lists exactly the existing paths in human and `--json` output, files unchanged, no stop and no stored state.
- [ ] `pyproject.toml` and `uv.lock` agree with 4.0.0; no companion edits.

## Risks

- The rc9 orphan fixture must contain generated copies of removed commands.

## Reviewer Guidance

Check finished Missions never stop an upgrade.

## Activity Log

- 2026-12-18T05:46:43Z – system – Prompt created.
- 2026-12-21T08:30:00Z – claude::python-pedro – Implemented on lane-a (45a1234c88, 9a5b932ba7, 56b1c04102, 29e69647b8, a41109bf31, 2e4b914ecb; pushed). Version 4.0.0 (pyproject + uv.lock; companion untouched, its version-lock test goes at the closeout rebase); `--answer` dropped from `_JSON_VALUE_OPTIONS`; 29 declared install-diff pins re-pinned (version string only, checked). T039: `4.0.0_remove_pack_rendered_commands` (clone-local, idempotent, order manifest) removes the charter command skill and projected agent-profile copies only when the manifest records them with unchanged bytes; edited/unrecorded copies kept and reported; `ignore_entries` lists recorded profile copies again (fixes the WP09 untracked-profile finding); never writes governance paths, overrides or config.yaml. T037: `upgrade` from <4.0.0 to >=4.0.0 stops with UPGRADE_IN_FLIGHT_MISSIONS (exit 1, nothing changed) until `--in-flight wait` (exit 0) or `salvage`. T038: `mission-type record <mission> <path>` (recorded_after_creation; MISSION_ALREADY_RECORDED, SALVAGE_STEP_NOT_IN_DEFINITION, id mismatch). T044: existence-only notice (human + --json) incl. `.kittify/doctrine/` (class 2), override files except workflows/, kept copies, class-1 caveat, ruling (c) note on crossing runs. Parked fork-fingerprint entry retired (ruling (b)). Expectation edits forced by FR-009: six tests/upgrade files and LanesProject.upgrade pass `--in-flight salvage`. Real releases: 3.2.7 (stop/wait/salvage, governance+override byte-identical), rc5, rc9 (codex charter skill removed, edited profile kept and ignored). OPEN for coordinator: salvage of a coordination-topology legacy Mission records into PRIMARY but the step prompt reads the definition from the coordination worktree, so `next` stays blocked there (single-branch/lanes fine). Targeted tests only (Operator 21 Dec): 549 passed. Not moved to for_review.
- 2026-12-21T09:30:00Z – claude::python-pedro – Coordinator decisions applied (lane c69a10c94e, 008f19500a; pushed). (1) Salvage of coordination-topology Missions fixed: `runtime_bridge_io.recorded_definition` reads the definition home (`_definition_home`, PRIMARY), and the step prompt (`prompt_builder._build_template_prompt`) and action mapping (`decision._state_to_action`) use it instead of `frozen_definition(feature_dir)` (the status surface); no second copy is written. New test: a coordination-topology Mission salvaged with `mission-type record` then gets a step from `next` (red on 2e4b914ecb); the single-branch salvage test is the control. Two unit tests that recorded the definition in a bare tmp dir now record it under kitty-specs/<slug>/ (test_decision_dispatch.py, test_tmp_prompt_namespace.py). (2) Frozen template trees retired: deleted src/specify_cli/missions/{documentation,research,plan}/templates/ (19 files + .gitkeep). Guarantee: fixed bytes so the 4.0.0rc8 stale-fork cleanup could fingerprint project copies. Consumers: only that cleanup (retired, ruling (b)); the 0.9.2/0.12.0 migrations that copied them are gone below the floor; nothing in src reads them. Consequence: the wheel no longer carries them (built 4.0.0 wheel: none); init output unchanged (declared install diffs compare OK, no re-pin). Retired tests recorded in removed_tests.json: two in test_frozen_migration_template_sources.py, one in test_packaging_safety.py. (3) Home-directory writes from released 3.2.7/rc5 inits went to this session's ephemeral container home; ~/.claude and ~/.agents were restored to rc9 content, the other agent roots are left as they are. Targeted tests: runtime/prompt modules (56 files) + test_in_flight + frozen module + packaging safety + 5 gates: 1524 passed, 1 skipped, 1 failed (test_coord_read_residuals_closeout::test_fr007_arm_live_identity_scan_is_clean, red at b4ea919503 too, mission_setup_plan.py not in this diff); packaging safety 25 passed. Not moved to for_review.
- 2026-12-21T10:45:00Z – claude::python-pedro – Review cycle 1 fixes on lane-a (92e9dd828f; pushed). HIGH: the in-flight stop also finds Missions that live only on their own Mission branch (refs/heads/kitty/mission-*, lane branches excluded), whether or not a worktree holds it; meta.json, mission-type/ and the status log (status read door, MISSION_BRANCH_REF surface) are read from the branch tip without a checkout; an unreadable branch counts as in flight. Real rc9 evidence (isolated HOME): a default Mission on kitty/mission-demo-salvage-01MABS26, upgrade run from main now exits 1 with UPGRADE_IN_FLIGHT_MISSIONS naming it (was exit 0, []). `mission-type record` from main refuses MISSION_NOT_FOUND naming `git switch <branch>`; recording onto a branch without a checkout would need a commit made without a checkout, so it stays a refusal with guidance. MEDIUM: profile candidates only at <agent root>/agents/<name><suffix> of a configured agent (frozen table of the earlier projection locations: .claude .md, .github .agent.md, .codex .toml, .augment .md); other recorded paths kept and warned; only profile locations get .gitignore lines. MEDIUM: the charter skill's record stays in the tracked command-skills manifest; command_installer.verify reads a recorded command Core no longer renders as neither gap nor drift (doctor skills ok on a real rc9 upgrade). Two-clone test: second clone's unchanged copy removed, edited one kept. LOWs: recorded_after_creation is a bool; recorded_definition docstring names the _declares_wp_iteration fallback; removed_tests.json reasons corrected (the wheel did ship the trees). Item 5: red test_fr007_arm_live_identity_scan_is_clean was a WP02 regression (2d1fa01501: get_mission_type(plan_file.parent) in mission_setup_plan.py::_commit_plan_if_substantive); fixed by threading the mission type the caller reads from the PRIMARY planning dir; green. Negative controls: branch scan off -> 3 new tests red; location filter off -> location test red; record dropped -> 2 tests red; verify tolerance off -> two-clone test red (doctor gap). Targeted tests only: 1008 passed (one collection error from mistakenly passing the non-test fixture script tests/fixtures/setup_plan_pre_mission_replay.py). Not moved to for_review.
