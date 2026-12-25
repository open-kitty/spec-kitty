---
affected_files: []
cycle_number: 1
mission_slug: authored-states-and-asset-guards-01MAPJKZ
reproduction_command:
reviewed_at: '2026-12-25T22:41:32Z'
reviewer_agent: claude
wp_id: WP04
---

# WP04 review — changes requested (reviewer-renata)

Reviewed range ad52c3ec02b7..35ec0a0550. The core design is right and I verified it in the code:
- The four outcomes are distinct (REFUSAL_CODES). `unauthorised` is decided from `recorded_grant` before any runner is built, so nothing runs. `counts_as_pass` lets only INDETERMINATE + `on_indeterminate: pass` through. A guard with no verdict refuses whatever `on_indeterminate` says.
- Parameters are only `repository_root`, `mission_directory`, `work_package_id` and `workspace`; the workspace comes through `resolve_workspace_for_wp`. There is no branch on a Mission Type or a state name.
- All four status doors call `_asset_guard_verdicts` before `feature_status_lock` or `_acquire_status_transaction`: flat single, flat batch, transactional single and transactional batch. The pipeline only reads the verdicts. A held state that moved finds no verdict for its edge and refuses with `GUARD_STATE_MOVED`, with no re-run.
- The grant is read from the verified `frozen_definition` and decided by `recorded_grant` presence. Digest and revision are never compared (my WP03 note holds).
- The wp04_held allowlist category is removed, and the runner has live `src/` callers.

Blast radius: tests/status, tests/next, tests/runtime, tests/specify_cli/coordination, the move-task tests and the review durability matrix: 6116 passed, 25 skipped. The architectural gates (dead symbols, allowlist contract and loader, layer rules) pass: 157. ruff and format are clean. mypy shows only 6 pre-existing no-any-return errors on untouched lines.

## Blocking

**Issue 1: WP03's grant test module no longer collects.**
`tests/specify_cli/cli/commands/test_mission_type_execution_grant.py` (merged into this lane from WP03) still does
`from tests.next.test_asset_carriage import ... asset_guards_load ...` and uses `@pytest.mark.usefixtures("asset_guards_load")`. Deleting the fixture made it an ImportError at collection:
```
ERROR tests/specify_cli/cli/commands/test_mission_type_execution_grant.py
ImportError: cannot import name 'asset_guards_load' from 'tests.next.test_asset_carriage'
```
That silently drops all of WP03's FR-007 tests: `--trust-assets`, `init`, the project grant, and "the activation alone grants nothing". None of the suites in your recorded runs includes this file.

Fix: remove the import, the `__all__ = ["asset_guards_load"]` line and every `usefixtures("asset_guards_load")` marker. Run the file and confirm it passes without the stand-in, now that T017 accepts asset guards at load.

**Issue 2: the `move-task --json` `code` changes for refusals that are not asset-guard outcomes.**
`_transition_error_diagnostic` takes `code` from any leading `[CODE]` in the TransitionError message. Two pre-existing refusals now change their `code` from `invalid_transition`:
- Every guard refusal on a recorded lifecycle, built-ins included. `transitions._guards_verdict` now prefixes all of them, so a failing `dependency-ready` or pre-review guard reports `code: GUARD_FAILED` (or `GUARD_UNAVAILABLE` for an indeterminate built-in).
- The existing unreadable-definition refusal in `emit._resolve_work_package_lifecycle` (`[MISSION_DEFINITION_…] Cannot decide the move…`) now reports that code.

contracts/cli.md scopes `GUARD_FAILED`, `GUARD_UNAVAILABLE` and `GUARD_UNAUTHORISED` to "an asset guard's outcome". Consumers that branch on `code == "invalid_transition"`, such as the orchestrator and the durability matrix's `{"invalid_transition", "state_refusal"}` set, get a different value for refusals that did not change.

Fix, either:
- (preferred, additive) keep `code: invalid_transition` for every TransitionError, and expose the named code(s) in a new field (`codes`, or `refusal_code`); or
- set `code` from the bracket only when it is one of the asset-guard codes or `GUARD_STATE_MOVED`, and only when the refusing guard is an asset guard. Built-in refusals keep `invalid_transition`.

Add a move-task `--json` test that a built-in guard refusal on a recorded lifecycle still reports `code: invalid_transition`. Also say in the history whether the human-readable prefix on built-in refusals (`[GUARD_FAILED] Transition …`) is intended.

## Residuals — judged acceptable (record them in the history; WP11/WP12 to name them)

- **Forced moves skip asset guards.** Acceptable: `force` has always bridged guards, and it is a recorded operator act with actor and reason. WP11 must name the skipped guard so the bypass is visible.
- **`next` fallback.** With no previewed plan (`PLAN_UNAVAILABLE_ERRORS`), a step's asset guard may run under the run-cursor lock. Not a blocker: R-5 names the ledger (status) lock and the commit transaction, and neither is held there. It happens only on a degraded path, and it is bounded by limit + 2 s. State it as a residual and keep the planned path as the norm.
- **Pack names in the guard/1 input.** `guard` and `mission_type` refs use the grant's pack. For a directory supply that is the Mission Type id, and for a cross-pack guard it is not the guard's own pack. The input stays schema-valid and the grant is still bound by the fingerprint. Prefer the recorded guard's pack when the definition carries one; otherwise note it.
- **State check by edge lookup.** `GUARD_STATE_MOVED` is detected by looking up the edge, so a WP that went A → B → A between evaluation and lock (an ABA change) is not detected. Note it.
