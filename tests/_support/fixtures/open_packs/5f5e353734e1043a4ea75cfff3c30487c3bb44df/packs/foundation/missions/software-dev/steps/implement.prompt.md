---
description: Execute a work package implementation
---
# /spec-kitty.implement - Execute Work Package Implementation

**Version**: 0.12.0+

<!-- spdd:reasons-block:start -->
<!-- spdd:reasons-block:end -->

## Purpose

Execute the implementation of a work package according to its prompt file.
Follow test-first practice where it earns lasting value (DIRECTIVE_034), respect
file ownership boundaries, and apply safety guardrails for bulk operations.

---

## Working Directory

**IMPORTANT**: Work in the checkout assigned to this work package: a lane worktree for lane
topologies, or, for a `single_branch` mission, the write checkout (the repository root checkout,
which must be on the mission's write branch and clean; only one WP may be in progress at a time).
A harness isolation worktree is yours for reading or scratch work, but WP deliverables are committed
in the assigned checkout. Read WP status from the mission's resolved status, never from a
checkout's status files. With Spec Kitty, for example: `spec-kitty agent action implement WPxx --agent <name>`
prints the assigned checkout, `spec-kitty agent tasks status --mission <handle>` reads the status,
and a `DESTROYED_LANE` or `LANE_WORK_TIP_UNKNOWN` report means you follow the `lane-recovery` tactic.

**One writer per checkout.** Concurrent implementers and reviewers each work in their own checkout
(a lane worktree, or a harness isolation worktree). On `single_branch` the repository root checkout has
one writer at a time. With Spec Kitty, for example: `implement` refuses a second claim there
(`WRITE_CHECKOUT_OCCUPIED`), while `agent action implement` and `agent action review` warn when another
actor is working in it.

Prefer to stay within
your `owned_files` boundaries. If a small, well-justified change to a file outside the map is
genuinely needed to deliver the WP (e.g. a one-line prerequisite or a stale assertion that
pins a now-deleted internal), make it and record a one-line rationale in the commit message -
that is better than a convoluted in-bounds workaround or a duplicated local re-implementation.
The finalize ownership-overlap gate remains the guard against *parallel* WPs colliding on the
same file.

**In repos with multiple missions, name this mission explicitly in every command that selects one.** With Spec Kitty, for example: pass `--mission <handle>` to every command that accepts `--mission`. The `<handle>` can be the mission's `mission_id` (ULID), `mid8` (first 8 chars of the ULID), or `mission_slug`. The resolver disambiguates by `mission_id` and returns a structured `MISSION_AMBIGUOUS_SELECTOR` error on ambiguity - there is no silent fallback.

## User Input

```text
$ARGUMENTS
```

You **MUST** consider the user input before proceeding (if not empty).

## Governance

Governance for this step can come from three complementary sources; use each
one that is available to you:

- **Guidance rendered into this step** by the executor that issued it.
- **Direct consultation of your Charter**, for a directive, tactic or section
  the step needs and was not given.
- **Native guidance** your harness loads itself (for example skills and packs).

What to look for, where your governance defines it (a project's Charter may
define none of these, or name them differently; do not assume a section exists):

- The project's terminology rules, which govern every identifier rename or new
  term you introduce.
- The project's code review checklist, which names the gates the reviewer will
  measure your diff against.
- The project's guard against terminology and structural drift.
- The directives and tactics of the agent profile loaded for the WP's `role`,
  cited by id (for example, `implementer-ivan` cites `DIRECTIVE_010` -
  Specification Fidelity Requirement, `DIRECTIVE_043` - Close Defect Classes by
  Construction, `DIRECTIVE_051` - Supply-Chain Install Safety).
- Authority paths the governance names (for example canonical-terminology or
  architectural-intent directories), each with when to consult it.

Where guidance arrives as a pointer instead of a body (an id plus a "when you
<verb>" trigger), fetch the body when the trigger applies. With Spec Kitty, for
example:

- `spec-kitty charter context --include directive:DIRECTIVE_NNN`
- `spec-kitty charter context --include tactic:<id>`
- `spec-kitty charter context --include section:<slug>`

## Execution Steps

> **Analysis-report gate (software-dev).** Implementation starts only after a
> current analysis report exists for the mission: one recorded after the latest
> change to the spec, plan, tasks or governance. If it is missing or stale, run
> the analyze step and record its report first. With Spec Kitty, for example:
> `spec-kitty agent action implement` refuses to claim a work package without
> one (`analysis_report_required`), and `spec-kitty next` issues the analyze
> step before implement for exactly this reason.

### 1. Setup

Resolve the mission directory and this WP's execution context, with absolute
paths, and confirm the mission's prerequisites hold. With Spec Kitty, for
example:

```bash
spec-kitty agent context resolve --action implement --mission <handle> --json
```

then execute the returned `check_prerequisites` command and capture
`mission_dir`.

The work package prompt and execution context the executor gives you are
authoritative (with Spec Kitty, the output of `spec-kitty agent action implement ...`).
If governance for the implement action was already rendered into this step, do
**not** load it again for the same action; targeted fetches of single artifacts
from your Charter stay allowed. Do not rummage through unrelated files looking
for a "newer" prompt unless the executor's output tells you to. The
**Governance** section above says where governance can come from.

### 2. Load Work Package Prompt

Read the WP prompt file from `mission_dir/tasks/WPxx-slug.md`.
Parse frontmatter for:
- `owned_files` -- prefer to modify files matching these globs; out-of-map edits are allowed when small and well-justified (record a one-line rationale)
- `authoritative_surface` -- primary directory for this WP
- `execution_mode` -- `code_change` or `planning_artifact`
- `subtasks` -- ordered list of subtask IDs
- `dependencies` -- WPs that must be done first
- `role` -- the role this WP asks for (e.g., `implementer`); the profile is selected from it
- `agent_profile` -- optional override; empty unless the operator pinned a profile for this WP
- `agent` -- CLI agent/tool identifier (e.g., `claude`, `codex`)
- `model` -- optional model override (e.g., `claude-sonnet-4-6`)

### 2a. Load Agent Profile

Before proceeding, load an agent profile and apply its guidance for the rest of this implementation session. With Spec Kitty, for example: the `/spk-charter-profile-load` skill, or, if your host cannot run skills, `spec-kitty agent profile show <profile-id>`, applying the profile it prints.

If the frontmatter sets `agent_profile`, load that profile. Otherwise:
Select the profile from the WP's `role`: use the profile the active preset activates for that role if there is one; otherwise list the available profiles (with Spec Kitty, `spec-kitty agent profile list`) and load a profile whose `role` is it (or, failing that, whose `alt-roles` include it), preferring one whose specialization context matches the WP's languages and `authoritative_surface`.

### 3. Verify Dependencies

Confirm all dependency WPs are `approved` or `done` in the mission's resolved
status before proceeding (with Spec Kitty, for example:
`spec-kitty agent tasks status --mission <handle>`). Do not read the event
log from your checkout.
If any are not approved or done, stop and report which dependencies are blocking.

### 4. Implement Subtasks

Work through each subtask in order:
1. Read the subtask guidance from the WP prompt
2. Write tests first when the subtask changes behavior with a lasting regression
   risk (DIRECTIVE_034 owns the list: product logic; scripts that gate or
   classify; invariants; security or permission policy). If the WP's
   requirement row is labelled `[evidenced-by-run]`, record the named run or
   gate in the WP's evidence: a run ID or URL; for a gate, its name plus the ID
   or URL of its run on this change. CI workflow runs go in
   `workflow-evidence.md`. If you judge a row labelled otherwise to be
   configuration or glue work, raise it with the orchestrator; do not relabel
   it and do not skip the test
3. Implement the code to pass the tests, or to produce the recorded evidence
4. Verify tests pass, or that the evidence is recorded, before moving to the
   next subtask

In tests, substitute only allow-listed seams; run code the system under test
owns for real (DIRECTIVE_054).

### 4a. Supply-Chain Security Check (dependency changes)

If this WP adds, upgrades, or removes a dependency (any ecosystem - npm/yarn/pnpm, pip/uv, Maven/Gradle, etc.), run the `supply-chain-install-safety` tactic's checklist before the quality gate, per `DIRECTIVE_051` - this mirrors the `supply-chain-security-check` substep of the `implement` step. Use the matching ecosystem toolguide, when its language pack is installed (for example `javascript::toolguide:javascript-supply-chain`, `python::toolguide:python-supply-chain` or `java::toolguide:java-supply-chain`) for the exact commands and file names.

- **Risk disclosure**: record what was checked and the resulting decision for every control DIRECTIVE_051 names in the WP implementation notes or commit message, so a reviewer does not have to re-derive the analysis.

Skipping the checklist for a dependency change is a gap the reviewer will flag, not a neutral outcome.

### 4b. Contract Closed-Set Values

If an in-scope contract (the mission's `contracts/`, `spec.md`, `plan.md` or
the WP prompt) pins a closed set of string values - event or payload
discriminators, enum members, status or reason codes, diagnostic codes,
branch or lane names - load it before writing the code that accepts or emits
those values. Add at least one test that compares the implementation's exact
values with the contract, or with a single source-of-truth constant that is
itself checked against the contract. A near-miss such as `CLOSED` where the
contract says `ACCOUNT_CLOSED` passes ordinary behaviour tests; only an
exact-value comparison catches it. Such a test compares two sources, so it is
not a change detector (DIRECTIVE_034).

### 5. Self-Check

After all subtasks are complete:
- All tests pass
- Any files modified outside `owned_files` are small, justified, and have a one-line rationale in the commit message
- Code follows project conventions (run linter if configured)
- Every closed-set value an in-scope contract pins is accepted and emitted
  verbatim, and a test compares it with the contract (step 4b)
- **Adjacent prose still true (DIRECTIVE_037)**: for each symbol whose
  behaviour this WP changed, reread its docstring and comments, the documented
  contracts its callers rely on, and the nearby documentation that describes
  it. Correct any the change made untrue, in this WP. Check for four shapes:
  a pinned version that has since moved; an exclusion or invariant the change
  abolished; a guarantee the code does not make; a stated contract its callers
  do not honour. Name what you swept in your handoff note.
- **Diff-scoped lint/format sweep (MANDATORY before moving to `for_review`)** -
  catches lint regressions before they reach the cycle-1 reviewer. Run the
  project's own lint and format commands over the changed files only, using the
  project's own tool configuration and execution environment, so the
  implementer does not drown in pre-existing warnings owned by other work
  packages.
  ```bash
  CHANGED=$(git diff --name-only --diff-filter=AMR HEAD || true)
  if [ -n "$CHANGED" ]; then
    # Run the project's configured lint and format checks over $CHANGED.
    echo "$CHANGED"
  fi
  ```
  - The project's own lint and format commands MUST pass. If they do not, fix
    (or auto-fix) introduced findings and re-run the check.
  - Paste the final commands, their exit codes, and any findings into your
    handoff note (e.g. `"diff-scoped lint: 0 issues"`).
  - On cycle-N re-implementation, diff against the WP's planning base - the
    mission's target branch - instead of `HEAD`, so earlier
    cycle changes are included:
    `git diff --name-only "$(git merge-base HEAD "$TARGET_BRANCH")"`, where
    `$TARGET_BRANCH` is the mission's target branch (with Spec Kitty, the
    `target_branch`/`merge_target_branch` of the setup JSON).

---

## Bulk Edit Occurrence Classification

If this mission is a bulk edit (with Spec Kitty, `"change_mode": "bulk_edit"`
in the mission's `meta.json`), an occurrence classification artifact is
required before implementation can begin.

**What to check**:
1. Confirm whether the mission is a bulk edit (with Spec Kitty, read `meta.json` in the mission directory)
2. If it is, verify `occurrence_map.yaml` exists in the mission directory
3. The occurrence map names the `target` (term, replacement, operation) and gives
   each category an action: `rename`, `manual_review`, `do_not_change` or
   `rename_if_user_visible`

**During implementation**:
- Consult the occurrence map before modifying any file
- Respect category actions: do NOT modify occurrences in categories marked `do_not_change`
- For `manual_review` categories, document your decision in the WP review notes
- For `rename_if_user_visible`, only change user-facing text (docs, UI, error messages)
- Check the `exceptions` section for files/patterns with overriding rules

**If the map is missing or incomplete**:
Create `occurrence_map.yaml` with `target`, `categories` and optionally
`exceptions` before implementing. `categories` must classify all eight standard categories:
`code_symbols`, `import_paths`, `filesystem_paths`, `serialized_keys`,
`cli_commands`, `user_facing_strings`, `tests_fixtures` and `logs_telemetry`.
The `occurrence-classification-workflow` tactic and the `spk-practice-bulk-edit`
skill walk through it. With Spec Kitty, for example: the implement command
refuses to start while the map is missing or incomplete; re-run it once the map
is in place.

**If an inference warning fires**:
The executor may warn that spec content looks like a bulk edit even though the
mission is not marked as one. Either mark the mission as a bulk edit, or
acknowledge that it is not. With Spec Kitty, for example: set
`change_mode: "bulk_edit"` in `meta.json`, or re-run with `--acknowledge-not-bulk-edit`.

---

## Bulk Edit Safety

**WHEN THIS APPLIES**: Any work package that performs bulk renaming, terminology
cutover, or mass find-and-replace across multiple files. If your WP does NOT
involve bulk text replacement, skip this section.

### Pre-Edit: Occurrence Classification

Before performing bulk renames or term replacements:

1. **Search** the codebase for ALL occurrences of the target term, for example:
   ```bash
   grep -rn "target_term" src/ tests/ docs/ --include="*.py" --include="*.md" --include="*.yaml" --include="*.json"
   ```

2. **Classify** each occurrence by the category it falls in, using the
   categories and actions in `occurrence_map.yaml`. When the mission has no
   map yet, write one with the `occurrence-classification-workflow` tactic
   (load it from your Charter; with Spec Kitty, for example: `spec-kitty charter context --include tactic:occurrence-classification-workflow`)
   or the `spk-practice-bulk-edit` skill. Put per-file overrides in the map's
   `exceptions` list, each with a `path`, an `action` and a `reason`.

3. **Record per-file decisions** for `manual_review` categories in the WP
   implementation notes, using the same category names and actions as the map.

4. **Get classification confirmed** before proceeding with edits.

5. **Apply edits category by category**, verifying each category independently.

### Post-Edit: Verification

After completing bulk renames:

1. **Search for remaining occurrences** of the old term, for example:
   ```bash
   grep -rn "old_term" src/ tests/ docs/ --include="*.py" --include="*.md" --include="*.yaml" --include="*.json"
   ```

2. **For each remaining occurrence**, classify it:
   - **Intentional preservation**: Document why it was kept (e.g., external API name, backward compat)
   - **Missed rename**: Fix it
   - **New occurrence**: Introduced by parallel work -- rename if appropriate

3. **Search the project's own template sources** explicitly: the templates,
   scaffolds and project pack files that this project authors itself (with
   Spec Kitty, for example, project packs kept under `.kittify/charter-packs/`).
   Edit those SOURCE files, never a generated copy.

4. **Search the project-authored agent files** explicitly: the agent instruction
   files this project writes itself (for example `AGENTS.md` or `CLAUDE.md`) and
   any custom command or skill it added. Skip the commands and skills the
   executor installs into the agent directories (with Spec Kitty,
   `spec-kitty agent config list` names them): they are regenerated, so an old
   term in them is not this WP's to fix. For example:
   ```bash
   grep -rn "old_term" AGENTS.md CLAUDE.md
   ```

5. **Produce a verification report**:
   - Total occurrences found: N
   - Intentionally preserved: M (with reasons for each)
   - Missed renames fixed: K
   - Template directories checked: yes/no
   - Agent directories checked: yes/no
   - Doc directories checked: yes/no

---

### 6. Prepare for Review Hand-off

Before moving this WP to `for_review`, switch the WP prompt frontmatter to the
reviewer role, so the reviewing agent selects a reviewer profile from it. Name the
role, not a profile: which profile fills the role is the preset's (or the operator's)
choice.

1. Update the WP frontmatter:
   ```yaml
   role: "reviewer"
   agent_profile: ""  # clear any implementer override
   ```

2. Leave `agent_profile` empty unless the operator asked for a specific reviewer
   profile on this WP.

3. Commit the updated frontmatter together with your implementation changes to
   the WP's branch **before** moving the WP to `for_review`. With Spec Kitty, for
   example: `spec-kitty safe-commit <files> -m "<msg>" --to-branch <lane branch>`,
   then `spec-kitty agent tasks move-task WPxx --to for_review`.

### GitHub Actions Workflow Changes

If this WP adds or modifies `.github/workflows/*`, the changed workflow must be
exercised on a real GitHub Actions runner before review hand-off. Per
`DIRECTIVE_045`, the WP agent pushes and reports; the orchestrator opens the
draft PR:

1. Commit the change to the WP's branch (with Spec Kitty, for example:
   `spec-kitty safe-commit <files> -m "<msg>" --to-branch <lane branch>`),
   then push the WP branch.
2. Report to the orchestrator that this WP needs a draft PR to exercise the
   changed workflow on a real runner.
3. The orchestrator opens the draft PR and iterates until the changed workflow
   has a successful run, then records, for each changed workflow, the successful
   run's ID or Actions URL and its outcome in
   `kitty-specs/<mission>/workflow-evidence.md`.
4. Only after the orchestrator confirms the recorded evidence does the WP move
   to `for_review`.

The recorded run in `workflow-evidence.md` is the `[evidenced-by-run]` evidence
for the workflow's shape; do not add tests that restate the workflow YAML. Logic
the workflow calls (scripts, routers, gates) still gets tests shown to detect its failure (DIRECTIVE_034).
The reviewer checks for this record whenever the diff touches `.github/workflows/`,
whether or not a spec row is labelled `[evidenced-by-run]`.

The reviewer will then load a reviewer profile and apply its self-review gates.

---

## Output

After completing implementation:
- All subtasks done with passing tests
- Bulk edit classification and verification reports (if applicable)
- Commit changes with a descriptive message

**Next step**: review of this WP. With Spec Kitty, for example: `spec-kitty next --agent <name> --mission <handle>` will advance to review.
