# Research: definition-driven work-package execution

Phase 0 of the plan. Everything here was established first-hand on Core main `f5f09b34`, spec-kitty-events 12.0.0, Charter contract 0.2.0-rc.10 and Open Packs `5436bf4`, unless it is marked *inferred*.

## R-1 What Charter serves (condition 1)

- **Decision:** consume Charter's resolved definition as the single source of a Mission's lifecycle. Record it in `kitty-specs/<m>/mission-type/` with its fingerprint.
- **Evidence:** the charter contract 0.2.0-rc.10 schemas serve the following:
  - `MissionWorkPackageLifecycle`: ref, pack, id, `initial`, states, expanded transitions;
  - `MissionLifecycleState`: id, terminal, `outcome`;
  - `MissionLifecycleTransition`: from, to, event, guards;
  - `MissionGuard`: `implementedBy` builtin:/asset:, `configSchema`, `onIndeterminate`;
  - per step: `MissionStepTransition`, `MissionWorkPackageMove` and `MissionCompletesWhen{workPackagesIn}`.

  Charter ADR-0089 decisions 1–6, 10 and 11 were qualified (#871). Core already pins client 0.2.0rc10 and service rc.10.
- **Gaps:**
  - which step creates Work Packages (G-B);
  - guard execution for `asset:` guards (G-D);
  - the open questions ADR-0089 Q3 (shared terminal vocabulary) and Q4 (attempts and evidence).

  Working assumptions (C-007): Work Packages are created executor-side by the step that produces the tasks artifact; `asset:` guards are refused by name; builtins are implemented as named.

## R-2 Events (condition 2)

- **Finding:** Events 12 records only the nine lanes.
  - `diary.Lane` is a closed enum, and `parse_diary` raises `DiaryError` on any other name.
  - Legality is keyed on lane names in `diary` (the #4941 lift, rejection rollback, the claim rule) and in `status` (`_ALLOWED_TRANSITIONS`).
- **Decision:** spec-kitty-events #377 (13.0.0, commissioned by the Operator 24 Dec 2026) is agreed with its implementer:
  - `definition {lifecycle_id, definition_ref, revision}` on every referenced row, all opaque;
  - open names in `from_lane`/`to_lane`;
  - `from_lane: null` = no state held;
  - continuity only: a discontinuous row is not applied and is reported in `State.anomalies`;
  - no `force` or `migration:` exemptions;
  - claim bindings as annotation rows;
  - `StatusTransitionPayload` gets the same optional `definition`.

  12.x rows are read under a frozen implicit reference. Core writes `definition_ref` = Mission Type id and `revision` = `sha256:<provenance digest>`.

## R-3 Where Core fixes the lifecycle today

- **Lane names:** ~600 references to `Lane.<NAME>` in 66 source files.
- **Step ids `implement`/`review`** select behaviour in:
  - `runtime/next/`: `runtime_bridge`, `runtime_bridge_cores`, `runtime_bridge_guards`, `runtime_bridge_io`, `runtime_bridge_query`, `runtime_bridge_decision_mapping`, `decision`, `prompt_builder` and `next_invocation_lifecycle`;
  - `mission_runtime/resolution.py`;
  - `agent/workflow_cores.py`;
  - `kernel/mission_runtime_shape.step_ids_declare_wp_iteration` (which `code_producing()` uses).
- **The lane matrix:** `status/transitions.py` and `status_lanes.py`.
- **The loader:** `runtime/next/mission_definition.py` refuses `work_package_lifecycle`, `work_package_moves` and `completes_when` (C-005 of an earlier Mission), and refuses guarded step transitions.
- **The non-WP route:** `consolidation/undertaking_landing.py::lands_without_work_packages` decides by `code_producing()` (a step id) and by the absence of `tasks/WP*.md` and `lanes.json`.

## R-4 Consolidation integrity without lane names (the Operator's ruling)

The investigation was delegated to a read-only investigator, and its key citations were re-read by the orchestrator. That second reading is a check, not an independent review.

| Guarantee | Fact today | Free of names? | Carrier free of names |
|---|---|---|---|
| Approval bound (`LANE_MOVED_AFTER_APPROVAL`, `APPROVAL_STAMP_*`, `RESOLUTION_MERGE_UNREVIEWED`) | `lane_head` of "the newest approval" = `-> approved`, or unforced `in_review -> done`, or an attestation (`approved_bound.py:379-391`) | The stamp is; choosing the approval is not | `lane_head`, the attestation marker, auto-rebase refs |
| WP windows / rework vs abandonment | `WINDOW_OPENING_LANES = {claimed, in_progress}` (`wp_window.py:35`); a new cycle starts on `-> planned` from outside `{for_review, in_review, approved, done}` (`wp_window_selector.py:67`) | No | The `wp_window` value shape |
| Owned-file evidence and independence (#6715) | `owned_files` + window; reviewer = latest actor `-> approved` | The comparison is; selecting the actors is not | `actor_identities_independent` |
| Canceled / mixed lanes | `canceled` + operator `reason_source` | No | `reason_source`, attestation marker |
| Claim membership, `approved -> done` | `{approved, done}` | No | Core's landing record |
| Acceptance | approved/done, or canceled with provenance | No | Authored terminal flags and outcomes (recorded definition) |
| Dependency gate | approved/done | No | The foundation lifecycle's `dependency-ready` guard (already authored) |

- **Deficiencies.** Two essential facts can't be recorded without lane names:
  - **D1, the decision that admits a contribution's content or excludes it.** `review_result` is written only on hops out of `in_review` (`tasks_move_task_hops.py:111-125`). Review-cycle artifacts record no reviewed SHA.
  - **D2, the contribution boundary** (rework vs abandonment then a new contribution).
- **Smallest remedy (Core only):** Core-owned provenance on the transition event, stamped atomically with `lane_head` in `status/transition_pipeline.py`:
  - `contribution_decision {kind: admit|exclude, content_sha, decided_by, basis}`;
  - a contribution id.

  It needs no Charter field and no inference from guards or state names. Who asserts it: Operator question Q1. Recommended: the acting person, explicitly, on the move.
- **No review declared:** the claim is still bounded by the newest admit's content, whose basis may be `none`. That is execution integrity, not methodology. Independence applies only through an authored guard (`opposed-review-recorded`). `IMPLEMENTATION_MISSING` and `OWNERSHIP_UNRESOLVED` stay, because they protect the contribution's integrity.

**Superseded in part by the Operator's rulings of 24 Dec 2026 (spec C-008, C-009).**
- After consolidation, Core moves no Work Package implicitly. It executes only a transition the definition declares for that occurrence, under its guards. Consolidation success and lifecycle progression are recorded as distinct outcomes.
- The D1/D2 records (decision, contribution boundary) and consolidation outcomes are first to be recorded through the existing Events service and its intended client, not as new Core-owned provenance. An experiment is under way, and its findings (R-8) decide which deficiencies go to the Events owner and to architectural disposition.

## R-5 Open Packs (G-A)

- **Finding:** `packs/foundation/lifecycles/work-package.lifecycle.yaml` already authors the incumbent lifecycle with its guards (#291). `software-dev` references nothing and declares no moves or `completes_when`.
- **Decision:** an Open Packs PR, through the Open Packs lander, does three things:
  - software-dev references `work-package`;
  - the implement step moves `planned→claimed→in_progress→for_review`;
  - the review step moves `for_review→in_review→approved|in_progress|planned` and has `completes_when [approved, done, canceled]`.

  `plan` and `research` declare no Work Packages. It is released before slice S2 removes the fixed matrix.

## R-6 Guards Core implements

- **Builtins named by the foundation lifecycle:** dependency-ready, implementation-ready, spec-kitty-pre-review, review-approved, review-ref.
- **Builtins named by the specimens:** evidence-cited, opposed-review-recorded.
- **Evaluation:** each is a pure function over the execution context:
  - the WP's provenance (decisions, contributions, actors, `review_result`);
  - git facts;
  - the authored `config`.

  Guards return pass, fail or indeterminate, and record nothing. Core records the outcomes on the transition as provenance.
- **Open:** where the specimen guards' semantics are authoritatively written. If nowhere, Core implements them from the specimen's descriptions and reports that to the Lab.

## R-7 Departure findings to triage (FR-013)

| Finding | Disposition |
|---|---|
| Artifact path check looks at repo-root `research/`, while artifacts resolve under `kitty-specs/<m>/` | In scope (blocks US1) |
| `next` reports `mission_state: implement` for a type with no implement step | In scope (S3) |
| `.prompt.txt` vs `.prompt.md` | A Charter qualification artefact; report it to the Lab, not Core |
| The `spec.md` scaffold vanished | Reproduce; file if Core's |
| Misleading governance-absence responses | Triage in S6 |

## R-8 Events service consumption (C-009)

**Method.** spec-kitty-events `service-v0.1.0-rc.5` carries both services, each sha256-verified against the release's SHA256SUMS:
- the write service, `command-cli` (Core's `ServiceLauncher` fetched, started and stopped it; handshake protocol [1]);
- the read service, `mission-status-api`.

Core's `ServiceClient` has no write transport (#6195), so requests were built with `write_service_protocol` shapes, sent by hand, and parsed with Core's ack and refusal types. The probe was delegated; the orchestrator re-checked the `unknown_lane` refusal and the `ledger_unparseable` diagnostic.

| Fact | Write | Read back |
|---|---|---|
| (a) incumbent lane moves | Native | Partly: stream from/to, actor, at. No `policy_metadata`, `reason` or verdict. WP detail is 404 |
| (b) research-inquiry states | **Refused**: 409 `TRANSITION_REJECTED`/`unknown_lane`, also under force and with a `definition` | n/a |
| (c) admission decision | Untyped pass-through only | No |
| (d) contribution boundary | Lane moves or untyped pass-through only | Lane moves only |
| (e) landing, kept separate from progression | Untyped annotation only; no endpoint, no Mission-level fact | No |

One open-name row in a ledger turned the read service into a **500 `ledger_unparseable` for the whole project**.

**Deficiencies, returned for disposition (24 Dec 2026):**
1. The write service judges legality on a closed nine-lane machine. #377 changes no Java. (Architectural.)
2. The read codec's closed `Lane` enum; this must ship with 13.0.0 before Core writes any referenced row.
3. There are no typed operational facts. Proposed: an Events-owned `operational_fact` annotation kind. (Architectural; it may fold into #377.)
4. The read service has no WP detail or history.
5. The write-service pin needs attestation verification from a session with GitHub API access.

The probe also found that CLAUDE.md's note that the write-service pin "waits for a release carrying command-cli" is out of date: rc.5 carries it.

**Until disposition:** S1–S3 are built on the diary path. Every operational fact goes through one Core seam whose target is the typed Events fact once it exists. No stand-in schema is invented.
