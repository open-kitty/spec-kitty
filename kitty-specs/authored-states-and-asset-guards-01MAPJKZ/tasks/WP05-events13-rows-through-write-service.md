---
work_package_id: WP05
title: Events 13 rows written through the write service
dependencies:
- WP01
- WP04
- WP14
- WP17
- WP18
requirement_refs:
- C-001
- FR-001
- FR-002
- FR-003
- FR-004
- FR-010
- FR-019
planning_base_branch: feat/authored-states-and-asset-guards
merge_target_branch: feat/authored-states-and-asset-guards
branch_strategy: Planning artifacts for this mission were generated on feat/authored-states-and-asset-guards. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/authored-states-and-asset-guards unless the human explicitly redirects the landing branch.
subtasks:
- T023
- T024
- T025
- T026
- T027
- T028
- T085
- T039
- T040
- T087
- T088
- T089
phase: Phase 2 - Events 13
history:
- at: '2026-12-25T19:40:00Z'
  actor: claude
  action: Prompt generated via /spec-kitty.tasks
- at: '2026-12-26T16:00:00Z'
  actor: claude
  action: 'Events 13 readiness amendment: T039, T040 and the Events 13 payload builders (T087) folded in so the pin bump lands green (DM 01MASGBG66E2PQ8TDJQJJKMH5D); the meta.json status-ledger marker (T088, DM 01MASGBXV8RNGBYRT2MYCZR486); the kitty-events/ storage guards (T089); read-service launcher from spec-kitty-events #434 (DM 01MASGBMSBMAQ1QH8EZ0ZQ6K70); brief corrections from the audit'
agent_profile: python-pedro
authoritative_surface: src/specify_cli/status/
create_intent:
- pins/write-service.source.yaml
- tests/status/test_events13_write.py
execution_mode: code_change
model: ''
owned_files:
- pyproject.toml
- uv.lock
- .kittify/release/shared-package-compatibility.json
- scripts/release/build_simple_index.py
- pins/write-service.source.yaml
- pins/read-service.source.yaml
- src/specify_cli/services/launcher.py
- src/specify_cli/services/host.py
- src/specify_cli/services/client.py
- src/specify_cli/services/policies.py
- src/specify_cli/status/models.py
- src/specify_cli/status/emit.py
- src/specify_cli/status/transition_pipeline.py
- src/specify_cli/status/wire_payload.py
- src/specify_cli/status/write_service_protocol.py
- src/specify_cli/coordination/status_transition.py
- src/runtime/next/_internal_runtime/events.py
- src/specify_cli/cli/commands/agent/tasks_transition_core.py
- src/specify_cli/core/mission_payload.py
- src/specify_cli/mission_metadata.py
- src/specify_cli/lanes/implement_support.py
- src/specify_cli/lanes/for_review_gate.py
- src/specify_cli/lanes/lane_checkout.py
- src/specify_cli/consolidation/preflight.py
- src/specify_cli/consolidation/entry_preflight.py
- tests/status/test_events13_write.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP05 – Events 13 rows written through the write service

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile in the frontmatter (or a user-defined profile), and follow its guidance before reading the rest of this prompt.

- **Profile**: `python-pedro`
- **Role**: `implementer`
- **Agent/tool**: assigned at claim time

If no profile is specified, run `spec-kitty agent profile list` and choose the best match for this WP's `task_type` and `authoritative_surface`.

---

## ⚠️ IMPORTANT: Review Feedback

If this WP was returned from review, the feedback reference is in the status event log (`spec-kitty agent tasks status`). Address every item, and record what you changed with `spec-kitty agent tasks add-history WP05 --note "..."`.

---

> **External gate.** The joint Events 13.0.0 release: spec-kitty-events 13.0.0 tagged and on core's release index, the write and read service clients (#405) published, the launcher contract (#404), the read fields (#411) and the read-service launcher contract (spec-kitty-events #434) included, and every maintained reader on 13 (spec C-001). Do not claim this WP until it holds; if it does not, stop and report.

> **Open on Events' side (readiness audit, 26 Dec 2026; recheck on the 13.0.0 tag, and don't invent their shapes):**
> - #428 (Mission-level rows) is not merged.
> - #429 (the authority record) has no branch and no PR; its shape is undecided (proposal `authority {kind, basis: asserted|verified, source?}`).
> - #432 must land before 13.0.0 in its own PR (`followup.recorded.v2` conditional; Core's shapes don't change).
> - #431 decides whether the WP route answers an unparseable line `409 LEDGER_UNPARSEABLE` or still `500 STATUS_EVENT_PERSISTENCE_VERIFICATION_FAILED`.
> - #434 (the read-service launcher contract) is filed, with no shape yet.
> - No `v13.0.0` tag and no `service-v*` release after `service-v0.1.0-rc.5` exist; contract versions are still `-SNAPSHOT` (mission-write 1.0.2, mission-status 1.0.1) and ship as `-rc.N`.


## Objectives & Success Criteria

- Core depends on `spec-kitty-events>=13,<14` and the write and read service clients, from core's release index, hash-locked. The Charter client (0.2.0rc12) and service pin (rc.12) are WP17's, which this WP depends on.
- `pins/write-service.source.yaml` pins the write service build.
- Every work-package row Core writes carries `definition`, a `{lifecycle_id, definition_ref, revision}` triple (data-model.md; research R-2), and authored state names. A Work Package's first row has `from_lane: null`.
- Rows are written only through the Events write service's client (FR-001; Decision Moment 01MAQ8GV65419AA7GFK3SQ01Q4). Core's direct appends to `status.events.jsonl` are removed.
- A stale `from_lane` refusal from the service (409, `stale_from_lane`) is reported as a named refusal: the caller re-reads and decides again. There is no blind retry of the same row.
- Each row of a move that required an authority records it (`authority {kind, basis, source?}`, spec-kitty-events #429, carried by 13.0.0; FR-019), from WP17's decision.
- Core does no git work for status (spec C-008, superseding research R-4's commit step): the service appends; Core neither commits nor places the ledger.
- Core imports at all on Events 13: `validate_transition`, `Lane` and the Events 12 recordability are gone with the bump (T039), the `doing` alias goes with it (T040), and every lifecycle payload Core still builds validates on 13 (T087). WP18 has already removed `status.Lane`, `DECISION_POINT_TERMINAL_REOPEN` and `zeitgeist_attrs`. The pin bump lands green: `make test-fast` passes in this lane.
- `agent mission create` records `status_ledger: "events-13"` in `meta.json` (T088; FR-004): the marker that tells an S1b Mission from a closed one.
- Core's dirty, evidence and sparse guards and the consolidation preflights know the service's default storage, `<main working tree>/kitty-events/`, so a status write does not make the checkout dirty in Core's eyes (T089).

## Context & Constraints

Read the Mission's `spec.md`, `plan.md`, `research.md`, `data-model.md`, `contracts/` and `quickstart.md` before you start. The Operator's planning rulings are in `decisions/` (Decision Moments 01MAQ8GM7J4SYNS2RZWYRC04YZ, 01MAQ8GQ5DNTMH7QM6CN9CBEGG, 01MAQ8GS5EB8686Q97H7MN4SK3, 01MAQ8GV65419AA7GFK3SQ01Q4, 01MAQ93ANZXV38N132XNQ5M67K and 01MAQAGA9YH0R5RM8AV8S597AN).

- **Pins.** CLAUDE.md "Shared Package Boundary" and "Events services":
  - bounded SemVer from the release index;
  - the lock hash equals the release's `SHA256SUMS`;
  - `scripts/release/check_shared_package_drift.py` and `tests/architectural/test_pyproject_shape.py` refuse other sources;
  - service pins are bumped only via `spec-kitty service vendor`;
  - `build_simple_index.py` must serve the new client projects (`openkitty-events-mission-write-client`, `openkitty-events-mission-status-client`; confirm the names in #405's release).
- **Launcher (write service, `contracts/mission-write/LAUNCHER.md`; corrected 26 Dec).** `serve --root <main working tree> --state-dir <gcd>/spec-kitty-write-service [--idle-timeout s]`. `--root` is the main working tree, the first entry of `git worktree list --porcelain`, never a linked worktree's top level (otherwise exit 3). Exit 0: the lock is held, read `endpoint.json`; 1: dir refused; 2: bad command line (`--git-common-dir` included); 3: `STATE_DIR_ROOT_MISMATCH`. Ready when `endpoint.json` exists and the handshake's `repositoryId` is the sha256 of realpath(root). `<state-dir>/endpoint.json` gives `{port, token}`: base `http://127.0.0.1:<port>/api/v1`, bearer `token`, protocol header argument `1`. One ledger per `mission_id` per root, the same from every checkout. `RequestContext` is `{actor}` only and closed (`missionDirectory` is `REQUEST_MALFORMED`); the Mission is the path id.
- **Launcher (read service).** It has no launcher contract today (`java -jar mission-status-api.jar --mission-status.project-root=… --mission-status.port=8787`: no state dir, endpoint file, lock, token, idle timeout or stop). The Operator ruled "Ask Events for 13.0.0" (26 Dec 2026, Decision Moment 01MASGBMSBMAQ1QH8EZ0ZQ6K70): spec-kitty-events #434 asks for one mirroring the write service's. Consume it as released; Core designs no discovery, port choice or stop of its own. This is a gate item: if 13.0.0 ships without #434, stop and report.
- **Packages** (`docs/guides/python-client.md`): `spec-kitty-events>=13,<14`, `openkitty-events-mission-write-client` (import `openkitty_events_mission_write_client`), `openkitty-events-mission-status-client`. The client wheels are `service-v*` release assets only (per-asset `.sha256`, a `SHA256SUMS` line, an attestation); no index lists them, so pin by sha256.
- **Writers today.** `build_status_event` (`emit.py:163`) is the one builder. Its callers are `transition_pipeline.py:495`, `coordination/status_transition.py:1182` and `emit.py`. Persistence goes through `store.append_events*` (`store.py:498-592`); WP06 owns `store.py`, so remove the append functions there as an out-of-map edit. `bind_event_bridge` (`runtime/next/_internal_runtime/events.py:274`) is unbound (#6195).
- **Mapping.** `lifecycle_id` = the recorded lifecycle id; `definition_ref` = the Mission Type id from `provenance.yaml`; `revision` = `sha256:<digest>` of the recorded definition.

**Working rules (all WPs)**
- Purpose before proxy (CLAUDE.md, DIRECTIVE_056). Verify behaviour at public entry points (`move-task`, `mission-type add`, `init`, `finalize-tasks`, `next`), and assert no private structure. Write no coverage-only tests. Keep the negative cases.
- Use acceptance-first where it gives feedback, and report the real sequence of what you did.
- No Mission-Type-specific rule (C-004): never branch on `research-inquiry`, `software-dev` or a state or step name.
- Run the tests you write or change, your blast radius, and `make test-fast`. Never run the whole suite (`NO_FULL_HEAVY_SUITES_IN_MISSION`). Record the commands and pass/fail counts in the WP history.
- `ruff check`, `ruff format --check --force-exclude <files>` and `mypy` must be clean on every file you touch, with no new suppressions. Keep complexity ≤ 15.
- Run `uv sync --frozen --all-extras` in your lane checkout and test with its own `.venv`.
- Before moving this WP to `for_review`, run `python -m tests._support.specimen_matrix --json` (once WP01 has landed), and record its table and first refusal with `add-history` (spec FR-011).
- If you need an Operator decision, permission or guidance, ask with AskUserQuestion, never only in prose. Merge and release authority stays with the Operator.

**Out-of-map edits this WP is expected to make** (record a one-line rationale in the WP history when you make them):
- `src/specify_cli/status/store.py`: delete the direct append functions (T026)
- `tests/_support/status_rows.py`: flip the row shape (T027)
- `tests/**`: repair tests that built Events 12 rows (T027)
- `src/runtime/next/lifecycle_definition.py`: delete the Events 12 recordability (`diary.Lane` at `:73`, `validate_transition` at `:152`, `_RECORDABLE_*`, `LifecycleNotRecordableError`) (T039); WP09 owns the file
- `src/specify_cli/status/transitions.py`: delete `ALLOWED_TRANSITIONS` and its users (T039); WP04 owns the file
- input-boundary modules calling `resolve_lane_alias`: drop the alias (T040)
- `src/specify_cli/status/lifecycle_events.py`, `src/specify_cli/decisions/emit.py`: the Events 13 payload builders (T087); WP15 owns both and later moves their writers to the Mission-level route
- `src/specify_cli/core/mission_creation.py`: record the status-ledger marker at create (T088); WP15 edits it later for `MissionCreated`
- `tests/status/test_recorded_lifecycle_legality.py`: replace the Events 12 limit test (T039)

## Branch Strategy

- **Strategy**: set by `finalize-tasks`
- **Planning base branch**: `feat/authored-states-and-asset-guards`
- **Merge target branch**: `feat/authored-states-and-asset-guards`, then a PR to `main` (the Operator merges)

Execution worktrees are allocated per computed lane from `lanes.json`. Start with:

```bash
spec-kitty agent action implement WP05 --agent <name> --mission authored-states-and-asset-guards-01MAPJKZ
```

## Subtasks & Detailed Guidance

### The #418 contract (spec-kitty-events PR #419, merged 26 Dec on main `6ad78eb9`/`edc0b7b1`/`f8200367`; check the released version before coding)

Python client diff: `docs/guides/python-client.md` on that branch.

- **Write:**
  - `POST /api/v1/missions/{missionId}/work-package-transitions` (and the other write routes);
  - `context` is `{actor}` only;
  - rows carry the path's `mission_id` and no `event_id`;
  - send `Idempotency-Key` on every write;
  - the ack is `{appendedLines, eventIds[], fsynced, replayed}`;
  - a reused key with different rows gives 422 `IDEMPOTENCY_KEY_REUSED`.
- **Launch:**
  - `serve --root <main worktree> --state-dir <git-common-dir>/spec-kitty-write-service`. Leave `--storage-dir` to its default (`<root>/kitty-events`); Core never passes it.
  - Exit code 3 means a different root or storage than the one first bound. Map it to a named launcher refusal.
- **Read:**
  - by `mission_id` only: `GET /missions`, `/missions/{id}`, `/missions/{id}/work-packages/{wp}`, the history routes (with the #411 fields, redacted per value) and `/events`;
  - `MissionOverview` has no meta.json fields; Core reads those from its own `meta.json`.
- Status written under `kitty-specs/` before #418 is not read (close-and-keep, FR-004).

### Ghost Town (spec-kitty-events PR #426): what 13.0.0 removes

- **Removed modules:** `zeitgeist_attrs` (WP18 retires Core's import), `strict`, `build_lifecycle`, `collaboration`, and the hosted modules. Core imports no other removed module (checked against main 05e5bdcb).
- **Removed event types:** `WPAssigned`, `HistoryAdded`, `ErrorLogged`, `DependencyResolved`, `MissionOriginBound`, `BuildRegistered`, `BuildHeartbeat` and `DecisionPointWidened`. Drop `DecisionPointWidened` from `status/lifecycle_events.py`'s preservation registry; WP10 removes the dead `ErrorLogged` call.
- **Tests:** fix `tests/contract/spec_kitty_events_consumer/test_consumer_contract.py`, namely `test_validate_strict_envelope_is_callable` (`strict` is removed) and the `ConflictResolution` pin, already broken by #397.
- **Decision Moment rows** (`DecisionPoint{Opened,Resolved,Deferred,Canceled}`, `decisions/emit.py`) are written to the Mission's `status.events.jsonl` today, and `decisions/index_fold.py` rebuilds the index from them. Under services-only they need a service route. **Ruled (Operator, first-hand, 26 Dec; corrected the same night):** #402's Mission-level route accepts the four DecisionPoint types and the ten Mission lifecycle types in 13.0.0 (spec-kitty-events #427). Core keeps no direct writer and never needs a storage path. WP15 moves these rows to the route, dropping their Core-minted `event_id`. `InnerStateChanged` goes through #418's annotation route.

### Subtask T023 – Dependency pins

- **Steps**:
  1. `pyproject.toml`:
     - `spec-kitty-events>=13,<14`;
     - the write and read client packages at their released versions.
     The `charter` extra is already at `openkitty-charter-client==0.2.0rc12` (WP17); leave it.
  2. Run `uv lock` against the release index, and record the hashes in `.kittify/release/shared-package-compatibility.json`.
  3. Extend `build_simple_index.py` so the index serves the client projects. Check the hashes against `SHA256SUMS`.
  4. Run `spec-kitty service vendor --service write-service --tag <service-v… carrying #404>` to create `pins/write-service.source.yaml`.
  5. Run `scripts/release/check_shared_package_drift.py` and `pytest tests/architectural/test_pyproject_shape.py tests/architectural/test_shared_package_boundary.py`.
- **Notes**: if the client wheels are not on core's index yet, stop and report. Do not use a direct reference or `[tool.uv.sources]`.

### Subtask T024 – Launch or reach the write service

- **Retire ADR 2026-10-29-1 D-6's launch rule.** `services/policies.py:51-57` still scopes both services to the git common dir and refuses to launch the read service. The 25 Dec rulings make the boundary a configured root, with no git, and route reads through the read service too. Change both policies:
  - write and read are started with `serve --root <repo root> --state-dir <abs dir>` (spec-kitty-events #416). `--git-common-dir` is gone; passing it exits 2.
  - the read service is launchable;
  - the write service's state dir is `<gcd>/spec-kitty-write-service`; `--root` is the main working tree;
  - the write readiness check hashes realpath(root) as `repositoryId`;
  - the read service follows the launcher contract of spec-kitty-events #434 when it is released (state dir, `endpoint.json`, lock, token, idle timeout, stop); the readiness hash above is the write service's only, unless #434 says otherwise.
  - Re-vendor `pins/read-service.source.yaml` to the 13.0.0 service release (`spec-kitty service vendor --service read-service --tag <service-v…>`); it is marked "CI conformance only" at rc.5. Flip the `READ_SERVICE` policy to launchable (`services/policies.py:51-57`).
- **Steps**:
  0. A second Core process passes the same state dir: the launch finds the lock held, exits 0, and reads `endpoint.json`.
  1. Implement the #404 contract in `services/launcher.py` and `host.py`: discover a running instance for the repository root, or start one, and fail closed with a named code (the existing launcher codes) when no runtime (native or Java 25) is available.
  2. Expose a single entry, `write_client_for(repo_root)`, returning the generated client bound to the endpoint.
  3. Bind the EventBridge (#6195) only if the release requires it for writes; otherwise leave it, and note why.
- **Notes**: the service is a long-lived process. Reuse the existing `service status` and `stop` plumbing, and start no second instance.

### Subtask T025 – `StatusEvent` with `definition`

- **Steps**:
  1. Add a `definition` field to `StatusEvent` (`models.py:530-640`).
  2. Make the lane fields open strings: `from_lane: str | None`, `to_lane: str`.
  3. Make `build_status_event` require `definition`, resolved once per move from the recorded lifecycle (the same source as `_resolve_work_package_lifecycle`, `emit.py:485`).
  4. Write `from_lane = None` for a WP's first row.
  5. Update `wire_payload.py` to Events 13 `StatusTransitionPayload` (`definition` required).
- **Notes**: the closed `Lane` enum stays for now as Core's own constants where consolidation still compares names (WP08 decides). Don't widen anything else.

### Subtask T026 – Write rows through the client

- **Steps**:
  1. Replace each persistence call with the client's append: `WorkPackagesApi.record_work_package_transition(mission_id, 1, TransitionUnit{wpId, rows, context:{actor}}, idempotency_key=)` (and the batch, annotation, operational-fact and repair calls). `RequestContext` is `{actor}` only; rows carry no `event_id` and no `idempotency_key` (either is 400 `REQUEST_MALFORMED`), `definition` non-null, `at` RFC 3339 `…T…+00:00` and at most 5 minutes ahead of the service clock. The ack is `DurabilityAck{event_ids[], fsynced, replayed, …}`.
  2. Route on the refusal `code`, never on the status. Map 409 `TRANSITION_REJECTED` `stale_from_lane` to a named refusal (for example `STATUS_STATE_MOVED`) that tells the caller to re-read and decide again. Also map: 409 `LEDGER_UNPARSEABLE` (a manual fix; the WP route uses it once #431 lands, until then a torn line is 500), 409 `STATUS_LOCK_HELD`, 409 `EVENTS_12_LOG` (rendered as `MISSION_CLOSED_EVENTS_12`), 404 `MISSION_NOT_FOUND` (a foreign row in either ledger), 422 `IDEMPOTENCY_KEY_REUSED`, 503 `SERVICE_BUSY` (Retry-After) and `SERVICE_DRAINING` (re-read `endpoint.json`; a retry under the same key is safe), and 500 `STATUS_EVENT_PERSISTENCE_VERIFICATION_FAILED`.
  3. Map any other client error to a named failure.
  4. Core does no git work for status (spec C-008): stop committing `status.events.jsonl` after a move. `BookkeepingTransaction` keeps committing other bookkeeping files, but not the status log. WP07 retires the status-only guards and the merge driver.
  5. Delete the direct append functions in `store.py`; nothing may append to a status log except the service.
  6. Write `mission_id` on every status row from the first. The service's identity check only bites when rows carry it (a row naming another Mission gives 404 `MISSION_NOT_FOUND`).
  7. Address each request by `mission_id`, per the 13.0.0 follow-up contract: write `RequestContext {actor}` with the Mission in the path, and reads with no location parameter. Never use a ledger path Core computes. Launch with `--root` and `--state-dir` only; `--storage-dir` is the service's default. Ledger files and locks are the service's (spec C-008). A first write for a `mission_id` creates its ledger.
  8. Event ids are minted by the service on every route (#418) and returned in the ack. Core mints no `event_id`, and stores the acked id wherever it needs one. Send an idempotency key with each write, so a retry with the same key and body returns the original ack and appends nothing. A replay is recognised only for byte-identical rows, `at` included: build the rows once and resend those bytes; a re-stamped `at` gives 422 `IDEMPOTENCY_KEY_REUSED`. A retry is only ever this; never re-send a fresh row.
- **Notes**: `write_service_protocol.py`'s shapes are replaced by the generated client. Delete what the client supersedes; keep no dual path.

### Subtask T027 – Switch the row factory and repair tests

- **Steps**:
  1. Flip `tests/_support/status_rows.py` (owned by WP01; an out-of-map edit) to Events 13 rows.
  2. Run `tests/status`, `tests/specify_cli/coordination`, `tests/consolidation` and `tests/integration`.
  3. Move tests that build raw rows to the factory as they break.
  4. Provide a test double for the write service (a fake client recording appends, or a session-scoped real service if CI provides one), following the existing service test helpers.
- **Notes**: this is the largest test diff in the Mission. Keep each repair a behaviour-preserving change. A test that asserted Events 12 fold rules (force exemption, approval lift) is now testing Events; delete it with the reason, or point it at Core's own guarantee (research R-3).

### Subtask T028 – Contract and end-to-end tests

- **Steps**: in `tests/status/test_events13_write.py`:
  - a `move-task` writes through the client;
  - the row validates as Events 13 `diary.StatusEvent`;
  - `definition` matches the recorded definition;
  - the first row has `from_lane: null`;
  - a stale `from_lane` is refused by name, with nothing written;
  - no code path appends to `status.events.jsonl` directly (assert behaviour: with the service unavailable, the move is refused, not written locally).

### Subtask T085 – Record the authority on rows (FR-019)

- **Purpose**: Events 13.0.0 carries spec-kitty-events #429, an optional authority record on transition rows. Folded here because this WP builds every row and adopts 13.0.0 (Operator via the Root Dispatcher, 26 Dec 2026).
- **Steps**:
  0. **OPEN:** #429 has no branch or PR yet (PR #428 defers it to "its own PR"). If 13.0.0 ships without it, the DM 01MARNM05GCCZFW2KV7F85Q561 fallback applies: authority stays enforced (WP17) and shown in output, the row does not record it, and the gap is stated in the history and to WP12.
  1. Read the released field's name and shape from Events 13.0.0; #429 proposed `authority: {kind, basis: asserted|verified, source?}`, but the shape is Events'.
  2. In `build_status_event`, write it from WP17's decision for every move whose edge or step required an authority; leave it absent otherwise. `source` only when verified.
  3. Write it through the client on all four doors; batch rows carry their own.
  4. Remove any "not recorded on rows" wording WP17 left in output or history notes, and tell WP12 if the upgrade guide already describes the gap.
  5. Tests in `tests/status/test_events13_write.py`: an asserted move records `basis: asserted` and no source; a verified move (test resolver) records the source; an edge with no authority records none; the row validates against the 13.0.0 schema.
- **Notes**: Mission-level step rows carry it where #402's route does; that is WP15's.

### Subtask T039 – Remove Events transition rules and the Events 12 checks (moved from WP08, 26 Dec)

- **Why here:** on Events 13 `validate_transition`, `diary.Lane` and `status.Lane` are gone, and `runtime/next/lifecycle_definition.py:73` imports `diary.Lane` at module level, so nothing under `runtime.next` imports after the bump (readiness audit B1, Decision Moment 01MASGBG66E2PQ8TDJQJJKMH5D). These are Events 12's own rules, so they go with the bump, not ahead of it.
- **Steps**:
  1. Delete `_events_records_unforced`, `_wire_contract_allows_force_free` and their call sites in `tasks_transition_core.py` (the function-level imports at `:283-284` and `:900-902`).
  2. Delete `_RECORDABLE_*`, `_events_accepts_first_move`, the `diary.Lane` import (`:73`), the `validate_transition` probe (`:152`) and `LifecycleNotRecordableError` in `lifecycle_definition.py`. Remove the refusal `LIFECYCLE_NOT_RECORDABLE`.
  3. Delete `status/transitions.py` `ALLOWED_TRANSITIONS` and its users.
  4. Legality comes only from the recorded lifecycle and Core's integrity checks.
- **Notes**: `tests/status/test_recorded_lifecycle_legality.py::test_an_edge_events_12_cannot_record_is_refused_at_the_move_and_writes_nothing` asserted the Events 12 limit. Replace it with one asserting that a non-incumbent edge is admitted.

### Subtask T040 – Remove the `doing` alias (moved from WP08, 26 Dec)

- **Why here:** not needed for the import, but it is an Events 12 reading of state names, not behaviour-preserving there, so it goes with the bump (readiness audit, WP08 §3).
- **Steps**: stop resolving `doing` to `in_progress` at every input boundary (`resolve_lane_alias`, about 10 callers; `status_lanes.LANE_ALIASES`). A Mission with a recorded lifecycle takes state names as authored. A `doing` typed against a lifecycle without that state is refused as an unknown state.

### Subtask T087 – Events 13 payload builders (folded in, 26 Dec)

- **Why here:** on 13 these payloads require `mission_id` (ULID) and `definition`, so payload validation fails at runtime after the bump (readiness audit B1). WP15 later moves their writers to the Mission-level route; this WP makes the rows valid.
- **Steps**:
  1. `mission_id` and `definition` (`{definition_ref, revision, lifecycle_id?}`, or `{marker: ungoverned|user-defined, label?}`) on `MissionCreatedPayload` (`core/mission_payload.py:85`), `WPCreated`, `MissionReopened`, `FollowUpRecorded` and `ReviewerSelfApproval` (`status/lifecycle_events.py`). `aggregate_id` is the Mission ULID except on `WPCreated` and `ReviewerSelfApproval` (the WP).
  2. `DecisionPointResolved` is written for `resolved` only (`terminal_outcome` is the constant `resolved` on 13). A deferral or cancellation is written as its own row: add `emit_decision_deferred` / `emit_decision_canceled` in `decisions/emit.py` and call them where `decision defer` / `decision cancel` reach `emit_decision_resolved` today (`decisions/emit.py:311-364`; one form, Decision Moment 01MAS5YB7F51P5FPMCF4NTT22A). Payload: `decision_point_id, origin_surface, mission_id, run_id, mission_slug, mission_type, definition, rationale, state_entered_at, recorded_at, deferred_by` (or `canceled_by`). `decisions/index_fold.py` (WP18's) reads the three terminal types.
  3. Drop `DecisionPointWidened` from `lifecycle_events.py`'s preservation registry (Ghost Town).
  4. Validate each built row with `spec_kitty_events.conformance.validate_event` in a test.
- **Notes**: shapes from `src/spec_kitty_events/producer_contract/composed/legacy/*.v2.legacy.schema.json` on the 13.0.0 tag. #428 and #432 are open; read the released shapes, don't invent them.

### Subtask T088 – The status-ledger marker in `meta.json` (FR-004; Decision Moment 01MASGBXV8RNGBYRT2MYCZR486)

- **Why here:** this WP is the first to write through the service, so a Mission created from here on is an S1b Mission. The services never read `kitty-specs/`, so Core needs its own discriminator (readiness audit B4; Operator ruling "meta.json marker").
- **Steps**:
  1. Add `status_ledger: "events-13"` to the `meta.json` fields in `mission_metadata.py`, with a `record_status_ledger(meta)` helper in the style of `record_mission_base_sha` (written once; never overwritten).
  2. Call it from `core/mission_creation.py` at `agent mission create`, beside the other create-time fields. Never write it into an existing Mission (C-002); no migration adds it.
  3. Check that the `meta.json` merge driver (`spec-kitty-meta`) and the `meta.json` readers keep an unknown-to-them field.
  4. Test: a Mission created on this Core carries the marker; a re-run of create does not rewrite it. WP07 implements the refusal that reads it.

### Subtask T089 – Core's guards know the service storage (`kitty-events/`; readiness audit B5)

- **Why here:** by default the write service stores ledgers in `<main working tree>/kitty-events/`, which the user commits (C-008). Every status write therefore dirties the main working tree, and Core's guards know only `kitty-specs/<slug>/status.events.jsonl`. Without this, `WRITE_CHECKOUT_DIRTY` and the consolidation "commit, stash or revert" refusals follow the first move, and a `kitty-events/` committed on a lane branch puts ledgers in lanes.
- **Steps** (Core never stages, commits or reads the storage; it only stops counting it as a user edit):
  1. The `implement` dirty check: add `kitty-events/` to the status-owned paths (`lanes/implement_support.py:162`).
  2. The evidence axis: `status_only_excluded_prefixes` (`lanes/for_review_gate.py:180`) excludes `kitty-events/`, so a ledger never counts as implementation evidence.
  3. The lane sparse exclusion (`lanes/lane_checkout.py`, `_MISSION_STATUS_FILE_NAMES` and the exclusion paths near `:326` and `:456`): lane checkouts carry no `kitty-events/`.
  4. The consolidation dirty preflights (`consolidation/preflight.py`, `consolidation/entry_preflight.py`) treat `kitty-events/` like the status log they already exempt.
  5. Tests: a `move-task` followed by `implement` of the next WP is not refused dirty; a lane checkout has no `kitty-events/`; a ledger file never counts as owned-file evidence.
- **Notes**: name the storage path from the launcher contract's default; Core never passes `--storage-dir`. WP07 retires the old `status.events.jsonl` handling.

### Work that can start before the release (readiness audit)

- Extend `build_simple_index.py` to serve `openkitty-events-mission-{write,status}-client` from `service-v*` releases, tested against offline release fixtures.
- The write-service half of the launcher can be drafted against main's `LAUNCHER.md` and a locally built jar. It cannot land: C-001 forbids pinning an unreleased build.

## Test Strategy

- `python -m pytest tests/status tests/specify_cli/coordination tests/architectural/test_pyproject_shape.py tests/architectural/test_shared_package_boundary.py tests/next tests/decisions tests/lanes -q`, `tests/consolidation` (the touched writers and preflights), plus `make test-fast`. The pin bump must leave `make test-fast` green in this lane.

## Risks & Mitigations

- **The gate is the risk.** Do not start before the release. Do not pin unreleased artifacts.
- **Java 25 or native on user machines.** The launcher's refusal must name what is missing and how to install it; WP12 documents it.
- **Test runtime.** Prefer a fake client in unit tests; one integration test uses the real service.

## Review Guidance

- No direct writer remains.
- Rows carry `definition` with the agreed mapping.
- The pins are from the release index and hash-locked.
- Stale-state handling never retries blindly.
- Core imports and `make test-fast` passes on Events 13; no Events 12 check or `doing` alias remains.
- A new Mission carries `status_ledger: "events-13"`; no existing Mission is given it.
- A status write never makes Core's guards see a dirty checkout.

- Confirm that the implementer ran `ruff`, `ruff format --check` and `mypy` on the touched files, and that the recorded test counts match.

## Progress & Status

Progress and status live in `status.events.jsonl`, never in this file.

- Record a note: `spec-kitty agent tasks add-history WP05 --note "<what you did>"`
- Mark subtasks: `spec-kitty agent tasks mark-status <Txxx> --status done`
- See status: `spec-kitty agent tasks status --mission authored-states-and-asset-guards-01MAPJKZ`
