# Tracer: design-decisions

Mission `core-consumes-only-01MA3P9W`. Seeded at planning (charter Standing Order 3); appended during implementation; assessed at close.

## Entries

- 2026-12-18: seeded after the pre-implement squads.
- 2026-12-18: deletion-first; ATDD waiver per spec Decisions; FR-008 premise reopened by the Operator (re-author as pack material).
- 2026-12-18: FR-008 refusal retired in favour of an informational upgrade notice; on_unavailable absent == refuse (Operator rulings).
- 2026-12-19 (WP05, open): a recorded definition (`kitty-specs/<m>/mission-type/`) yields a linear step list with no `requires_inputs` and no audit steps, so `decision_required` / `next --answer` / `orchestrator-api answer-decision` are reachable only through runtime-only missions under `.kittify/overrides/missions/`, which FR-003 no longer runs. 21 tests are red on this; escalated rather than retired.
