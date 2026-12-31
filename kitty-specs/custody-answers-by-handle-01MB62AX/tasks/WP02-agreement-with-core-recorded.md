---
work_package_id: WP02
title: Agreement with Core's resolver, recorded
dependencies:
- WP01
requirement_refs:
- FR-007
- FR-008
- C-003
- SC-002
planning_base_branch: main
merge_target_branch: main
branch_strategy: Planning artifacts for this mission were generated on main. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into main unless the human explicitly redirects the landing branch.
subtasks:
- T006
- T007
- T008
phase: Phase 2 - Evidence
history:
- at: '2026-12-31T13:20:00Z'
  actor: system
  action: Prompt generated via /spec-kitty.tasks
agent_profile: ''
authoritative_surface: execution-service/docs/
create_intent:
- execution-service/tools/handle-parity.py
- execution-service/docs/handle-parity-2026-12-31.md
execution_mode: code_change
model: claude-fable-5-2
owned_files:
- execution-service/tools/handle-parity.py
- execution-service/docs/handle-parity-2026-12-31.md
- execution-service/docs/next-extractions.md
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP02 - Agreement with Core's resolver, recorded

## Do This First: Load Agent Profile

Load an agent profile for the role below and behave according to its guidance before parsing the rest of this prompt.

- **Role**: `implementer`
- **Profile override**: `` (empty means: select from the role)
- **Agent/tool**: `claude`

---

## IMPORTANT: Review Feedback

- **Has review feedback?**: check the WP's status for a review reference (`spec-kitty agent tasks status`).

---

## Objectives & Success Criteria

- A recorded comparison, on Core's repository, of the service's answer and Core's resolver's answer for the same
  handles: counts of equal answers, and every difference listed with its cause (FR-007, SC-002).
- `next-extractions.md` says what the increment added and what still blocks moving a Core caller (FR-008), and
  decides nothing that is the Architect's (C-003).

## Context & Constraints

- Depends on WP01's build of the service.
- Core's resolver is used as it is, through `specify_cli.context.mission_resolver` of the checkout under comparison.
- The service is started by the person running the comparison (`custody start` or `java -jar ... serve`); the tool
  starts and stops nothing, prints no token, and reads the endpoint file only to call the service.
- Documentation conventions: `SPEC_KITTY_DOCS_CONVENTIONS` (front matter as the neighbouring documents carry it).

## Branch Strategy

- **Strategy**: filled at finalization
- **Planning base branch**: filled at finalization
- **Merge target branch**: filled at finalization

Start through `spec-kitty agent action implement WP02 --agent claude --mission custody-answers-by-handle-01MB62AX`.

## Subtasks & Detailed Guidance

### Subtask T006 - Comparison tool

- **Steps**: `execution-service/tools/handle-parity.py <checkout> <state-dir>`: list every Mission Core's resolver
  indexes in the checkout; for each, ask both sides for its mid8, its slug and its plain slug; classify each pair as
  equal, or different with one of a small set of causes (the service also sees a branch-only undertaking; ambiguous
  on one side only; found on one side only); print counts and the differences as JSON.
- **Files**: `execution-service/tools/handle-parity.py`
- **Validation**: it runs on Core's repository and its counts add up to the handles asked.

### Subtask T007 - Run and record

- **Steps**: build the service from this branch, start it on a clone of Core at a named commit, run the tool, write
  `handle-parity-2026-12-31.md`: what was run (build, commit, command), counts, each class of difference with an
  example and its cause, and what the run does not show.
- **Files**: `execution-service/docs/handle-parity-2026-12-31.md`

### Subtask T008 - Update next-extractions.md

- **Steps**: under step 2, say that the service now answers by handle and point at the comparison; keep the blockers
  (a release, ES-3, ES-8) stated as open.
- **Files**: `execution-service/docs/next-extractions.md`

## Test Strategy (required)

- This WP owes run evidence, not a test (`[evidenced-by-run]`): the recorded comparison is the evidence, and the tool
  that produced it is committed so the run can be repeated. The tool is a one-file script with no lasting regression
  risk of its own.

## Risks & Mitigations

- An unexplained difference is a finding about WP01 or about Core: record it, and send WP01 back if it is the rule.

## Review Guidance

- Re-run the tool, or spot-check three recorded differences by hand against git.
- Does the record claim only what the run shows?

## Progress & Status

Status lives in the Mission's ledger. Read it with `spec-kitty agent tasks status --mission <handle>`.
