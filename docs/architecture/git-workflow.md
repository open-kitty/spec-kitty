---
title: 'Git Workflow: Who Does What'
description: "The boundary between infrastructure git that Python owns (worktrees, status commits, merges) and content git that agents own (code, rebases, conflicts), plus auto-commit rules."
doc_status: active
kind: Explanation
updated: '2026-10-04T00:00:00Z'
audience:
- profile: internal/lead-developer
  guidance_text: Written for the Lead Developer reader.
related:
- architecture/execution-lanes
- architecture/git-worktrees
---
# Git Workflow: Who Does What

Spec Kitty draws a hard line between **infrastructure git** and **content git**. Python handles all the plumbing -- resolving execution workspaces, creating worktrees, committing status changes, merging branches, cleaning up. Agents (and humans) handle all the content -- writing code, committing implementations, rebasing, and resolving conflicts.

Understanding this boundary matters because crossing it causes breakage. An agent that creates a worktree manually will end up without workspace context, without canonical lane assignment, and without proper branch naming. A human who commits planning artifacts from inside a worktree will pollute the wrong branch.

> **Companion doc:** [Git Worktrees](git-worktrees.md) explains the underlying git worktree technology. This document explains how Spec Kitty uses that technology in practice.

## The Responsibility Boundary

| Git Operation | Who | When |
|---|---|---|
| `git branch`, `git worktree add` (the Mission's own branch and worktree) | Python | `spec-kitty agent mission create` without `--topology` |
| `git worktree add` (a lane) | Python | `spec-kitty agent action implement WP## --agent <name>` |
| `git commit` (planning artifacts) | Python | Before worktree creation |
| `git commit` (the claim's own files) | Python | `spec-kitty implement WP##` claims a work package |
| `git commit` (the Mission ledgers, on the branch `kitty/ledgers`) | Python | As each command that recorded something ends |
| `git push` (that branch) | Python (opt-in) | Only to the remote `ledger.publish_to` names |
| `git commit` (implementation code) | **Agent** | After writing code in worktree |
| `git rebase` (stale lane sync) | **Agent** | When the mission branch advanced and the lane must resync |
| `git merge` (lane into mission, mission into target) | Python | `spec-kitty consolidate` |
| `git push` | Python (opt-in) | `spec-kitty consolidate --push` only |
| `git push` | **Agent** | Any other push scenario |
| Conflict resolution | **Agent** | During rebase or manual merge |
| `git worktree remove` | Python | After successful consolidation |
| `git branch -d` (cleanup) | Python | After successful consolidation |

The pattern is straightforward: Python owns the lifecycle scaffolding. Agents own the work that happens inside that scaffolding.

## Worktree Lifecycle

Every execution workspace passes through five stages.

### 1. Created

```bash
spec-kitty agent action implement WP01 --agent <name>
```

Python resolves the canonical workspace for the WP, runs `git worktree add` if needed, creates a workspace context file at `.kittify/workspaces/<mission>-<workspace>.json`, and sets the WP status to `in_progress`.

For dependent WPs, rely on task finalization to place the work in the correct execution lane:

```bash
spec-kitty agent action implement WP02 --agent <name>
```

If WP01 and WP02 share a lane, the same workspace is reused sequentially. If they do not share a lane, each lane branches from the mission branch and integrates through the lane-only consolidation flow.

### 2. Active

The agent works inside the worktree directory:

```bash
cd .worktrees/042-feature-lane-a
# Write code, run tests, iterate
git add src/ tests/
git commit -m "feat(WP01): implement auth middleware"
```

The WP status is `in_progress`. All implementation commits are the agent's responsibility -- Python never commits code.

### 3. For Review

```bash
spec-kitty agent tasks move-task WP01 --to for_review --note "Ready for review"
```

Python auto-commits the WP frontmatter change to record the lane transition. Before accepting the transition, it validates that the worktree has at least one commit ahead of the base branch. If there are zero implementation commits, the transition is rejected.

### 4. Consolidated

```bash
spec-kitty accept --mission 042-feature
spec-kitty consolidate --mission 042-feature
```

Acceptance validates that all WPs are approved or done before consolidation. Python
then lands the lane branches onto the local target branch in dependency order (in
lane mode, lanes land on the mission branch first, then the mission branch lands on
the target).

1. **Land the work.** The default strategy is **squash**; `--strategy merge` and
   `--strategy rebase` are the alternatives. The chosen strategy is persisted in
   `ConsolidationState.strategy`, so `consolidate --resume` keeps it.
2. **Verify the landing.** A reconciliation gate checks that every content change on the
   target can be attributed to an approved WP, and that every approved WP's own change is
   present on the target. If it fails or refuses, the target is restored to its pre-run tip
   with a compare-and-swap rollback.
3. **Clean up.** Lane worktrees are removed (`git worktree remove`) and lane branches
   deleted, unless `--keep-worktree` / `--keep-branch` or the mission's
   `retain_worktrees` / `retain_branches` metadata says to keep them.

Consolidation is local only; publish the result through a topic branch and a pull
request. See [status model](status-model.md) and the `spec-kitty consolidate` help for
the details, and the
[CLI reference](../api/cli-commands.md#spec-kitty-consolidate-exit-codes-and-refusal-codes)
for its exit codes and refusal codes.

### 5. Cleaned Up

After consolidation (unless retention was requested), the worktree directory is gone, the branch is deleted, and the workspace context file is removed. The WP's work now lives on the target branch.

## Auto-Commit Behavior

Spec Kitty auto-commits in two situations. Both are controlled by the `auto_commit` setting.

### Planning Artifact Commits

Before creating a worktree, Python checks whether `kitty-specs/<mission>/` has uncommitted changes in the checkout that holds the Mission. If so, it commits them automatically:

```
chore: Planning artifacts for 042-feature
```

This ensures planning work is preserved before the worktree branches off.

### Claim Commits

When `spec-kitty implement WP##` claims a work package, Python commits the claim's own changes, such as the workspace stamp in the work-package file. It uses the **safe-commit pattern**: only the named files are committed, so work in progress stays out of it.

### Status moves leave your branch alone

A lane move is recorded in the Mission's ledger by the Events write service. It writes no status file and makes no commit on any branch you work on, on any topology.

### The ledger branch

The ledgers of every Mission live in one worktree of their own, `spec-kitty-ledgers` in the git common directory (usually `.git/spec-kitty-ledgers`), on the branch `kitty/ledgers`. Spec Kitty makes the worktree when it first starts an Events service. Switching branches, `git stash`, `git reset --hard` and `git clean` in your checkouts do not reach it.

- **Commit.** As a command that recorded something ends, Spec Kitty commits the ledgers there, whatever `auto_commit` says. Your git identity and signing setting apply; your commit hooks do not run, and neither does your pre-push hook when Spec Kitty publishes.
- **Publish, only when you ask for it.** Name a remote and Spec Kitty also pushes that one branch after each commit:

  ```yaml
  # .kittify/config.yaml
  ledger:
    publish_to: origin
  ```

  This publishes the Missions' operational history: names, decisions, reviews and status. Without the setting nothing is pushed, also when the repository has remotes, and the history exists only in this clone: delete the clone and it is gone. (`git push --all` is your own command and does push this branch.) Spec Kitty reads the setting in the repository root checkout; in a bare repository with worktrees, in the worktree you work in. The value is the name of a remote, not an address.
- **When it fails.** What was recorded stays recorded and the command's result stands. A warning on standard error says what is outstanding, `spec-kitty service status` shows it, and the next command that records something tries again. Spec Kitty never forces a push.
- **In another clone.** The first Events service started there continues from the remote's `kitty/ledgers`, if the clone has fetched it. A clone that has the ledger worktree but no history of its own takes it up after `git fetch`, when the services next start. A clone with history of its own brings later history in with `git fetch` and, in that worktree, `git merge origin/kitty/ledgers`.
- **When you move or copy the repository.** The Events services stay bound to the old place, so the next command that needs them is refused with `STATE_DIR_ROOT_MISMATCH`. Do what it says for each service: stop it and remove the state directory it names. Then the services start in the new place, with the history they had. Do not delete `spec-kitty-ledgers`: it can hold history that was not committed yet.
- **When the remote has other ledger commits.** Spec Kitty overwrites neither side and does not merge them for you. Stop the services (`spec-kitty service stop --service write-service` and `--service read-service`), run the `git fetch` and `git merge` the warning prints, and settle any conflict by hand.

A commit of the ledgers is a durable copy, not a way to work together at the same time. Performers see each other's moves as they happen when their commands use the same Events services (`SPEC_KITTY_EVENTS_WRITE_URL` and `SPEC_KITTY_EVENTS_READ_URL`, on this machine only for now).

### Configuration

```yaml
# .kittify/config.yaml
auto_commit: true    # default
```

When `false`, spec-kitty commits nothing for you: committing planning artifacts and claims is the agent's job.

Per-command override: `--no-auto-commit` on `spec-kitty implement`. With auto-commit off, `implement` still records the claim in the ledger, then stages the files the auto-commit would have committed, less `.kittify/config.yaml` (the WP file, `meta.json`), without committing them. It says "changes staged only", or "changes left unstaged" with a warning when staging fails. The next `implement --no-auto-commit` claim does not treat these uncommitted claim writes as uncommitted planning edits, so consecutive claims need no commit in between. Any other uncommitted planning edit still blocks the claim.

## What Agents Must Do Manually

These operations are never automated. Each requires judgment that Python cannot provide.

### Implementation Commits

All code, tests, and configuration changes must be committed by the agent:

```bash
cd <workspace path printed by spec-kitty implement>
git add src/ tests/
git commit -m "feat(WP01): implement auth middleware"
```

There is no auto-save, no auto-commit of code. If the agent does not commit, the work is lost when the worktree is removed.

### Rebasing Dependent WPs

When WP02 depends on WP01 and WP01 receives new commits after WP02 branched:

```bash
cd <workspace path printed by spec-kitty implement>
git rebase <base branch printed by spec-kitty>
# Resolve conflicts if any
git add .
git rebase --continue
```

Spec Kitty displays a warning when it detects the base has diverged, but it does not perform the rebase. The agent must handle this.

### Multi-Parent Dependencies

Git can only branch from one parent. If WP04 depends on both WP02 and WP03:

```bash
spec-kitty agent action implement WP04 --agent <name>
```

Task finalization resolves multi-dependency lane ownership before implementation starts.

### Pushing

`spec-kitty consolidate --push` is the only automated push. All other push operations are the agent's responsibility. Never push unprompted.

### Conflict Resolution

If `spec-kitty consolidate` encounters conflicts, it stops and reports the conflicting files. The agent must resolve them manually, then complete the consolidation. Python does not attempt auto-resolution.

## Anti-Patterns

### Creating Worktrees Manually

```bash
# WRONG: Manual worktree creation
git worktree add -b my-branch .worktrees/my-branch main
```

Manual worktrees lack workspace context (`.kittify/workspaces/*.json`), lane metadata, and canonical branch naming. Spec Kitty commands will not recognize them reliably.

Always use `spec-kitty implement`.

### Committing in the repository root checkout during implementation

```bash
# WRONG: Committing code in the repository root checkout
cd my-repo/
git add src/new-feature.py
git commit -m "feat: new feature"
```

The repository root checkout is yours: a Mission created without `--topology` writes nothing there before it lands. Its planning files and its code belong in the worktree `implement` names. Code committed in the repository root checkout is not part of the Mission, and can conflict with it when it lands. (A Mission created with `--topology single_branch` is the exception: there `implement` names the repository root checkout.)

### Pushing Without Being Asked

```bash
# WRONG: Auto-pushing
git push origin <resolved workspace branch>
```

Never push unless the user explicitly requests it or you are using `spec-kitty consolidate --push`. Unexpected pushes can trigger CI pipelines, interfere with other agents, and make rollbacks difficult.

### Modifying Other WPs From a Worktree

Each worktree is isolated to one work package. Editing files that "belong" to another WP creates merge conflicts when both WPs merge. Stay within your WP's scope.

### Skipping Commits Before Review

```bash
# WRONG: Moving to review without committing
spec-kitty agent tasks move-task WP01 --to for_review
# Error: WP01 has 0 commits ahead of base
```

Spec Kitty validates that the worktree has implementation commits before allowing the transition to `for_review`. Commit your work first.

## No Git Hooks

Spec Kitty does not install or manage git hooks. The pre-commit hook that previously handled UTF-8 encoding validation was replaced with a Python text sanitization layer. There are no `.git/hooks/` files to worry about.

---

*This document explains the git workflow boundary. For the underlying worktree technology, see [Git Worktrees](git-worktrees.md). For the execution workspace model, see [Execution Workspace Model](execution-lanes.md).*

## Try It

- [Claude Code Workflow](../guides/tutorials/claude-code-workflow.md)

## How-To Guides

- [Install Spec Kitty](../guides/how-to/installation/install-spec-kitty.md)

## Reference

- [CLI Commands](../api/cli-commands.md)
- [File Structure](../api/file-structure.md)
