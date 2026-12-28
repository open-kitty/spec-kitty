# Decision Moment `01MAZ6GPV1749SGVRRJNA0XTSP`

- **Mission:** `authored-states-and-asset-guards-01MAPJKZ`
- **Origin flow:** `plan`
- **Slot key:** `pr4-cli-tests-vs-services`
- **Input key:** `pr4-cli-tests-vs-services`
- **Status:** `resolved`
- **Created:** `2026-12-28T20:47:19.905544+00:00`
- **Resolved:** `2026-12-28T20:47:25.249054+00:00`
- **Resolved by:** `stijn`
- **Opened by:** `stijn`
- **Other answer:** `true`

## Question

After PR4, how do CLI child-process tests that write status run against the Events services?

## Options

- Real services + trim
- Rework them first

## Final answer

The CLI test is the correct command sent to the service API through the client, with the service stubbed; the service is responsible for working correctly and the CLI need not replicate that validation.

## Rationale

Operator ruling 2026-12-28 (AskUserQuestion, write-in). Applied as explicit service addressing (production capability) plus a recording stub validating requests against the pinned contract; ledger-behaviour tests via the CLI are displaced to spec-kitty-events.

## Change log

- `2026-12-28T20:47:19.905544+00:00` - opened
- `2026-12-28T20:47:25.249054+00:00` - resolved (final_answer="The CLI test is the correct command sent to the service API through the client, with the service stubbed; the service is responsible for working correctly and the CLI need not replicate that validation.")
