# Decision Moment `01MARNKS01TWY42JTRY1GEGD1V`

- **Mission:** `authored-states-and-asset-guards-01MAPJKZ`
- **Origin flow:** `plan`
- **Slot key:** `plan.charter.rc12`
- **Input key:** `charter_rc12`
- **Status:** `resolved`
- **Created:** `2026-12-26T07:56:28.033374+00:00`
- **Resolved:** `2026-12-26T07:56:51.767988+00:00`
- **Resolved by:** `operator`
- **Opened by:** `claude`
- **Other answer:** `false`

## Question

Charter rc.12 is released. Its contract client is a breaking change: lifecycle edges can require an authority kind, there is an ActivationConfig.authoritySource, and cancelling always needs operator authority (ADR-0097). S1b-alpha was planned against rc.11. Should S1b-alpha take rc.12?

## Options

- Take rc.12 now
- Stay on rc.11; rc.12 in S1b-beta
- Other

## Final answer

Take rc.12 now: openkitty-charter-client 0.2.0rc12, contract-packs rc.7, service-v0.1.0-rc.12; authority on edges and step roles applied per ADR-0097 d5 and Keystone D7 (WP17). Undertaking cancellation authority stays with S4.

## Rationale

Operator ruling, 26 Dec 2026 (relayed by the coordinator session).

## Change log

- `2026-12-26T07:56:28.033374+00:00` - opened
- `2026-12-26T07:56:51.767988+00:00` - resolved (final_answer="Take rc.12 now: openkitty-charter-client 0.2.0rc12, contract-packs rc.7, service-v0.1.0-rc.12; authority on edges and step roles applied per ADR-0097 d5 and Keystone D7 (WP17). Undertaking cancellation authority stays with S4.")
