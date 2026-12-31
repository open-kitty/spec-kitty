# Implementation Plan: Custody answers by handle

**Branch**: `kitty/mission-custody-answers-by-handle-01MB62AX` | **Date**: 2026-12-31 | **Spec**: [spec.md](spec.md)
**Input**: Mission specification from `kitty-specs/custody-answers-by-handle-01MB62AX/spec.md`

## Summary

The undertaking custody service gains one query on its listing, `GET /undertakings?handle=<text>`, which answers
with the undertakings the handle names, by Core's five-level ladder, and says which level answered. The contract moves
to candidate 0.4.0. No Core (Python) code changes. The service's answers are then compared with Core's own resolver on
Core's repository, and the result is recorded.

## Technical Context

**Language/Version**: Java 25 (the service); Python 3.13 only for the comparison run, not shipped
**Primary Dependencies**: Spring Boot 4.1.4, JGit; no dependency added
**Storage**: none; the service reads committed Git objects
**Testing**: JUnit 5 with AssertJ. The ladder as a domain rule in `custody-core`; the capability at the HTTP contract
against a running service and a real repository in `custody-api`, validated against the contract document
**Target Platform**: Linux (as the service is exercised today)
**Project Type**: single Gradle build under `execution-service/`
**Performance Goals**: a handle query reads no Git object the unfiltered listing does not read (NFR-001)
**Constraints**: read-only; contract answers without `handle` unchanged but for the added field (NFR-002)
**Scale/Scope**: Core's repository holds about 970 undertakings; a handle query is one pass over the index in memory

## Charter Check

Governance read through Charter activation `spec-kitty` (revision `sha256:eeabed83...`, software-dev/plan), and the
repository's own `.kittify/charter/charter.md`.

| Rule | How this plan meets it |
|---|---|
| DIRECTIVE_001 architectural integrity; Wayfinder direction | The rule lives in the domain package; the HTTP adapter only carries it. Nothing in Core is reached into. ES-3 and ES-8 stay undecided (spec C-003). |
| DIRECTIVE_044 canonical sources | One ladder in the service. Core's Python ladder remains until callers move; this is stated, not hidden (`next-extractions.md`). |
| DIRECTIVE_056 purpose before proxy; DIRECTIVE_054; testing styleguides | Two test seats only: the rule, where the cases are cheap and exhaustive, and the consumer journey over HTTP. No test per class, none for a count. |
| DIRECTIVE_034 test-first | The ladder's cases are written before the rule: they are the specification of it. Reported as it happens. |
| DIRECTIVE_024 / smallest viable diff | Files of the service and its contract only, plus one document. |
| DIRECTIVE_045 / 046 PRs only | A pull request to `main`; the Operator merges. |
| NO_FULL_HEAVY_SUITES_IN_MISSION | `./gradlew build` of `execution-service` only. No Python suite is implicated: no Python file changes. |

No violation to justify.

## Decisions taken in planning

- **Which handles count.** An undertaking answers to the handle of every state a readable branch tip holds, not only
  its current one: a handle a person learned from a branch must still find it. (Open question of discovery.)
- **Identity prefix.** Eight to twenty-five characters of the identity alphabet. Core accepts exactly eight; a longer
  prefix is the same question asked more precisely, and costs nothing. A shorter one is not a prefix query: it falls
  to the handle levels.
- **Shape.** The page gains `handle`: `null` when the request named none, else `{given, matchedBy}` with `matchedBy`
  one of `identity`, `identity-prefix`, `handle`, `plain-handle`, `number`, or `null` when nothing answered.
- **Discovery by link.** The API root gains the templated relation `undertakings-by-handle`
  (`/api/v1/undertakings{?handle}`), since a client of this contract never builds an address.
- **A full identity nobody holds** is an empty answer, like any other handle: the query asks "who answers to this",
  and `GET /undertakings/{id}` stays the route that refuses with `undertaking_not_found`.

## Project Structure

### Documentation (this mission)

```
kitty-specs/custody-answers-by-handle-01MB62AX/
|-- plan.md
|-- research.md          # discovery, extended by the comparison's result
|-- research/            # the comparison script and its output
`-- tasks.md             # tasks step
```

The interface this Mission defines is in the service's own contract module, not in a `contracts/` folder here.

### Source Code (repository root)

```
execution-service/
|-- contracts/undertaking-custody/      # openapi 0.4.0: parameters/Handle, schemas/HandleAnswer, MatchLevel,
|                                       # UndertakingPage, ApiRoot, paths/undertakings, examples, CHANGELOG
|-- custody-core/src/main/java/org/openkitty/custody/
|   |-- domain/HandleLadder.java        # the rule: handle + what each undertaking answers to -> level and identities
|   |-- domain/Model.java               # UndertakingPage carries the handle answer
|   |-- application/port/in/UndertakingCustody.java
|   `-- application/Custody.java        # asks the rule over the snapshot it already holds
|-- custody-core/src/test/java/.../domain/HandleLadderTest.java
|-- custody-api/src/main/java/.../adapter/in/http/   # UndertakingController, Bodies, Hrefs
|-- custody-api/src/test/java/.../adapter/in/http/HandleJourneysTest.java
`-- docs/next-extractions.md
```

**Structure Decision**: the existing hexagonal layout of the service; one new domain class, no new module.

## Implementation Concern Map

- **IC-01 The capability**: contract, rule, use case, HTTP adapter and their tests. One reviewable unit: the contract
  and the code that honours it must not be reviewed apart.
- **IC-02 The evidence**: run the built service and Core's resolver over Core's repository, record agreement and
  differences, and bring `next-extractions.md` up to date. Depends on IC-01.

## Risks

- The ladder is copied from Python by reading. The comparison (IC-02) is what would show a misreading; it is evidence
  for the handles compared, not a proof of equivalence.
- A handle that is also a valid identity prefix (eight uppercase characters) is never tried as a slug, as in Core.
