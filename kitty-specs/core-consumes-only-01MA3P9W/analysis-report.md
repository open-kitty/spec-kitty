---
schema_version: 1
artifact_type: spec-kitty.analysis-report
command: /spec-kitty.analyze
mission_slug: core-consumes-only-01MA3P9W
mission_id: 01MA3P9WBX76V126GXP3PZ0XTM
generated_at: '2026-12-19T23:25:09.926724+00:00'
analyzer_agent: claude::planner-priti
input_artifacts:
  spec.md:
    path: .worktrees/core-consumes-only-01MA3P9W-coord/kitty-specs/core-consumes-only-01MA3P9W/spec.md
    sha256: cfda24e2a14314195d31a2ed8912ff2e3e519444a4870071ccde50ea44c5ed1d
  plan.md:
    path: .worktrees/core-consumes-only-01MA3P9W-coord/kitty-specs/core-consumes-only-01MA3P9W/plan.md
    sha256: 468d5be0735d51cc18e46a16a768f8040e900599ec68f366ddf2b9c1a6cd91e7
  tasks.md:
    path: .worktrees/core-consumes-only-01MA3P9W-coord/kitty-specs/core-consumes-only-01MA3P9W/tasks.md
    sha256: 9d39ebd93c4028983b99514a21063adf21408b7f36778e29a87dca91baf271de
  charter:
    path: .kittify/charter/charter.yaml
    sha256: d58f748015232674f41d64801e4e0f05f4b91771ac76b50a608eab48d6a42996
verdict: unknown
issue_counts:
  medium:
  low:
  high:
  critical:
  info:
findings: []
---

## Specification Analysis Report (v17, recorded gate)

Analysis v16 (incremental over v15, with a WP05 readiness check verified first-hand on the lane at `d4fc3a86`; verdict ready: 0 critical, 0 high, 2 medium, 9 low, 4 info), plus the coordinator's follow-up commit that resolves or routes every finding.

| v16 ID | Severity then | Resolution |
|---|---|---|
| V1 | medium | FR-020 and WP08's T045/T047 DoD lines are marked "held pending (a)"; the G mapping says they are held until the Operator answers |
| W8 | medium | The frozen-fork test is split as a planning matter: WP05 keeps the frozen-tree half and drops the retired import; the fingerprint half and the frozen templates' reason are parked for WP10 pending (b). Question (b) is re-raised with the Operator |
| V2 | low | The G mapping states the criterion: each item re-adds a command or option the cut removed |
| V3 | low | C-001 is qualified: it covers this Mission's acceptance; A2 gates the release |
| V4 | low | Glossary "Provider" and "Ungoverned project" now use the pointer and activation wording |
| W5 | low | WP05 bullet reworded: the helper is deleted; remove its pins; the digests stay in the historical renders and golden hashes |
| W6 | low | WP05 routing bullet widened to the `git_source` section and its guard test |
| W7 | low | WP05: Gate C re-scoped to `src/specify_cli/assets/` or retired, with a non-vacuous control |
| W9 | low | WP05: re-run the census at `937a51ab^` to name the modules, then correct the table |
| W10 | low | WP07 gains a Planning refresh note for (b) |
| W11 | low | WP05 DoD gains a refresh line; `tests/runtime/` added to its tests run |
| W12 | info | Spec clock line carries "keep both import changes" in the conftest hunk |
| W13 | info | Told to the dispatcher for #8363 (A2 refines "Wait for Charter") |
| W14 | info | WP05 records the census scale |
| W15 | info | WP05: `release.yml` service-pin verification is left unchanged (A3) |

## Next Actions

WP05 may be claimed. WP08 must not be claimed until the Operator answers (a). WP10's override-tree work waits for (b).

## Appendix: analysis v16 body

## Specification Analysis Report (v16, incremental over v15)

**Verdict: ready for the WP05 claim.** 0 critical, 0 high, 2 medium, 9 low, 4 info. Neither medium finding blocks the claim. V1 concerns WP08. W8 gives WP05 an escalation path that already exists, but asking question (b) now would stop WP05 stalling on it.

**Scope.** This pass covers the one planning commit after v15's record-analysis commit `a3dca0dd6d`: `a8f64c6a05` ("Fold the pending planning notes into the spec and WP prompts"), read in full. Status, inner-state annotation and issue-matrix commits are bookkeeping and are left out. WP04 is approved, so WP05's dependency is met (`agent tasks status`). WP05's prompt was read in full, including the new "Planning refresh" section. Every claim about code was checked first-hand on the lane branch `kitty/mission-core-consumes-only-01MA3P9W-lane-a` at `d4fc3a86`, using `git show` and `git grep` only. Operator and Architect rulings are not counted as findings. Open questions (a) and (b) are left to the Operator.

**What checks out.** Round 12, the two Architect dispositions, and the A1, A3 and B4 mapping are consistent with FR-006/FR-019 (round 12 is recorded in `removed_behaviours`), C-007 (provisioning is not Core's) and the "Wait for Charter" ruling. A2 is marked as refining that ruling. The pointer wording is corrected in spec Key Entities, WP08 and WP11. No "endpoint the pointer names" phrasing remains in the mission artefacts, and `data-model.md` is consistent. Every pending note is routed except those listed under W10 to W12.

**First-hand check of the WP05 claims (lane tip `d4fc3a86`).**
- `tests/architectural/test_mutation_ownership_routing.py`: **true, and understated.** Four of the nine pinned `_ROUTED_MODULES` paths are gone: `m_4_0_0rc6_charter_pack_cutover`, `_charter_pack_cutover_skills`, `m_4_0_0rc8_retire_stale_mission_template_forks` and `m_4_0_0rc8_repair_historical_sweep_overrides`, all retired by WP04 `937a51ab2b`. So is `_GIT_SOURCE_PY` (`charter_packs/sources/git_source.py`), which sits in `_module_set()` and is parsed directly by `_git_source_removal_targets` (l.119, 132, 478–486). See W6.
- `tests/architectural/test_skill_catalog_seam.py`: **true.** `_BUILTIN_ONLY_ALLOWED` (l.51–57) names `src/specify_cli/upgrade/migrations/_charter_pack_cutover_skills.py`, and the test asserts set *equality* with the live referencing set, so it fails now that the file is gone.
- `tests/runtime/test_frozen_migration_template_sources.py`: **true.** l.27–28 import `KNOWN_FORK_SHA256` and `_fingerprint` from `m_4_0_0rc8_retire_stale_mission_template_forks`, which is deleted on the lane (WP04 census: "imports; reads the retired pack" → retired). The frozen trees it guards (19 files under `src/specify_cli/missions/{documentation,research}/templates/`) are still shipped. See W8.
- `tests/architectural/test_no_dead_doctrine_paths.py` l.243–253: **true, and understated.** l.246–253 pin `src/charter/offering/skills/spk-practice-show-me/assets/{MERMAID,PLANTUML}_DIAGRAMMING.md`. The whole file's subject, `src/charter/offering/`, is gone: `src/` holds only `kernel`, `mission_runtime`, `runtime` and `specify_cli`. l.263–265 and l.421–422 also pin that root, and the file imports `_OFFERING_ROOT` and `_PACKS_ROOT` from `_dead_path_scan`. See W7.
- `removed_behaviours`: **true.** `tests/architectural/data/removed_commands_post_t001.json` has the top-level keys `mission, work_package, what, base_sha, commands (8), removed_behaviours (1), removed_behaviours_note`. Its one entry is `path: "migrate"`, `option: "(bare invocation: centralisation move)"`, `backend_module: specify_cli.runtime.migrate`, ruling "Operator round 12, 2026-12-19". Subtracting only `commands` in T022(b) is therefore correct.
- `_charter_pack_cutover_skills.py`: **deleted.** It is absent on the lane tip. It still exists in the coordination checkout, which sits at the older base. WP04 `937a51ab2b` removed it as a helper that served only retired migrations, and the ledger ADR's census table ("Other modules … removed: they served only retired migrations") records that classification. The two notes describe different moments. "Keeps the old guide hashes" was true at v14's lane HEAD `1b2e4c33`, before WP04. "A test expects the deleted file" is the current truth. The guide hashes (`ec87bcad…`, `2abe26ed…`) now survive only in `src/specify_cli/skills/data/historical_skill_renders.json` and `tests/specify_cli/assets/golden/install_hashes.json`. See W5.

| ID | Category | Severity | Location(s) | Summary | Recommendation |
|----|----------|----------|-------------|---------|----------------|
| V1 | Inconsistency | MEDIUM | spec.md:256 (FR-020, Open, [build]); spec Decisions l.343, 351, 359 vs l.378–379; tasks.md T045/T047; WP08 l.182 vs DoD l.189, 193 | The spec now puts `agent profile show` (FR-020/T045) and `dispatch --dry-run`/`--brief` (T047) under open question (a), and WP08's refresh says "do not implement until answered". FR-020, the round-5/8 Decisions and WP08's DoD still require both without condition. Whichever way (a) is answered, one side is left wrong. This does not block WP05. | Mark FR-020 and the T047 Decision as "held pending (a)", and make WP08's T045/T047 DoD lines conditional on the answer. If (a) removes them, FR-020 moves to stated losses and `agent profile show` stays in `removed_commands.json`. |
| V2 | Ambiguity | LOW | spec.md:378 (G mapping); `cli_tree_base.json` l.248, `removed_commands.json` l.24 | The mapping calls exactly two items "additions beyond the cut" but does not say what makes them so. Checked: both re-add surface the cut removed. `agent profile show` is in the base tree and in `removed_commands.json`. `dispatch --dry-run`/`--brief` are "restored". By contrast, `charter context` (FR-012) is kept and rewired. FR-004, FR-009/010 and FR-013 are new behaviour that the mapping implicitly treats as release commitments. | State the criterion in one line: re-adding a removed base command or option through the provider counts as an addition; the rest replaces removed behaviour needed for A2's standalone or governed journeys. Then the Operator's answer to (a) visibly covers G. |
| V3 | Inconsistency | LOW | spec.md:271 (C-001) vs l.374 (A2) | C-001 reads "Nothing here requires a Charter release". A2 makes Charter integration a 4.0.0 release gate. The two agree only if C-001 is read as covering this Mission's acceptance, and only the mapping says so. | Add the qualifier to C-001: "this Mission's acceptance; the 4.0.0 release is gated per A2 (#8334 journey, #8363 session)". |
| V4 | Terminology | LOW | spec.md glossary rows "Provider", "Governed project", "Ungoverned project"; l.284 | After the pointer correction, a governed project's pointer "names an activation". "Ungoverned" still means a project that "names no provider", and "Provider" is "the governance service a project names". The glossary now uses two discriminators. | Align them: ungoverned means no tracked First Contact pointer, or a pointer that names no activation. Provider: the service reached through the pointer plus `SPEC_KITTY_CHARTER_URL`. |
| W5 | Inconsistency | LOW | WP05 Planning refresh bullet 3; pending notes l.10 vs WP05 bullet 1 | The bullet "`_charter_pack_cutover_skills.py`'s old guide hashes: classify them in the census; never edit a shipped migration" is stale. The helper was deleted and classified by WP04 (`937a51ab2b`, ADR census "Other modules"), so there is nothing left to classify. The live residue is the pin in `test_skill_catalog_seam.py` (bullet 1) and in the mutation-routing pin (W6). The guide hashes live on only in `historical_skill_renders.json` and the golden install hashes. Those are the skills surface that v14 W1 dealt with, not the census. | Reword: "The helper was retired by WP04; remove its pins in `test_skill_catalog_seam.py` and `test_mutation_ownership_routing.py`. The dropped guides' digests stay in `historical_skill_renders.json` (do not edit without the store decision in 'Historical skill renders')." |
| W6 | Coverage | LOW | WP05 Planning refresh bullet 1; lane `tests/architectural/test_mutation_ownership_routing.py` l.104–132, 266, 345–370, 459, 478–486 | The refresh mentions only "stale `_ROUTED_MODULES` paths". Four of the nine pinned paths are gone (listed above), and the scanned set itself parses the deleted `git_source.py`. Its allowlist block (l.266) and the fail-closed guard `test_git_source_removal_literals_only_target_ephemeral_temps` lose their subject. | Widen the bullet to cover the `_module_set()`/`git_source` section (retire it with a reason) and all four stale routed pins. |
| W7 | Coverage | LOW | WP05 Planning refresh bullet 2 and "Stale dead paths"; lane `tests/architectural/test_no_dead_doctrine_paths.py` (460 lines) | The prompt scopes the fix to l.243–253. Gate C's whole scan root (`src/charter/offering/`) is deleted, so every pinned effect set (l.246–253, 263–265) and the scope pin (l.421–422) are stale. The moved skills and templates now live under `src/specify_cli/assets/`. | State it as: Gate C is either re-scoped to `src/specify_cli/assets/` with new pinned effect sets, or retired with a `removed_tests.json` entry. The show-me lines are one instance. |
| W8 | Dependency | MEDIUM | WP05 Planning refresh bullet 1 (frozen-fork test); spec l.379 question (b); WP10 refresh "Override tree"; lane `tests/runtime/test_frozen_migration_template_sources.py` l.1–28, 93–94 | The test fails to collect *whatever* (b) decides, because its source migration is already retired. (b) decides only whether the fingerprint list comes back in WP10's consolidated migration. The test has two halves. (1) The frozen tree is unchanged and runtime never serves a frozen file, which does not depend on the migration. (2) The migration recognises every frozen `.md`. Under "if still unruled when reached, escalate rather than decide", WP05's DoD (T023's test-fast and qualification counts) can stall on a question that belongs to WP07 and WP10. The 19 frozen template files have also lost their stated reason ("the corrective migration recognises their copies"). | Ask (b) now, before WP05 reaches T020. Failing that, a planning split (not a ruling): WP05 keeps half (1), and parks half (2) with a `removed_tests.json` entry that points to (b) and WP10. The fate of the frozen trees goes to WP10 alongside the override-tree item. |
| W9 | Ambiguity | LOW | WP05 Planning refresh bullet 1 ("LOW: … census table says 'fails to import' for 4 modules that imported at the base"); lane `docs/adr/4.x/2026-10-17-1-explicit-migration-ledger.md` l.953–978; `tasks/WP04-…/review-cycle-1.md` | Not verifiable first-hand from durable records. The bullet does not name the 4 modules. WP04's review-cycle-1 file records only "Approved". The table's "Why it failed" column already says "imports; reads the retired pack" for the forks and sweep-override rows. The finding text exists only in the handover notes. | Name the 4 modules in the bullet (from the reviewer's report). Otherwise tell the implementer to re-run the import census at WP04's parent commit and correct whichever rows imported. |
| W10 | Routing | LOW | spec l.379 ("owned by WP07"); WP07 prompt (no Planning refresh, no "override" mention) | Open question (b) recommends WP07 as owner and says "WPs plan for it". WP05, WP10 and WP11 carry refresh notes. WP07, the proposed owner, has none, and the resolver's override tier (lane `src/specify_cli/runtime/resolver.py` l.7–8, 38, 91) is not mentioned in it. | Add a WP07 Planning refresh bullet: plan for retiring the override tier in the resolver pending (b); do not implement until ruled. |
| W11 | Coverage | LOW | WP05 DoD and "Tests to run" | No DoD line covers the refresh items: the three WP04-handed files, the ADR wording, and the `charter_runtime` fixture census. `tests/runtime/test_frozen_migration_template_sources.py` is not in the tests-to-run list (v14 W3 set this precedent). | Add one DoD line: "each WP04-handed test file repaired, retired with a `removed_tests.json` entry, or escalated under (b); ADR census wording corrected". Add `tests/runtime/` to tests-to-run. |
| W12 | Routing | INFO | pending notes l.11 ("conftest hunk: keep both import changes") | The closeout-rebase instruction for the conftest conflict is not in the spec or in any WP. The spec's Clock line covers only the timing of the rebase. | Record it wherever the closeout rebase is planned (the coordinator's closeout notes or plan). |
| W13 | Routing | INFO | pending notes l.20 ("#8363's 4.0.0 closure cites our 'Wait for Charter' gate") | A2 now refines that gate. #8363 is external and not this Mission's to edit. | The coordinator may tell #8363 that the gate is now A2's three demonstrations. |
| W14 | Coverage | INFO | lane `tests/` | Scale of the catch-all census at the lane tip: 123 test files import a deleted module (`charter`/`glossary`, `specify_cli.charter_runtime` [40], or the deleted kernel modules). Nine more test, data and CI files name retired migrations or helpers: `test_charter_pack_path_authority.py`, `test_deny_list_survives_upgrade.py`, `test_gate_selection_authority.py`, `test_no_dead_modules.py`, `test_retired_charter_vocabulary.py`, `charter_activation_boundary_baseline.yaml`, `.github/ci-shard-timings.json`, plus the expected `removed_tests.json` and `retired_migrations.json`. The three named files are a subset. | None beyond T020's catch-all. Counts are for the implementer's planning. |
| W15 | Constraint | INFO | WP05 T021 (`release.yml`); A3 | T021 edits `release.yml`, which also verifies the service pins (`pins/read-service.source.yaml`). A3 asks for neither acquisition nor removal here. | Leave the service-pin steps unchanged in T021. |

## Next Actions

- WP05 may be claimed. Before or with the claim, the coordinator should fold W5, W6, W7, W9 and W11 into WP05's Planning refresh. These are wording changes in the prompt; no ruling is needed.
- Put question (b) to the Operator now (W8): WP05, WP07, WP10 and WP11 all wait on it. Add the WP07 note (W10).
- Before WP08 is claimed, resolve V1 (conditional FR-020/T047 pending (a)). V2–V4 are one-line spec edits that can go in the same batch.
- After any of these edits, refresh with an incremental analysis and `record-analysis`, as before.

## Appendix: analysis v15 body


## Specification Analysis Report (v15, recorded gate)

Analysis v14 (incremental over planning commits after v13, with a WP04 readiness review; verdict ready: 0 critical, 0 high, 3 medium, 5 low), plus the coordinator's follow-up commit resolving all eight findings; finalize-tasks passed.

| v14 ID | Severity then | Resolution |
|---|---|---|
| W1 | medium | WP04's upgrade check asserts on the skills surface (`historical_skill_renders.json`, verifier), names the old `spk-doctrine-show-me` key and the rc6 cutover's settled state, and says what to do if the verifier only retires whole skills; DoD line added |
| W2 | medium | WP04 classifies supersession pairs and the runs-first block explicitly and keeps #6688 coherent; the ADR amendment covers both |
| W3 | medium | WP04 DoD gains lines for doctor provenance, the global-home decision, helper-changed migrations, the rc9 check and FR-007's negative control; tests-to-run adds `tests/specify_cli/cli/commands/`, `skills/`, `runtime/` |
| W4 | low | "Repair before census" updated: `base.py` imports; deleted kernel modules are not restored; census by importing every module |
| W5 | low | `migrate backfill-mission-type`: repair if its guarantee survives, else bring to the coordinator for an Operator ruling |
| W6 | low | FR-019 covers retirements above and below the floor; WP04 says so |
| O1 | low | WP04 states the out-of-map rationale for recording a ruled removal in WP05's data files |
| O2 | low | WP09 states the out-of-map rationale for the show-me test |

## Next Actions

WP04 may be claimed.

## Appendix: analysis v14 body


## Specification Analysis Report (v14, incremental over v13)

**Scope.** This pass covers the planning commits after v13's record-analysis commit `a80a4532`. Status, review-cycle and issue-matrix bookkeeping are left out (`19951f59`, WP03 review-cycle-3 approved, is bookkeeping).
- `45e7563c`: notes added to WP04 through WP11; `lanes.json` changed only in `computed_at`.
- `b8722df0`: the round-11 ruling and the clock context in spec "Decisions recorded".

WP04 was read in full against FR-006, FR-007, FR-019, SC-003, C-006, US3, the round-8 `doctor provenance` ruling and the WP03-review helper note. Operator rulings are not counted as findings. Every claim about code was checked first-hand in `.worktrees/core-consumes-only-01MA3P9W-lane-a` (HEAD `1b2e4c33`, WP01 to WP03 approved), using that worktree's `.venv`.

| ID | Category | Severity | Location(s) | Summary | Recommendation |
|----|----------|----------|-------------|---------|----------------|
| W1 | Ambiguity | MEDIUM | tasks/WP04:135; lane-a `upgrade/migrations/_charter_pack_cutover_skills.py:58,125-135`; `skills/historical_renders.py`; `skills/data/historical_skill_renders.json:768,771`; `skills/verifier.py:37` | See W1 detail below. | Reword the note. Classify the rc6 helper in the census as part of the rc6 migration's verdict. Verify the rc9 retirement on the skills surface: an rc9 fixture with installed `spk-practice-show-me/assets/{MERMAID,PLANTUML}_DIAGRAMMING.md` and a retired skill, asserting what `upgrade` does with each. If the drop is not handled, say so and route it to the owner of the skills surface. Add a DoD line. |
| W2 | Coverage | MEDIUM | tasks/WP04 T016, T018; lane-a `upgrade/supersession.py:33`; `order_manifest.txt:24`; ADR 2026-10-17-1 Amendments 2026-10-22, 2026-10-25, 2026-10-30 (#6688) | See W2 detail below. | T016: remove any `SUPERSEDED_MIGRATIONS` pair that the census retires, and any retired runs-first entry. T018: cover the supersession table, the lead block and the #6688 settlement rule in the amendment. Add a gate case: a retired id left in `SUPERSEDED_MIGRATIONS` fails. |
| W3 | Coverage | MEDIUM | tasks/WP04:127, 138-143 | See W3 detail below. | Add a DoD line per binding bullet. Add the out-of-matrix directories to tests-to-run, with "run locally, record counts". |
| W4 | Inconsistency | LOW | tasks/WP04:124; lane-a `upgrade/migrations/base.py:3-8` | `base.py` now imports only stdlib. `kernel.activation_ledger_store`, `kernel.charter_pack_paths` and `kernel.pack_tiers` are deleted, so "repair" means local constants or retirement, not fixing those modules. Measured now: 14 modules in `upgrade/migrations` fail to import. 6 more files reach the deletion set: `assessment.py`, `cli/commands/upgrade.py`, `migrate_cmd.py`, `migrate/charter_encoding.py`, and 3 files in `migration/`. | Say the base.py repair is done. Keep "repair helpers before classifying". Replace the "15" with "measured by the census". |
| W5 | Coverage | LOW | lane-a `migrate_cmd.py:1026`; `migration/backfill_mission_type.py:40`; `tests/architectural/data/removed_commands.json` | `migrate backfill-mission-type` imports `charter.activation.mission_type_profile_repository`. It is not in `removed_commands.json`, unlike `migrate activation-ledger`, `charter-encoding` and `rewrite-opposed-by`. Removing it needs an entry in the post-T001 list, which requires a ruling. | State its fate in WP04: repair it (for example, keyed on the recorded definition) or bring the removal to the Operator. |
| W6 | Inconsistency | LOW | spec.md:255 (FR-019); tasks/WP04 T018; lane-a `m_unify_charter_activation.py:188` | FR-019 and T018 cover retiring shipped migrations "above the upgrade floor". `unify_charter_activation_promote_answers` targets 3.2.6rc1 and fails to import, so the census retires a migration below the floor. It is still shipped because of its supersession pair. | Word the T018 amendment's scope as "any shipped migration whose code is retired", or add a sentence for kept below-floor modules. The FR-019 text itself may stay. |
| O1 | Ownership | LOW | tasks/WP04:131; WP05 `owned_files` (`tests/architectural/**`) | If `doctor provenance` goes, WP04 edits `tests/architectural/data/removed_commands_post_t001.json` and `removed_tests.json`. Both belong to WP05, a later WP in the same lane. Phase 1 is codebase-wide, so only a rationale is missing. | Add a one-line out-of-map rationale to the bullet. |
| O2 | Ownership | LOW | tasks/WP09, "Show-me surfaces" bullet; WP09 `owned_files` | `tests/specify_cli/assets/test_spk_show_me_skill.py` (`test_primary_surfaces_recommend_the_skill`, which still reads `packs/built-in/...` at lines 240-243) is not in WP09's `owned_files`. WP09 is a phase-2 WP. Its other out-of-map note gives a rationale; this one does not. | Add a rationale, or add the path to `owned_files` and rerun finalize-tasks. |

**W1 detail.**
- (a) **The helper does not reach these copies.** `_charter_pack_cutover_skills.py` does hold sha256 values equal to the dropped guides' bytes (checked: `ec87bcad…` and `2abe26ed…`). Those values are keyed under `spk-doctrine-show-me` in `REMOVED_SKILL_NAMES`, not under `spk-practice-show-me`.
- (b) **The helper does not run on rc9.** It is called only by `m_4_0_0rc6_charter_pack_cutover`, which an rc9 project has already settled in its ledger. That migration also fails to import (`kernel.charter_pack_paths`), so it is itself a retirement candidate.
- (c) **The real mechanism is elsewhere.** The "last digests are recorded" for the `spk-practice-show-me/assets/*_DIAGRAMMING.md` paths are in `skills/data/historical_skill_renders.json`, read by the skill install and retirement surface (`historical_renders.py`, verifier `retired`).
- (d) **That mechanism may not cover a per-file drop.** The verifier's `retired` drain covers skills the catalog no longer ships. Here two files were dropped from a skill that still ships.
- (e) **Effect.** The note's own fallback ("or state what it does") keeps it satisfiable, but it does not say which surface to assert on, and no DoD line covers it.

**W2 detail.**
- **Supersession pair.** `SUPERSEDED_MIGRATIONS` maps `unify_charter_activation_promote_answers` to `4.0.0rc8_promote_interview_selections`. Both modules fail to import, because each imports `charter`.
- **Lead block.** `charter_pack_cutover` is a `# runs-first` entry of the lead block.
- **What the gates check.** The order-manifest gate already fails for a manifest entry with no registered migration, so FR-019's negative case is met as stated. Nothing in T016 deals with the stale supersession entry, the #6688 rule that a successor's settlement follows its predecessor, or the shrunken lead block. T018's "the manifest rule" does not cover them either.

**W3 detail.**
- **Bullets without a DoD line:**
  - `doctor provenance` removed or repointed (round 8);
  - the `runtime/migrate.py` global-home decision, or the question raised to the coordinator;
  - the helper-behaviour list in the ADR amendment (only "lists the census" is a DoD line);
  - the rc9 cutover and retired-skill check (W1);
  - FR-007's detection step ("disabling `retired_records` handling").
- **Directories missing from tests-to-run:**
  - `tests/specify_cli/cli/commands/` (out-of-matrix; holds `test_doctor_cli_surface_golden.py` and the `migrate` command tests);
  - `tests/specify_cli/skills/` (for W1);
  - `tests/specify_cli/runtime/` (for `runtime/migrate.py`);
  - the provenance doctor's own tests.

**Checks that passed:**
- **Round 11 consistency.** The spec ruling (spec.md:365), WP03's implementation (`857ab9fc`: both guides deleted, retired in `removed_tests.json` and `declared_diffs.json`, digests appended), WP04:135, WP05's dead-path note, WP09's show-me bullet and WP11's stated loss agree.
- **Clock.** `kernel.clock.now_utc` exists in lane-a (`clock.py:215`), and `now_epoch` is still present there. "Use `now_utc().timestamp()` in new code" is satisfiable mid-Mission and matches the spec's "main at closeout rebase".
- **WP05 note targets.** All checked first-hand:
  - `test_no_dead_doctrine_paths.py:243-253` names the show-me guide paths under `src/charter/offering/...`;
  - `assets/templates/README.md`, `agent-file-template.md` and `checklist-template.md` each still name `src/charter/offering`;
  - `assets/skills/README.md:143` and `adversarial-squad/SKILL.md:17` name `packs/built-in/...`.
- **WP04 against the spec.**
  - FR-006: T015/T016 apply its scope rule, and the helper-repair exception is in the text.
  - C-006: no shipped migration is edited (WP04:133, :135, and the reviewer guidance).
  - SC-003 and US3: covered by the T019 fixtures (3.2.7 with missing records, rc8, rc9; registry import; `migrate ledger`; `UPGRADE_FLOOR_REFUSED`).
  - FR-007: its control is census-derived.
  - FR-019: its negative case is already enforced by the manifest gate's resolve-to-registered rule.
  - Round 8: the `doctor provenance` bullet matches the ruling. Its backing migrations (`m_3_2_7_heal_provenance_paths`, `m_4_0_0rc5_heal_template_set_provenance`) both fail to import today, and `_provenance_doctor.py` imports them lazily.
  - WP03-review note: the example is accurate. `m_4_0_0rc8_command_skill_hyphen_names` imports `skills.command_installer` and sets no `content_hash_sources`.
- **Ownership.** WP04's globs cover `upgrade/**`, `migrate_cmd.py`, `migrate/**`, `migration/**`, `cli/commands/upgrade.py` and the ADR. These overlap WP10 (`upgrade.py`, `order_manifest.txt`, `tests/specify_cli/upgrade/`). That is fine: both are in lane-a and WP10 follows. `_provenance_doctor.py` and `runtime/migrate.py` are owned by no later WP.
- **lanes.json.** Only `computed_at` changed. lane-a still holds WP01 to WP10 and lane-b holds WP11.

**Coverage Summary Table (requirements touched by WP04 and by these commits):**

| Requirement Key | Has Task? | Task IDs | Notes |
|-----------------|-----------|----------|-------|
| FR-006 | Yes | WP04 T015/T016; WP10 (consolidated) | Census coupling to supersession and lead block (W2); stale pre-census note (W4) |
| FR-007 | Yes | WP04 T017/T019 | Detection step has no DoD line (W3) |
| FR-019 | Yes | WP04 T018 | Below-floor scope (W6); supersession and lead-block rules (W2) |
| SC-003 | Yes | WP04 T019 | Checkable |
| C-006 | Yes | WP04 (notes, reviewer guidance) | Consistent |
| FR-011 / round 11 | Yes | WP03 (done), WP09, WP11 | rc9 retirement check misdirected (W1) |

**Charter Alignment Issues:** none new. C-006 and DIRECTIVE_044 hold in WP04's text.

**Unmapped Tasks:** none introduced.

**Metrics:**
- Total Requirements: unchanged since v13.
- Total Tasks: unchanged (notes only).
- Coverage: unchanged (every touched requirement has a task).
- Ambiguity Count: 1 (W1).
- Duplication Count: 0.
- Critical Issues Count: 0.

## Next Actions

- **Verdict: ready.** There are no high or critical findings, so the WP04 claim may proceed.
- **Before WP04 starts, preferably:** fix W1, W2 and W3. They are wording and DoD edits to the WP04 file, and W2 also needs a line in T018.
- **WP04 may proceed while open, with an Operator question if removal is chosen:** W5.
- **Any time:** W4 and W6 are wording edits. O1 and O2 each need a rationale line; rerun finalize-tasks if `owned_files` change.
