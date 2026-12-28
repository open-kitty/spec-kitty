# Decision Moment `01MAYMGM1MSZRC8R27NCENRARE`

- **Mission:** `authored-states-and-asset-guards-01MAPJKZ`
- **Origin flow:** `plan`
- **Slot key:** `integration_next_tolerance`
- **Input key:** `integration_next_tolerance`
- **Status:** `resolved`
- **Created:** `2026-12-28T15:32:42.676647+00:00`
- **Resolved:** `2026-12-28T15:32:47.434920+00:00`
- **Opened by:** `claude`
- **Other answer:** `false`

## Question

How does #8626 get past the per-PR integration_next timings-coverage tolerance?

## Options

- Adopt producer output + follow-up
- Allow the artifact host
- Retire the per-PR check in #8626

## Final answer

Retire the per-PR check in #8626

## Rationale

Operator ruling 28 Dec (first-hand). Guarantee established first: untimed files still run (median weight), and every-file-runs-once is guaranteed by tests/architectural/test_integration_next_shard_coverage.py; only shard balance remained, owned by the scheduled recapture. Landed as the third commit of #8626.

## Change log

- `2026-12-28T15:32:42.676647+00:00` - opened
- `2026-12-28T15:32:47.434920+00:00` - resolved (final_answer="Retire the per-PR check in #8626")
