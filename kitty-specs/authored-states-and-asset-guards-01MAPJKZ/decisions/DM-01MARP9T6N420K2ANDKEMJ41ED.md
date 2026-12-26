# Decision Moment `01MARP9T6N420K2ANDKEMJ41ED`

- **Mission:** `authored-states-and-asset-guards-01MAPJKZ`
- **Origin flow:** `plan`
- **Slot key:** `plan.authority.unavailable-source`
- **Input key:** `authority_unavailable_source`
- **Status:** `resolved`
- **Created:** `2026-12-26T08:08:30.165521+00:00`
- **Resolved:** `2026-12-26T08:08:41.591005+00:00`
- **Resolved by:** `operator`
- **Opened by:** `claude`
- **Other answer:** `false`

## Question

Apart from Charter governance, authority retrieval and checks don't exist yet, so they may not need to block now. Which of these does that mean for WP17?

## Options

- Never block for now
- Other

## Final answer

Never block for now: with no resolver in Core, nothing about authority blocks yet. Every authority move goes through as asserted, and Core reports when a source is named but can't be queried (AUTHORITY_SOURCE_UNAVAILABLE, a reported notice), or when the provider is down. AUTHORITY_NOT_HELD stays the refusal a resolver produces; refusals arrive with the first real resolver.

## Rationale

Operator ruling, 26 Dec 2026, in the Operator's question dialog (relayed by the coordinator session). Apart from Charter governance, authority retrieval and checks are not implemented yet. A transitional departure from ADR-0097 d5 and Keystone D7, retired with the first real resolver.

## Change log

- `2026-12-26T08:08:30.165521+00:00` - opened
- `2026-12-26T08:08:41.591005+00:00` - resolved (final_answer="Never block for now: with no resolver in Core, nothing about authority blocks yet. Every authority move goes through as asserted, and Core reports when a source is named but can't be queried (AUTHORITY_SOURCE_UNAVAILABLE, a reported notice), or when the provider is down. AUTHORITY_NOT_HELD stays the refusal a resolver produces; refusals arrive with the first real resolver.")
