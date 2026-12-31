---
description: Review a work package implementation
---
# /spec-kitty.review - Review Work Package Implementation

**Version**: 0.12.0+

## Purpose

Review the implementation of a work package against its prompt file, acceptance
criteria, and owned-file boundaries. Verify correctness, test coverage, and
compliance with any applicable guardrails (e.g., bulk edit occurrence maps).

---

## Working Directory

**IMPORTANT**: Work in the checkout assigned to this review: a lane worktree, or the write
checkout for `single_branch` (with Spec Kitty, for example, the checkout
`spec-kitty agent action review WPxx --agent <name>` prints). Prefer to stay within
your `owned_files` boundaries; any out-of-map change must be small, justified, and carry a
one-line rationale in the commit message.

**One writer per checkout.** Do not edit files in a checkout another actor is implementing in; on
`single_branch` the repository root checkout has one writer at a time (with Spec Kitty,
`agent action review` warns, naming them, when another actor works there). Review from your own
checkout (a lane worktree, or a harness isolation worktree) instead.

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
  the review needs and was not given.
- **Native guidance** your harness loads itself (for example skills and packs).

What to look for, where your governance defines it (a project's Charter may
define none of these, or name them differently; do not assume a section exists):

- The project's terminology rules, which govern the identifiers and term usage
  you assess in the diff.
- The project's code review checklist, your primary gate set when judging the WP.
- The project's guard against terminology and structural drift; apply it when
  the diff renames or introduces identifier-bearing terms.
- The directives and tactics of the reviewer profile loaded for the WP's
  `reviewer` role, cited by id (for example, `reviewer-renata-software` cites
  `DIRECTIVE_032` - Conceptual Alignment, and the `language-driven-design`
  tactic).
- Authority paths the governance names, each with when to consult it (for
  example a canonical-terminology directory, consulted when the diff introduces
  or renames a domain term; or architecture decision records, consulted when
  the diff changes a structural boundary such as package layout, public API
  surface or dependency edges).

When you assess a WP that renames identifiers or terms, apply DIRECTIVE_032
(Conceptual Alignment), from the guidance you were given or from your Charter.

Where guidance arrives as a pointer instead of a body (an id plus a "when you
<verb>" trigger), fetch the body when the trigger applies. With Spec Kitty, for
example:

- `spec-kitty charter context --include directive:DIRECTIVE_NNN`
- `spec-kitty charter context --include tactic:<id>`
- `spec-kitty charter context --include section:<slug>`

## Review Steps

### 1. Setup

Resolve the mission directory and this WP's review context, with absolute
paths, and confirm the mission's prerequisites hold. With Spec Kitty, for
example:

```bash
spec-kitty agent context resolve --action review --mission <handle> --json
```

then execute the returned `check_prerequisites` command and capture
`mission_dir`.

The work package prompt and review context the executor gives you are
authoritative (with Spec Kitty, the output of `spec-kitty agent action review ...`).
If governance for the review action was already rendered into this step, do
**not** load it again for the same action; targeted fetches of single artifacts
from your Charter stay allowed. Do not go hunting for alternate prompt files
unless the executor's output tells you to. The **Governance** section above
says where governance can come from.

### 2. Load Work Package Prompt

Read the WP prompt file from `mission_dir/tasks/WPxx-slug.md`.
Parse frontmatter for:
- `owned_files` -- the expected modification surface; out-of-map edits are acceptable when small and accompanied by a one-line rationale
- `authoritative_surface` -- primary directory for this WP
- `execution_mode` -- `code_change` or `planning_artifact`
- `subtasks` -- ordered list of subtask IDs
- `dependencies` -- WPs that must be done first

### 2a. Load Agent Profile

Before proceeding with the review, load a reviewer profile and apply its
reviewer guidance and self-review gates for the rest of this review session.
With Spec Kitty, for example: the `/spk-charter-profile-load` skill, or, if
your host cannot run skills, `spec-kitty agent profile show <profile-id>`,
applying the profile it prints.

The implementing agent should have set `role: "reviewer"` in the WP frontmatter before
it moved the WP to `for_review`. If the frontmatter sets `agent_profile` to a reviewer profile, load that
profile; never review under the implementer's profile. Otherwise: Select the profile from the reviewer role: use the profile the active preset activates for that role if there is one; otherwise list the available profiles (with Spec Kitty, `spec-kitty agent profile list`) and load a profile whose `role` is it (or, failing that, whose `alt-roles` include it), preferring one whose specialization context matches the WP's languages and `authoritative_surface`.
If `role` still says `implementer`, review under the reviewer role anyway, with the reviewer role's profile, and
note the oversight in your review comments. The lifecycle refuses an approval whose reviewer is not recorded as
separated from the implementer: the roles must differ and the profile or the tool must differ (review-independent).

<!-- spdd:reasons-block:start -->
<!-- spdd:reasons-block:end -->

### 3. Verify Implementation

For each subtask:
1. Confirm the subtask has been implemented as specified
2. Check that tests exist and pass (for code_change subtasks)
3. Verify any files modified outside `owned_files` are small, justified, and carry a one-line rationale (do not reject a well-justified, rationale-logged crossing)

If the WP's `owned_files` is `[]`, it declares that it owes no implementation, and no guard looks for a change. Confirm that this is true and that its outcome is recorded where its prompt says. Reject it if it changed files beyond its own prompt file, or if work is missing.

### 3a. Supply-Chain Security Evidence Check (dependency changes)

If the diff adds, upgrades, or removes a dependency (any ecosystem), verify the implementer's evidence trail against `DIRECTIVE_051` and the `supply-chain-install-safety` tactic - this mirrors the `supply-chain-security-review` substep of the `review` step:

- A result for every control DIRECTIVE_051 names is documented, not assumed or waved through.
- Any adversarial-squad or reviewer challenge to a supply-chain finding has an explicit disposition, per the `adversarial-squad-deployment` procedure's findings-disposition contract (load it from your Charter; with Spec Kitty, for example: `spec-kitty charter context --include procedure:adversarial-squad-deployment`), traceable to an evidence location. Do not approve a WP that silently drops a contested finding.
- Missing or unexamined evidence for a dependency change is a review gap to call out, not something to wave through.

### 3b. Workflow Change Evidence Check

Does this WP's diff add or change any path under `.github/workflows/`? For
example: `git diff --name-only <base>..HEAD -- .github/workflows/`.

If yes, approve only when `kitty-specs/<mission>/workflow-evidence.md` records,
for each added or changed workflow, a successful real-runner run of this
change's version of it: the run ID or Actions URL and its outcome (the implement step's "GitHub
Actions Workflow Changes" section says how it gets there). This holds whether or
not any spec row in this WP's `requirement_refs` is labelled
`[evidenced-by-run]`; a run of other workflows on the same change does not
count. If the record is missing, or names no successful run of the changed
workflow, request changes. State PASS / FAIL / N/A in your verdict.

### 4. Check Quality

- All tests pass
- Code follows project conventions (run linter if configured)
- No unintended side effects or regressions
- Changes are well-documented where appropriate
- [ ] **Error-path reachability (deletion test)**: For each test that validates
  an error path, verify the test would fail if the implementation fix were
  deleted. A test that validates only the *structure* of an exception handler
  (e.g., that a `try/except` exists) without exercising the real dependency is
  insufficient. Apply the deletion test: temporarily delete the implementation
  change, run the test, confirm it fails. If it does not fail, the error path
  is untested - the test validates structure, not behaviour. Restore the fix
  before proceeding.

### 4a. Anti-pattern Checklist (WP-Level Cheap Version of Mission-Review)

For each item below, state PASS / FAIL / N/A in your verdict. A FAIL on any
item blocks approval.

1. **Dead code**: every new public function, class, or module created by this
   WP has at least one live caller from production code, excluding tests. For
   each new module, run targeted import/call-site greps, for example
   `grep -r -e "from <new_module> import" -e "import <new_module>" src/ --include="*.<ext>"`.
   Zero production hits means dead code.
2. **Synthetic-fixture test**: every test marked as covering an FR listed in
   this WP's frontmatter actually invokes the production code path that would
   produce the asserted shape. A test that constructs a literal dict matching
   the assertion is a synthetic fixture. Ask: if I delete the implementation
   code, does this test still pass? If yes, the FR is untested.
3. **Silent empty return**: search every new code path for `except ...:
   return ""`, `return None`, `return []`, `return {}`, or `pass`. Each hit
   must have a documented reason; absent that, it is a silent failure
   candidate.
4. **FR coverage**: every functional requirement in `requirement_refs`
   (`FR-###`, including a letter-suffixed `FR-###a`) has at least one test
   assertion that references the behavior it names, not just a comment or
   frontmatter entry. `SC-###` refs are tracked, not gated, and a
   `<mission-slug>#<ID>` ref cites another mission, so neither needs a test
   here. An FR labelled `[evidenced-by-run]` is covered by the run or gate it
   names and passes 4b item 4; it needs no test (DIRECTIVE_034).
5. **Frozen surface**: no commit in this WP modifies a file the spec,
   contract, or WP prompt marks as frozen or untouchable. For each frozen file,
   the WP's commit range holds no change to it (for example,
   `git log --oneline <base>..HEAD -- <frozen-file>` is empty).
6. **Locked decision**: no new code path contradicts a `MUST NOT` clause in
   `spec.md`, `plan.md`, or `contracts/`. Grep the diff for forbidden patterns
   named by those clauses.
7. **Shared-file ownership**: any file modified by this WP that is also
   modified by another WP, visible in the lane assignment (with Spec Kitty,
   `lanes.json`), shared lane metadata, or the same consolidation, has an
   explicit coordination note in the state-transition note (with Spec Kitty, the
   move-task reason) or review feedback.
8. **Production fragility**: any new `raise` in a production code path has a
   documented fail-loud rationale. A bare `raise` in a request handler, worker,
   or CLI path that can fire on a transient race is a fragility risk.
9. **Mock boundary**: no test double in this WP's tests sits on code the system
   under test owns; every double is on an allow-listed seam of DIRECTIVE_054
   (load it from your Charter; with Spec Kitty, for example: `spec-kitty charter context --include directive:DIRECTIVE_054`).
   A call-count or call-argument assertion on an owned collaborator is a FAIL
   (a spy on an allow-listed seam may assert what crossed that seam, DIRECTIVE_054).
10. **Change detector**: no new test in this WP only restates configuration or
    structure (it would fail only when someone changes the configuration on
    purpose). Such a new test is a FAIL: it is waste, not ATDD compliance. A
    touched pre-existing test of that kind may be retired per DIRECTIVE_041
    once its evidence is recorded. The evidence for configuration and glue work
    is a real run or an existing gate (DIRECTIVE_034; the long-term-value
    question in tactic `acceptance-criteria-non-vacuity`). Configuration that
    encodes security or permission policy is exempt; it takes a test that fails on a violating variant or a
    repository-wide policy check with a recorded red (DIRECTIVE_034; item 5 of
    4b below).
11. **Contract closed-set round trip**: for every closed string set an in-scope
    contract pins (the mission's `contracts/`, `spec.md`, `plan.md` or the WP
    prompt: event or payload discriminators, enum members, status or reason
    codes, diagnostic codes, branch or lane names), the implementation accepts
    and emits each value verbatim, and at least one test compares the
    implementation's values with the contract or with a single source-of-truth
    constant checked against it. A value spelled differently from the contract
    (for example `CLOSED` where the contract says `ACCOUNT_CLOSED`) is a FAIL.
    Such a comparison test is not a change detector (item 10): it compares two
    sources. N/A when no in-scope contract pins a closed set.
12. **Adjacent prose (DIRECTIVE_037)**: for each symbol whose behaviour the diff
    changes, its docstring and comments, the documented contracts its callers
    rely on, and the nearby documentation that describes it still tell the
    truth after the change. Check for four shapes: a pinned version that has
    since moved; an exclusion or invariant the change abolished; a guarantee
    the code does not make; a stated contract its callers do not honour. Prose
    the diff made untrue, left in place, is a FAIL.

### 4b. Criterion Non-Vacuity Check

Load tactic `acceptance-criteria-non-vacuity` from your Charter (with Spec Kitty, for example: `spec-kitty charter context --include tactic:acceptance-criteria-non-vacuity`)
and apply its three rules plus the evidence check below. State PASS / FAIL / N/A
for each:

1. **Same-fixture positive control**: every refusal/absence assertion in this
   WP's tests is paired with a companion assertion, on the same fixture, that
   proves the probe can observe the thing it says is missing.
2. **Half-by-half proof for compound fixes**: for any fix made of several
   independent changes, reverting each part in turn turns a test red; no part
   is unexercised.
3. **Production-path non-vacuity**: non-vacuity tests call the production
   entry point (the CLI command, the public function actually invoked), not
   only a helper.
4. **Evidence exists**: for each id in this WP's `requirement_refs` whose
   spec.md row is labelled `[evidenced-by-run]`, the row names a run or gate,
   and the record exists (the WP's evidence or `workflow-evidence.md` holds the
   run ID or URL; for a gate, the gate's name and the ID or URL of its run on
   this change) and that run or gate runs the changed configuration itself
   (visible in the run's log) and would fail, or not run the changed part at all,
   without the change; a run of other jobs on the same change does not count
   (DIRECTIVE_034 owns the rule), and the row is
   configuration or glue work. An `[evidenced-by-run]` row whose FR adds
   product logic, a script that gates or classifies, an invariant, or security
   or permission policy is a FAIL (the lasting-regression-risk classes are
   owned by DIRECTIVE_034). A changed workflow needs its run recorded even
   without such a row (3b).
5. **Policy check covers the change**: for each security or permission
   configuration row in this WP's `requirement_refs` that takes a policy check
   instead of a test that fails on a violating variant (labelled `[build]` for a new check or
   `[folded]` naming an existing one), the check is named and a recorded red
   shows it failing on a variant of the changed configuration that violates the
   policy. A named check with no recorded red, or one that would stay green on
   that variant, is a FAIL (DIRECTIVE_034).

Additionally: every FR row in this WP's `requirement_refs` marked *no-op
passable? yes* names a control that exists in the diff.

---

## Bulk Edit Compliance (if applicable)

If this mission is a bulk edit (with Spec Kitty, `change_mode: bulk_edit` in the mission's `meta.json`):

1. **Verify occurrence map exists**: `occurrence_map.yaml` must be present in the mission directory
2. **Reference during review**: The occurrence map is the governing artifact for this bulk edit
3. **Check category compliance**:
   - Verify changes respect `do_not_change` categories - reject if these were modified
   - Verify `manual_review` categories have documented justification
   - Flag any changed files that fall outside classified categories
4. **Check exceptions**: Verify exception files/patterns were not modified
5. **If occurrence map is missing**: Reject the review - bulk edit missions require classification

Whether or not your executor checks that the map exists, as a reviewer you
verify that the *substance* of the changes aligns with the classification, not
just that the file exists.

---

## Output

After completing review:
- Approve or reject each subtask with clear reasoning
- If rejecting, provide specific feedback on what needs to change
- Commit any review notes or annotations

### On Approval

Move the WP to `approved` with a note that the review passed. With Spec Kitty, for example:
```bash
spec-kitty agent tasks move-task WPxx --to approved --actor <name> --mission <handle> --note "Review passed"
```

### On Rejection

Before rejecting, switch the WP frontmatter back to the implementer role so the next
implementation cycle selects an implementer profile again:

1. Update the WP frontmatter:
   ```yaml
   role: "implementer"
   agent_profile: ""  # clear any reviewer override
   ```

2. Leave `agent_profile` empty unless the operator pinned a profile for this WP; the
   profile is selected from the role (a language specialist, such as the python
   pack's `python-pedro` when that pack is installed, fills `implementer` when its
   context matches).

3. Write your review feedback to a file, then commit the updated frontmatter together
   with your review notes **before** moving the WP back to `in_progress` with that
   feedback attached as the rejection's rationale. With Spec Kitty, for example:
   ```bash
   spec-kitty agent tasks move-task WPxx --to in_progress --actor <name> --mission <handle> \
     --review-feedback-file <feedback.md>
   ```

The implementing agent will then load an implementer profile and resume work
with its self-review gates.

**Next step**: the next phase of the mission. With Spec Kitty, for example: `spec-kitty next --agent <name> --mission <handle>` will advance to the next phase.
