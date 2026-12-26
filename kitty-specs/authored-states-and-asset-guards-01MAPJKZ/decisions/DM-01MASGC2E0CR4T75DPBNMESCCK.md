# Decision Moment `01MASGC2E0CR4T75DPBNMESCCK`

- **Mission:** `authored-states-and-asset-guards-01MAPJKZ`
- **Origin flow:** `plan`
- **Slot key:** `plan.events.mission-next-invoked`
- **Input key:** `mission_next_invoked`
- **Status:** `resolved`
- **Created:** `2026-12-26T15:44:07.104189+00:00`
- **Resolved:** `2026-12-26T15:44:46.175797+00:00`
- **Opened by:** `claude`
- **Other answer:** `false`

## Question

Core writes MissionNextInvoked, a Core-local row, on every next call. Events #428 Mission-level route refuses it as REQUEST_MALFORMED, and under services-only Core keeps no direct writer. What happens to it?

## Options

- Retire it
- Ask Events to accept it on mission-rows

## Final answer

Retire it

## Rationale

Operator, first-hand via AskUserQuestion, 26 Dec 2026: drop the MissionNextInvoked row and its writer (WP15); no Events route is requested.

## Change log

- `2026-12-26T15:44:07.104189+00:00` - opened
- `2026-12-26T15:44:46.175797+00:00` - resolved (final_answer="Retire it")
