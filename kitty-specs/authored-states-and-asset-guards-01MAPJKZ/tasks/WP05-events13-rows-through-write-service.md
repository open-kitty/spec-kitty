---
work_package_id: WP05
title: Events 13 rows written through the write service
dependencies:
- WP01
- WP04
- WP14
- WP17
requirement_refs:
- C-001
- FR-001
- FR-002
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
phase: Phase 2 - Events 13
history:
- at: '2026-12-25T19:40:00Z'
  actor: claude
  action: Prompt generated via /spec-kitty.tasks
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

> **External gate.** The joint Events 13.0.0 release: spec-kitty-events 13.0.0 tagged and on core's release index, the write and read service clients (#405) published, the launcher contract (#404) and the read fields (#411) included, and every maintained reader on 13 (spec C-001). Do not claim this WP until it holds; if it does not, stop and report.

## Objectives & Success Criteria

- Core depends on `spec-kitty-events>=13,<14` and the write and read service clients, from core's release index, hash-locked. The Charter client (0.2.0rc12) and service pin (rc.12) are WP17's, which this WP depends on.
- `pins/write-service.source.yaml` pins the write service build.
- Every work-package row Core writes carries `definition`, a `{lifecycle_id, definition_ref, revision}` triple (data-model.md; research R-2), and authored state names. A Work Package's first row has `from_lane: null`.
- Rows are written only through the Events write service's client (FR-001; Decision Moment 01MAQ8GV65419AA7GFK3SQ01Q4). Core's direct appends to `status.events.jsonl` are removed.
- A stale `from_lane` refusal from the service (409, `stale_from_lane`) is reported as a named refusal: the caller re-reads and decides again. There is no blind retry of the same row.
- Each row of a move that required an authority records it (`authority {kind, basis, source?}`, spec-kitty-events #429, carried by 13.0.0; FR-019), from WP17's decision.
- Commit and placement on the status surface (the coordination worktree or the Mission branch checkout) stay Core's, after the service appends (research R-4).

## Context & Constraints

Read the Mission's `spec.md`, `plan.md`, `research.md`, `data-model.md`, `contracts/` and `quickstart.md` before you start. The Operator's planning rulings are in `decisions/` (Decision Moments 01MAQ8GM7J4SYNS2RZWYRC04YZ, 01MAQ8GQ5DNTMH7QM6CN9CBEGG, 01MAQ8GS5EB8686Q97H7MN4SK3, 01MAQ8GV65419AA7GFK3SQ01Q4, 01MAQ93ANZXV38N132XNQ5M67K and 01MAQAGA9YH0R5RM8AV8S597AN).

- **Pins.** CLAUDE.md "Shared Package Boundary" and "Events services":
  - bounded SemVer from the release index;
  - the lock hash equals the release's `SHA256SUMS`;
  - `scripts/release/check_shared_package_drift.py` and `tests/architectural/test_pyproject_shape.py` refuse other sources;
  - service pins are bumped only via `spec-kitty service vendor`;
  - `build_simple_index.py` must serve the new client projects (`openkitty-events-mission-write-client`, `openkitty-events-mission-status-client`; confirm the names in #405's release).
- **Launcher (#404).** One service per configured root, which is Core's repository root. `missionDirectory` is relative to that root, and paths under `.worktrees/` are accepted after realpath and containment checks. The service is started with a root directory, not a git dir, and runs no git. The lock is Events-owned and per ledger file. Read the released launcher contract for the state directory, single-instance lock, endpoint file and discovery. `RequestContext` is likely `actor` plus `missionDirectory`.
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

## Branch Strategy

- **Strategy**: set by `finalize-tasks`
- **Planning base branch**: `feat/authored-states-and-asset-guards`
- **Merge target branch**: `feat/authored-states-and-asset-guards`, then a PR to `main` (the Operator merges)

Execution worktrees are allocated per computed lane from `lanes.json`. Start with:

```bash
spec-kitty agent action implement WP05 --agent <name> --mission authored-states-and-asset-guards-01MAPJKZ
```

## Subtasks & Detailed Guidance

### The #418 contract (spec-kitty-events PR #419, unmerged on 25 Dec; check the merged and released version before coding)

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

- **Removed modules:** `zeitgeist_attrs` (WP15 retires Core's import), `strict`, `build_lifecycle`, `collaboration`, and the hosted modules. Core imports no other removed module (checked against main 05e5bdcb).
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
  - the recommended state dir is `<gcd>/spec-kitty-write-service` (and a sibling for the read service if it needs its own; follow the released contract);
  - the readiness check hashes realpath(root) as `repositoryId`.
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
  1. Replace each persistence call with the client's append: `RequestContext(actor, missionDirectory)`, rows as written.
  2. Map 409 `stale_from_lane` to a named refusal (for example `STATUS_STATE_MOVED`) that tells the caller to re-read and decide again.
  3. Map any other client error to a named failure.
  4. Core does no git work for status (spec C-008): stop committing `status.events.jsonl` after a move. `BookkeepingTransaction` keeps committing other bookkeeping files, but not the status log. WP07 retires the status-only guards and the merge driver.
  5. Delete the direct append functions in `store.py`; nothing may append to a status log except the service.
  6. Write `mission_id` on every status row from the first. The service's identity check only bites when rows carry it (a row naming another Mission gives 404 `MISSION_NOT_FOUND`).
  7. Address each request by `mission_id`, per the 13.0.0 follow-up contract: write `RequestContext {actor}` with the Mission in the path, and reads with no location parameter. Never use a ledger path Core computes. Launch with `--root` and `--state-dir` only; `--storage-dir` is the service's default. Ledger files and locks are the service's (spec C-008). A first write for a `mission_id` creates its ledger.
  8. Event ids are minted by the service on every route (#418) and returned in the ack. Core mints no `event_id`, and stores the acked id wherever it needs one. Send an idempotency key with each write, so a retry with the same key and body returns the original ack and appends nothing. A retry is only ever this; never re-send a fresh row.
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
  1. Read the released field's name and shape from Events 13.0.0; #429 proposed `authority: {kind, basis: asserted|verified, source?}`, but the shape is Events'.
  2. In `build_status_event`, write it from WP17's decision for every move whose edge or step required an authority; leave it absent otherwise. `source` only when verified.
  3. Write it through the client on all four doors; batch rows carry their own.
  4. Remove any "not recorded on rows" wording WP17 left in output or history notes, and tell WP12 if the upgrade guide already describes the gap.
  5. Tests in `tests/status/test_events13_write.py`: an asserted move records `basis: asserted` and no source; a verified move (test resolver) records the source; an edge with no authority records none; the row validates against the 13.0.0 schema.
- **Notes**: Mission-level step rows carry it where #402's route does; that is WP15's.

## Test Strategy

- `python -m pytest tests/status tests/specify_cli/coordination tests/architectural/test_pyproject_shape.py tests/architectural/test_shared_package_boundary.py -q`, `tests/consolidation` (the touched writers), plus `make test-fast`.

## Risks & Mitigations

- **The gate is the risk.** Do not start before the release. Do not pin unreleased artifacts.
- **Java 25 or native on user machines.** The launcher's refusal must name what is missing and how to install it; WP12 documents it.
- **Test runtime.** Prefer a fake client in unit tests; one integration test uses the real service.

## Review Guidance

- No direct writer remains.
- Rows carry `definition` with the agreed mapping.
- The pins are from the release index and hash-locked.
- Stale-state handling never retries blindly.

- Confirm that the implementer ran `ruff`, `ruff format --check` and `mypy` on the touched files, and that the recorded test counts match.

## Progress & Status

Progress and status live in `status.events.jsonl`, never in this file.

- Record a note: `spec-kitty agent tasks add-history WP05 --note "<what you did>"`
- Mark subtasks: `spec-kitty agent tasks mark-status <Txxx> --status done`
- See status: `spec-kitty agent tasks status --mission authored-states-and-asset-guards-01MAPJKZ`
