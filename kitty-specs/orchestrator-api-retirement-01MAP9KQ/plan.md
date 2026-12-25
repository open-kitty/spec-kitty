# Implementation Plan: Retire the orchestrator-api interface (Operation Ghost Protocol)

**Branch**: `kitty/mission-orchestrator-api-retirement-01MAP9KQ` | **Date**: 2026-12-25 | **Spec**: [spec.md](spec.md)
**Input**: Mission specification from `kitty-specs/orchestrator-api-retirement-01MAP9KQ/spec.md`; evidence in [research.md](research.md) and [`research/verification-2026-12-25.md`](research/verification-2026-12-25.md)

## Summary

Delete the `orchestrator-api` door and everything that exists only because of it:
- the package;
- `contract_gate` and `upstream_contract.json`;
- the API-only consolidation entry points;
- design authoring and its receipt gates;
- its tests, CI lane and skills.

Every capability it reached stays on the ordinary CLI.

The approach is **coverage first, then delete, then reconcile**:
1. Re-home the tests that are the only coverage of retained behaviour onto the CLI or the owning module, while the API still exists. This lets each rewritten test be checked against today's code.
2. Delete the interface in one step, with the registrations, gates, baselines and CI that name it.
3. Collapse the consolidation and design residue that the deletion leaves without a caller.
4. Bring the records (ADR, charter, AGENTS.md, docs, comments, changelog) in line.

Nothing is relocated to keep a deleted contract alive. That means no relocated `CONTRACT_VERSION`, no shim and no compatibility layer (C-001).

## Technical Context

**Language/Version**: Python 3.11+ (`src/specify_cli`, `src/runtime`); YAML and JSON for CI and baselines
**Primary Dependencies**: typer and click (command tree), pytest, ruff, mypy
**Storage**: files only. That covers status logs, `meta.json`, the architectural JSON baselines, `removed_tests.json`, `removed_commands_post_t001.json` and `_completion_manifest.json`.
**Testing**: run, per the charter's test policy:
- `make test-fast`;
- every test file of every touched module;
- the full directory of each owning subsystem (`tests/consolidation`, `tests/status`, `tests/lanes`, `tests/specify_cli/design` until it is removed, `tests/specify_cli/upgrade`, `tests/specify_cli/skills`, `tests/ci`, `tests/contract`, `tests/cli_gate`);
- the named architectural gate files each change implicates.

Never the bare `tests/architectural/` directory (`NO_FULL_HEAVY_SUITES_IN_MISSION`).
**Target Platform**: the `spec-kitty` CLI on Linux, macOS and Windows
**Project Type**: single project
**Performance Goals**: N/A (removal only)
**Constraints**: C-001..C-006 in the spec. No source change before S1 (#8565) merges. Shipped migrations are never edited.
**Scale/Scope**:
- about 13 source modules deleted plus the `design/` package (7 modules);
- about 60 source files with comment-only edits;
- about 90 test files deleted, and about 50 edited for dual-door arms, path lists or setup;
- CI: 3 files and 3 generated baselines;
- docs: 4 pages deleted and about 35 edited;
- 1 new ADR, 1 charter line, AGENTS.md (7 passages).

## Charter Check

| Charter rule | How this plan meets it |
|---|---|
| Single canonical authority | It removes a second landing executor and a second contract allow-list. The one consolidation executor and its claim gate remain the authority. |
| Purpose before proxy (DIRECTIVE_056) | Tests that only checked that the API agreed with the CLI are retired, not ported. Tests of retained behaviour are re-expressed on the production path (`build_approved_wp_set`, `collect_feature_summary`, real-CLI `agent mission create`). No production symbol is kept only so that tests have something to call (`refusal_codes`, `SafeCommitBackstopError`). |
| Architectural gate discipline (SO #5) | Gates whose guarantee was "both doors agree" are retired with the second door. The origin-gate bypass-site pin and the agent-dispatch flag pin keep their guarantee, with the API row dropped and the flag list inlined. |
| Test remediation (SO #4) | Each rewritten test is shown to fail when the behaviour it covers is broken, using a same-fixture positive control (FR-007). |
| No full heavy suites in mission work | Only targeted files, owning-subsystem directories and named architectural gates are run. CI owns the rest. |
| Git and workflow discipline (SO #7) | One draft PR to the Core lander. The Operator merges. |
| Mission hygiene (SO #8) | Issue-matrix rows for #8569 and for the moot issues; implementer and reviewer roles kept distinct. |
| Never edit a shipped migration | Installed skills are retired through `RETIRED_CANONICAL_SKILL_NAMES` and the managed installer, not through a new or edited migration. |
| Terminology canon | New prose says "Mission", and "consolidate", not "merge". `tests/architectural/test_no_legacy_terminology.py` runs on prose changes. |
| Allowlist policy | Allow-list entries naming deleted paths are removed, not left stale (`_gate_coverage.py`, `test_destructive_op_routing.py`, `test_tid251_enforcement.py` and others). |
| Amendment process | The charter's line 700 changes by PR, by the Operator's decision of 2026-12-25. It takes effect on merge. |

No violations, so Complexity Tracking is empty.

## Project Structure

### Documentation (this mission)

```
kitty-specs/orchestrator-api-retirement-01MAP9KQ/
├── spec.md
├── plan.md
├── research.md
├── research/
│   ├── ghost-protocol-inventory.md
│   └── verification-2026-12-25.md
├── checklists/requirements.md
└── tasks.md, tasks/            # /spec-kitty.tasks
```

`data-model.md`, `contracts/` and `quickstart.md` are not produced, for these reasons:
- the Mission adds no entity and no external interface; it removes one;
- the removal is documented in the new ADR and the `.breaking` changelog fragment;
- the withdrawn contract's last state stays readable in git history and in `spec-kitty-orchestrator`'s archived conformance fixtures.

### Source Code (repository root)

```
src/specify_cli/
├── orchestrator_api/                     # deleted
├── design/                               # deleted
├── core/contract_gate.py, upstream_contract.json   # deleted
├── cli/commands/__init__.py              # registration and :36 exception removed
├── cli/commands/next_cmd.py              # receipt gate removed
├── cli/commands/agent/mission_finalize.py# receipt scope removed
├── cli/commands/consolidate.py           # R2 re-exports removed
├── cli/commands/safe_commit_cmd.py       # backstop catch removed
├── compat/safety_modes.py, migration/gate.py       # special cases removed
├── consolidation/{entry_preflight,reconciliation,reconciliation_bound,approved_bound,
│                 preflight_retarget,reconciliation_other_mission,reconciliation_rendering,
│                 executor,phase_teardown}.py      # API-only entry points removed
├── git/commit_helpers.py                 # SafeCommitBackstopError, UnexpectedStagedPath removed
├── missions/archive_reclaim.py           # backstop catch removed
├── status/claim_release.py, status/__init__.py     # planned_claim_release_delta removed
├── skills/retired.py                     # two names added
├── upgrade/incumbent_notice.py           # notice rewritten, import removed
├── assets/skills/{spec-kitty-orchestrator-api-operator,spk-integrate-orchestrator-api}/  # deleted
├── assets/skills/README.md, spk-meta-skill-map/references/spk-skill-map.md
├── .contextive/orchestration.yml
├── _completion_manifest.json             # regenerated
└── (about 60 files)                      # comment and docstring edits only
tests/                                     # see the concerns below
.github/workflows/ci-router.yml, .github/ci-module-registry.yml, .github/ci-shard-timings.json
scripts/ci/gate_selection.py, scripts/canonical_producer_lint_baseline.txt
pyproject.toml, ruff.toml
docs/adr/4.x/<new ADR>, docs/api, docs/guides, docs/architecture, docs/context, site/
.kittify/charter/charter.md (line 700), AGENTS.md (CLAUDE.md is a symlink to it)
docs/changelog/unreleased/<id>.breaking.md
```

**Structure Decision**: one project, existing layout. The Mission adds no module apart from the new ADR and changelog fragment.

## Key design decisions

1. **Coverage before deletion (FR-007).** The rewritten retained-behaviour tests land while the API still exists, so each can be checked against unchanged production code.
   - **Readiness (#5781, #5818).** Re-expressed in `tests/specify_cli/acceptance/` on `collect_feature_summary(strict_metadata=True)`. Each fixture is seeded with `emit_status_transition` in the API's row shape. The synthetic-cancellation case is the paired negative.
   - **Approved bound.** `test_approved_bound.py:809`, `test_lane_window_query_count.py`, `test_reconciliation.py:3457-3474` and `test_lane_approval_windows.py:674-712` are re-expressed on `reconciliation.build_approved_wp_set`, the claim path `consolidate` runs. A test that only asserted that the wrapper agreed with the claim is retired.
   - **`refusal_codes` callers in tests.** They assert codes from the refusal objects directly, or through a helper in `tests/consolidation/`, not through a production function.
   - **Decisions model.** `event_lamport` is checked as optional directly against the decisions model or its JSON shape, without `contract_gate`. `docs/development/reference/optional-lamport-clock-consumers.md:69` changes with it.
   - **Query-count budget.** `test_lane_window_query_count.py` is re-derived for the claim path, not re-pointed (review finding 11).
   - **Test-side `refusal_codes`.** Reuse `tests/consolidation/characterization_support.py`'s helper.
   - **Real-CLI create test (FR-006).** `agent mission create` refuses `MISSION_DEFINITION_ID_MISMATCH` and creates nothing; the paired fixture is served correctly and creates the Mission. It lives with the governed-create tests. The digest and unavailable arms are already covered (research decision 7).
   - **Fixtures that only set up through the API.** `test_lane_worktree_status_shadow.py` and `test_for_review_gate_parity.py` set up through host `agent action implement`.
2. **One deletion step for the interface (FR-001/002/003/008/009).** These are deleted together so no intermediate commit leaves a dangling import:
   - the package, its registration (including `__init__.py:36`), `compat/safety_modes.py`, `migration/gate.py`, `contract_gate` + `upstream_contract.json`, and `docs/contracts/upstream-3.0.0-shape.json`;
   - the rewritten `incumbent_notice`;
   - the API-only test files and `_support/orchestrator_experimental.py` with its plugin registration;
   - the CI lane and `gate_selection.CONTRACT_SHAPE_PR_PATHS` with its routing test;
   - the module-registry rows, packaging and ruff entries;
   - the skill retirement: `retired.py`, the `base_capture.py` `RULED_RETIREMENTS` rows, `declared_diffs.json`, `install_hashes.json`, `delivered_surface_base.json`, the skill-pack sets, and the long-path tests that pointed at the operator skill.

   In the same step:
   - **Contract conftest.** The import-time loader in `tests/contract/conftest.py` and its contract fixtures go; `pytest_terminal_summary` stays (review finding 1).
   - **Consumer census.** `.github/ci-consumer-census.json` is regenerated (`scripts/ci/consumer_census.py --write`), and `core_misc` leaves `GROUP_MODULE_FANOUT["cli_lifecycle"]` (review finding 4).
   - **Nightly lane.** `ci-nightly.yml:729` and `_interpreter_shard_roster.py` drop the API test directories.
   - **User-facing strings.** `acceptance/summary_core.py:117`'s remedy names only the host flag.
   - **Removed commands.** The 27 paths not yet declared (the group plus 26 verbs; `answer-decision` is already there) go into `removed_commands_post_t001.json`. `cli_tree_base.json` stays pinned.
   - **Generated files.** `_completion_manifest.json`, `.github/ci-shard-timings.json`, `ci_topology_census.json`, `ci_retirement_scrub.json` and `coverage_breadth_baseline.json` are regenerated by their own scripts, not hand-edited, where a generator exists. Where none exists, the rows are edited and the PR says so.
   - **Contract fixture.** `tests/contract/fixtures/mission_write_refusal_parity.yaml` re-attributes the four refusal codes to their remaining origin.
3. **Consolidation collapse (FR-004, FR-012).**
   - **Removed** with their re-export and `__all__` entries:
     - `pre_mutation_safety_preflight` (alias);
     - `approved_bound_refusal`;
     - `refusal_codes`;
     - `persisted_retarget_refusal`;
     - `other_mission_status_changes_by_carrier` and `_other_mission_status_changes_on_refs`.
   - **`mission_branch` field.** Removed with them; the rendering keeps its `mission_branch_name(slug)` source.
   - **`origin_gated`.** Removed from `_run_lane_based_consolidation`, and `test_evidence_gates_check_origin.py:384` loses its API row.
   - **R2 re-exports.** Dropped from `cli/commands/consolidate.py`. Importing tests are repointed at `consolidation/done_bookkeeping`, and the compat-surface pin in `test_merge_compat_surface.py` loses the six names.
   - **Backstop errors.** `SafeCommitBackstopError`, `UnexpectedStagedPath` and their three catch sites are removed.
   - **Dual-door tests.** The API arms are dropped. The CLI arm of each stays. Where an arm was the only evidence of a second writer (SC-008), the test keeps a non-API second writer.
4. **Design retirement (FR-005, FR-006).**
   - **Deleted:** `src/specify_cli/design/`, `next_cmd._api_authoring_completion_gate`, `mission_finalize._enter_api_authored_finalize_scope` (with the scope's `confirm`), `tests/specify_cli/design/`, `tests/specify_cli/cli/commands/test_next_api_authoring_gate.py`, and the four `build_design_context` tests in `test_governed_mission_type_surfaces.py`.
   - **Kept:** the create-time check, whose CLI test lands in step 1.
   - **Also deleted** (adversarial review findings 2 and 3): `status/design.py` and its re-exports, the `test_status_read_single_door.py` allow-list row and `_DRIFT`, the `FIXED_NAME_PLACEMENTS` row in `test_anchor_lock_path_single_owner.py`, the design rows in the module registry, router and scrub files, and the dead `next_cmd._emit_design_refusal`.
5. **`status/` touch (reported to the S1 owner).** `planned_claim_release_delta` and its re-export are deleted, along with comment-only lines. S1's files are re-read after its merge before any edit.
6. **Records (FR-010, FR-011, FR-013).**
   - **New ADR.** A new ADR under `docs/adr/4.x/` records the withdrawal, its reasons, the successor for programmatic readers (the Mission Status Read API plus `--json`) and what was kept. It supersedes `2026-10-07-2`.
   - **Existing ADRs.** `2026-10-07-2` gets a `Status: Superseded by` line. `2026-10-01-2`, `2026-10-04-5`, `2026-10-06-3` and 3.x `2026-09-19-1` get dated amendment notes that their orchestrator-api parts are withdrawn. Their bodies are not rewritten.
   - **AGENTS.md.** Its 7 passages lose their API residuals.
   - **Docs.**
     - The four dedicated pages are deleted, with `site/moves.yaml` and redirect entries.
     - Incoming links and indexes are fixed.
     - About 35 live pages are edited.
     - `docs/api/cli-commands.md`'s generated block is regenerated.
     - `page-inventory.yaml` and `docs-retrieval-index.yaml` are left to the post-merge bot.
   - **Charter line 700** states the rule itself.
   - **Changelog.** A `.breaking` fragment (and a `.upgrade-notes` fragment if the convention asks for one).
   - **Comments.** Comment-only mentions in `src/` are rewritten or removed.
7. **Not a bulk edit.** See the checklist, note 2. The removed-command scan guards `src/`. The terminology and docs gates guard prose.

## Work package shape (after the adversarial review)

The opposed review (research.md, finding 5) showed two couplings. Deleting the package breaks `tests/specify_cli/design/*`, the origin-gate pin, the rollback-authority set and two terminus files at import. The package also imports `design/`. Each work package must leave the branch green, so:

1. **Re-home coverage.** IC-01, while the API still exists.
2. **Retire the two skills.** Part of IC-02. It is separable: once the commands are declared removed, the removed-command scan refuses skill text that names them, so the skills must go first or in the same step.
3. **Withdraw the interface and design authoring together.** IC-02 and IC-04 in one step, with every test, gate, CI and baseline edit the deletion forces. This includes the dual-door arms that import the package, and the pins of API call sites in `test_evidence_gates_check_origin.py` and `test_single_rollback_authority.py`.
4. **Collapse consolidation.** IC-03, source only, plus the tests of the removed symbols. No test imports the package any more by then.
5. **Records and prose.** IC-05.

## Implementation Concern Map

### IC-01 — Re-home sole-covered behaviour

- **Purpose**: Keep a passing, non-vacuous test for every retained behaviour that is tested only through the API today, before anything is deleted.
- **Relevant requirements**: FR-006, FR-007, NFR-002
- **Affected surfaces**:
  - `tests/specify_cli/acceptance/`
  - `tests/consolidation/{test_approved_bound,test_lane_window_query_count,test_reconciliation,test_lane_approval_windows,test_resolution_merge_unreviewed,test_write_branch_bound}.py`
  - `tests/terminus/test_approved_lane_resolution_route.py`
  - `tests/status/test_optional_lamport_clock_consumers.py`
  - `docs/development/reference/optional-lamport-clock-consumers.md`
  - `tests/core/test_governed_mission_create.py` or `tests/integration/`
  - `tests/specify_cli/missions/test_lane_worktree_status_shadow.py`
  - `tests/specify_cli/lanes/test_for_review_gate_parity.py`
- **Sequencing/depends-on**: none (it is the first concern)
- **Risks**: A rewritten test could pass vacuously. Each one carries a same-fixture negative, and each is run against today's code.

### IC-02 — Withdraw the interface

- **Purpose**: Remove the command group, its contract machinery, its tests, CI lane, skills and baselines in one coherent step.
- **Relevant requirements**: FR-001, FR-002, FR-003, FR-008, FR-009, FR-013, NFR-002, C-001, C-005
- **Affected surfaces**: listed in decision 2.
- **Sequencing/depends-on**: IC-01
- **Risks**:
  - Generated baselines drift if they are hand-edited; use their generators.
  - `delivered_surface_base.json` and the install hashes are pinned, so the retirement must go through `base_capture`'s ruled path.
  - The removed-command scan catches leftover prose under `src/`.

### IC-03 — Collapse the consolidation residue

- **Purpose**: Leave `consolidation/` with one executor and no entry point whose only caller was the API.
- **Relevant requirements**: FR-004, FR-012, NFR-001
- **Affected surfaces**: listed in decision 3, plus the dual-door test files in research.
- **Sequencing/depends-on**: IC-02, because the package must be gone before its callees are.
- **Risks**:
  - S4 plans against this shape.
  - A dropped arm may have been the only evidence for its claim; keep the CLI arm, and a second writer where it is needed.

### IC-04 — Retire design authoring

- **Purpose**: Remove the design package and its receipt gates, keeping the Charter check at create.
- **Relevant requirements**: FR-005, FR-006
- **Affected surfaces**: listed in decision 4.
- **Sequencing/depends-on**: IC-01 (the create test). Executed together with IC-02: the package imports `design/`, and the design tests import the package's test helpers.
- **Risks**: `next_cmd.py` and `mission_finalize.py` are hot files. Re-read them after S1 merges.

### IC-05 — Records and prose

- **Purpose**: Make the ADRs, charter, AGENTS.md, docs, comments and changelog match the code.
- **Relevant requirements**: FR-010, FR-011, FR-013
- **Affected surfaces**: listed in decision 6.
- **Sequencing/depends-on**: IC-02, IC-03 and IC-04, because the prose describes the final shape.
- **Risks**:
  - The docs redirect spine and generated indexes need care.
  - The terminology guard must run.
  - Historical records stay untouched (C-003).
