# Mission Specification: Retire the orchestrator-api interface (Operation Ghost Protocol)

**Mission Branch**: `kitty/mission-orchestrator-api-retirement-01MAP9KQ`
**Created**: 2026-12-25
**Status**: Draft
**Input**:
- **Brief intake.** The reviewed inventory is in [`research/ghost-protocol-inventory.md`](research/ghost-protocol-inventory.md). It was re-verified on `main` `050d77c8` ([`research/verification-2026-12-25.md`](research/verification-2026-12-25.md)).
- **Operator decisions.** D1–D5, plus the decisions recorded in [`research.md`](research.md).
- **Requirement set.** Confirmed by the Operator on 2026-12-25 (decision `01MAPC8J4757YBFE0RVK0A7XJF`).
- **Tracking issue.** #8569.

## Intent Summary

**Who uses it.** Spec Kitty operators and the agents they direct use the ordinary CLI. External drivers used `spec-kitty orchestrator-api`:
- `spec-kitty-orchestrator` and `spec-kitty-mcp`, both being archived;
- "Orchestrator 2", which is not a live client.

**The problem.** The interface is a second door onto capabilities the CLI already has: implement, review, transition, accept, consolidate, decisions and `next`. Keeping it costs a second, weaker landing executor, API-only entry points in consolidation, a contract ledger, the design-authoring verbs, about 50 test files, a CI lane and two skills.

**The outcome.** The door is withdrawn, and every capability it reached stays on the ordinary CLI with CLI-level tests.

**Rule that must always hold.** Retiring the interface removes no capability. The ordinary CLI keeps every primitive it uses:
- definition-driven execution;
- Charter and Events consumption;
- consolidation and recovery.

**Main edge cases.**
- Existing repositories may hold status rows written by the API (claims with no `agent` key) and `meta.json` histories with acceptance mode `"orchestrator"`. Both must stay readable.
- Installed copies of the two skills must be retired by `upgrade`, not left behind.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - The interface is gone, the CLI is whole (Priority: P1)

An operator upgrades and runs `spec-kitty orchestrator-api ...`. The command does not exist. Every ordinary command they use (`implement`, `review`, `move-task`, `accept`, `consolidate`, `agent decision`, `next`) behaves exactly as before.

**Why this priority**: It is the Mission's purpose, and the no-capability-loss rule is its guard.

**Independent Test**: Run `spec-kitty orchestrator-api` and `spec-kitty --help`, then run the fast tier and every touched module's tests.

**Acceptance Scenarios**:

1. **Given** an initialised project, **When** the operator runs `spec-kitty orchestrator-api contract-version`, **Then** the CLI reports no such command, and the command tree has no `orchestrator-api` group.
2. **Given** a project with an older `.kittify` metadata version, **When** `spec-kitty upgrade` runs, **Then** it completes, and its incumbent notice says the interface is withdrawn without naming a contract version.

---

### User Story 2 - Retained behaviour keeps its tests (Priority: P1)

A maintainer deletes the API tests. Behaviour that only they covered is still covered through the CLI or its owning module:
- acceptance readiness of API-claimed and pre-claim-canceled work packages (#5781, #5818);
- the approved-bound check;
- the optional Lamport field of the decisions model.

**Why this priority**: Deleting the only test of retained behaviour is a silent capability loss.

**Independent Test**: The rewritten tests pass, and each one goes red when the behaviour it covers is broken.

**Acceptance Scenarios**:

1. **Given** a Mission whose status log holds a claim row with no `agent` key and a work package canceled before any claim, **When** strict readiness is collected, **Then** the Mission is ready. The same fixture with a synthetic cancellation is not ready.
2. **Given** a lane with a commit after its approval stamp, **When** `consolidate` builds its claim, **Then** it refuses `LANE_MOVED_AFTER_APPROVAL`, as the deleted wrapper's tests asserted.

---

### User Story 3 - A governed create still checks Charter's definition (Priority: P1)

An operator creates a Mission in a governed project. `agent mission create` refuses in two cases:
- Charter serves a definition of another Mission Type;
- Charter cannot supply the definition.

Otherwise it records the served definition's digest. This is the only place the check runs once design-context is gone.

**Why this priority**: Operator decision D3 keeps this guarantee.

**Independent Test**: Run real-CLI `agent mission create` against the Charter test double in each of the three states.

**Acceptance Scenarios**:

1. **Given** a governed project whose Charter serves `research` for `checks`, **When** `spec-kitty agent mission create demo --mission-type checks` runs, **Then** it exits non-zero with `MISSION_DEFINITION_ID_MISMATCH` and creates no Mission directory. The same project, served correctly, creates the Mission.

---

### User Story 4 - Installed skills and records follow (Priority: P2)

On `upgrade`, a user's installed copies of `spec-kitty-orchestrator-api-operator` and `spk-integrate-orchestrator-api` are retired. A reader of the ADRs, AGENTS.md and the docs finds the interface recorded as withdrawn, not described as live.

**Why this priority**: Stale skills and docs would keep pointing users and agents at a command that does not exist.

**Independent Test**:
- The retired-skill completeness test and the declared install diffs pass.
- The removed-command scan finds no tracked text under `src/` naming the command.
- The docs and terminology gates pass.

**Acceptance Scenarios**:

1. **Given** a project with an unedited installed copy of either skill, **When** the skill sync runs, **Then** the copy is removed. An edited copy is kept and reported as `edited_retired`.

### Edge Cases

- A `meta.json` that records acceptance mode `"orchestrator"` is still read without error. No reader branches on the value.
- Status logs holding API-written claim rows (no `agent` key) are still reduced and accepted.
- A clone that still holds design receipts under `<git-common-dir>/spec-kitty-design/` is unaffected. Nothing reads them any more. API-authored Missions lose that provenance check (accepted under D3).
- A clean environment installs no `orchestrator_api` module.
- `spec-kitty upgrade` must not import the deleted package.

## Requirements *(mandatory)*

### Functional Requirements

| ID | Title | User Story | Priority | Status | Delivery | No-op passable? |
|----|-------|------------|----------|--------|----------|-----------------|
| FR-001 | The interface is removed | As an operator, I want `spec-kitty orchestrator-api` and its 27 verbs gone, so that there is one door onto each capability. This covers the package, its registration, and its safety-mode and migration-gate special cases. Its 28 command paths are declared removed. | High | Open | [build] | no — the command exists today; the removed-command gate fails while it does |
| FR-002 | The contract machinery is removed | As a maintainer, I want `core/contract_gate.py` and `core/upstream_contract.json` deleted, so that no allow-list of a withdrawn contract is maintained. | High | Open | [build] | no — both files exist today |
| FR-003 | `upgrade` stands without the package | As an operator, I want `spec-kitty upgrade` and its incumbent notice to work without the package and to say the interface is withdrawn, so that upgrading does not fail on import. | High | Open | [build] | no — the notice imports `CONTRACT_VERSION` today; paired control: the notice still renders for a project that crosses the release |
| FR-004 | API-only consolidation entry points are removed | As a maintainer, I want these removed, with `consolidate`'s behaviour unchanged, so that consolidation has one executor: `pre_mutation_safety_preflight` (the alias), `approved_bound_refusal`, `refusal_codes`, `persisted_retarget_refusal`, the claim-free other-Mission form and its `mission_branch` field, and the `origin_gated` parameter. | High | Open | [build] | no — each symbol exists today; paired control: the consolidation module tests stay green |
| FR-005 | Design authoring is retired | As a maintainer, I want `src/specify_cli/design/` and its receipt gates in `next` and `agent mission finalize-tasks` removed, so that no API-only provenance path remains. | High | Open | [build] | no — the gates are imported by `next_cmd.py` and `mission_finalize.py` today |
| FR-006 | A governed create checks Charter's definition | As an operator, I want `agent mission create` to refuse a definition Charter served under another id, refuse when Charter cannot supply one, and record the served digest, each covered through the real CLI, so that the check removed with design-context is kept where every Mission starts. | High | Open | [ratchet] | yes for the existing core-level tests; the new real-CLI id-mismatch test is paired with a successful create on the same fixture |
| FR-007 | Retained behaviour keeps CLI-level tests | As a maintainer, I want behaviour that only API tests covered re-tested through the CLI or its owning module before those tests are deleted, so that no capability loses its only test. That behaviour is: strict acceptance readiness for API-shaped claim rows and pre-claim cancellations (#5781, #5818); the approved-bound refusal through the claim path; the decisions model's optional `event_lamport`. | High | Open | [ratchet] | no — each rewritten test is paired with a failing variant on the same fixture |
| FR-008 | Skills are retired | As a user, I want both bundled skills retired through the retired-skill path, so that the skill sync removes unedited installed copies. | Medium | Open | [build] | no — both skills ship today |
| FR-009 | CI, baselines and packaging follow | As a maintainer, I want the API's CI lane, filters, module-registry rows, baselines, packaging and lint entries and the completion manifest removed or regenerated, so that CI routes no deleted path. | Medium | Open | [build] | no — `ci-router.yml` has the lane today |
| FR-010 | The records say the interface is withdrawn | As a reader, I want a Core ADR that records the withdrawal and supersedes ADR 4.x `2026-10-07-2`, pointers on the affected ADRs, and AGENTS.md, live docs and code comments that no longer describe the interface as live, so that the record matches the code. The four dedicated pages are removed with redirects. | Medium | Open | [build] | no — AGENTS.md has 7 passages today |
| FR-011 | The charter states the `--feature` rule itself | As a governed contributor, I want the charter's Regression Vigilance rule to state that `--feature` is forbidden for new code, without citing the deleted `upstream_contract.json`, so that the binding rule keeps a source. | Medium | Open | [build] | no — line 700 cites the file today |
| FR-012 | The dead backstop error is removed | As a maintainer, I want `SafeCommitBackstopError` and `UnexpectedStagedPath` (never raised) removed with their three catch sites, so that no exception survives only for a deleted contract test. | Low | Open | [build] | no — the classes exist today |
| FR-013 | The change is announced | As an operator, I want a `.breaking` changelog fragment announcing the withdrawal, which points programmatic readers to the Mission Status Read API and `--json` on ordinary commands, so that the break is not silent. | Medium | Open | [build] | no — no fragment exists |

### Non-Functional Requirements

| ID | Title | Requirement | Category | Priority | Status |
|----|-------|-------------|----------|----------|--------|
| NFR-001 | No ordinary-CLI regression | `make test-fast`, plus every test file of every touched module and the full directory of each owning subsystem (charter test policy), pass. Each failure is classified per the baseline-red rule, and none is attributable to this Mission. | Reliability | High | Open |
| NFR-002 | Every removed test is recorded | 100% of deleted test files and test functions appear in `tests/architectural/data/removed_tests.json` with a kind, a reason, this Mission and its work package. The reviewer confirms this against the PR diff. No new gate is added. | Maintainability | High | Open |
| NFR-003 | Lint, format and types stay clean | `ruff check .`, `ruff format --check .` and mypy on the touched files report zero new issues. No new suppression is added. | Maintainability | High | Open |

### Constraints

| ID | Title | Constraint | Category | Priority | Status |
|----|-------|------------|----------|----------|--------|
| C-001 | No replacement | No replacement API, no compatibility layer, no shim, and no relocated `CONTRACT_VERSION`. | Technical | High | Open |
| C-002 | Sequencing | No source change before S1 (#8565) merges. The Mission lands before S1b and S4 start. Coordinate with the Core rebuild session on shared files. | Business | High | Open |
| C-003 | History is kept | Never edit a shipped migration. Released changelog, release notes, `docs/archive`, `docs/reports`, other Missions' `kitty-specs/` and the bodies of existing ADRs stay as they are. Amendments and supersession notes are appended. | Technical | High | Open |
| C-004 | One PR | One PR, opened as a draft to the Core lander and made ready when green. The Operator merges. | Business | High | Open |
| C-005 | Recorded history stays readable | A recorded acceptance mode `"orchestrator"` and API-written status rows stay readable. | Technical | High | Open |
| C-006 | Wayfinder is the Architect's | The Wayfinder record is proposed as a separate PR, left as a draft or *Proposed*, and never marked active by this Mission. | Business | High | Open |

### Key Entities

- **orchestrator-api interface**: the `spec-kitty orchestrator-api` command group and its JSON envelope contract (`3.3.0`). This Mission withdraws it.
- **Ordinary CLI**: the native commands that keep every capability.
- **Design receipt**: a per-clone, uncommitted provenance marker for API-authored Missions. It is retired with design authoring.
- **Served definition**: the Mission Type definition a governed project's Charter activation serves. It is checked at `agent mission create`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: `grep -rn "orchestrator_api\|orchestrator-api" src/ --include=*.py` returns no import or live reference, only history-free text that the removed-command scan permits. `spec-kitty orchestrator-api` exits as an unknown command. — [build] · no-op passable: no
- **SC-002**: The fast tier and every touched module's tests pass on the PR branch, with each red classified. — [ratchet] · no-op passable: yes (positive control: the rewritten retained-behaviour tests fail when their behaviour is broken)
- **SC-003**: Every behaviour that the inventory lists as sole-covered by API tests (R4) has a passing non-API test, cited by name in the PR. — [ratchet] · no-op passable: no
- **SC-004**: The PR's CI routes no job or filter to a deleted path, and the aggregate gate passes. — [build] · no-op passable: no
