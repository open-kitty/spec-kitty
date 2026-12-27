---
work_package_id: WP06
title: The work-package ledger through the Events services
dependencies:
- WP01
- WP04
- WP05
requirement_refs:
- C-010
- FR-001
- FR-002
- FR-004
- FR-009
- FR-019
- FR-020
- FR-021
- FR-022
- FR-024
- FR-025
planning_base_branch: feat/authored-states-and-asset-guards
merge_target_branch: feat/authored-states-and-asset-guards
branch_strategy: Planning artifacts for this mission were generated on feat/authored-states-and-asset-guards. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/authored-states-and-asset-guards unless the human explicitly redirects the landing branch.
subtasks:
- T025
- T026
- T093
- T085
- T039
- T040
- T030
- T031
- T032
- T104
- T105
- T106
- T034
- T042
- T027
- T028
- T033
phase: Phase 2 - Events 13
history:
- at: '2026-12-25T19:40:00Z'
  actor: claude
  action: Prompt generated via /spec-kitty.tasks
- at: '2026-12-26T16:00:00Z'
  actor: claude
  action: 'Events 13 readiness amendment: routes by mission_id, MissionOverview, error map corrected (404 for pre-S1b Missions, DM 01MASGBXV8RNGBYRT2MYCZR486), served actor basis (FR-020, DM 01MASGBS5MJAZFXC1VDHY892CD), read-service launcher from spec-kitty-events #434 (DM 01MASGBMSBMAQ1QH8EZ0ZQ6K70)'
- at: '2026-12-26T16:30:00Z'
  actor: claude
  action: 'One-code amendment (DM 01MASHVV1J2M2XNFXT3SX6YT70): 404, EVENTS_12_LOG and ledger: events_12 all give the typed not-found WP07 refuses as MISSION_LEDGER_NOT_FOUND; a 404 never reads as an empty MissionOverview or zero Work Packages (contract line, negative test)'
- at: '2026-12-26T18:30:00Z'
  actor: claude
  action: 'Re-planned for the Events 13.0.0 full cut (Option C, DM 01MASP5FVGR4QYDJE07CQVRAE1): now the work-package ledger cut-over, writes and reads together (Core keeps no reducer): T025-T028, T085, T039, T040 moved in from WP05, T034 from WP07, T042 from WP08; T093 added (claims as annotations in the transition''s unit, implementer at claim, shell_pid int, null release, tracker_refs and release_runtime_claim dropped, session-timestamp rewrite removed); lane_head on every transition; reducer fold deleted, snapshot from WorkPackageState/MissionOverview; history walks over the served history in event_id record order with after= paging; FR-020 revised (full actor served, DM 01MASHG67 rule kept); T029 moved to WP05; depends on WP01, WP04, WP05'
- at: '2026-12-26T19:30:00Z'
  actor: claude
  action: 'Guarantee review applied (Operator rulings, 26 Dec 2026; DMs 01MASSAXYSRYH01CRHPMT1Q9T5, 01MASSBTG68SMCEZDNRXAV42TP, 01MASSCCSRCQKT99VHETGTQFJZ, 01MASSCKJV0A08JZZH0FJP28R1, 01MASSD87T65KYFAC7CHP35E02, 01MASSDEFA844XX33R5JWQA7AR, 01MASSDN0Q7VZ1BD3S90NTC0B6): per-event walks no longer kept with rules unchanged; T032 rewritten (each walker carries its disposition; independence reads every implementer actor of the review cycle); T104 added (force bridges guards only, on declared edges; corrects WP18''s approved test_reopen_pair_in_core.py force test and two S1 tests; no-implementation attestation moved onto the accepting move); T105 added (retire the incumbent methodology, canceled-content and line attribution included); T106 added (re-key the acceptance-coverage invariant onto the authored accepting edge and the execution grant; review range as presentation; interim evidence over the work window); FR-009, FR-024, FR-025 added'
- at: '2026-12-26T21:00:00Z'
  actor: claude
  action: 'Operator rulings applied (26 Dec 2026): Keep the canceled refusal (DM 01MASTTDMKW2N6WMJKJYDT6YP7): CANCELED_REACHABLE_VIA_DEPENDENCY kept narrowly in T105/T106, re-keyed onto the definition''s canceled outcome, without porting line attribution; Yes, refuse by name (DM 01MASTTH4ZTWK1D8WMW98P6M1H): ACCEPTANCE_NOT_DECLARED confirmed; Author them in Open Packs (DM 01MASTTMMYDYFRQFSMWGHN0QE3): escape routes authored upstream in #531, refused until then (T104). Core owner: planner applications (b) and (c) confirmed. Idempotency (Events spike): one Idempotency-Key per logical write, retry test for a lost response and a prefix append (T026)'
- at: '2026-12-26T22:30:00Z'
  actor: claude
  action: 'Operator rulings applied (26 Dec 2026): Both, keep attribution (DM 01MASV9YAKVJ52D6WBXNSCMFQV, superseding DM 01MASSD87T65KYFAC7CHP35E02): T105 no longer retires canceled-content and line attribution, the mixed-lane refusals or the closed world for mixed lanes; T106 re-keys them off state names onto the definition''s canceled outcome and the execution grant, read from wp_history; tests added for a canceled state not named canceled and for a shared lane where an acceptance reaches the canceled content. The canceled-superseded attestation is an open question (plan, Guarantee review). Terminal means terminal (DM 01MASVE6ABTG14NRCDNFDK1V94, narrowing DM 01MASTTMMYDYFRQFSMWGHN0QE3): T104 refuses every move out of done or canceled, forced or authored; the reopen runs from approved -> planned on operator authority.'
- at: '2026-12-26T23:30:00Z'
  actor: claude
  action: 'Operator ruling applied (26 Dec 2026): Keep as an authorised annotation (DM 01MASX80TY8X3N49VD3BSHH2XX) closes the open question. T105 step 7: the canceled-superseded attestation is kept, re-recorded as an annotation on the canceled Work Package through the write seam, on operator authority (WP17 resolver port, asserted for now) with a required reason and the lane_head stamp; consolidate reads it from wp_history; lifts only attribution-evidence refusals, never a FAIL or unreadable history; scoped to its stamp. Tests added. Events dependency: the proposal (1b457fd4) has no open object or authority on annotations; raised in plan C-001.'
agent_profile: python-pedro
authoritative_surface: src/specify_cli/status/
create_intent:
- tests/status/test_events13_write.py
- tests/status/test_read_service_reads.py
execution_mode: code_change
model: ''
owned_files:
- src/specify_cli/status/models.py
- src/specify_cli/status/emit.py
- src/specify_cli/status/transition_pipeline.py
- src/specify_cli/status/wire_payload.py
- src/specify_cli/status/write_service_protocol.py
- src/specify_cli/status/_unsafe.py
- src/specify_cli/status/reducer.py
- src/specify_cli/status/read_surface.py
- src/specify_cli/status/lane_reader.py
- src/specify_cli/status/store.py
- src/specify_cli/status/validate.py
- src/specify_cli/coordination/status_transition.py
- src/specify_cli/cli/commands/agent/tasks_transition_core.py
- src/runtime/next/_internal_runtime/events.py
- src/runtime/next/board_status.py
- src/specify_cli/migration/wp_status_backfill.py
- src/specify_cli/migration/verdict_provenance_backfill.py
- src/specify_cli/migration/backfill_runtime_state.py
- tests/status/test_events13_write.py
- tests/status/test_read_service_reads.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP06 – The work-package ledger through the Events services

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile in the frontmatter (or a user-defined profile), and follow its guidance before reading the rest of this prompt.

- **Profile**: `python-pedro`
- **Role**: `implementer`
- **Agent/tool**: assigned at claim time

If no profile is specified, run `spec-kitty agent profile list` and choose the best match for this WP's `task_type` and `authoritative_surface`.

---

## ⚠️ IMPORTANT: Review Feedback

If this WP was returned from review, the feedback reference is in the status event log (`spec-kitty agent tasks status`). Address every item, and record what you changed with `spec-kitty agent tasks add-history WP06 --note "..."`.

---


> **External gate.** The same Events `v13.0.0-rc.N` as WP05 (spec C-001). Do not claim this WP before WP05 has landed on that rc; if it has not, stop and report.
>
> **Open Packs #531 is PR open-kitty/open-packs#532 (head 2c7a4bc9; Operator-confirmed in its session).** Withdraw: `for_review → in_progress`, event `withdraw`, `authority: operator`, guard `review-ref`. Reopen: the existing `approved → planned` edge, event `reset`, guard `review-ref`, now with `authority: operator` (one entry per edge, so the event keeps its name). `done` and `canceled` stay terminal. T104's and WP13's journeys use these event names once a pin carries them.

> **Open Packs #534 landed on main (22166060, closes #531, 27 Dec).** Every approving edge of the foundation lifecycle (`in_review→approved approve` and `approved→done complete`) now requires `implementation-ready`, `review-approved` and `review-independent`.
>
> Other changes in the lifecycle:
> - approval is allowed only from `in_review`;
> - `blocked→in_progress` is the event `unblock`;
> - `withdraw` and every `reset` require operator authority;
> - `cancel` requires operator authority.
>
> Once an Open Packs release carrying #534 is tagged:
> 1. Re-vendor the fixtures with the same method as WP01, unmodified.
> 2. Retire **both** interim checks, `REVIEW_NOT_INDEPENDENT` and `IMPLEMENTATION_MISSING` (FR-025). Their guarantee is now declared by the definition.
> 3. Re-run the specimen matrix and the WP13 journeys against the new pin.
>
> Until that release exists, keep both interim checks: Core consumes only released definitions.

> **Charter rc.13 / contract-packs rc.8 (27 Dec): published as GitHub pre-releases; they carry the review-independence guard. Open Packs #531 is declaring it.** Re-pin Core's Charter client, service and packs fixtures only once `service-v0.1.0-rc.13` exists, through `spec-kitty service vendor` and the client bump, as WP17 did. Hold until then; the standing hold on charter regenerations also applies. After the re-pin, and once a pinned Open Packs release declares the guard on approving edges, retire Core's interim `REVIEW_NOT_INDEPENDENT` check (FR-025). Do the same for `IMPLEMENTATION_MISSING` once `implementation-ready` is declared. Add Charter's built-in guard id to Core's guard runner.

> **#8598, the issue-verdict gate (Operator, DM 01MAV55HNYEGD9XSX7W1BBVJEH, 27 Dec): fold into S1b-α.** The guarantee is that every issue the Mission cites has a verdict before the Mission lands. `move-task` and `agent status emit` no longer refuse a lane move over `unknown` issue-matrix verdicts; the check stays at `accept` and `consolidate`, and the orchestrator-api accept and consolidate verbs, where it already applies. The board shows the work package's served state. Where the status ledger and `tasks.md` disagree, it reports the disagreement instead of hiding it (a notice, not a second source of truth). Tests:
> - a move to the accepting state with unknown verdicts succeeds;
> - `accept` still refuses;
> - the board flags a WP that `tasks.md` marks done but whose ledger state is not done.

> **Events 13 merged on main (#443, f141778e, 27 Dec).** Contracts `mission-write`, `mission-status` and `service-launch` are at 13.0.0-SNAPSHOT, and COMPATIBILITY.md §13.0.0 lists every break. Pin only the released rc.
>
> **#316 closed: annotations set exactly the slots they carry, in `event_id` order (F7).** A later claim no longer owns the whole claim triple. So T093's claim annotation always carries the full triple: `agent`, `shell_pid` and `shell_pid_created_at`. A release sets each of the three to `null` explicitly. Test that a re-claim by a different agent replaces all three slots and leaves none from the earlier claim.

> **Actor completeness for Charter's independence guard (Charter PR #898, contract-packs rc.8 when released).** The guard compares the transition actors' `role`, `profile` and `tool`, so it is only meaningful if every transition Core writes carries all three. Today Core always writes `tool` and `role`, but `profile` only when `--profile` is given (this Mission's own log: 71 of 95 transitions carry a profile). In T026/T093, write the actor's `profile` on every transition from the resolved agent profile wherever Core knows it (the claim's `agent_profile` slot, the command's `--profile`, the agent config). When a person acts with no agent profile, record the profile `human`, or `operator` when acting on operator authority (Operator, DM 01MAVAQ05FVZTF92BXMWVY8KN1). That way the review-independent guard (Open Packs #534, on `in_review→approved` and `approved→done` with `[[role],[profile,tool]]`) can judge a human reviewer. Leave the profile null only when no profile is known and no person is identified, and say so in the move's output. Test: a human approval of an agent's work passes the guard. Test: a move without `--profile` by an agent whose claim recorded a profile still writes that profile.

> **Events dependency (DM 01MASX80TY8X3N49VD3BSHH2XX).** T105 step 7 records the canceled-superseded attestation as an annotation carrying an attestation object and an `authority` record. The Events 13 interface proposal (`1b457fd4`) has no room for either on annotations (closed `AnnotationDelta`; `policy_metadata` and `authority` are transition-only). The rc this WP integrates must add them (plan C-001); if it does not, follow T105 step 7's fallback. **Settled 26 Dec:** Events accepted it into 13.0.0 (Events Mission `events-13-full-cut-01MASNQX`, FR-003, WP03 T080): `AnnotationRow` gains optional `policy_metadata` (open, Core's vocabulary) and `authority` (`AuthorityRecord`), stored and served as written in history, projecting into no slot; a malformed `authority` is refused 400. The interim refusal applies only if the pinned rc lacks them.

> **Re-planned 26 Dec 2026 for the Events 13.0.0 full cut** (Operator ruling, Option C; Decision Moment 01MASP5FVGR4QYDJE07CQVRAE1). "The proposal" is spec-kitty-events `kitty-specs/events-13-full-cut-01MASNQX/research/interface-proposal.md`, revision 2 (`f1ce85ae`). This WP is the **work-package ledger cut-over**: Core's writes and reads of work-package rows move to the services together, because Core keeps no reducer of its own (Operator ruling Q1, "Core interprets"), so a write path without the read path leaves nothing green. It is the largest WP of the Mission (XL): keep each test repair behaviour-preserving, and record the sequence.

## Objectives & Success Criteria

- **Writes (FR-001, FR-022).** Every work-package row Core writes is a generated `TransitionRow` or `AnnotationRow` request, sent through WP05's write seam:
  - `kind` on every row; `mission_id` (the path's), `wp_id`, `definition` `{lifecycle_id, definition_ref, revision}`, authored state names, `from_lane: null` when the Work Package holds no state; `reason_source` written where Core has one; **no** `mission_slug` or `feature_slug`, no `event_id`, no `idempotency_key` in a row;
  - `at` in the profile `YYYY-MM-DDTHH:MM:SS[.f]+00:00`, never earlier than the Work Package's last applied transition (`at_regressed`), at most 5 minutes ahead of the service clock;
  - `policy_metadata.lane_head` on **every** transition, planning-lane moves included (proposal §9 item 2);
  - a claim is an annotation in the same unit as its transition, carrying `agent`, `shell_pid` (an integer), `shell_pid_created_at` and `implementer` (item 1 and item 3); a release sends those members as `null`; `tracker_refs`, `tracker_refs_replace` and `release_runtime_claim` are gone (item 6); `review: null` clears the review slot;
  - no top-level session timestamps (item 8: no Core writer sends them); the sanitizer's session-timestamp rewrite goes with the direct-write path;
  - the authority record on each transition that required one (FR-019; T085).
- **Reads (FR-001, FR-021).** The snapshot, `resolve_status_read`, `lane_reader` and the board come from the served projections (`WorkPackageState`, `MissionOverview`). `status/reducer.py`'s fold over `spec_kitty_events.diary` is deleted, with `_project_implementer_attribution`, `_project_cancellation_provenance` and `_reduce_retrospective`. Core re-derives none of the generic projection: current state, claims, annotation slots, subtasks, recorded reviews, cancellation provenance.
- **Per-event walks carry the guarantee review's dispositions (FR-021; plan "Guarantee review").** Nothing is ported because Events stopped holding it (Operator clarification, DM 01MASSAXYSRYH01CRHPMT1Q9T5).
  - **Kept, re-keyed (FR-024; T106).** One generic invariant: only content covered by a recorded acceptance lands. It covers the approval bound (`LANE_MOVED_AFTER_APPROVAL`, fail-closed `APPROVAL_STAMP_MISSING`), `RESOLUTION_MERGE_UNREVIEWED` and work windows. It is keyed on the authored accepting edge and the execution grant, never on a state name, and read from WP05's `wp_history` (§4.2: record order by `event_id`, paged with `after=<event_id>`).
  - **Kept, re-keyed (FR-024; T105 step 7, T106 step 3).** The canceled refusals, even inside an accepted tip: on a shared lane, the per-WP and line attribution (`consolidation/wp_attribution.py`, `line_attribution.py`, `Divergence.canceled_content`, the mixed-lane attribution refusals, the closed world for mixed lanes); through a fully canceled dependency lane, `CANCELED_REACHABLE_VIA_DEPENDENCY` (Operator rulings "Keep the canceled refusal" and "Both, keep attribution", DMs 01MASTTDMKW2N6WMJKJYDT6YP7, 01MASV9YAKVJ52D6WBXNSCMFQV). "Canceled" is the definition's canceled outcome, never the name.
  - **Kept as presentation (T106).** The review range: from the execution grant's stamp to the latest stamp, the whole window, without the owned-path filter.
  - **Interim (FR-025; T032, T106).** Review independence and owned-file evidence, retired once a definition declares the guard (Charter #897, Open Packs #531).
  - **Retired (T105).** The approval lift, "unforced `in_review -> done` counts as approval", the forced-exit verdict clear, the forced-rewind sentinel, the hollow-review and force-count warning, the arbiter-override classification, the forced-approval heuristics and the approved-reviewed attestation, commit-to-target stamp stripping, and lane-name keying in these walkers. The canceled-superseded attestation is kept, re-recorded as an authorised annotation (T105 step 7, DM 01MASX80TY8X3N49VD3BSHH2XX). The later-claim guard, the claim sidecar and the seed rule go with T093; the `doing` alias with T040; `ALLOWED_TRANSITIONS` with T039.
- **Force bridges guards only (FR-009; T104).** A forced move across an edge the recorded lifecycle does not declare is refused; approved work that asserted otherwise is corrected here.
- **Legality is Core's alone (FR-002).** The Events 12 checks (`validate_transition`, the recordability limits, `ALLOWED_TRANSITIONS`) and the `doing` alias are gone.
- Core's direct appends to `status.events.jsonl` and the raw-row migrations are gone. No status door or history walker parses a status log; the text parser remains only for the row-set guards WP07 retires.
- No module this WP owns imports `spec_kitty_events`.

## Context & Constraints

Read the Mission's `spec.md`, `plan.md`, `research.md` (R-3, R-11), `data-model.md` and `contracts/`, the proposal §2, §3.2, §3.3, §4.1, §4.2 and §4.4, and Core's inventory `research/core-projection-needs.md` (sections 0, 1 and 4 list every consumer site), before you start.

- **Field map (proposal §4.4)**: `lane` ← `state`; `actor` ← `lastTransition.actor` (Core renders the display string); `last_transition_at`, `last_event_id` ← `lastTransition.at`, `.eventId`; `force_count` ← `forceCount`; runtime slots ← `slots`, `subtasks`, `review`; `review_result` ← `reviewResult.value`; `implementer_of_record` ← `slots.implementer`; `summary` ← `stateCounts`; `event_count` ← `transitionCount`; `materialized_at` ← the Mission's `lastTransition.at`. `mission_slug`, `mission_number` and `mission_type` come from Core's own `meta.json`. Cancellation provenance is `lastTransition.reason` / `.reasonSource`, read when Core interprets `state` as cancelled; unlike Core's code, the projection never picks an unapplied row (a recorded change). The snapshot's `retrospective` block goes (WP15 reads the latest Retrospective row).
- **Changed fold facts to know** (proposal §0, §4.1): records fold in `event_id` order (in a ledger only the service wrote, that is append order); `reviewResult` is kept until a later transition carries a new one (Events no longer clears it on a forced exit from `in_review`, and no longer applies the #4941 approval lift or the claim sidecar). Core re-creates none of them. The guarantee review decided each (plan, "Guarantee review"): a reader of `reviewResult` compares its `eventId` with the start of the current review cycle (T105); the lift and the sidecar are not replaced.
- **Served actor** (proposal §3.2, §4.2): history serves the actor exactly as written, a handle string or `{role, profile, tool, model, profile_source?}`. Review independence keeps the Operator's separation rule: independent when the roles differ **and** the profile or the tool differs; a role difference alone never separates (Decision Moment 01MASHG67RP3Y482Z5EJ4J2HHD). The model is served now, but the rule does not use it (FR-020, revised). A handle-string actor has no role, so it never separates.
- **Writers today.** `build_status_event` (`emit.py`) and its callers `transition_pipeline.py`, `coordination/status_transition.py` and `emit.py`; the annotation writers `emit_inner_state_changed`, `emit_resolved_binding`, `emit_inner_state_changed_transactional`, `emit_runtime_annotation`; persistence through `store.append_events*` and `status/_unsafe.py`; the claim sidecar `build_claim_policy_metadata` / `claim_policy_metadata`. `bind_event_bridge` (`runtime/next/_internal_runtime/events.py`) is unbound (#6195).
- **Seeding is not Core's** (Core-owner position; proposal §9 item 13 overridden): no Core path writes rows for a Mission in flight on an earlier Core. A first write for a `mission_id` creates its ledger, so until WP07's read-before-write guard lands, only test fixtures and `agent mission create` (WP15) start one.

**Working rules (all WPs)**
- Purpose before proxy (CLAUDE.md, DIRECTIVE_056). Verify behaviour at public entry points (`move-task`, `mission-type add`, `init`, `finalize-tasks`, `next`), and assert no private structure. Write no coverage-only tests. Keep the negative cases.
- Use acceptance-first where it gives feedback, and report the real sequence of what you did.
- No Mission-Type-specific rule (C-004): never branch on `research-inquiry`, `software-dev` or a state or step name.
- **No compatibility machinery** (spec C-010; Operator ruling, Option C, Decision Moment 01MASP5FVGR4QYDJE07CQVRAE1): no adapter, fallback reader, duplicate writer, Events 12 reading or migration of old ledgers. Core consumes Events only through the generated clients and does not re-fold the ledger: it reads the projections Events serves and interprets them. A break is documented (WP12), not bridged.
- Run the tests you write or change, your blast radius, and `make test-fast`. Never run the whole suite (`NO_FULL_HEAVY_SUITES_IN_MISSION`). Record the commands and pass/fail counts in the WP history.
- `ruff check`, `ruff format --check --force-exclude <files>` and `mypy` must be clean on every file you touch, with no new suppressions. Keep complexity ≤ 15.
- Run `uv sync --frozen --all-extras` in your lane checkout and test with its own `.venv`.
- Before moving this WP to `for_review`, run `python -m tests._support.specimen_matrix --json` (once WP01 has landed), and record its table and first refusal with `add-history` (spec FR-011).
- If you need an Operator decision, permission or guidance, ask with AskUserQuestion, never only in prose. Merge and release authority stays with the Operator.

**Out-of-map edits this WP is expected to make** (record a one-line rationale in the WP history when you make them):
- `src/runtime/next/lifecycle_definition.py`: delete the Events 12 recordability (`diary.Lane`, `validate_transition`, `_RECORDABLE_*`, `LifecycleNotRecordableError`) (T039); WP09 owns the file
- `src/specify_cli/status/transitions.py`: delete `ALLOWED_TRANSITIONS` and its users (T039); WP04 owns the file
- input-boundary modules calling `resolve_lane_alias`: drop the alias (T040)
- `src/specify_cli/events/sanitizer.py`: delete the session-timestamp rewrite (T093)
- `src/specify_cli/consolidation/*.py`, `src/specify_cli/review/*.py`, `src/specify_cli/lanes/*.py`, `src/mission_runtime/resolution.py`, `src/specify_cli/cli/commands/agent/workflow*.py`, `src/specify_cli/task_utils/support.py`, `src/specify_cli/core/subtask_rows.py`: switch history reads to the seam (T032, T034)
- `src/specify_cli/upgrade/supersession.py`: supersede the raw-row migrations, if registered (T042)
- `src/specify_cli/status/transitions.py`, `src/specify_cli/status/wp_state.py`, `src/specify_cli/status/work_package_lifecycle.py`, `src/specify_cli/cli/commands/agent/tasks_move_task*.py`: force bridges guards only (T104); the forced-rewind sentinel (T105)
- `tests/decisions/test_reopen_pair_in_core.py` (WP18's, approved, on lane-r), `tests/status/test_recorded_lifecycle_legality.py`, `tests/status/test_work_package_lifecycle.py`: correct the tests that assert force bridges a missing edge (T104)
- `src/specify_cli/consolidation/{approved_attestation,canceled_attestation,no_implementation_attestation,wp_attribution,line_attribution,reconciliation_canceled,commit_to_target_stamps,approved_bound,write_branch_bound,wp_evidence,preflight}.py`, `src/specify_cli/review/{arbiter,wp_range}.py`, `src/specify_cli/status/{review_roles,wp_window_selector}.py`, `src/specify_cli/cli/commands/{consolidate,accept}.py`: retire or re-key (T105, T106); `src/specify_cli/lanes/compute.py::lane_fully_canceled`: re-key onto the definition's canceled outcome (T106)
- `tests/_support/status_rows.py` (WP01's): rewrite to seed through the seam (T027)
- `tests/**`: repair tests that built Events 12 rows or read the reducer (T027)

## Branch Strategy

- **Strategy**: set by `finalize-tasks`
- **Planning base branch**: `feat/authored-states-and-asset-guards`
- **Merge target branch**: `feat/authored-states-and-asset-guards`, then a PR to `main` (the Operator merges)

Execution worktrees are allocated per computed lane from `lanes.json`. Start with:

```bash
spec-kitty agent action implement WP06 --agent <name> --mission authored-states-and-asset-guards-01MAPJKZ
```

## Subtasks & Detailed Guidance

### Subtask T025 – Core's row model is the Events 13 request form

- **Steps**:
  1. `StatusEvent` (`models.py`) becomes Core's view of a transition it writes or reads; it is built into a generated `TransitionRow` at the seam and built from a served `StoredTransitionRow`. Open state names: `from_lane: str | None`, `to_lane: str`.
  2. `build_status_event` requires `definition`, resolved once per move from the recorded lifecycle (`_resolve_work_package_lifecycle`), mapped as data-model.md says (R-2). A Work Package's first row has `from_lane: None`.
  3. Drop `mission_slug` from rows; write `reason_source` where Core has one.
  4. Replace `models.py`'s `spec_kitty_events.diary` evidence and review types (`DoneEvidence`, `RepoEvidence`, `ReviewApproval`, `ReviewOverride`, `ReviewResult`, `VerificationResult`) with Core-local types: `evidence`, `review_result` and `review` are open objects in Events 13 (§3.0), so their shape is Core's vocabulary.
  5. Delete `wire_payload.py` and the ledger shapes in `write_service_protocol.py` the generated client supersedes.

### Subtask T026 – Write rows through the seam

- **Steps**:
  1. Replace every persistence call with WP05's write seam: transitions as a `TransitionUnit` (and the batch), annotations through the annotation route. Delete `store.append_events*`, `append_event_stream_atomic_verified` and `status/_unsafe.py`'s append primitives: nothing in Core appends to a status log.
  2. Stamp `policy_metadata.lane_head` on every transition through the one lane-head reading (`status/lane_head.py`), planning-lane moves included.
  3. Route the seam's named refusals (WP05 T029): `STATUS_STATE_MOVED` and `STATUS_AT_REGRESSED` tell the caller to re-read and decide again; nothing retries a fresh row.
  4. Idempotency (Core owner, 26 Dec 2026, after the Events idempotency spike: the `Idempotency-Key` is optional on Events' routes, and the generated clients are strict within a major). Every logical write (a transition unit, a batch, an annotation write) mints **one** `Idempotency-Key` and passes it on every generated-client write call through WP05's seam; nothing writes without one. Build the rows once and resend the same rows under the same key on `SERVICE_BUSY` / `SERVICE_DRAINING` and after a lost response; a replay is compared by JCS, so the rows must be equal, `at` included. Tests (in `tests/status/test_events13_write.py`, against the real services): a `move-task` whose response is lost after the service recorded the unit is retried under the same key and the Work Package's history holds the unit once; a prefix append (the ledger already holds the first rows of the logical write under that key) followed by the retry leaves every row recorded exactly once. Assert on the served history, not on the client calls.
  5. Core does no git work for status (C-008): `BookkeepingTransaction` stops staging and committing `status.events.jsonl`, and keeps committing its other bookkeeping files.
  6. Bind the EventBridge (#6195) to the write seam so the produce seam fires on each acked row; if nothing needs the bridge once the seam exists, say so in the history and leave the port as the charter lists it (WP12 reconciles the wording).

### Subtask T093 – Claims, implementer and annotation deltas in the Events 13 form

- **Steps**:
  1. The move that claims a Work Package (the claim `implement` makes for a step's `work_package_moves`; no state-name rule) is sent as one unit: the `TransitionRow` plus an `AnnotationRow` whose delta carries `agent`, `shell_pid` (int), `shell_pid_created_at` and `implementer`. `build_claim_policy_metadata` / `claim_policy_metadata` (the sidecar) are deleted.
  2. `implementer` is the identity Core records as implementer at claim time (what `_project_implementer_attribution` derived after the fact, including the #6093 cases it handled); the seed rule falls away.
  3. A release sends `agent`, `shell_pid` and `shell_pid_created_at` as `null`. A review override clear sends `review: null`. Absent means "no change".
  4. Remove `tracker_refs`, `tracker_refs_replace` and `release_runtime_claim` from every delta Core builds.
  5. Remove the session-timestamp rewrite in `events/sanitizer.py` (no Core writer sends `session_started_at` / `session_ended_at`); keep what other writers still use, and say which in the history.

### Subtask T085 – Record the authority on rows (FR-019)

- **Steps**:
  1. In `build_status_event`, write `authority {kind, basis, source}` from WP17's decision for every move whose edge or step required one; absent otherwise. `source` is present exactly when `basis` is `verified`, and is a URI (proposal §3.6, closed form).
  2. Write it on all four doors; batch rows carry their own.
  3. Remove the "not recorded on rows" wording WP17 left in output and history; tell WP12.
  4. Tests: an asserted move records `basis: asserted` and no source; a verified move (test resolver) records the source; an edge with no authority records none; the service accepts each.
- **Notes**: Mission-level rows carry no `authority` member in Events 13 (§3.4); a step's `role` authority stays enforced and shown in output, not recorded (DM 01MARNM05GCCZFW2KV7F85Q561 fallback; WP15, WP12).

### Subtask T039 – Remove Events transition rules and the Events 12 checks (moved from WP05)

- **Steps**:
  1. Delete `_events_records_unforced`, `_wire_contract_allows_force_free` and their call sites in `tasks_transition_core.py`.
  2. Delete `_RECORDABLE_*`, `_events_accepts_first_move`, the `diary.Lane` import, the `validate_transition` probe and `LifecycleNotRecordableError` in `lifecycle_definition.py`, and the refusal `LIFECYCLE_NOT_RECORDABLE`.
  3. Delete `status/transitions.py` `ALLOWED_TRANSITIONS` and its users.
  4. Legality comes only from the recorded lifecycle and Core's integrity checks. Replace `test_recorded_lifecycle_legality.py`'s Events 12 limit test with one asserting a non-incumbent edge is admitted.

### Subtask T040 – Remove the `doing` alias (moved from WP05)

- **Steps**: stop resolving `doing` to `in_progress` at every input boundary (`resolve_lane_alias`, `status_lanes.LANE_ALIASES`). A `doing` typed against a lifecycle without that state is refused as an unknown state.

### Subtask T030 – Snapshots from the served projections

- **Steps**:
  1. Re-implement `materialize_snapshot` / `materialize` / `reduce` callers on `read_client.mission_overview` and `work_package`, filling `StatusSnapshot` by the field map above. Delete `status/reducer.py`'s fold and its `spec_kitty_events` imports.
  2. Drop snapshot fields that existed only for Events 12 semantics (summary counts of unheld states, `"uninitialized"`, the `retrospective` block); adapt the callers rather than faking the old shape.
  3. Read cancellation provenance from `lastTransition`, the implementer from `slots.implementer`.

### Subtask T031 – `resolve_status_read` and `lane_reader`

- **Steps**: route the read door and `lane_reader` through the seam. There is one ledger per `mission_id` per root, the same from every checkout (C-008), so status-surface selection no longer selects the status source; it only picks where Core's own files (`meta.json`, `tasks/`) are read.

### Subtask T032 – History walks over §4.2, by disposition

- **Steps**:
  1. Each walker of the inventory (section 1(b) and 4) takes the disposition the guarantee review gave it (FR-021; plan "Guarantee review"; DMs 01MASSBTG68SMCEZDNRXAV42TP, 01MASV9YAKVJ52D6WBXNSCMFQV). A retired walker is deleted (T105), not re-sourced. A kept or interim walker reads `read_client.wp_history`: transition rows where it read transitions, annotation rows where it read annotations (the subtask stream). "Append order" in their docstrings becomes record order, which is the same order in a ledger only the service wrote; correct the wording.
  2. A kept walker's guarantee stays; its keying changes where T106 says. Where a walker read a snapshot field Events now serves differently (`reviewResult` kept across a forced exit, no approval lift), apply T105's reading (the verdict counts only inside the current review cycle); record each such site.
  3. **Review independence (FR-020, revised; FR-025, interim).** `status.actor_identities_independent` and `review_separation` read the served actor and apply the separation rule (DM 01MASHG67RP3Y482Z5EJ4J2HHD). It is an interim check (DM 01MASSCCSRCQKT99VHETGTQFJZ), retired once the recorded definition declares an independence guard on its accepting edges (Charter #897, Open Packs #531); say so in its docstring.
     - **Close the hand-off gap** the opposed lens found. Compare the approver with every implementer actor of the review cycle read from the served history: every actor recorded on the Work Package's transitions and claims since its latest execution grant, before its review began, plus each `implementer` slot value in that cycle. Do not compare with the single `implementer` slot alone. The "review began" boundary may stay keyed as the interim check keys it today; S1b-β re-keys move-time checks.
     - Keep `--self-review-fallback` and its `ReviewerSelfApproval` record with the interim check; they retire with it.
     - Tests: same role with a different profile is not independent; a different role with the same tool and profile is not independent; a different role with a different profile is; **A claims, B implements and submits, B approves: refused `REVIEW_NOT_INDEPENDENT`**, with nothing written.

### Subtask T104 – Force bridges guards only, on declared edges (ruling 5)

- **Ruling**: "No: force bridges guards only" (Operator, 26 Dec 2026; Decision Moment 01MASSDEFA844XX33R5JWQA7AR). Force, with actor and reason, overrides the guards of an edge the recorded lifecycle declares. It never bypasses authority (WP17 T082, DM 01MARP9XKE14B02Z3YSTZFY29G; unchanged). It never creates a move the lifecycle does not declare.
- **Steps**:
  1. `status/transitions.py::_check_recorded_move`: look up the edge before honouring force. A forced move along a declared edge skips that edge's guards, built-in and asset alike, as today; FR-008's notice still names them. A forced move along an undeclared edge is refused like an unforced one (`Illegal transition: <from> -> <to> is not an edge of the lifecycle <id>`). That covers leaving a terminal state, `done -> planned`, `for_review -> in_progress` on Open Packs v0.5.0, and a self-transition. Correct the module docstring ("bridges a missing edge and the guards, as it always has").
  2. Every forced path that relied on bridging. List each in the history with its new outcome: the operator withdrawal in `status/work_package_lifecycle.py::start_implementation_status` (`--force --note`), `move-task --force`, `agent status emit --force`, and Core's own forced rollbacks (they already stay on declared edges). No new escape route is invented in Core: the route is an authored edge, usually with authority. The Operator ruled on the S1 escape routes ("Author them in Open Packs", 26 Dec 2026, Decision Moment 01MASTTMMYDYFRQFSMWGHN0QE3, narrowed by "terminal means terminal, a reopen can go from "accepted" to planned if there is good reason to, and on operator authority", Decision Moment 01MASVE6ABTG14NRCDNFDK1V94). **Terminal means terminal:** `done` and `canceled` are never left, forced or authored, a self-edge included: the packs schema defines terminal as "no transition leaves it", so no definition authors such an edge and Core refuses the move as undeclared. Open Packs #531 carries two edges: the withdrawal (`for_review -> in_progress`, event `withdraw`, `authority: operator`, guard `review-ref`; commit 184c4c2c) and the reopen from the accepting state (`approved -> planned`, `operator` authority, with a reason). Until a pinned definition carries them, these moves are refused here; do not add them in Core and do not keep a Core-side bridge for them. Record in the history which forced paths are refused on Open Packs v0.5.0 for that reason, so WP12 can name them.
  3. **The no-implementation attestation** was a forced self-transition (`consolidation/no_implementation_attestation.py`), now an undeclared edge. Move it onto the accepting move: `move-task <WP> --to <accepting state> --attest-no-implementation --reason ...` records `policy_metadata.attestation: no_implementation`, with actor and reason, on the accepting transition. The interim evidence check (FR-025) reads it from there. Retire `accept` / `consolidate --attest-no-implementation` and its forced self-transition writer (plan, "Planner applications" (c), confirmed by the Core owner, 26 Dec 2026). If this application does not hold up in the code, stop and ask with AskUserQuestion. The `approved_reviewed` attestation retires in T105; the `canceled_superseded` one becomes an authorised annotation (T105 step 7). For an approved Work Package that has not landed, the route to add the attestation is the authored reopen (`approved -> planned`), then an accepting move with it; a `done` Work Package is terminal and is not reopened.
  4. **Correct approved and S1 tests that assert the old rule.** Do not edit lane branches; make each correction on this WP's lane:
     - `tests/decisions/test_reopen_pair_in_core.py` (WP18, approved, lane-r): `test_force_with_an_actor_and_a_reason_bridges_a_missing_edge` asserts "A force with actor and reason bridges the missing done -> planned edge". Rewrite it to assert the refusal. Keep `test_force_without_an_actor_or_a_reason_is_refused` (FR-009's integrity rule), and add that a forced move along a declared edge with actor and reason is admitted. Correct the module docstring ("where force otherwise bridges a move").
     - `tests/status/test_recorded_lifecycle_legality.py::test_the_pipeline_refuses_a_removed_edge_and_force_still_bridges_it`: force no longer bridges the removed edge. Keep the guard-bridging test that follows the pre-review gate (`--force still bridges it`): that is a declared edge's guard.
     - `tests/status/test_work_package_lifecycle.py::test_implementer_withdrawal_does_not_bridge_an_edge_the_recorded_lifecycle_lacks`: the operator's forced withdrawal across the undeclared `for_review -> in_progress` is now refused too, with nothing written.
     - `git grep -n -i "bridge" tests/` for any other assertion of the old rule.
  5. Tests: through `move-task` and `agent status emit`, a forced `done -> planned`, a forced move out of `canceled` and a forced `canceled -> canceled` self-transition are refused with nothing written; on a `tmp_path` lifecycle that authors `approved -> planned` with `authority: operator`, an operator reopen with a reason is admitted along it; a forced move along a declared, guarded edge is admitted and names the skipped guards; under a test resolver that answers "does not hold", a forced move on a declared edge is still refused `AUTHORITY_NOT_HELD` (WP17's test stays green).

### Subtask T105 – Retire the incumbent methodology (ruling 1, ruling 4)

- **Rulings**: "Adopt as proposed" (DM 01MASSBTG68SMCEZDNRXAV42TP). Items 1 to 6 and 8 are incumbent methodology, retired, not re-sourced; item 7 is kept ("Both, keep attribution", DM 01MASV9YAKVJ52D6WBXNSCMFQV, which supersedes "Reduce to acceptance coverage", DM 01MASSD87T65KYFAC7CHP35E02). Delete the code and its tests. If a deleted test held a guarantee that FR-024 or FR-025 keeps, point it there; otherwise delete it with the reason. Record each in the history.
- **Steps**:
  1. **Approval lift and approval readings.** Nothing re-creates the #4941 lift: the write service's `stale_from_lane` refusal covers the stale-approval class (R-3). "An unforced `in_review -> done` counts as approval" goes (`consolidation/preflight.py::_enters_lane`, `approved_bound`'s reading): an acceptance is an accepting edge (T106).
  2. **Forced-exit verdict clear.** A reader of the recorded verdict (`reviewResult`; inventory §1(a) "review") counts it only when its `eventId` falls inside the current review cycle, which starts at the latest execution grant. Compare the event id; do not clear or mask the slot.
  3. **Forced-rewind sentinel.** Core no longer writes the `force-override` review_ref, and no walker reads it (`status/review_roles.py`, `status/wp_state.py`). On a declared edge, the authored `review-ref` guard is what force bridges (T104). Narrow WP09 T047's kept `integrity_refusal` check accordingly: tell WP09.
  4. **Hollow-review and force-count warning.** Delete `consolidation/preflight.py::_collect_force_count_warnings`, `_review_force_counts` and `_is_discounted_force`. No Core reader of `force_count` remains; the force is on the row with actor, reason and authority (FR-019). `--self-review-fallback` no longer needs `--force` for the force count. The `ReviewerSelfApproval` warning stays with the interim independence check (T032).
  5. **Arbiter-override classification and forced-approval heuristics (#5721).** Delete `review/arbiter.py::is_arbiter_override_history` and its classification, `approved_bound._is_forced_review_approval`, `_entered_review_by_claim`, `_is_claimed_review_verdict`, `forced_approval_warning`, and the approved-reviewed attestation (`consolidation/approved_attestation.py`, `consolidate --attest-approved-reviewed`). A forced acceptance is an acceptance; who may take it is the edge's authority (WP17), recorded on the row (T085). The `review` annotation slot stays readable as recorded data.
  6. **Commit-to-target stamp stripping (#7578).** Delete `consolidation/commit_to_target_stamps.py`. The claim reads the stamps as recorded, so FR-024 holds on every topology, `single_branch` included. Tell WP12 the verdict change.
  7. **Canceled-content and line attribution (#5046, #6309; #5569, #5613): kept, not retired.** The Operator ruled "Both, keep attribution" (26 Dec 2026, Decision Moment 01MASV9YAKVJ52D6WBXNSCMFQV), superseding "Reduce to acceptance coverage" (DM 01MASSD87T65KYFAC7CHP35E02) entirely and widening "Keep the canceled refusal" (DM 01MASTTDMKW2N6WMJKJYDT6YP7) to shared lanes. A canceled Work Package's content is refused even inside an accepted tip, in both cases:
     - on a lane an accepted and a canceled Work Package share: `wp_attribution`'s per-WP canceled-content resolution, `consolidation/line_attribution.py`, `reconciliation_canceled.py`'s mixed-lane verdict (`Divergence.canceled_content`), the mixed-lane attribution refusals, the closed world for mixed lanes and the window exemption for attributed canceled commits;
     - through a fully canceled dependency lane: `CANCELED_REACHABLE_VIA_DEPENDENCY`, the fully-canceled-lane resolution, `_canceled_dependency_divergence`'s path-state check, the fail-closed refusal of an unreadable canceled dependency branch, and the subtraction of that lane's content from the dependency-tip exemption, with the line attribution it leans on (`wp_attribution.canceled_spine_content`).
     Delete none of it; T106 step 3 re-keys it off state names and onto the served history. Keep their strict-`xfail` residual files. It stays a Core check until S4 executes `land`.
     **The canceled-superseded attestation: kept, as an authorised annotation** (Operator ruling "Keep as an authorised annotation", 26 Dec 2026, Decision Moment 01MASX80TY8X3N49VD3BSHH2XX; plan, "Guarantee review"). `consolidation/canceled_attestation.py`, `consolidate --attest-canceled-superseded <WP> --attest-reason ...`. It lifts the attribution-evidence refusals (`OVERRIDABLE_REASONS`, the "merged with an independent change" refusal by Work Package, the mixed-lane closed world up to its `lane_head`, and an unstamped canceled Work Package on a fully canceled dependency lane). It never lifts a FAIL and never lifts unreadable history; that does not change. Its old record, a forced `canceled -> canceled` self-transition, stays refused (T104; DM 01MASVE6ABTG14NRCDNFDK1V94). Do not delete it; re-record it:
     - **Write.** Replace the forced self-transition writer with an annotation on the canceled Work Package, written through WP05's write seam (an `AnnotationRow` request, never a `TransitionRow`). It carries `attestation: canceled_superseded`, the reason, and the `lane_head` read when it is written (the one lane-head reading T026 uses for transitions). `--attest-reason` is required: without it, or with an empty one, refuse by name with nothing written. Refuse it, also by name, for a Work Package that is not in the canceled outcome (T106 step 3's function).
     - **Authority.** Admit it only on `operator` authority, through WP17's resolver port (`specify_cli.core.authority`), the way an edge's `authority` is applied: no resolver answering, the authority is asserted by the actor (`basis: asserted`); a resolver that answers "does not hold" refuses `AUTHORITY_NOT_HELD` with nothing written. Record the authority record on the annotation (FR-019).
     - **Read.** `consolidate`, `consolidate --dry-run` and `orchestrator-api consolidate-mission` read the newest such annotation of each canceled Work Package from the served history (`read_client.wp_history`, annotation rows), not from a transition. A history that cannot be read refuses as before, never lifted. Scope unchanged: it exempts lane commits up to the `lane_head` on the annotation; a later straggler still refuses; per attested Work Package, it lifts the unstamped-canceled-WP refusal on a fully canceled dependency lane and takes no commit out of the subtracted set.
     - **Events dependency (plan C-001).** The Events 13 interface proposal (`1b457fd4`, §3.0, §3.2, §3.6) accepts an annotation on a terminal Work Package but has no member to carry this: `AnnotationDelta` is closed, its only open member is the `review` slot (the projected review, F9), and `policy_metadata` and `authority` are `TransitionRow` members only. This step needs the Events rc to add, on annotations, an open writer-vocabulary object and the `authority` record, served as written in history. Use the member names Events releases. Do not borrow the `review` slot, a `note` string or an operational fact. If the pinned rc lacks them when you reach this step, refuse the flag by name (pointing at the Events dependency), do not offer it in rendered remedies, record that in the history, tell WP12, and stop and ask with AskUserQuestion before closing T105.
     - **Remedies** that offered the flag keep offering it once the record route exists, with `--attest-reason`.
     - **Tests** (public entry points, the row factory against the real services): admitted with operator authority, the annotation in the served history carrying the attestation, the reason, the stamp and `authority` (`basis: asserted`); refused without a reason, with nothing written; refused `AUTHORITY_NOT_HELD` under a test resolver that answers "does not hold"; lifts an attribution-evidence refusal (for example a contested commit) on a shared lane; does not lift a `Divergence.canceled_content` FAIL; does not lift an unreadable history; scoped to its stamp (a lane commit after the annotation's `lane_head` still refuses the closed world); a forced `canceled -> canceled` is still refused (T104 step 5). Run them on a lifecycle whose canceled state is not named `canceled`.
  8. **Lane-name keying in these walkers.** No kept walker compares a state name (`for_review`, `in_review`, `approved`, `done`, `claimed`, `in_progress`, `planned`) for its own rule: T106 keys them on the definition. Out of scope, unchanged: move-time checks (S1b-β) and the membership checks that decide which Work Packages a landing claims (S4, C-005).
  9. Tests: the retired codes and warnings are no longer produced (assert through `consolidate --dry-run --json` and `move-task`, not by import).

### Subtask T106 – Re-key the acceptance-coverage invariant; the review range and the interim evidence window

- **Ruling**: one generic Core invariant, only content covered by a recorded acceptance lands (FR-024; DM 01MASSBTG68SMCEZDNRXAV42TP). It is re-keyed off state names onto the authored accepting edge and the execution grant. `lane_head` is stamped on every transition (T026). It stays a Core check, sourced from the served history, until S4 executes `land` (C-005, C-009).
- **Steps**:
  1. **Accepting edges** come from the recorded definition: the edges into the state that the `land`-carrying edge leaves (plan, "Planner applications" (a), confirmed by the Operator, "Yes, refuse by name", Decision Moment 01MASTTH4ZTWK1D8WMW98P6M1H). Open Packs v0.5.0: `approved -> done` carries `executor_action: land`, so the edges into `approved` accept. One function answers it. A definition with no `land` declares no acceptance, and landing its code-lane content refuses `ACCEPTANCE_NOT_DECLARED`. If the recorded definition offers a declared outcome that says it better, use that and record it.
  2. **Execution grant** (plan, "Planner applications" (b), confirmed by the Core owner, 26 Dec 2026). The claim unit of T093 (the transition plus the annotation recording `implementer`). Its `lane_head` opens the Work Package's work window. The next execution grant opens a new one. This replaces `wp_window_selector`'s name-keyed opener ("first move into `claimed`/`in_progress` after a return to `planned`"). `wp_window` stays written as today; nothing reads its opener rule.
  3. **The bound** (`approved_bound.check_lane`, `write_branch_bound.check_lane_windows`, `reconciliation_bound`). An acceptance stamp is the `lane_head` of the newest acceptance. Keep the codes and remedies:
     - a commit that no acceptance stamp, the pre-run target tip or declared inherited history reaches refuses `LANE_MOVED_AFTER_APPROVAL`, and so does a commit outside every work window;
     - an accepted Work Package with no stamp refuses `APPROVAL_STAMP_MISSING`, fail closed (its remedy is re-acceptance along an authored edge; no attestation lifts it);
     - an unreviewed merge refuses `RESOLUTION_MERGE_UNREVIEWED`.
     Keep the anchors that rest on recorded facts (`--dependency-ref`, pre-Mission history, the auto-rebase record). Keep the canceled refusals (T105 step 7), re-keyed off state names:
     - **The canceled outcome** is read by one function beside the accepting-edge one: the declared terminal outcome for cancellation where the definition declares outcomes (Open Packs #531, item 3), otherwise a terminal state the `land`-carrying edge does not enter (Open Packs v0.5.0: `canceled`, the target of the `cancel` event).
     - **Fully canceled dependency lane** (`CANCELED_REACHABLE_VIA_DEPENDENCY`): a lane is fully canceled when every Work Package on it holds that outcome. `lanes/compute.py::lane_fully_canceled` and the dependency-tip anchor read that function, not the name `canceled`.
     - **Shared lane** (`Divergence.canceled_content`, the mixed-lane refusals, the closed world for mixed lanes): a lane is mixed when it holds a Work Package in the canceled outcome and an accepted one. `wp_attribution` rebuilds each Work Package's windows from the served history (`read_client.wp_history`), opening at the execution grant (step 2) and closing at the newest acceptance or, for the canceled Work Package, at its move into the canceled outcome; `line_attribution` judges, line by line, whether accepted work superseded the canceled change. Replace every comparison with `canceled`, `approved` or `done` in `wp_attribution`, `line_attribution`, `reconciliation_canceled` and `reconciliation_bound` (`_CANCELED_LANE`) with the two functions. A refusal of `events_unreadable` now means the served history could not be read.
     - Drop the other fully-canceled-lane special cases. Remedies print an authored route; never a forced undeclared edge.
  4. **Review range (presentation).** `review/wp_range.py::resolve_wp_review_range` runs from the execution grant's `lane_head` to the Work Package's latest `lane_head`: the whole window, without the owned-path filter. The listing and the printed command show every commit of the window, merges included. The event-commit and claim-base fallbacks go (WP07 T097 deletes `commit_introducing_status_event`).
  5. **Owned-file evidence (interim, FR-025; DM 01MASSCKJV0A08JZZH0FJP28R1).**
     - `IMPLEMENTATION_MISSING` and `OWNERSHIP_UNRESOLVED` judge the work window from the execution grant's stamp to the acceptance's stamp, on every topology.
     - The planning-specific window (`wp_evidence.planning_evidence_window`, `_planning_window_start`, `planning_approval_end`) is not ported beyond that.
     - The attestation is read from the accepting transition (T104).
     - Say in the docstring that the check retires once the recorded definition guards its accepting edges with `implementation-ready` (Open Packs #531).
  6. Tests at the public entry points (`consolidate`, `consolidate --dry-run --json`, `move-task`, `agent action review`), on a lifecycle whose accepting state is **not** named `approved`: build it with the row factory from a small `tmp_path` definition carrying `land`. Cover:
     - a post-acceptance commit refuses;
     - a commit before the execution grant and outside every window refuses;
     - an unreviewed merge refuses;
     - **shared lane:** a canceled Work Package's commit on a lane it shares with an accepted Work Package that no acceptance reaches refuses; one an acceptance reaches, whose content survives on the target, refuses `Divergence.canceled_content` with nothing landed; one whose content accepted work superseded line by line lands; a lane commit outside every window refuses (closed world);
     - all of the shared-lane cases, and a fully canceled dependency lane's content that an accepted lane carries (refused `CANCELED_REACHABLE_VIA_DEPENDENCY` although the accepted lane's stamp reaches it), on a lifecycle whose canceled state is **not** named `canceled` (for example `withdrawn`, a terminal state the `land` edge does not enter) and whose accepting state is not named `approved`;
     - a definition with no `land` refuses `ACCEPTANCE_NOT_DECLARED`;
     - the review range lists the whole window;
     - a hollow accepted Work Package refuses `IMPLEMENTATION_MISSING` unless its accepting move carries the attestation.

### Subtask T034 – Every remaining reader of the work-package log (moved from WP07)

- **Steps**:
  1. Route every other reader that needs state or history through the seam: `status/validate.py`, `runtime/next/board_status.py`, `mission_runtime/claim_commit.py::_last_claim_event_id`, `mission_runtime/resolution.py`, `consolidation/done_bookkeeping.py`, `lanes/incorporate.py`, `lanes/topology_settlement.py::_check_not_started`, the finalize "has started" checks, `task_utils/support.py` activity history, `core/subtask_rows.py`, `status/emit.py::_infer_implementation_evidence`, `cli/commands/agent/workflow*.py` (`git grep -n "read_events\|read_event_stream\|materialize" src`).
  2. `status/validate.py`: Events owns form and continuity (§3.3 refusals, the `discontinuous` anomaly), so delete `validate_event_schema` and `validate_timestamp_continuity`; keep `validate_transition_legality` (against the recorded lifecycle) and `validate_done_evidence`, over served history.
  3. The row-set guards (`status_surface_guard`, the commit door's lost-events check, `event_log_merge`, `bookkeeping_projection`'s union) are WP07's: leave them and the store's text parser they use. They read `status.events.jsonl` files, which no new Mission writes from here on.

### Subtask T042 – Retire the raw-row status migrations (moved from WP08)

- **Steps**:
  1. `migration/wp_status_backfill.py`, `migration/verdict_provenance_backfill.py`, `migration/backfill_runtime_state.py` (and `migration/mission_state.py`'s raw-row readers): registered migrations are superseded through `SUPERSEDED_MIGRATIONS`; commands refuse with a named code pointing at close-and-keep.
  2. Nothing writes a row except through the seam. No migration rewrites or re-logs an old ledger (C-002, C-010).

### Subtask T027 – The row factory and the test repairs

- **Steps**:
  1. Rewrite `tests/_support/status_rows.py` (WP01's) to build generated `TransitionRow` / `AnnotationRow` requests and seed them through WP05's write seam against the harness's real services. It writes no file, names no ledger path and mints no `event_id`; the `_ROW_CARRIES_DEFINITION` switch goes.
  2. Repair the tests that built Events 12 rows or asserted the reducer (`tests/status`, `tests/specify_cli/coordination`, `tests/consolidation`, `tests/review`, `tests/lanes`, `tests/next`, `tests/integration`). A test that asserted an Events 12 fold rule (force exemption, approval lift, claim sidecar, verdict clear on a forced exit) was testing Events: delete it with the reason, or point it at a guarantee Core keeps (FR-024, FR-025; plan "Guarantee review"). Tests of mechanisms T105 retires go with them.
  3. Tests of the row-set guards WP07 retires keep their own inline file rows until WP07.
- **Notes**: the largest test diff in the Mission. Each repair is behaviour-preserving; record any that is not.

### Subtask T028 – Write-path tests

- **Steps**: in `tests/status/test_events13_write.py`, against the real services:
  - a `move-task` writes a transition through the seam, `kind: transition`, `definition` matching the recorded definition, no `mission_slug`, `lane_head` stamped;
  - a Work Package's first row has `from_lane: null`;
  - a claim writes the annotation in the same unit, `shell_pid` an integer, `implementer` set; a release clears the triple with `null`;
  - a stale `from_lane` is refused `STATUS_STATE_MOVED`, and an `at` before the last transition `STATUS_AT_REGRESSED`, with nothing written;
  - with the service unavailable, the move is refused by name and nothing is written anywhere.

### Subtask T033 – Read-path tests

- **Steps**: in `tests/status/test_read_service_reads.py`, against the real services:
  - the snapshot matches the rows written (state, slots, implementer, review result, counts);
  - a Mission the service does not know raises the seam's typed not-found on every accessor (`mission_overview`, `wp_history`, and `materialize_snapshot` / `resolve_status_read` / `lane_reader` on top); none returns an empty overview, zero Work Packages or an empty history, and the test fails if the mapping is changed to return one;
  - a `discontinuous` anomaly gives `STATUS_LOG_DISCONTINUOUS`; another reason is reported by its name;
  - a history longer than one page is read whole, in record order;
  - the review-independence cases of T032;
  - one read per operation (count client calls in `next`); record `next`'s latency before and after on a fixture Mission.

## Test Strategy

- `python -m pytest tests/status tests/specify_cli/coordination tests/consolidation tests/review tests/lanes tests/next tests/runtime tests/decisions -q` (the touched writers, readers and walkers), the migration tests, plus `make test-fast`.

## Risks & Mitigations

- **Blast radius.** About 116 fold call sites and about 90 test files (Events plan risk 6). Keep the public snapshot contract where its meaning is unchanged; change callers only where Events 13's facts differ.
- **Walkers that leaned on Events 12 fold rules.** The guarantee review decided each (plan, "Guarantee review"); none is re-created. Re-keying the invariant is the subtle part: test it on a lifecycle whose names differ from the incumbent's.
- **Escape routes.** Force no longer bridges a missing edge, and a terminal is never left (DM 01MASVE6ABTG14NRCDNFDK1V94). The two S1 routes (operator withdrawal from review, reopen `approved -> planned`) have no authored edge on Open Packs v0.5.0; Open Packs #531 authors them (Decision Moment 01MASTTMMYDYFRQFSMWGHN0QE3); until a pinned definition carries them they are refused. Report them; do not add one in Core.
- **Attribution re-keying.** The kept attribution is the subtlest walker: test it on a lifecycle whose canceled and accepting states are not named `canceled` and `approved`.
- **Latency.** Read the Mission once per operation.

## Review Guidance

- No writer appends to a status log; every row goes through the seam in the Events 13 form.
- No status door, snapshot or walker folds rows in-process; `status/reducer.py`'s fold is gone.
- Each walker carries its guarantee-review disposition: retired ones are deleted; the acceptance-coverage invariant keys on the authored accepting edge and the execution grant, never a state name; the interim checks say they retire with an upstream guard; independence uses DM 01MASHG67's rule over every implementer actor of the cycle.
- A forced move across an undeclared edge is refused; the corrected tests (WP18's included) say so.
- No Events 12 check or `doing` alias remains; no owned module imports `spec_kitty_events`.
- Confirm that the implementer ran `ruff`, `ruff format --check` and `mypy` on the touched files, and that the recorded test counts match.

## Progress & Status

Progress and status live in the Mission's status log, never in this file.

- Record a note: `spec-kitty agent tasks add-history WP06 --note "<what you did>"`
- Mark subtasks: `spec-kitty agent tasks mark-status <Txxx> --status done`
- See status: `spec-kitty agent tasks status --mission authored-states-and-asset-guards-01MAPJKZ`
