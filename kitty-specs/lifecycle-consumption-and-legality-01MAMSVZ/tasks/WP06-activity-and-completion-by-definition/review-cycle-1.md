---
affected_files: []
cycle_number: 1
mission_slug: lifecycle-consumption-and-legality-01MAMSVZ
reproduction_command:
reviewed_at: '2026-12-25T01:06:01Z'
reviewer_agent: claude:claude-opus-5-5:reviewer-renata:reviewer
wp_id: WP06
---

# WP06 review, cycle 1: changes requested

Reviewer: claude:claude-opus-5-5:reviewer-renata:reviewer. Implementer: claude:claude-opus-5-5:implementer-ivan:implementer.
Review range: 5493ee7d65ee..799c71bbfca3 (recorded; one implementation commit, 799c71bb). The lane head after it (0ac4e262) adds only status files. The resolution merge ef764e7a has an empty remerge diff.

The core design holds up. The legacy reading is confined to `lifecycle_definition.legacy_step_work` and `legacy_interpretation`. The NFR-002 ratchets pass, unchanged since main. The journeys are real controls: 13 of 31 fail on the pre-WP06 source. Seven changes are required (R1–R7). R1 is the known SR-2 red. R2–R4 are regressions on Missions with a recorded lifecycle.

## Required changes

**R1. SR-2 is red: `tests/architectural/test_status_module_boundary.py::test_ast_scan_no_direct_status_imports_repo_wide`.**
`src/runtime/next/runtime_bridge_engine.py:104-106` imports `specify_cli.status.guards`, `specify_cli.status.guards.builtins` and `specify_cli.status.guards.evaluation` directly. WP05 introduced this and it carries onto lane-f; lane-d is green.
Fix: add `GuardInputs`, `TransitionEdge`, `decide`, `evaluate`, `GuardResult` and `GuardOutcome` to `specify_cli.status.__all__`, re-exported from `status/guards`. Then import them from the `specify_cli.status` facade in `runtime_bridge_engine.py`. Do not add an allow-list entry (`_WP10_DEFERRED_FILES`). I checked that none of these names is already on the facade.
Coordination note: `runtime_bridge_engine.py` and `status/__init__.py` are outside WP06's owned files. Name the fix as a coordination item in the for_review note.

**R2. A recorded Mission's review prompt drops the review range and the owned refusal.**
In `src/runtime/next/prompt_builder.py:182-185`, `_review_command_lines` runs only when `not work.recorded`. So a Mission with a recorded lifecycle loses two things in `next`'s review prompt:
- the review range (`render_review_context`, #7403);
- the `OWNED_REVIEW_BASE_UNAVAILABLE` refusal on an owned `single_branch` checkout (operator ruling Q9).

Neither is "Core's review-specific shell text" in plan D5's sense. Both are facts Core computes, and a definition prompt cannot carry them.
Fix: keep the range block and the refusal for every step whose verb is review (`work.verb(action) == REVIEW_VERB`), recorded or not. Drop only the incumbent APPROVE/REJECT command text.
Test: a journey asserting the range block on the renamed `inspect` prompt, and an owned-checkout refusal.

**R3. The start-of-review move bypasses `agent action review`.**
`prompt_builder.py:236-263`, `_declared_move_lines`, prints every move that does not leave the initial state as a bare `move-task`. For the review step dispatched at `for_review`, the prompt tells the agent to run `spec-kitty agent tasks move-task WP01 --to in_review`; the journey asserts exactly this at `tests/next/test_definition_driven_steps.py:262`. That route skips what `agent action review` does on the start of review:
- the review claim;
- the origin-freshness evidence gate (#5780);
- the review range.

The claim is already special-cased through the claim verb.
Fix: render a move out of a step's entry state (`StepWork.entry_states()`) through the step's verb, `agent action <work.verb(step)> <WP> ...`. Use `move-task` only for the other moves.

**R4. A recorded Mission reports a held `in_review` package as a lost race.**
I ran `decide_next` against the journey scaffold with one WP standing in `in_review`, with `software-dev` recorded.
- Recorded: `blocked: Board reported a work package for step 'review' but none was found on re-read.`
- Incumbent (no lifecycle): `No actionable work package (review in progress)`.

The cause: `MissionWork.activity("in_review")` returns review (`lifecycle_definition.py:923-936`), because review declares moves out of `in_review`. So `_held_step_sentinel` (`runtime_bridge_decision_mapping.py:143`) never fires. `_resolve_wp_board_step_action` (`runtime_bridge_decision_mapping.py:541-560`) searches only entry states and then falls to the race floor at :556-560.
Fix: when the step's only packages stand in non-entry states that its own moves took them to, report them as held. Give the `blocked:<step>_in_progress` sentinel, or the FR-016 not-dispatchable answer naming the WP and lane. Do not use the race text.
Test: a journey for an `in_review`-only board through `decide_next`, on both definitions.

**R5. Behaviour differences from C-004 are missing from the release notes.**
C-004 requires every difference from today in the release notes. `8538.changed.md` names two: implement can be left while WPs are `in_review`, and review counts any cancel. On a recorded foundation lifecycle I also found two that are unlisted:
- **`blocked` packages are handed out.** Implement declares `blocked -> in_progress` and `blocked` is an entry state, so `next` dispatches a blocked WP to implement. My probe: `step implement implement WP01`. The incumbent answers `No actionable work package (no actionable wp)`. Add this to the release notes. Add a journey showing that `agent action implement` then accepts that WP and moves it (`blocked -> in_progress`), so the hand-out is not a dead end. Or, if it is refused, fix one side.
- **`in_review` changes the board's answer.** It names `review` and a resume path instead of `blocked: review in progress`, once R4 is fixed.

The legacy completion-failure text also changed, which `tests/runtime/test_wp_driven_guard.py` shows: "Not all work packages have required status (for_review, approved, or done)" became "Not every work package stands in a state that completes step 'implement' (...)". This is a user-visible change on Missions recorded without a lifecycle. Either keep the old text on the legacy reading (NFR-002) or list the change in the notes.

**R6. Name the CLI-verb residual in `mission_runtime/resolution.py` (deviation d).**
`resolution.py:832-841` and `:1061-1078` still pick the WP for `agent action implement` and `agent action review` by fixed lanes (planned/in_progress; for_review). They also print fixed approve and reject commands. Plan D5 says they resolve through D3. Leaving the file alone because `mission_runtime` may not import `runtime` is a sound reason.
Fix: add a code comment at both sites naming the residual and its issue (#8447 or a new one), and add a line under "Still to come" in `docs/architecture/definition-driven-execution.md`. As it stands, the doc says `legacy_step_work` is "the only place a step id selects behaviour" (true) without mentioning that the verbs still pick by lane. The orchestrator should record the deviation against D5.

**R7. Make the WHEN DONE commands runnable as written, or stop saying so (deviation e).**
`_declared_move_lines` (`prompt_builder.py:236-263`) is preceded by `_RUN_AS_WRITTEN_LINE`. But a bare `move-task <WP> --to planned` or `--to in_progress` out of `in_review` is refused without `--review-feedback-file`. The D2 integrity checks require a review result on every exit from `in_review`, which Core keeps. The incumbent printed the flags.
Fix: carry the inputs Core's own integrity checks need on each printed move (D2 is keyed on the nine names, which is allowed in S1). Otherwise, drop the "as written" line for these moves.

## Non-blocking (fix if cheap)

- **N1.** `src/runtime/next/runtime_bridge.py:12`. The module docstring still says "WP-level iteration within 'implement' and 'review' steps".
- **N2.** `decision.py:623` `_wp_step_action` hands out from `_dispatch_states` without asking `MissionWork.activity()` (deviation f). For the foundation this equals the board, because no entry state is named by the step's own `completes_when`. A definition where one is would be handed out by `next` while `activity_board` says otherwise. Filtering through `activity()` would keep one rule.
- **N3.** `mission_work_for` reads the recorded definition again on each call. One `decide_next` reaches it several times (`_ctx_work`, `_resolve_planned_wp_workspace`, `_build_wp_prompt`, `_after_work_packages_step`). This is not a correctness issue. Consider threading `work` through.
- **N4.** `workflow_executor.py:848-850` adds three `# noqa: PLC0415` without an inline rationale. This matches the file's existing convention, but CLAUDE.md asks for one.
- **N5.** SC-001's control goes through `move-task` only on the renamed definition (`in_review -> planned`). That is acceptable, since `renamed-dev` carries the foundation lifecycle. Still, no journey drives software-dev planned→approved through `move-task` from the recorded lifecycle. If WP04 already has one, cite it in the WP06 history; otherwise add one.

## Deviations

- **(a) A step whose `completes_when` names the standing is not its activity.** This is faithful to FR-005 read together with D4. Without it, every `approved` WP would be review's activity (review declares `approved -> planned` and `approved -> in_progress`), and the board would never reach accept. The orchestrator should record it as a D3 refinement. It needs no Operator decision.
- **(b) Held WPs: no actor check.** D3 says claim binding excludes WPs held by another actor (umbrella D-9d). The implementation holds by state (entry vs non-entry states) and checks no actor. Hand-out behaviour equals the incumbent's FR-012a, but the plan text promises an actor rule. **Needs an Operator decision:** either state-based holding satisfies D-9d, or the actor rule is implemented.
- **(c) #8454 A4 kept.** `runtime_bridge.py:1436` and `runtime_bridge_guards.py`: a WP-moving step in a Mission with no WPs is not left. This contradicts D4's "(true when there are no WPs)", which sits inside an Operator-ruled decision. **Needs an Operator decision** on which ruling governs.
- **(d) resolution.py unchanged.** The layer reason is sound. See R6.
- **(e) D5 generic lines are literal moves only.** This is faithful to D5's wording, but it produces refused commands and bypasses `agent action review`. See R3 and R7. No Operator decision needed.
- **(f) activity_board is not filtered by step.** Acceptable for S1. See N2.

## Anti-pattern checklist

1. Dead code: PASS. The dead-symbols gate is red only on WP03's five `status.guards` names, fixed on lane-c (3696437f). WP06 adds none.
2. Synthetic fixture: PASS. The journeys drive `query_current_state`, `decide_next` and the move-task CLI against real git repositories.
3. Silent empty return: PASS. The read-error fallbacks in `decision.py` `mission_work_for` and `mission_work_at` log and fall to the legacy reading, as documented.
4. FR coverage: PASS for FR-005 and FR-003 (journeys).
5. Frozen surface: PASS.
6. Locked decision: FAIL on R2. Q9's owned refusal is lost on recorded Missions.
7. Shared-file ownership: FAIL until R1's coordination note is recorded.
8. Production fragility: PASS. `_authored_step_lines` raises `MissionDefinitionNotFoundError`, a named refusal.

## Tests I ran (lane-f, `.venv`, `uv sync --frozen --all-extras`)

- `pytest tests/next/test_definition_driven_steps.py`: 31 passed.
- The same file against the pre-WP06 source (worktree at 5493ee7d): 13 failed, 18 passed. This matches the implementer's claim.
- `make test-fast`: 3107 passed, 9 skipped.
- `pytest -n 8 --dist loadfile tests/next tests/runtime tests/kernel tests/status`: 6074 passed, 12 skipped. This includes the unchanged ratchets `test_finalized_task_routing`, `test_next_dependency_wedge_5669`, `test_advance_guard_*` and `test_runtime_bridge_cancel_provenance`.
- 32 CLI-side test files that reference `workflow_cores`, the prompt builders or `next_invocation_lifecycle`: 560 passed, 118 skipped.
- `test_layer_rules.py`, `test_status_module_boundary.py`, `test_no_dead_symbols.py`: 2 failed, 115 passed. The failures are SR-2 (R1) and WP03's five dead names.
- `test_mission_runtime_surface.py`, `test_execution_mode_no_redrift.py`: 12 passed.
- `ruff check`, `ruff format --check` and `mypy` on the changed files: clean.
- Deletion of `kernel/mission_runtime_shape.py`: complete. No references remain outside `removed_tests.json` and the generated `.github/ci-shard-timings.json`.
