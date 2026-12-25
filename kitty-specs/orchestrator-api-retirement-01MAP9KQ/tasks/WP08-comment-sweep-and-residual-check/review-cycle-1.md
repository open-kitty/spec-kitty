---
affected_files: []
cycle_number: 1
mission_slug: orchestrator-api-retirement-01MAP9KQ
reproduction_command:
reviewed_at: '2026-12-25T20:27:23Z'
reviewer_agent: claude:claude-opus-5-5:reviewer-renata
wp_id: WP08
---

# WP08 review feedback (cycle 1): REJECT

Reviewer: reviewer-renata (claude-opus-5-5). Range reviewed: `87fe713764fb..1b5a100084b8`.

The `src/` sweep is clean: 95 of the 98 changed `.py` files are AST-identical to the base with
docstrings removed, and the other three are the permitted test exceptions. One item on the
hand-over list is not met, so this is a rejection.

## Must fix

1. **`docs/changelog/unreleased/orchestrator-independence-cause.fixed.md` still contradicts
   `8569.breaking.md`.** This fragment is item 1 on the hand-over list ("reconcile ... so the
   assembled release notes do not contradict `8569.breaking.md`"). The edit removed only the
   `consolidate-mission` clause. What is left still says:
   - "The external Orchestrator docs give the one cause ... **After:** they give the one cause". WP07
     (`e55d63f037`) deleted those pages: `docs/guides/how-to/collaboration/run-external-orchestrator.md`,
     `build-custom-orchestrator.md` and `docs/guides/tutorials/orchestrator-quickstart.md`. In 4.0.0
     no page says this.
   - "The integration stays experimental and unqualified for 4.0.0". That conflicts with
     `docs/architecture/multi-agent-orchestration.md:25` and `SECURITY-POSITION.md:21`, which say the
     external `spec-kitty-orchestrator` provider is archived and the interface it used is withdrawn.

   The whole entry describes documentation of the withdrawn surface, and once the API-only content
   is removed nothing true is left. Delete the fragment, as you did for `8534.fixed.md`, and record
   why in `add-history`. If you think part of the entry still applies to 4.0.0, reword it so it
   names only surfaces that ship, and escalate the wording.

## Should fix (low; out-of-map is fine, or hand it over)

2. `tests/consolidation/test_lane_cleanup_kept_report.py:302`: `lane_cleanup_json` has no caller
   (its new docstring says so: "no caller since #8569"). A docstring that records dead test code is
   a proxy for removing the code. Delete the helper as a recorded out-of-map item, or hand it over
   to a later work package. Do not leave a documented dead function.

## Notes (no action needed for approval)

- Not caused by WP08: `make docs-lint` fails because the generated glossary
  `src/specify_cli/.contextive/orchestration.yml` is stale. It has been stale since WP07 edited
  `docs/context/orchestration.md` (`e55d63f037`), and WP08 touches neither file. Spelling and
  changelog style pass: 0 errors, and the 9 length warnings are pre-existing.
  Regenerate it with `python scripts/generate_contextive_glossaries.py generate` in whichever
  work package owns it, or report it to the orchestrator.
- Nit: `core/paths.py` `resolve_merge_target_branch` now says it is the single source "for every
  `spec-kitty consolidate` step". That is true but narrower than its real callers, which also
  include `mission_finalize*` and `core/checkout_identity`.
- Nit: in the `approved_bound.render_refusals` docstring, "the code a reader of the text takes" is
  awkward. "the first code" would read better.

## Verified first-hand (no change needed)

- Shown by AST comparison with docstrings stripped: no non-docstring change in any `src/` `.py`
  file. Comments are not in the AST, so they were spot-checked by hand instead. About 15 rewritten
  claims were checked against the code and are true: for-review gate callers, the
  `claim_policy_metadata(None, ...)` call in `agent status emit`, `record_tip_for_wp`'s only caller,
  `resolve_declared_mid8` in `resolve_handle_to_read_path`, the `predict_lane_worktree` callers, the
  single-writer test scope, `TOPOLOGY_HELP` users, `merge_record_key` callers, `BANNED_FLAGS` absent,
  and the upgrade notice.
- SC-008 control, re-proved with a throwaway variant that has since been deleted: stubbing only the
  seam leaves no leak, stubbing only canonicalization leaves no leak, and stubbing both leaks. The new
  comment is true and the dropped stubs were unnecessary.
- The `corr-<uuid>` rule is dead: no `src` code emits it and no fixture contains `<CORRELATION_ID>`.
  `_execute_lane_merge` is gone from `src`.
- `declared_diffs.json` sha `1509de23...` matches the shipped asset. `historical_skill_renders.json`
  is append-only: it keeps the earlier `6c7ed1fc...` and the list stays sorted.
- AGENTS.md has only the one wording fix, and the sentence now reads cleanly.
  `test_egress_consent_boundary.py` is untouched.
- The residual grep (867 lines) fits the classification. No hit describes the interface as live.

## Orchestrator routing (added to this feedback)

- **Medium:** delete `docs/changelog/unreleased/orchestrator-independence-cause.fixed.md`, as was done for `8534.fixed.md`. It is entirely about the Orchestrator docs, which are now deleted. Record why with `add-history`.
- **Low:** delete the dead helper `tests/consolidation/test_lane_cleanup_kept_report.py::lane_cleanup_json`. It has no caller.
- **Routed here:** regenerate `src/specify_cli/.contextive/orchestration.yml` with `python scripts/generate_contextive_glossaries.py generate`. It went stale when WP07 edited `docs/context/orchestration.md`. Then run `make docs-lint`. This is out-of-map; record it.
- **Nits:** optional.
