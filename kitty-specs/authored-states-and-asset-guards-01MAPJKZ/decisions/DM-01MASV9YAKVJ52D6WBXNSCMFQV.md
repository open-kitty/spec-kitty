# Decision Moment `01MASV9YAKVJ52D6WBXNSCMFQV`

- **Mission:** `authored-states-and-asset-guards-01MAPJKZ`
- **Origin flow:** `plan`
- **Slot key:** `canceled-refusal-scope`
- **Input key:** `canceled-refusal-scope`
- **Status:** `resolved`
- **Created:** `2026-12-26T18:55:11.699060+00:00`
- **Resolved:** `2026-12-26T18:55:22.937012+00:00`
- **Opened by:** `claude`
- **Other answer:** `false`

## Question

Two rulings pull against each other: 'Reduce to acceptance coverage' (DM 01MASSD87T65KYFAC7CHP35E02) retires per-WP and line attribution, while 'Keep the canceled refusal' (DM 01MASTTDMKW2N6WMJKJYDT6YP7) keeps a canceled Work Package's content refused even inside an accepted tip. A canceled WP's content reaches an accepted tip (1) through a fully canceled dependency lane, or (2) on a lane shared by an accepted WP and a canceled WP. Refusing (2) needs the per-WP and line attribution. Which scope does the canceled refusal cover?

## Options

- Dependency lanes only
- Both, keep attribution

## Final answer

Both, keep attribution

## Rationale

Operator, first-hand via AskUserQuestion, 26 Dec 2026; supersedes DM 01MASSD87T65KYFAC7CHP35E02 and widens DM 01MASTTDMKW2N6WMJKJYDT6YP7 to shared lanes

## Change log

- `2026-12-26T18:55:11.699060+00:00` - opened
- `2026-12-26T18:55:22.937012+00:00` - resolved (final_answer="Both, keep attribution")
