---
description: Validate an approved mission before consolidation
---
# /spec-kitty.accept - Validate Mission Readiness

**Version**: 0.12.0+

## Purpose

Validate that every work package is complete and the mission is ready to
consolidate. This step runs the acceptance gate, surfaces any blocking
diagnostics, and only clears the path to consolidate once the gate passes.

---

## WORKING DIRECTORY: Run from the repository root checkout

**IMPORTANT**: Acceptance runs from the repository root checkout, NOT
from a work-package worktree. For example:

```bash
# If you are inside a worktree, return to the repository root checkout first.
# `--show-toplevel` returns the *worktree* root inside a worktree, so resolve
# the repository root checkout from the shared git common directory instead:
cd "$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")"
```

**In repos with multiple missions, name this mission explicitly in every command that selects one.** With Spec Kitty, for example: pass `--mission <handle>` to every command that accepts `--mission`. The `<handle>` can be the mission's `mission_id` (ULID), `mid8` (first 8 chars of the ULID), or `mission_slug`. The resolver disambiguates by `mission_id` and returns a structured `MISSION_AMBIGUOUS_SELECTOR` error on ambiguity - there is no silent fallback.

## User Input

```text
$ARGUMENTS
```

You **MUST** consider the user input before proceeding (if not empty).

## Steps

### 1. Record Acceptance Evidence (Zero Hand-Edited JSON)

Before running the gate, record every acceptance-criterion verdict - and
register/execute any negative invariant - through the executor's deterministic
recording command. **Never hand-edit `acceptance-matrix.json`.**
With Spec Kitty, for example, the `acceptance-verdict` command:

```bash
# Record one criterion's verdict:
spec-kitty agent mission acceptance-verdict --mission <handle> \
  --criterion <criterion-id> --result pass \
  --verification-method automated_test --actor <you> --evidence <ref>

# Register AND execute a negative invariant (something that must NOT hold),
# when the mission's acceptance-matrix.json declares one:
spec-kitty agent mission acceptance-verdict --mission <handle> \
  --negative-invariant <invariant-id> \
  --description "<what must NOT hold>" \
  --verification-method grep_absence \
  --verification-command "<pattern that must be absent>"
```

Record a verdict for every row in `acceptance-matrix.json` until
each one is `pass` or `fail` (no `pending` rows left unintentionally). With
Spec Kitty, each invocation reports the recomputed `overall_verdict` - use it
to confirm the matrix is converging before moving on.

### 2. Check Workflow-Change Evidence

Does the mission's whole diff (every work package's changes against the
mission's target branch) add or change any path under `.github/workflows/`?
For example, for each WP or lane branch (on a single-branch mission, the one
write branch):
`git diff --name-only <target-branch>...<branch> -- .github/workflows/`.

If yes, acceptance needs `kitty-specs/<mission>/workflow-evidence.md` to record,
for each added or changed workflow, a successful run on a real runner of the
mission's version of it: the run ID or Actions URL and its outcome. This holds
whether or not any spec row is labelled `[evidenced-by-run]`, and whether or
not your executor's acceptance gate checks it. A missing or unsuccessful record
is a blocker: route the work package back through implement (its "GitHub
Actions Workflow Changes" section) and review, as step 5 below describes.

### 3. Run the Acceptance Gate

Run the acceptance gate from the repository root checkout. It confirms that all
work packages are `approved` or `done`, checks the readiness gates (including
the acceptance matrix recorded in step 1), and reports what (if anything) still
blocks consolidation. With Spec Kitty, for example:

```bash
spec-kitty accept --mission <handle>
```

### 4. Inspect Acceptance Diagnostics

Read the gate's output carefully:

- If the gate **passes**, the output confirms the mission is ready to
  consolidate and prints the consolidate instructions.
- If the gate **fails**, the output lists each outstanding category (for
  example: WPs not yet approved, failing checks, or unresolved review
  feedback - including any malformed acceptance-matrix entry, named by item
  and reason). Treat every outstanding item as a blocker. A read-only
  diagnostic pass reports blockers without writing anything (with Spec Kitty,
  for example, `spec-kitty accept --mission <handle> --diagnose`).

### 5. Resolve Any Gate Failures

For each blocker reported:

- Route the affected work package back through implement/review as needed.
- Re-run the relevant tests or checks until they pass.
- If a criterion or negative invariant still needs recording, go back to
  step 1 and record it through the executor's recording command (with Spec
  Kitty, `acceptance-verdict`), never by hand-editing the JSON.
- Re-run the acceptance gate (and the step 2 check, if a workflow changed)
  and confirm it is now clean. Do **not** force acceptance past an unresolved
  blocker.

### 6. Proceed to Consolidate

Only after the acceptance gate passes, consolidate the mission, following the
consolidate instructions the acceptance gate printed. With Spec Kitty, for
example:

```bash
spec-kitty consolidate --mission <handle>
```

With Spec Kitty, as its final step, `spec-kitty consolidate` removes the Mission's lane worktrees and lane
branches (and, for coordination topologies, the coordination worktree and branch),
unless the Mission declared that branches or worktrees are retained. It removes only
what it can prove has landed, under the destructive-operation proofs; anything it
cannot prove is kept and reported. Do not remove them by hand, and do not wait for a
pull request to merge first. `spec-kitty doctor workspaces` reports anything left
behind.

## Output

After completing this step:

- The acceptance gate has passed for `<handle>`.
- All blocking diagnostics have been resolved (or none were present).
- Consolidate instructions have been surfaced to the operator.

**Next step**: consolidate the accepted mission; consolidation is the
operator-run step after acceptance passes. With Spec Kitty, for example: run
`spec-kitty consolidate --mission <handle>`; `spec-kitty next` does not issue a
consolidate step.
