---
work_package_id: "WPxx"
subtasks:
  - "Txxx"
dependencies: []      # WP ids this WP depends on, copied from the authoritative WP list (wps.yaml, else tasks.md)
requirement_refs: []  # Requirement ids from spec.md (FR/NFR/C/SC), copied from the WP list; must agree with it
# scope: codebase-wide  # Only for broad owned_files overlap with WPs that have no dependency path to this one
title: "Replace with work package title"
task_type: "implement"  # implement | review | plan | specify | research - drives the role suggestion
phase: "Phase N - Replace with phase name"
execution_mode: "code_change"  # code_change | planning_artifact - code_change WPs may never own kitty-specs/ paths; planning_artifact WPs must confine every owned_files entry to kitty-specs/
owned_files:  # Repo-root-relative paths/globs this WP owns (e.g. src/..., tests/...) - never host-absolute or worktree-prefixed; a code_change WP must never list a kitty-specs/ path (finalization rejects it); per-WP design notes / kitty-specs deliverables go in a separate planning_artifact WP confined to kitty-specs/; a WP that owes no implementation writes owned_files: [] with execution_mode planning_artifact, authoritative_surface "" and create_intent []
  - "src/replace/with/owned/surface.py"
  - "tests/replace/with/owned/test_surface.py"
authoritative_surface: "src/replace/with/primary/surface/"  # Repo-root-relative prefix; must prefix at least one owned_files entry
create_intent:  # Repo-root-relative paths this WP will CREATE (suppresses literal-path zero-match at finalize)
  - "tests/replace/with/new/test_surface.py"
role: ""           # The role this WP asks for (e.g., "implementer", "reviewer"); the profile is selected from it
agent_profile: ""  # Optional override; leave empty unless the operator pins a profile for this WP
agent: ""          # CLI agent/tool identifier (claude, codex, copilot, etc.)
model: ""          # Model identifier (e.g., claude-sonnet-4-6) - optional
assignee: ""       # Optional friendly name when claimed/in_progress
shell_pid: ""     # PID captured when the task was claimed
history:
  - at: "{{TIMESTAMP}}"
    actor: "system"
    action: "Prompt generated via /spec-kitty.tasks"
---

# Work Package Prompt: {{work_package_id}} - {{title}}

## Do This First: Load Agent Profile

Load an agent profile for the role below and behave according to its guidance before parsing the rest of this prompt. With Spec Kitty, for example: the `/spk-charter-profile-load` skill, or, if your host cannot run skills, `spec-kitty agent profile show <profile-id>` and apply the profile it prints.

- **Role**: `{{role}}`
- **Profile override**: `{{agent_profile}}` (empty means: select from the role)
- **Agent/tool**: `{{agent}}`

If no profile override is set, use the profile the active preset activates for the role; otherwise choose from the available profiles (with Spec Kitty: `spec-kitty agent profile list`) one whose `role` is it (or, failing that, whose `alt-roles` include it), preferring one whose specialization context matches this work package's languages and `authoritative_surface`.

---

## IMPORTANT: Review Feedback

**Read this first if you are implementing this task!**

- **Has review feedback?**: Check the WP's status for a review reference (with Spec Kitty: the `review_ref` field shown by `spec-kitty agent tasks status`).
- **You must address all feedback** before your work is complete. Feedback items are your implementation TODO list.
- **Report progress**: As you address each feedback item, record what you changed in the status event log (with Spec Kitty: `spec-kitty agent tasks add-history <WPID> --note "..."`).

---

## Review Feedback

*[If this WP was returned from review, the reviewer feedback reference appears in the status event log.]*

---

## Markdown Formatting

Wrap HTML/XML tags in backticks: `` `<div>` ``, `` `<script>` ``
Use language identifiers in code blocks: ````python`,````bash`

---

## Objectives & Success Criteria

- Summarize the exact outcomes that mark this work package complete.
- Call out key acceptance criteria or success metrics for the bundle.

## Context & Constraints

- Reference prerequisite work and related documents.
- Link to supporting specs: `kitty-specs/.../spec.md`, `kitty-specs/.../plan.md`, `kitty-specs/.../tasks.md`, data model, contracts, research, quickstart.
- Name the governance that applies, wherever it comes from: guidance rendered into the step, direct Charter consultation, or native guidance your harness loads (skills, packs).
- **Contracts that pin closed sets**: if an in-scope contract (`contracts/`, the spec, a schema) pins a closed set of values (event or payload discriminators, enum members, status, reason or diagnostic codes, branch or lane names), name those contracts here so the implementer loads them.
- Highlight architectural decisions, constraints, or trade-offs to honor.

## Branch Strategy

- **Strategy**: {{branch_strategy}}
- **Planning base branch**: {{planning_base_branch}}
- **Merge target branch**: {{merge_target_branch}}

> These fields are filled at finalization (with Spec Kitty: `spec-kitty agent mission finalize-tasks`).
> Do NOT change them by hand: nothing hand-edits the finalized task metadata (dependencies, owned files, requirement refs, lanes and branch fields) after the finalize commit; a later change to it is made and finalization run again. The implement/review hand-off of a WP's `role` and `agent_profile` is the one later frontmatter edit.

Start this work package through the executor's implement action, which allocates
its workspace from the computed lanes (none for `single_branch`). With Spec Kitty,
for example: `spec-kitty agent action implement {{work_package_id}} --agent <name> --mission <mission-slug>`.

## Subtasks & Detailed Guidance

### Subtask TXXX - Replace with summary

- **Purpose**: Explain why this subtask exists.
- **Steps**: Detailed, actionable instructions.
- **Files**: Canonical paths to update or create.
- **Parallel?**: Note if this can run alongside others.
- **Validation**: How to verify the subtask is done (tests to run, output to check).
- **Notes**: Edge cases, dependencies, or data requirements.

### Subtask TYYY - Replace with summary

- Repeat the structure above for every included `Txxx` entry.

## Test Strategy (required)

- Specify the tests the WP owes (DIRECTIVE_034: behaviour with a lasting regression risk) and where they live, or name the run or gate (`[evidenced-by-run]`) that evidences configuration or glue work without that risk.
- If the WP owes neither a test nor run evidence, say so and give the reason (for example, docs-only).
- Provide commands or scripts to run.
- Describe fixtures or data seeding expectations.
- A committed, repository-testable proof must not depend on a gitignored or
  otherwise uncommitted input (it is absent from lane worktrees and CI): name the
  committed artefact that is the proof's authority.
- If an in-scope contract pins a closed set of values, load the contract and add
  at least one test that compares the implementation's exact values with the
  contract or a single source-of-truth constant; a behaviour test alone does not
  catch a near-miss value.
- If this WP owns typed sources (including tests), include the project's
  configured compiler/typecheck command, matching CI. A passing test runner
  does not replace compiler diagnostics; a failed compiler check fails the gate.

## Risks & Mitigations

- List known pitfalls, performance considerations, or failure modes.
- Provide mitigation strategies or monitoring notes.

## Review Guidance

- Key acceptance checkpoints for `/spec-kitty.review`.
- Any context reviewers should revisit before approving.
- If typed sources changed, confirm the implementer ran the configured compiler
  check in addition to the test runner and that compiler diagnostics passed.
- If an in-scope contract pins a closed set of values, check every value is
  accepted and emitted verbatim.

## Progress & Status

Progress, history, and status all live in the status event log - never in this
prompt file. Do **not** hand-edit a history section here. With Spec Kitty, for
example (the log is `status.events.jsonl`):

- **Record a progress note**: `spec-kitty agent tasks add-history <WPID> --note "<what you did>"`
- **Change WP status**: `spec-kitty agent tasks move-task <WPID> --to <status>`
- **View history and status**: `spec-kitty agent tasks status --mission <handle>`

Read status from the Mission's resolved status surface, never from status files
in a lane worktree, a coordination worktree or any other checkout. With Spec
Kitty, read it only through `spec-kitty agent tasks status`, never from a
checkout's `status.events.jsonl` or `status.json`.
