# Discovery: retire the orchestrator-api interface (Operation Ghost Protocol)

## Sources

- The reviewed inventory, Op `01MAP2DFDZN159Z5KFM6MQHD63`, branch `op/ghost-protocol-research` at `07494008`, is copied verbatim to [`research/ghost-protocol-inventory.md`](research/ghost-protocol-inventory.md). It holds the Operator's decisions D1–D5.
- On 2026-12-25 the inventory was re-verified first-hand on `origin/main` at `050d77c8`. [`research/verification-2026-12-25.md`](research/verification-2026-12-25.md) records each claim's verdict with its `file:line`.
- The Core rebuild's owner answered (session `…3Ai76…`, 2026-12-25):
  - S1 (#8565) touches none of this Mission's files. Its `src` changes are in `runtime/next/*`, `status/*`, `core/{charter,governance}_provider.py`, `lanes/recovery.py`, `coordination/status_transition.py`, `mission_runtime/resolution.py` and `cli/commands/agent/{tasks_move_task*,tasks_transition_core,workflow_cores,workflow_executor}.py`.
  - S1b does not start before this Mission lands.
  - S4 plans `consolidation/` against the post-retirement shape.
  - Tell the S1 owner if the deletion list grows into `status/`, `runtime/next/` or `cli/commands/agent/tasks_*`. It touches `status/claim_release.py`, `status/__init__.py` (re-export) and comment-only lines in `status/*`, so this must be reported.

## Decisions

1. **Unit of work: one Mission, one PR.** The Operator decided this with AskUserQuestion in this session on 2026-12-25. It overrides the inventory's "one PR per slice" for slices A–D. Slices A–D become work packages of this Mission. Slice E (closing issues made moot) is tracker work after the PR merges, not a work package.
2. **Topology: explicit `single_branch`**, created with `--topology single_branch` and minting `kitty/mission-orchestrator-api-retirement-01MAP9KQ`. The reasons:
   - one implementer works the slices in sequence;
   - the slices share many files (CI router and registry, architectural baselines, `removed_tests.json`, consolidation tests), so lanes would conflict rather than parallelise;
   - the mission branch is the PR head, landed by the Operator.
3. **Sequencing.** No code change until S1 (#8565) merges. The mission branch then merges `main` before WP01 is claimed. The Mission lands before S1b and S4 (D5).
4. **D1, the record:**
   - A new Core ADR records the withdrawal and supersedes ADR 4.x `2026-10-07-2`.
   - Wayfinder's record is proposed as a separate PR to `open-kitty/wayfinder`, left in `draft`/*Proposed* for the Architect.
   - The stated future answer for programmatic consumers is the Mission Status Read API plus `--json` on ordinary commands. No replacement write API and no compatibility layer.
5. **D2/D4.** `spec-kitty-orchestrator` and `spec-kitty-mcp` are archived, so breaking them is accepted. "Orchestrator 2" is not a live client.
6. **D3: retire design authoring entirely.**
   - Verification shows that once the receipt gates go, all of `src/specify_cli/design/` is dead:
     - the host CLI imports only `design.errors` and `design.validation`, and only for the two receipt gates;
     - `validation` lazily imports `authoring` and `context`;
     - `enable_authoring` is reached only from `submit_artifacts`.
   - The package, both gates and their tests go together. `status/design.py` goes too: its only consumers are `design/validation.py` and the API (corrected by adversarial review finding 2).
7. **D3: the Charter check at create.**
   - The guarantee already lives at `agent mission create`:
     - `core/mission_creation.py:285` calls `governance_provider.served_definition(..., operation="agent mission create")`, the one governed-definition read (#8541);
     - it refuses `MISSION_DEFINITION_ID_MISMATCH`, refuses when Charter cannot supply the definition, and records the served definition's digest and provenance.
   - Existing coverage:
     - `tests/core/test_governed_mission_create.py:59` records the supplied definition and digest;
     - `tests/core/test_governed_mission_create.py:112` covers the id mismatch;
     - `tests/integration/test_governance_provider_journey.py:203` drives the real CLI and refuses an unavailable provider without using a local definition.
   - Re-homing the four `build_design_context` tests (`test_governed_mission_type_surfaces.py:256,272,282,413`) therefore means:
     - add a real-CLI `agent mission create` arm for the id mismatch, which is not covered through the CLI today;
     - confirm the digest and unavailable arms map onto existing create tests;
     - delete the design-context tests. The in-flight-Mission case (Ruling B, #8501) applies only to design-context: `create` never acts on an existing Mission.
8. **The second landing executor goes** (`consolidate-mission`, `accept-mission`), and with it the API-only entry points in `consolidation/`:
   - `pre_mutation_safety_preflight` (alias);
   - `approved_bound_refusal`;
   - `persisted_retarget_refusal`;
   - `other_mission_status_changes_by_carrier` / `_on_refs` and the `mission_branch` field they alone set;
   - the `origin_gated` parameter.
   - `refusal_codes` has no production caller after the deletion. Tests use it as an assertion helper, so it moves into test support or the tests assert codes directly. Production code is not kept for tests alone (DIRECTIVE_056).
9. **The `approved_bound_refusal` tests are re-expressed through the claim path** (`build_approved_wp_set` / `_approved_bound_verdict`) before the wrapper is deleted. A test that only checked that the wrapper agreed with the claim is retired.
10. **`SafeCommitBackstopError` / `UnexpectedStagedPath` go.**
    - Nothing in `src` raises them. Their stated reason was the contract test.
    - Their three catch sites go too: `safe_commit_cmd.py`, `missions/archive_reclaim.py`, `consolidation/phase_teardown.py`.
11. **`_backfill_context_if_missing` stays.** It is called only from `allocate_lane_worktree`, which native `implement` uses. Only its API rationale is removed from the docstrings.
12. **Acceptance mode `"orchestrator"`.** No reader branches on it: every reader tests only for `"pr"`, so existing histories stay readable with no code. `tests/specify_cli/test_canonical_acceptance.py` keeps one case showing that a recorded `"orchestrator"` mode is tolerated, and its other arms move to a live mode.
13. **Skills are retired through the retired-skill path**, not by a migration. This means:
    - add both names to `src/specify_cli/skills/retired.py` (`RETIRED_CANONICAL_SKILL_NAMES`);
    - add `RULED_RETIREMENTS` rows in `tests/_support/base_capture.py` and regenerate `declared_diffs.json`.
    - The managed installer and global sync then remove installed copies whose bytes match a historical render. The current bytes of all four files are already in `skills/data/historical_skill_renders.json`.
14. **Removed commands are declared, not deleted from the pinned base.**
    - All 28 `orchestrator-api` paths go into `tests/architectural/data/removed_commands_post_t001.json`; `cli_tree_base.json` stays pinned.
    - The removed-command scan then refuses any tracked text under `src/` that still names them. That includes `src/specify_cli/.contextive/orchestration.yml`.
15. **Removed tests are recorded** in `tests/architectural/data/removed_tests.json`. The plan has to check `scripts/ci/absorption_ledger.py`'s schema for entries from a second Mission.

## Additions the inventory missed (found by verification)

- `cli/commands/__init__.py:36`, the empty-invocation exception set.
- `tests/contract/fixtures/mission_write_refusal_parity.yaml:13-16` names `orchestrator_api/wp_lifecycle.py` as the CLI origin of four refusal codes. They become protocol-origin.
- Host-side test helpers that live inside API test modules:
  - `tests/specify_cli/design/*` import from `tests/specify_cli/orchestrator_api/test_specify_plan_tasks_verbs.py`. These go with design/.
  - `tests/terminus/test_consolidate_skip_worktree_checkout.py:82` imports `_envelope`.
  - `test_api_claim_sidecar_5781.py` imports `tests/agent/test_orchestrator_commands_integration.py` helpers.
- API used only as fixture setup:
  - `tests/specify_cli/missions/test_lane_worktree_status_shadow.py` (9 tests);
  - `tests/specify_cli/lanes/test_for_review_gate_parity.py`.
  - The setup is rewritten onto host `agent action implement`.
- `tests/architectural/test_evidence_gates_check_origin.py:384` pins the `origin_gated` bypass site.
- `tests/architectural/test_no_unsandboxed_agent_dispatch.py` imports `BANNED_FLAGS` from `envelope.py`.
- Two Windows long-path tests use the operator skill's reference file as their long path:
  - `tests/specify_cli/skills/test_backup_path_budget_6295.py:35`;
  - `tests/core/test_windows_deep_root_backup_6295.py:34`.
- `tests/status/test_optional_lamport_clock_consumers.py:193` and `docs/development/reference/optional-lamport-clock-consumers.md:69` move together.
- `tests/status/test_status_model_reference.py:46` pins "spec-kitty orchestrator-api transition" in `docs/architecture/status-model.md`.
- `ruff.toml:51,84`.
- The JSON files below are each counted separately in `.github/ci-shard-timings.json`. Regenerate them, don't hand-edit:
  - `tests/release/ci_retirement_scrub.json`
  - `tests/release/coverage_breadth_baseline.json`
  - `tests/architectural/ci_topology_census.json`
- `.kittify/charter/charter.md:700` cites `upstream_contract.json` as the authority for the forbidden `--feature` flag.
  - The charter is the binding governance document, and Core does not read it.
  - Changing it is a governance amendment, not this Mission's to make silently (see Open questions).
- `docs/contracts/upstream-3.0.0-shape.json` exists only to pin `upstream_contract.json`.
- Docs pages that would be deleted need `site/moves.yaml` / redirect entries (`tests/docs/test_redirect_spine.py:227`).
- `docs/development/page-inventory.yaml` and `docs-retrieval-index.yaml` are bot-regenerated after merge. Do not regenerate them in the PR.
- `CLAUDE.md` is a symlink to `AGENTS.md`, so the prose has 7 passages in one file.

## Resolved by the Operator (AskUserQuestion, 2026-12-25)

- **Charter citation (`.kittify/charter/charter.md:700`).** This PR amends the charter. The rule is restated in the charter itself (`--feature` is a forbidden CLI flag for new code) and the citation of `upstream_contract.json` is dropped. The amendment takes effect when the Operator merges the PR.
- **Tracking issue.** Created as #8569. The Operator also asked for an issue to allow any PR branch name as long as the issue is passed in. It is #8570. The charter still requires an `issue-<n>-<slug>` branch until #8570 is decided, so the Mission branch's commits are pushed as `issue-8569-orchestrator-api-retirement` and the PR is opened from that branch. The PR body says `Closes #8569`. This is analysis finding C1.

## Open questions

1. **The schema `removed_tests.json` accepts for a second Mission's entries.** Plan reads `scripts/ci/absorption_ledger.py`.
2. **Whether S1's merge changes the shape of the `tests/core/test_governed_mission_create.py` lifecycle refusal.** S1 executes authored lifecycles, so re-read after the merge.

## Adversarial plan review (2026-12-25): findings and dispositions

The review used one opposed reviewer, loaded with the `reviewer-renata` profile, reading plan commit `32ab04f4`. The orchestrator re-checked findings 1, 2, 3 and 4 first-hand. The review was delegated, so it is not independent: same model, and the reviewer read only what it chose to grep.

| # | Sev. | Finding | Disposition |
|---|---|---|---|
| 1 | blocker | `tests/contract/conftest.py:17-23` loads `upstream_contract.json` at import, so deleting the JSON breaks collection of all of `tests/contract/` | **Accepted.** The loader and its contract fixtures are removed in the interface work package; `pytest_terminal_summary` stays. |
| 2 | major | `status/design.py` (`tasks_are_finalized`, `check_no_snapshot_drift`) is used only by `design/validation.py` and the API. Its allow-list row at `tests/architectural/test_status_read_single_door.py:223` goes stale. | **Accepted.** This **reverses research decision 6's "status/design.py stays"**: delete it, its re-exports (`status/__init__.py:13,569-570`), the allow-list row and `_DRIFT`. The S1 owner is told. |
| 3 | major | Design CI and gate fallout: `ci-module-registry.yml:598,663-668`, `ci-router.yml:533,402`, `ci_retirement_scrub.json:430,465`, `test_anchor_lock_path_single_owner.py:42` | **Accepted**; added to the interface and design work package. |
| 4 | major | The consumer census (`.github/ci-consumer-census.json`) holds `core_misc` only through `tests/specify_cli/design/test_design_context.py`. Regenerating it makes `test_consumer_census_cost.py` fail unless `GROUP_MODULE_FANOUT["cli_lifecycle"]` drops `core_misc`. | **Accepted.** Regenerate the census, drop `core_misc` from the fan-out (`gate_selection.py:99`) and the router comment, and run both census tests. |
| 5 | major | The concern order leaves the interface deletion unable to go green: the design tests, the origin-gate pin, the rollback-authority set and two terminus files break at import or collection | **Accepted, re-sequenced** (see plan, *Work package shape*). The package and `design/` are deleted together, with every test edit the deletion forces. The consolidation work package then removes source only, together with the tests of the removed symbols. |
| 6 | minor | `ci-nightly.yml:729` runs both API test directories | **Accepted.** |
| 7 | minor | Terminus has 5 files, not 4. `tests/specify_cli/upgrade/test_incumbent_notice.py:145-153` imports `CONTRACT_VERSION` and runs only in the nightly. | **Accepted.** That test is rewritten with FR-003 and run locally. |
| 8 | minor | Not all `src/` edits are comment-only: `acceptance/summary_core.py:117` is a user-facing remedy, `incumbent_notice.py:95` is note text, and `next_cmd._emit_design_refusal` becomes dead | **Accepted.** All three are named in the work packages. |
| 9 | minor | Count: `answer-decision` is already declared removed, so 27 rows are added (the group plus 26 verbs) | **Accepted.** The spec's "27 verbs" means all verbs present at the base; the rows added are the 27 not yet declared. |
| 10 | minor | `removed_tests.json` has one Mission header, and the absorption ledger does not check this Mission's files, so NFR-002's "absorption-ledger check passes" proves nothing for this Mission | **Accepted.** Rows carry `work_package` plus a `mission` key, which the reader ignores. NFR-002 is restated as a check by the reviewer of the PR diff: every deleted test file or function has a row. No new gate is added (DIRECTIVE_056). |
| 11 | minor | The query-count budget must be re-derived, not re-pointed; `tests/consolidation/characterization_support.py:282` already has a test-side `refusal_codes` | **Accepted.** |
| 12 | minor | `docs/api/event-envelope.md` and `docs/development/how-to/pr-landing.md:421` describe or cite the JSON. Do not present the Read API as runnable today: AGENTS.md says it is pinned for CI conformance only. | **Accepted.** The successor is worded as "the Mission Status Read API, when it is offered, and `--json` on ordinary commands today". |
| 13 | minor | `<git-common-dir>/spec-kitty-design/` and `spec-kitty-locks/design-*.lock` stay behind in users' clones | **Accepted.** Mentioned in the upgrade note; harmless and not cleaned (no new migration). |

The reviewer checked and found sound:
- no capability is lost;
- the create-time Charter check holds on every path;
- skill retirement works for global and project installs;
- the symbol callers match the plan;
- the acceptance-mode tolerance holds;
- the packaging and lint entries are complete.

## Operator decision during implementation (2026-12-25)

- **The coverage-honesty guard is retired.**
  - WP03's deletions left two surfaces with no per-PR importer: `agent::specify_cli.acceptance` and `specify_cli.missions.plan`. Both are still tested by live CLI tests that run only in the nightly, but the shrink-only coverage-honesty guard went red on them.
  - The Operator was asked through AskUserQuestion to choose between enrolling existing tests, recording baseline debt, or writing new per-PR tests. Their answer: "Get rid of the shrink-only coverage-honesty guard (tests/ci/test_coverage_guards.py + 2 architectural guards). This is covered by Sonar."
  - WP03 therefore deletes:
    - the three guard tests;
    - `.github/ci-foreign-coverage-baseline.json`;
    - the guard's registry, routing and CI footprints;
    - the parts of `scripts/ci/coverage_guard_lib.py` used only by the guard.
  - WP07 appends an amendment note to ADR 3.x `2026-09-26-1` (CI coverage honesty), recording that the guard is retired by this decision.
  - This is scope the inventory did not foresee. The PR will name it.
- **`CONTRACT_SHAPE_PR_PATHS` is deleted, not left as an empty tuple.** Its only consumers went with the contract lane, and #7874 is closed. This follows plan.md decision 2.
