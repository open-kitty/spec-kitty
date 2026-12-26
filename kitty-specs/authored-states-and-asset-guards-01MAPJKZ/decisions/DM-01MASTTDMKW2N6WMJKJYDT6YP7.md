# Decision Moment `01MASTTDMKW2N6WMJKJYDT6YP7`

- **Mission:** `authored-states-and-asset-guards-01MAPJKZ`
- **Origin flow:** `plan`
- **Slot key:** `canceled-dependency-refusal`
- **Input key:** `canceled-dependency-refusal`
- **Status:** `resolved`
- **Created:** `2026-12-26T18:46:43.091759+00:00`
- **Resolved:** `2026-12-26T18:47:26.410890+00:00`
- **Opened by:** `claude`
- **Other answer:** `false`

## Question

Planner application (d) of the guarantee review: under 'only content covered by a recorded acceptance lands', a canceled Work Package's commit that an accepted package's reviewed tip already contains (for example via a dependency) would land, because the reviewer saw it, so CANCELED_REACHABLE_VIA_DEPENDENCY would retire and WP12 would state the break. Confirm, or keep the canceled refusal?

## Options

- Confirm: it lands, the refusal retires
- Keep the canceled refusal

## Final answer

Keep the canceled refusal

## Rationale

Operator, first-hand via AskUserQuestion, 26 Dec 2026. Reverses planner application (d). CANCELED_REACHABLE_VIA_DEPENDENCY is kept: a canceled Work Package's content is refused even when it sits inside an accepted package's reviewed tip. Kept narrowly: the mechanism that detects a fully canceled dependency lane's content reachable from an approved lane, re-keyed off state names onto the definition's declared terminal outcome or its canceled state. Reconciliation with DM 01MASSD87T65KYFAC7CHP35E02 ('Reduce to acceptance coverage'): canceled-content and line attribution (#5046, #6309) and the canceled-superseded attestation still retire; only the dependency-reachable refusal is kept, and for that refusal this ruling supersedes the earlier one. WP12's break statement for this refusal is removed.

## Change log

- `2026-12-26T18:46:43.091759+00:00` - opened
- `2026-12-26T18:47:26.410890+00:00` - resolved (final_answer="Keep the canceled refusal")
