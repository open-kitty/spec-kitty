---
schema_version: 1
artifact_type: spec-kitty.analysis-report
command: /spec-kitty.analyze
mission_slug: core-consumes-only-01MA3P9W
mission_id: 01MA3P9WBX76V126GXP3PZ0XTM
generated_at: '2026-12-19T10:49:05.192330+00:00'
analyzer_agent: unknown
input_artifacts:
  spec.md:
    path: .worktrees/core-consumes-only-01MA3P9W-coord/kitty-specs/core-consumes-only-01MA3P9W/spec.md
    sha256: 01d6458238e954ec4bc01cf6583a56bdc6160cf9a0bc2fc2931253e11437b377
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
  critical: 0
  medium: 0
  high: 0
  low: 0
  info: 0
findings: []
---

## Specification Analysis Report (v11, recorded gate)

Analysis v10 (incremental over the planning commits after v9; verdict ready: 0 critical, 0 high, 3 medium, 4 low), plus the coordinator's follow-up commit resolving all seven findings, each edit applied with a check that its target text existed; finalize-tasks passed afterwards.

| v10 ID | Severity then | Resolution |
|---|---|---|
| O1 | medium | WP08 owns `cli/commands/dispatch.py` and `tests/invocation/test_dispatch_provider_options.py` (create_intent); the `added_commands.json` append carries an out-of-map rationale |
| C1 | medium | Contract Removed list and WP11 losses name `doctor provenance` as conditional on WP04's census |
| I1 | medium | FR-018 says eight retired skills |
| I2 | low | WP11 wording updated for the eighth skill |
| T1 | low | WP08 requirement_refs include FR-015 |
| I3 | low | Spec Decisions list `dispatch --dry-run`/`--brief` among the users of `CHARTER_PROVIDER_NOT_ESTABLISHED` |
| A1 | low | WP05 states where `workflow` stands: in the tree already (tree rule passes); allowlist only if a dead-module or census check flags its backend |

## Next Actions

WP03 review cycle 1 rework may proceed. Re-run analysis when spec, plan, tasks or the charter change.

## Appendix: analysis v10 body


## Specification Analysis Report (v10, incremental over v9)

Scope: the planning commits after v9's record-analysis commit `a6908312`, bookkeeping excluded: `db150aab` (T047 in tasks and WP files, lanes recomputed), `551d2d6a` (round-8 rulings in spec and contract), `2f7f7d59` (occurrence-map exceptions), `d6fc604a` (round 9 and WP03 review follow-ups). I checked only what these commits could break. Operator rulings in spec "Decisions recorded" are not counted as findings.

| ID | Category | Severity | Location(s) | Summary | Recommendation |
|----|----------|----------|-------------|---------|----------------|
| O1 | Ownership | MEDIUM | tasks/WP08 frontmatter `owned_files`; WP08 T047; WP08 line 93 (phase-2 ownership rule) | T047 must edit `src/specify_cli/cli/commands/dispatch.py`, the dispatch tests and `tests/architectural/data/added_commands.json`. None of these is in WP08's `owned_files`, and T047 gives no out-of-map rationale. lanes.json is still consistent: lane-a covers them through WP03's `src/specify_cli/**` and `tests/**`, and WP03 and WP08 share that lane. | Add `src/specify_cli/cli/commands/dispatch.py`, the dispatch test file(s) and `added_commands.json` to WP08's `owned_files` (T045 already appends to `added_commands.json`), or add an out-of-map note to T047. |
| C1 | Coverage | MEDIUM | contracts/cli-surface.md "Removed"; tasks/WP11 round-8 bullet; spec round-8 ruling; WP04 note | `doctor provenance` may be removed by WP04 and recorded in `removed_commands_post_t001.json`. The contract Removed list does not name it, even conditionally. WP11's round-8 losses list `regen` but not `doctor provenance`. The contract's catch-all names only "the pinned file", which the post-T001 entries are not. | Add "`doctor provenance` (Operator round 8; post-pin list, only if WP04's census retires its migrations)" to the contract. Add the same conditional loss to WP11, and have WP11 read `removed_commands_post_t001.json` as a whole for stated losses. |
| I1 | Inconsistency | MEDIUM | spec.md FR-018 verification column (line ~254) | The verification text reads "less the seven retired skills declared in `declared_diffs.json`". WP03 now adds `spk-charter-glossary` to `declared_diffs.json`, so a control written to the spec counts eight. | Change it to "less the retired skills declared in `declared_diffs.json` (eight: round 3 plus round 9)". |
| I2 | Inconsistency | LOW | tasks/WP11 line ~108 | WP11 says "the seven retired skills (… retire all seven …)", and a later line adds the eighth. A changelog written from the first bullet would undercount. | Change it to "the retired skills (seven by the round-3 ruling, plus `spk-charter-glossary` by round 9)". |
| T1 | Traceability | LOW | tasks/WP08 `requirement_refs` | T047 restores options of FR-015's `dispatch`, and the spec and contract cite FR-015 for it. WP08 lists FR-012, FR-017, NFR-002, NFR-003, SC-004 and FR-020, but not FR-015. | Add FR-015 to WP08's `requirement_refs`. |
| I3 | Inconsistency | LOW | spec.md Decisions (line ~351) | The no-provider code is described as "used by `charter context` and `agent profile show`". `dispatch --dry-run`/`--brief` use it too (T047, contract row). | Add `dispatch --dry-run`/`--brief` to that line. |
| A1 | Ambiguity | LOW | tasks/WP05 round-8 bullet | WP05 is told to "allowlist `spec-kitty workflow` in the dead-command/census check", but WP05 defines no dead-command check. T020's census is about importers of the deletion set, and the T022(b) tree rule would keep `workflow` without any allowlist. | Name the check the allowlist lives in, or state that `workflow` needs no entry because no WP05 check flags it, and record the ruling in WP05's history. |

### Checks that passed

- **T047 registration:** WP08 frontmatter `subtasks` includes T047. The tasks.md table row and WP08 index line are present. WP08 DoD has a T047 line. The contract `dispatch` row names both options, FR-015 and both codes. T047 appends `{path, option, wp}`, which matches the `{path, option?, wp}` shape in WP06 and post-spec squad N6. It specifies one consultation through T043's seam (NFR-002), `CHARTER_PROVIDER_NOT_ESTABLISHED` when ungoverned, `CHARTER_*` refuse when unavailable, and no Op record on `--dry-run`. The spec, contract and WP08 use consistent code names.
- **Removed list:** the contract names `regen` (post-pin) and `glossary` (post-T001). WP03 records both in `removed_commands_post_t001.json`. The WP05 tree rule `base − (removed ∪ post-T001) + added` is stated the same way in the contract, WP05 (b), the remediation bullet and the post-T001 bullet.
- **WP03/WP04/WP05 coherence:** WP03 removes `regen`, keeps `workflow` and leaves `doctor provenance` to WP04. WP04 decides `doctor provenance` and records any removal in the post-T001 file. WP05 depends on WP04 and reads that file, so it sees the outcome. The `kernel.hasher` placement is ordered after WP04.
- **WP11 versus T047:** WP11 lists no dispatch option as lost. `dispatch` recording itself as `dispatch` is labelled a behaviour change. There is no contradiction.
- **Round-9 WP03 skill-text scan:** it reads both removed files. The lane-a worktree's shipped skill text does not mention `doctor provenance`, `regen` or the dispatch options, so a later WP04 removal leaves no skill text uncorrected.
- **Occurrence map:** the two new `manual_review` exceptions (`src/glossary/**` and `historical_skill_renders.json`) match WP03's scope and the round-7 ruling.
- **lanes.json:** only `computed_at` changed. The WP-to-lane mapping (WP01–WP10 in lane-a, WP11 in lane-b) and the write scopes still cover every WP's `owned_files`.

**Coverage Summary Table (changed requirements only):**

| Requirement Key | Has Task? | Task IDs | Notes |
|-----------------|-----------|----------|-------|
| FR-015 | Yes | T011–T014 (WP03), T047 (WP08) | WP08 refs omit FR-015 (T1) |
| NFR-002 | Yes | T043, T047 (WP08) | one consultation per operation stated in T047 |
| FR-018 | Yes | WP01, WP03 | count wording stale (I1) |
| C-003 | Yes | T040–T042 (WP11) | `doctor provenance` conditional loss missing (C1) |

**Charter Alignment Issues:** none introduced.

**Unmapped Tasks:** none. T047 is mapped to WP08.

**Metrics (delta scope):**

- Requirements touched: 4
- Tasks added: 1 (T047)
- Coverage %: 100 (touched requirements with at least one task)
- Ambiguity count: 1
- Duplication count: 0
- Critical issues count: 0
