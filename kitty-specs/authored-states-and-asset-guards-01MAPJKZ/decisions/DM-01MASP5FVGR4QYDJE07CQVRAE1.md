# Decision Moment `01MASP5FVGR4QYDJE07CQVRAE1`

- **Mission:** `authored-states-and-asset-guards-01MAPJKZ`
- **Origin flow:** `plan`
- **Slot key:** `events13-full-cut`
- **Input key:** `events13-full-cut`
- **Status:** `resolved`
- **Created:** `2026-12-26T17:25:22.928610+00:00`
- **Resolved:** `2026-12-26T17:25:42.611649+00:00`
- **Resolved by:** `stijn`
- **Opened by:** `claude`
- **Other answer:** `false`

## Question

Events 13.0.0 is a full architectural cut (Option C): Core consumes Events only through the OpenAPI contracts with the generated clients (openkitty-events-mission-status-client, openkitty-events-mission-write-client), keeps no Python spec-kitty-events dependency and no reducer of its own, reads the factual projections Events serves and interprets them (per-event history walks stay Core's), and builds no compatibility adapters, fallbacks, duplicate writers or migration machinery. Re-plan WP05-WP10, WP12, WP13 and WP15 of S1b-alpha around the clients?

## Options

- Yes, re-plan around clients
- Not as relayed

## Final answer

Yes, re-plan around clients

## Rationale

Operator, first-hand via AskUserQuestion in S1b-alpha, 26 Dec 2026: answered 'Yes, re-plan around clients', confirming the full-cut ruling (Option C) first given in the Events implementer's session and relayed verbatim (cross-session message 2026-12-26T16:41Z; recorded on spec-kitty-events kitty/mission-events-13-full-cut-01MASNQX @ f1ce85ae, research/operator-ruling-full-cut.md). Binding points: Core consumes Events only through the OpenAPI contracts, generated clients by default (custom clients permitted); Core does not re-fold the ledger (no consumer-owned replacement reducer): Events serves the factual projections (current state, claims, recorded reviews, annotations, progression history) and Core interprets them; per-event history walks are Core's, over ordered unredacted history; not commissioned: compatibility adapters, fallbacks, duplicate writers, migration machinery; launching a process is kept apart from talking to the ledger; breaking changes documented honestly; reconcile with Wayfinder, the Events charter and ADR-0011, and check WP14's amendment of ADR 2026-10-29-1. Applied in the re-plan: no Python spec-kitty-events dependency; the Events 13 interface proposal (revision 2, f1ce85ae) with the Core-owner positions on its section 9 (item 13 overridden: Core does not seed).

## Change log

- `2026-12-26T17:25:22.928610+00:00` - opened
- `2026-12-26T17:25:42.611649+00:00` - resolved (final_answer="Yes, re-plan around clients")
