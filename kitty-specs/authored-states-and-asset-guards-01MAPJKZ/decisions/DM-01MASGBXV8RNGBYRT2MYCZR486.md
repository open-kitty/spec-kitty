# Decision Moment `01MASGBXV8RNGBYRT2MYCZR486`

- **Mission:** `authored-states-and-asset-guards-01MAPJKZ`
- **Origin flow:** `plan`
- **Slot key:** `plan.events.closed-mission-discriminator`
- **Input key:** `closed_mission_discriminator`
- **Status:** `resolved`
- **Created:** `2026-12-26T15:44:02.408951+00:00`
- **Resolved:** `2026-12-26T15:44:41.506731+00:00`
- **Opened by:** `claude`
- **Other answer:** `false`

## Question

The services never read kitty-specs/, so a pre-S1b Mission reads as 404 not_found (never EVENTS_12_LOG), the same as an S1b Mission whose kitty-events/ storage is not in this clone. What discriminates them for the close-and-keep refusal (FR-004)?

## Options

- meta.json marker
- Legacy log file exists in kitty-specs

## Final answer

meta.json marker

## Rationale

Operator, first-hand via AskUserQuestion, 26 Dec 2026: S1b writes a marker into meta.json at Mission create; a Mission without it is pre-S1b and refused MISSION_CLOSED_EVENTS_12 (close-and-keep); a marked Mission the service answers 404 for is refused separately for missing ledger storage, with its own code.

## Change log

- `2026-12-26T15:44:02.408951+00:00` - opened
- `2026-12-26T15:44:41.506731+00:00` - resolved (final_answer="meta.json marker")
