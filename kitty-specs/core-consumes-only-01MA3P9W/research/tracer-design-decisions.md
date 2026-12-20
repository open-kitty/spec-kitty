# Tracer: design-decisions

Mission `core-consumes-only-01MA3P9W`. Seeded at planning (charter Standing Order 3); appended during implementation; assessed at close.

## Entries

- 2026-12-18: seeded after the pre-implement squads.
- 2026-12-18: deletion-first; ATDD waiver per spec Decisions; FR-008 premise reopened by the Operator (re-author as pack material).
- 2026-12-18: FR-008 refusal retired in favour of an informational upgrade notice; on_unavailable absent == refuse (Operator rulings).
- 2026-12-19 (WP05, open): a recorded definition (`kitty-specs/<m>/mission-type/`) yields a linear step list with no `requires_inputs` and no audit steps, so `decision_required` / `next --answer` / `orchestrator-api answer-decision` are reachable only through runtime-only missions under `.kittify/overrides/missions/`, which FR-003 no longer runs. 21 tests are red on this; escalated rather than retired.
- 2026-12-20 (WP05): tests that render commands from pack step prompts (`test_twelve_agent_parity`, the rendered `analyze` skill check) are not retired: the behaviour (rendered command parity) is not removed, it is replaced by WP09's Core shells (FR-011). They stay red until WP09; recorded as an open item, not decided here.
