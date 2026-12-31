---
description: Materialize work package files
---
# /spec-kitty.tasks-packages - Generate Work Package Files

## Purpose

Generate individual `tasks/WP*.md` prompt files from the manifest in `wps.yaml`.
This step reads `wps.yaml` (written in tasks-outline), updates it with per-WP
details, then generates the WP prompt files.

This step assumes `wps.yaml` already exists with complete WP definitions.

---

## WORKING DIRECTORY: Stay in the repository root checkout

**IMPORTANT**: This step works in the repository root checkout. It creates no worktrees.

**Name the mission explicitly in repos with more than one.** With Spec Kitty, pass `--mission <handle>` to every command that accepts it; the `<handle>` can be the `mission_id` (ULID), `mid8` (first 8 chars of the ULID), or `mission_slug`, and an ambiguous handle is refused with `MISSION_AMBIGUOUS_SELECTOR` - there is no silent fallback.

## User Input

```text
$ARGUMENTS
```

## Steps

### 1. Setup

Obtain the mission context from the executor and capture the absolute
`mission_dir`. With Spec Kitty, for example:

```bash
spec-kitty agent context resolve --action tasks_packages --mission <mission-slug> --json
```

then the `check_prerequisites` command it returns. All paths must be absolute.

Also resolve the canonical WP prompt template, `task-prompt-template.md`, through
the step's template resolution. Every WP file follows it; the sub-agents below
receive its text.

### 2. Load `wps.yaml`

Read `mission_dir/wps.yaml`. This is the manifest written in the previous step.
Each entry defines a WP with its `id`, `title`, `dependencies`, and partial metadata.

Parse all work package entries. The YAML structure is:

```yaml
work_packages:
  - id: WP01
    title: "..."
    dependencies: [...]   # may be present (authoritative) or absent
    owned_files: [...]    # may be absent - fill in this step
    requirement_refs: [...] # may be absent - fill in this step
    subtasks: [...]
    prompt_file: null     # fill in this step
```

### 3. Generate Prompt Files in Parallel

Parse all WP definitions from `wps.yaml`. Each WP prompt file is independent -
dispatch one sub-agent per WP in a **single message** so they run concurrently
rather than generating all WP content in one serial response.

**Directory contract**: every WP file lives directly in a FLAT `mission_dir/tasks/`
directory as `mission_dir/tasks/WPxx-slug.md`. Never create phase or status
subdirectories (`tasks/planned/`, `tasks/doing/`, ...).

**Batching for large missions**: If there are more than 6 WPs, dispatch in groups
of 4. Send all agents in a group in one message, wait for all to complete, then
start the next group.

**Sub-agent prompt** (send one per WP, all dispatched simultaneously in one message).
Fill every `{...}` placeholder before sending: `{slug}` is the kebab-case form of
the title, and `{wp_prompt_template}` is the resolved template's full text inside a
fenced ```markdown block, so its `---` frontmatter lines do not collide with the
`---` lines that bound this prompt. Double-brace `{{...}}` fields belong to the
template and are left for the sub-agent:

---

You are writing a single Work Package prompt file for the Mission's planning
pipeline. Write exactly one file and return the filename, the final line count,
and the `owned_files`, `requirement_refs` and `subtasks` you wrote into its
frontmatter.

**Mission directory**: `{mission_dir}` (absolute path)
**Write to**: `{mission_dir}/tasks/{wp_id}-{slug}.md`

**Work Package** (from wps.yaml):
- id: `{wp_id}`
- title: `{title}`
- dependencies: `{dependencies}`
- owned_files: `{owned_files}`
- execution_mode: derive from `owned_files` (`planning_artifact` only when every entry is confined to `kitty-specs/` or the list is authored as `[]`, otherwise `code_change`; see Ownership rules below)
- requirement_refs: `{requirement_refs}`
- subtasks: `{subtasks}`

**Read for context** (all from `mission_dir`):
- `plan.md` (required - tech architecture, stack)
- `spec.md` (required - user stories, acceptance criteria)
- `data-model.md`, `research.md`, `contracts/` (read if present)

**WP prompt template** (the resolved `task-prompt-template.md`):

{wp_prompt_template}

**Write the WP prompt file in the structure of that template**: every frontmatter
key and every body section it defines, in its order and with its key names,
filled with this WP's values. Do not drop, rename or reorder keys or sections,
and do not model the file on an existing mission's WP files (they have drifted).
In particular:
- `## Do This First: Load Agent Profile` is the first body section, after the H1 title and before anything else.
- Fill `{{TIMESTAMP}}` with the current UTC time; leave the Branch Strategy fields (`{{branch_strategy}}`, `{{planning_base_branch}}`, `{{merge_target_branch}}`) for finalization to fill.
- Fill the frontmatter from the Work Package values above; `authoritative_surface` is the longest common path prefix of `owned_files`, and `""` when that is `[]`; `create_intent` lists the `owned_files` literals this WP creates.
- Leave `role`, `agent_profile`, `agent` and `model` empty; Step 4a fills them before finalization.
- Do NOT add `plan_concern_refs` to the frontmatter: it lives in `wps.yaml` only, and WP frontmatter rejects unknown keys (with Spec Kitty, validation fails).
- One subtask section per subtask, about 60 lines each, with the template's subtask fields.
- Completion evidence for a subtask is a record in the status event log, not a ticked checkbox.

**Validate your instructions by reading, not by building**: check them by reading
the code they touch and, where useful, running the existing tests. Do not
prototype, simulate or dry-run the change itself (not in the repository, not in
a scratch copy). That work happens in the implement step, and doing it here
implements everything twice.

Sizing: target 200-500 lines (3-7 subtasks), maximum 700 lines (10 subtasks).
If >700 lines would be needed: write the file anyway but add a `> NOTE: This WP
should be split` callout at the top.

---

**After all sub-agents confirm completion**, proceed to Step 4.

**Fallback - if your host does not support sub-agents**: Generate all WP files
sequentially and issue all Write tool calls in a single batched response.

Do NOT update `wps.yaml` during sub-agent dispatch - collect all confirmations,
then update it with the sub-agent results in Step 4.

### 4. Update `wps.yaml` With Per-WP Details

After all sub-agents have confirmed completion, update `wps.yaml` once with all
per-WP details the sub-agents returned (`owned_files`, `requirement_refs` and
`subtasks`, checked against each WP file's frontmatter) plus `prompt_file` for
every WP. Write the updated `wps.yaml` in a
single write.

**Critical rule**: Do NOT modify a `dependencies` field that is already present in
`wps.yaml` - even if it is empty (`[]`). It is authoritative. Only populate
`dependencies` for entries where the key is **absent** from `wps.yaml`.

Example of a fully-populated entry after this step:

```yaml
- id: WP02
  title: "Build API"
  dependencies:
    - WP01
  owned_files:
    - "src/api/**"
  requirement_refs:
    - FR-001
    - NFR-001
  plan_concern_refs:
    - IC-02
  subtasks:
    - T001
    - T002
  prompt_file: "tasks/WP02-build-api.md"
```

The `dependencies` in each WP prompt's frontmatter match `wps.yaml`, and
`requirement_refs` are copied from `wps.yaml` exactly as written, including
`SC-###`, letter-suffixed (`FR-###a`) and `<mission-slug>#<ID>` items.
Finalization never erases or rewrites them; a ref it cannot use is reported
with a reason (`malformed`, `unknown_spec_id` or `foreign_qualified`) instead.

Finalization computes execution lanes from dependencies and write ownership.
Agents never choose a base branch manually.

**Ownership rules**:
- `owned_files`: List of glob patterns for files this WP touches. WPs that can run in parallel (no dependency path between them) must not share files; WPs linked by a dependency path may, which places them in one execution lane. Use `scope: codebase-wide` only for broad overlap with WPs that have no dependency path to this one.
- `authoritative_surface`: Path prefix that must be a prefix of at least one `owned_files` entry.
- `execution_mode`: `"code_change"` for source code changes, `"planning_artifact"` only for work confined to planning surfaces, or for a WP that owes no implementation.
- **kitty-specs ownership ban**: a `code_change` WP must NOT list any `kitty-specs/` path in `owned_files` (Spec Kitty's validation rejects it with `INVALID_WP_OWNED_FILES_KITTY_SPECS`). The exemption is a `planning_artifact` WP whose **every** `owned_files` entry is confined to `kitty-specs/` - a planning WP that also owns a `src/`, `tests/`, or any other non-planning path is not exempt and is rejected the same way.
- **Work packages that owe no implementation** (a decision, coordination or verification WP): declare it with an empty list, `owned_files: []`, together with `execution_mode: "planning_artifact"`, `authoritative_surface: ""` and `create_intent: []`. The WP then goes through review to `done` without a change of its own. Leaving `owned_files` out declares nothing, and an empty list on a `code_change` WP is refused at finalization. In `requirement_refs`, cite the constraint or decision it settles, never an FR that still has to be built. Never use it for a WP that will change files.
- **Where per-WP design notes go**: design notes, plan-marker edits, and other `kitty-specs/` deliverables belong in their own separate confined `planning_artifact` WP, with every `owned_files` entry under `kitty-specs/`. Split a mixed WP into a planning WP plus a code WP rather than mixing the two ownership kinds.
- Agents working on a WP should prefer to stay within their `owned_files` list; a small, well-justified out-of-map edit is acceptable when recorded with a one-line rationale (the ownership rule above, no shared files between WPs that can run in parallel, is the real guard against parallel-WP collisions).

### 4a. Assign Roles

After all WP files are written and `wps.yaml` is updated, and before finalization, assign each work package the role it asks for. A work package names a role, never a profile: the active preset, or profile selection by role and context, decides which profile fills it. Review the available profiles to confirm each role has one. With Spec Kitty, for example: `spec-kitty agent profile list --json`.

> A harness that cannot run the executor may read the profile files directly
> (with Spec Kitty, each installed pack's `agent_profiles/` directory and the
> project pack layer, for example `.kittify/charter-packs/agent_profiles/`).
> That view can diverge because organization/project overlays,
> `specializes_from` lineage, and `enhances`/`overrides` semantics are not applied;
> state that limitation when selecting a profile this way.

For each WP, choose the role from `task_type`, `authoritative_surface`, `owned_files`, and subtask content. Then update the WP prompt file's frontmatter **in place** with:
- `role`: the role the WP asks for (e.g., `"implementer"`, `"architect"`, `"curator"`)
- `agent_profile`: leave empty; set it only when the operator pins a specific profile for this WP
- `agent`: the CLI agent/tool identifier (e.g., `"claude"`, `"codex"`, `"copilot"`)
- `model`: the model identifier (optional, e.g., `"claude-sonnet-4-6"`)

Also update the corresponding entry in `wps.yaml` with these fields. This is the
last edit before finalization, which commits the validated files as final:
nothing hand-edits the finalized task metadata (dependencies, owned files, requirement refs, lanes and branch fields) after the finalize commit; a later change to it is made and finalization run again. The implement/review hand-off of a WP's `role` and `agent_profile` is the one later frontmatter edit.

### 5. Self-Check

After all sub-agents complete, verify each generated prompt:
- `## Do This First: Load Agent Profile` is the **first body section** (right after the H1 title)? PASS | FAIL if missing
- Subtask count: 3-7? PASS | 8-10? WARNING | 11+? FAIL; needs splitting
- Estimated lines: 200-500? PASS | 500-700? WARNING | 700+? FAIL; needs splitting
- `role` and `agent` set for every WP, and `agent_profile` empty unless the operator pinned one? PASS
- `owned_files` shared only by WPs linked by a dependency path (or with a `codebase-wide` WP)? PASS | Shared by WPs that can run in parallel? FAIL
- Can implement in one session? PASS | Multiple sessions needed? FAIL; needs splitting
- Every frontmatter key and body section of `task-prompt-template.md` present, in order? PASS | FAIL if any missing
- Instructions checked by reading code and running existing tests only, with nothing prototyped or dry-run? PASS

## Output

After completing this step:
- `mission_dir/tasks/WP*.md` prompt files exist for all work packages
- Each follows `task-prompt-template.md`, with its frontmatter filled and `role` and `agent` set
- `mission_dir/wps.yaml` is fully populated: all `owned_files`, `requirement_refs`, `subtasks`, and `prompt_file` fields are set

**Next step**: `tasks-finalize` (`/spec-kitty.tasks-finalize`) validates the artifacts and commits them. These tasks sub-steps are stages of the top-level `tasks` action, not separate steps that `spec-kitty next` issues.

## Prompt Quality Guidelines

**Good prompt** (~60 lines per subtask):
```markdown
### Subtask T001: Implement User Login Endpoint

**Purpose**: Create POST /api/auth/login endpoint that validates credentials and returns JWT token.

**Steps**:
1. Create endpoint handler in `src/api/auth.py`:
   - Route: POST /api/auth/login
   - Request body: `{email: string, password: string}`
   - Response: `{token: string, user: UserProfile}` on success
   - Error codes: 400, 401, 429

2. Implement credential validation:
   - Hash password with bcrypt
   - Use constant-time comparison

**Files**: `src/api/auth.py` (new, ~80 lines)
**Validation**: Valid credentials return 200 with token
```

**Bad prompt** (~20 lines per subtask):
```markdown
### T001: Add auth
Steps: Create endpoint. Add validation. Test it.
```

Context for work-package planning: (refer to the User Input section above)
