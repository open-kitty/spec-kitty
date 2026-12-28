---
work_package_id: WP05
title: Events 13 clients, service launchers and the client seams
dependencies:
- WP14
- WP17
- WP18
requirement_refs:
- C-001
- C-010
- FR-001
- FR-010
planning_base_branch: feat/authored-states-and-asset-guards
merge_target_branch: feat/authored-states-and-asset-guards
branch_strategy: Planning artifacts for this mission were generated on feat/authored-states-and-asset-guards. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/authored-states-and-asset-guards unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-authored-states-and-asset-guards-01MAPJKZ
base_commit: 84509ce5f3655852d5914e5afc801f716aa312f5
created_at: '2026-12-28T06:59:03.964788+00:00'
subtasks:
- T023
- T024
- T092
- T029
- T091
- T089
phase: Phase 2 - Events 13
history:
- at: '2026-12-25T19:40:00Z'
  actor: claude
  action: Prompt generated via /spec-kitty.tasks
- at: '2026-12-26T16:00:00Z'
  actor: claude
  action: 'Events 13 readiness amendment: T039, T040 and the Events 13 payload builders (T087) folded in so the pin bump lands green (DM 01MASGBG66E2PQ8TDJQJJKMH5D); the meta.json status-ledger marker (T088, DM 01MASGBXV8RNGBYRT2MYCZR486); the kitty-events/ storage guards (T089); read-service launcher from spec-kitty-events #434 (DM 01MASGBMSBMAQ1QH8EZ0ZQ6K70); brief corrections from the audit'
- at: '2026-12-26T16:30:00Z'
  actor: claude
  action: 'One-code amendment (DM 01MASHVV1J2M2XNFXT3SX6YT70, superseding 01MASGBXV8RNGBYRT2MYCZR486): T088 (the meta.json status_ledger marker) removed with mission_metadata.py from owned_files; EVENTS_12_LOG maps to MISSION_LEDGER_NOT_FOUND'
- at: '2026-12-26T18:30:00Z'
  actor: claude
  action: 'Re-planned for the Events 13.0.0 full cut (Option C, DM 01MASP5FVGR4QYDJE07CQVRAE1): the spec-kitty-events>=13 pin removed (no Python 13 package); pins are the two generated clients from the release index (EXTERNAL_SOURCES, spec-kitty-events kept for earlier Core releases) and both services via service vendor at v13.0.0-rc.N; launcher per #434 for both services; T029 (the seams and refusal map, open enums, SERVICE_FAULT, at_regressed, LEDGER_UNPARSEABLE, F2 duplicates) moved in from WP06; T091 test harness and T092 launch client (item 16, Core-owner decision pending) added; T025-T028, T085, T039, T040 moved to WP06 and T087 to WP15; depends on WP14, WP17, WP18 (WP01 and WP04 moved to WP06)'
- at: '2026-12-26T21:00:00Z'
  actor: claude
  action: 'Idempotency (Core owner, 26 Dec 2026, after the Events spike: the Idempotency-Key is optional and generated clients are strict within a major): one Idempotency-Key per logical write on every generated-client write call, retried with the same rows after a lost response (T029); retry test covering a lost response and a prefix append (T091); clients and services pinned at the same 13.x version (T023)'
agent_profile: python-pedro
authoritative_surface: src/specify_cli/status/
create_intent:
- pins/write-service.source.yaml
- src/specify_cli/status/write_client.py
- src/specify_cli/status/read_client.py
- tests/_support/events_services.py
- tests/status/test_events_client_seams.py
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
- src/specify_cli/status/write_client.py
- src/specify_cli/status/read_client.py
- src/specify_cli/lanes/implement_support.py
- src/specify_cli/lanes/for_review_gate.py
- src/specify_cli/lanes/lane_checkout.py
- src/specify_cli/consolidation/preflight.py
- src/specify_cli/consolidation/entry_preflight.py
- tests/_support/events_services.py
- tests/status/test_events_client_seams.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP05 – Events 13 clients, service launchers and the client seams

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


> **External gate (spec C-001, revised for Option C).** A published Events release candidate, `v13.0.0-rc.N` on spec-kitty-events' GitHub releases, carrying the complete interface: the two services (native builds where Events builds them, and the jar), the three contract bundles (`mission-write`, `mission-status`, `service-launch`) and the generated client wheels `openkitty-events-mission-write-client` and `openkitty-events-mission-status-client`, all at `13.0.0rc.N`, with the read-service launcher (spec-kitty-events #434) and the authority record (#429) in. Core integrates on the rc; the final `v13.0.0` pins are WP13's (T103). Do not claim this WP until an rc holds all of that; if not, stop and report.

> **Re-planned 26 Dec 2026 for the Events 13.0.0 full cut** (Operator ruling, Option C; Decision Moment 01MASP5FVGR4QYDJE07CQVRAE1). The interface is spec-kitty-events `kitty-specs/events-13-full-cut-01MASNQX/research/interface-proposal.md`, revision 2 (`f1ce85ae`), below "the proposal". There is **no Python `spec-kitty-events` 13**: Events retires its Python domain package (Events plan WP05), so this WP does **not** pin `spec-kitty-events>=13`. Core keeps its 12.x pin only until WP08 removes the dependency, and no new code may import it. This WP builds the foundation only: no status read or write moves to the services here (WP06 and WP15 do that), so the lane stays green on its own.

## Objectives & Success Criteria

- Core resolves the two generated clients from core's release index, hash-locked, at the rc (`>=13.0.0rc1,<14` while integrating; WP13 T103 moves to `>=13,<14` on the final tag). The index serves them (`EXTERNAL_SOURCES`).
- Both services are pinned through `spec-kitty service vendor` at the rc's service assets (`pins/write-service.source.yaml`, `pins/read-service.source.yaml`), and the read service is launchable.
- Core launches or reaches both services under the launcher contract (spec-kitty-events #434 and the proposal §5): sibling state dirs, a token per service, the same storage, and the `endpoint.json` keys `contract` and `storage_dir`. Launching stays apart from talking to the ledger (Option C).
- Two seams own every call to the ledger services, and nothing else in Core calls them: `status/write_client.py` (write routes) and `status/read_client.py` (read routes). Each maps the contract's refusals and errors to named Core outcomes, by `code` and `reason`, never by HTTP status alone, and treats the enums as open.
- The launch client is the existing hand-written stdlib client (`services/client.py`), re-pointed to `contracts/service-launch` (Core-owner decision on proposal §9 item 16, confirmed by the Core owner 26 Dec 2026; plan "Core-owner decisions").
- Core's dirty, evidence and sparse guards and the consolidation preflights know the service storage `<main working tree>/kitty-events/` (T089).
- A test harness runs the pinned real services for tests that need projections; seam unit tests use canned client responses. No test fake folds rows.
- Nothing in Core reads or writes status through the services yet; `make test-fast` passes in this lane.

## Context & Constraints

Read the Mission's `spec.md`, `plan.md`, `research.md` (R-11), `data-model.md`, `contracts/` and `quickstart.md`, and the proposal §2, §3.1, §3.3, §3.5, §4.1–§4.4 and §5, before you start. The Operator's rulings are in `decisions/`; Option C is 01MASP5FVGR4QYDJE07CQVRAE1.

- **Pins** (CLAUDE.md "Shared Package Boundary" and "Events services"):
  - the client wheels are GitHub release assets of the `v13.0.0-rc.N` tag (Events' one `v*` line: the `service-v*` line ends, ADR-0004 superseded); pin by sha256, and the lock hash equals the release's recorded checksum;
  - add both client project names to `scripts/release/build_simple_index.py`'s `EXTERNAL_SOURCES` under `open-kitty/spec-kitty-events`. **Keep `spec-kitty-events` there**: the index serves every Core release, and earlier ones (rc9 included) still resolve it;
  - `.kittify/release/shared-package-compatibility.json` records the two clients (artifact sha256 = the release checksum). The `spec-kitty-events` entry stays until WP08 drops the dependency;
  - `check_shared_package_drift.py`, `tests/architectural/test_pyproject_shape.py` and `test_shared_package_boundary.py` must pass; no direct reference, no `[tool.uv.sources]`;
  - service pins move only through `spec-kitty service vendor` (`--service write-service` and `--service read-service`, `--tag v13.0.0-rc.N`). The read pin is no longer "CI conformance only".
- **Launcher (#434 and proposal §5).** Each service has its own state dir under the git common dir, siblings (write: `<gcd>/spec-kitty-write-service`; read: the sibling #434 names), its own lock, its own token in its own `endpoint.json`, and an idle timeout and stop. Both are started over the same storage: Core passes no `--storage-dir`, so both take the default `<main working tree>/kitty-events`, and Core checks that both endpoints report the same `storage_dir` and the `contract` it expects, refusing with a named launcher code otherwise. `--root` is the main working tree (first entry of `git worktree list --porcelain`). Exit 0 with the lock held means read `endpoint.json`; the other exit codes keep their named launcher refusals (exit 3 `STATE_DIR_ROOT_MISMATCH`). Readiness: `endpoint.json` exists and the handshake answers. Read the exact keys and exit codes from the released `contracts/service-launch/LAUNCHER.md`; don't invent them. **Landed on Events main as #442 (2004c883):** the read service takes `serve --root --state-dir [--storage-dir] [--idle-timeout]`, every route needs the bearer token, it has handshake, health and shutdown routes, one service per state dir (siblings), `endpoint.json` carries `contract` and `storage_dir`, and the `mission-status.*` properties are removed. Core's launcher and the read client follow it; no `mission-status.*` property is passed anywhere.
- **Events WP04 changes (27 Dec, Operator rulings, landing in #443). These supersede any `seq` reference in this Mission's briefs:**
  - **`seq` is gone from the contract.** History paging, the cursor and the stream's resume point all use `event_id` only. Duplicates that share an `event_id` are served as one record. Unparseable lines are reported as a count only. Core's history walks order by `event_id` (record order) and page with `after=<event_id>`.
  - **`Sent-At` header on every write:** required, RFC 3339, the same form as `at`. Core sets it to the time of the attempt. It is stored as `sent_at` and is not part of the retry comparison: a keyed retry may carry a fresh value, and the first attempt's value is kept.
  - **`recorded_at` removed** from the four DecisionPoint rows and from FollowUpRecorded, because `sent_at` covers it. WP15's row builders drop it.
- **Events 13 cut, squad-review fixes on #443 @ bf50ac68 (27 Dec).** The authoritative list is #443's spec, "Dependencies on Core S1b-α", and COMPATIBILITY.md §13.0.0.
  - **Pinning:**
    - `kernel/service_pin.py` accepts only `service-v*` tags. It must also accept `v13.0.0-rc.N` and `v13.0.0` (the single `v*` line), and still refuse anything else.
    - `services/vendor.py` and both pin files must stop expecting `conformance-fixtures` and a `macos-arm64` binary. The natives are linux-x64, linux-arm64 and windows-x64; elsewhere the service runs as the jar on Java 25.
    - Verify each asset's `.sha256`, `SHA256SUMS`, and the provenance attestation, signer `open-kitty/spec-kitty-events`.
  - **Wire:**
    - A non-integer number with 2^53−1 < |n| < 1e21 is refused `400 REQUEST_MALFORMED`. Core never sends one. Test the refusal mapping.
    - `event_id`, `expectedPreviousEventId` and stream cursors are canonical ULIDs (`^[0-7]…`). Core takes the service's ids as given and never mints them.
    - `StreamRefusal`, `WorkPackageHistoryRefusal` and `PageCursorRefusal` use the open `ReadRefusalCode`. Core maps unknown codes to a named fallback.
    - A keyed retry is recognised before continuity and expected-tail checks, so Core's lost-response retry gets the original acknowledgement.
    - A Mission folder that can't be searched is listed `unreadable`. The other Missions are still served.
- **Events 13 cut, every work package on #443 @ 0dd6e76f (27 Dec):**
  - **No `conformance-fixtures` asset** (Operator ruling, "Drop it"). Remove the `("fixtures", "conformance-fixtures")` entry from `src/specify_cli/services/vendor.py` and the asset's pin from `pins/read-service.source.yaml`. Retire `tests/contract/test_mission_status_conformance.py`, `test_mission_status_artifact_goldens.py` and their helpers. The generated clients are now the conformance surface.
  - **One `v*` release line**, with every asset at one version:
    - three natives per service (linux-x64, linux-arm64, windows-x64);
    - both jars;
    - `contract-bundles` and `contract-tools`;
    - the three client wheels.

    Each asset has its own `.sha256`, and the release also carries `SHA256SUMS` and provenance. `service-v*` ends. Re-vendor both service pins at `v13.0.0-rc.N`. There is no native for macOS, so it runs the jar on Java 25; WP12 documents this.
  - **Read listing:** an unreadable Mission folder is listed as `ledger: unreadable` and the rest are served. `GET /missions/{id}` for that Mission is 500 `mission_dir_unreadable`. Core maps it to a named refusal and lists the other Missions.
  - **rc timing:** no rc before the Operator's settings change and the Lab's licence-metadata PR land.
- **Events WP04 final read contract (#443 @ 8f43daf1, 27 Dec):**
  - History pages through an opaque base64url cursor. The client passes `next` back unchanged and never builds a cursor from an `event_id`.
  - The stream's SSE `id`, `Last-Event-ID` and the overview's `streamCursor` are `event_id`s. An empty ledger's cursor is the zero ULID. An unknown id begins with `log-truncated` (`unknown_event_id`). Core does not use the stream in S1b-α; noted for later consumers.
  - Stored lines are `{event_id, idempotency_key?, sent_at, row}`.
  - Errors:
    - an unparseable ledger line gives 409 `LEDGER_UNPARSEABLE` (write) or `ledger_unparseable` (WP read), and the overview reports a count;
    - a defect gives 500 `SERVICE_FAULT`.
- **Events WP02 changes (26 Dec, in the cut PR):**
  - **Write protocol:** major 2. The write service accepts only `Spec-Kitty-Write-Protocol: 2`, and its `endpoint.json` lists `protocol_versions: [2]`. The read service stays at 1. Bump `SUPPORTED_PROTOCOL_VERSIONS` (`status/__init__.py`, used by `services/resolution.py`) and the header `services/client.py` sends. Test that major 1 is refused against the real service.
  - **Launch routes:** `/handshake`, `/health` and `/shutdown` now live in `contracts/service-launch`, together with `LAUNCHER.md` and the `EndpointFile` schema. Core's hand-written launch client (item 16) is tested against that contract. `POST /shutdown` carries the write protocol header on the write service and no header on the read service. Core does not take the third wheel, `openkitty-events-service-launch-client`.
  - **Versions:** contracts and clients move in lockstep at 13.0.0. Before release they appear as `13.0.0-SNAPSHOT` / wheel `13.0.0.dev0`; pin only a released rc.
  - **State dirs:** a state dir bound by an older build exits 3 `STATE_DIR_ROOT_MISMATCH` with the remedy "remove the stale state dir or use a new `--state-dir`". Core surfaces it by name.
  - **Lock-interop:** retired in Events, together with Core's pin. Remove Core's remaining lock-interop references: `docs/development/reference/lock-interop-spike.md` and the CI shard timings entry, in WP08 or WP12.
- **Protocol.** Ledger routes are under `/api/v1`, bearer token, protocol header major `2` (proposal §3.1).
- **Today.** `services/launcher.py`, `host.py`, `client.py` (stdlib handshake/health/shutdown) and `policies.py` (which still refuses to launch the read service, ADR 2026-10-29-1 D-6, superseded by WP14). `status/write_service_protocol.py` holds the launch shapes (`Handshake`, `Health`, endpoint) and the old ledger shapes.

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
- `src/specify_cli/status/write_service_protocol.py`: move the launch shapes the launcher keeps into `services/` (T092); its ledger shapes stay until WP06 deletes the old write path
- `tests/architectural/test_pyproject_shape.py`, `tests/architectural/test_shared_package_boundary.py`: admit the two client projects (T023)

## Branch Strategy

- **Strategy**: set by `finalize-tasks`
- **Planning base branch**: `feat/authored-states-and-asset-guards`
- **Merge target branch**: `feat/authored-states-and-asset-guards`, then a PR to `main` (the Operator merges)

Execution worktrees are allocated per computed lane from `lanes.json`. Start with:

```bash
spec-kitty agent action implement WP05 --agent <name> --mission authored-states-and-asset-guards-01MAPJKZ
```

## Subtasks & Detailed Guidance

### Subtask T023 – Pins: the generated clients and both services (revised for Option C)

- **Steps**:
  1. `pyproject.toml`: add `openkitty-events-mission-write-client` and `openkitty-events-mission-status-client` at `>=13.0.0rc1,<14`. Do **not** touch the `spec-kitty-events` line (no 13 package exists; WP08 removes the dependency). The `charter` extra stays WP17's.
  2. `build_simple_index.py`: add both names to `EXTERNAL_SOURCES["open-kitty/spec-kitty-events"]`, keeping `spec-kitty-events`. Test against offline release fixtures that the index serves the wheels with the release's checksums.
  3. `uv lock` against the release index; record both clients in `shared-package-compatibility.json`.
  4. `spec-kitty service vendor --service write-service --tag v13.0.0-rc.N` and the same for `read-service`.
  5. Run the drift check and the two architectural gates.
  6. Core pins the two generated clients and both services at the **same** Events 13.x version (the clients are strict within a major, Events idempotency spike, 26 Dec 2026): the client pins in `pyproject.toml` / `uv.lock` and the service tags in `pins/*.source.yaml` name one release. Say so in `shared-package-compatibility.json`'s note, and make the drift check or a test refuse a mismatch if it does not already.
- **Notes**: if the wheels are not on core's index, stop and report. Record the supply-chain review (DIRECTIVE_051, research R-6) for the two new wheels in the history.

### Subtask T024 – Launch or reach both services (#434)

- **Steps**:
  1. `services/policies.py`: both services launchable, bounded by the main working tree; the D-6 rule (git-common-dir scope, read service refused) goes.
  2. `services/launcher.py`, `host.py`: discover a running instance through each service's `endpoint.json`, or start one; a second Core process passing the same state dir finds the lock held, exits 0 and reads `endpoint.json`. Fail closed with the existing launcher codes when no runtime (native or Java 25) is available.
  3. Check both endpoints: same `storage_dir`, expected `contract`; a mismatch is a named refusal.
  4. Expose one entry per service: `write_endpoint_for(repo_root)` and `read_endpoint_for(repo_root)` (base URL, token); the seams (T029) build their client from it.
  5. Reuse `spec-kitty service status` and `stop` for both services.
- **Notes**: the services are long-lived. Start no second instance.

### Subtask T092 – The launch client (Core-owner decision on item 16, confirmed)

- **Decision proposed**: keep Core's hand-written stdlib launch client (`services/client.py`: `/handshake`, `/health`, `/shutdown`), re-pointed to `contracts/service-launch` and tested against it, rather than adding the generated `openkitty-events-service-launch-client` wheel. Rationale in plan "Core-owner decisions". If the Core owner chooses the generated client instead, replace `services/client.py` with it here and add its pin in T023.
- **Steps**:
  1. Move the launch shapes the launcher needs (handshake, health, endpoint) from `status/write_service_protocol.py` into `services/` and align them with the released `contracts/service-launch` schemas (`endpoint.json` with `contract` and `storage_dir`).
  2. One client serves both services (the launch routes are common to both).
  3. Test it against the contract's examples and against the real pinned services (T091).

### Subtask T029 – The client seams and their refusal map (moved from WP06)

- **Steps**:
  1. `status/write_client.py`, the only caller of the write client: `record_transition_unit(mission_id, wp_id, rows, actor, idempotency_key)` (and the batch), `record_annotations`, `record_mission_rows(mission_id, rows, actor, idempotency_key, expected_previous_event_id=None)`, `repair_status_log(mission_id)`. Rows are the generated request models (WP06 and WP15 build them). The seam sends an `Idempotency-Key` on every write and returns the ack's minted `event_id`s. Idempotency (Core owner, 26 Dec 2026, after the Events idempotency spike: the key is optional on Events' routes, and the generated clients are strict within a major): the caller mints **one** key per logical write and the seam requires it (a write call without a key is a Core defect, refused before sending); every generated-client write call goes through the seam, so every one carries the key; the same key and the same rows are resent on every retry of that logical write.
  2. Write refusals (proposal §3.5; route on `code` and `reason`):
     - `409 TRANSITION_REJECTED`: `stale_from_lane` → `STATUS_STATE_MOVED`; `at_regressed` → `STATUS_AT_REGRESSED` (the move's `at` precedes the Work Package's last applied transition); `stale_from_step` → `MISSION_STEP_MOVED`; `stale_previous_event` → `MISSION_ROW_MOVED`. Each tells the caller to re-read and decide again; never a blind retry;
     - `409 LEDGER_UNPARSEABLE` → `STATUS_LEDGER_UNPARSEABLE` (a line needs repair by hand; see spec FR-004);
     - `404 MISSION_NOT_FOUND` → the typed ledger-not-found WP07 renders as `MISSION_LEDGER_NOT_FOUND`;
     - `409 STATUS_LOCK_HELD`, `422 IDEMPOTENCY_KEY_REUSED`, `STATUS_EVENT_PERSISTENCE_VERIFICATION_FAILED` → named failures;
     - `503 SERVICE_BUSY` (honour `Retry-After`) and `SERVICE_DRAINING` (re-read `endpoint.json`), and a lost response (the connection fails after the request was sent): a retry under the same key with the same rows is safe and is the only retry there is;
     - `WRITE_TOKEN_INVALID`: re-read `endpoint.json` once;
     - `REQUEST_MALFORMED`, `REQUEST_REFUSED`, `REQUEST_TOO_LARGE`, `PROTOCOL_VERSION_UNSUPPORTED` → named failures that say Core sent something the contract refuses (a Core defect, never retried);
     - `500 SERVICE_FAULT` → `EVENTS_SERVICE_FAULT`: an Events defect, not a verdict on the move (#440);
     - an unknown code (open enum: the generated client keeps the raw value) → a named failure carrying it.
  3. `status/read_client.py`, the only caller of the read client:
     - `mission_overview(mission_id)` → `MissionOverview` (F14 plus `workPackages[]`);
     - `work_package(mission_id, wp_id)` → `WorkPackageState`;
     - `wp_history(mission_id, wp_id=None)` → every served row of §4.2 in record order (`event_id`), paged with `after=<event_id>` until `next` is null, with the anomalies;
     - `mission_history(mission_id, event_types=(), order="asc", limit=None)` → §4.3 rows.
  4. Read errors: `404` → the typed ledger-not-found (**never** an empty overview, zero Work Packages or an empty history, on any accessor); `409 ledger_unparseable` → `STATUS_LEDGER_UNPARSEABLE`, reporting the unparseable-line count; `500` → a named failure; an unreachable service → a named failure.
  5. Anomalies (open enum): `discontinuous` → `STATUS_LOG_DISCONTINUOUS`, naming `eventId` and the state held; every other reason (`duplicate_event_id_disagrees`, `lane_event_id_unknown`, `taken_without_lane_event_id`, `refused_with_lane_event_id`, `event_id_shared_with_lane_row`, `fact_type_unknown`, `value_unknown`, or one Core does not know) is reported by its own name.
  6. Duplicates (F2): history serves every line, and a duplicate follows the line it duplicates. The seam yields one record per `event_id` (Events serves duplicates as one) and reports a disagreeing duplicate through its anomaly. This applies the contract's stated rule; it is not a fold.
  7. Cache one read per CLI invocation, keyed by `mission_id` and `lastSeq`.
- **Notes**: both seams are addressed by `mission_id` only. Core knows no ledger path.

### Subtask T091 – The service test harness

- **Steps**:
  1. `tests/_support/events_services.py`: a session-scoped fixture that starts the pinned real services (from `make sync-services`) over a temporary repository root, and yields the two seams bound to them; it skips with a named reason only where CI cannot run them, and CI's module lanes provide them (the composite action `.github/actions/sync-services`).
  2. Seam unit tests use canned responses of the generated client (each refusal code, each anomaly, a `404`, a `409 ledger_unparseable`, a `500`, an unknown code).
  3. A retry test against the real services: a write whose response is lost after the service recorded it, then the retry under the same key; and a prefix append (the ledger already holds the first rows of the logical write under that key), then the retry. In both, every row is recorded exactly once and the retry's ack names the same `event_id`s. Assert on the served history.
  4. No test double folds rows or computes a projection: tests that need state go through the real service.

### Subtask T089 – Core's guards know the service storage (`kitty-events/`)

- **Steps** (Core never stages, commits or reads the storage; it only stops counting it as a user edit):
  1. The `implement` dirty check: add `kitty-events/` to the status-owned paths (`lanes/implement_support.py`).
  2. The evidence axis: `status_only_excluded_prefixes` (`lanes/for_review_gate.py`) excludes `kitty-events/`.
  3. The lane sparse exclusion (`lanes/lane_checkout.py`): lane checkouts carry no `kitty-events/`.
  4. The consolidation dirty preflights (`consolidation/preflight.py`, `consolidation/entry_preflight.py`) treat `kitty-events/` as status storage.
  5. Tests: a file under `kitty-events/` does not make `implement` refuse dirty; a lane checkout has no `kitty-events/`; it never counts as owned-file evidence.
- **Notes**: name the path from the launcher contract's default (`storage_dir`). WP07 retires the old `status.events.jsonl` handling.

### Retired or moved from this WP (re-plan, 26 Dec 2026)

- **T025, T026, T027, T028, T085, T039, T040** move to **WP06**: writing work-package rows through the service is the same cut-over as reading them (Core keeps no reducer, so a write path without the read path leaves no lane green).
- **T087** (the Events 13 payload builders) moves to **WP15**: there is no Python payload model to validate against any more; Mission-level rows are built as the write client's typed variants where WP15 moves their writers.
- **T088** stays retired (Decision Moment 01MASHVV1J2M2XNFXT3SX6YT70).
- The pin `spec-kitty-events>=13,<14` is removed from this WP (no such package; Option C).

## Test Strategy

- `python -m pytest tests/status/test_events_client_seams.py tests/specify_cli/services tests/architectural/test_pyproject_shape.py tests/architectural/test_shared_package_boundary.py tests/lanes tests/consolidation/test_preflight*.py -q`, the index builder's tests (`grep -rl build_simple_index tests/`), plus `make test-fast`.

## Risks & Mitigations

- **The gate.** Do not pin an unreleased build: a `main` commit of Events is for local spikes only (C-001).
- **Java 25 or native on user machines.** The launcher's refusal names what is missing and how to install it; WP12 documents it.
- **Generator output.** The generated models' names come from the released bundles; import them from the wheel, never copy them.

## Review Guidance

- The clients and services come from the rc's release assets, hash-locked; `spec-kitty-events` is still served by the index for earlier Core releases.
- No Core module outside the two seams calls a ledger route; launching stays in `services/`.
- Every refusal code of §3.5 and every anomaly reason maps to a named outcome; a `404` never reads as empty.
- No test double folds rows.
- Confirm that the implementer ran `ruff`, `ruff format --check` and `mypy` on the touched files, and that the recorded test counts match.

## Progress & Status

Progress and status live in the Mission's status log, never in this file.

- Record a note: `spec-kitty agent tasks add-history WP05 --note "<what you did>"`
- Mark subtasks: `spec-kitty agent tasks mark-status <Txxx> --status done`
- See status: `spec-kitty agent tasks status --mission authored-states-and-asset-guards-01MAPJKZ`
