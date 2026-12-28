# Decision Moment `01MAZ5ARVHWCMC7YHQX0W25T1R`

- **Mission:** `definition-driven-work-package-execution-01MAMCBB`
- **Origin flow:** `plan`
- **Slot key:** `plan.s4.emit_action_execution`
- **Input key:** `emit_action_execution`
- **Status:** `resolved`
- **Created:** `2026-12-28T20:26:36.785668+00:00`
- **Resolved:** `2026-12-28T20:26:41.422367+00:00`
- **Resolved by:** `operator`
- **Opened by:** `claude`
- **Other answer:** `true`

## Question

What does Core do with an emit action while Events 13.0.0-rc.1 has no row that carries an authored event?

## Options

- Refuse by name
- Record as not performed
- Refuse at supply

## Final answer

Accept: refuse execution, not definition supply. Core refuses the affected transition explicitly, naming the unsupported action and event, detected before any other action on that edge runs. An existing refusal outcome may be recorded; no successful progression or fictitious emission. The capability gap is referred to Events without blocking the rest of the executor. emit is never treated as optional (Operator, first-hand via AskUserQuestion, 28 Dec 2026).

## Rationale

Legal (Charter permits the construct) is distinct from executable (the runtime can fulfil it).

## Change log

- `2026-12-28T20:26:36.785668+00:00` - opened
- `2026-12-28T20:26:41.422367+00:00` - resolved (final_answer="Accept: refuse execution, not definition supply. Core refuses the affected transition explicitly, naming the unsupported action and event, detected before any other action on that edge runs. An existing refusal outcome may be recorded; no successful progression or fictitious emission. The capability gap is referred to Events without blocking the rest of the executor. emit is never treated as optional (Operator, first-hand via AskUserQuestion, 28 Dec 2026).")
