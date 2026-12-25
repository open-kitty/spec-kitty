---
affected_files: []
cycle_number: 2
mission_slug: orchestrator-api-retirement-01MAP9KQ
reproduction_command:
reviewed_at: '2026-12-25T22:08:01Z'
reviewer_agent: claude:claude-opus-5-5:reviewer-renata
wp_id: WP06
---

## Acceptance verification: FR-004 fails the dead-symbol gate (reopened)

`tests/architectural/test_no_dead_symbols.py::test_no_public_symbol_in_all_is_unimported` fails on the Mission branch (tree `01faf55992`). It passes on merge-base `e1ff192f`.

Nine public `__all__` symbols lost their only importers from other modules: `orchestrator_api/*` and the removed `cli/commands/consolidate.py` re-exports. Each is still used inside its own module:

- `specify_cli.acceptance::ACCEPTANCE_CHECKS_FAILED_MESSAGE`
- `consolidation.cross_mission_scope::OTHER_MISSION_CHANGE_UNAUTHORIZED`
- `consolidation.done_bookkeeping::{_assert_merged_wps_reached_done, _has_transition_to, _mark_wp_merged_done, _reconcile_completed_wps_for_resume}`
- `consolidation.origin_gate::origin_lane_branches`
- `consolidation.reconciliation_rendering::other_mission_status_recovery`
- `lanes.for_review_gate::resolve_lane_base_ref`

**Fix.**
- Remove each name from its module's `__all__`. Do not change behaviour. Do not add a grandfather or allowlist entry (DIRECTIVE_056: the gate's guarantee holds).
- Before removing a name, grep `src/` once more to confirm it has no importer in another module. If one exists, it should not be on this list: report it instead.
- Tests that import these names keep working, because tests may import non-exported names.
- Run `tests/architectural/test_no_dead_symbols.py`, `tests/consolidation/`, `tests/specify_cli/acceptance/`, the lanes for-review-gate tests and `make test-fast`.

This is out-of-map for `acceptance/__init__.py`, `lanes/for_review_gate.py` and `done_bookkeeping.py`. Record that with `add-history`.
