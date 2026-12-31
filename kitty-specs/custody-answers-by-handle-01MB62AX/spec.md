# Mission Specification: Custody answers by handle

**Mission Branch**: `kitty/mission-custody-answers-by-handle-01MB62AX`
**Created**: 2026-12-31
**Status**: Draft
**Input**: Operator's brief for Operation Departure II (31 December 2026): "continue meaningful development of Core.
Extending the new Java execution service and progressively transferring responsibilities from the Python
implementation is a suitable objective."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Find an undertaking by the name people use (Priority: P1)

A consumer of the custody service (Core's CLI, Ocelle Studio, a person with the `custody` launcher) has the handle a
person typed: an eight-character identity prefix, a slug, or a slug without its decorations. It asks the service which
undertaking that is, and gets the undertaking with its identity, wherever in the repository it is held and whatever
branch is checked out.

**Why this priority**: Without it every consumer must list all undertakings and re-implement Core's matching rules, or
keep Core's checkout walk. It is the capability the first transfer from Core (lookup by identity) waits for.

**Independent Test**: Start the service on a repository whose Mission is held by a branch that is not checked out; ask
for the Mission by its `mid8`, by its slug and by its slug without the `-<mid8>` tail; each answer names that one
undertaking.

**Acceptance Scenarios**:

1. **Given** an undertaking held only by a branch that is not checked out, **When** the consumer asks for the handle
   that is the first eight characters of its identity, **Then** the answer holds exactly that undertaking and says the
   handle matched as an identity prefix.
2. **Given** an undertaking whose record names it `smoke-test-01M6BTQX` and whose identity starts `01M6BTQX`, **When**
   the consumer asks for `smoke-test`, **Then** the answer holds exactly that undertaking and says the handle matched
   without its decorations.
3. **Given** a handle no undertaking answers to, **When** the consumer asks for it, **Then** the answer holds no
   undertaking and is not an error.

---

### User Story 2 - See every candidate when a handle is not unique (Priority: P1)

Two undertakings answer to the same handle. The consumer gets both, so that it can refuse or let a person choose. The
service never picks one.

**Why this priority**: Core's rule is that an ambiguous handle is refused and never silently resolved. A service that
picked one would reintroduce the fallback Core removed.

**Independent Test**: Two Missions share a human slug; ask for it; both come back, and neither is marked as the answer.

**Acceptance Scenarios**:

1. **Given** two undertakings whose handles without decorations are both `foo-bar`, **When** the consumer asks for
   `foo-bar`, **Then** the answer holds both.
2. **Given** one undertaking recorded as `foo-bar` and another as `001-foo-bar`, **When** the consumer asks for
   `foo-bar`, **Then** the answer holds only the first: a more specific level answered, so the less specific one is
   not consulted.

---

### User Story 3 - Know how far the service's answers agree with Core's (Priority: P2)

A maintainer deciding whether Core's CLI can read through the service sees, for a real repository, where the
service's answer to a handle equals the answer of Core's own resolver and where it differs, with the reason.

**Why this priority**: The transfer is only safe if the differences are known and intended. Wayfinder names the
hypothesis ("Core's CLI can be served through the same contract as any other consumer") and how it is refuted.

**Independent Test**: Run the comparison on Core's own repository; read the recorded result.

**Acceptance Scenarios**:

1. **Given** Core's repository, **When** each Mission the checkout holds is asked for by its `mid8` and by its slug,
   through Core's resolver and through the service, **Then** the recorded result states how many answers are equal
   and lists every difference with its cause.

### Edge Cases

- A handle that is a full identity nobody holds: an empty answer, as for any other handle, and not `404`.
- A handle that is not text a handle can be (empty, too long, control characters): refused as an invalid parameter.
- An undertaking whose record names it differently on two branches: it answers to each of those names.
- A branch tip that cannot be read: the answer says it may be incomplete, as the unfiltered listing does.
- The handle query combined with paging: a query with more matches than a page holds is paged like the listing.

## Requirements *(mandatory)*

### Functional Requirements

| ID | Title | User Story | Priority | Status | Delivery | No-op passable? |
|----|-------|------------|----------|--------|----------|-----------------|
| FR-001 | Answer by handle | As a consumer, I want to ask the listing for a handle so that I get the undertakings it names without knowing where they are kept. | High | Open | [build] | no |
| FR-002 | Most specific level answers | As a consumer, I want the levels asked in a fixed order (full identity, identity prefix, recorded handle, handle without its decorations, number alone), the first that names anything answering, so that a precise handle is never widened. | High | Open | [build] | no |
| FR-003 | Say which level answered | As a consumer, I want the answer to say which level matched, or that none did, so that I can explain a result to a person. | Medium | Open | [build] | no |
| FR-004 | Never choose among several | As a consumer, I want every undertaking a handle names at the answering level so that ambiguity is mine to refuse. | High | Open | [build] | no |
| FR-005 | Refuse what cannot be a handle | As a consumer, I want a malformed handle refused with the contract's invalid-parameter problem so that a mistake is not read as "not found". | Medium | Open | [build] | no |
| FR-006 | The contract says it | As a consumer who pins the contract, I want the query, the answer's new field and the change recorded in the contract and its changelog so that I can generate a client from it. | High | Open | [build] | no |
| FR-007 | Agreement with Core is recorded | As a maintainer, I want the comparison with Core's resolver on Core's repository recorded, with each difference explained, so that the next extraction starts from evidence. | Medium | Open | [evidenced-by-run] | n-a |
| FR-008 | The extraction plan is current | As a maintainer, I want `next-extractions.md` to say what this increment adds and what still blocks moving a Core caller. | Low | Open | [build] | yes - a document; reviewed by reading |

### Non-Functional Requirements

| ID | Title | Requirement | Category | Priority | Status |
|----|-------|-------------|----------|----------|--------|
| NFR-001 | No new reads | A handle query opens no Git object beyond those the unfiltered listing already reads for the same refs. | Performance | Medium | Open |
| NFR-002 | Existing answers unchanged | A listing request without the handle parameter answers as contract 0.3.0 says, except for fields the contract change adds. | Compatibility | High | Open |

### Constraints

| ID | Title | Constraint | Category | Priority | Status |
|----|-------|------------|----------|----------|--------|
| C-001 | No Core caller moves | Core's Python code is not changed: it cannot start the service (no release; Wayfinder ES-3 open). | Technical | High | Open |
| C-002 | Read-only | The service still writes nothing to the repository and runs no `git`. | Technical | High | Open |
| C-003 | No decision taken for the Architect | Nothing here settles who starts the service, what works offline, or when the Python walk is retired. | Governance | High | Open |
| C-004 | Proportionate tests | Tests verify the behaviour at the HTTP contract and the ladder's rules; none is added for a count (DIRECTIVE_056). | Quality | High | Open |

### Key Entities

- **Handle**: text a person or agent uses to name an undertaking. Not an identity; several undertakings may answer to one.
- **Match level**: which rule made an undertaking answer to a handle.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A consumer resolves a handle to an identity in one request, on a repository whose Mission is not in the checked-out branch. - [build] | no-op passable: no
- **SC-002**: On Core's repository, every difference between the service's answers and Core's resolver's, for the handles compared, is listed with its cause; none is unexplained. - [evidenced-by-run] | no-op passable: n-a

## Clarifications

- 2026-12-31 Q: Which increment, given that Core cannot yet start the service? / A: The service answers by handle; no
  Core caller moves. Chosen by the performer under the Operator's brief, which leaves the execution strategy to the
  performer; not confirmed interactively. Decision `01MB62D75QWD0AGZ4JE6VXN3J7`.

## Out of Scope / Non-Goals

- Moving `doctor`'s branch-only discovery or the CLI selector to the service - needs a released, pinned service and ES-3.
- Retiring `branch_only_mission_metas` or the `kitty-specs/` walk - retirement goes with the transfer.
- A generated Python client for the contract - it follows the first release.

## Provenance

- Operator's brief, Operation Departure II, 31 December 2026 - the objective.
- `execution-service/docs/next-extractions.md`, step 2 - lookup by identity moves first.
- Wayfinder, *execution domain decomposition and undertaking custody* - the direction and the hypothesis tested.
- `kitty-specs/custody-answers-by-handle-01MB62AX/research.md` - discovery.

## Sizing

One capability in one service: a query parameter, a ladder of five rules, one added field. Two work packages.
