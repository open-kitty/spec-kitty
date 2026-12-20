# Tracer: design-decisions

Mission `core-consumes-only-01MA3P9W`. Seeded at planning (charter Standing Order 3); appended during implementation; assessed at close.

## Entries

- 2026-12-18: seeded after the pre-implement squads.
- 2026-12-18: deletion-first; ATDD waiver per spec Decisions; FR-008 premise reopened by the Operator (re-author as pack material).
- 2026-12-18: FR-008 refusal retired in favour of an informational upgrade notice; on_unavailable absent == refuse (Operator rulings).
- 2026-12-19 (WP05, open): a recorded definition (`kitty-specs/<m>/mission-type/`) yields a linear step list with no `requires_inputs` and no audit steps, so `decision_required` / `next --answer` / `orchestrator-api answer-decision` are reachable only through runtime-only missions under `.kittify/overrides/missions/`, which FR-003 no longer runs. 21 tests are red on this; escalated rather than retired.
- 2026-12-20 (WP05): tests that render commands from pack step prompts (`test_twelve_agent_parity`, the rendered `analyze` skill check) are not retired: the behaviour (rendered command parity) is not removed, it is replaced by WP09's Core shells (FR-011). They stay red until WP09; recorded as an open item, not decided here.
- 2026-12-20 (WP05 T021): `packs.yml` is kept, reduced to its advisory `-m corpus` suite and plugin-validate lanes; its regen, DRG, pin and pack-manifest jobs are removed (FR-001/FR-002). Deleting the workflow would withdraw the corpus suite's only home (the FR-009 advisory owner; `tests-corpus-blocking` takes only its orphans), so the WP's "retire" is escalated to the Operator rather than decided.
- 2026-12-20 (WP05 T021): the consumer census keeps only its src half (lifecycle.py); its runtime pack-capture half is retired with the pack tree. `cli_cmd_charter` now routes the thin `charter.py` guidance command (FR-012) to agent/core_misc; `src/specify_cli/assets/**` routes to the cli row and `tests/specify_cli/assets` runs there and in interpreter shard 3.
- 2026-12-20 (WP05 T021): the coverage baseline is pruned of deleted packages but not grown: four new dark entries (cli::specify_cli.task_utils, missions::specify_cli.invocation, kernel.encoding_recovery, kernel.mission_type_key) appeared because deleted test trees (tests/charter, tests/cli/commands/test_charter_*) also exercised surviving code. Escalated; the ratchet stays red.
- 2026-12-20 (WP05 T021): the dead-path gates still read the absent `packs/built-in` root; their scan-scope rows keep it as a transient vestigial router glob (ledger row in test_workflow_coherence.py, owner T020, ends with their rewrite).
