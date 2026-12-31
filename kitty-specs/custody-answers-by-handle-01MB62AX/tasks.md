---
description: "Work package task list for mission custody-answers-by-handle-01MB62AX"
---
# Work Packages: Custody answers by handle

**Inputs**: Design documents from `kitty-specs/custody-answers-by-handle-01MB62AX/`
**Prerequisites**: plan.md, spec.md, research.md

**Tests**: The capability carries a lasting regression risk and gets tests at two seats (the ladder as a domain rule;
the consumer journey over HTTP, validated against the contract). The comparison with Core's resolver is run evidence.

**MVP Scope**: WP01 alone is useful: a consumer can resolve a handle. WP02 is the evidence the next extraction needs.

## Subtask Index

| ID | Description | WP | Parallel |
|----|-------------|----|----------|
| T001 | Contract 0.4.0: handle parameter, HandleAnswer and MatchLevel schemas, page field, root relation, example, changelog | WP01 | |
| T002 | Ladder cases, then the rule `HandleLadder` in the domain | WP01 | |
| T003 | Use case and port: the listing asks the rule over the snapshot | WP01 | |
| T004 | HTTP adapter: parameter, refusal, body field, links that keep the handle, root relation | WP01 | |
| T005 | Consumer journeys over HTTP against a real repository, contract-validated | WP01 | |
| T006 | Comparison tool: Core's resolver and the service on one repository | WP02 | |
| T007 | Run it on Core's repository; record agreement and every difference with its cause | WP02 | |
| T008 | Bring `next-extractions.md` up to date | WP02 | |

---

## Work Package WP01: The service answers by handle (Priority: P1) MVP

**Goal**: `GET /undertakings?handle=<text>` answers with the undertakings the handle names and the level that matched.
**Independent Test**: `./gradlew build` in `execution-service/`; the handle journeys pass against a running service.
**Prompt**: `tasks/WP01-service-answers-by-handle.md`
**Requirement Refs**: FR-001, FR-002, FR-003, FR-004, FR-005, FR-006, NFR-001, NFR-002, C-001, C-002, C-004, SC-001

### Included Subtasks

T001 Contract 0.4.0 (WP01)
T002 Ladder cases and rule (WP01)
T003 Use case and port (WP01)
T004 HTTP adapter (WP01)
T005 Consumer journeys (WP01)

### Implementation Notes

- Contract first, then the rule's cases, the rule, the use case, the adapter, the journeys.

### Parallel Opportunities

- None worth splitting: one contract and the code that honours it.

### Dependencies

- None.

### Risks & Mitigations

- A misreading of Core's ladder -> WP02's comparison.

---

## Work Package WP02: Agreement with Core's resolver, recorded (Priority: P2)

**Goal**: A maintainer can read how far the service's answers agree with Core's resolver on Core's repository.
**Independent Test**: The recorded result names the build, the commit, the counts and every difference with its cause.
**Prompt**: `tasks/WP02-agreement-with-core-recorded.md`
**Requirement Refs**: FR-007, FR-008, C-003, SC-002

### Included Subtasks

T006 Comparison tool (WP02)
T007 Run and record (WP02)
T008 Update next-extractions.md (WP02)

### Implementation Notes

- The tool starts nothing: it is given a running service's state directory and a checkout.

### Parallel Opportunities

- None.

### Dependencies

- Depends on WP01.

### Risks & Mitigations

- The comparison is evidence for the handles compared, not proof of equivalence; the record says so.
