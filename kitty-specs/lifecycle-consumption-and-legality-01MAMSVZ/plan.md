# Implementation Plan: Lifecycle consumption and legality

**Branch**: `kitty/mission-lifecycle-consumption-and-legality-01MAMSVZ` | **Date**: 2026-12-24 | **Spec**: [spec.md](./spec.md)
**Input**: the spec (FR-001 to FR-007, C-001 to C-007); the umbrella `definition-driven-work-package-execution-01MAMCBB` (plan, research R-3/R-4/R-9, data model, slice briefs WP01–WP05); the amendments on #8538. A read-only planning survey of main `cf4b560f` produced the design below. The orchestrator re-checked its load-bearing claims: the `mission_next` models are closed, and `move-task` validates against Events 12's `_ALLOWED_TRANSITIONS`.

## Summary

A Mission's recorded definition becomes self-contained (lifecycle, guards). Core then decides three things from it: Work Package legality, the step a WP's work belongs to, and when a step is left. No step id and no fixed edge table is involved. Missions recorded without a lifecycle run through one confined legacy function until S4's migration (umbrella C-013) deletes it.

## Technical Context

**Language/Version**: Python 3.11+.
**Primary dependencies**: openkitty-charter-client 0.2.0rc10, spec-kitty-events 12.x, and jsonschema, which is already installed.
**Storage**:
- `kitty-specs/<m>/mission-type/`, extended with `lifecycles/` and `guards/`;
- `status.events.jsonl`, unchanged;
- `mission-events.jsonl` (#8497), unchanged shapes.

**Testing**: ATDD at `agent mission create`, `mission-type add`, `move-task` and `next`. Plus the targeted module suites and the specific architectural gates each WP touches.
**Constraints**: spec C-001 to C-007.

## Charter Check

| Rule | How it's met |
|---|---|
| Single canonical authority | The recorded lifecycle is the one source. `transitions.py` and `wp_state.py` decide only through `legacy_interpretation()`, and S4 deletes it. Charter's served form is written as authored files and read by the one reader. |
| Architectural alignment | No Charter field is added. Events shapes are unchanged. Guards record nothing. |
| ATDD-first | Each WP opens with its acceptance test at the public entry. |
| Purpose before proxy | Tests that pin the incumbent machine are kept only as legacy ratchets (NFR-002) or re-pinned. `test_mission_runtime_shape.py` is deleted with its subject. |
| NO_FULL_HEAVY_SUITES_IN_MISSION | Targeted runs only. |

## Design decisions

These are the planning survey's eight questions, settled. Each one cites the Operator ruling it rests on, or says it is mine.

- **D1, FR-006 recording (Operator, 24 Dec).** The step transition taken (from, to, event) goes into the existing `mission_next` shapes. Guard outcomes follow spec-kitty-events #393.
- **D2, Core integrity checks (mine).** Kept for every Mission:
  - genesis target;
  - force needs an actor and a reason;
  - `REVIEW_REF_REQUIRED_EDGES`;
  - `review_result` on every exit from `in_review`.

  The last two are keyed on incumbent names. They're correct while only the nine names are recordable (C-005), and S4/S5 re-home them as facts.
- **D3, a WP's activity (mine; refines umbrella D-9a).**
  - *Amended 25 Dec (Operator ruling on WP06 review):* in S1 a held WP is held by state only, as today: it is not handed out again, whoever holds it. The per-actor rule of umbrella D-9d is a follow-up on #8538.
  - The activity is the first step, in declaration order, whose declared moves include an edge leaving the WP's standing. Guards are evaluated when the move is attempted, not when choosing the activity.
  - This keeps resume working: an `in_progress` WP's only move, `→ for_review`, is guarded by `implementation-ready`, which fails until the work is done.
  - Claim binding excludes WPs held by another actor (D-9d).
- **D4, completion (Operator, 24 Dec: authored meaning).** A step is left only when every WP's standing is in its `completes_when` (true when there are no WPs, for a step that declares no WP moves) and the guards on the chosen transition pass. A step with moves and no `completes_when` gets no completion rule from Core.
  - *Amended 25 Dec (Operator ruling on WP06 review):* a step that declares WP moves is not left while the Mission has no WPs (the #8454 A4 rule stays). A step whose `completes_when` already names a WP's state is not that WP's activity (D3 refinement, faithful to D4).
- **D5, prompts and CLI verbs (mine).**
  - A WP prompt is the step's authored prompt plus Core's generic lines: the WP, its standing, and one `move-task` line per declared move from that standing.
  - Core's review-specific shell text is removed; the definition's review prompt carries it.
  - `agent action implement` and `agent action review` stay as CLI entry points. They resolve the WP and step through D3.
  - Step-id keying for analyze, tasks and accept (`STEP_GUARDS`, `_ACCEPT_STEP_ID`) is outside WP iteration. It is a named residual (#8447), not S1.
- **D6, `review-approved` (mine, C-007).** At the move it keeps today's predicate. Independence stays at consolidation until S4.
- **D7, asset guards (mine, C-006).** Refused by name in S1. Execution and trust land with S5.
- **D8, recordability (mine, C-005).** Refused as `LIFECYCLE_NOT_RECORDABLE`:
  - states outside the nine;
  - `initial` other than `planned`;
  - an edge outside Events 12's `_ALLOWED_TRANSITIONS`.
- **D9, supplying from a pack (mine).** `mission-type add <pack-root> --mission-type <id>` resolves the type's lifecycle and guards from the pack's `lifecycles/` and `guards/`, and records a self-contained copy. A definition directory supplied on its own must carry them itself.

## Work packages

| WP | Delivers | Depends on |
|---|---|---|
| WP01 | Record layout and loader: `lifecycle_definition.py` (`RecordedLifecycle`, expansion, invariants, refusal codes), `mission_definition.py` fields and types, pack-root supply (D9), upgrade guide and changelog (FR-007) | none |
| WP02 | The Charter route writes the served lifecycle and guards as authored files; provenance gains `lifecycle_pack` | WP01 |
| WP03 | Guard evaluation: `status/guards/` with context, the six builtins and `decide()`. No asset runner (D7) | WP01 |
| WP04 | Legality from the record (`validate_transition(..., lifecycle=)` required keyword, seeding, `legacy_interpretation()`) | WP01, WP03 |
| WP05 | Guarded step transitions in the engine (`PromptTransition.guards`, `select_transition` chooser, `check_reported_event`); the transition taken recorded (D1) | WP01, WP03 |
| WP06 | Activity selection and step completion from the definition across `runtime_bridge*`, `decision`, `prompt_builder`, `next_invocation_lifecycle`, `resolution`, `workflow_cores`/`workflow_executor`; `kernel/mission_runtime_shape.py` deleted; the journeys | WP04, WP05 |

The owned files, test judgments and per-WP details are in `tasks/`.

## Risks

- `_should_advance_wp_step`, `_state_to_action` and `_finalized_task_board_override_step` are monkeypatched by about 20 test files. They keep their names and signatures, and their bodies delegate to the new logic.
- The SC-001 positive control must remove the move along with the edge. Otherwise it is a load refusal rather than a move refusal.
- Behaviour differences from #502's authored completion (C-004) go in the release notes. Open Packs #505 asks whether they are intended.
