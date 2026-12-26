---
affected_files: []
cycle_number: 3
mission_slug: authored-states-and-asset-guards-01MAPJKZ
reproduction_command:
reviewed_at: '2026-12-26T12:43:50Z'
reviewer_agent: claude::reviewer-renata
wp_id: WP04
---

# WP04 reopened: two findings after approval

These were found during the reviews of WP01 and WP17 (reviewer-renata), after WP04 was approved.

## 1. Regression: get_main_repo_root pin census (blocking)

`tests/.../test_owned_lifecycle_acceptance_finalize.py::test_armed_get_main_repo_root_pin_owned_finalize` passes at `35ec0a0550^` and fails at WP04's `35ec0a0550`. The bisect was done in a clean worktree with its own `uv sync`.

The new unclassified chain is:
`_bootstrap_canonical_state_via_mission > bootstrap_canonical_state > emit_status_transition_transactional > _asset_guard_verdicts > canonicalize_feature_dir > resolve_canonical_root`

`_asset_guard_verdicts` reaches `resolve_canonical_root` on a path the census does not classify. Do not just add it to the census. First decide whether the guard needs the canonical root at all. It should take what it needs from the door, as the door already resolves its surface. Classify it only if the call is genuinely required. Then make the test green.

## 2. Held state read from the request directory (should fix)

In both transactional doors, `_asset_guard_verdicts` (`status/emit.py`, about line 510) computes the held state with `_derive_from_lane(<the request's directory>)`. That is not the door's own status surface.

A probe on a coordination Mission, after `planned -> claimed`, read:
- `genesis` from the request (primary) directory;
- `claimed` from the transactional surface.

The CLI callers pass the coordination Mission directory, so today's CLI paths read correctly. A caller that passes the primary directory would compute guard edges from the wrong state. That gives spurious `GUARD_STATE_MOVED` or unavailable-edge refusals, not a bypass.

Use the held-state reader WP17 added for authority (`_held_lane` → `read_current_wp_state_transactional`). Add a coordination-topology test in which reading the request directory makes it fail. Model it on WP17's `tests/status/test_authority_on_edges.py` coordination fixture.

## Notes

- lane-d must first take in WP17's `_held_lane`: rebase or sync onto lane-q's approved work, through `implement`'s dependency sync, or as the coordinator directs.
- Run the census test, the asset-guard tests and `tests/status`.
