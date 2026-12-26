# Decision Moment `01MASTTMMYDYFRQFSMWGHN0QE3`

- **Mission:** `authored-states-and-asset-guards-01MAPJKZ`
- **Origin flow:** `plan`
- **Slot key:** `authored-escape-routes`
- **Input key:** `authored-escape-routes`
- **Status:** `resolved`
- **Created:** `2026-12-26T18:46:50.270737+00:00`
- **Resolved:** `2026-12-26T18:47:33.333472+00:00`
- **Opened by:** `claude`
- **Other answer:** `false`

## Question

Under 'force bridges guards only on declared edges' (DM 01MASSDEFA844XX33R5JWQA7AR), three S1 escape routes lose their path because Open Packs v0.5.0 authors no such edge: an operator withdrawing a WP from review (for_review->in_progress), reopening a done WP (done->planned), and leaving canceled. Should these be authored in Open Packs' foundation lifecycle (for example with authority on them), alongside #531?

## Options

- Author them in Open Packs (Recommended)
- Leave them unauthored

## Final answer

Author them in Open Packs (Recommended)

## Rationale

Operator, first-hand via AskUserQuestion, 26 Dec 2026. Resolves analysis finding G2. The S1 escape routes are authored as foundation lifecycle edges in Open Packs, within open-kitty/open-packs#531's scope: for_review->in_progress (withdraw from review), done->planned (reopen) and an exit from canceled, with authority where they are overrides; the #531 implementer has been asked. Until those edges ship, these moves are refused under the force ruling (DM 01MASSDEFA844XX33R5JWQA7AR). WP12 states this; WP13's journeys reflect it. No edge is invented in Core.

## Change log

- `2026-12-26T18:46:50.270737+00:00` - opened
- `2026-12-26T18:47:33.333472+00:00` - resolved (final_answer="Author them in Open Packs (Recommended)")
