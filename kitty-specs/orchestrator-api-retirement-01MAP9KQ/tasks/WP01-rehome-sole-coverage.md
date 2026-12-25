---
work_package_id: WP01
title: Re-home the behaviour only the API tests covered
dependencies: []
requirement_refs:
- SC-002
- SC-003
- FR-006
- FR-007
- NFR-001
planning_base_branch: main
merge_target_branch: main
branch_strategy: Planning artifacts for this mission were generated on main. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into main unless the human explicitly redirects the landing branch.
subtasks:
- T001
- T002
- T003
- T004
- T005
- T006
phase: Phase 1 - Coverage first
history:
- at: '2026-12-25T10:52:20Z'
  actor: system
  action: Prompt generated via /spec-kitty.tasks
agent_profile: python-pedro
authoritative_surface: tests/
create_intent:
- tests/specify_cli/acceptance/test_readiness_of_api_shaped_status_rows.py
execution_mode: code_change
model: ''
owned_files:
- tests/specify_cli/acceptance/test_readiness_of_api_shaped_status_rows.py
- tests/consolidation/test_approved_bound.py
- tests/consolidation/test_lane_window_query_count.py
- tests/consolidation/test_reconciliation.py
- tests/consolidation/test_lane_approval_windows.py
- tests/consolidation/test_resolution_merge_unreviewed.py
- tests/consolidation/test_write_branch_bound.py
- tests/consolidation/characterization_support.py
- tests/terminus/test_approved_lane_resolution_route.py
- tests/status/test_optional_lamport_clock_consumers.py
- docs/development/reference/optional-lamport-clock-consumers.md
- tests/integration/test_governance_provider_journey.py
- tests/specify_cli/missions/test_lane_worktree_status_shadow.py
- tests/specify_cli/lanes/test_for_review_gate_parity.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP01 – Re-home the behaviour only the API tests covered

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile specified in the frontmatter, and behave according to its guidance before parsing the rest of this prompt.

- **Profile**: `python-pedro`
- **Role**: `implementer`
- **Agent/tool**: `claude`

If the profile cannot be loaded (for example `CHARTER_PROVIDER_NOT_ESTABLISHED`), run `spec-kitty agent profile show python-pedro` and follow what it returns, or say that it is unavailable.

---

## ⚠️ IMPORTANT: Review Feedback

- **Has review feedback?** Check the `review_ref` field in the event log (`spec-kitty agent tasks status --mission orchestrator-api-retirement-01MAP9KQ`).
- **You must address all feedback** before your work is complete.
- **Report progress** with `spec-kitty agent tasks add-history WP01 --mission orchestrator-api-retirement-01MAP9KQ --note "..."`.

---

## Markdown Formatting

Wrap HTML/XML tags in backticks. Use language identifiers in code blocks.

## Objectives & Success Criteria

Before anything is deleted, every retained behaviour that is tested **only** through `orchestrator-api` today must have a passing test through the CLI or its owning production entry point (FR-007, FR-006). Each new or rewritten test needs a **same-fixture negative** that fails. That is the non-vacuity rule (tactic `acceptance-criteria-non-vacuity`).

Done when:
- the six subtasks below are in;
- the touched test files pass;
- each new test has been shown to go red when the behaviour it covers is broken (record how in `add-history`);
- no production source file is changed.

## Context & Constraints

- **Evidence.**
  - [research/verification-2026-12-25.md](../research/verification-2026-12-25.md), "Tests that need care".
  - [research.md](../research.md), decisions 7 and 9 and review findings 11 and 12.
- **The API still exists in this work package.** Leave the API test files alone; WP03 deletes them. Read them to extract what they establish.
- **Production paths to test through:**
  - `specify_cli.acceptance.collect_feature_summary(..., strict_metadata=True)`;
  - `specify_cli.consolidation.reconciliation.build_approved_wp_set` (the claim path `consolidate` runs);
  - `spec-kitty agent mission create` (real CLI);
  - `spec-kitty agent action implement` (host claim).

## Subtasks & Detailed Guidance

### Subtask T001 – Readiness of API-shaped status rows (#5781, #5818)

- **Purpose.** `tests/orchestrator_api/test_accept_readiness_of_api_claimed_and_descoped_missions.py` is the only coverage that strict readiness accepts two row shapes that real repositories already hold:
  - claim rows with no `agent` key (the API's shape, #5781);
  - work packages canceled before any claim (#5818).
- **Steps.**
  1. Create `tests/specify_cli/acceptance/test_readiness_of_api_shaped_status_rows.py`.
  2. Seed status events with `emit_status_transition` in the API's row shape. Copy the shapes from the API test: `_api_claimed_and_independently_approved`, and the `_cancel_wp02` variants `host_without_agent`, `host_with_agent` and `api`.
  3. Assert that `collect_feature_summary(strict_metadata=True)` reports the Mission ready for:
     - an API-claimed Mission;
     - a work package canceled before any claim;
     - an API-claimed work package on the coordination surface.
  4. Keep the profile-only review summary assertion.
  5. Negative on the same fixture: the `synthetic` cancellation variant is **not** ready.
- **Do not port.** `accept-mission` / `consolidate-mission` assertions are API-only.
- **Note.** The API test imports `_passing_matrix` from an API-only module. Inline what you need.

### Subtask T002 – The approved bound through the claim path

- **Purpose.** `approved_bound_refusal` is deleted in WP06. Its tests must assert the same refusals through `build_approved_wp_set`, the path `consolidate` runs, and must not call the wrapper.
- **Files.**
  - `tests/consolidation/test_approved_bound.py` (around :809-822)
  - `tests/consolidation/test_reconciliation.py` (around :3457-3474, the "orchestrator-entry" arm)
  - `tests/consolidation/test_lane_approval_windows.py` (around :674-712)
  - `tests/consolidation/test_lane_window_query_count.py`
- **Steps.**
  - **Behaviour tests.** Assert the refusal code and the named work package or commit from the claim path (`LANE_MOVED_AFTER_APPROVAL`, `APPROVAL_STAMP_MISSING`, `APPROVAL_STAMP_NOT_ON_LANE`, `RESOLUTION_MERGE_UNREVIEWED` as applicable).
  - **Retire, don't port**, tests that only asserted "wrapper equals claim": `test_approved_bound_refusal_matches_claim_refusal` and `test_approved_bound_refusal_matches_claim_on_canceled_commits`. Record them for removal (WP03 writes the rows; list the names in `add-history` so WP03 can).
  - **`test_lane_window_query_count.py` is a query-count budget test** (review finding 11). Re-derive the budget for the claim path and document how it was derived. Do not merely re-point the call.
- **After this subtask:** `grep -rn approved_bound_refusal tests/` is empty.

### Subtask T003 – Test-side `refusal_codes`

- **Purpose.** `approved_bound.refusal_codes` loses its only production caller. Tests use it as an assertion helper.
- **Files.**
  - `tests/consolidation/test_resolution_merge_unreviewed.py`
  - `tests/consolidation/test_write_branch_bound.py`
  - `tests/consolidation/test_approved_bound.py` (around :394-405)
  - `tests/terminus/test_approved_lane_resolution_route.py`
- **Steps.**
  - Reuse the existing test-side helper in `tests/consolidation/characterization_support.py` (around :282), or assert codes from the refusal objects directly.
  - `test_approved_bound.py:394-405` tests `refusal_codes` itself. Retire that test and list it for WP03's record.
- **After this subtask:** `grep -rn "approved_bound.refusal_codes\|import.*refusal_codes" tests/` shows only the test-side helper.

### Subtask T004 – The decisions model's optional `event_lamport`

- **File.** `tests/status/test_optional_lamport_clock_consumers.py` (around :193-194), currently `validate_outbound_payload(..., "orchestrator_api")`.
- **Steps.**
  - Check the property directly: a decision event payload or model without `event_lamport` is accepted, and one with it round-trips. Use the decisions model or its JSON shape, not `contract_gate`.
  - Keep `test_inventory_lists_every_core_consumer` green: edit the row in `docs/development/reference/optional-lamport-clock-consumers.md` (around :69) in the same change.

### Subtask T005 – Real-CLI create refuses a definition Charter served under another id (FR-006)

- **Purpose.** Once design-context is gone, `agent mission create` is where the Charter served-definition check runs.
  - Core-level coverage exists: `tests/core/test_governed_mission_create.py:59` (digest recorded) and `:112` (id mismatch).
  - Real-CLI coverage of refusal when Charter is unavailable exists: `tests/integration/test_governance_provider_journey.py:203`.
  - **The id mismatch has no real-CLI test.**
- **Steps.**
  1. In `tests/integration/test_governance_provider_journey.py`, using its `_Project` harness and Charter test double, serve a `research` definition for `checks`.
  2. Run `spec-kitty agent mission create demo --mission-type checks --topology single_branch --json`.
  3. Assert that it exits non-zero, that the output names `MISSION_DEFINITION_ID_MISMATCH`, and that no `kitty-specs/` entry is created.
  4. Paired positive on the same project: served correctly, the same create succeeds.
- **Check how the double serves an id.** The core tests use `_Service(served_id=...)` from `tests/core/test_charter_provider.py`. If the journey's double is an HTTP stub, use its equivalent knob.
- **Re-read after S1.** S1 changed lifecycle-related create refusals.

### Subtask T006 – Set up two shared-behaviour tests through the host CLI

- **Files.**
  - `tests/specify_cli/missions/test_lane_worktree_status_shadow.py`: 9 tests, all set up through `_start_implementation`, which is the API's `start-implementation` (around :199).
  - `tests/specify_cli/lanes/test_for_review_gate_parity.py`: `_start_implementation` setup. Surface 2 of `test_for_review_gate_parity_both_directions` is the API arm; leave the arm itself to WP04, and only change the setup here.
- **Steps.**
  - Replace the setup with host `spec-kitty agent action implement <WP> --mission <handle> --agent <name>` (in-process `CliRunner` or subprocess, whichever the file already uses for the CLI), or the shared fixture helper other lane tests use.
  - The behaviour under test must not change. Assert the same lane-worktree status shadow and the same for-review gate outcomes.

## Test Strategy

- Run every file above.
- Run `tests/specify_cli/acceptance/`, `tests/consolidation/`, `tests/terminus/` and `tests/status/`, plus `tests/integration/test_governance_provider_journey.py`.
- Then run `make test-fast`.
- For each new or rewritten test, show it fails when broken. Revert or monkeypatch the behaviour, see red, then restore. Record that in `add-history`.

## Risks & Mitigations

- **A budget re-derived wrongly.** Document the derivation in the test's docstring.
- **The Charter double cannot serve a mismatched id over the real CLI.** Then escalate: the orchestrator asks the Operator. Do not drop the real-CLI arm silently.

## Review Guidance

- Each R4 behaviour from the inventory has a non-API test, named in `add-history`.
- Each new test has a negative.
- No production code changed.
- No test calls `approved_bound_refusal` or production `refusal_codes`.

## Branch Strategy

- **Strategy**: `single_branch`. This work package runs in the write checkout on `kitty/mission-orchestrator-api-retirement-01MAP9KQ`. There are no lanes and no worktree.
- **Planning base branch**: `main`
- **Merge target branch**: `main`. The Mission lands as one PR (#8569), and the Operator merges it.

> These fields are populated by `spec-kitty agent mission finalize-tasks`.

## Standing rules for every work package of this Mission

- **Read first.** Read [spec.md](../spec.md), [plan.md](../plan.md) and [research.md](../research.md), including the adversarial review dispositions. Read the charter, `.kittify/charter/charter.md`.
- **Re-grep before editing.** Every file list here was taken at `050d77c8`, before S1 (#8565) merged. Re-grep your surface, and record any drift with `add-history`.
- **No replacement** (C-001). No shim, no compatibility layer, no relocated `CONTRACT_VERSION`.
- **History is kept** (C-003). Never edit a shipped migration, released changelog or release notes, `docs/archive`, `docs/reports`, another Mission's `kitty-specs/`, or the body of an existing ADR.
- **Recorded data stays readable** (C-005). A recorded acceptance mode `"orchestrator"` and API-written status rows (claims with no `agent` key) stay readable.
- **Purpose before proxy** (DIRECTIVE_056).
  - Do not port a test whose only guarantee was that two doors agree.
  - Do not keep production code only so that tests have something to call.
  - Do not add a new gate to prove adherence.
- **Recording removed tests.** Each deleted test file, and each deleted test function, gets a row in `tests/architectural/data/removed_tests.json`, shaped like this:
  ```json
  {"file": "...", "kind": "retired", "subject": "...", "reason": "...", "mission": "orchestrator-api-retirement-01MAP9KQ", "work_package": "WPxx"}
  ```
  Add `"test": "Class::name"` for a single function.
- **Tests to run.**
  - `make test-fast`.
  - Every test file of each module you touched.
  - The owning subsystem directories named below.
  - The named architectural gate files only, never the bare `tests/architectural/` directory and never `make test-full` (`NO_FULL_HEAVY_SUITES_IN_MISSION`).
  - Run `uv sync --frozen --all-extras` first and use the checkout's `.venv`.
  - Classify any red with the baseline-red rule in AGENTS.md.
  - Record commands and pass/fail counts with `add-history`.
- **Lint and format.** `uv run --frozen ruff check <files>`, `uv run --frozen ruff format --check --force-exclude <files>`, and mypy on changed source files. Zero new issues, and no new suppressions.
- **Escalate** any decision you need through the orchestrator. It asks the Operator with AskUserQuestion, never only in prose.
