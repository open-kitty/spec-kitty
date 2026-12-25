---
work_package_id: WP08
title: Comment sweep and residual check
dependencies:
- WP07
requirement_refs:
- FR-010
- SC-001
planning_base_branch: main
merge_target_branch: main
branch_strategy: Planning artifacts for this mission were generated on main. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into main unless the human explicitly redirects the landing branch.
subtasks:
- T036
- T037
- T038
phase: Phase 6 - Records
history:
- at: '2026-12-25T10:52:20Z'
  actor: system
  action: Prompt generated via /spec-kitty.tasks
agent_profile: python-pedro
authoritative_surface: src/specify_cli/
create_intent: []
execution_mode: code_change
model: ''
owned_files:
- src/mission_runtime/landing.py
- src/runtime/next/next_invocation_lifecycle.py
- src/runtime/next/runtime_bridge.py
- src/specify_cli/acceptance/__init__.py
- src/specify_cli/cli/commands/accept.py
- src/specify_cli/cli/commands/agent/mission_create.py
- src/specify_cli/cli/commands/agent/status.py
- src/specify_cli/cli/commands/agent/tasks.py
- src/specify_cli/cli/commands/agent/tasks_move_task_hops.py
- src/specify_cli/cli/commands/agent/tasks_parsing_validation.py
- src/specify_cli/cli/commands/decision.py
- src/specify_cli/cli/commands/implement.py
- src/specify_cli/cli/commands/lifecycle.py
- src/specify_cli/consolidation/_constants.py
- src/specify_cli/consolidation/cross_mission_scope.py
- src/specify_cli/consolidation/done_bookkeeping.py
- src/specify_cli/consolidation/lane_cleanup.py
- src/specify_cli/consolidation/origin_gate.py
- src/specify_cli/consolidation/preflight_acceptance.py
- src/specify_cli/consolidation/resolve.py
- src/specify_cli/consolidation/workspace.py
- src/specify_cli/consolidation/wp_evidence.py
- src/specify_cli/core/mission_creation_errors.py
- src/specify_cli/core/paths.py
- src/specify_cli/decisions/lock.py
- src/specify_cli/decisions/models.py
- src/specify_cli/decisions/service.py
- src/specify_cli/git/origin_freshness.py
- src/specify_cli/git/origin_gate.py
- src/specify_cli/lanes/_git.py
- src/specify_cli/lanes/consolidation.py
- src/specify_cli/lanes/for_review_gate.py
- src/specify_cli/lanes/implement_support.py
- src/specify_cli/lanes/worktree_allocator.py
- src/specify_cli/meta_keys.py
- src/specify_cli/missions/_read_path_resolver.py
- src/specify_cli/skills/data/historical_skill_renders.json
- src/specify_cli/status/actor.py
- src/specify_cli/status/emit.py
- src/specify_cli/status/review_result_parse.py
- src/specify_cli/status/transition_pipeline.py
- src/specify_cli/status/work_package_lifecycle.py
- src/specify_cli/status_lanes.py
- src/specify_cli/workspace/context.py
- tests/architectural/test_ci_corpus_trigger_completeness.py
- tests/architectural/test_egress_consent_boundary.py
- tests/architectural/test_planning_lane_branch_requires_target.py
- tests/characterization/_normalize.py
- tests/ci/test_corpus_blocking_home.py
- tests/consolidation/test_evidence_code_literals.py
- tests/consolidation/test_lane_cleanup_kept_report.py
- tests/consolidation/test_merge_target_resolution.py
- tests/consolidation/test_origin_gate.py
- tests/consolidation/test_unwritable_recorded_target_verdict.py
- tests/coordination/test_shared_coord_worktree.py
- tests/core/test_mission_create_idempotency_guard.py
- tests/integration/test_status_emit_on_alloc_failure.py
- tests/mission_runtime/test_decision_ledger_reader_flips.py
- tests/runtime/test_analyze_step.py
- tests/specify_cli/cli/commands/agent/test_add_history_event_log.py
- tests/specify_cli/cli/commands/agent/test_baseline_and_banner_settled.py
- tests/specify_cli/cli/commands/agent/test_claim_ancestry_gate.py
- tests/specify_cli/cli/commands/agent/test_mission_create_phases.py
- tests/specify_cli/cli/commands/agent/test_workflow_canonical_cleanup.py
- tests/specify_cli/cli/commands/test_accept_evidence_preflight.py
- tests/specify_cli/cli/commands/test_accept_waive_path_conventions.py
- tests/specify_cli/cli/commands/test_decision.py
- tests/specify_cli/decisions/test_decisions_lock.py
- tests/specify_cli/decisions/test_service_terminal.py
- tests/specify_cli/lanes/test_predict_lane_worktree.py
- tests/specify_cli/next/test_next_invocation_lifecycle_seam.py
- tests/specify_cli/test_error_backcompat.py
- tests/status/test_caller_seed_refusal_6754.py
- tests/status/test_reducer.py
- tests/status/test_work_package_lifecycle.py
- tests/terminus/test_resolution_merge_move_back_protected_coord.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP08 – Comment sweep and residual check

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
- **Report progress** with `spec-kitty agent tasks add-history WP08 --mission orchestrator-api-retirement-01MAP9KQ --note "..."`.

---

## Markdown Formatting

Wrap HTML/XML tags in backticks. Use language identifiers in code blocks.

## Objectives & Success Criteria

No comment or docstring under `src/` or `tests/` describes `orchestrator-api` as live, and a final grep shows no unintended residue (SC-001). This work package changes no behaviour: comments and docstrings only.

## Context & Constraints

- **`owned_files`** lists the files, at `050d77c8`, that mention the interface and are not owned by another work package. Some are false positives, for example "contract_gate" inside unrelated test names such as `test_mission_review_contract_gate`. Leave those untouched.
- **Notable stale docstrings:**
  - `lanes/worktree_allocator.py:207, :250, :736, :956, :982-984`: the claim that the API "calls this function directly" is false. `_backfill_context_if_missing` stays, because native `allocate_lane_worktree` uses it;
  - `runtime/next/next_invocation_lifecycle.py:21`;
  - `missions/_read_path_resolver.py:782, :1105`;
  - `consolidation/done_bookkeeping.py:10`;
  - `acceptance/__init__.py:455-456, :620`;
  - `decisions/service.py:1081`;
  - `decisions/models.py:70-77`;
  - `meta_keys.py:42`;
  - `core/paths.py:941`;
  - `mission_runtime/landing.py:56`;
  - `consolidation/_constants.py:46`.
- **`runtime/next/`.** The S1 owner asked to be told about edits there. These are docstring-only; mention them in the PR.

## Subtasks & Detailed Guidance

### Subtask T036 – `src/`

- For each owned `src/` file: rewrite the comment so it states the current reason, or delete it when the only reason was the API.
- Never change code in this work package. If you find live code that still references the API, stop and report it: it belongs to WP05 or WP06.

### Subtask T037 – `tests/`

- Same rule for test comments and docstrings, for example `test_reducer.py:1042`, `test_work_package_lifecycle.py:637` and `test_decision.py:1107`.
- `tests/characterization/_normalize.py` may hold normalisation rules for API output. If one is now dead, remove it only if no characterization fixture depends on it.

**From the WP07 review.** Each item below is out-of-map; record it.

1. **Reconcile the unreleased changelog fragments**, so the assembled release notes do not contradict `8569.breaking.md`. The fragments are:
   - `docs/changelog/unreleased/orchestrator-independence-cause.fixed.md:1`
   - `retire-runtime-decision-inputs.breaking.md:2`
   - `core-consumes-only.breaking.md:13,:17`
   - `8534.fixed.md:1`

   In each, drop or reword only the clauses about `orchestrator-api`, `consolidate-mission`, `accept-mission` or design context, which no longer ship in this release. Keep the rest of each entry intact. If removing a clause empties an entry, delete that entry's bullet and say so. These fragments are unreleased, so C-003 does not protect them. Do not touch released changelog files.
2. **`tests/docs/test_check_cli_reference_freshness.py:712-714`.** Make the docstring say the drop from 219 to 184 combines the 27 paths this Mission removed with 8 that were already stale before it.
3. **AGENTS.md, "Approved claim is bounded" passage.** Fix the awkward "; and at the gate through" so the sentence reads cleanly. Change nothing else in AGENTS.md.

**Coordination with the SaaS-residue Op** (branch `claude/core-saas-residue-cleanup`). **Skip `tests/architectural/test_egress_consent_boundary.py`.** That Op rewrites it heavily, and whichever branch lands second rebases. Leave any orchestrator-api mention in it for the rebase.

**From the WP06 review.**
- `tests/architectural/test_evidence_gates_check_origin.py:51`: `_TRIGGERS` still lists `_execute_lane_merge`, which WP05 deleted. The module docstring at :16 names it too. Remove both: they are dead test data, not a guarantee. This is out-of-map; record it.
- Stale "orchestrator-api" prose in `src/specify_cli/consolidation/entry_preflight.py:556` and `consolidation/preflight_retarget.py:282`.

**From WP06.** Stale "orchestrator" wording remains in the `approved_bound.render_refusals` docstring and its ordering comment (`src/specify_cli/consolidation/approved_bound.py`), and in the `_other_mission_status_in` docstring (`consolidation/reconciliation_other_mission.py`). Fix it (out-of-map, recorded).

**From the WP04 review.** `tests/integration/test_sc008_topology_resolution.py`, around :345-349 and :401-427. The comment credits `_ensure_target_branch_checked_out` with healing a bad root. In fact the placement seam and the emit's own canonicalization each heal it on their own. Fix the comment. Optionally drop the stubs the control does not need (`locate_project_root`, `_ensure_target_branch_checked_out`, `canonical_status_read_root`), but only if the control still reproduces the leak. Out-of-map; record it.

**Files no work package owned (added after WP04).** Edit them out-of-map and record it:
- `tests/status/test_recorded_lifecycle_legality.py` :227 and :483: the docstrings list `orchestrator-api` as a live door;
- `tests/status/test_agent_status_emit_cli.py`: a history comment;
- `tests/lanes/test_lane_allocation_integrity_e2e.py`: "orchestrator API's" in prose.

### Subtask T038 – Residual grep and terminology guard

Run:

```bash
grep -rnE "orchestrator_api|orchestrator-api|contract_gate|upstream_contract|specify_cli\.design\b|consolidate-mission|accept-mission" \
  src/ tests/ scripts/ .github/ AGENTS.md pyproject.toml ruff.toml pytest.ini \
  | grep -v -E "removed_tests.json|removed_commands_post_t001.json|cli_tree_base.json|release-notes/|historical_skill_renders.json|retired.py"
```

- Every remaining hit must be one of:
  - a declared-removal record;
  - the retired-skill list;
  - released notes;
  - the new ADR's cross-reference;
  - a false positive (for example `test_mission_review_contract_gate`).
- List the residue and classify each hit in `add-history`.
- Also run `pytest tests/architectural/test_no_legacy_terminology.py`.

## Test Strategy

Run `make test-fast` and the test files of every touched module. Comment-only edits still need `ruff format --check`.

## Review Guidance

- The diff is comments and docstrings only. Spot-check that each is true.
- The residual grep is classified completely.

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
