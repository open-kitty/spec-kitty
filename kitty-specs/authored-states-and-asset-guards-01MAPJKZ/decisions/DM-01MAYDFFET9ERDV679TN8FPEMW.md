# Decision Moment `01MAYDFFET9ERDV679TN8FPEMW`

- **Mission:** `authored-states-and-asset-guards-01MAPJKZ`
- **Origin flow:** `plan`
- **Slot key:** `missing_profile`
- **Input key:** `missing_profile`
- **Status:** `resolved`
- **Created:** `2026-12-28T13:29:45.178185+00:00`
- **Resolved:** `2026-12-28T13:29:49.007711+00:00`
- **Opened by:** `claude`
- **Other answer:** `false`

## Question

What profile does Core record when none is given?

## Options

- Never separated, record none
- Refuse agent moves without a profile
- Default placeholder profile

## Final answer

Default placeholder profile

## Rationale

Operator ruling 28 Dec: when no profile is given, Core records a placeholder (system writes: 'system'; agent or person actors without one: 'unknown'), so every transition carries a profile. A placeholder never proves independence: an approving review still needs an explicitly described profile.

## Change log

- `2026-12-28T13:29:45.178185+00:00` - opened
- `2026-12-28T13:29:49.007711+00:00` - resolved (final_answer="Default placeholder profile")
