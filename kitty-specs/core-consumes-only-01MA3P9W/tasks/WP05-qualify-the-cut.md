---
work_package_id: WP05
title: 'Cut 5: gates, CI and qualification of the cut tree'
dependencies:
- WP04
requirement_refs:
- FR-001
- FR-002
- NFR-001
- NFR-004
- SC-001
planning_base_branch: feat/core-consumes-only
merge_target_branch: feat/core-consumes-only
branch_strategy: Planning artifacts for this mission were generated on feat/core-consumes-only. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/core-consumes-only unless the human explicitly redirects the landing branch.
subtasks:
- T020
- T021
- T022
- T023
- T048
phase: Phase 1 - The cut
scope: codebase-wide
history:
- at: '2026-12-18T05:46:43Z'
  actor: system
  action: Prompt generated via /spec-kitty.tasks
agent_profile: implementer-ivan
authoritative_surface: tests/architectural/
create_intent:
- tests/architectural/test_governance_package_absent.py
execution_mode: code_change
model: ''
owned_files:
- tests/architectural/**
- tests/conftest.py
- tests/_support/**
- tests/cross_cutting/packaging/test_packaging_safety.py
- .github/**
- scripts/**
- src/specify_cli/.contextive/**
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP05 – Cut 5: gates, CI and qualification of the cut tree

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile specified in the frontmatter, and behave according to its guidance before parsing the rest of this prompt.

- **Profile**: `implementer-ivan`
- **Role**: `implementer`
- **Agent/tool**: `claude`

Then load the action context yourself: `spec-kitty charter context --action implement --profile implementer-ivan`. Read the referenced sources directly; this prompt points at them, it does not reproduce them.

---

## ⚠️ IMPORTANT: Review Feedback

- **Has review feedback?** Check the `review_ref` field in the event log (`spec-kitty agent tasks status`).
- Address every feedback item before your work is complete; record progress with `spec-kitty agent tasks add-history <WPID> --note "..."`.

---

## Objectives & Success Criteria

- The cut tree is qualified: gates describe the new module set, CI runs, the wheel builds and installs, no capability of the deleted package survives, the journeys pass after the deletion.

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
- Prepare the workspace only with `spec-kitty agent action implement WP05 --mission core-consumes-only-01MA3P9W --agent <name>`; never hand-pick a base branch.

**Dependencies**: WP04 (a claim gate: they must be approved or done).

## Subtasks & Detailed Guidance

### Subtask T020 – Rewrite the architectural gates

Purpose: plan Charter Check. `tests/architectural/test_layer_rules.py` and `conftest.py` (`landscape`: `kernel <- {runtime, mission_runtime} <- specify_cli`, `glossary` having been retired by WP03), `test_pyproject_shape.py`, `tests/cross_cutting/packaging/test_packaging_safety.py` (no packs ship); the ~30 charter-specific gates in `tests/architectural/` are rewritten if they still guard something, else retired with a reason; `tests/conftest.py` and `tests/_support/**` lose charter plugins, seams and the pin guard.

### Subtask T021 – CI and scripts

Purpose: the pipeline runs. `.github/ci-module-registry.yml` (charter rows and gates), `.github/workflows/ci-router.yml`, `ci-nightly.yml`, `packs.yml` (reduce, not retire: coordinator correction 2026-12-20, agreed by the dispatcher; its corpus-suite and plugin-validate lanes are not pack work, so only the pack jobs go; the name is a misnomer, a follow-up, not renamed here), `release.yml`, `.github/ci-shard-timings.json`, `ci-foreign-coverage-baseline.json`, `scripts/ci/packaging_scope.py`, `scripts/ci/consumer_census.py`, `scripts/dev/cloud-session-setup.sh`, `scripts/doctrine/inline_reference_inventory.py`, `src/specify_cli/.contextive/governance.yml`.

### Subtask T022 – Capability evidence

Purpose: FR-001, NFR-001, SC-001 (reviewer HIGH 1–3). `tests/architectural/test_governance_package_absent.py`:
(a) a name-based tripwire: no module in the built wheel defines the entry points in `deletion_set.json` (stated as a tripwire, not as proof);
(b) the CLI tree equals `cli_tree_base.json` minus (`removed_commands.json` ∪ `removed_commands_post_t001.json`) plus `added_commands.json` exactly — an undeclared loss fails;
(c) capability evidence: a project holding every incumbent governance path of the fixed list (data-model.md) plus other incumbent material (generated `.kittify/charter/governance.yaml`, `directives.yaml`, `references.yaml`, a `packs/` directory), each carrying a sentinel, gives the same full `next`, `charter context` and `agent action implement` output as a project without it, and the sentinel never appears (FR-001's third check, SC-004, US4 scenario 2); control: on the base revision (the Mission's start revision, recorded as `base_sha` by WP01 T001) the sentinel appears.
(a) and (b) fail on the base revision.

### Subtask T023 – Qualify after the deletion

Purpose: reviewer HIGH 6. On the cut tree: build the wheel, install it into a fresh venv, run every command's `--help`; assert no `charter/` and no `packs/built-in/` in the wheel and no build hook in `pyproject.toml`; `init` for claude/codex/opencode from the installed wheel matches the golden hashes from WP01 except the declared differences (no `activation.yaml`, removed commands); run `make test-fast`, `tests/integration/test_recorded_mission_definition_journey.py`, `tests/next/test_recorded_definition_only.py`, the WP04 upgrade fixtures and the architectural gates; record counts.

## Implementation Guidance

Rewrite gates that still guard something; retire those whose only subject is gone, with reasons. Do not disable a gate to get green.

## Pre-implement squad remediations (2026-12-18)

Sources: `analysis-report.md` and `research/post-spec-squad.md` §6. These bind; where they differ from the subtasks above, they win.

- **Command-tree rule (T022b):** `tree == base − (removed ∪ post-T001) + added`, reading `removed_commands.json` (never regenerated), `removed_commands_post_t001.json` (Operator-ruled later removals) and `added_commands.json` (phase 2 appends).
- **Capability evidence scope (T022):** state which part of NFR-001 each check covers; extend (c) to `charter context` and `agent action implement` output; (a) is a name tripwire and is not counted as FR-001 evidence. Report the residual (a capability reintroduced under a new name that touches no prompt) in the PR.
- **Skills scan:** the removed-command scan covers `src/specify_cli/assets/skills/` as well as shells.
- **Catch-all census (T020):** every remaining importer of the deletion set (about 166 test files were unassigned) is repaired or retired with a `removed_tests.json` entry of kind `retired`.
- **`pyproject.toml`:** WP01 owns it, but WP05 may adjust `requests`/`charset-normalizer` justification and `test_pyproject_shape.py` (phase 1 is codebase-wide).
- **`init` seeding** of the migration ledger works (WP04 repaired the registry).
- **NFR-004:** grep the added lines for `noqa` / `type: ignore`; `ruff check --select C901` over touched files.
- **Diff coverage:** run diff-cover locally against the merge-base with `main` using the module tests' coverage; list uncovered changed lines and changed files with no measurement; cover with behaviour tests or escalate. No coverage-only tests.
- **Fresh clone:** run T023 from a fresh clone of the lane branch, not the lane checkout.
- **Review gate:** the pre-review gate only warns (`fail_on_pre_review_regression` unset); reviewers of WP01–WP04 saw no test evidence by design.
- **Tests to run:** `tests/architectural/test_layer_rules.py`, `test_pyproject_shape.py`, `tests/cross_cutting/packaging/test_packaging_safety.py`, the governance-absent gate, `make test-fast`; never `tests/architectural/` as a whole.

- **Post-T001 removals.** The tree check is `tree == base − (removed_commands.json ∪ removed_commands_post_t001.json) + added_commands.json`; the post-T001 file holds Operator-ruled removals made after the pin (the glossary group, WP03), each with its ruling.

- **Round 8 (Operator):** keep `spec-kitty workflow` in the tree (it is in `cli_tree_base.json` and in neither removed list, so the tree rule already passes); if `test_no_dead_modules` or the T020 census flags its backend, allowlist it there with the ruling (kept pending the Mission Type revision). `kernel.hasher` lost its only src caller: if nothing in `src/` uses it after WP04, move it to `tests/_support/` (it is a test helper now) rather than allowlisting a dead kernel module; otherwise keep it.

- **Historical skill renders (WP03 review):** `scripts/skills/build_historical_skill_digests.py`'s `SOURCE_ROOTS` lacks `src/specify_cli/assets/skills` since WP01's move, so `--check` cannot see drift in the moved skills; fix its roots (and its refusal in a shallow clone if it blocks CI), and decide with evidence whether the store should record committed or released renders; bring that choice to the coordinator if it changes what consumers' upgrades accept.

- **Qualification blind spot (WP03 review).** T023's comparison covers every test file, including files that only collect now because earlier WPs made the app build; a red in a newly collecting file is not excused by the base failing to collect it (add this to T023's DoD line). The T020 census also covers the tests whose fixtures import `specify_cli.charter_runtime` (removed by WP02); report them in the same units as the rest of the census.

- **Stale dead paths:** `tests/architectural/test_no_dead_doctrine_paths.py` (~l.243–253, show-me guide paths under `src/charter/offering/...`) is rewritten or retired with the gate rewrite. Non-skill templates moved by WP01 still name `src/charter/offering/...` (`assets/templates/README.md`, `agent-file-template.md`, `checklist-template.md`, `occurrence-map-template.yaml`, the bounded-context canvas, the occurrence-map schema) and two skill texts name `packs/built-in/...` (`assets/skills/README.md` Related note, `adversarial-squad/SKILL.md`): correct them to `src/specify_cli/assets/...` or name the Open Packs artefact.
- **Clock:** `kernel.clock.now_epoch` is retired on main (#8365); use `now_utc().timestamp()` in new code.

## Planning refresh (2026-12-19, handover)

- **WP04 review findings (cycle 1, handed here):** `tests/architectural/test_mutation_ownership_routing.py` has stale `_ROUTED_MODULES` paths; `tests/architectural/test_skill_catalog_seam.py` expects the deleted `_charter_pack_cutover_skills.py`; `tests/runtime/test_frozen_migration_template_sources.py` imports `KNOWN_FORK_SHA256` from the retired forks migration (its disposition follows the Operator's ruling on the override tier, question (b) in spec Decisions; if still unruled when reached, escalate rather than decide). LOW: the ledger ADR amendment's census table says "fails to import" for 4 modules that imported at the base; the actual reason is that they read the retired pack. Correct it.
- `tests/architectural/test_no_dead_doctrine_paths.py` (~l.243–253) still lists show-me guide paths under `src/charter/offering/...`: rewrite or retire it with the gate rewrite (round 11).
- `_charter_pack_cutover_skills.py` is deleted on the lane (WP04 `937a51ab`, census: "served only retired migrations"): remove its pins in the seam and routing tests; the guide digests stay in `skills/data/historical_skill_renders.json` and the golden install hashes. Never edit a shipped migration.
- **Routing test, wider than stated:** four of nine `_ROUTED_MODULES` pins are retired (rc6 cutover, `_charter_pack_cutover_skills`, forks, sweep-overrides), and the deleted `charter_packs/sources/git_source.py` is in `_module_set()` and parsed by `_git_source_removal_targets`; re-scope that section and its guard test.
- **Gate C of `test_no_dead_doctrine_paths.py`:** its whole scan root `src/charter/offering/` is deleted (l.246–253, 263–265, 421–422; `_OFFERING_ROOT`/`_PACKS_ROOT`); re-scope Gate C to `src/specify_cli/assets/` or retire it, keeping a non-vacuous control.
- **Frozen-fork test, split (planning, not a ruling on (b)):** WP05 keeps the frozen-tree / runtime-never-serves half of `tests/runtime/test_frozen_migration_template_sources.py` and removes its import of the retired migration; the fingerprint half (`KNOWN_FORK_SHA256`, `_fingerprint`) is retired under ruling (b) (WP10 records it), and the 19 frozen template files' reason goes to WP10.
- **ADR census wording:** the analysis could not name the 4 modules first-hand; re-run the census at WP04's parent (`937a51ab^`) to identify the modules that imported but read the retired pack, then correct the table.
- **Census scale:** 123 test files import a deleted module at the lane tip (40 through `charter_runtime`); nine more name retired migrations or helpers, five of them architectural gates. The files above are a subset.
- **A3 and `release.yml` (T021):** leave its service-pin verification unchanged.
- `removed_commands_post_t001.json` now has a top-level `removed_behaviours` key (round 12); the tree check subtracts only `commands`.
- Fixtures importing the deleted `specify_cli.charter_runtime` are this WP's catch-all census (WP03 coordinator decision).

### Subtask T048 – Retire the runtime decision-input mechanism (ruling (c), 20 December 2026)

Purpose: ruling (c) in spec Decisions. Retire, as one coherent removal: `requires_inputs` steps and audit steps in the run template, schema, planner and engine (including the `audit:` significance and RACI evaluation and its `SignificanceEvaluated` emission); `decision_required` answers and their bridge/mapping code; `spec-kitty next --answer`; `orchestrator-api answer-decision` (`decision_verbs.py` and its registration); the completion manifest, `.contextive` and skill text that describe them (`spk-run-next`, the orchestrator-api operator skill references). Retire the 21 dedicated tests and any other test whose only subject is this mechanism, each in `removed_tests.json` citing ruling (c); record the command and option removals in `removed_commands_post_t001.json`. Bump `orchestrator_api/envelope.py::CONTRACT_VERSION` by a major version and update the contract reference text. **Keep** what stands on its own: review independence, approval stamps, actor attribution on status events and Op records, evidence checks, and any `decision_required`-shaped result used by a path other than declared inputs. Where it is unclear whether something is a decision-input audit step or an independent guarantee, do not delete it: list it for the coordinator. Add no replacement (G).

## Definition of Done

- [ ] T022 (a)–(c) pass, and (a)/(b) and (c)'s control fail on the base revision.
- [ ] T023 run recorded with counts; CI workflows reference no deleted path.
- [ ] Command-tree rule uses removed and added lists; skills scan included.
- [ ] NFR-004 check and local diff-cover run recorded in the WP history.
- [ ] T048: the decision-input mechanism is gone from src, commands, skills and tests; contract version bumped; independent guarantees verified still in force (name the tests that show it); ambiguities listed.
- [ ] Planning-refresh items handled: routing, seam, Gate C, frozen-tree half, ADR census wording; `tests/runtime/` added to the tests run.

## Risks

- CI changes can only be fully verified on a pushed branch: run what can be run locally and list the rest.

## Reviewer Guidance

Check (b) uses the pinned removal list, not a computed one; check (c) compares full prompts with sentinels.

## Activity Log

- 2026-12-18T05:46:43Z – system – Prompt created.
- 2026-12-20T10:10:00Z – python-pedro – Absorption ledger (scripts/ci/absorption_ledger.py, gate tests/architectural/test_scenario_contract.py, lane b91993de48): new row kind `subject_retired` (empty `replaced_by`; `retired_by` names an FR or an Operator ruling; `removed_record` points at the tests/architectural/data/removed_tests.json record for the retired file or its `last_carried_by`; codes SUBJECT_RETIRED_UNREFERENCED, REMOVED_RECORD_DANGLING, REMOVED_RECORD_DISAGREES; other rules and the frozen baseline unchanged). 31 rows: 21 unledgered removals -> 21 subject_retired (FR-001: 14, FR-003: 6, Operator ruling round 7: 1); 10 rows whose carrier the cut deleted -> 2 re-pointed to surviving tests, 8 subject_retired (FR-001: 6, FR-003: 2). Totals by kind: subject_retired 29, re-pointed 2. Open: charter.feature scenarios still drive removed charter commands (status/lint/synthesize) and are named as carriers by 10 older rows.
- 2026-12-20T13:45:00Z – python-pedro – Test-suite triage (lane 08f187fe33..059b20c339): 102 in-matrix reds -> 27 retired (class 1, recorded in removed_tests.json: charter CLI 12 FR-001, init global-runtime 6 FR-003/ADR-0007 I-2, local mission.yaml lookup 4 FR-003, decision-log fail-open 1 runtime decision-input ruling, selected-bundle charter transitions 4 FR-001), 73 setup fixes (class 2: supply/record definitions, RENDERED_COMMANDS, removed patches), 0 regressions (class 3); 2 left red in test_startup_no_silent_agent_install.py, owned by WP09 (startup command refresh returns there). charter.feature retired; its 10 absorption-ledger rows are subject_retired (FR-001). Contracts/ definition gap filed upstream as open-kitty/open-packs#436 (`pinned_with_outputs` names it). Coverage: CI measures every top-level package per slice (module-tests.yml; registry cov_targets are an ownership record pinned byte-identical to the scrub), so no registry change; in-matrix diff-cover at CI breadth vs 09c76ee62f = 94% (971 lines, 56 missing; before this WP05 work the narrow-target measurement read 88%). One behavioural test added (create refuses an unsupplied Mission Type with MISSION_DEFINITION_NOT_FOUND).
- 2026-12-20T15:10:00Z – python-pedro – Review cycle 1 fixes (lane 059b20c339..fcb45cf350, coord 0263fcbb3c). HIGH-1: retired tests/scenarios/charter/ (3 features, 10 scenarios, 9 gating) and tests/scenarios/charter-activation/ (5 @wip features, 22 scenarios) under FR-001: whole-file removed_tests.json records (also tests/ci/test_charter_activation_proposal.py, which only guarded the activation proposal), PROMISES/BINDINGS/RESEARCH ledgers deleted with the suites (no absorption-ledger row named them), CharterSteps.java and the 3 charter Arrange steps removed (no other feature uses them), README step table/layout rows and shard timings dropped (5406b7e5e2). No scenario tested a guarantee Core keeps (every promise is a Charter-offering one; Mission-Type supply is FR-004's). JVM compile not checked: gradle 8 here cannot read Java 25 build scripts and no dependency cache is present (offline). MEDIUM-2: 3 files formatted (1698421f33); `ruff format --check .` clean (3605 files). LOW-1: edited declarations pin expected_sha256 per file; further edit flagged (fcb45cf350). LOW-2 T023 from a fresh clone of origin at fcb45cf350: wheel has 0 charter/ or packs/built-in/ entries, no build hook, 229 command paths all `--help` rc 0; init claude rc0 golden 452 / installed 117 / identical 74 / undeclared 0 / stale 0 / added 1; codex 451/112/69/0/0/1; opencode 426/116/73/0/0/1; 0 declaration problems. LOW-3: 8 manual_review exceptions in occurrence_map.yaml; rc9 check_review_diff_compliance passes over d4fc3a86..HEAD and 09c76ee62f..HEAD, fails on the same 8 files with the old map. LOW-5: retired_by must be FR-\d{3} or `Operator ruling` + one of (a)/(b)/(c)/round 3..12, negative controls (7f155b4963). Item 7: legacy state.json with RACI `decisions` loads and is not untouched, control untouched (24e6cf1989). Also dropped 3 stale integration_next timing keys (0331845912). Tests: make test-fast 3052 passed, 2 failed (test_startup_no_silent_agent_install x2, attributed to WP09), 7 skipped; gates 277 passed, 1 failed: test_governance_package_absent::test_incumbent_governance_material_changes_nothing_an_agent_sees ("Analysis report is stale: charter"; red at 059b20c339 too; analysis_report.py charter staleness input is WP08's T046 item); tests/ci 3378 passed before the timing fix.
