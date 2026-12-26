# Data model: Authored states and asset guards (S1b-α)

## Work-package rows (Events 13, written through the write seam)

Events 13 is a full cut (Operator ruling, Option C; Decision Moment 01MASP5FVGR4QYDJE07CQVRAE1). The forms are spec-kitty-events' `contracts/mission-write` (interface proposal revision 2, `f1ce85ae`, §3.2); Core builds them as the generated client's models and never reads or writes a ledger file.

### Transition (`kind: transition`)

| Field | Type | Rule |
|---|---|---|
| `kind` | `transition` | on every row |
| `mission_id`, `wp_id` | ULID, string | the path's Mission; the unit's Work Package |
| `from_lane` | authored state name, or `null` | `null` when the Work Package holds no state; otherwise the state held when the move was decided |
| `to_lane` | authored state name | a state of the recorded lifecycle |
| `definition` | `{lifecycle_id, definition_ref, revision}` | the recorded lifecycle id; the Mission Type id; `sha256:<digest>` of the recorded definition (research R-2) |
| `at` | `YYYY-MM-DDTHH:MM:SS[.f]+00:00` | not earlier than the Work Package's last applied transition (`at_regressed`); at most 5 minutes ahead of the service clock |
| `actor` | handle string, or `{role, profile, tool, model, profile_source?}` | all four record members present (nullable); `profile_source` invariants are Core's |
| `force` | bool | `force` requires `actor` and `reason`; it bridges the guards of a declared edge only, never a missing edge and never authority (FR-009) |
| `reason`, `reason_source`, `review_ref`, `execution_mode` | string or null | Core's vocabulary |
| `review_result`, `evidence`, `policy_metadata` | open objects | Core's vocabulary; `policy_metadata.lane_head` on every transition, planning moves included; `attestation` only as `no_implementation` on an accepting transition (the `approved_reviewed` attestation retires; no attestation is a forced self-transition, and a terminal state has no self-edge, Decision Moment 01MASVE6ABTG14NRCDNFDK1V94; `canceled_superseded` is an annotation, below, Decision Moment 01MASX80TY8X3N49VD3BSHH2XX); `wp_window`, `pre_review_gate`, the approver, `merge_phase`, `target_branch` as today |
| `authority` | `{kind, basis, source}` | closed; `basis` `asserted` or `verified`; `source` (a URI) exactly when verified; absent when no authority is required (FR-019) |

Not sent: `event_id` and `idempotency_key` (the service mints the id and takes the key as a header), `mission_slug`, `feature_slug`, session timestamps.

### Annotation (`kind: annotation`)

`{kind, mission_id, wp_id, at, actor, delta}`. In `delta`, an absent member means "no change" and `null` clears the slot: `agent`, `shell_pid` (an integer), `shell_pid_created_at`, `assignee`, `role`, `agent_profile`, `agent_profile_version`, `model`, `provider`, `implementer`, `subtasks` (merged by id), `review` (open object), `note` (recorded, not projected). A claim is the claim triple plus `implementer`, in the same unit as its transition; a release sends the triple as `null`. `tracker_refs`, `tracker_refs_replace` and `release_runtime_claim` are gone.

**The canceled-superseded attestation** (Operator ruling "Keep as an authorised annotation", Decision Moment 01MASX80TY8X3N49VD3BSHH2XX) is an annotation on a Work Package in the canceled outcome, never a transition. It carries `attestation: canceled_superseded`, a non-empty reason, the `lane_head` at the time of writing, and the authority record `{kind: operator, basis, source?}` (FR-019; WP17). `consolidate` reads the newest one per canceled Work Package from the served history; it exempts lane commits up to that `lane_head`. **Events dependency:** the proposed `AnnotationDelta` is closed and has no member for this (its open member `review` is the review slot; `policy_metadata` and `authority` are transition-only). The Events rc of C-001 must add an open writer-vocabulary object and `authority` to annotations; the member names are Events'.

### What Core reads instead of folding (FR-021)

| Core field | Served field (proposal §4.4) |
|---|---|
| `lane` | `state` |
| `actor` (display) | `lastTransition.actor`, rendered by Core |
| `last_transition_at`, `last_event_id` | `lastTransition.at`, `lastTransition.eventId` |
| `force_count` | `forceCount` |
| runtime slots | `slots`, `subtasks`, `review` |
| `review_result` | `reviewResult.value` (kept until a later transition carries a new one) |
| `implementer_of_record` | `slots.implementer` |
| cancellation provenance | `lastTransition.reason`, `lastTransition.reasonSource`, read when Core interprets `state` as cancelled |
| `summary`, `event_count` | `stateCounts`, `transitionCount` |
| `mission_slug`, `mission_number`, `mission_type` | Core's own `meta.json` |

History (§4.2) is served in record order, by `event_id`, every line with its `seq`, unredacted, paged with `after=<event_id>`. The seam yields the first line of each `event_id` (the one Events folds, F2) and reports a disagreeing duplicate by its anomaly.

Invariants:
- Rows are written only through the Events write seam (FR-001); Core keeps no reducer (FR-021).
- Only `agent mission create` starts a Mission's ledger (its `MissionCreated` row). No other write reaches a Mission the service holds no ledger for: every status door reads first (FR-004). Core does not seed.
- A Mission the read service answers `404` for is refused `MISSION_LEDGER_NOT_FOUND`, one code, nothing written (FR-004; Decision Moment 01MASHVV1J2M2XNFXT3SX6YT70). A `404` never reads as an empty Mission. A ledger with a line that is not a valid row is refused `STATUS_LEDGER_UNPARSEABLE`.
- A served `discontinuous` anomaly refuses the read (`STATUS_LOG_DISCONTINUOUS`); other anomalies are reported by name.

## Acceptance coverage (FR-024) and the interim checks (FR-025)

Core reads these facts from the served history. It reads no state name for them.

| Term | What Core reads |
|---|---|
| Accepting edge | An edge of the recorded lifecycle into the state that the `land`-carrying edge leaves (Open Packs v0.5.0: the edges into `approved`). With no `land` action authored, no acceptance is declared, and code-lane content is refused `ACCEPTANCE_NOT_DECLARED` (Operator ruling "Yes, refuse by name", Decision Moment 01MASTTH4ZTWK1D8WMW98P6M1H) |
| Canceled outcome | The definition's declared terminal outcome for cancellation, where one is declared (Open Packs #531, item 3); otherwise a terminal state the `land`-carrying edge does not enter (Open Packs v0.5.0: `canceled`, the target of the `cancel` event). A dependency lane whose every Work Package holds it is fully canceled; its content carried by an accepted lane refuses `CANCELED_REACHABLE_VIA_DEPENDENCY` (Decision Moment 01MASTTDMKW2N6WMJKJYDT6YP7). The outcome is terminal: no move leaves it (Decision Moment 01MASVE6ABTG14NRCDNFDK1V94) |
| Canceled attribution (shared lane) | Per Work Package and per line, on a lane holding a Work Package in the canceled outcome and an accepted one: each Work Package's windows (opened at its execution grant), the canceled Work Package's unsuperseded per-path content against its pre-state, and line attribution of whether accepted work superseded it. Surviving content on the target refuses (`Divergence.canceled_content`), even inside an accepted tip; missing or contradictory attribution, or a lane commit outside every window (the closed world for mixed lanes), refuses (Operator ruling "Both, keep attribution", Decision Moment 01MASV9YAKVJ52D6WBXNSCMFQV) |
| Reopen | The authored edge from the accepting state to `planned` (foundation: `approved -> planned`), on `operator` authority, with a reason. `done` and `canceled` are terminal and are never reopened (Decision Moment 01MASVE6ABTG14NRCDNFDK1V94) |
| Acceptance | A recorded transition along an accepting edge, forced or not. It covers what its `lane_head` reaches. Its authority, when one is required, is on the row (FR-019) |
| Execution grant | The claim unit: a transition plus the annotation that records `implementer`. Its `lane_head` opens the work window |
| Work window | From an execution grant's `lane_head` to the newest acceptance's `lane_head`. The next execution grant opens a new window |
| Review cycle | The rows since the latest execution grant. A recorded `review_result` speaks for the cycle only when its `eventId` falls inside it |
| Review range (presentation) | From the execution grant's `lane_head` to the latest `lane_head` of the Work Package: the whole window, without the owned-path filter |
| Implementer actors (interim independence) | Every actor recorded on the Work Package's transitions and claims in the review cycle before its review began, plus each `implementer` slot value in that cycle |

Refusals at landing: `LANE_MOVED_AFTER_APPROVAL` (a commit no acceptance stamp reaches, or outside every work window), `APPROVAL_STAMP_MISSING` (an accepted Work Package with no stamp), and `RESOLUTION_MERGE_UNREVIEWED`. Interim, until a definition declares the guard: `REVIEW_NOT_INDEPENDENT`, `IMPLEMENTATION_MISSING` and `OWNERSHIP_UNRESOLVED`.

## Mission rows (Events 13, one envelope)

`{event_type, at, payload}`, one of 32 typed variants (proposal §3.4). Core writes the lifecycle, decision (one form each), `mission_next` and retrospective variants; every payload carries `mission_id` and `definition` (a reference, or the `ungoverned` / `user-defined` marker). No `aggregate_*`, `project_*`, `schema_version`, `row_version` or `event_id`; Retrospective rows carry no `lamport`. `FollowUpRecorded` is a discriminated `oneOf` (`commit` with `commit_sha`, `pr` with `pr_number`). Mission rows carry no `authority` member. `MissionNextInvoked` and `ProjectInitialized` are not written. Core folds the decision index and run replay over the served Mission history (§4.3).

## Lifecycle transition (recorded)

What S1b-α reads on a work-package lifecycle edge:

| Field | Type | Rule |
|---|---|---|
| `from`, `to`, `event`, `guard` | as S1 | unchanged |
| `on_transition` | list of actions | each exactly one of `executor_action: <id>` (optional `config`), `run: {asset, config?}` or `emit`; authored order kept. **Recorded, not executed** (FR-016; execution is S4) |
| `authority` | role token | the kind of authority taking the edge requires (Charter packs rc.7; `generic` refused). Never a holder (FR-017) |

A `"*"` or list `from` carries `on_transition` and `authority` onto every edge it expands to. A step's `role` is also an authority kind (FR-017); its shape is unchanged.

## Authority source

- `ActivationConfig.authoritySource {uri}`, read from the Charter activation through the provider seam (FR-018). Absent means no source.
- Resolved only through a resolver registered for the URI's scheme. Core registers none, so a named source is unavailable, which for now is reported and does not block.
- Decision per move: `asserted` (no source; or a named source with no resolver or no answer, reported with the notice `AUTHORITY_SOURCE_UNAVAILABLE`), `verified` (the source says the actor holds the kind), `AUTHORITY_NOT_HELD` (refused: it says the actor does not; only a resolver produces it, so today only a test-registered one). The basis stays `asserted` / `verified`; that a named source could not be queried lives in the notice, not in a row field (the row shape is Events #429's). Not blocking is transitional, retired with the first real resolver (Decision Moment 01MARP9T6N420K2ANDKEMJ41ED).

## Recorded definition (`kitty-specs/<mission>/mission-type/`)

Additions to what S1 records:
- `assets/`: the asset files the definition's guards name (`implemented_by: asset:<id>`), with each asset's sidecar (`executable: {runtime, min_version, entry, args}`).
- The execution grant, in `provenance.yaml`:

| Field | Type | Meaning |
|---|---|---|
| `execution_grant.granted` | bool | whether the project allowed this pack's code to run |
| `execution_grant.scope` | `{pack, revision}` | what the grant covers; a Charter-served pack's revision is the served one |
| `execution_grant.by` | `supply_flag` or `project_grant` | `--trust-assets` at supply, or a grant the project recorded for a Charter-served pack |
| `execution_grant.at`, `.actor` | string | when and by whom |

The fingerprint covers `assets/` and the grant, so an edited asset or grant makes the record unreadable (`frozen_definition`).

## Guard evaluation

- **Input**: `guard-1.input` (Charter `contract-packs-v0.1.0-rc.6`, unchanged in rc.7): `interface`, `definition` (the guard, the Mission Type, `from`, `to`, `event`, and the lifecycle or step), `config` and `parameters`.
- **Execution facts → `parameters`**: Core's published, generic set:
  - `repository_root`
  - `mission_directory`
  - `work_package_id`
  - `workspace`

  A fact Core does not have is left out.
- **Outcome**: exactly one of the following. Only `passed` admits the move.

| Outcome | When |
|---|---|
| `passed` | verdict `pass`, exit 0 |
| `failed` | verdict `fail`, exit 1 (findings shown) |
| `unavailable` | exit 2, another exit code, timeout, crash, malformed or oversize output, missing asset or runtime below `min_version` |
| `unauthorised` | no execution grant; the guard did not run |

`on_indeterminate` applies to `unavailable` only. It never applies to `unauthorised`, which is refused at load (Charter ADR-0054 decision 7).

## Mission without Work Packages

A recorded definition with no `work_package_lifecycle`:
- writes no work-package rows;
- refuses `move-task` and `finalize-tasks` with a named code (`MISSION_HAS_NO_WORK_PACKAGES`);
- runs on its own step transitions.

If such a definition declares Work Package moves, it is refused at supply (`WORK_PACKAGE_LIFECYCLE_MISSING`).
