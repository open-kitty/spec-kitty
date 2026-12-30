# Implement Action - Governance Guidelines

These guidelines govern the quality and correctness standards for work package implementation in the software-dev mission. They reach the step as governance guidance: rendered into the step (with Spec Kitty, by the charter context bootstrap), found by consulting your Charter directly, or loaded natively by the harness.

---

## Working Directory Discipline

- Change into the checkout assigned to the work package before any file operation (with Spec Kitty, for example, the checkout `spec-kitty agent action implement <WPID> --agent <name> --mission <handle>` prints).
- ALL file operations (Read, Write, Edit) must target files inside that checkout.
- Write deliverables only in the assigned checkout. For lane topologies that is the lane worktree, never the repository root checkout; for `single_branch` it is the write checkout, which may be the repository root checkout. Writing anywhere else causes review failures and consolidation conflicts.

---

## Pre-Read Checks

Before any file operation, confirm where you are and that the WP prompt exists, for example:

```bash
pwd
ls -la
test -f kitty-specs/<mission>/tasks/<wp-file>.md && echo "wp prompt exists"
```

If a file or path is uncertain, verify with `ls` or `test -f` before reading it.

---

## Commit Discipline

- Commit all implementation changes before moving to `for_review`.
- Do not move a WP to `for_review` with uncommitted changes (with Spec Kitty, the `move-task` command refuses).
- Commit message format: `feat(WP##): <describe your implementation>`

---

## Supply-Chain Security Check (dependency changes)

- Any dependency add/upgrade/removal must run the `supply-chain-install-safety` tactic's checklist before the quality gate, per `DIRECTIVE_051` (see the matching ecosystem toolguide for exact commands).
- Record the check results - not just intent - in the commit message or WP notes. An unexamined default is a gap, not a pass.

---

## Adjacent Prose (DIRECTIVE_037)

- A behaviour change sweeps the docstrings and comments of the symbols it touches, the documented contracts their callers rely on, and nearby documentation that describes them; correct what the change made untrue in the same WP.
- Check for four shapes: a pinned version that has since moved; an exclusion or invariant the change abolished; a guarantee the code does not make; a stated contract its callers do not honour.

---

## Contract Closed-Set Values

- When an in-scope contract pins a closed set of string values (discriminators, enum members, status, reason or diagnostic codes, branch or lane names), at least one test compares the implementation's exact values with the contract or a single source of truth checked against it.

---

## Canceling a Work Package

- Canceling a WP (moving it to `canceled`) requires the operator authority: the lifecycle's `cancel` edge declares
  it. Where the activation names an authority source, the move is refused unless you hold that authority; ask the
  Operator to take it. Where it names none, nothing checks it, so cancel only when the Operator tells you to, and
  record their instruction as the reason. A canceled WP counts as finished for implement, review and accept, so
  canceling work you cannot finish would hide it.
