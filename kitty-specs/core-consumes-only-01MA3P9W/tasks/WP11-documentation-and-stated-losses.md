---
work_package_id: WP11
title: Documentation, release notes and stated losses
dependencies:
- WP07
- WP08
- WP10
requirement_refs:
- C-003
planning_base_branch: feat/core-consumes-only
merge_target_branch: feat/core-consumes-only
branch_strategy: Planning artifacts for this mission were generated on feat/core-consumes-only. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/core-consumes-only unless the human explicitly redirects the landing branch.
subtasks:
- T040
- T041
- T042
phase: Phase 3 - Polish
history:
- at: '2026-12-18T05:46:43Z'
  actor: system
  action: Prompt generated via /spec-kitty.tasks
agent_profile: scribe-sally
authoritative_surface: docs/
create_intent:
- docs/how-to/core-consumes-only.md
execution_mode: code_change
model: ''
owned_files:
- CLAUDE.md
- AGENTS.md
- README.md
- docs/changelog/unreleased/**
- docs/development/how-to/sync-packs.md
- docs/how-to/core-consumes-only.md
role: documentarian
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP11 – Documentation, release notes and stated losses

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile specified in the frontmatter, and behave according to its guidance before parsing the rest of this prompt.

- **Profile**: `scribe-sally`
- **Role**: `documentarian`
- **Agent/tool**: `claude`

Then load the action context yourself: `spec-kitty charter context --action implement --profile scribe-sally`. Read the referenced sources directly; this prompt points at them, it does not reproduce them.

---

## ⚠️ IMPORTANT: Review Feedback

- **Has review feedback?** Check the `review_ref` field in the event log (`spec-kitty agent tasks status`).
- Address every feedback item before your work is complete; record progress with `spec-kitty agent tasks add-history <WPID> --note "..."`.

---

## Objectives & Success Criteria

- Users and maintainers can read what ended, what replaces it, and how to supply, upgrade and clean up.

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
- Prepare the workspace only with `spec-kitty agent action implement WP11 --mission core-consumes-only-01MA3P9W --agent <name>`; never hand-pick a base branch.

**Dependencies**: WP07, WP08, WP10 (a claim gate: they must be approved or done).

## Subtasks & Detailed Guidance

### Subtask T040 – Changelog fragments

Purpose: research R-11. Removed commands (from `removed_commands.json` and `removed_commands_post_t001.json`), ended capabilities, new paths, the incumbent-governance notice and the re-authoring route (incumbent governance is no longer read; nothing refuses on it), RC9 for unfinished work.

### Subtask T041 – Core's own guidance

Purpose: CLAUDE.md, AGENTS.md, README.md, `docs/development/how-to/sync-packs.md` (retire). List the `.kittify/charter/charter.md` sections that need the maintainers' amendment in the PR; do not edit it.

### Subtask T042 – User how-to

Purpose: US1, US3, US4, US5. `docs/how-to/core-consumes-only.md`: supplying Mission Types, upgrading with in-flight Missions, and re-authoring incumbent governance. The re-authoring section distinguishes reusable material (contributed to Open Packs) from project-specific material (a project-local pack, `pack_level: project`), both established by Charter; it never advises deleting the old files (they stay as records; git keeps history), and names the adoption limitations that remain in other domains as reported by the dispatcher (no link to unpublished issues). `upgrade`'s notice (WP10 T044) points here.

## Implementation Guidance

Name the senses of 'charter' explicitly.

## Pre-implement squad remediations (2026-12-18)

Sources: `analysis-report.md` and `research/post-spec-squad.md` §6. These bind; where they differ from the subtasks above, they win.

- **Stated losses:** the retired skills listed in `declared_diffs.json` (seven in round 3, the eighth in round 9, the ninth in round 10), the interim period without mission-step commands (closed by WP09), every entry in `removed_commands.json` (except `agent profile show`, re-added by FR-020), and incumbent governance no longer being read: re-author via Open Packs (reusable) or a project-local pack, established by Charter. No refusal is documented: FR-008's refusal was retired.
- **Tests to run:** `tests/architectural/test_no_legacy_terminology.py`; check the how-to's commands against the CLI tree.
- **Requirement refs:** this WP serves the documentation of US2/US6 losses, not C-003; the frontmatter ref stays only as the constraint the docs must not contradict.

- **More stated losses (Operator rulings, round 5):** the 👤 human-in-the-loop marker in `agent tasks status` (it read the deleted profile repository's `sentinel` flag); `profiles` and `agent profile list/get` (only `agent profile show` remains, reading from the provider); `analyze`'s governance alignment when ungoverned.

- **Complementary routes (Operator qualification, 2026-12-19).** The how-to presents three complementary routes: Core's step-scoped delivery (governed Missions), direct Charter consultation (no Mission needed, Operation Open Door) and native harness guidance. None is described as the only one.

- **Round 7 stated losses:** the `retrospective.enabled` opt-out in `.kittify/config.yaml` (governance or the operator decides); the glossary pipeline and `spec-kitty glossary` (routed to Charter/Open Packs); `spec-kitty research` scaffolds only templates the recorded definition supplies (open-packs#427).

- **Round 8 and WP03 stated losses:** `spec-kitty regen`; `doctor skills` JSON no longer has `pack_skills`; design-context JSON: `charter_sha256` → `definition_digest`, `governance` → `{provider, text}`, templates keyed by artifact key; the Claude bundle ships 2 skills and no agents; prompt-backed command skills in existing projects are unmanaged until WP09's shells; the calibration FR-032 gate is retired; `dispatch` records the action as `dispatch` and works outside git (behaviour change, not loss). Also fix `init`'s next-steps text that still offers `$spec-kitty-charter`, and shipped skill text that still describes glossary or SPDD (with WP09).

- **Conditional loss:** `doctor provenance`, if WP04's census removes it (round 8).
- **Round 9 stated loss:** `spk-charter-glossary` (eighth retired skill).

- **Round 10 / WP03 review losses:** `spk-charter-spdd-reasons` (ninth skill); possible leftover dotted command-skill copies in consumer projects when ownership cannot be proven.

- **Round 11 stated loss:** `spk-practice-show-me` no longer bundles the diagramming guides; it points to the Open Packs toolguides.

## Planning refresh (2026-12-19, handover)

- **Stated losses to add:** round 11 (`spk-practice-show-me` no longer bundles the diagramming guides; it names the Open Packs toolguides); round 12 (bare `spec-kitty migrate` no longer centralises mission assets; Core keeps no user-global mission assets), and every entry of `removed_behaviours` in `removed_commands_post_t001.json`; possible dotted command-copy leftovers (WP09/WP10); the template override tier (ruling (b)): override files are kept but no longer read; the how-to gives the re-authoring route (an Open Packs contribution, or a project-local pack established through Charter).
- **Ruling (c):** state the loss of the runtime decision-input mechanism for users of custom Mission Types, the orchestrator-api contract's major bump, and that the prospective capability is being investigated in Open Packs (open-kitty/open-packs#433, filed by the dispatcher); do not describe the incumbent mechanism as the future design.
- **`test_no_dead_src_path_literals` (from WP05, red by assignment):** about 230 mentions of `src/charter`, `src/glossary` and `kernel/glossary_runner` across 44 live docs (mostly `docs/architecture`, `docs/context`). Pages that describe the deleted package move to `docs/archive` (which the gate excludes), marked as historical; the rest are repointed to Charter/Open Packs homes by name or the mention is dropped. The gate must be green at WP11's end. Never rewrite an ADR's historical reasoning (append a note instead).
- **`src/specify_cli/.contextive/governance.yml` (from WP05):** the Contextive governance glossary (Charter Compiler, Activation Chokepoint, Effective Set, ...), imported by `missions/.contextive.yml`. Prune the terms for deleted mechanisms and keep the consumed-governance vocabulary WP08 settles; delete the file only if nothing remains.
- **From WP05 T048:** regenerate `docs/api/cli-commands.md` in full from the live CLI (T048 edited only its own sections; the rest drifted with the cut). Cite the T048 breaking fragment `retire-runtime-decision-inputs.breaking.md` in the stated losses.
- **From WP04 review:** on Windows, bare `migrate` still runs the legacy state move first (document it); `docs/api` cli-commands and environment-variables still mention `doctor provenance` and the bare move: correct them. Note that `migrate backfill-mission-type` reports `needs_manual_resolution` for a legacy Mission without a recorded type.
- **Pointer wording:** Core reaches Charter through the First Contact pointer (names the activation) plus `SPEC_KITTY_CHARTER_URL` / `SPEC_KITTY_CHARTER_TOKEN_FILE` and the `charter` extra; never "the endpoint the pointer names".
- **A2/B4:** A2's documented consumer journey for connecting Core to Charter is #8334's how-to (`docs/guides/how-to/governance/connect-to-a-charter-service.md`, including the manual Charter install that B4 accepts for 4.0.0), qualified by the A2 session. T042's how-to links to it and does not duplicate it; if #8334 has not merged when WP11 runs, link by issue and flag it. Do not describe an installer or service lifecycle as part of 4.0.0. Present product aggregation as a product-level role of the repository, never as Core restoring removed responsibilities (Architect, provisioning disposition).

## Planning refresh (2026-12-20, RC9 integrity inputs and §4)

Source: Operator/Architect disposition of 20 December 2026 ("Forward Bearings — Operational and architectural dispositions", relayed verbatim by the dispatcher), §5: the five surviving RC9 integrity concern classes are investigation and qualification inputs, not additional Work Packages; consequential surviving defects and scope decisions are escalated; no RC9 patch release, new legacy governance machinery or retrospective compliance mechanism. And §4 (interview-assisted establishment): the retirement of Core's interview and synthesis implementation proceeds; preserve its intellectual capital, intended capabilities, known limitations and useful examples through existing records and source history; no successor work in this Mission.

- **Class 1 recovery guidance.** A short known-issues and recovery section in the user how-to: rc-era tools could overwrite authored governance files; how to recover earlier content from git history and `.kittify/backups/`. Proportionate: no tooling.
- **Stated losses: interview and synthesis.** One entry saying the incumbent interview/synthesis implementation is retired and where its intellectual capital lives (source history at the base revision, the existing ADRs/records, known limitations), and that the intended successor is an authoring and decision-support capability outside Core (candidate home Open Packs; Charter keeps deterministic establishment). No commitment beyond that.

- **Interim limitation from WP07 (Operator, 20 December 2026):** the research requirement-reference kinds (DR, AR, QR) stay keyed on the `research` Mission Type id, against FR-014, until Core consumes Charter's requirement system (open-kitty/spec-kitty-charter#826, active Charter work; related open-kitty/open-packs#443). State it as interim, not as deferred past 4.0.

## Stated follow-ups

- **Core's charter amendment (Operator, 21 December 2026, relayed by the dispatcher: "Amend after Saving Grace lands").** Not part of WP11. After landing, a follow-up PR amends `.kittify/charter/charter.md` to state 4.0's model (Core consumes Charter; no packs in Core; recorded definitions), in plain-convention style, accepted by the Operator at merge. Stale sections found in WP11: the preamble notes on the activation switch, `charter.offering.api` and packs (about lines 40–135); Architecture: Shared Package Boundaries / External Contract Packages (charter direction, layer chain); Doctrine Pack Tiers; Charter Resolution Hints; the `src/charter` `__all__` convention. Also `docs/development/how-to/cloud-environment-setup.md`, which still describes `make sync-packs` against Core.

## Definition of Done

- [ ] Fragments, guidance and how-to present and consistent with the tree.

## Risks

- None structural.

## Reviewer Guidance

Check every removed command named in docs is gone from user-facing text.

## Activity Log

- 2026-12-18T05:46:43Z – system – Prompt created.
- 2026-12-21T16:00:00Z – claude::python-pedro – T040–T042 implemented on lane-b (1011305aab..7d2de4bc9e; pushed). T042: how-to at docs/guides/how-to/installation/upgrade-to-4-0.md (docs/how-to/ is the retired pre-restructure home; out-of-map one-line edit: incumbent_notice.GUIDE repointed, which also cleared the red test_module_docstring_doc_refs): supplying Mission Types, wait/salvage, re-authoring (Open Packs / project-local pack, Charter establishes; files kept), three complementary routes, other-domain limitations, class-1 recovery; links #8334's Charter how-to (in lane). T040: core-consumes-only.{breaking,upgrade-notes,changed}.md; corrected two stale fragments (mission-definition-input.added: unsupplied types refuse; retire-runtime-decision-inputs.breaking: the keys are refused by the closed-world reader, not ignored, + open-packs#433). T041: AGENTS.md (=CLAUDE.md), README.md, packs/README.md, sync-packs.md retired in place. Docs pass: 27 governance pages retired in place (doc_status: deprecated + 4.0.0 banner; content kept as the record) instead of moved to docs/archive (a move needs site moves/redirect entries per published page); landscape/implementation-mapping/diagrams rewritten; remaining src/charter|glossary literals repointed or written as module names with "(removed in 4.0.0)"; frozen event-ledger page allowlisted. test_no_dead_src_path_literals green. dispatch --dry-run/--brief, override copy, ERP example, doctor provenance and retrospect synthesize gone from live docs; Contextive governance terms for removed mechanisms marked deprecated, .contextive regenerated. CLI reference regenerated in full: no diff. Tests (targeted): tests/docs + dead-path/terminology/cli-parity/builtin-doc gates 2286 passed, 2 skipped; 8 more gate/notice/contextive files 75 passed; changelog style 0 errors; spelling 0. Left for the operator: charter.md sections to amend; cloud-environment-setup.md (RC9 instrument, still runs make sync-packs on core); release-index-charter-client.internal.md still names the `charter` extra (closeout rebase); incumbent_notice.RELEASE_NOTES says decision-input keys are "no longer read" while the reader refuses them.
- 2026-12-21T16:30:00Z – claude::python-pedro – Coordinator-confirmed: (1) the how-to lives at docs/guides/how-to/installation/upgrade-to-4-0.md with the incumbent_notice.GUIDE fix; (2) pages describing the deleted machinery are retired in place (doc_status: deprecated + banner, enable-the-internal-pack precedent), not moved to docs/archive. Follow-up fix on lane-b: incumbent_notice.RELEASE_NOTES now says the decision-input keys are refused (MISSION_DEFINITION_UNSUPPORTED_FIELD) instead of "no longer read"; no test asserted the literal; tests/specify_cli/upgrade/test_incumbent_notice.py + test_in_flight.py: 25 passed; ruff clean. Open items 1 (charter.md amendments, with the Operator), 2, 3 and 5 left as they are by coordinator decision.
- 2026-12-21T18:30:00Z – claude::python-pedro – Review cycle 1 fixes on lane-b (28a25e250a; pushed). Blocking: upgrade-floor.md (no charter status/lint; languages section marked pre-4.0.0 with the re-authoring pointer); retrospective-learning-loop.md retired in place; context/README.md index lines; `make sync-packs` dropped from run-a-multi-session-orchestration.md, consumer-census.md (now the src-only census) and cloud-session-setup.md (the script no longer syncs packs); cloud-environment-setup.md left (Operator follow-up). Non-blocking: changelog adds the charter slash command/command skill, research supplied-templates-only, and core-consumes-only.internal.md for the calibration gate; 04_implementation_mapping Loop B corrected, Loop C rewritten for the provider, old C/C' marked historical; how-to guard pairs listed explicitly and MISSION_NOT_FOUND covers both cases; Pack skill wording restored (Contextive regenerated); from-charter-2x.md and charter-pack-cutover.md retired in place, mission-type-flag-deprecation.md kept active (linked from a live deprecation warning in selector_resolution.py) with charter interview removed. incumbent_notice.GUIDE is now the published URL https://open-kitty.github.io/spec-kitty/guides/how-to/installation/upgrade-to-4-0.html (site base /spec-kitty/, .html routes per site/url-baseline.txt); live once the docs site publishes this page. Tests (reviewer's set): tests/docs + dead-path/terminology/cli-parity/builtin-doc/doctrine-path/guidance-command/claudemd/readme/host-surface gates + incumbent notice/in-flight + contextive traceability: 2380 passed, 2 skipped; spelling 0, changelog style 0 errors. T040–T042 re-marked done.
