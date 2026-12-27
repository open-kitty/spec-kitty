# Decision Moment `01MAVAQ05FVZTF92BXMWVY8KN1`

- **Mission:** `authored-states-and-asset-guards-01MAPJKZ`
- **Origin flow:** `plan`
- **Slot key:** `human-reviewer-identity`
- **Input key:** `human-reviewer-identity`
- **Status:** `resolved`
- **Created:** `2026-12-27T08:43:42.639473+00:00`
- **Resolved:** `2026-12-27T08:43:47.125384+00:00`
- **Opened by:** `claude`
- **Other answer:** `true`

## Question

How is a human reviewer recorded so the review-independent guard can judge them?

## Options

- Core records tool human
- Guard treats missing as indeterminate
- Require --agent/--profile
- profile human/operator

## Final answer

profile: human / operator

## Rationale

Operator, first-hand via AskUserQuestion, 27 Dec 2026: 'profile: human / operator would remediate the situation, no?'. Applied: when a person acts with no agent profile, Core records the actor profile as 'human' (or 'operator' when acting on operator authority), so role differs AND profile differs holds against an agent implementer; a human reviewing a human's work with the same profile and tool is not separated.

## Change log

- `2026-12-27T08:43:42.639473+00:00` - opened
- `2026-12-27T08:43:47.125384+00:00` - resolved (final_answer="profile: human / operator")
