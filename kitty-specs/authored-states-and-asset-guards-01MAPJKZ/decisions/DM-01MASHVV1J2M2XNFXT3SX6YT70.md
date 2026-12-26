# Decision Moment `01MASHVV1J2M2XNFXT3SX6YT70`

- **Mission:** `authored-states-and-asset-guards-01MAPJKZ`
- **Origin flow:** `plan`
- **Slot key:** `closed-mission-one-code`
- **Input key:** `closed-mission-one-code`
- **Status:** `resolved`
- **Created:** `2026-12-26T16:10:12.402242+00:00`
- **Resolved:** `2026-12-26T16:10:28.361174+00:00`
- **Opened by:** `claude`
- **Other answer:** `false`

## Question

Retire the meta.json marker (DM 01MASGBXV8RNGBYRT2MYCZR486)? Proposed: Core refuses with one code, MISSION_LEDGER_NOT_FOUND, whenever the read service has no ledger for the Mission (404) or answers EVENTS_12_LOG / ledger: events_12, before any status read or write; the message names both routes (made by an earlier Core: finish or close it on 12.x, or re-log it; made on this Core: its kitty-events/ storage is not in this checkout); only mission create starts a ledger; a 404 never reads as empty.

## Options

- Adopt one-code design
- Keep the marker

## Final answer

Adopt one-code design

## Rationale

Operator, first-hand via AskUserQuestion, 26 Dec 2026: 'Adopt one-code design'. Retires the meta.json marker ruling (DM 01MASGBXV8RNGBYRT2MYCZR486). The Operator had said the marker design was 'severely overcomplicating this' and asked for a design-and-intent alignment squad first: architect-alphonso, analyst-annie and reviewer-renata (the opposed lens) each concluded independently that the marker was overcomplicated. The service creates a Mission's ledger on its first write (spec-kitty-events contracts/mission-write/LAUNCHER.md), so 'the service has a ledger for this mission_id' is the fact needed. Core refuses with one code, MISSION_LEDGER_NOT_FOUND, whenever the read service has no ledger for the Mission (404) or answers EVENTS_12_LOG / ledger: events_12, before any status read or write, writing nothing; the message names both routes (made by an earlier Core: finish or close it on 12.x, or re-log it as Events' guidance describes; made on this Core: its kitty-events/ storage is not in this checkout). Only agent mission create starts a ledger (WP15's create-time MissionCreated write); no other path writes to a Mission with no ledger; a 404 never reads as empty. The refusal lands with or after the create-time write. No marker, discriminator, file stat or legacy-file hint. Drops the marker, MISSION_CLOSED_EVENTS_12, MISSION_LEDGER_MISSING and analysis A3.

## Change log

- `2026-12-26T16:10:12.402242+00:00` - opened
- `2026-12-26T16:10:28.361174+00:00` - resolved (final_answer="Adopt one-code design")
