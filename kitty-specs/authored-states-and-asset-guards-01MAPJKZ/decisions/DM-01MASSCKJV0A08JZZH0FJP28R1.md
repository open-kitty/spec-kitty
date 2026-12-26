# Decision Moment `01MASSCKJV0A08JZZH0FJP28R1`

- **Mission:** `authored-states-and-asset-guards-01MAPJKZ`
- **Origin flow:** `plan`
- **Slot key:** `implementation-evidence-interim`
- **Input key:** `implementation-evidence-interim`
- **Status:** `resolved`
- **Created:** `2026-12-26T18:21:41.851567+00:00`
- **Resolved:** `2026-12-26T18:21:45.224591+00:00`
- **Opened by:** `claude`
- **Other answer:** `false`

## Question

Implementation evidence (IMPLEMENTATION_MISSING, OWNERSHIP_UNRESOLVED: an approved WP must have changed its owned files) is methodology carried by the implementation-ready guard, but Open Packs v0.5.0 does not put that guard on in_progress->approved, so dropping Core's check now lets a hollow WP be approved. What should happen meanwhile?

## Options

- Guard upstream; Core keeps until then (Recommended)
- Other

## Final answer

Guard upstream; Core keeps until then (Recommended)

## Rationale

Operator, first-hand via AskUserQuestion, 26 Dec 2026; guarantee-review squad (architect-alphonso, analyst-annie, reviewer-renata opposed). Upstream: Open Packs https://github.com/open-kitty/open-packs/issues/531 (implementation-ready on every approving edge). Core keeps IMPLEMENTATION_MISSING and OWNERSHIP_UNRESOLVED as an interim check, retired once a recorded definition guards its accepting edges with implementation-ready. The planning-window re-pointing (#7860) is not ported beyond what keeps the interim check working: the evidence window is the work window from the execution grant's lane_head (WP06 T106; WP07 T097 step 2 narrowed).

## Change log

- `2026-12-26T18:21:41.851567+00:00` - opened
- `2026-12-26T18:21:45.224591+00:00` - resolved (final_answer="Guard upstream; Core keeps until then (Recommended)")
