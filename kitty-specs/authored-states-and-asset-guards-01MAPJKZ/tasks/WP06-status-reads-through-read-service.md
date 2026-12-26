---
work_package_id: WP06
title: Status reads through the read service
dependencies:
- WP05
requirement_refs:
- FR-001
- FR-004
- FR-020
planning_base_branch: feat/authored-states-and-asset-guards
merge_target_branch: feat/authored-states-and-asset-guards
branch_strategy: Planning artifacts for this mission were generated on feat/authored-states-and-asset-guards. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/authored-states-and-asset-guards unless the human explicitly redirects the landing branch.
subtasks:
- T029
- T030
- T031
- T032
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
agent_profile: python-pedro
authoritative_surface: src/specify_cli/status/
create_intent:
- src/specify_cli/status/read_client.py
- tests/status/test_read_service_reads.py
execution_mode: code_change
model: ''
owned_files:
- src/specify_cli/status/read_client.py
- src/specify_cli/status/reducer.py
- src/specify_cli/status/read_surface.py
- src/specify_cli/status/lane_reader.py
- src/specify_cli/status/store.py
- tests/status/test_read_service_reads.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP06 – Status reads through the read service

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

> **External gate.** The joint Events 13.0.0 release: spec-kitty-events 13.0.0 tagged and on core's release index, the write and read service clients (#405) published, the launcher contract (#404), the read fields (#411) and the read-service launcher contract (spec-kitty-events #434) included, and every maintained reader on 13 (spec C-001). Do not claim this WP until it holds; if it does not, stop and report.

> **Open on Events' side (26 Dec 2026):** #434 (read-service launcher) is filed with no shape; #428 is not merged; the mission-status contract is still `1.0.1-SNAPSHOT`. Don't invent their shapes; read them from the release.

## Objectives & Success Criteria

- Core's status read door reads through the Events mission-status read service and its client. Core parses no status log (Decision Moment 01MAQ93ANZXV38N132XNQ5M67K).
- One seam, `src/specify_cli/status/read_client.py`, owns every call to the read service and maps its errors (corrected 26 Dec; contracts/status-row.md):
  - `404 not_found`: the service holds no ledger for the `mission_id` (a Mission made before S1b, since the services never read `kitty-specs/`, or one made on this Core whose `kitty-events/` storage is not in this checkout). The seam returns a typed "ledger not found", which WP07's one helper refuses as `MISSION_LEDGER_NOT_FOUND` (FR-004; Decision Moment 01MASHVV1J2M2XNFXT3SX6YT70). The seam does not try to tell the causes apart;
  - **a 404 never reads as empty**: it never becomes an empty `MissionOverview`, zero Work Packages, an empty history or a default snapshot, on any accessor (contract line in `contracts/status-row.md`);
  - 422 `EVENTS_12_LOG` (history routes, scoped stream), or `ledger: events_12` on the overview (answered 200), arises only from storage edited by hand → the same typed "ledger not found" (`MISSION_LEDGER_NOT_FOUND`);
  - a served `discontinuous` anomaly → `STATUS_LOG_DISCONTINUOUS`, naming the rows. The other seven reasons (`duplicate_event_id_disagrees`, `lane_event_id_unknown`, `taken_without_lane_event_id`, `refused_with_lane_event_id`, `event_id_shared_with_lane_row`, `fact_type_unknown`, `value_unknown`) are not discontinuity: report each by its own name;
  - 500 (the log can't be read whole) → a named failure.
- Review independence read through the service compares the served actor `{tool, role, profile}`; the model is not served (FR-020; Operator ruling "Use the one events offers: tool, role, profile", 26 Dec 2026, Decision Moment 01MASGBS5MJAZFXC1VDHY892CD). This is a recorded change of basis, not a gap to fill.
- The snapshot, `resolve_status_read`, `lane_reader` and history-derived facts (approval stamps `lane_head`, windows `wp_window`, `review_ref`, `review_result`, `evidence`, `execution_mode`) come through the seam.
- An operation reads a Mission once; the hot paths (`next`, the board) make no repeated round trips.

## Context & Constraints

Read the Mission's `spec.md`, `plan.md`, `research.md`, `data-model.md`, `contracts/` and `quickstart.md` before you start. The Operator's planning rulings are in `decisions/` (Decision Moments 01MAQ8GM7J4SYNS2RZWYRC04YZ, 01MAQ8GQ5DNTMH7QM6CN9CBEGG, 01MAQ8GS5EB8686Q97H7MN4SK3, 01MAQ8GV65419AA7GFK3SQ01Q4, 01MAQ93ANZXV38N132XNQ5M67K and 01MAQAGA9YH0R5RM8AV8S597AN).

- **Routes** (`contracts/mission-status` in spec-kitty-events; corrected 26 Dec): every route takes `missionId` alone; there is no `missionDirectory` anywhere (python-client.md "Changed (#418, #411)"). Calls: `MissionsApi.get_mission(mission_id)`, `get_work_package(mission_id, wp)`, `get_work_package_history(mission_id, wp)`, `get_mission_history(mission_id)`, `list_missions()`, and `EventsApi.stream_events` (`?missionId=`).
- **`MissionOverview`** (`MissionHead`): `missionId`; `ledger` (`read | unreadable | events_12`); `workPackages[]` = `WorkPackageSummary{wpId, state, definition, lastEventId, lastTransitionAt}`; `stateCounts`, `wpTotal`, `lastTransitionEventId`, `transitionCount`, `streamCursor`, all null unless `ledger: read`; `missionLedger` and `missionPosition` (#428). `lastTransitionEventId` counts lane rows only (annotations and facts don't move it); `lastEventId` is per WP summary. The overview carries no `meta.json` field: Core reads those itself.
- **Record fields.** `WorkPackageHistory{missionId, wpId, records[oneOf HistoryTransitionRecord | 4 fact records], anomalies[]}`. A record holds `kind, eventId, at, fromState, toState, definition, actor{tool, role, profile}, force, reason, reviewVerdict, policyMetadata, evidence, reviewRef, reviewResult, executionMode` (the client uses snake_case). Redaction: a host path becomes `[path]`, an email `[email]`, a secret-shaped value null, and secret-named members are dropped from `evidence` and `reviewResult`.
- **The actor** (`schemas/Actor.yaml`): "The model is not part of an actor"; a colon-joined string is not split; a value that isn't handle-shaped becomes null. See FR-020.
- **Reaching the service.** Through the read-service launcher contract of spec-kitty-events #434, via WP05's launcher. Core designs no discovery of its own (Decision Moment 01MASGBMSBMAQ1QH8EZ0ZQ6K70).
- **Today.** One text door, `store._partition_event_stream_from_text` (`store.py:709-765`), feeds `read_events`, `read_event_stream` and the `_from_text` variants. `reducer.reduce` (`:200`) and `_snapshot_from_parts` (`:441`) call the package fold. `status/read_surface.py::resolve_status_read` is the one status read door (ADR `2026-11-06-2`).
- **Shape.** Keep the public snapshot shape callers use, unless a field only existed for Events 12 semantics (summary counts of unheld states, `"uninitialized"`). The Events 13 views differ there: adapt the callers, don't fake the old shape.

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
- `src/specify_cli/consolidation/*.py, src/specify_cli/review/wp_range.py`: switch history reads to the seam (T032)
- `src/specify_cli/status/models.py` (`actor_identities_independent`, `review_separation`): compare on the served actor basis (T032, FR-020); WP05 owns the file

## Branch Strategy

- **Strategy**: set by `finalize-tasks`
- **Planning base branch**: `feat/authored-states-and-asset-guards`
- **Merge target branch**: `feat/authored-states-and-asset-guards`, then a PR to `main` (the Operator merges)

Execution worktrees are allocated per computed lane from `lanes.json`. Start with:

```bash
spec-kitty agent action implement WP06 --agent <name> --mission authored-states-and-asset-guards-01MAPJKZ
```

## Subtasks & Detailed Guidance

### Subtask T029 – The read-client seam

- **Steps**:
  1. `read_client.py`:
     - `mission_overview(repo_root, mission_id) -> MissionOverview` (`MissionDetail` is removed in the contract);
     - `wp_history(repo_root, mission_id, wp_id) -> WorkPackageHistory`, holding records and anomalies;
     - `mission_history(repo_root, mission_id)`.
     Key the seam by `mission_id`. Use the service launcher from WP05 (`services/*`, following spec-kitty-events #434) to reach the read service.
  2. Map errors as above. A 404 is the typed "ledger not found" WP07 refuses, never an empty Mission. Treat an unreachable service as a named failure.
  3. Keep any cache to one CLI invocation, keyed by `mission_id` (and `lastTransitionEventId` if needed).

### Subtask T030 – Snapshots from the read service

- **Steps**: re-implement `materialize_snapshot` / `materialize` / `reduce` on the seam. Remove the in-process fold of `status.events.jsonl`. Keep the `StatusSnapshot` public fields that callers read, filled from `MissionOverview`.

### Subtask T031 – `resolve_status_read` and `lane_reader`

- **Steps**: route the read door and `lane_reader` through the seam. There is one ledger per `mission_id` per root, the same from every checkout (`LAUNCHER.md` "Start"; C-008), so status-surface selection no longer selects the status source. It only picks where Core's own files (`meta.json`, `tasks/`) are read.

### Subtask T032 – History reads

- **Steps**:
  1. Provide the history-derived accessors consolidation, review range and approval checks use (latest approval stamp, window opener, review results, evidence) from `wp_history`.
  2. Keep their rules unchanged (S4 owns them); change only the source.
  3. Delete `store.py`'s file parsing once nothing calls it.
  4. **Review independence on the served actor (FR-020).** `status.actor_identities_independent` and `review_separation` read the served `actor{tool, role, profile}`. The `model` segment is not available: two actors that differ only in model are not separated. Record the change of basis in the history. **Separation rule (Operator, DM 01MASHG67RP3Y482Z5EJ4J2HHD):** independent when the roles differ **and** the profile or the tool differs; a role difference alone never separates. Test both negative cases: same role with a different profile, and a different role with the same tool and profile.

### Subtask T033 – Read-path tests

- **Steps**: in `tests/status/test_read_service_reads.py`, using a real read service over a fixture Mission, or the client's test double if Events ships one:
  - the snapshot matches the rows written through WP05;
  - a Mission the service does not know gives the seam's typed "ledger not found"; storage holding a definition-less row (planted by hand) gives the same, from 422 `EVENTS_12_LOG` and from the overview's `ledger: events_12`;
  - **negative test, 404 never empty:** for a `mission_id` the service answers `404`, every seam accessor (`mission_overview`, `wp_history`, `mission_history`, and `materialize_snapshot` / `resolve_status_read` / `lane_reader` on top) raises the typed not-found; none returns an empty overview, zero Work Packages or an empty history. Check the test fails if the mapping is changed to return an empty overview;
  - only a `discontinuous` anomaly gives `STATUS_LOG_DISCONTINUOUS`; another anomaly reason is reported by its name;
  - a reviewer that differs from the implementer only in model is not independent (FR-020);
  - a discontinuous log gives `STATUS_LOG_DISCONTINUOUS`;
  - an unreachable service gives a named failure;
  - one read per operation (count client calls in `next`).

## Test Strategy

- `python -m pytest tests/status tests/next tests/runtime tests/consolidation -q`, plus `make test-fast`. Run consolidation because its reads change source.

## Risks & Mitigations

- **Blast radius.** Every status consumer. Keep the snapshot contract stable, and change callers only where Events 13 semantics differ.
- **Latency.** Measure `next` before and after on a fixture Mission, and record it in the history.

## Review Guidance

- No `status.events.jsonl` parsing remains in the read door.
- Error mapping is exact.
- Consolidation's rules are unchanged (only their source).

- Confirm that the implementer ran `ruff`, `ruff format --check` and `mypy` on the touched files, and that the recorded test counts match.

## Progress & Status

Progress and status live in `status.events.jsonl`, never in this file.

- Record a note: `spec-kitty agent tasks add-history WP06 --note "<what you did>"`
- Mark subtasks: `spec-kitty agent tasks mark-status <Txxx> --status done`
- See status: `spec-kitty agent tasks status --mission authored-states-and-asset-guards-01MAPJKZ`
