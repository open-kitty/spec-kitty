---
work_package_id: WP06
title: Status reads through the read service
dependencies:
- WP05
requirement_refs:
- FR-001
- FR-004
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

> **External gate.** The joint Events 13.0.0 release: spec-kitty-events 13.0.0 tagged and on core's release index, the write and read service clients (#405) published, the launcher contract (#404) and the read fields (#411) included, and every maintained reader on 13 (spec C-001). Do not claim this WP until it holds; if it does not, stop and report.

## Objectives & Success Criteria

- Core's status read door reads through the Events mission-status read service and its client. Core parses no status log (Decision Moment 01MAQ93ANZXV38N132XNQ5M67K).
- One seam, `src/specify_cli/status/read_client.py`, owns every call to the read service and maps its errors:
  - 422 `EVENTS_12_LOG` → `MISSION_CLOSED_EVENTS_12`, with the route "finish or close this Mission on a 12.x release";
  - served anomalies → `STATUS_LOG_DISCONTINUOUS`, naming the rows.
- The snapshot, `resolve_status_read`, `lane_reader` and history-derived facts (approval stamps `lane_head`, windows `wp_window`, `review_ref`, `review_result`, `evidence`, `execution_mode`) come through the seam.
- An operation reads a Mission once; the hot paths (`next`, the board) make no repeated round trips.

## Context & Constraints

Read the Mission's `spec.md`, `plan.md`, `research.md`, `data-model.md`, `contracts/` and `quickstart.md` before you start. The Operator's planning rulings are in `decisions/` (Decision Moments 01MAQ8GM7J4SYNS2RZWYRC04YZ, 01MAQ8GQ5DNTMH7QM6CN9CBEGG, 01MAQ8GS5EB8686Q97H7MN4SK3, 01MAQ8GV65419AA7GFK3SQ01Q4, 01MAQ93ANZXV38N132XNQ5M67K and 01MAQAGA9YH0R5RM8AV8S597AN).

- **Routes** (`contracts/mission-status/openapi.yaml` in spec-kitty-events):
  - `GET /missions/{id}` (`workPackages[].state`, `definition`, `lastEventId`);
  - `GET /missions/{id}/history`;
  - `GET /missions/{id}/work-packages/{wp}/history` (records plus anomalies);
  - `/events?missionId=&missionDirectory=`.
  Per-Mission routes take `missionDirectory`.
- **Record fields.** `HistoryTransitionRecord` carries `eventId, at, fromState, toState, definition, actor, force, reason, reviewVerdict, policyMetadata`, plus the #411 fields `evidence`, `review_ref`, `review_result` and `execution_mode`.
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
     - `mission_detail(repo_root, mission_dir) -> MissionDetail`;
     - `wp_history(repo_root, mission_dir, wp_id) -> WpHistory`, holding records and anomalies;
     - `mission_history(...)`.
     Use the service launcher from WP05 (`services/*`) to reach the read service.
  2. Map errors as above. Treat an unreachable service as a named failure, never an empty Mission.
  3. Add a per-operation cache keyed by `(mission_dir, lastEventId)` if needed, scoped to one CLI invocation.

### Subtask T030 – Snapshots from the read service

- **Steps**: re-implement `materialize_snapshot` / `materialize` / `reduce` on the seam. Remove the in-process fold of `status.events.jsonl`. Keep the `StatusSnapshot` public fields that callers read, filled from `MissionDetail`.

### Subtask T031 – `resolve_status_read` and `lane_reader`

- **Steps**: route the read door and `lane_reader` through the seam. Status-surface selection (the coordination branch versus the Mission branch) still decides which checkout's Mission directory is read.

### Subtask T032 – History reads

- **Steps**:
  1. Provide the history-derived accessors consolidation, review range and approval checks use (latest approval stamp, window opener, review results, evidence) from `wp_history`.
  2. Keep their rules unchanged (S4 owns them); change only the source.
  3. Delete `store.py`'s file parsing once nothing calls it.

### Subtask T033 – Read-path tests

- **Steps**: in `tests/status/test_read_service_reads.py`, using a real read service over a fixture Mission, or the client's test double if Events ships one:
  - the snapshot matches the rows written through WP05;
  - an Events 12 log gives `MISSION_CLOSED_EVENTS_12`;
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
