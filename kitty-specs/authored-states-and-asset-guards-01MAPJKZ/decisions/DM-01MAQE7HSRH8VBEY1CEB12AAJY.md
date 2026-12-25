# Decision Moment `01MAQE7HSRH8VBEY1CEB12AAJY`

- **Mission:** `authored-states-and-asset-guards-01MAPJKZ`
- **Origin flow:** `plan`
- **Slot key:** `plan.events.history-persistence`
- **Input key:** `history_persistence`
- **Status:** `resolved`
- **Created:** `2026-12-25T20:28:12.984799+00:00`
- **Resolved:** `2026-12-25T20:28:17.417488+00:00`
- **Opened by:** `cli`
- **Other answer:** `false`

## Question

Who makes status history travel with the project (fresh clone)?

## Options

_(none)_

## Final answer

Events owns persistence; consumers choose where and how through service configuration (a single per-repository directory is one configuration). Core does no git work for status; fresh-clone reconstruction is an Events contract Core consumes. Multi-project shared service with activation-based registration is a separate ticket. Operator, 25 Dec 2026.

## Rationale

_(none)_

## Change log

- `2026-12-25T20:28:12.984799+00:00` - opened
- `2026-12-25T20:28:17.417488+00:00` - resolved (final_answer="Events owns persistence; consumers choose where and how through service configuration (a single per-repository directory is one configuration). Core does no git work for status; fresh-clone reconstruction is an Events contract Core consumes. Multi-project shared service with activation-based registration is a separate ticket. Operator, 25 Dec 2026.")
