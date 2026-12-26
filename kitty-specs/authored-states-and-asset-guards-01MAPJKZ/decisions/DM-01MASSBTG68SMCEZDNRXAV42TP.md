# Decision Moment `01MASSBTG68SMCEZDNRXAV42TP`

- **Mission:** `authored-states-and-asset-guards-01MAPJKZ`
- **Origin flow:** `plan`
- **Slot key:** `guarantee-review-retire-keep`
- **Input key:** `guarantee-review-retire-keep`
- **Status:** `resolved`
- **Created:** `2026-12-26T18:21:16.166763+00:00`
- **Resolved:** `2026-12-26T18:21:19.319756+00:00`
- **Opened by:** `claude`
- **Other answer:** `false`

## Question

Guarantee review, part 1 of 2. Retire as incumbent methodology: the approval lift (#4941; Events' record order covers it), 'unforced in_review->done counts as approval', the forced-exit verdict clear (readers compare the verdict's eventId with the cycle start instead), the forced-rewind sentinel, the hollow-review/force-count warning, lane-name keying in Core, the later-claim guard (#7794), the claim sidecar, the implementer seed rule (#6093), the doing alias, the hard-coded transition table (lifecycle edges replace it), commit-to-target stamp stripping (#7578), and the arbiter-override and forced-approval heuristics (#5721; WP17 authority replaces them). Keep one generic Core invariant: only content covered by a recorded acceptance lands, covering the approval bound, unreviewed merges and work windows, re-keyed off state names onto the authored accepting transition and the execution grant; it stays a Core check until S4 executes land. Adopt this?

## Options

- Adopt as proposed (Recommended)
- Keep more in Core
- Retire more

## Final answer

Adopt as proposed (Recommended)

## Rationale

Operator, first-hand via AskUserQuestion, 26 Dec 2026; guarantee-review squad (architect-alphonso, analyst-annie, reviewer-renata opposed); the three lenses agreed on the retire list and on the one invariant. Applied: FR-021 rewritten (one disposition per walker); WP06 T105 retires the listed mechanisms, WP06 T106 re-keys the acceptance-coverage invariant (LANE_MOVED_AFTER_APPROVAL, fail-closed APPROVAL_STAMP_MISSING, RESOLUTION_MERGE_UNREVIEWED, work windows) onto the authored accepting transition and the execution grant (the claim that opens the work window), lane_head on every transition (T026), sourced from served history until S4 executes land (C-005, C-009); the review range stays as presentation, grant stamp to latest stamp, the whole window without the owned-path filter; forced acceptances are recorded with their authority (WP17, T085) instead of being classified.

## Change log

- `2026-12-26T18:21:16.166763+00:00` - opened
- `2026-12-26T18:21:19.319756+00:00` - resolved (final_answer="Adopt as proposed (Recommended)")
