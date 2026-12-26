# Decision Moment `01MARNKWJJGMX9DCW8A5HH0S5V`

- **Mission:** `authored-states-and-asset-guards-01MAPJKZ`
- **Origin flow:** `plan`
- **Slot key:** `plan.authority.source-resolution`
- **Input key:** `authority_source_resolution`
- **Status:** `resolved`
- **Created:** `2026-12-26T07:56:31.698702+00:00`
- **Resolved:** `2026-12-26T07:56:55.398170+00:00`
- **Resolved by:** `operator`
- **Opened by:** `claude`
- **Other answer:** `false`

## Question

ADR-0097 d5 says Core consults the activation's authoritySource {uri}, but nothing defines how: no protocol, no file format, no URI schemes. With rc.12 in S1b-alpha, how should Core handle a named source?

## Options

- Port, no resolver
- A file resolver for file: URIs
- Other

## Final answer

Port, no resolver: Core defines a resolver port keyed by URI scheme and ships no resolver. A named source with no resolver for its scheme counts as unavailable: Core reports it and refuses only authority-requiring decisions.

## Rationale

Operator ruling, 26 Dec 2026 (relayed by the coordinator session).

## Change log

- `2026-12-26T07:56:31.698702+00:00` - opened
- `2026-12-26T07:56:55.398170+00:00` - resolved (final_answer="Port, no resolver: Core defines a resolver port keyed by URI scheme and ships no resolver. A named source with no resolver for its scheme counts as unavailable: Core reports it and refuses only authority-requiring decisions.")
