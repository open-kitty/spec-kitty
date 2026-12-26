# Decision Moment `01MASSDEFA844XX33R5JWQA7AR`

- **Mission:** `authored-states-and-asset-guards-01MAPJKZ`
- **Origin flow:** `plan`
- **Slot key:** `force-declared-edges-only`
- **Input key:** `force-declared-edges-only`
- **Status:** `resolved`
- **Created:** `2026-12-26T18:22:09.386941+00:00`
- **Resolved:** `2026-12-26T18:22:12.726312+00:00`
- **Opened by:** `claude`
- **Other answer:** `false`

## Question

Today a forced move can cross an edge the lifecycle does not declare (for example done->planned, or leaving a terminal state, with actor and reason recorded). Force never bypasses authority (DM 01MARP9XKE14B02Z3YSTZFY29G). Should force also be able to create a move the authored lifecycle does not declare?

## Options

- No: force bridges guards only (Recommended)
- Yes: force may bridge a missing edge

## Final answer

No: force bridges guards only (Recommended)

## Rationale

Operator, first-hand via AskUserQuestion, 26 Dec 2026; guarantee-review squad (architect-alphonso, analyst-annie, reviewer-renata opposed). Force, with actor and reason recorded, overrides the guards of a declared edge only, and never bypasses authority. A forced move across an edge the recorded lifecycle does not declare (leaving a terminal state, done->planned, a forced self-transition) is refused by name and writes nothing; an escape route must be an authored edge, usually with authority. Applied in WP06 T104, which also corrects approved work that asserted the old rule (WP18's tests/decisions/test_reopen_pair_in_core.py, S1's legality and withdrawal tests) and moves the no-implementation attestation off its forced self-transition; WP17's 'force does not bypass authority' stays.

## Change log

- `2026-12-26T18:22:09.386941+00:00` - opened
- `2026-12-26T18:22:12.726312+00:00` - resolved (final_answer="No: force bridges guards only (Recommended)")
