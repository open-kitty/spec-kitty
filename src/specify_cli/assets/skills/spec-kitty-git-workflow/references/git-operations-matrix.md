# Git Operations Matrix

Complete matrix of every git command spec-kitty executes and every git
command agents are expected to run.

## Python-Executed Git Commands

| Command | When | Source File | Function |
|---|---|---|---|
| `git branch --no-track <mission-branch> <target-sha>` | `spec-kitty agent mission create` without `--topology` | `core/mission_creation_own_worktree.py` | `open_own_worktree()` |
| `git worktree add <path> <mission-branch>` (`.worktrees/<slug>-<mid8>-coord`) | The same create, before the Mission's first file is written | `coordination/workspace.py` | `CoordinationWorkspace.resolve()` |
| `git branch <mission-branch> <target-branch>` | First lane allocation for a feature | `lanes/worktree_allocator.py` | `_ensure_mission_branch()` |
| `git worktree add -b <lane-branch> <path> <mission-branch>` | `spec-kitty implement WP##` when lane worktree missing | `lanes/worktree_allocator.py` | `_create_lane_worktree()` |
| `safe_commit(paths=[<each file under kitty-specs/<mission>/>])` (exact files; a directory is refused) | Before worktree creation (auto-commit) | `cli/commands/implement_planning_commit.py`, `git/commit_helpers.py` | `BookkeepingTransaction` / `safe_commit()` |
| `safe_commit(paths=[<the claim's files>])` | `spec-kitty implement WP##` claims a work package | `git/commit_helpers.py` | `safe_commit()` |
| `git worktree add --detach <path> <target-branch>` | Target-branch merge workspace creation | `lanes/consolidation.py` | `_merge_refs_detached()` |
| `git merge --no-ff <lane-branch>` | Lane merged into mission branch | `lanes/consolidation.py` | `merge_lane_into_mission()` |
| `git merge --no-ff <mission-branch>` | Mission merged into target branch | `lanes/consolidation.py` | `_merge_refs_detached()` |
| `git update-ref refs/heads/<target> <sha>` | Advance target branch to detached merge result | `lanes/consolidation.py` | `_merge_refs_detached()` |
| `git push origin <target>` | Merge execution (opt-in `--push`) | `cli/commands/consolidate.py` | `merge_command()` |
| `git worktree remove <path> --force` | After successful merge | `cli/commands/consolidate.py` | `_cleanup_merged_lanes()` |
| `git branch -d <lane-branch>` | After successful merge | `cli/commands/consolidate.py` | `_cleanup_merged_lanes()` |
| `git branch -d <mission-branch>` | After successful merge | `cli/commands/consolidate.py` | `_cleanup_merged_lanes()` |
| `git rev-list --count <base>..HEAD` | Topology analysis (read-only) | `core/worktree_topology.py` | `_count_commits_ahead()` |
| `git worktree list` | Worktree discovery | `core/worktree_topology.py` | `discover_worktrees()` |
| `git rev-parse --show-toplevel` | Repo root detection | Multiple files | Various |
| `git branch --show-current` | Branch detection | `core/git_ops.py` | `get_current_branch()` |
| (branch name → mission slug) | Branch-based mission-slug detection | `lanes/branch_naming.py` | `parse_mission_slug_from_branch()` |

## Agent-Expected Git Commands

| Command | When | Why |
|---|---|---|
| `git add <files>` | After writing implementation code | Stage deliverables |
| `git commit -m "feat(WP##): ..."` | After implementation work | Record changes |
| `git rebase <mission-branch>` | When the lane is stale relative to the mission branch | Resync the lane before review or merge |
| `git add -- <resolved files> && git rebase --continue` | During rebase conflict resolution | Complete rebase with only the files you resolved |
| `git push origin <branch>` | When explicitly asked by user | Publish changes |

## Operations Nobody Should Do

| Anti-Pattern | Why Not |
|---|---|
| `git worktree add` (manual) | No workspace context, wrong lane assignment, wrong branch naming |
| `git commit` in repository root checkout during implementation | Implementation belongs in the workspace `spec-kitty implement` names |
| `git switch <mission-branch>` in the repository root checkout | The Mission's own worktree holds that branch, and the root checkout is the user's |
| `git push` without user request | Never auto-push |
| `git checkout` in worktree to another branch | Breaks worktree isolation |
| Edit `.git/hooks/` | Spec Kitty owns scoped commit-guard hooks; repair through CLI |
| `git reset --hard` in worktree | Destroys agent work without recovery |
