# Remediation folds for after consolidation (before the PR)

1. **Charter pointer root on owned Missions.** WP17's `_decide_authority` now gets `identity.repo_root` on the transactional doors. For an owned Mission that is the owned checkout's root, so `authority.source_situation` reads `.kittify/charter/charter-service.json` from there.
   - Align with how the governance provider resolves the pointer for `next`, `implement` and `review` (one root rule).
   - Add a test for authority on an owned Mission.
2. **Repository root for WP04's guard.** `_asset_guard_verdicts` still falls back to `_repo_root_for_lane_head` (which calls `resolve_canonical_root`) when `request.repo_root` is None. Pass `identity.repo_root` from the transactional doors, as WP17 does for authority.
3. **Consolidation conflicts.** Expect 4 conflicts on the door lines between lane-d and lane-q: 2 in `coordination/status_transition.py`, 2 in `status/emit.py`. Resolve each by keeping both calls.
4. **Two non-blocking review notes on WP17:**
   - no test covers the step role for `implement`;
   - the batch-door test doesn't show where held state is read from.
5. **Follow-ups from the WP01 review:**
   - the staging-cache key leaves out `tests/_support/mission_definition.py`;
   - the cache is never pruned and is not read-only;
   - `reconstruction_seed._row` is still hand-built (WP05 will touch it);
   - the owned review-prompt cases were narrowed.
6. **Follow-ups from the WP11 and WP16 reviews:**
   - the review-range pathspec leaves out out-of-map files and `.kittify/`;
   - WP11's network notice is not gated on `guard.asset`.
7. WP18 dropped `test_status_lanes_holds_no_hand_typed_lane_list` and its detector. `status_lanes.py` is now the one literal source. Consider a guard that no other `src/` module hand-types the lane set: either re-point the detector at every module except `status_lanes.py`, or accept that review covers it.
8. Option C (Events 13 full cut): re-plan WP05 onward around the generated clients once the interface is agreed. `dossier/events.py`'s emitters have no callers and no consumer, so delete them.
9. Recapture the integration_next shard timings: `capture_shard_timings.py --suite integration_next`. Four new tests/next files from WP03/04/11/16/17 have no timing yet.
10. Add `spec-kitty mission grant` and `mission-type grant` to the CLI reference docs. They come from WP03; `test_docs_cli_reference_parity` is red until then.
11. The repurposed `tests (contract tools)` CI job (WP05) now runs Core's contract check against Events. Confirm it in the pre-PR review.
- WP05 approved: add the ci-shard-recapture capture-module service builds for the status module
