---
schema_version: 1
artifact_type: spec-kitty.analysis-report
command: /spec-kitty.analyze
mission_slug: core-consumes-only-01MA3P9W
mission_id: 01MA3P9WBX76V126GXP3PZ0XTM
generated_at: '2026-12-19T16:03:14.019629+00:00'
analyzer_agent: unknown
input_artifacts:
  spec.md:
    path: .worktrees/core-consumes-only-01MA3P9W-coord/kitty-specs/core-consumes-only-01MA3P9W/spec.md
    sha256: ba49586b229c6dc8d3f91ab2b309c340bebb4165fb75c6ff0ed7b01bac9b6ccc
  plan.md:
    path: .worktrees/core-consumes-only-01MA3P9W-coord/kitty-specs/core-consumes-only-01MA3P9W/plan.md
    sha256: 468d5be0735d51cc18e46a16a768f8040e900599ec68f366ddf2b9c1a6cd91e7
  tasks.md:
    path: .worktrees/core-consumes-only-01MA3P9W-coord/kitty-specs/core-consumes-only-01MA3P9W/tasks.md
    sha256: 9d39ebd93c4028983b99514a21063adf21408b7f36778e29a87dca91baf271de
  charter:
    path: .kittify/charter/charter.yaml
    sha256: d58f748015232674f41d64801e4e0f05f4b91771ac76b50a608eab48d6a42996
verdict: ready
issue_counts:
  medium: 0
  low: 0
  critical: 0
  high: 0
  info: 0
findings: []
---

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
