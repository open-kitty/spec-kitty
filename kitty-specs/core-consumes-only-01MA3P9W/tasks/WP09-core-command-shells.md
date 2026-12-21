---
work_package_id: WP09
title: Core command shells and step guidance from the recorded definition
dependencies:
- WP05
requirement_refs:
- FR-011
- SC-005
planning_base_branch: feat/core-consumes-only
merge_target_branch: feat/core-consumes-only
branch_strategy: Planning artifacts for this mission were generated on feat/core-consumes-only. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/core-consumes-only unless the human explicitly redirects the landing branch.
subtasks:
- T034
- T035
- T036
phase: Phase 2 - Replacement
history:
- at: '2026-12-18T05:46:43Z'
  actor: system
  action: Prompt generated via /spec-kitty.tasks
agent_profile: python-pedro
authoritative_surface: src/specify_cli/skills/
create_intent:
- tests/specify_cli/skills/test_core_shells.py
execution_mode: code_change
model: ''
owned_files:
- src/specify_cli/assets/commands/**
- src/specify_cli/skills/command_renderer.py
- src/specify_cli/skills/command_installer.py
- tests/specify_cli/skills/test_core_shells.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP09 – Core command shells and step guidance from the recorded definition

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

- Every harness gets Core-owned shells; step guidance comes from the recorded definition at runtime.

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
- Prepare the workspace only with `spec-kitty agent action implement WP09 --mission core-consumes-only-01MA3P9W --agent <name>`; never hand-pick a base branch.

**Dependencies**: WP05 (a claim gate: they must be approved or done).

## Subtasks & Detailed Guidance

### Subtask T034 – Author the shells

Purpose: FR-011. `src/specify_cli/assets/commands/<command>.md`: how to drive Core (`spec-kitty next`, `agent action implement|review`); no authored step guidance; no `charter` shell (R-6).

### Subtask T035 – Render shells for every harness

Purpose: FR-011. `skills/command_renderer.py`, `command_installer.py`: render from `assets/commands/`; the step body reaches the agent through `next`/`agent action` from the recorded definition.

### Subtask T036 – Prove it

Purpose: SC-005 (reviewer MED). `tests/specify_cli/skills/test_core_shells.py`: `init` for claude, codex, opencode installs every shell; each shell's full `spec-kitty` invocation parses against the named subcommand's Click parameters; a scan against `removed_commands.json` catches a planted reference; a scan against the Open Packs step-prompt corpus finds no copied guidance; a sentinel in a recorded step prompt reaches the agent through `next`.

## Implementation Guidance

Shells are delivery assets; keep them short.

## Pre-implement squad remediations (2026-12-18)

Sources: `analysis-report.md` and `research/post-spec-squad.md` §6. These bind; where they differ from the subtasks above, they win.

- **Restores the mission-step commands** WP03 stopped rendering; remove that entry from `declared_diffs.json` (an out-of-map edit; give the one-line rationale) once the shells install.
- **Removed-command scan** covers shells and `assets/skills/`.
- **Command tree:** re-run WP05's T022(b) check after this WP.
- **Tests to run:** `tests/specify_cli/skills/test_core_shells.py`, `tests/specify_cli/skills/`, and the test files of every module touched; install for claude, codex and opencode at least.

- **Complementary routes (Operator qualification, 2026-12-19).** Core shells say how to drive Core. They may point to Charter consultation, but must not present Core-rendered step guidance as the only route to governance, nor stop an agent consulting Charter directly or using native guidance (Native Kitty D2: no unnecessary compulsory mediation). Add a check to T036's scan: no shell text claims Core's guidance is exclusive.

- **Interim command files (WP03 review):** verify what `upgrade` does to prompt-backed command files consumers already have (kept or pruned) once WP04 unblocks `upgrade`, and make WP09's shells replace them cleanly; test with an rc9 fixture.

- **From WP03 review:** restore the startup "agent commands" refresh (`ensure_global_agent_commands` in `runtime/agent_commands.py`) with Core's shells (out-of-map edit of that file and its test `tests/specify_cli/runtime/test_startup_no_silent_agent_install.py`, rationale: the refresh installs the shells this WP owns); `test_startup_refreshes_only_installed_configured_agents` turns green here. Dotted command-skill copies of commands Core no longer renders are retired only with a recorded-hash ownership proof; otherwise kept with a warning.

- **Show-me surfaces:** `tests/specify_cli/assets/test_spk_show_me_skill.py::test_primary_surfaces_recommend_the_skill` reads `packs/built-in/missions/mission-steps/*/prompt.md` (gone since WP01); retarget it to Core's shells or retire it with them (out-of-map edit of WP03's test file; rationale: its subject is the shells this WP adds).
- **Clock:** `kernel.clock.now_epoch` is retired on main (#8365); use `now_utc().timestamp()` in new code.

## Planning refresh (2026-12-19, handover)

- **Startup refresh:** restore the startup "agent commands" owner / `ensure_runtime` refresh with Core's own shells; `test_startup_refreshes_only_installed_configured_agents` stays red until then (WP03 cycle-1 decision 1).
- **Attributed reds from WP05:** `test_twelve_agent_parity` (194), the rendered `analyze` skill check (2), and the startup tests `test_startup_no_silent_agent_install` (2), `test_readonly_home_startup` (2), `test_claude_config_dir` (1). WP09 brings these green, or, where round 12 (no user-global mission assets) removed the behaviour, retires them with that ruling cited.
- **More attributed reds from WP05:** `plugin_bundle` (8 setup errors) and `test_init_command_skills` (2): `init` must render `spec-kitty-plan` and the other step skills again through Core's shells (FR-011).
- **Attributed reds found in WP06 review (out-of-matrix, pass at base 09c76ee62f):** `test_init_vibe`, `test_init_manifest_coexistence` (2) and `test_init_pi_letta` (2) fail because command skills such as `spec-kitty-accept` are no longer rendered (WP03 narrowed rendering to `RENDERED_COMMANDS`). They go green when Core's shells render the step skills again (FR-011); confirm each in the DoD run.
- **Dotted command-skill copies** of commands Core no longer renders are kept with a warning unless the manifest or a recorded hash proves Core generated them (charter, User Customization Preservation); no retirement by name (with WP10 T039).

- **Operator answer (21 December 2026, given directly in the coordinating session): "Reword, migration knows old text".** The `status` and `consolidate` command skills drop "do not rediscover mission context from ... separate charter loads" and use the wording of the other wrappers (complementary routes, 19 December). The ownership proof for unrecorded dotted copies also accepts the earlier released text, so those copies are still retired. A shipped migration module is never edited (DIRECTIVE_044; its content hash would drift): the earlier text's proof lives where the migration already reads its expected render, or goes through the supersession mechanism; if neither works, stop and list it.

## Definition of Done

- [ ] SC-005 tests pass.

## Risks

- 17 harnesses, three formats: test claude, codex, opencode at least.

## Reviewer Guidance

Check shells carry no step guidance (corpus scan) and every invocation parses.

## Activity Log

- 2026-12-18T05:46:43Z – system – Prompt created.
- 2026-12-20T23:45:00Z – claude::python-pedro – T034–T036 implemented on lane-a (5b0133d8c9, c6b42e748d, a96d36a37c, 923bfe01f8, d383c7428f; pushed). Shells: src/specify_cli/assets/commands/{specify,plan,tasks,tasks-outline,tasks-packages,analyze,research}.md (how to drive Core: mission-type list, agent mission create, next, record-analysis; name `charter context` and native guidance as routes beside Core's step prompt; no charter shell, R-6). Rendering: shims.registry SHELL_COMMANDS/UNRENDERED_COMMANDS; RENDERED_SLASH_COMMANDS = CLI shims + shells; command skills classify like slash commands (asserted): step skills render from the shells, implement/review/accept/tasks-finalize become CLI wrappers, RENDERED_COMMANDS = all but charter. Startup refresh of installed configured agents' commands restored. Reds: twelve-agent parity (retargeted to shells, baselines regenerated), analyze skill check, test_startup_no_silent_agent_install (2, no expectation edited), init_command_skills, plugin_bundle, init_vibe/manifest_coexistence/pi_letta (expectations: RENDERED_COMMANDS) green; readonly_home/claude_config_dir already green (WP05). declared_diffs: interim_loss replaced by edited (pinned; command-file pins carry the version marker, WP10 re-pins at 4.0.0) and ended (charter). rc9 fixture: an upgraded rc9 project has only shells/shims; spec-kitty-charter skill stays for WP10 T039. HELD for the Operator: consolidate/status wrapper skills keep their earlier bytes, including "or separate charter loads", because rewording them withdraws the rc8 hyphen-name proof of unrecorded dotted copies (_FROZEN_WRAPPER_COMMANDS; the CLI slash shims were reworded, no proof depends on them).
- 2026-12-21T00:00:00Z – claude::python-pedro – Operator answer applied (lane-a 871af6d9b7, c8addb6eb8; pushed). consolidate/status wrappers reworded to the shared Purpose (no "separate charter loads"); `_FROZEN_WRAPPER_COMMANDS` and the exclusivity-scan hold list removed (the scan now covers every rendered command). Prior-text proof lives in the installer, not the migration (the rc8 hyphen-name module declares no `content_hash_sources` and calls the installer's legacy rule; module untouched): `command_installer._RELEASED_WRAPPER_PURPOSE` (text of 3.2.0rc44–4.0.0rc9) feeds `legacy_digests`, used by the unrecorded retire, the stale-hash recorded check and doctor's verify. Tests: unrecorded dotted status with released text retired, with today's text retired, edited released text kept with warning (control); fixture test now asserts today's render differs from the released bytes and the proof still knows them. declared_diffs: consolidate/status skills `edited` (pinned; base_capture --check green). Reds left by earlier WPs (green at 09c76ee62f): test_next_owned_fact (2; WP08 d54ee3beed moved the consultation into runtime_bridge._dn_governance_gate; obsolete patch target, retargeted c7876d22eb), test_wheel_bundles_templates_correctly (WP01 moved skills to specify_cli/assets; eca2a7eb24), test_command_skill_name_authority::test_scan_covers_real_source (WP03 deleted pack_skill_renderer; bea532a1ef). test_corpus_wp_snapshot_parity left red: this Mission's own kitty-specs dir is in the lane (absent at base) and its coordination surface is live (lanes_with_coord, detector True); it clears at consolidation, and a skip entry would go stale then.
