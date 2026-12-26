---
work_package_id: WP03
title: Retire historical reports, archive and closed plans
dependencies:
- WP01
requirement_refs:
- FR-003
- C-002
- C-005
- SC-001
planning_base_branch: main
merge_target_branch: main
branch_strategy: Planning artifacts for this mission were generated on main. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into main unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-core-docs-alexandria-01MAQJEF
base_commit: d21ca113d71f27dce1ff90917e371990459e0bbc
created_at: '2026-12-25T22:08:01.885360+00:00'
subtasks:
- T011
- T012
- T013
- T014
phase: Phase 2 - Retirement
history:
- at: '2026-12-25T22:20:00Z'
  actor: system
  action: Prompt generated via /spec-kitty.tasks
agent_profile: curator-carla
authoritative_surface: docs/plans/
create_intent: []
execution_mode: code_change
owned_files:
- docs/reports/**
- docs/archive/**
- docs/convergence/**
- docs/plans/**
- tests/release/test_release_ci_ownership.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP03 – Retire historical reports, archive and closed plans

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile specified in the frontmatter, and behave according to its guidance before parsing the rest of this prompt.

- **Profile**: `curator-carla`
- **Role**: `implementer`
- **Agent/tool**: `claude`

---

## Objectives & Success Criteria

Remove closed history from the active tree, preserved by Git (FR-003; D2; Q-B).

- `docs/reports/` and `docs/archive/` are gone.
- `docs/convergence/` holds only `interim-ci-producer.md`. `tests/release/test_release_ci_ownership.py:24` and `.github/workflows/packs.yml` read it.
- Superseded and closed plans are gone:
  - `events-domain-move/`, `domains/`, `agent-moment-delivery-4216.md`;
  - `doctrine/`, `charter-resolution/`, `glossary-doctrine-overhaul-program.md`;
  - `3-2-x-milestone-roadmap.md`, `4-x-executive-overview.md`, `4-0-0-milestone-roadmap.md`. The outstanding objectives are carried to Wayfinder by the FR-015 PR (debrief D.2); no GA gates carry forward;
  - closed `engineering-notes/`, `investigations/`, `refactor/`, `research/`, `testing/`, `user_journey/`.
- **Kept**:
  - `plans/code-quality/` (#1928 and #4304 are open);
  - any plan an open issue still cites (check with `gh api` issue search on the path, or the plan's own issue link);
  - the plans hub, rewritten to list what remains.

## Subtasks

### T011 — Reports, archive, convergence maps

`git rm -r docs/reports docs/archive`, then `docs/convergence/{landing,charter-fetch,doctrine-drg}.md` (verify names with `ls`).

### T012 — Plans

For each candidate:

1. List it and check open-issue citations (`#NNNN` in the file mapped against open issues).
2. Retire it, or keep it with a reason.
3. Record the kept list in the WP history.

### T013 — Hub and tests

- Rewrite `docs/plans/README.md` to list what remains.
- `git grep -l` each retired path across `tests scripts .github src docs`. Update tests that read a retired file.
- Live doc pages outside `docs/plans` that link to retired paths are WP04's to repoint; list them.

### T014 — Verify

```bash
uv run --frozen pytest tests/release/test_release_ci_ownership.py tests/docs -q -k "not adr"
uv run --frozen pytest tests/architectural/test_no_dead_src_path_literals.py -q
```

## Branch Strategy

One Mission branch, landed as one PR. Planning base `main`; merge target `main`.

## Definition of Done

- The retired folders and files are gone, the kept ones remain with their reasons, and the tests pass.

## Risks

- `site/link-debt.json` may name archive or report pages (WP04 regenerates the redirect artifacts).
- The ADR-converter fixtures (WP02) may read `docs/archive`; coordinate through the shared branch.

## Reviewer Guidance

Confirm that `interim-ci-producer.md` and `plans/code-quality/` remain, and that no open issue cites a retired plan.
