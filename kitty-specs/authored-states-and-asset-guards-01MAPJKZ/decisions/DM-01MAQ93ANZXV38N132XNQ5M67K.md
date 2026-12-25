# Decision Moment `01MAQ93ANZXV38N132XNQ5M67K`

- **Mission:** `authored-states-and-asset-guards-01MAPJKZ`
- **Origin flow:** `plan`
- **Slot key:** `plan.events.read-route`
- **Input key:** `read_route`
- **Status:** `resolved`
- **Created:** `2026-12-25T18:58:31.743736+00:00`
- **Resolved:** `2026-12-25T18:58:33.939923+00:00`
- **Opened by:** `cli`
- **Other answer:** `false`

## Question

When does Core move its status reads to the Events read service?

## Options

- In S1b-alpha
- Writes now, reads in S4
- Other

## Final answer

In S1b-alpha: every status read goes through the Events read service and its client, in the same release as the write switch; the gate also waits for Events to serve evidence, review_ref, full review_result and execution_mode. Core keeps no file parser. Operator, 25 Dec 2026 (services only covers reads, relayed by Events and confirmed here).

## Rationale

_(none)_

## Change log

- `2026-12-25T18:58:31.743736+00:00` - opened
- `2026-12-25T18:58:33.939923+00:00` - resolved (final_answer="In S1b-alpha: every status read goes through the Events read service and its client, in the same release as the write switch; the gate also waits for Events to serve evidence, review_ref, full review_result and execution_mode. Core keeps no file parser. Operator, 25 Dec 2026 (services only covers reads, relayed by Events and confirmed here).")
