# Decision Moment `01MAYJ00NCDHVEP647A02YRVKZ`

- **Mission:** `authored-states-and-asset-guards-01MAPJKZ`
- **Origin flow:** `plan`
- **Slot key:** `explicit_reviewer_profile`
- **Input key:** `explicit_reviewer_profile`
- **Status:** `resolved`
- **Created:** `2026-12-28T14:48:41.388808+00:00`
- **Resolved:** `2026-12-28T14:48:45.748345+00:00`
- **Opened by:** `claude`
- **Other answer:** `false`

## Question

Require an explicit (non-placeholder) profile on every approving review, beyond the definition's separation rule?

## Options

- Core requires it
- Follow the definition; Open Packs issue for a guard

## Final answer

Follow the definition; Open Packs issue for a guard

## Rationale

Operator ruling 28 Dec: no Core-side rule. A placeholder profile (system, unknown) never separates on its own, but a different tool still can under [[role],[profile,tool]]. Filed open-kitty/open-packs#546 so a transition guard can be added to the approving edges if needed.

## Change log

- `2026-12-28T14:48:41.388808+00:00` - opened
- `2026-12-28T14:48:45.748345+00:00` - resolved (final_answer="Follow the definition; Open Packs issue for a guard")
