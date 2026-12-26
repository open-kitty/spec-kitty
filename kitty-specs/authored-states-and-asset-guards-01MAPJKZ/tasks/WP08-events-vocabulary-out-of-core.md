---
work_package_id: WP08
title: No Events package in Core
dependencies:
- WP04
- WP07
requirement_refs:
- C-010
- FR-003
- FR-010
- SC-004
planning_base_branch: feat/authored-states-and-asset-guards
merge_target_branch: feat/authored-states-and-asset-guards
branch_strategy: Planning artifacts for this mission were generated on feat/authored-states-and-asset-guards. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/authored-states-and-asset-guards unless the human explicitly redirects the landing branch.
subtasks:
- T099
- T100
- T101
- T043
phase: Phase 3 - Core owns its rules
history:
- at: '2026-12-25T19:40:00Z'
  actor: claude
  action: Prompt generated via /spec-kitty.tasks
- at: '2026-12-26T16:00:00Z'
  actor: claude
  action: 'Events 13 readiness amendment (Decision Moment 01MASGBG66E2PQ8TDJQJJKMH5D): T038 and T041 moved to WP18; T039 and T040 moved to WP05; T042 path corrected'
- at: '2026-12-26T18:30:00Z'
  actor: claude
  action: 'Re-planned for the Events 13.0.0 full cut (Option C, DM 01MASP5FVGR4QYDJE07CQVRAE1): retitled ''No Events package in Core''; T042 moved to WP06; T099 (remaining spec_kitty_events imports), T100 (dossier/events.py deleted, item 14) and T101 (the spec-kitty-events dependency dropped from pyproject, uv.lock and the shared-package boundary; the clients'' entries kept; the index keeps serving spec-kitty-events for earlier Core releases) added; T043''s gate widened to no spec_kitty_events import at all'
agent_profile: python-pedro
authoritative_surface: tests/architectural/test_no_events_package.py
create_intent:
- tests/architectural/test_no_events_package.py
execution_mode: code_change
model: ''
owned_files:
- src/specify_cli/dossier/events.py
- src/specify_cli/dossier/__init__.py
- scripts/release/check_shared_package_drift.py
- tests/architectural/test_shared_package_boundary.py
- tests/architectural/test_no_events_package.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP08 – No Events package in Core

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile in the frontmatter (or a user-defined profile), and follow its guidance before reading the rest of this prompt.

- **Profile**: `python-pedro`
- **Role**: `implementer`
- **Agent/tool**: assigned at claim time

If no profile is specified, run `spec-kitty agent profile list` and choose the best match for this WP's `task_type` and `authoritative_surface`.

---

## ⚠️ IMPORTANT: Review Feedback

If this WP was returned from review, the feedback reference is in the status event log (`spec-kitty agent tasks status`). Address every item, and record what you changed with `spec-kitty agent tasks add-history WP08 --note "..."`.

---


> **Re-planned 26 Dec 2026 for the Events 13.0.0 full cut** (Operator ruling, Option C; Decision Moment 01MASP5FVGR4QYDJE07CQVRAE1). Events retires its Python domain package; Core consumes Events only through the generated clients. This WP removes what is left of the Python `spec-kitty-events` from Core, keeps it out with a gate, and drops the dependency. The raw-row migrations (T042) moved to WP06, because WP06 deletes the appends they used.

## Objectives & Success Criteria

- Core's source imports nothing from `spec_kitty_events`, in any form (FR-003, SC-004, revised). An architectural gate enforces it and fails when an import is planted.
- The `spec-kitty-events` dependency is gone from `pyproject.toml` and `uv.lock`, and its entries from the shared-package boundary (the manifest, the drift check, the two architectural gates). The two generated clients keep their entries (WP05).
- Core's release index still serves `spec-kitty-events` for earlier Core releases (`EXTERNAL_SOURCES` unchanged here).
- The dossier emitters are deleted (`dossier/events.py`; proposal §9 item 14).

## Context & Constraints

Read the Mission's `spec.md`, `plan.md`, `research.md` (R-11) and Core's inventory `research/core-events-consumption-map.md` before you start.

- **Imports left after WP06 and WP15** (check with `git grep -n "spec_kitty_events" src`; the map lists them at lane-q): the `mission_next` constants and payload models (`engine.py`, `events.py`, `state/retention.py`, `consolidation/undertaking_landing.py`, `mission_v1/events.py`), the `decisionpoint` / `decision_moment` names (`_decisions_doctor.py`, `fork.py`, `service.py`, `index_fold.py`), `MISSION_CREATED`, `normalize_event_id` and `validate_event` (`mission_check_prerequisites.py`, `status/validate.py`), `SpecKittyEventsError` (`migration/mission_state.py`), the dossier payload models (`dossier/events.py`), and any module-level or function-level import WP06 and WP15 did not reach. WP06 and WP15 remove those in files they move; this WP sweeps the rest.
- **What replaces them.** An event type's name is the generated client's discriminator value (its variant's `event_type` const); where Core names a type for its own use, a Core-local constant. A payload is the generated model. An Events 12 helper with no Events 13 meaning (`normalize_event_id`; the service mints ids) goes.
- **The boundary files.** `.kittify/release/shared-package-compatibility.json`, `scripts/release/check_shared_package_drift.py`, `.github/workflows/check-spec-kitty-events-alignment.yml` (the drift monitor: it keeps running over the clients' entries), `tests/architectural/test_shared_package_boundary.py`, `tests/architectural/test_pyproject_shape.py`, and the consumer contract tests `tests/contract/spec_kitty_events_consumer/` (they test the Python package, which Core no longer consumes).
- **Migration rules.** CLAUDE.md "Migration Ledger Model": never edit a shipped migration; supersede it.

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
- `pyproject.toml`, `uv.lock`, `.kittify/release/shared-package-compatibility.json` (WP05's): drop `spec-kitty-events` (T101)
- `tests/architectural/test_pyproject_shape.py`: drop the `spec-kitty-events` expectations (T101)
- `.github/workflows/check-spec-kitty-events-alignment.yml`: keep it checking the clients; rename only if the Core owner asks (T101)
- any `src/` module where an `spec_kitty_events` import is left (T099)

## Branch Strategy

- **Strategy**: set by `finalize-tasks`
- **Planning base branch**: `feat/authored-states-and-asset-guards`
- **Merge target branch**: `feat/authored-states-and-asset-guards`, then a PR to `main` (the Operator merges)

Execution worktrees are allocated per computed lane from `lanes.json`. Start with:

```bash
spec-kitty agent action implement WP08 --agent <name> --mission authored-states-and-asset-guards-01MAPJKZ
```

## Subtasks & Detailed Guidance

### Moved or retired (re-plan, 26 Dec 2026)

- **T042** (retire the raw-row migrations) moved to **WP06**: WP06 deletes the appends they call.
- T038 and T041 went to WP18 and T039 and T040 to WP05 earlier (Decision Moment 01MASGBG66E2PQ8TDJQJJKMH5D); T039 and T040 are now WP06's.

### Subtask T099 – Remove the remaining `spec_kitty_events` imports

- **Steps**:
  1. List every import left (`git grep -n "spec_kitty_events" src`, plus dynamic imports: `importlib`, string module names).
  2. Replace each as above. Keep behaviour: a name that only fed a deleted path goes with it.
  3. Record each replacement in the history.

### Subtask T100 – Delete the dossier emitters (item 14)

- **Steps**: delete `dossier/events.py` and its re-export in `dossier/__init__.py`. Nothing calls them and nothing reads their rows (inventory §3). `dossier/models.py` and `dossier/snapshot.py` are a local file snapshot and stay.

### Subtask T101 – Drop the dependency

- **Steps**:
  1. Remove `spec-kitty-events` from `pyproject.toml`; `uv lock`; confirm `uv.lock` holds no `spec-kitty-events`.
  2. Remove its entry from `shared-package-compatibility.json`; the drift check and its tests check the two clients.
  3. Update `test_pyproject_shape.py` and `test_shared_package_boundary.py` so they assert the generated clients' boundary and no `spec-kitty-events`.
  4. Delete `tests/contract/spec_kitty_events_consumer/`.
  5. Leave `build_simple_index.py`'s `spec-kitty-events` entry: earlier Core releases resolve it from the same index.
  6. Run `scripts/release/check_shared_package_drift.py`, both gates and `uv sync --frozen --all-extras --check`.

### Subtask T043 – Architectural gate: no Events package (SC-004, revised)

- **Steps**: `tests/architectural/test_no_events_package.py` scans `src/` with an AST and fails on any `import spec_kitty_events…` or `from spec_kitty_events…`, and on a `spec-kitty-events` requirement in `pyproject.toml`. It subsumes the planned vocabulary gate (`Lane`, `validate_transition`, `_ALLOWED_TRANSITIONS`, `SyncLane`, `LANE_ALIASES`, `DECISION_POINT_TERMINAL_REOPEN` can no longer come from Events at all). Prove it fails with a planted import in a temporary file, as the negative control.

## Test Strategy

- `python -m pytest tests/architectural/test_no_events_package.py tests/architectural/test_pyproject_shape.py tests/architectural/test_shared_package_boundary.py tests/release tests/decisions tests/next tests/dossier -q` (the touched modules' tests; `grep -rl check_shared_package_drift tests/` for the drift check's), plus `make test-fast`.

## Risks & Mitigations

- **About 545 `Lane.X` uses** are Core-local constants since WP18; this WP changes no name wholesale (no bulk edit).
- **A hidden dynamic import** passes the AST gate; grep for the module name as a string too.

## Review Guidance

- No `spec_kitty_events` import and no `spec-kitty-events` dependency remain; the gate has a negative control.
- The clients' boundary entries are intact; the index still serves `spec-kitty-events` for earlier releases.
- Confirm that the implementer ran `ruff`, `ruff format --check` and `mypy` on the touched files, and that the recorded test counts match.

## Progress & Status

Progress and status live in the Mission's status log, never in this file.

- Record a note: `spec-kitty agent tasks add-history WP08 --note "<what you did>"`
- Mark subtasks: `spec-kitty agent tasks mark-status <Txxx> --status done`
- See status: `spec-kitty agent tasks status --mission authored-states-and-asset-guards-01MAPJKZ`
