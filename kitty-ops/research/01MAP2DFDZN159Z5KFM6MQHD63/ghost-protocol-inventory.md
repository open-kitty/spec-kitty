# Operation Ghost Protocol — orchestrator-api retirement inventory

- **Unit of work:** Op `01MAP2DFDZN159Z5KFM6MQHD63` (read-only research). Profile `architect-alphonso`, chosen because this is a boundary and retirement analysis.
- **Evidence base:** `open-kitty/spec-kitty` at `8ac64c4e` (= `origin/main` on 2026-12-25) and `open-kitty/wayfinder` at `b45b2f2`.
- **Method:** a squad of four lenses, each with a loaded profile:
  - researcher: Wayfinder intent;
  - architect: code exclusivity;
  - curator: tests, CI, docs and cross-repo references;
  - reviewer: opposed, "what must stay".
- **Verification:** every claim marked ✔ was checked first-hand by grep or by reading the code. Claims marked ◇ are lens findings I did not re-check.
- **Scope:** no code was changed. Withdrawing the API is a **decision still to be recorded** (see D1).

## 0. Headline

- **What the interface is.** `orchestrator-api` is a second door onto capabilities the ordinary CLI already has.
  - It has 27 verbs and about 6.3 kLOC in `src/specify_cli/orchestrator_api/`; the contract version is `3.3.0` (`envelope.py:357` ✔).
  - The package holds almost no domain logic. It gathers shared functions into envelope-returning entry points.
- **Capabilities stay.** Implement, review, transition, accept, consolidate, decisions and `next` all have native CLI doors and survive.
- **What goes:**
  - the interface;
  - its contract and envelope machinery (`contract_gate`, `upstream_contract.json`);
  - a **second, weaker landing executor** (`consolidate-mission`: no claim gate, no rollback door);
  - a handful of API-only entry points in `consolidation/` that exist only to feed that executor;
  - the API-only `design/` authoring verbs;
  - about 50 test files, one CI job and two bundled skills.
- **Three things need care rather than deletion:**
  - the import in `upgrade/incumbent_notice.py`;
  - the design-receipt read gates in `next` and `finalize-tasks`;
  - tests that are the only coverage of retained readiness behaviour.

## 1. Consumers and consequences

- ✔ **`open-kitty/spec-kitty-orchestrator`**
  - HEAD is `55df93b`, unchanged since Crossroads recorded it.
  - It uses 8 verbs: `contract-version`, `mission-state`, `list-ready`, `resolve-workspace`, `start-implementation`, `start-review`, `transition`, `append-history` (Wayfinder `research/operation-crossroads-2026-12/orchestration.md:494-500`).
  - Its contract floor is 1.3.0 with no ceiling. Its `merge_mission` already calls a verb that no longer exists.
  - Being archived per the portfolio review, so it simply stops working.
- ✔ **`open-kitty/spec-kitty-mcp`** — a second consumer, not named in the commission.
  - Its Zig MCP tools shell out to the same 8 verbs (`src/tools.zig:1116-1181`, `src/mcp.zig:420-615`).
  - Last commit is `a6bdf6b`, 2026-08-22, so it looks dormant.
  - Retirement breaks its tools (→ D2).
- ◇ **Mentions only, not callers:**
  - `spec-kitty-events` (`WriteRefusalCode.yaml`, the frozen writers/readers doc);
  - `open-packs` (the core glossary, a `branded-deliverable` tactic);
  - `spec-kitty-analyzer` (`patterns.go`);
  - `doc-kitty` ADR 0082;
  - `spec-kitty-charter` (a fixture copy of the glossary);
  - `spec-kitty/gapdb` and `spec-kitty/spec-kitty-design`.
- ◇ **Consumers that do not use it:**
  - mission-ui and Pack Composer are recorded as consumers of the Mission Status Read API or Charter, not orchestrator-api (Wayfinder `plans/open-decisions.md:1179,1195`).
  - Code search did not surface mission-ui at all; private repositories are unverified.
- ◇ **Recorded intended client:** ADR 4.x `2026-10-07-2` (:14, :22) names "Gokitty3's amended Orchestrator 2 contract" as a client of the design-phase verbs. Its current existence is unverified (→ D4).
- **Behavioural consequence for ordinary users: none.** No ordinary-CLI path imports the package, with one exception, `incumbent_notice` (§2 R1).
  - `next`, Charter (`core/charter_provider.py`, `governance_provider.py`) and the Events produce seam (`status/adapters.py`) have no import of `orchestrator_api` ✔. Only comments mention it.

## 2. Inventory

### Remove (exclusive to the API) ✔ unless marked

| Item | Evidence |
|---|---|
| Package `src/specify_cli/orchestrator_api/` (13 modules) | registered at `cli/commands/__init__.py:334-337,481,536` |
| `core/contract_gate.py` and `core/upstream_contract.json` | Every `validate_outbound_payload` / `is_allowed_error_code` caller is in the package. The JSON's other sections (`envelope`, `payload`, `body_sync`, `tracker_bind`) have no reader: residue of sync and tracker |
| `consolidation/entry_preflight.py:271-273` `pre_mutation_safety_preflight` | Public alias "for callers outside … (`orchestrator_api`)"; the private function stays |
| `consolidation/reconciliation_bound.py:598` `approved_bound_refusal`, plus its re-export at `reconciliation.py:166` | Docstring :610 names `consolidate-mission` "the one other caller"; `consolidate` runs `_approved_bound_verdict` inside the claim |
| `consolidation/approved_bound.py:359` `refusal_codes` | sole caller is the API |
| `consolidation/preflight_retarget.py:351` `persisted_retarget_refusal` | sole caller is the API |
| `consolidation/reconciliation_other_mission.py:195,226`, the claim-free form | sole caller is the API ◇ (the `mission_branch` field at :51 is set only here; rendering reads it at `reconciliation_rendering.py:80`) |
| `consolidation/executor.py:1066,1096,1139`, parameter `origin_gated` | only the API passes True |
| `design/authoring.py` `read_artifact`/`submit_artifacts`, `design/context.py` `build_design_context`/`record_interview_answers`, `design/receipts.enable_authoring` | only API callers (but see R3 and D3) |
| `status.planned_claim_release_delta` | re-exported; no non-API caller |
| `compat/safety_modes.py:116-209` verb sets, predicate and registration; `migration/gate.py:68-71` special case | API-only |
| Error codes and data keys | 22 codes appear in `src/` only inside the API (e.g. `PREFLIGHT_FAILED`, `MISSION_NOT_READY`, `POLICY_METADATA_REQUIRED`, `CONTRACT_VERSION_MISMATCH`, `INVALID_ORIGIN_FLOW`) ◇. The data keys `preflight_error_code(s)` and `teardown_error_code` are produced only in the package ✔ |
| Skills `assets/skills/spec-kitty-orchestrator-api-operator/`, `spk-integrate-orchestrator-api/`, their rows in `assets/skills/README.md` and `spk-skill-map.md` | Retire through the retired-skill path (`tests/specify_cli/skills/test_retired_skill_completeness.py`) so `upgrade` removes the installed copies ◇ |
| Tests: `tests/orchestrator_api/` (24), `tests/specify_cli/orchestrator_api/` (24), `tests/contract/test_orchestrator_api.py` and its conftest fixture (:63), `tests/ci/test_orchestrator_api_contract_routing.py`, `tests/architectural/test_orchestrator_api_per_pr_claim.py`, `tests/docs/test_orchestrator_api_verb_doc_presence.py`, `tests/_support/orchestrator_experimental.py`, the four `tests/agent/` envelope and integration files | ◇; record the deletions in `tests/architectural/data/removed_tests.json`. Exceptions to keep are in R4 |
| CI: the `tests-orchestrator-api-contract` job and the `orchestrator_api_contract` filter | `ci-router.yml:130-131,295-319,1812-1839`, aggregate needs :1990 ✔. Also `gate_selection.CONTRACT_SHAPE_PR_PATHS` (`scripts/ci/gate_selection.py:1218-1223`) ◇ |
| Docs | `docs/api/orchestrator-api.md`; how-to guides `build-custom-orchestrator.md`, `run-external-orchestrator.md`; `tutorials/orchestrator-quickstart.md` ◇ |

### Retain (shared capability that the API merely invokes) ✔/◇

- **Lane allocation and claim:**
  - `worktree_allocator.allocate_lane_worktree` and `predict_lane_worktree`;
  - `implement_support.resolve_claim_ancestry_gate`, `refresh_reused_lane_context`, `_ensure_repo_root_checkout_available`;
  - `claim_base.record_claim_base`, `lane_tip.record_tip_for_wp`, `for_review_gate.*`.
- **Status writes:** `emit_status_transition(_transactional)` and `BookkeepingTransaction.preflight_refusal` (CLI path via `consolidation/preflight.py:1338`).
- **Consolidation and recovery:**
  - `run_origin_gate`, `entry_preflight.merge_record_may_exist` (`origin_gate.py:86`);
  - `done_bookkeeping.*`, `lane_cleanup.*`, `pre_landing_window`, `integrate_mission_into_target` / `consolidate_lane_into_mission`;
  - `wp_evidence.mission_evidence_report`, `cross_mission_scope.landing_refusal`, `resolve_merge_retention`.
- **Acceptance:** `acceptance.collect_feature_summary` and `_stamp_acceptance_record`.
- **Decisions:** `decisions.service.*`, shared with `cli/commands/decision.py`.
- **Runtime:** `runtime_bridge.decide_next` (`next`), `dependency_readiness_for_wp`.
- **Already extracted from the API, and correctly placed:** `runtime/next/next_invocation_lifecycle.py` and `missions/_read_path_resolver.py:782,1105`. Only their docstrings change.
- **`git/commit_helpers.py:53` `SafeCommitBackstopError`:** still caught by `safe_commit_cmd.py`. Only its "kept for the contract test" rationale goes.

### Adjust (relocate, rewrite or prune)

- **R1. `upgrade/incumbent_notice.py:44,95-99`** ✔ imports `CONTRACT_VERSION` for release-note text.
  - Deleting `envelope.py` breaks `spec-kitty upgrade` at import.
  - Rewrite the note to say the interface is withdrawn. Do not relocate the constant.
- **R2. `cli/commands/consolidate.py:152-161`** ✔ re-exports `_mark_wp_merged_done` and friends "so orchestrator_api … import unchanged".
  - Repoint the importing tests at `consolidation/done_bookkeeping`, then drop the re-export.
- **R3. Design-receipt read gates** ✔:
  - `next_cmd.py:190-196` → `design/validation.api_authoring_completion_gate`;
  - `agent/mission_finalize.py:65,1188-1200` → `native_finalization_scope`.
  - They gate only Missions authored through the API: the receipts live in `<git-common-dir>/spec-kitty-design/<sha>.{enabled,json}` (`design/receipts.py:39-42`), per clone and uncommitted.
  - After retirement no new receipt can be created. Keep the read side as inert legacy, or remove it (→ D3).
- **R4. Tests that are the only coverage of retained behaviour** — rewrite them against the CLI and keep them:
  - `tests/orchestrator_api/test_accept_readiness_of_api_claimed_and_descoped_missions.py`: `collect_feature_summary` over claim rows with no `agent` key (#5781) and WPs canceled before any claim (#5818). Repositories already hold those row shapes ◇.
  - The CLI half of `test_api_claim_sidecar_5781.py`.
  - Move the `approved_bound_refusal` tests (`tests/consolidation/test_approved_bound.py`, `test_lane_approval_windows.py`, `test_lane_window_query_count.py`, `test_reconciliation.py`) onto `build_approved_wp_set` / `_approved_bound_verdict` before deleting the wrapper.
  - `tests/status/test_optional_lamport_clock_consumers.py:193-194` uses `contract_gate` to check that the decisions model's `event_lamport` is optional. Keep that property and check it directly.
  - The decision-verb error-code tests under `tests/specify_cli/orchestrator_api/`: check them against `tests/specify_cli/cli/commands/test_decision.py` ◇.
- **R5. Dual-door test cases.** Drop the orchestrator arm; the CLI arm remains ◇. Affected:
  - `tests/consolidation` (`test_lane_cleanup_auto_rebase_6736.py:403,411`, `test_single_rollback_authority.py:64` `_LANE_MERGE_CALLERS`, `test_lane_cleanup_module.py:96`);
  - `tests/terminus` (3 files);
  - `tests/integration` (3 files; SC-008 needs another writer as evidence);
  - `tests/status/test_forced_rewind_door_parity.py`, which collapses to one door;
  - `tests/lanes` (3 files);
  - `tests/contract` (`test_machine_facing_canonical_fields.py` and two others);
  - `tests/cli_gate`;
  - the architectural gates (`test_evidence_gates_check_origin.py`, `test_destructive_op_routing.py`, `test_no_unsandboxed_agent_dispatch.py`; the last imports `BANNED_FLAGS` from `envelope.py`, so it needs a new home ✔);
  - `tests/architectural/data/cli_tree_base.json` and `delivered_surface_base.json`.
- **R6. `lanes/worktree_allocator.py:950-990` `_backfill_context_if_missing`.**
  - Justified at :982 by the API path that bypasses `create_lane_workspace`, but its docstring also names crash recovery.
  - **Keep** unless a recovery case is shown not to need it. Prune the API rationale from the docstrings at :207, :250, :736, :956 and :1209.
- **R7. Acceptance mode `"orchestrator"`** (`orchestrator_api/consolidation.py:1132` ✔). Existing `meta.json` histories may carry it, so readers must keep tolerating it.
- **R8. Packaging and config** ◇:
  - `pyproject.toml:58,433,489,586` (:586 is an already-stale `--ignore`) and `:633`;
  - `.github/ci-module-registry.yml` (roots in 6 rows, the out-of-matrix entry at :984);
  - `pytest.ini:84`;
  - `src/specify_cli/_completion_manifest.json`, `.contextive/orchestration.yml`.
- **R9. Prose:**
  - **CLAUDE.md / AGENTS.md:** 7 passages, all under "Consolidation & Preflight Patterns": evidence gates, forward ref CAS, declared dependency ref, approved claim bound, work-package windows, owned-file evidence, rollback authority. Each carries API residuals that can be deleted.
  - **Docs:** `docs/api/cli-commands.md` and about 20 guide and architecture pages ◇.
  - **User-facing hint:** `acceptance/summary_core.py:118` ("`--actor <name>` for orchestrator-api").
  - **Comment-only mentions** in `decisions/*`, `acceptance/*`, `lanes/*`, `status/*`, `origin_freshness.py`, `meta_keys.py:42`, `core/paths.py:941`, `mission_runtime/landing.py:56`.
  - **Historical, left as is:** `docs/reports`, `docs/archive`, `kitty-specs` (198 Missions), release notes.

## 3. Compensating machinery that disappears with the door

These exist only because `consolidate-mission` / `accept-mission` form a second landing executor without the claim gate, rollback door or merge lock that `consolidate` has:

- **The up-front approved-bound check and its CLI-only attestation note.** `_refuse_post_approval_lane_content` → `approved_bound_refusal` (ADR 4.x `2026-10-04-5` :81, :105, :165, :179, :534).
- **The duplicated bookkeeping preflight in `_execute_lane_merge`.** The "no rollback door" residuals in ADR 3.x `2026-09-19-1` (:283-292, :567, :674) and ADR 4.x `2026-11-06-1:277` ◇.
- **Envelope extensions:**
  - `PREFLIGHT_FAILED` with `data.preflight_error_code(s)`;
  - `data.teardown_error_code` (comment at `consolidation/_constants.py:46`);
  - the missing `window_gaps` noted in CLAUDE.md.
- **Contract versioning.** The ledger drifted from 1.35 to 1.40 to 2.0.0, with two breaks sharing 2.0.0, and stands at 3.3.0 now (Wayfinder Clockwork `archaeology/orchestrator.md:96-97,126,261`).
  - Also: the `orchestrator_api_contract` CI lane (#7870) and the `contract_gate` allow-lists.
- **The door-parity tests** (forced-rewind, for-review gate, claim-base) and the caller-independence tests (#4889) that exist because there were two doors.

The capital these hold is not lost. The behaviours they protect are enforced on the `consolidate` claim and gate path, and §2 R4/R5 keep their CLI tests.

## 4. Recoverable architectural capital

- **Shared seams the API forced out of the CLI**, now correct and to be kept:
  - `next_invocation_lifecycle`;
  - `_read_path_resolver`;
  - `entry_preflight` / `origin_gate` as reusable gates;
  - `done_bookkeeping`, `lane_cleanup`;
  - `cross_mission_scope.landing_refusal`.
- **Requirement-level knowledge** in the API's refusal catalogue: readiness of descoped and API-claimed WPs (#5781, #5818), claim-base and caller independence. Carry it into the CLI tests (R4), not the codes.
- **Wayfinder's "kept whichever option"** list (Crossroads `orchestration.md:640-665`) still stands:
  - legality including review independence at landing;
  - the in-lock dependency guard (#8382);
  - claim exclusivity;
  - recording performer identity distinct from coordinator identity.
- **One item would be dropped, not kept:** "A programmatic surface for external drivers … that versions honestly". Its future answer, if a consumer asks, is the Mission Status Read API (ADR 4.x `2026-10-01-2`) plus `--json` on ordinary commands (`agent tasks status --json`, `next --json`), not a new write API (→ D1).
- **Contract and golden fixtures** in `spec-kitty-orchestrator`'s `tests/conformance/` record the 1.x verb semantics if archaeology is ever needed. Archiving preserves them.

## 5. Coordination with the Core rebuild (S1 owner, session `…3Ai76…`, answer read back)

- **S1 (WP execution and legality, in final review):** touches no file in `orchestrator_api/`.
  - It changes the shared `emit_status_transition`, `wp_state` and `runtime_bridge*` that the API calls, and keeps their public names and signatures.
- **S1b (authored state names, Events 13):** would otherwise have to de-nine-lane `wp_lifecycle` / `commands`. Retiring the API first removes that work.
- **S4 (consolidation and acceptance from facts):** would otherwise keep `consolidate-mission` / `accept-mission` in step. Retiring the API first removes that coupling.
- **Sequencing: retire after S1 merges** (to avoid conflicts in shared status and runtime files) **and before S1b and S4 start.**

## 6. Proposed mainline remediation slices

Each slice is one PR to `main`. Slice A depends on S1 merging.

- **A — Withdraw the interface (one atomic slice).** This is the coherent minimum.
  - Delete the package and its registration, the `safety_modes` / `migration/gate` special cases, `contract_gate` + `upstream_contract.json`, and the API-only tests and CI job.
  - Rewrite `incumbent_notice` (R1).
  - Do R4 first, inside the slice, so no retained behaviour loses coverage.
  - Update the CLI-tree baselines and `removed_tests.json`, and add a `.breaking` changelog fragment.
  - Retire the two skills through the retired-skill path (an upgrade migration removes installed copies; never edit a shipped migration).
- **B — Collapse the compensating machinery in `consolidation/`.**
  - Remove the API-only entry points (`pre_mutation_safety_preflight`, `approved_bound_refusal`, `refusal_codes`, `persisted_retarget_refusal`, the claim-free other-mission form) and `origin_gated`.
  - Drop the `consolidate.py` re-export (R2) and the dual-door test arms (R5).
  - Could fold into A; kept separate so S4's owner can review it.
- **C — Design-phase residue** (after D3): remove or freeze the `design/` authoring and context write side and the receipt gates (R3). Move the design test helpers out of `tests/specify_cli/orchestrator_api/`.
- **D — Prose and records:**
  - CLAUDE.md / AGENTS.md (7 passages) and the `docs/api`, how-to and architecture pages;
  - an ADR (or amendments) recording the withdrawal, with amendments or supersession for ADR 4.x `2026-10-01-2` (the `mission-state` / `list-ready` re-point promise), `2026-10-07-2` (its client is an external orchestrator: supersede it), `2026-10-04-5`, `2026-10-06-3`, 3.x `2026-09-19-1`;
  - comment-only mentions.
- **E — Tracker:**
  - **Close as moot:** #8544 (the `charter` origin flow: moot ✔), #5231 (Orchestrator API contract epic), #7407, #8408, #3859, #7251, #5722, #6299, #5782, #6293, #5815.
  - **Drop the API leg from:** #6298, #5735, #7361, #5750, #4802, #5721, #7526.
  - ◇ The list comes from the issue search; each issue still needs a read before closing.
- **Outside Core (not this repository):**
  - Wayfinder records the decision (`open-decisions.md:1358-1385`, Q9 row :984) and notes it against `observed-implementation.md:164,182`, `arrangement-statements.md:134` and Crossroads capital-inventory asset 16/36/37, without editing the findings.
  - Glossary entries in `open-packs` and `spec-kitty-events` `WriteRefusalCode.yaml` are reviewed by their owners.

## 7. Decisions needed from the Operator

- **D1. Record the withdrawal as a decision.**
  - Wayfinder keeps "whether the incumbent's machine interface is a commitment of the 4.x line" **Deferred**, and that entry "retains or retires nothing" (`open-decisions.md:1358-1385` ✔).
  - The withdrawal answers it and drops Crossroads' kept item "a programmatic surface … that versions honestly".
  - Who records it (the Architect in Wayfinder, a Core ADR, or both), and is a later read-only interface the stated successor?
- **D2. `spec-kitty-mcp`** is a second consumer and dormant since August. Is it archived with the Orchestrator, or does it need repointing before slice A?
- **D3. Design-phase authoring.** The verbs `artifact-submit`, `design-context`, `interview-record` and the `specify` / `plan` / `tasks` design phase had no native entry point.
  - Retire that capability with the door? Then: drop or keep inert the receipt gates in `next` and `finalize-tasks` for clones holding receipts.
  - Note: `build_design_context` is also the only entry of the "design-context reads the definition create would record" Charter-consumption check (`tests/specify_cli/cli/commands/test_governed_mission_type_surfaces.py:260-417` ◇). Keep that guarantee at `agent mission create`, or withdraw it?
- **D4. Gokitty3 / "Orchestrator 2".** ADR 4.x `2026-10-07-2` names it as an intended client. Confirm that it is no longer a consumer.
- **D5. Sequencing:** slice A after S1 merges and before S1b and S4 (the rebuild owner's preference). Confirm.

### Operator answers (asked with AskUserQuestion in this session, 2026-12-25)

- **D1:** record the withdrawal in both places. The Architect closes the Wayfinder entry, and a Core ADR records the withdrawal and supersedes ADR 4.x `2026-10-07-2`.
- **D2:** archive `spec-kitty-mcp` together with the Orchestrator. Retirement breaking it is accepted.
- **D3:** retire the design-authoring capability **and** the receipt gates in one go. API-authored Missions lose that provenance check. Slice C removes `api_authoring_completion_gate` and `native_finalization_scope` along with the write side.
  - **Design-context Charter check** (`test_governed_mission_type_surfaces.py:260-417`): it moves to `agent mission create` (Operator answer, 2026-12-25). Slice C re-homes the guarantee that the design context reads the definition `create` would record, and its test, onto `agent mission create` before removing `build_design_context`.
- **D4/D5:** slice A follows S1's merge and precedes S1b and S4. "Orchestrator 2" is treated as not a live client.

## 8. Not verified

- Line-level proof that every dropped dual-door case has an equivalent CLI-arm assertion. This was inferred from test structure; slice A must show it.
- The `tests/agent/test_orchestrator_*` subprocess tests: do they drive the API or a host orchestrator?
- Private repositories, and whether code search indexes them.
- The full list of the 22 API-only error codes (◇, by grep of literals).
- The contents of the baseline JSONs (`delivered_surface_base.json`, `ci_topology_census.json`, `coverage_breadth_baseline.json`) beyond their hit counts.
- Each of the issues in E: identified by search, not read.
