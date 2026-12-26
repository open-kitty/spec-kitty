# Decision Moment `01MARNM05GCCZFW2KV7F85Q561`

- **Mission:** `authored-states-and-asset-guards-01MAPJKZ`
- **Origin flow:** `plan`
- **Slot key:** `plan.authority.record`
- **Input key:** `authority_record`
- **Status:** `resolved`
- **Created:** `2026-12-26T07:56:35.376468+00:00`
- **Resolved:** `2026-12-26T07:56:58.936107+00:00`
- **Resolved by:** `operator`
- **Opened by:** `claude`
- **Other answer:** `false`

## Question

d5 says Core records who exercised the decision and under which authority (asserted or verified). The Events 13 transition row has no field for that, and the row schema is Events'. Where should Core record it?

## Options

- Ask Events for a field
- A Core-side annotation row
- Other

## Final answer

Ask Events for a field: Core records {kind, basis, source} on transition rows through the field requested in spec-kitty-events #429 (WP18). Until Events releases it, authority is enforced and the record is deferred; the gap is stated.

## Rationale

Operator ruling, 26 Dec 2026 (relayed by the coordinator session).

## Change log

- `2026-12-26T07:56:35.376468+00:00` - opened
- `2026-12-26T07:56:58.936107+00:00` - resolved (final_answer="Ask Events for a field: Core records {kind, basis, source} on transition rows through the field requested in spec-kitty-events #429 (WP18). Until Events releases it, authority is enforced and the record is deferred; the gap is stated.")
