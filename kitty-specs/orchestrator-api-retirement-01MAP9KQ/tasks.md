# Work Packages: Retire the orchestrator-api interface (Operation Ghost Protocol)

**Inputs**: [spec.md](spec.md), [plan.md](plan.md), [research.md](research.md), [research/verification-2026-12-25.md](research/verification-2026-12-25.md), [research/ghost-protocol-inventory.md](research/ghost-protocol-inventory.md)

**Organization**:
- Topology is `single_branch`, so the work packages run one after another in the write checkout.
- The order guarantees that **the branch stays green after every work package**, a lesson from the adversarial plan review (research.md, finding 5). The sequence is:
  1. coverage is re-homed while the API still exists;
  2. the skills go;
  3. tests are deleted before the code they cover;
  4. source goes together with every gate it couples to;
  5. the consolidation residue collapses;
  6. the records follow.

**Before any work package starts**: S1 (#8565) must have merged and `main` must have been merged into the Mission branch (C-002). Every file list here was taken at `050d77c8`. Each work package re-greps its surface before editing, and records any drift in its history.

**Tests per work package**: `make test-fast`, plus every test file of each touched module and the owning subsystem directories named in the prompt, plus the named architectural gate files. Never the bare `tests/architectural/` directory, and never `make test-full`. Record commands and counts with `spec-kitty agent tasks add-history`.

## Subtask Index

| ID | Description | WP | Parallel |
|----|-------------|----|----------|
| T001 | Readiness of API-shaped status rows through `collect_feature_summary` (#5781, #5818) | WP01 | |
| T002 | Approved-bound tests re-expressed through the claim path; wrapper-agreement tests retired | WP01 | |
| T003 | Test-side `refusal_codes` for the consolidation and terminus tests | WP01 | |
| T004 | Decisions model's optional `event_lamport`, checked directly; its doc row | WP01 | [P] |
| T005 | Real-CLI `agent mission create` refuses `MISSION_DEFINITION_ID_MISMATCH` (paired positive) | WP01 | [P] |
| T006 | Set up the lane-shadow and for-review-parity tests through host `agent action implement` | WP01 | [P] |
| T007 | Declare both skills retired in `skills/retired.py` | WP02 | |
| T008 | Delete both skill trees and their index rows | WP02 | |
| T009 | Ruled retirements in `base_capture`; regenerate the golden and delivered-surface baselines | WP02 | |
| T010 | Skill-pack sets and the two long-path tests | WP02 | |
| T011 | Delete the API-only test files and the `orchestrator_experimental` plugin | WP03 | |
| T012 | Delete the design tests and the design-context tests | WP03 | |
| T013 | Remove the contract CI lane (router job, filter, needs, `gate_selection`, routing test) | WP03 | |
| T014 | Drop the API test directories from the module registry, nightly, roster and topology census | WP03 | |
| T015 | Record every removed test file in `removed_tests.json` | WP03 | |
| T016 | Drop the API arms: integration and terminus | WP04 | |
| T017 | Drop the API arms: consolidation, lanes and status | WP04 | |
| T018 | Drop the API arms: `cli/commands`, acceptance, regression, git | WP04 | |
| T019 | Drop the API arms: contract, `cli_gate`, ci | WP04 | |
| T020 | Record removed test functions in `removed_tests.json` | WP04 | |
| T021 | Rewrite `incumbent_notice` without the package; rewrite its test | WP05 | |
| T022 | Delete the package, `design/`, `status/design.py`, `contract_gate` + JSON, `planned_claim_release_delta`; remove the registration and special cases | WP05 | |
| T023 | Remove the receipt gates from `next` and `finalize-tasks`; fix the `summary_core` remedy | WP05 | |
| T024 | Fix the architectural gates, allow-lists and path pins that name deleted paths | WP05 | |
| T025 | Contract conftest loader, refusal-parity fixture, removed commands, `.contextive`, completion manifest | WP05 | |
| T026 | CI and packaging for deleted source paths; regenerate the census, scrub, coverage and shard files | WP05 | |
| T027 | Remove the API-only consolidation entry points and the `origin_gated` parameter | WP06 | |
| T028 | Remove the other-Mission claim-free form and its `mission_branch` field | WP06 | |
| T029 | Drop the `consolidate.py` re-exports and repoint their tests | WP06 | |
| T030 | Remove `SafeCommitBackstopError` / `UnexpectedStagedPath` and their catch sites | WP06 | |
| T031 | New Core ADR recording the withdrawal; supersession and amendment notes | WP07 | |
| T032 | Charter line 700; the AGENTS.md passages | WP07 | |
| T033 | Delete the dedicated doc pages with redirects; fix indexes and incoming links | WP07 | |
| T034 | Edit the live doc pages that describe the interface | WP07 | |
| T035 | Changelog `.breaking` fragment and upgrade note | WP07 | |
| T036 | Comment and docstring sweep under `src/` | WP08 | [P] |
| T037 | Comment and docstring sweep under `tests/` | WP08 | [P] |
| T038 | Final residual grep and the terminology guard | WP08 | |

---

## Work Package WP01: Re-home the behaviour only the API tests covered (Priority: P0)

**Goal**: Every retained behaviour that is tested only through the API today has a passing, non-vacuous test through the CLI or its owning module. This lands while the API still exists, so each test is checked against unchanged production code.
**Independent Test**: The new and rewritten tests pass. Each has a same-fixture negative that fails.
**Prompt**: `tasks/WP01-rehome-sole-coverage.md`
**Requirement Refs**: FR-006, FR-007, NFR-001

### Included Subtasks

T001 Readiness of API-shaped status rows through `collect_feature_summary` (#5781, #5818) (WP01)
T002 Approved-bound tests re-expressed through the claim path; wrapper-agreement tests retired (WP01)
T003 Test-side `refusal_codes` for the consolidation and terminus tests (WP01)
T004 Decisions model's optional `event_lamport`, checked directly; its doc row (WP01)
T005 Real-CLI `agent mission create` refuses `MISSION_DEFINITION_ID_MISMATCH` (paired positive) (WP01)
T006 Set up the lane-shadow and for-review-parity tests through host `agent action implement` (WP01)

### Dependencies

- None. S1 must have merged first (C-002).

### Risks & Mitigations

- A rewritten test could pass vacuously. Pair each one with a failing variant on the same fixture.

---

## Work Package WP02: Retire the two bundled skills (Priority: P1)

**Goal**: `spec-kitty-orchestrator-api-operator` and `spk-integrate-orchestrator-api` stop shipping. They are retired through the retired-skill path, so the skill sync removes unedited installed copies.
**Independent Test**: `tests/specify_cli/skills/test_retired_skill_completeness.py`, `tests/specify_cli/assets/test_spk_skill_pack.py` and `tests/architectural/test_declared_install_diffs.py` pass.
**Prompt**: `tasks/WP02-retire-skills.md`
**Requirement Refs**: FR-008

### Included Subtasks

T007 Declare both skills retired in `skills/retired.py` (WP02)
T008 Delete both skill trees and their index rows (WP02)
T009 Ruled retirements in `base_capture`; regenerate the golden and delivered-surface baselines (WP02)
T010 Skill-pack sets and the two long-path tests (WP02)

### Dependencies

- Depends on WP01.

---

## Work Package WP03: Delete the API-only tests and the contract CI lane (Priority: P1)

**Goal**: Delete every test file whose subject is the API or design authoring, together with the CI rows that name those test directories. The source still exists afterwards, so the branch stays green.
**Independent Test**: The fast tier, `tests/ci`, `tests/contract` and the module-registry gates pass. No CI file names a deleted test directory.
**Prompt**: `tasks/WP03-delete-api-only-tests.md`
**Requirement Refs**: FR-009, NFR-002

### Included Subtasks

T011 Delete the API-only test files and the `orchestrator_experimental` plugin (WP03)
T012 Delete the design tests and the design-context tests (WP03)
T013 Remove the contract CI lane (router job, filter, needs, `gate_selection`, routing test) (WP03)
T014 Drop the API test directories from the module registry, nightly, roster and topology census (WP03)
T015 Record every removed test file in `removed_tests.json` (WP03)

### Dependencies

- Depends on WP02.

---

## Work Package WP04: Drop the API arms of the dual-door tests (Priority: P1)

**Goal**: Every test that exercises both the CLI and the API keeps its CLI arm and loses its API arm. No test outside the deleted files imports the package any more.
**Independent Test**:
- `grep -rln "orchestrator_api\|orchestrator-api" tests/` returns only allow-lists and path pins (owned by WP05) and comment-only mentions (owned by WP08).
- The owning subsystem directories pass.

**Prompt**: `tasks/WP04-drop-dual-door-arms.md`
**Requirement Refs**: NFR-001, NFR-002

### Included Subtasks

T016 Drop the API arms: integration and terminus (WP04)
T017 Drop the API arms: consolidation, lanes and status (WP04)
T018 Drop the API arms: `cli/commands`, acceptance, regression, git (WP04)
T019 Drop the API arms: contract, `cli_gate`, ci (WP04)
T020 Record removed test functions in `removed_tests.json` (WP04)

### Dependencies

- Depends on WP03.

---

## Work Package WP05: Delete the interface and design-authoring source (Priority: P0)

**Goal**: The package, `design/`, `status/design.py`, `contract_gate` + `upstream_contract.json` and the receipt gates are deleted, along with every registration, gate, allow-list, CI row and baseline that names them. `spec-kitty upgrade` still works.
**Independent Test**:
- `spec-kitty orchestrator-api` is an unknown command.
- The fast tier, the named architectural gates, `tests/specify_cli/upgrade`, `tests/ci` and `tests/contract` pass.

**Prompt**: `tasks/WP05-delete-interface-and-design-source.md`
**Requirement Refs**: FR-001, FR-002, FR-003, FR-005, FR-009, C-001, C-005

### Included Subtasks

T021 Rewrite `incumbent_notice` without the package; rewrite its test (WP05)
T022 Delete the package, `design/`, `status/design.py`, `contract_gate` + JSON, `planned_claim_release_delta`; remove the registration and special cases (WP05)
T023 Remove the receipt gates from `next` and `finalize-tasks`; fix the `summary_core` remedy (WP05)
T024 Fix the architectural gates, allow-lists and path pins that name deleted paths (WP05)
T025 Contract conftest loader, refusal-parity fixture, removed commands, `.contextive`, completion manifest (WP05)
T026 CI and packaging for deleted source paths; regenerate the census, scrub, coverage and shard files (WP05)

### Dependencies

- Depends on WP04.

---

## Work Package WP06: Collapse the consolidation residue (Priority: P1)

**Goal**: `consolidation/` keeps one executor and no entry point whose only caller was the API. `consolidate` behaves exactly as before.
**Independent Test**: `tests/consolidation/`, `tests/terminus/`, the merge and safe-commit tests, and the named architectural gates pass.
**Prompt**: `tasks/WP06-collapse-consolidation-residue.md`
**Requirement Refs**: FR-004, FR-012, NFR-001

### Included Subtasks

T027 Remove the API-only consolidation entry points and the `origin_gated` parameter (WP06)
T028 Remove the other-Mission claim-free form and its `mission_branch` field (WP06)
T029 Drop the `consolidate.py` re-exports and repoint their tests (WP06)
T030 Remove `SafeCommitBackstopError` / `UnexpectedStagedPath` and their catch sites (WP06)

### Dependencies

- Depends on WP05.

---

## Work Package WP07: Records: ADR, charter, AGENTS.md, docs, changelog (Priority: P2)

**Goal**:
- A Core ADR records the withdrawal and supersedes ADR 4.x `2026-10-07-2`.
- The charter states the `--feature` rule itself.
- AGENTS.md and the live docs describe the code as it is.
- A `.breaking` fragment announces the change.

**Independent Test**: The docs, redirect and terminology gates pass. No live doc page links to a deleted page.
**Prompt**: `tasks/WP07-records-and-docs.md`
**Requirement Refs**: FR-010, FR-011, FR-013

### Included Subtasks

T031 New Core ADR recording the withdrawal; supersession and amendment notes (WP07)
T032 Charter line 700; the AGENTS.md passages (WP07)
T033 Delete the dedicated doc pages with redirects; fix indexes and incoming links (WP07)
T034 Edit the live doc pages that describe the interface (WP07)
T035 Changelog `.breaking` fragment and upgrade note (WP07)

### Dependencies

- Depends on WP06.

---

## Work Package WP08: Comment sweep and residual check (Priority: P3)

**Goal**: No comment or docstring under `src/` or `tests/` describes the interface as live. A final grep shows no unintended residue.
**Independent Test**:
- The residual grep (in the prompt) is empty, apart from the listed historical and declared-removal records.
- `tests/architectural/test_no_legacy_terminology.py` passes.

**Prompt**: `tasks/WP08-comment-sweep-and-residual-check.md`
**Requirement Refs**: FR-010, SC-001

### Included Subtasks

T036 Comment and docstring sweep under `src/` (WP08)
T037 Comment and docstring sweep under `tests/` (WP08)
T038 Final residual grep and the terminology guard (WP08)

### Dependencies

- Depends on WP07.
