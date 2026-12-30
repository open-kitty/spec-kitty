---
description: Translate implementation concerns into work packages
---
# /spec-kitty.tasks - Generate Work Packages

<!-- spdd:reasons-block:start -->
<!-- spdd:reasons-block:end -->

## CRITICAL: THIS IS THE MOST IMPORTANT PLANNING WORK

**You are creating the blueprint for implementation**. The quality of work packages determines:
- How easily agents can implement the mission
- How parallelizable the work is
- How reviewable the code will be
- Whether the mission succeeds or fails

**QUALITY OVER SPEED**: This is NOT the time to save tokens or rush. Take your time to:
- Understand the full scope deeply
- Break work into clear, manageable pieces
- Write detailed, actionable guidance
- Think through risks and edge cases

**Token usage is EXPECTED and GOOD here**. A thorough task breakdown saves 10x the effort during implementation. Do not cut corners.

---

## WORKING DIRECTORY: Stay in the repository root checkout

**IMPORTANT**: Tasks starts in the repository root checkout (the same checkout as plan). Do not create a worktree or `cd` anywhere yourself.

It writes the task artifacts under the mission directory (`kitty-specs/<mission_slug>/tasks.md` and the flat `kitty-specs/<mission_slug>/tasks/WP*.md` files; an `NNN-` prefix in directory listings is display-only metadata), and finalization commits them to the Mission's planning branch (with Spec Kitty: the Mission topic branch when the Mission was created without `--topology`, else the target branch).

**Workspaces come later**: implementation workspaces are allocated after finalization, from the execution lanes finalization computes, and the analyze readiness gate runs before any WP is implemented. Never build a `.worktrees/` path yourself. With Spec Kitty, for example: `spec-kitty next --agent <agent> --mission <handle>` issues the analyze step first, then `spec-kitty agent action implement WP## --agent <name>` per WP; `finalize-tasks` settles the topology by Mission size when none was chosen at create (at most 2 WPs, or one computed execution lane, gives `single_branch` in the write checkout; larger Missions get `lanes_with_coord`, one lane branch per execution lane cut from the Mission topic branch), and lane worktrees are created by `spec-kitty agent action implement`.

**Name the mission explicitly in repos with more than one.** With Spec Kitty, pass `--mission <handle>` to every command that accepts it; the `<handle>` can be the `mission_id` (ULID), `mid8` (first 8 chars of the ULID), or `mission_slug`, and an ambiguous handle is refused with `MISSION_AMBIGUOUS_SELECTOR` - there is no silent fallback.

## User Input

```text
$ARGUMENTS
```

You **MUST** consider the user input before proceeding (if not empty).

## Context Resolution

Before proceeding, obtain the mission context from the executor and treat it as canonical: the mission slug and absolute mission directory, the current, target, planning-base and merge-target branches, whether the checkout is on the planning branch, and the available design documents. Do not rediscover it by probing git or the filesystem yourself. With Spec Kitty, for example:

```bash
spec-kitty agent context resolve --action tasks --mission <mission-slug> --json
```

and then the exact `check_prerequisites` command it returns (its JSON carries `mission_dir`, `artifact_files` / `artifact_dirs`, `available_docs`, the branch fields, `branch_matches_target` and `runtime_vars.now_utc_iso` for deterministic timestamp fields).

## Outline

1. **Setup**: Capture the mission context above. All paths must be absolute.

   If the checkout is not on the planning branch (with Spec Kitty: `branch_matches_target` is false), stop and tell the user the checkout is on the wrong planning branch instead of probing git manually.

   **CRITICAL**: **USE THE ABSOLUTE `mission_dir`** for ALL subsequent file operations. Example:
   ```
   mission_dir = "/path/to/project/kitty-specs/a-simple-hello-01KQ7X2M"
   tasks.md location: mission_dir + "/tasks.md"
   prompt location: mission_dir + "/tasks/WP01-slug.md"
   ```

   **DO NOT CREATE** paths like:
   - `tasks/WP01-slug.md` (missing mission_dir prefix)
   - `/tasks/WP01-slug.md` (wrong root)
   - `mission_dir/tasks/planned/WP01-slug.md` (WRONG - no subdirectories!)
   - `WP01-slug.md` (wrong directory)

2. **Load design documents** from `mission_dir` (only those present):
   - **Required**: plan.md (tech architecture, stack), spec.md (user stories & priorities)
   - **Optional**: data-model.md (entities), contracts/ (API schemas), research.md (decisions), quickstart.md (validation scenarios)
   - Scale your effort to the mission: simple UI tweaks deserve lighter coverage, multi-system releases require deeper decomposition.

3. **Derive fine-grained subtasks** (IDs `T001`, `T002`, ...):
   - Parse plan/spec to enumerate concrete implementation steps, the test or run-evidence subtask each spec requirement's Delivery label calls for (DIRECTIVE_034), plus any further tests the spec or user asks for, migrations, and operational work.
   - Capture prerequisites, dependencies, and parallelizability markers (`[P]` means safe to parallelize per file/concern).
   - Maintain the subtask list internally; it feeds the work-package roll-up and the prompts.

   ### Task Tracking Format

   Per-WP subtask rows in `tasks.md` are **reference rows**, not checkboxes. Subtask
   completion is **solely event-sourced** - the reduced event-log snapshot is the
   authority; there is **no `- [ ]` box to tick**. Emit each
   `Txxx` as a plain reference row under its work package:

   ```markdown
   T001 Description of task (WP01)
   T002 Another task (WP01)
   ```

   Completion is recorded in the status event log keyed by the `Txxx` id, never by
   editing a markdown row (with Spec Kitty, for example:
   `spec-kitty agent tasks mark-status T001 T002 --status done`, single or batch).
   Do **not** use pipe-table format for tracking rows in work-package sections.

   **Important distinction - Subtask Index vs. reference rows**:
   The top-level **Subtask Index** pipe-table (e.g. `| T001 | desc | WP | Parallel |`) is
   a **reference table** only - it is not a tracking surface. The `[P]` marker in its
   "Parallel" column indicates parallelism, not task status.

4. **Roll subtasks into work packages** (IDs `WP01`, `WP02`, ...):

   **IDEAL WORK PACKAGE SIZE** (most important guideline):
   - **Target: 3-7 subtasks per WP** (results in 200-500 line prompts)
   - **Maximum: 10 subtasks per WP** (results in ~700 line prompts)
   - **If more than 10 subtasks needed**: Create additional WPs, don't pack them in

   **WHY SIZE MATTERS**:
   - **Too large** (>10 subtasks, >700 lines): Agents get overwhelmed, skip details, make mistakes
   - **Too small** (<3 subtasks, <150 lines): Overhead of a separate WP (review cycle, status transitions) not worth it
   - **Just right** (3-7 subtasks, 200-500 lines): Agent can hold entire context, implements thoroughly

   **NUMBER OF WPs**: Let the work dictate the count
   - Simple mission (5-10 subtasks total): 2-3 WPs
   - Medium mission (20-40 subtasks): 5-8 WPs
   - Complex mission (50+ subtasks): 10-20 WPs <- **This is OK!**
   - **Better to have 20 focused WPs than 5 overwhelming WPs**

   **GROUPING PRINCIPLES**:
   - Each WP should be independently implementable
   - Root in a single user story or cohesive subsystem
   - Ensure every subtask appears in exactly one work package
   - Name with succinct goal (e.g., "User Story 1 - Real-time chat happy path")
   - Record metadata: priority, success criteria, risks, dependencies, included subtasks

5. **Write the authoritative WP list.** One file is authoritative for the work-package list and its dependencies: `mission_dir/wps.yaml` when it exists (the tasks-outline flow), otherwise `tasks.md`. Each WP's requirement refs are copied into its `requirement_refs` frontmatter; finalization validates that frontmatter copy, so the list and the frontmatter must agree. When `wps.yaml` exists, `tasks.md` is generated from it at finalization: edit `wps.yaml`, never hand-write `tasks.md`. Otherwise write `tasks.md` here, following the canonical tasks template structure (`tasks-template.md`, resolved through the step's template resolution - write the content directly, do not emit instructions to read a template file):
   - **Location**: `mission_dir/tasks.md` (use the absolute mission_dir path from step 1)
   - Populate the Work Package sections (setup, foundational, per-story, polish) with the `WPxx` entries
   - Under each work package include:
     - Summary (goal, priority, independent test)
     - Included subtasks (reference list of `Txxx` ids; completion is recorded in the event log)
     - Implementation sketch (high-level sequence)
     - Parallel opportunities, dependencies, and risks
   - Keep the reference-list style; implementers record progress in the event log, not by ticking boxes

6. **Generate prompt files (one per work package)**:
   - **Directory contract**: every work package file lives directly in a FLAT `mission_dir/tasks/` directory as `mission_dir/tasks/WPxx-slug.md`. Never create phase or status subdirectories (`tasks/planned/`, `tasks/doing/`, ...) and never write outside `mission_dir/tasks/`.
   - Use `artifact_dirs.tasks_dir` when the context provides it. `tasks/` already exists from mission creation; if it is missing, report the mismatch instead of improvising shell directory setup.
   - For each work package:
     - Derive a kebab-case slug from the title; filename: `WPxx-slug.md` (for example `mission_dir/tasks/WP01-create-html-page.md`, absolute)
     - Write the file in the structure of the canonical WP prompt template (`task-prompt-template.md`, resolved through the step's template resolution - write the content directly, do not emit instructions to read a template file). Use **every** frontmatter key and body section the template defines, in its order and with its key names, filled with this WP's values; do not restate a subset or rename keys. `## Do This First: Load Agent Profile` stays the first body section. Do not copy an existing mission's WP file as the model: older files have drifted from the template.
     - Reference the prompt filename from the authoritative WP list (`prompt_file` in `wps.yaml`, or the WP's section in `tasks.md`)
   - **TARGET PROMPT SIZE**: 200-500 lines per WP (results from 3-7 subtasks)
   - **MAXIMUM PROMPT SIZE**: 700 lines per WP (10 subtasks max)
   - **If prompts are >700 lines**: Split the WP - it's too large

   **OWNERSHIP METADATA (required for finalization)**:
   Each WP declares these frontmatter fields (the template carries them). If omitted, finalization infers them, often incorrectly, causing validation failures:
   - `execution_mode`: Either `"code_change"` (source code) or `"planning_artifact"` (deliverables confined to planning surfaces - every `owned_files` entry under `kitty-specs/` - or no implementation owed, see Ownership rules below)
   - `owned_files`: List of glob patterns for files this WP touches. Example: `["src/myapp/auth/**", "tests/myapp/test_auth.py"]`. A `code_change` WP must never list a `kitty-specs/` path here (see Ownership rules below).
   - `authoritative_surface`: Path prefix that must be a prefix of at least one owned_files entry. Example: `"src/myapp/auth/"`
   - `create_intent`: List of repo-root-relative literal paths this WP will create. Use this when an `owned_files` entry names a planned-new file that does not exist yet, so finalization treats the zero-match as an intentional planned-new-file instead of a validation failure. Example: `["tests/myapp/test_new_auth.py"]`. Keep a single `create_intent` key; if a stub `create_intent: []` already exists, replace it instead of adding a duplicate block.

   **Ownership rules**:
   - WPs that can run in parallel (no dependency path between them) must not share `owned_files`. WPs linked by a dependency path may share files, which places them in one execution lane; give coupled files to dependency-ordered WPs honestly rather than splitting them artificially. Mark a WP `scope: codebase-wide` only for broad overlap with WPs it has no dependency path to.
   - Use specific paths, not broad globs like `src/**`.
   - **kitty-specs ownership ban**: a `code_change` WP must NOT list any `kitty-specs/` path in `owned_files` (Spec Kitty's validation rejects it with `INVALID_WP_OWNED_FILES_KITTY_SPECS`). The exemption is a `planning_artifact` WP whose **every** `owned_files` entry is confined to `kitty-specs/` - a planning WP that also owns a `src/`/`tests/` (or any other non-planning) path is not exempt and is rejected the same way.
   - **Work packages that owe no implementation** (a decision, coordination or verification WP): declare it with an empty list, `owned_files: []`, together with `execution_mode: "planning_artifact"`, `authoritative_surface: ""` and `create_intent: []`. The WP then goes through review to `done` without a change of its own. Leaving `owned_files` out declares nothing, and an empty list on a `code_change` WP is refused at finalization. In `requirement_refs`, cite the constraint or decision it settles, never an FR that still has to be built. Never use it for a WP that will change files.
   - **Where per-WP design notes go**: design notes, plan-marker edits, and other `kitty-specs/` deliverables a work package must produce belong in their own confined `planning_artifact` WP (all `owned_files` under `kitty-specs/`) - never inside a code WP's `owned_files`. Split a mixed WP into a planning WP plus a code WP rather than mixing the two ownership kinds.
   - Agents working on a WP should prefer to stay within their `owned_files` list; a small, well-justified out-of-map edit is acceptable when recorded with a one-line rationale (the ownership rule above, no shared files between WPs that can run in parallel, is the real guard against parallel-WP collisions).

   **Roles before finalization**: assign each WP its `role` (and an `agent_profile` only when the operator pins one), `agent` and `model` now, while writing the files. Finalization commits the validated artifacts as final: nothing hand-edits the finalized task metadata (dependencies, owned files, requirement refs, lanes and branch fields) after the finalize commit; a later change to it is made and finalization run again. The implement/review hand-off of a WP's `role` and `agent_profile` is the one later frontmatter edit.

7. **Validate, then finalize**:
   After generating all WP prompt files, validate before anything is written or committed:
   - Dependencies, taken from the authoritative WP list (`wps.yaml` when present, otherwise `tasks.md`), are identical to each WP's frontmatter `dependencies` and form no cycle or reference to an unknown WP
   - Ownership follows the rules above
   - Every WP maps to a declared requirement and every functional requirement is covered

   With Spec Kitty, for example, run this preflight from the repo root (it previews the WP frontmatter updates without writing files):
   ```bash
   spec-kitty agent mission finalize-tasks --validate-only --mission <mission-slug> --json
   ```

   If it reports `"error": "Requirement mapping validation failed"`, do **not**
   finalize. Report `missing_requirement_refs_wps`, `unknown_requirement_refs`,
   `unmapped_functional_requirements`, and `rejected_requirement_refs` (each
   ref's reason), checked against `parsed_spec_ids`, then fix the mappings (see
   Requirement Reference Mapping below) or the WP `requirement_refs`.

   Only after validation passes, finalize. Finalization writes dependencies and
   branch metadata into every WP, validates and normalizes requirement refs,
   computes the execution lanes (so each WP's workspace and branch can be
   resolved), and commits the task artifacts to the Mission's planning branch.
   Without it, implementation cannot start. With Spec Kitty, for example:
   ```bash
   spec-kitty agent mission finalize-tasks --mission <mission-slug> --json
   ```

   **IMPORTANT - DO NOT COMMIT AGAIN AFTER FINALIZATION**:
   - Finalization commits the files itself (with Spec Kitty, the JSON reports `"commit_created"` and `"commit_hash"`)
   - If a commit was created, the files are ALREADY committed - do not run git commit again
   - Other dirty files shown by 'git status' (templates, config) are UNRELATED
   - Verify using the reported commit hash, not by running git add/commit again

8. **Report**: Provide a concise outcome summary:
   - Path to `tasks.md`
   - Work package count and per-package subtask tallies
   - **Average prompt size** (estimate lines per WP)
   - **Validation**: Flag if any WP has >10 subtasks or >700 estimated lines, or is missing the `## Do This First` section
   - Parallelization highlights
   - MVP scope recommendation, recorded in tasks.md's MVP Scope note (analyze reads it)
   - Prompt generation stats (files written, directory structure, any skipped items with rationale)
   - Finalization status (dependencies parsed, X WP files updated, committed to the planning branch)
   - Next required step: `/spec-kitty.analyze` - the readiness gate that must run before `/spec-kitty.implement`
   - **Implementation handoff offer** (see the Implementation Handoff section below)

Context for work-package planning: (refer to the User Input section above)

The combination of `tasks.md` and the bundled prompt files must enable a new engineer to pick up any work package and deliver it end-to-end without further specification spelunking.

## Dependency Detection

**Decide each WP's dependencies** from the spec, the plan and the breakdown:
- Explicit phrases: "Depends on WP##", "Dependencies: WP##"
- Phase grouping: Phase 2 WPs typically depend on Phase 1
- Default to empty if unclear

Record them in the authoritative WP list (`wps.yaml` `dependencies` when present, otherwise the WP's Dependencies in `tasks.md`) and in each WP prompt's frontmatter `dependencies` field, and keep the two identical. With Spec Kitty, for example: an explicit `wps.yaml` `dependencies` key wins and non-empty frontmatter that differs from it is refused; without `wps.yaml`, non-empty frontmatter is primary and `tasks.md` is only a fallback, so a mismatch goes unnoticed there:
```yaml
---
work_package_id: "WP02"
title: "Build API"
dependencies: ["WP01"]
subtasks: ["T001", "T002"]
---
```

Agents never choose a base branch for a WP: finalization computes the lanes from the declared dependencies, and every WP is started the same way whether or not it has dependencies (the template's Branch Strategy section carries the start command). Dependencies are a *claim gate*: a WP whose `dependencies` are not all `approved` or `done` refuses to be claimed, so record them accurately rather than hand-picking a base.

## Requirement Reference Mapping (MANDATORY)

After creating all WP sections and prompt files, every WP maps to at least one requirement ID declared in spec.md, and every functional requirement is mapped to a WP. Refs follow the requirement-ID grammar (FR, NFR, C or SC, digits, an optional lowercase letter suffix) and live in each WP's `requirement_refs` frontmatter - no sidecar files. Cite another mission's ID as `<mission-slug>#<ID>`; it never blocks and never counts as coverage.

With Spec Kitty, for example, register the mappings in one batch (or per WP with `--wp WP01 --refs FR-001,FR-002`):
```bash
spec-kitty agent tasks map-requirements --batch '{"WP01":["FR-001","FR-002"],"WP02":["FR-003","FR-004"]}' --mission <mission-slug> --json
```

The response includes a coverage summary; keep mapping until every requirement of a gated kind (for software-dev, every functional requirement) is mapped. Default mode is append-only: existing items stay exactly
as written and in order, and new refs are appended in canonical form (kind uppercase, suffix
lowercase). A refusal lists `parsed_spec_ids` and gives each rejected ref one reason
(`malformed`, `unknown_spec_id`, `foreign_qualified` or, on Core releases that act on declared kinds, `undeclared_kind`). Use `--replace` to
overwrite a WP's refs (e.g., to correct a bad mapping).

## Issue-Matrix Approval Heads-Up (non-gating)

If a WP prompt cites a GitHub issue number (`#NNNN`), a bare/unmarked reference will
later require an issue-matrix row before that work package can be approved. A
context-only citation (e.g. `Follow-up:`, `see #`, `parent`, `epic`) or a PR/commit
reference (`PR #NNNN`, a `/pull/NNNN` URL) is non-gating and needs no row; if an issue
genuinely owes the mission no work, it can later be recorded with the `not-applicable`
verdict. This is informational only - it does not gate `/spec-kitty.tasks`.

## Task Generation Rules

**Plan the test work DIRECTIVE_034 already owes.** DIRECTIVE_034 decides when a change owes a test: behaviour with a lasting regression risk ships with a test shown to detect its failure, and configuration or glue work without that risk takes run or gate evidence instead. When unsure, treat the change as risky. Configuration that sets security or permission policy is not glue: it gets a test or a policy check, never run evidence. Full rules: DIRECTIVE_034, from your Charter (with Spec Kitty: `spec-kitty charter context --include directive:DIRECTIVE_034`).

Take each requirement's Delivery label from spec.md: a `[build]` or `[ratchet]` row gets a test subtask in the WP that builds the behaviour, an `[evidenced-by-run]` row gets a subtask that records the named run or gate, and a `[folded]` row points to the row that covers it. If a label looks wrong, flag it in the plan and do not change it. Each WP is reviewed on its own, so it carries its own test or evidence. Add test work beyond that only when the mission spec or the user asks for it. Why: implement and review enforce DIRECTIVE_034, so a plan without this work gets its WPs rejected.

1. **Subtask derivation**:
   - Assign IDs `Txxx` sequentially in execution order.
   - Use `[P]` for parallel-safe items (different files/components).
   - Include migrations, data seeding, observability, and operational chores.
   - **Ideal subtask granularity**: One clear action (e.g., "Create user model", "Add login endpoint")
   - **Too granular**: "Add import statement", "Fix typo" (bundle these)
   - **Too coarse**: "Build entire API" (split into endpoints)

2. **Work package grouping**:
   - **Focus on SIZE first, count second**
   - Target 3-7 subtasks per WP (200-500 line prompts)
   - Maximum 10 subtasks per WP (700 line prompts)
   - Keep each work package laser-focused on a single goal
   - Avoid mixing unrelated concerns
   - **Let complexity dictate WP count**: 20+ WPs is fine for complex missions

3. **Prioritisation & dependencies**:
   - Sequence work packages: setup -> foundational -> story phases (priority order) -> polish.
   - Call out inter-package dependencies explicitly in both the authoritative WP list and the prompts.
   - Front-load infrastructure/foundation WPs (enable parallelization)

4. **Prompt composition**:
   - Mirror subtask order inside the prompt.
   - Provide actionable implementation and test guidance per subtask - short for trivial work, exhaustive for complex flows.
   - **Aim for 30-70 lines per subtask** in the prompt (includes purpose, steps, files, validation)
   - Surface risks, integration points, and acceptance gates clearly so reviewers know what to verify.
   - Include examples where helpful (API request/response shapes, config file structures, test cases)

5. **Quality checkpoints**:
   - After drafting WPs, review each prompt size estimate
   - If any WP >700 lines: **STOP and split it**
   - If most WPs <200 lines: Consider merging related ones
   - Aim for consistency: Most WPs should be similar size (within 200-line range)
   - **Think like an implementer**: Can I complete this WP in one focused session? If not, it's too big.
   - **Validate instructions by reading, not by building**: check the instructions you write by reading the code they touch and, where useful, running the existing tests. Do not prototype, simulate or dry-run the change itself (not in the repository, not in a scratch copy). That work happens in the implement step, and doing it here implements everything twice.

6. **Think like a reviewer**: Any vague requirement should be tightened until a reviewer can objectively mark it done or not done.

## Implementation Handoff

### Step 9: Implementation Handoff Offer

After reporting, ask the user directly whether to implement and review every WP until completion now: dispatch implementing and reviewing agents per WP, handle rejection cycles, and consolidate the Mission when every WP is approved. With Spec Kitty, for example, offer it as:

> **Should I use the `/spec-kitty-implement-review` skill to fully implement all WPs until completion?**
>
> **Required pre-implementation gate:** `/spec-kitty.analyze` must run before any WP implementation. It persists an `analysis-report.md` and reviews spec/plan/task consistency; implementation does not start until that report exists (with Spec Kitty, the implement gate refuses with `analysis_report_required`). This is not optional.

**Staleness rule:** the analysis report is current only while the spec, plan,
tasks and charter are unchanged. Editing any of the spec, plan, tasks or charter
after `/spec-kitty.analyze` makes the report stale, and `/spec-kitty.implement`
refuses again until you re-run `/spec-kitty.analyze`. Run analyze last, after the
planning artifacts have settled. Editing any other planning artifact the report judged (research, data-model, contracts, quickstart, decisions, occurrence_map.yaml, meta.json or a WP prompt) also invalidates its findings: re-run it.

- If the user says **yes**: first ensure `/spec-kitty.analyze` has been run for this mission (run it now if `analysis-report.md` is missing - implementation cannot claim a WP without it), then start implementation and review for the mission (with Spec Kitty, for example: the `spec-kitty-implement-review` skill with the mission slug). The user may also specify which agents to use for implementation and review (e.g., "yes, use sonnet for implementing and opus for reviewing").
- If the user says **no** or wants to do it manually: end here and let them run `/spec-kitty.implement` at their own pace - reminding them that `/spec-kitty.analyze` is a required prerequisite the implement gate enforces.
- If the user wants to review consistency findings first: run `/spec-kitty.analyze --mission <mission-slug>` (also the required gate) and wait for the user's decision on whether to address findings before invoking implementation.
- If the user asks for a subset (e.g., "just WP01 and WP02 for now"): limit implementation to that scope.

This handoff is the natural transition from planning to execution. Do NOT skip the question - always offer it explicitly so the user can choose their execution strategy.

## Common Mistakes to Avoid

### MISTAKE 1: Optimizing for WP Count

**Bad thinking**: "I'll create exactly 5-7 WPs to keep it manageable"
-> Results in: 20 subtasks per WP, 1200-line prompts, overwhelmed agents

**Good thinking**: "Each WP should be 3-7 subtasks (200-500 lines). If that means 15 WPs, that's fine."
-> Results in: Focused WPs, successful implementation, happy agents

### MISTAKE 2: Token Conservation During Planning

**Bad thinking**: "I'll save tokens by writing brief prompts with minimal guidance"
-> Results in: Agents confused during implementation, asking clarifying questions, doing work wrong, requiring rework

**Good thinking**: "I'll invest tokens now to write thorough prompts with examples and edge cases"
-> Results in: Agents implement correctly the first time, no rework needed, net token savings

### MISTAKE 3: Mixing Unrelated Concerns

**Bad example**: WP03: Misc Backend Work (12 subtasks)
- T010: Add user model
- T011: Configure logging
- T012: Set up email service
- T013: Add admin dashboard
- ... (8 more unrelated tasks)

**Good approach**: Split by concern
- WP03: User Management (T010-T013, 4 subtasks)
- WP04: Infrastructure Services (T014-T017, 4 subtasks)
- WP05: Admin Dashboard (T018-T021, 4 subtasks)

### MISTAKE 4: Insufficient Prompt Detail

**Bad prompt** (~20 lines per subtask):
```markdown
### Subtask T001: Add user authentication

**Purpose**: Implement login

**Steps**:
1. Create endpoint
2. Add validation
3. Test it
```

**Good prompt** (~60 lines per subtask):
```markdown
### Subtask T001: Implement User Login Endpoint

**Purpose**: Create POST /api/auth/login endpoint that validates credentials and returns JWT token.

**Steps**:
1. Create endpoint handler in `src/api/auth.py`:
   - Route: POST /api/auth/login
   - Request body: `{email: string, password: string}`
   - Response: `{token: string, user: UserProfile}` on success
   - Error codes: 400 (invalid input), 401 (bad credentials), 429 (rate limited)

2. Implement credential validation:
   - Hash password with bcrypt (matches registration hash)
   - Compare against stored hash from database
   - Use constant-time comparison to prevent timing attacks

3. Generate JWT token on success:
   - Include: user_id, email, issued_at, expires_at (24 hours)
   - Sign with SECRET_KEY from environment
   - Algorithm: HS256

4. Add rate limiting:
   - Max 5 attempts per IP per 15 minutes
   - Return 429 with Retry-After header

**Files**:
- `src/api/auth.py` (new file, ~80 lines)
- `tests/api/test_auth.py` (new file, ~120 lines)

**Validation**:
- [ ] Valid credentials return 200 with token
- [ ] Invalid credentials return 401
- [ ] Missing fields return 400
- [ ] Rate limit enforced (test with 6 requests)
- [ ] JWT token is valid and contains correct claims
- [ ] Token expires after 24 hours

**Edge Cases**:
- Account doesn't exist: Return 401 (same as wrong password - don't leak info)
- Empty password: Return 400
- SQL injection in email field: Prevented by parameterized queries
- Concurrent login attempts: Handle with database locking
```

## Remember

**This is the most important planning work you'll do.**

A well-crafted set of work packages with detailed prompts makes implementation smooth and parallelizable.

A rushed job with vague, oversized WPs causes:
- Agents getting stuck
- Implementation taking 2-3x longer
- Rework and review cycles
- Mission failure
