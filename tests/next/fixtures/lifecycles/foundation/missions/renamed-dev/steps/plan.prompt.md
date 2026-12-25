---
description: Create an implementation plan
---
# Plan - Create the Implementation Plan

**Version**: 0.11.0+

This step turns a committed, substantive `spec.md` into a committed `plan.md`
with a real Technical Context, plus the Phase 0 and Phase 1 design artifacts.
Spec Kitty runs it as `/spec-kitty.plan`. Commands named below show one way to
reach each outcome with Spec Kitty; they are examples, not the required
mechanism.

<!-- spdd:reasons-block:start -->
<!-- spdd:reasons-block:end -->

## Working Directory: the repository root checkout

Plan works in the repository root checkout and creates no worktree.

```bash
# Run from project root (same directory as specify):
# You should already be here if you just ran specify

# Creates:
# - kitty-specs/<mission_slug>/plan.md -> In repository root checkout
#   (the NNN- prefix in the directory listing is display-only metadata)
# - Commits to the Mission's planning branch (with Spec Kitty, the Mission topic
#   branch when the Mission was created without --topology, else the target branch)
# - NO worktrees created
```

**Do NOT cd anywhere**. Stay in the repository root checkout.

## Mission Handle Rule

Plan operates on an existing Mission, so every command that acts on it names
the Mission explicitly. With Spec Kitty, for example, pass
`--mission <handle>` when the CLI needs a mission selector:

- `<handle>` can be the mission's `mission_id` (ULID), `mid8` (first 8 chars of
  the ULID), or `mission_slug`.
- Prefer `mission_id` or `mid8` when the repo has multiple similarly named
  missions.
- The resolver disambiguates by `mission_id` and returns a structured
  `MISSION_AMBIGUOUS_SELECTOR` error on ambiguity - there is no silent fallback.

## User Input

```text
$ARGUMENTS
```

You **MUST** consider the user input before proceeding (if not empty).

## Commit Boundary (issue #846)

The plan phase advances only when **two** conditions hold:

1. **Entry condition.** `spec.md` is both **committed** (tracked and present at
   HEAD) and **substantive** (at least one populated `FR-###` row - not just
   template placeholders). Otherwise do not create or commit `plan.md`; go back
   to specify. With Spec Kitty, `setup-plan` returns `phase_complete=false`
   with a `blocked_reason` naming "committed AND substantive" in that case.

2. **Exit condition.** `plan.md` is committed only once its Technical Context
   section contains a real `Language/Version` value (and at least one peer
   field) - not the `[e.g., ...]` / `[NEEDS CLARIFICATION ...]` placeholders.

   With Spec Kitty, for example:
   - The FIRST `setup-plan` call after the entry condition holds scaffolds
     `plan.md` from the template. This is a **non-error** state: the CLI
     returns `result: "success"` with `scaffold_only: true` and
     `phase_complete: false` - it means "plan.md is ready for you to
     populate", not a failure. Do **not** treat this call as blocked; proceed
     to fill in the Technical Context.
   - Once `plan.md` has been edited but its Technical Context is still not
     substantive, the CLI returns `result: "blocked"` with
     `phase_complete: false` and a populated-but-insufficient
     `blocked_reason` naming the missing field(s) - populate the section and
     re-run.

Section presence is the only signal - adding arbitrary prose without the
required structural rows does **not** count as substantive (no byte-length
escape hatch).

To advance: populate the Technical Context with real values, then have the
plan committed. With Spec Kitty, re-run
`spec-kitty agent mission setup-plan --mission <mission-slug> --json`; the
substantive plan is auto-committed and `phase_complete` reports `true`.

## Issue-Matrix Approval Heads-Up (non-gating, #3469)

If `plan.md`/`research.md` cite a GitHub issue number (`#NNNN`), a bare/unmarked
reference will later require an issue-matrix row before its owning work package can be
approved. A context-only citation (e.g. `Follow-up:`, `see #`, `parent`, `epic`) or a
PR/commit reference (`PR #NNNN`, a `/pull/NNNN` URL) is non-gating and needs no row; if
an issue genuinely owes the mission no work, it can later be recorded with the
`not-applicable` verdict. This is informational only - it does not gate plan.

## Branch Strategy Confirmation (MANDATORY)

Before asking planning questions or generating artifacts, you must make the branch contract explicit.

- Never describe the landing branch vaguely. Always name the actual branch value.
- If the user says the mission should land somewhere else, stop and resolve that before writing `plan.md`.
- You must repeat the branch contract twice during this step:
  1. immediately after the plan setup resolves it (with Spec Kitty, after parsing `setup-plan --json`)
  2. again in the final report before suggesting the tasks step

## Governance Context (before interrogation)

Before planning interrogation, take in the governance that applies to this
step. It can come from three sources, and any of them may be absent: guidance
rendered into this step, direct consultation of your Charter, and native
guidance (skills and packs your harness loads itself). To consult your Charter
directly with Spec Kitty, for example:

```bash
spec-kitty charter context --action plan --json
```

With that command, a JSON `mode` of `bootstrap` means JSON `text` is first-run
governance context (follow the documents it references as needed), and
`compact` means a condensed context.

## Visual Communication (recommended)

Apply the visual doctrine for non-trivial architecture, data/control flow,
boundaries, migrations, or risky interactions. Load `spk-practice-show-me` and
use the smallest diagram
that materially reduces prose. Prefer Mermaid in Markdown; use PlantUML when
richer layout, mature C4 support, or its DSL earns the added rendering cost.
Apply C4 progressive zoom for architecture and stop at the first level that
answers the planning question. Text contracts and plan decisions remain
authoritative; do not generate speculative diagrams.

## Location Check (0.11.0+)

This step runs in the **repository root checkout**, not in a worktree.

- Take the branch context from the executor's deterministic plan setup, not
  from inspecting Mission metadata yourself, and do not probe branch state
  manually inside the prompt. With Spec Kitty, for example:
  - Run `spec-kitty agent mission setup-plan --mission <mission-slug> --json`
  - Use `current_branch`, `target_branch` / `base_branch`, and `planning_base_branch` / `merge_target_branch` (plus uppercase aliases) from that payload
  - Use `branch_matches_target` from that payload to detect branch mismatch
- Planning artifacts live in `kitty-specs/<mission_slug>/` (the `NNN-` prefix is display-only metadata)
- The plan is committed to the Mission's planning branch after generation. With Spec Kitty, without an explicit `--topology` at create, planning artifacts (spec, plan, tasks, `meta.json`) are committed to the Mission topic branch, not the target branch; consolidation lands them on the target.

**Path reference rule:** When you mention directories or files, provide either the absolute path or a path relative to the project root (for example, `kitty-specs/<mission>/tasks/`). Never refer to a folder by name alone.

## Agent Context Files (do not mutate)

This step does **not** update agent-specific context files.

- Do **not** search for or mutate `CLAUDE.md`, `AGENTS.md`, or similar
  agent-specific files as part of plan.
- Do **not** hunt for updater scripts or context-update commands (for
  example, an imaginary `spec-kitty agent context update`); none is part of
  this step.
- Planning outputs are the mission planning artifacts only:
  - `plan.md`
  - `research.md`
  - `data-model.md`
  - `contracts/`
  - `quickstart.md`
  - `occurrence_map.yaml` when bulk-edit planning applies

## Decision Moment Protocol

Every clarifying question during plan elaboration is recorded as a Decision
Moment: opened before you ask it, and closed (resolved, deferred, or
cancelled) once the user answers, so each answer and each postponed decision is
traceable. With Spec Kitty, for example:

1. Mint a `decision_id` before asking:
   ```
   spec-kitty agent decision open \
     --mission <mission-slug> \
     --flow plan \
     --slot-key plan.<section>.<question-slug> \
     --input-key <snake_case_key> \
     --question "<question text>" \
     [--options '["option1","option2","Other"]']
   ```
   Capture the returned `decision_id` from the JSON output.

2. Ask the question to the user in chat.

3. After the user answers, record **exactly one** of:
   - Resolved:
     `spec-kitty agent decision resolve <decision_id> --mission <slug> --final-answer "<answer>"`
   - Deferred:
     `spec-kitty agent decision defer <decision_id> --mission <slug> --rationale "<reason>"`
   - Canceled:
     `spec-kitty agent decision cancel <decision_id> --mission <slug> --rationale "<reason>"`

4. When deferring, write the inline marker into `plan.md`:
   ```
   [NEEDS CLARIFICATION: <brief description>] <!-- decision_id: <decision_id> -->
   ```

5. Before finishing this step, check that every deferred decision has its
   marker and every marker has its decision:
   `spec-kitty agent decision verify --mission <slug>`
   Resolve all findings (`DEFERRED_WITHOUT_MARKER`, `MARKER_WITHOUT_DECISION`,
   `STALE_MARKER`) before proceeding.

**Notes on the Spec Kitty form:**
- `--slot-key` format: `plan.<section>.<question-slug>` (e.g.,
  `plan.architecture.db-choice`).
- `--input-key` is the snake_case programmatic key (e.g., `db_choice`).
- The `decision_id` on the wire is a plain ULID (26 chars). The `DM-` prefix
  appears only in artifact filenames, not in CLI arguments.
- The verifier cross-checks `[NEEDS CLARIFICATION: ...] <!-- decision_id: <id> -->`
  sentinels in `plan.md` against the decisions index and exits non-zero on drift.
- Widening is represented by the CLI/SaaS widen flow; if that flow returns
  canonical thread metadata, it must be recorded as `DecisionPointWidened`.
- Local-only; no SaaS calls needed.

## Planning Interrogation (mandatory)

Before setting up the plan or generating artifacts you must interrogate the specification and stakeholders.

- **Scope proportionality (CRITICAL)**: FIRST, assess the request's complexity from the spec:
  - **Trivial/Test Features** (hello world, simple static pages, basic demos): Ask 1-2 questions maximum about tech stack preference, then proceed with sensible defaults
  - **Simple Features** (small components, minor API additions): Ask 2-3 questions about tech choices and constraints
  - **Complex Features** (new subsystems, multi-component features): Ask 3-5 questions covering architecture, NFRs, integrations
  - **Platform/Critical Features** (core infrastructure, security, payments): Full interrogation with 5+ questions

- **Scenario-to-design handoff**: For non-trivial features, anchor planning
  questions in the concrete user flows from the spec rather than generic
  architecture preferences.

- **Domain rule follow-through**: When the spec implies approvals, lifecycle
  states, irreversible operations, or business-critical validations, ask 1-2
  targeted questions about invariants, transitions, atomicity, and externally
  visible events or integrations. Skip this for trivial features.

- **User signals to reduce questioning**: If the user says "use defaults", "just make it simple", "skip to implementation", "vanilla HTML/CSS/JS" - recognize these as signals to minimize planning questions and use standard approaches.

- **First response rule**:
  - For TRIVIAL features: Ask ONE tech stack question, then if answer is simple (e.g., "vanilla HTML"), proceed directly to plan generation
  - For other features: Ask a single architecture question tied to the riskiest scenario, rule, or lifecycle constraint and end with `WAITING_FOR_PLANNING_INPUT`

- If the user has not provided plan context, keep interrogating with one question at a time.

- **Conversational cadence**: After each reply, assess if you have SUFFICIENT context for this mission's scope. For trivial features, knowing the basic stack is enough. Only continue if critical unknowns remain.

Planning requirements (scale to complexity):

1. Maintain a **Planning Questions** table internally covering questions appropriate to the mission's complexity (1-2 for trivial, up to 5+ for platform-level). Track columns `#`, `Question`, `Why it matters`, and `Current insight`. Do **not** render this table to the user.
2. For trivial features, standard practices are acceptable (vanilla HTML, simple file structure, no build tools). Only probe if the user's request suggests otherwise.
3. When you have sufficient context for the scope, summarize into an **Engineering Alignment** note and confirm. Include invariant, state-transition, or event assumptions when they materially affect the design.
4. If user explicitly asks to skip questions or use defaults, acknowledge and proceed with best practices for that kind of work.

## Validate by Reading, Not by Building

Validate what you write by reading the code it touches and, where useful,
running the existing tests. Do not prototype, simulate or dry-run the change
itself (not in the repository, not in a scratch copy). That work happens in
the implement step, and doing it here implements everything twice. This holds
for research and design work in Phase 0 and Phase 1 too, including any research
agents you dispatch.

## Bulk-Edit Check (if applicable)

If this mission is marked as a bulk edit (with Spec Kitty, `change_mode:
bulk_edit` in `meta.json`) - or if the spec describes renaming the same string
(identifier, path, key, label, term) across many files - load the
`spk-practice-bulk-edit` skill and follow it. You will produce
`kitty-specs/<mission>/occurrence_map.yaml` alongside the other planning
artifacts. Every one of the 8 standard categories (code_symbols, import_paths,
filesystem_paths, serialized_keys, cli_commands, user_facing_strings,
tests_fixtures, logs_telemetry) must have an explicit action. Implementation
depends on that artifact (with Spec Kitty, the implement action refuses to
start the first WP without it).

If the mission is not a bulk edit, skip this step.

## Supply-Chain Security & Adversarial Evidence (Planning)

Apply this section whenever the plan adds, upgrades, or removes a dependency, in any ecosystem (npm/yarn/pnpm, pip/uv, Maven/Gradle, etc.).

- **Security checks**: Reference `DIRECTIVE_051` and the `supply-chain-install-safety` tactic. Planning output (Technical Context and/or `research.md`) must surface a result for every control the directive names for any dependency decision - this mirrors the `supply-chain-security-check` substep of the `plan` step. Use the matching ecosystem toolguide for the exact commands.
- **Evidence**: an unexamined default is a gap in the plan, not a pass. Silence is not compliance.
- **Adversarial evidence (plan/research)**: When a security-impacting dependency decision is made, run (or explicitly document deferral of) an adversarial-squad challenge pass before claiming plan readiness, per the `adversarial-squad-deployment` procedure. Record each contested finding's disposition in `research.md` per that procedure's findings-disposition contract (load it from your Charter; with Spec Kitty: `spec-kitty charter context --include procedure:adversarial-squad-deployment`). No contested finding may be silently dropped.

## Outline

1. **Check planning discovery status**:
   - If any planning questions remain unanswered or the user has not confirmed the **Engineering Alignment** summary, stay in the one-question cadence, capture the user's response, update your internal table, and end with `WAITING_FOR_PLANNING_INPUT`. Do **not** surface the table. Do **not** set up the plan yet.
   - Once every planning question has a concrete answer and the alignment summary is confirmed by the user, continue.

2. **Resolve the Mission deterministically** (CRITICAL - prevents wrong mission selection):
   - Prefer an explicit mission handle from user direction or from the current directory path (`kitty-specs/<mission-slug>/...`)
   - Resolve the handle through the executor, never by guessing from the directory listing. With Spec Kitty, for example: the resolver requires `--mission` - always pass an explicit handle (running `setup-plan` without `--mission` returns `PLAN_CONTEXT_UNRESOLVED` even when exactly one mission is present); resolve the handle first with `spec-kitty agent context resolve --action plan --mission <handle> --json`, then pass the resolved slug to `setup-plan`
   - If resolution reports an ambiguity (with Spec Kitty, an error with `available_missions`), stop and pick one explicit mission before continuing

3. **Setup**: Have the plan scaffolded for the resolved Mission and read back the
   resolved paths and branch contract. With Spec Kitty, for example, run
   `spec-kitty agent mission setup-plan --mission <mission-slug> --json` from
   the repository root and parse JSON for:
   - `result`: "success" or error message
   - `scaffold_only`: `true` only on the first happy-path scaffold write (plan.md freshly copied from the template, untouched). This is `result: "success"` and NOT an error - populate the Technical Context and re-run `setup-plan` to commit. `phase_complete` stays `false` until then.
   - `mission_slug`: Resolved mission slug
   - `spec_file`: Absolute path to resolved spec.md
   - `plan_file`: Absolute path to the created plan.md
   - `mission_dir`: Absolute path to the mission directory (`feature_dir` is a legacy alias key)
   - `current_branch`: branch checked out when planning started
   - `target_branch` / `base_branch` (deterministic branch contract for downstream commands)
   - `planning_base_branch` / `merge_target_branch`: explicit aliases for planning and merge intent
   - `branch_strategy_summary`: canonical sentence describing the branch strategy

   Before proceeding, explicitly state to the user:
   - Current branch at plan start
   - Intended planning/base branch
   - Final merge target for completed changes
   - Whether the current branch matches that intended target (with Spec Kitty, `branch_matches_target`)

   **Example**:
   ```bash
   # Resolve the active mission handle, then pass it to setup-plan.
   # The --mission flag accepts mission_id (ULID), mid8 (first 8 chars), or mission_slug.
   # The resolver disambiguates by mission_id; ambiguous handles become structured errors.
   # --action is required for context resolve; use the action matching this step.
   spec-kitty agent context resolve --action plan --mission <handle> --json
   spec-kitty agent mission setup-plan --mission <handle> --json
   ```

   **Error handling**: If setup cannot tell which Mission you mean (with Spec Kitty: "Cannot detect mission", "Multiple missions found", or `MISSION_AMBIGUOUS_SELECTOR`), pass an unambiguous handle - the `mission_id` or its 8-char prefix `mid8` always disambiguates.

4. **Load context**: Read the spec (with Spec Kitty, `spec_file` from the setup-plan output), the governance that applies to this step (see "Governance Context" above), and the scaffolded plan template.

5. **Execute plan workflow**: Follow the structure in the plan template, using the validated planning answers as ground truth:
   - Update Technical Context with explicit statements from the user or discovery research; mark `[NEEDS CLARIFICATION: ...] <!-- decision_id: <id> -->` only when the user deliberately postpones a decision (defer the Decision Moment before writing each such marker)
   - Fill the Charter Check section from the governance that applies to this step and challenge any conflicts directly with the user. How a conflict is weighed comes from that governance, not from this prompt. If no governance applies, mark the section as skipped and say so.
   - Evaluate gates: stop on an unjustified violation or an unanswered question; do not proceed past it
   - Phase 0: Generate research.md - extend it if the discovery step already created one; do not replace existing content (commission research to resolve every outstanding clarification, prioritizing unresolved domain rules, lifecycle questions, and event/integration behavior before generic tech comparisons)
   - Phase 1: Generate data-model.md, contracts/, quickstart.md based on confirmed intent; when applicable, capture entities/value objects, invariants, state transitions, and externally visible events in the design artifacts
   - Re-evaluate Charter Check post-design, asking the user to resolve new gaps before proceeding

6. **STOP and report**: This step ends after Phase 1 planning. Report branch, plan path, and generated artifacts (including the Implementation Concern Map if present).

   **CRITICAL: DO NOT proceed to task generation!** The user must explicitly start the tasks step (with Spec Kitty, `/spec-kitty.tasks`) to translate implementation concerns from `plan.md` into executable work packages. Your job is COMPLETE after reporting the planning artifacts.

## Phases

### Phase 0: Outline & Research

1. **Extract unknowns from Technical Context** above:
   - For each NEEDS CLARIFICATION -> research task
   - For each unresolved rule, invariant, lifecycle edge, or event/integration ambiguity -> domain research task
   - For each dependency -> best practices task
   - For each integration -> patterns task

2. **Generate and dispatch research agents** (they read code and documentation and may run existing tests; they do not prototype the change):
   ```
   For each unknown in Technical Context:
     Task: "Research {unknown} for {mission context}"
   For each unresolved domain rule:
     Task: "Clarify invariant, state transition, or event behavior for {mission context}"
   For each technology choice:
     Task: "Find best practices for {tech} in {domain}"
   ```

3. **Consolidate findings** in `research.md`: extend the file if discovery already created it; do not replace existing content. Use format:
   - Decision: [what was chosen]
   - Rationale: [why chosen]
   - Alternatives considered: [what else evaluated]

**Output**: research.md with all NEEDS CLARIFICATION resolved

### Phase 1: Design & Contracts

**Prerequisites:** `research.md` complete

1. **Extract entities from mission spec** -> `data-model.md`:
   - Entity name, fields, relationships
   - Validation rules from requirements
   - Invariants or atomicity boundaries if applicable
   - State transitions if applicable

2. **Generate API contracts** from functional requirements:
   - For each user action -> endpoint
   - For each externally visible event, webhook, or integration callback -> contract or payload shape when applicable
   - Use standard REST/GraphQL patterns
   - Output OpenAPI/GraphQL schema to `/contracts/`
   - If the Mission defines no interfaces (test remediation, refactor), do not
     create an empty `contracts/`. Instead record that the Mission has no
     contracts, with a reason, in the Mission metadata, so acceptance waives the
     `contracts/` requirement. With Spec Kitty, add `"contracts": "none"` and a
     non-empty `"contracts_rationale"` to the Mission's `meta.json`, and strict
     `spec-kitty accept` waives it.

**Output**: data-model.md, /contracts/*, quickstart.md

## Key rules

- Use absolute paths
- Stop on a failed gate or an unresolved clarification; do not proceed past it
- History is rewritten at close-out, so a commit SHA written now will not resolve later: cite changes and code as the writing pack's `research-citation-discipline` styleguide (when installed) says.

---

## MANDATORY STOP POINT

**This step is COMPLETE after generating planning artifacts.**

After reporting:
- `plan.md` path
- `research.md` path (if generated)
- `data-model.md` path (if generated)
- `contracts/` contents (if generated)

**YOU MUST STOP HERE.**

Do NOT:
- Generate `tasks.md`
- Create work package (WP) files
- Create `tasks/` subdirectories
- Proceed to implementation

The tasks step translates implementation concerns from `plan.md` into executable work packages. The user will start it when they are ready.

**Next suggested step**: tasks (with Spec Kitty, `/spec-kitty.tasks`; the user must invoke it explicitly)
