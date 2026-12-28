# Decision Moment `01MAYD5T09W47VMVKXVWCKRWS8`

- **Mission:** `authored-states-and-asset-guards-01MAPJKZ`
- **Origin flow:** `plan`
- **Slot key:** `mission_dir_on_main`
- **Input key:** `mission_dir_on_main`
- **Status:** `resolved`
- **Created:** `2026-12-28T13:24:28.297495+00:00`
- **Resolved:** `2026-12-28T13:24:32.284886+00:00`
- **Opened by:** `claude`
- **Other answer:** `false`

## Question

#8626 omits the Mission planning directory that lane-r history contains, so git reads it as a deletion; how is the directory handled?

## Options

- Rule: never merge main into the Mission branch
- Carry it in #8626
- Hold #8626

## Final answer

Ignore the Mission directory for now; merge it in after all the PRs are in

## Rationale

Operator ruling 28 Dec. #8626 keeps the directory out. The Mission's records are merged into main deliberately once all five PRs have landed (expect modify/delete conflicts there; resolve to the Mission branch's records and diff the directory against the Mission branch). Until then nobody merges main (or a branch containing #8626) into the Mission branch or its lanes, and the Mission is not consolidated: such a merge drops the records (Custodian Lab simulation, confirmed: 0 of 121 files survive, 24 conflicts).

## Change log

- `2026-12-28T13:24:28.297495+00:00` - opened
- `2026-12-28T13:24:32.284886+00:00` - resolved (final_answer="Ignore the Mission directory for now; merge it in after all the PRs are in")
