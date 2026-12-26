---
work_package_id: WP01
title: Docs checks guard readers, not history
dependencies: []
requirement_refs:
- FR-008
- FR-009
- FR-010
- FR-012
- NFR-001
- C-003
- SC-004
planning_base_branch: main
merge_target_branch: main
branch_strategy: Planning artifacts for this mission were generated on main. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into main unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-core-docs-alexandria-01MAQJEF
base_commit: 265b8acd16e08aebdface0d06e05e450c57cc899
created_at: '2026-12-25T21:52:44.940519+00:00'
subtasks:
- T001
- T002
- T003
- T004
- T005
phase: Phase 1 - Foundation
history:
- at: '2026-12-25T22:20:00Z'
  actor: system
  action: Prompt generated via /spec-kitty.tasks
agent_profile: python-pedro
authoritative_surface: scripts/docs/
create_intent:
- scripts/docs/frontmatter_shape.py
execution_mode: code_change
owned_files:
- scripts/docs/dockitty_frontmatter_migration.py
- scripts/docs/frontmatter_shape.py
- scripts/docs/related_validator.py
- scripts/docs/site_redirects.py
- scripts/docs/_guards.py
- scripts/docs/_dockitty_contract.py
- scripts/docs/audience_resolver.py
- scripts/docs/relative_link_fixer.py
- tests/docs/test_immutable_bodies.py
- tests/docs/test_dockitty_frontmatter_migration.py
- tests/docs/test_dockitty_frontmatter_shape.py
- tests/docs/test_related_validator.py
- tests/docs/test_rulers_blocking.py
- tests/docs/test_site_redirects.py
- tests/docs/test_guards.py
- tests/docs/conftest.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP01 – Docs checks guard readers, not history

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile specified in the frontmatter, and behave according to its guidance before parsing the rest of this prompt.

- **Profile**: `python-pedro`
- **Role**: `implementer`
- **Agent/tool**: `claude`

---

## Objectives & Success Criteria

Let the retirements in WP02–WP04 land without weakening any live guarantee (FR-008, FR-009, FR-010, FR-012; C-003):

- The doc-kitty frontmatter migration, its test and the immutable-body test are gone. `ADR_DOC_STATUS`, `ADR_KIND`, `is_skipped` and `validate_tree` live in `scripts/docs/frontmatter_shape.py` and keep their behaviour.
- `tests/docs/test_dockitty_frontmatter_shape.py` has no absolute page-count floor. Each corpus test asserts only that it examined at least one page. Its planted negative controls (`test_controls_name_each_old_shape` and the rest) are unchanged and still fail on old shapes.
- `scripts/docs/related_validator.py`, `tests/docs/test_related_validator.py` and the R2 cases in `tests/docs/test_rulers_blocking.py` are gone. Docstrings and reporting labels that named the validator no longer do.
- In `scripts/docs/site_redirects.py`, a baseline route with no page and no move redirects to its nearest published ancestor (the section hub), instead of being refused. A new test in `tests/docs/test_site_redirects.py` shows that fallback on a fixture tree. Every other refusal (cycles, overwriting a live page, no ancestor at all) is unchanged. The module docstring's rule 5 is updated.

## Context & Constraints

- Research decisions D-A1, D-A2, D-A3 and D-A5 ([research.md](../research.md)).
- **Why the migration goes.** No workflow, Makefile target or script runs it. The immutable-body test exists only to protect it. ADR `2026-10-31-1` D-7 allowed that migration and nothing else.
- **Why the validator goes.** It is not wired into any workflow. The shape test's `related_problems` already checks `related:` resolution the way doc-kitty applies it.
- **No new count floor** (C-003, DIRECTIVE_056).

## Branch Strategy

- **Strategy**: one Mission branch, landed as one PR.
- **Planning base branch**: `main`
- **Merge target branch**: `main`
- Execution workspaces are allocated per computed lane from `lanes.json`; use the path `spec-kitty agent action implement WP01 --agent claude` resolves.

## Subtasks

### T001 — Retire the migration; keep the shape-check names

1. Create `scripts/docs/frontmatter_shape.py` with `ADR_DOC_STATUS`, `ADR_KIND`, `is_skipped` and `validate_tree`, plus the helpers they need, copied unchanged from `dockitty_frontmatter_migration.py`.
2. Point `tests/docs/test_dockitty_frontmatter_shape.py` at the new module.
3. Delete `dockitty_frontmatter_migration.py`, `tests/docs/test_dockitty_frontmatter_migration.py` and `tests/docs/test_immutable_bodies.py`.
4. Fix any docstrings in `_dockitty_contract.py` and elsewhere that name the migration as a live reader.

### T002 — Count-free non-vacuity in the shape test

Replace `_MIN_*` and the literal `>= 30` with `examined > 0` (or `len(...) > 0`). Keep every rule and every control.

### T003 — Retire the `related:` validator

- Delete the script and its test, and remove the R2 classes from `test_rulers_blocking.py`.
- Update docstrings in `_guards.py`, `audience_resolver.py`, `relative_link_fixer.py`, `tests/docs/conftest.py` and `tests/docs/test_guards.py`.
- If `_guards.py` takes a validator name as a runtime label, keep its API and only fix the text.

### T004 — Section-level fallback

- In `build_map`, a route with no page, no move and no file falls back to the nearest published ancestor, using the same ancestor search rule 4 uses.
- Keep the refusal when no ancestor exists.
- Add a test with a fixture baseline route whose page is absent.

### T005 — Verify

```bash
uv run --frozen pytest tests/docs/test_dockitty_frontmatter_shape.py tests/docs/test_site_redirects.py tests/docs/test_rulers_blocking.py tests/docs/test_guards.py tests/docs/test_dockitty_contract.py tests/docs/test_moves_ledger.py tests/docs/test_redirect_spine.py -q
uv run --frozen python -m scripts.docs.site_redirects --check
uv run --frozen ruff check scripts/docs tests/docs && uv run --frozen ruff format --check scripts/docs tests/docs
uv run --frozen mypy scripts/docs/frontmatter_shape.py scripts/docs/site_redirects.py
```

Record the commands and counts.

## Definition of Done

- All subtasks are done and the commands above pass.
- No count floor is added anywhere.
- `grep -rn "dockitty_frontmatter_migration\|related_validator" scripts tests .github Makefile` finds nothing live.

## Risks

- **Coverage tooling.** The diff-cover gate needs the new fallback branch to be covered by the new test.
- **Other `tests/docs` imports.** Some tests may import the migration's helpers indirectly; the grep in the Definition of Done catches them.

## Reviewer Guidance

Check three things:

- every deleted check's guarantee has either no subject or a surviving home;
- the planted controls still fail;
- the fallback does not hide a refusal that protects a live page.
