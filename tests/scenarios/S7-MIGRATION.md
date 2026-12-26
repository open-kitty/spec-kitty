# S7: initial installation-scenario drafts

Audience: reviewers binding these draft scenarios. This is a handoff note, not a promise ledger
or a coverage claim. Updated: 2026-12-26.

## The drafts

Three installation scenarios are drafted here. Each keeps its `@qa:<id>` identity and carries
`@wip`, owner and date. No promise ID is generated.

| Scenario | Core draft | Distinct assertion to preserve |
| --- | --- | --- |
| SC-A-004 | `cli/sc-a-004-unknown-command-clean-error.feature` | An unknown root command exits 2 without a Python traceback. This is CLI admission, not init, although it sits with the installation scenarios. |
| SC-A-006 | `init/sc-a-006-init-idempotent.feature` | Re-init preserves an **operator-edited parsed config mapping**. Compare with the existing init repair/preservation scenario; deliberate customization is the additional condition. Parsed equality is not byte equality. |
| SC-A-013 | `init/sc-a-013-init-invalid-ai-atomic-reject.feature` | Invalid assistant input fails without creating `.kittify/`, while a valid-assistant control creates the config in a sibling directory. |

Each draft carries its preconditions and oracles as maintainer comments.
Preserve the isolated runtime, no-project controls and both sides of SC-A-013 when binding.

## Review before promotion

1. Reuse existing acceptance steps where they assert the same thing; bind any missing vocabulary
   through the acceptance driver. A textual conversion is not a bound test or a passing run.
2. Compare each draft's assertions and conditions with existing core scenarios. Consolidate
   equivalent behavior only after review; similar titles are not equivalence. In particular,
   SC-A-006 must not be used to claim PP-0001's stronger byte-preservation check.
3. Reviewers check the binding and positive controls before removing WIP. Only a person adds
   `@promise` tags after the corresponding promise/claim review.

No existing core scenario or engineering test is retired here. No absorption-ledger row is needed
because no test is deleted.

Later (Mission `core-consumes-only-01MA3P9W`, FR-001): the charter consumer-outcome and
charter-activation scenario suites were retired with Core's local governance; their records are
in `tests/architectural/data/removed_tests.json`, and their promises belong to the Charter offering.
