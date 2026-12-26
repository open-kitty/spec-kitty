# Decision Moment `01MASX80TY8X3N49VD3BSHH2XX`

- **Mission:** `authored-states-and-asset-guards-01MAPJKZ`
- **Origin flow:** `plan`
- **Slot key:** `canceled-superseded-attestation`
- **Input key:** `canceled-superseded-attestation`
- **Status:** `resolved`
- **Created:** `2026-12-26T19:29:05.886169+00:00`
- **Resolved:** `2026-12-26T19:29:14.877756+00:00`
- **Resolved by:** `stijn`
- **Opened by:** `claude`
- **Other answer:** `false`

## Question

consolidate --attest-canceled-superseded <WP> --attest-reason lets an operator declare that a canceled Work Package's work has been superseded, lifting the attribution-evidence refusals (never a FAIL). It is recorded as a forced canceled -> canceled self-transition, which 'terminal means terminal' (DM 01MASVE6ABTG14NRCDNFDK1V94) and 'force bridges guards only' (DM 01MASSDEFA844XX33R5JWQA7AR) both rule out. Without it those refusals can only be cleared by reworking the lane. What should happen to it?

## Options

- Retire it; rework is the route
- Keep as an authorised annotation

## Final answer

Keep as an authorised annotation

## Rationale

Operator, first-hand via AskUserQuestion, 26 Dec 2026. The canceled-superseded attestation is kept, recorded as an annotation on the canceled Work Package (not a transition, so 'terminal means terminal', DM 01MASVE6ABTG14NRCDNFDK1V94, and 'force bridges guards only', DM 01MASSDEFA844XX33R5JWQA7AR, hold). It is admitted only on operator authority (WP17's resolver port; asserted while no resolver answers) and always carries a reason. consolidate reads it from the served history; as before it lifts only the attribution-evidence refusals, never a FAIL and never unreadable history, and exempts lane commits up to the lane_head stamped on the annotation.

## Change log

- `2026-12-26T19:29:05.886169+00:00` - opened
- `2026-12-26T19:29:14.877756+00:00` - resolved (final_answer="Keep as an authorised annotation")
