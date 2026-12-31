# Review Action - Governance Guidelines

These guidelines govern the quality and correctness standards for work package review in the software-dev mission. They reach the step as governance guidance: rendered into the step (with Spec Kitty, by the charter context bootstrap), found by consulting your Charter directly, or loaded natively by the harness.

---

## Dependency Verification

- Before reviewing a WP, confirm each WP listed in its `dependencies` frontmatter field is `approved` or `done`, and present in the review base.
- Read WP states from the mission's resolved status (with Spec Kitty, for example, `spec-kitty agent tasks status --mission <handle>`), never from a checkout's status files.
- Identify any WPs that list the current WP as a dependency and note each dependent's current WP state.
- If you request changes AND dependents exist, tell those agents to re-enter implementation once this WP is approved again, so their lane is refreshed with approved dependency work only (with Spec Kitty, for example, by re-running `spec-kitty agent action implement <WP> --mission <handle>`); give a manual command only if the executor reports a conflict.
- Confirm that dependency declarations match actual code coupling (imports, shared modules, API contracts).

---

## Review Intent

- Assess intent and risk first before diving into line-level details.
- Verify that the implementation satisfies the acceptance criteria defined in the WP task file.
- Check that test coverage is adequate for the changes introduced.
- Verify that no deliverable files were written outside the WP's workspace (for lane topologies, the repository root checkout is outside it).
- Read the reason for each requirement ref the executor rejects: a malformed ref, or one naming no id in the spec, blocks approval; a ref qualified with another mission (`<mission-slug>#<ID>`) cites that mission and never blocks. With Spec Kitty, these reasons read `malformed`, `unknown_spec_id` and `foreign_qualified`. Success criteria (`SC-###`) are tracked, not gating.
- If the diff adds or changes a path under `.github/workflows/`, approval needs a successful real-runner run of each changed workflow recorded in `kitty-specs/<mission>/workflow-evidence.md` (run ID or URL, and outcome), whether or not a spec row is labelled `[evidenced-by-run]`.
- Every closed string set an in-scope contract pins is accepted and emitted verbatim, and at least one test compares the implementation's values with the contract or a single source of truth.
- Prose next to the change still tells the truth (DIRECTIVE_037): the docstrings and comments of the changed symbols and the documented contracts their callers rely on.

---

## Outcome Actions

- Approve: move WP to `approved` with a summary note. The executor later takes `approved -> done`, which invokes its landing.
- Reject: write structured feedback to the temp file path shown in the prompt, then move WP back to `in_progress` with that feedback file attached, as the review prompt's "On Rejection" section shows. This is the `changes_requested` move of the `work-package` lifecycle. Moving to `planned` is a different event (`reset`): it sends the WP back to be planned and claimed again, rather than returning the work to its implementer with your feedback.
- Use the exact temp file path provided by the prompt to avoid conflicts with other review agents.
- Never cancel a WP to finish the review. Canceling (moving to `canceled`) requires the operator authority, which the lifecycle's `cancel` edge declares. Where the activation names an authority source, the move is refused unless you hold that authority; ask the Operator to take it. Where it names none, cancel only when the Operator tells you to, and record their instruction as the reason. The review step counts every canceled WP as finished, so a cancel made on your own initiative would skip review.

---

## Supply-Chain Security Evidence

- For any dependency change (add/upgrade/removal), confirm the implementer's evidence covers every control `DIRECTIVE_051` names, per the `supply-chain-install-safety` tactic.
- Confirm every adversarial-squad or reviewer challenge to a supply-chain finding has an explicit, traceable disposition per the `adversarial-squad-deployment` procedure's findings-disposition contract (load it from your Charter; with Spec Kitty, for example: `spec-kitty charter context --include procedure:adversarial-squad-deployment`) - never let a contested finding go unrecorded.
- Missing evidence for a dependency change is a governance gap to flag in review feedback.
