# Decision Moment `01MAYWYJ3KQVEMASBN08EG625V`

- **Mission:** `authored-states-and-asset-guards-01MAPJKZ`
- **Origin flow:** `plan`
- **Slot key:** `pr3-waive-path-contracts-tests`
- **Input key:** `pr3-waive-path-contracts-tests`
- **Status:** `resolved`
- **Created:** `2026-12-28T18:00:08.052012+00:00`
- **Resolved:** `2026-12-28T18:00:29.464352+00:00`
- **Resolved by:** `stijn`
- **Opened by:** `stijn`
- **Other answer:** `false`

## Question

Retire the 3 test_accept_waive_path_conventions.py tests that assume contracts/ is a declared deliverable?

## Options

- Retire two, keep one #7566 rule test
- Retire all three

## Final answer

Retire two, keep one #7566 rule test

## Rationale

Operator ruling 2026-12-28 via AskUserQuestion: retire the two contracts-only checks; keep one small test that a path waiver never clears a missing declared deliverable (#7566), on the recorded-deliverable fixture.

## Change log

- `2026-12-28T18:00:08.052012+00:00` - opened
- `2026-12-28T18:00:29.464352+00:00` - resolved (final_answer="Retire two, keep one #7566 rule test")
