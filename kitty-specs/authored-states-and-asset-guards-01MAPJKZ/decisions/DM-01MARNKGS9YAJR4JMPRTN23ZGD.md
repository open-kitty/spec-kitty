# Decision Moment `01MARNKGS9YAJR4JMPRTN23ZGD`

- **Mission:** `authored-states-and-asset-guards-01MAPJKZ`
- **Origin flow:** `plan`
- **Slot key:** `plan.lifecycle.transition-actions`
- **Input key:** `transition_actions`
- **Status:** `resolved`
- **Created:** `2026-12-26T07:56:19.625475+00:00`
- **Resolved:** `2026-12-26T07:56:47.933403+00:00`
- **Resolved by:** `operator`
- **Opened by:** `claude`
- **Other answer:** `false`

## Question

Open Packs v0.5.0 puts on_transition: [executor_action: land] on the work-package lifecycle's approved->done edge (Charter ADR-0096). Core accepts only from/to/event/guard on a lifecycle transition and refuses software-dev with MISSION_DEFINITION_UNSUPPORTED_FIELD, which blocks WP01. How should Core handle on_transition?

## Options

- Record, don't execute
- Execute land now
- Overlay the fixture to drop it
- Other

## Final answer

Record, don't execute: Core accepts on_transition, records it with the definition and executes none of it; execution is S4. A new WP (WP16) carries it; WP04 and WP11 stay approved, and WP01 depends on WP16 and re-pins to v0.5.0 unmodified.

## Rationale

Operator ruling, 26 Dec 2026 (relayed by the coordinator session).

## Change log

- `2026-12-26T07:56:19.625475+00:00` - opened
- `2026-12-26T07:56:47.933403+00:00` - resolved (final_answer="Record, don't execute: Core accepts on_transition, records it with the definition and executes none of it; execution is S4. A new WP (WP16) carries it; WP04 and WP11 stay approved, and WP01 depends on WP16 and re-pins to v0.5.0 unmodified.")
