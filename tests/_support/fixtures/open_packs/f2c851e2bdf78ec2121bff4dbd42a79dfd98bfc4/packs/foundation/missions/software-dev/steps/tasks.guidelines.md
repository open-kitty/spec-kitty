# Tasks Action - Governance Guidelines

These guidelines govern the quality and correctness standards for work-package decomposition in the software-dev mission. They reach the tasks step as its governance guidance.

---

## Core Authorship Rules

- Use repo-root-relative paths (e.g. `src/...`, `tests/...`) when referencing files, directories, and owned surfaces in WP frontmatter - these must match the repo-root-relative form the ownership validator accepts, not host-machine or worktree-prefixed paths.
- ERROR on dependency cycles, unresolved spec/plan references, or tasks that exceed the size guidance - do not silently generate a degraded plan.
- Mark `[NEEDS CLARIFICATION: ...]` only when the user deliberately postpones a decision; resolve every other ambiguity against spec.md and plan.md before writing tasks.
- A committed, repository-testable proof (a test, a completeness or manifest check) must not depend on a gitignored or otherwise uncommitted input: such files are absent from lane worktrees and CI. Make a committed artefact the proof's authority, and say which one in the WP.

---

## Charter Compliance

- Respect locality-of-change (DIRECTIVE_024): each WP must declare a coherent owned-files set and avoid editing surfaces owned by WPs it can run in parallel with.
- Respect specification-fidelity (DIRECTIVE_010): every task must trace back to a requirement (`FR-###`, `NFR-###`, `C-###` or `SC-###`, with an optional lowercase letter suffix) or a locked plan decision; do not invent scope.
- Document decomposition rationale via the ADR-drafting and problem-decomposition tactics when a structural choice is non-obvious.

---

## Subtask Granularity

- Aim for 3-7 subtasks per WP and 200-500 lines per WP prompt.
- Prefer splitting an oversized WP over padding a small one; prefer merging trivially short WPs over inflating them with unnecessary overhead.
- Each subtask must name a concrete deliverable (file, test, validation step) - not a phase of thought.
- If the plan names a cross-owner spine, the first work packages land its composed path before second-wave work (tactic vertical-skeleton-first in the planning-analysis pack, where active; tactic product-coherence-review checks vertical slices).

---

## Dependency Hygiene

- Every WP frontmatter declares an explicit `dependencies:` list (empty list allowed for roots).
- No cycles. Finalization validates the DAG and refuses to commit a cyclic plan.
- WPs that share owned files must be linked by a dependency path (which places them in one execution lane); WPs that can run in parallel own disjoint files. Reserve `scope: codebase-wide` for broad overlap between WPs with no dependency path.

---

## Phase Discipline

- This action produces `kitty-specs/<mission>/tasks.md` and `kitty-specs/<mission>/tasks/WP##*.md`. It does NOT begin implementation, create worktrees, or move WP status beyond `planned`.
- After tasks generation, finalization validates dependencies, assigns lanes and commits the task artifacts once (with Spec Kitty: `spec-kitty agent mission finalize-tasks`); nothing hand-edits the finalized task metadata (dependencies, owned files, requirement refs, lanes and branch fields) after the finalize commit; a later change to it is made and finalization run again. The implement/review hand-off of a WP's `role` and `agent_profile` is the one later frontmatter edit. Then `/spec-kitty.analyze` - the required readiness gate - runs before `/spec-kitty.implement`: no work package is claimed until an `analysis-report.md` exists (with Spec Kitty, implement refuses with `analysis_report_required`), and editing the spec, plan, tasks or charter after analyze makes that report stale (re-run `/spec-kitty.analyze`).
