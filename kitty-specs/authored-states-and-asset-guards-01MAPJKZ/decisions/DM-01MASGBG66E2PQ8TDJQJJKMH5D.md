# Decision Moment `01MASGBG66E2PQ8TDJQJJKMH5D`

- **Mission:** `authored-states-and-asset-guards-01MAPJKZ`
- **Origin flow:** `plan`
- **Slot key:** `plan.events.events13-sequencing`
- **Input key:** `events13_sequencing`
- **Status:** `resolved`
- **Created:** `2026-12-26T15:43:48.422404+00:00`
- **Resolved:** `2026-12-26T15:44:28.928105+00:00`
- **Opened by:** `claude`
- **Other answer:** `false`

## Question

Bumping Core to Events 13.0.0 (WP05) breaks Core at import (diary.Lane, status.Lane, DECISION_POINT_TERMINAL_REOPEN, validate_transition, zeitgeist_attrs) and at payload validation (mission_id and definition required), but the fixes sit in WP08 and WP15, after WP05. How should the work be re-sequenced?

## Options

- Prep WP now + fold into WP05
- Fold all fixes into WP05
- One integration lane (WP05, WP06, WP08, WP15)

## Final answer

Prep WP now + fold into WP05

## Rationale

Operator, first-hand via AskUserQuestion, 26 Dec 2026: a new WP18, startable on Events 12 and behaviour-preserving, takes T038 (Core-local state constants), T041 (Core-local reopen pair) and the zeitgeist bound retirement (#8581 item 1); WP05 absorbs T039, T040 and the Events 13 payload builders so its pin bump lands green; WP05 depends on WP18.

## Change log

- `2026-12-26T15:43:48.422404+00:00` - opened
- `2026-12-26T15:44:28.928105+00:00` - resolved (final_answer="Prep WP now + fold into WP05")
