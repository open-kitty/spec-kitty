# Decision Moment `01MASGBS5MJAZFXC1VDHY892CD`

- **Mission:** `authored-states-and-asset-guards-01MAPJKZ`
- **Origin flow:** `plan`
- **Slot key:** `plan.events.served-actor-basis`
- **Input key:** `served_actor_basis`
- **Status:** `resolved`
- **Created:** `2026-12-26T15:43:57.620669+00:00`
- **Resolved:** `2026-12-26T15:44:37.224563+00:00`
- **Opened by:** `claude`
- **Other answer:** `false`

## Question

The read service serves the actor as {tool, role, profile} and drops model, so Core's tool:model:profile review-independence check loses its model part when approvals are read through the service. What should happen?

## Options

- Use the one events offers: tool, role, profile
- Ask Events to serve the actor as written (with model)

## Final answer

Use the one events offers: tool, role, profile

## Rationale

Operator, first-hand via AskUserQuestion, 26 Dec 2026: reads through the service yield the actor {tool, role, profile}; review independence compares on that basis, the model is not available; a deliberate, recorded change of basis (spec, WP06, WP12 release notes).

## Change log

- `2026-12-26T15:43:57.620669+00:00` - opened
- `2026-12-26T15:44:37.224563+00:00` - resolved (final_answer="Use the one events offers: tool, role, profile")
