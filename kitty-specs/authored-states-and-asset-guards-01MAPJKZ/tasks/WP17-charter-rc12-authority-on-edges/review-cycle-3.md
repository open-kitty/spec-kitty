---
affected_files: []
cycle_number: 3
mission_slug: authored-states-and-asset-guards-01MAPJKZ
reproduction_command:
reviewed_at: '2026-12-26T13:17:46Z'
reviewer_agent: claude::reviewer-renata
wp_id: WP17
---

# WP17 reopened: census regression in `_decide_authority`

Found while reviewing WP04's reopen (reviewer-renata, 26 Dec), after WP17 was approved.

## Finding (blocking)

At lane-q's tip `af227db0a6`, `tests/integration/test_owned_lifecycle_acceptance_finalize.py::test_armed_get_main_repo_root_pin_owned_finalize` fails. The census reports an unclassified chain:

`emit_status_transition_transactional > _decide_authority > canonicalize_feature_dir > resolve_canonical_root`

`_decide_authority` calls `canonicalize_feature_dir(raw_dir)` on every move, before it knows whether any authority requirement applies.

## Fix

Apply the same principle as WP04's reopen fix (lane-d `aad4febe02`): **take it from the door**.
- `_decide_authority` takes `read_dir` (and the repo root, where it needs one) from the door that already resolved them:
  - flat single: `canonical_feature_dir`;
  - flat batch: the `_batch_request_identity` directory;
  - transactional: `identity.feature_dir` and `identity.repo_root` (or the owned root).
- Do not add a census entry.
- Shape the signature like lane-d's `_asset_guard_verdicts(..., read_dir=..., held=...)`, so the call sites merge mechanically at consolidation. See `git show kitty/mission-authored-states-and-asset-guards-01MAPJKZ-lane-d:src/specify_cli/status/emit.py`.

## Verification

- Lane-q still carries WP04's pre-fix `_asset_guard_verdicts` chain, which lane-d fixes. So in this lane, the census test should end up reporting **only** that chain. Show this.
- Optionally, show the whole test going green on a throwaway merge of lane-d and lane-q. Do not commit the merge.
- Keep the authority tests green.
