---
affected_files: []
cycle_number: 1
mission_slug: lifecycle-consumption-and-legality-01MAMSVZ
reproduction_command:
reviewed_at: '2026-12-24T21:46:19Z'
reviewer_agent: claude:claude-opus-5-5:reviewer-renata
wp_id: WP01
---

# WP01 review feedback (cycle 1): re-cycle for an identity record, code unchanged

**Outcome: the code passed review.** The only blocker is how the implementer identity was recorded. The Operator ruled on 24 Dec 2026: re-cycle WP01.

## Required change: the only one

The implementer claim was recorded as bare `claude`, with no model and no profile (`planned -> claimed` and `claimed -> in_progress` both carry `{tool: claude, model: null, profile: null}`). Under #6715 (`status.review_separation`), a segment recorded on one side only never separates two identities. So no `claude` reviewer can be shown independent of that claim, and consolidation would refuse `REVIEW_NOT_INDEPENDENT`.

To fix it:
- Re-claim WP01 with the full identity: `spec-kitty agent action implement WP01 --mission lifecycle-consumption-and-legality-01MAMSVZ --agent claude:<model>:implementer-ivan:implementer`.
- Re-submit the **same code, unchanged** (lane-a `c158814d`). Do not rework anything below.

## What the review found (reviewer-renata, `claude:claude-opus-5-5:reviewer-renata:reviewer`)

**These pass:**
- **C-005.** States, initial state and edges are read at run time from `spec_kitty_events` (`lifecycle_definition.py:115-121`). Research-inquiry is refused as `LIFECYCLE_NOT_RECORDABLE`.
- **C-006, U1.** `asset:` guards are refused as `GUARD_ASSET_UNSUPPORTED`. `GUARD_NOT_APPLICABLE_TO_STEP` is added.
- **#8524.** The guard and repeated-event refusals are removed, and the removal is named. Two unguarded transitions on one event are still refused (`mission_definition.py:580-583`).
- **U2.** `legacy_interpretation` derives the incumbent machine from `wp_state` without copying it. The layer rules hold.
- **Fingerprint.** It covers the lifecycle and guard files.
- **Refusals.** 25 planted refusals, each refused with its code, nothing placed.
- **D9.** Pack-root supply places a self-contained copy.
- **Lint and types.** ruff, ruff format and mypy are clean, with no new suppressions.

**Tests run:**
- WP01's own test files: 161 passed.
- `tests/next`: 645 passed, 1 skipped.
- `make test-fast`: 3077 passed, 9 skipped.
- Layer, shared-package-boundary and terminology gates: 165 passed.
- Blast radius: 3818 passed, 5 failed.
  - 4 are the expected failures in WP02's tests, which WP02 re-pins.
  - 1, `test_owned_next_runtime::test_unbound_legacy_run_is_adopted_under_the_verified_fact`, also fails on base `06becfcc`.

**Non-blocking notes (no action required in WP01):**
1. `RecordedLifecycle.edges_from` and `terminal_states` have no production caller yet. WP04 or WP06 should use them or drop them.
2. The `renamed-dev` fixture duplicates about 360K of prompts identical to `software-dev`'s.
3. `_ALLOWED_TRANSITIONS` is a private name in Events.
4. A qualified reference to another pack resolves to this pack's file with the same bare id.
5. The comment at `lifecycle_definition.py:118` ("unforced edges") is loose: three review-rejection pairs need `force`. WP04 must keep forcing those pairs.
