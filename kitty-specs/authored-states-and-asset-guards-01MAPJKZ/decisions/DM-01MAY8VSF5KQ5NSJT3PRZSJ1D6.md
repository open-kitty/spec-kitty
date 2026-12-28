# Decision Moment `01MAY8VSF5KQ5NSJT3PRZSJ1D6`

- **Mission:** `authored-states-and-asset-guards-01MAPJKZ`
- **Origin flow:** `plan`
- **Slot key:** `test_assurance_pr2`
- **Input key:** `test_assurance_pr2`
- **Status:** `resolved`
- **Created:** `2026-12-28T12:09:05.765146+00:00`
- **Resolved:** `2026-12-28T12:09:09.336613+00:00`
- **Opened by:** `claude`
- **Other answer:** `false`

## Question

How are the ledger-referencing tests handled ahead of the substitution?

## Options

- Port all
- Challenge, retire, consolidate on existing seam

## Final answer

Challenge, retire, consolidate on existing seam

## Rationale

Operator ruling 28 Dec: challenge each test group's necessity before migrating; retire obsolete ledger-specific and redundant assurance while surviving guarantees stay covered by their responsible components. Predetermined contract-conformant service responses are allowed for Core consumer behaviour; a double that computes Events projections is not. Real Events services where the guarantee concerns their behaviour or cross-component integration; investigate reusing the existing harness with isolated data. No new testing framework.

## Change log

- `2026-12-28T12:09:05.765146+00:00` - opened
- `2026-12-28T12:09:09.336613+00:00` - resolved (final_answer="Challenge, retire, consolidate on existing seam")
