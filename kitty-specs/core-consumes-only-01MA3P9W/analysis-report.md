---
schema_version: 1
artifact_type: spec-kitty.analysis-report
command: /spec-kitty.analyze
mission_slug: core-consumes-only-01MA3P9W
mission_id: 01MA3P9WBX76V126GXP3PZ0XTM
generated_at: '2026-12-19T14:28:09.167928+00:00'
analyzer_agent: unknown
input_artifacts:
  spec.md:
    path: .worktrees/core-consumes-only-01MA3P9W-coord/kitty-specs/core-consumes-only-01MA3P9W/spec.md
    sha256: 784fbc6648e632de6f13e74f6ffd170e61da5c28702632f425135b62ddc20d50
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
  low: 0
  medium: 0
  high: 0
  critical: 0
  info: 0
findings: []
---

## Specification Analysis Report (v13, recorded gate)

Analysis v12 (incremental over the planning commits after v11; verdict ready: 0 critical, 0 high, 4 medium, 5 low), plus the coordinator's follow-up commit resolving all nine findings (each edit applied with a check that its target text existed; finalize-tasks passed).

| v12 ID | Severity then | Resolution |
|---|---|---|
| I1 | medium | FR-018 counts no skills; it refers to the retired skills declared in `declared_diffs.json` |
| C1 | medium | The claim's unverified profile is marked on the Op record (`--invocation-id`, already carrying `profile_verified`); `ResolvedBinding` (events-folded) is not extended; WP08 bullet has a test |
| K1 | medium | WP04 no longer offers editing a shipped migration; such migrations are listed in the FR-019 amendment |
| I3 | medium | Round-10 text and WP03 target `spec-kitty-runtime-review`'s prose; the re-scan covers prose mentions of deleted modules |
| I2 | low | WP11 counts nothing; it names the rounds |
| O1 | low | WP09 names `ensure_global_agent_commands` and gives an out-of-map rationale for that file and its test |
| O2 | low | WP03 records `contextive-map.yaml` as an out-of-map edit (phase 1 codebase-wide) |
| A1 | low | WP05 ties the newly-collecting-files rule to T023's DoD and reports the charter_runtime fixtures in census units |
| L1 | low | WP03 lists the SPDD skill's index entries for removal |

## Next Actions

WP03 review cycle 2 rework may proceed.

## Appendix: analysis v12 body


## Specification Analysis Report (v12, incremental over v11)

**Scope.** This pass covers the planning commits after v11's record-analysis commit `0432000f`, with status, review-cycle and issue-matrix bookkeeping left out:
- `f6fcdab5`: an occurrence-map exception for `.kittify/traceability/contextive-map.yaml`.
- `98065ce7`: notes added to the WP03, WP04, WP05, WP08, WP09 and WP11 files, and lanes recomputed.
- `084eecde`: the round-10 ruling and the coordinator's WP03-review decisions in spec "Decisions recorded".

I checked only what these commits could break. Operator rulings are not counted as findings. Every claim about code was checked first-hand in the lane-a worktree (`.worktrees/core-consumes-only-01MA3P9W-lane-a`).

| ID | Category | Severity | Location(s) | Summary | Recommendation |
|----|----------|----------|-------------|---------|----------------|
| I1 | Inconsistency | MEDIUM | spec.md:254 (FR-018 verification) | The text reads "less the eight retired skills declared in `declared_diffs.json`". WP03's round-10 note adds `spk-charter-spdd-reasons` to that file, so a control written from the spec would count nine. This is the third time the count has gone stale (v10 I1). | Make the text count-free: "less the retired skills declared in `declared_diffs.json` (round 3: seven; round 9: `spk-charter-glossary`; round 10: `spk-charter-spdd-reasons`)". |
| C1 | Coverage | MEDIUM | tasks/WP08:176; spec.md:364; lane-a `src/specify_cli/cli/commands/agent/workflow.py::_resolve_dispatch_binding`, `src/specify_cli/status/resolved_binding.py`, `src/specify_cli/status/models.py:617`, `spec_kitty_events/diary.py` `WPInnerStateDelta.from_dict` (`_SCALAR_FIELDS`) | See (a) to (d) below the table. | Name the carrier in WP08. Take one route: put the claim on the Op record (`--invocation-id`, which already carries `profile_verified`), or depend on a spec-kitty-events release that adds the slot, or use a sentinel inside an existing slot. Also add the status files to `owned_files` (or state the out-of-map rationale), and add a test and a DoD line. |
| K1 | Charter alignment | MEDIUM | tasks/WP04:133; spec.md:276 (C-006); CLAUDE.md, Migration Ledger Model | "Declare the helper in its `content_hash_sources`" can only be done by editing `m_4_0_0rc8_command_skill_hyphen_names.py`. Its ClassVar is `()` at line 174. C-006 forbids editing a shipped migration. Doing it also changes the recorded `content_hash`, so the audit would flag the edit itself as drift. | Remove that option. Keep "list every such migration in the FR-019 amendment with the behaviour change". If the ledger should see helper drift, record that as a proposal for the ADR, applying to future migrations only. |
| I3 | Inconsistency | MEDIUM | spec.md:363 (round 10); tasks/WP03:123; lane-a `assets/skills/spec-kitty-runtime-review/SKILL.md:32,63` | Neither line is an import of `charter.offering.spdd_reasons.activation`. Both say the review criteria come "from charter.offering". The instruction to remove "import lines" has no literal target, and the new re-scan "for imports of any deleted module" would miss prose like this. | Reword the WP03 note: "correct lines 32 and 63, which name the deleted `charter.offering` as the source of review criteria". Widen the re-scan to any mention of a deleted module path, not only imports. The spec's ruling text may stay as the Operator's wording. |
| I2 | Inconsistency | LOW | tasks/WP11:108, 121, 123 | The stated-loss count is spread over three lines, and line 108 still says "seven". The v10 I2 remediation did not make it count-free. | Reword line 108: "the retired skills (seven by round 3, `spk-charter-glossary` by round 9, `spk-charter-spdd-reasons` by round 10)". |
| O1 | Ownership | LOW | tasks/WP09:114; WP09 `owned_files` | The startup refresh is `ensure_global_agent_commands()` in `src/specify_cli/runtime/agent_commands.py`. Its test is `tests/specify_cli/runtime/test_startup_no_silent_agent_install.py`. Both sit under WP02's and WP03's `src/specify_cli/**` / `tests/**` globs, not under WP09's. WP09 already gives an out-of-map rationale for `declared_diffs.json` (line 105), but this bullet gives none. Both WPs are in lane-a, so lanes are unaffected. | Add both paths to WP09's `owned_files` (then rerun finalize-tasks), or add an out-of-map rationale. Name the owner as `runtime/agent_commands.py`, not `ensure_runtime`. |
| O2 | Ownership | LOW | occurrence_map.yaml:67; WP03 and WP05 `owned_files` | No WP owns `.kittify/traceability/contextive-map.yaml`. WP05 owns `scripts/**` and `src/specify_cli/.contextive/**`. WP03 edited the file in review (cycle 2 confirms the Contextive check exits 0). The exception's placement and `manual_review` action are correct: it precedes nothing that would shadow it, and `.kittify/charter/**` does not match it. | Record the out-of-map edit in WP03's history or a note, or add the path to WP03's `owned_files`. |
| A1 | Ambiguity | LOW | tasks/WP05:124, 139 | The new note says "~170 tests whose fixtures import" `specify_cli.charter_runtime`. T020's bullet says "about 166 test files" for importers of the deletion set. These are different units and probably different sets, since `charter_runtime` was removed by WP02, not WP01. The blind-spot rule ("compare over every test file, including newly collecting files") belongs to T023 but is not in T023 or in the DoD line at 144. | Use the same unit in both places, and say whether `charter_runtime` importers are added to the 166 or already counted in it. Add "compared over every test file, newly collecting files included" to the T023 DoD line. |
| L1 | Coverage | LOW | tasks/WP03:123; lane-a `assets/skills/README.md:71,111`, `spk-meta-skill-map/SKILL.md:26`, `references/spk-skill-map.md:46` | The earlier retirements left no index mentions (no `spk-charter-glossary`, `-governance` or `-profile-load` remain in assets). The round-10 note lists assets, `RETIRED_CANONICAL_SKILL_NAMES` and `declared_diffs.json`, but not the README table row, the skill-map entry, or the "SPDD" word in both `spk-charter-*` family descriptions. | Add "and its README and skill-map index entries" to the note. |

**C1 detail.** The new WP08 bullet asks that a `--profile` supplied on a claim be recorded with `profile_verified: false`.
- (a) **Where the binding lives.** The claim binding is a `ResolvedBinding`, written through `to_delta` as a `WPInnerStateDelta` annotation.
- (b) **The shared fold drops a new key.** The shared fold (`spec_kitty_events.diary.WPInnerStateDelta.from_dict`) reads only a fixed set of scalar slots, and none is `profile_verified`. A Core-only key would never reach the reduced snapshot. Adding a slot is a spec-kitty-events change, which Core can use only after it is released (Shared Package Boundary).
- (c) **Ownership.** `status/resolved_binding.py` and `status/models.py` are not in WP08's `owned_files`; WP02's and WP03's `src/specify_cli/**` globs cover them. WP08 does own `workflow.py`.
- (d) **No verification.** No test and no DoD line covers the bullet. FR-015's verification covers `dispatch` only.

**Checks that passed:**
- **WP08 and FR-015.** FR-015 is in WP08's `requirement_refs`. The bullet matches R-7 ("a stated `--profile` is recorded as stated and marked unverified"). The coordinator decision at spec.md:364 says the same. The consistency holds; only the carrier and the verification are open (C1).
- **WP09 and FR-011.** Restoring the startup refresh with Core's shells is within FR-011, which covers every harness's commands and command skills as Core's own shells. The rule for dotted copies is the same in three places: WP09:114, spec.md:364 and WP11:123.
- **WP04 note and FR-006/FR-019.** Repairing helpers is allowed by FR-006 ("shared helpers whose effect is still needed are repaired in the cut"). Listing the resulting behaviour changes in the FR-019 amendment does not conflict with FR-019 or C-006. Only the `content_hash_sources` alternative does (K1).
- **WP05 note and T020/T023.** Routing the `charter_runtime` fixtures to T020's catch-all census matches spec.md:364. The cycle-2 review's attribution names the same files (`tests/next/*`, `tests/runtime/test_analyze_step`, `test_next_invocation_lifecycle_seam`).
- **WP11 losses.** Round 10 lists the ninth skill and the possible leftover dotted copies. Both match the spec decisions.
- **lanes.json.** Only `computed_at` changed. lane-a holds WP01 to WP10 and lane-b holds WP11, as before. Each lane's `write_scope` equals the union of its WPs' `owned_files` exactly: nothing extra, nothing missing.
- **Other counts.** WP01:162/178 ("seven") describes WP01's own completed scope, and `research/post-spec-squad.md:231` is a dated disposition record. Neither is a stale count.

**Coverage Summary Table (requirements touched by these commits):**

| Requirement Key | Has Task? | Task IDs | Notes |
|-----------------|-----------|----------|-------|
| FR-015 | Yes | WP08 (T047 and the claim-binding bullet) | Carrier and verification for the claim binding are open (C1) |
| FR-018 | Yes | WP01, WP03 | Verification count is stale (I1) |
| FR-011 | Yes | WP09 | Startup refresh added; ownership (O1) |
| FR-019 / C-006 | Yes | WP04 | Note offers an option that edits a shipped migration (K1) |
| FR-006 | Yes | WP04, WP05 | Helper repair allowed; census covers `charter_runtime` fixtures |

**Charter Alignment Issues:** K1 (C-006, DIRECTIVE_044: shipped migrations are not edited).

**Unmapped Tasks:** none introduced.

**Metrics:**
- Total Requirements: unchanged since v11 (no requirement added or removed).
- Total Tasks: unchanged since v11 (no subtask added; only notes).
- Coverage: unchanged since v11 (every requirement touched here has at least one task).
- Ambiguity Count: 1 (A1).
- Duplication Count: 0.
- Critical Issues Count: 0.

## Next Actions

- **Verdict: ready.** There are no high or critical findings, so the next implement claim may proceed.
- **Before WP03's rework lands:** fix I3 and L1, because WP03 is the WP currently in flight that acts on them.
- **Before WP04 starts:** fix K1.
- **Before WP08 starts:** fix C1. Its carrier choice may need a spec-kitty-events release, which is outside this repository; bring it to the coordinator.
- **Any time:** I1 and I2 are wording edits to spec.md and WP11. O1, O2 and A1 are ownership and wording tidy-ups. Rerun finalize-tasks if `owned_files` change.
