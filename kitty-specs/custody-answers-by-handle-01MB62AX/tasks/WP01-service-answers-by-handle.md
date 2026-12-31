---
work_package_id: WP01
title: The service answers by handle
dependencies: []
requirement_refs:
- FR-001
- FR-002
- FR-003
- FR-004
- FR-005
- FR-006
- NFR-001
- NFR-002
- C-001
- C-002
- C-004
- SC-001
planning_base_branch: main
merge_target_branch: main
branch_strategy: Planning artifacts for this mission were generated on main. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into main unless the human explicitly redirects the landing branch.
subtasks:
- T001
- T002
- T003
- T004
- T005
phase: Phase 1 - Capability
history:
- at: '2026-12-31T13:20:00Z'
  actor: system
  action: Prompt generated via /spec-kitty.tasks
agent_profile: ''
authoritative_surface: execution-service/contracts/undertaking-custody/
create_intent:
- execution-service/custody-core/src/main/java/org/openkitty/custody/domain/HandleLadder.java
- execution-service/custody-core/src/test/java/org/openkitty/custody/domain/HandleLadderTest.java
- execution-service/custody-api/src/test/java/org/openkitty/custody/adapter/in/http/HandleJourneysTest.java
execution_mode: code_change
model: claude-fable-5-2
owned_files:
- execution-service/contracts/undertaking-custody/**
- execution-service/custody-core/src/main/java/org/openkitty/custody/domain/HandleLadder.java
- execution-service/custody-core/src/main/java/org/openkitty/custody/domain/Model.java
- execution-service/custody-core/src/main/java/org/openkitty/custody/application/Custody.java
- execution-service/custody-core/src/main/java/org/openkitty/custody/application/port/in/UndertakingCustody.java
- execution-service/custody-core/src/test/java/org/openkitty/custody/domain/HandleLadderTest.java
- execution-service/custody-api/src/main/java/org/openkitty/custody/adapter/in/http/**
- execution-service/custody-api/src/test/java/org/openkitty/custody/adapter/in/http/HandleJourneysTest.java
- execution-service/README.md
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP01 - The service answers by handle

## Do This First: Load Agent Profile

Load an agent profile for the role below and behave according to its guidance before parsing the rest of this prompt.

- **Role**: `implementer`
- **Profile override**: `` (empty means: select from the role)
- **Agent/tool**: `claude`

---

## IMPORTANT: Review Feedback

- **Has review feedback?**: check the WP's status for a review reference (`spec-kitty agent tasks status`).
- Address all feedback before the work is complete.

---

## Objectives & Success Criteria

- `GET /api/v1/undertakings?handle=<text>` answers with every undertaking the handle names at the first level of the
  ladder that names any, and with which level that was (spec FR-001 to FR-004).
- A handle that cannot be one is refused with `400 parameter_invalid` (FR-005).
- The contract (0.4.0), its changelog and an example say all of it (FR-006).
- A request without `handle` answers as before, plus `handle: null` (NFR-002). No Git object is read that the
  unfiltered listing does not read (NFR-001).

## Context & Constraints

- Spec, plan and research: `kitty-specs/custody-answers-by-handle-01MB62AX/`. The plan's "Decisions taken in planning"
  are binding for this WP.
- The ladder to honour is Core's: `src/specify_cli/context/mission_resolver.py::_resolve_from_index`. Read it; do not
  change it (C-001).
- Governance: Charter activation `spec-kitty`, software-dev/implement; the repository's `.kittify/charter/charter.md`
  and `AGENTS.md`. DIRECTIVE_056 and the two testing styleguides bear most on this WP.
- **Closed set pinned by the contract**: the match levels `identity`, `identity-prefix`, `handle`, `plain-handle`,
  `number`. The implementation's wire values must be the contract's, verbatim.
- The service's conventions: hexagonal packages, no Spring in `custody-core`, problems with stable codes, every link
  written by `Hrefs`, the contract in one file per schema, parameter, path and example.

## Branch Strategy

- **Strategy**: filled at finalization
- **Planning base branch**: filled at finalization
- **Merge target branch**: filled at finalization

Start through `spec-kitty agent action implement WP01 --agent claude --mission custody-answers-by-handle-01MB62AX`.

## Subtasks & Detailed Guidance

### Subtask T001 - Contract 0.4.0

- **Purpose**: the contract is what a consumer pins; it leads.
- **Steps**: add `parameters/Handle.yaml` (query, 1 to 128 characters, no control characters); `schemas/MatchLevel.yaml`
  (the closed set) and `schemas/HandleAnswer.yaml` (`given`, `matchedBy` nullable); add `handle` (HandleAnswer or
  null, required) to `UndertakingPage`; name the parameter and its semantics in `paths/undertakings.yaml`; add the
  templated relation `undertakings-by-handle` to the description of `ApiRoot` and its example; add an example of an
  answered handle query; register new files in the `_index.yaml` files; bump `info.version` to 0.4.0; record the
  change in `CHANGELOG.md`.
- **Files**: `execution-service/contracts/undertaking-custody/**`
- **Validation**: the build bundles the contract; the contract tests validate answers against it.

### Subtask T002 - Ladder cases and rule

- **Purpose**: the rule is domain logic with cheap, exhaustive cases; it is specified by them.
- **Steps**: write `HandleLadderTest` first: each level answers; a more specific level shuts out a less specific one;
  several at one level all come back; nothing answers; the mid8 tail is stripped only when it is the undertaking's
  own; an eight-character identity-alphabet handle is never tried as a slug; a prefix of 9 to 25 characters; a
  number alone. Then `HandleLadder`: pure, no Git, no Spring.
- **Files**: `custody-core/.../domain/HandleLadder.java`, `custody-core/.../domain/HandleLadderTest.java`
- **Validation**: `./gradlew :custody-core:test`

### Subtask T003 - Use case and port

- **Steps**: the listing takes an optional handle; with one, the rule is asked over the handles of every state in the
  snapshot, and the page is cut from the identities it names (newest first, same cursor). The page carries the answer.
- **Files**: `UndertakingCustody.java`, `Custody.java`, `Model.java`

### Subtask T004 - HTTP adapter

- **Steps**: read `handle`; refuse an empty, over-long or control-character value with `ParameterInvalid`; put
  `handle` in the body; `self` and `next` keep the handle; the root gains `undertakings-by-handle`.
- **Files**: `UndertakingController.java`, `Bodies.java`, `Hrefs.java`

### Subtask T005 - Consumer journeys

- **Steps**: `HandleJourneysTest`, in the manner of `CustodyJourneysTest`: a Mission held only by a branch that is not
  checked out is found by mid8, by slug and by plain slug, starting from the root's templated relation; two Missions
  sharing a plain slug both come back; an unknown handle is an empty page with `matchedBy: null`; a malformed handle
  is `400 parameter_invalid`; the unfiltered listing still validates and carries `handle: null`. Answers are checked
  against the contract document.
- **Files**: `custody-api/.../adapter/in/http/HandleJourneysTest.java`

## Test Strategy (required)

- Two seats, as the plan says. No test per class, none for a count.
- Commands: `cd execution-service && ./gradlew build` (compiles with `-Werror` where the build sets it, runs every test).
- The closed set of match levels is compared with the contract by the contract-validated journeys.

## Risks & Mitigations

- Existing tests that validate the page against the contract will require the new required field: that is the
  contract change showing, not a regression.

## Review Guidance

- Does the ladder equal Core's, level for level? Where it differs (prefix length), is it the plan's decision?
- Is every wire value the contract's? Does a request without `handle` answer as 0.3.0 did, plus the field?
- Are the tests proportionate, and would each fail if the behaviour broke?

## Progress & Status

Status lives in the Mission's ledger. Read it with `spec-kitty agent tasks status --mission <handle>`.
