---
work_package_id: WP02
title: Retire ADRs for retired or non-Core responsibilities
dependencies:
- WP01
requirement_refs:
- FR-004
- FR-005
- FR-011
- NFR-003
- C-001
- C-005
- SC-002
planning_base_branch: main
merge_target_branch: main
branch_strategy: Planning artifacts for this mission were generated on main. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into main unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-core-docs-alexandria-01MAQJEF
base_commit: b2c72602b2a18fe0104395a117869b398d746a46
created_at: '2026-12-25T22:25:15.945529+00:00'
subtasks:
- T006
- T007
- T008
- T009
- T010
phase: Phase 2 - Retirement
history:
- at: '2026-12-25T22:20:00Z'
  actor: system
  action: Prompt generated via /spec-kitty.tasks
agent_profile: curator-carla
authoritative_surface: docs/adr/
create_intent:
- docs/adr/RETIRED.md
execution_mode: code_change
owned_files:
- docs/adr/**
- tests/architectural/test_adr_hygiene_convergence_retirement.py
- tests/docs/test_adr_converter.py
- tests/docs/test_bulk_ref_rewrite.py
- tests/docs/test_relative_link_fixer.py
- tests/docs/test_adr_content_invariance.py
- tests/docs/test_freshen_adr_inventory.py
- tests/docs/test_adr_readme_prose.py
- tests/docs/test_context_glossary_contract_scenario_and_pack_level.py
- tests/docs/fixtures/changelog_unreleased_*.md
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP02 – Retire ADRs for retired or non-Core responsibilities

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile specified in the frontmatter, and behave according to its guidance before parsing the rest of this prompt.

- **Profile**: `curator-carla`
- **Role**: `implementer`
- **Agent/tool**: `claude`

---

## Objectives & Success Criteria

Retire from `docs/adr/` the ADRs that decide responsibilities Core no longer has (FR-004), list each in the new `docs/adr/RETIRED.md` (FR-005), and retire the convergence ADR-hygiene gate (FR-011).

- `docs/adr/RETIRED.md` exists. It has one row per retired ADR, giving the ADR id, its path, the last commit that held it (the Mission base, `e1ff192f`, or later) and its meaningful successor. The successor is the superseding Core ADR, the Wayfinder ADR that holds the direction, the owning component, or `—`.
- 100% of rows resolve with `git show <commit>:<path>` (NFR-003).
- Retained ADRs are untouched. Their bodies are immutable (ADR `2026-10-31-1` D-7), and their links to retired ADRs stay as text.
- Era READMEs and ADR-census tests no longer list retired ADRs.

## Candidate sets (verify each first, C-005)

Inventory §1-F (`9fb465be`) and debrief Part B:

- **F1, hosted / SaaS / tracker / auth / sync** (about 22 ADRs):
  - 2.x: `01-27-11`, `01-27-12`, `02-11-1`, `02-11-3`, `02-11-5`, `02-27-1/2/3`;
  - 3.x: `04-04-1`, `04-06-2`, `04-06-3`, `04-09-2`, `04-11-1`, `04-19-1`, `04-21-1`, `04-26-2`, `05-18-2`, `06-30-1`, `08-09-1`, `09-26-3`, `06-07-2`;
  - 4.x: `10-06-1`, `12-17-1`.
- **F2, doctrine / charter / pack / glossary** (about 45 ADRs):
  - 2.x: `02-23-1`, `02-23-2`, `03-25-1`;
  - 3.x: `04-08-4`, `04-15-2`, `04-17-1/2`, `04-22-5`, `05-12-2`, `05-16-1`, `05-18-1`, `05-24-1/2/3`, `07-15-1`, `07-18-1`, `07-21-1/2`, `07-22-1`, `07-26-1/2/3`, `07-28-1`, `08-02-1`, `08-13-2/3/4/5/6`, `08-16-1/2/3`, `09-21-1`, `09-27-1`, `09-29-1`;
  - 4.x: `10-03-1`, `10-05-3`, `10-06-2`, `10-11-2`, `10-12-2`, `10-16-1`, `10-19-1`, the charter-write-budget ADR.
  - **Note**: the inventory lists "4.x `10-31-1`" both as charter-write-budget and as the docsite ADR. Identify by title. The docsite ADR stays.
- **F3**: 4.x `10-22-1` and `10-27-1` (Operator, 25 Dec). `10-29-1`, `10-13-2` and `10-14-1` stay.
- **F4**: 3.x `09-06-1`.
- **F5**: 2.x `02-23-3`.
- **Never retired here**: `04-25-1` (shared-package boundary), `10-01-2`, `10-13-1`, the docsite ADR, `10-07-2` (Ghost Protocol), and every ADR on Core's own implementation.

## Subtasks

### T006 — Verify

For each candidate:

1. Read its title and status.
2. `git grep -l <id>` over `src tests scripts .github docs AGENTS.md .kittify/charter`.
3. Classify each live reference:
   - **Immutable ADR body**: leave it.
   - **Live doc page**: WP04 repoints it; list it in the WP history.
   - **Test or code**: update it here, or retain the ADR.
   - **AGENTS.md or charter**: S1b-α owns the line; list it.

Retain any ADR that Core code still enforces as a live decision, with a one-line reason recorded in RETIRED.md's "Considered, retained" section.

### T007 — RETIRED.md and removal

- Write `docs/adr/RETIRED.md` with frontmatter shaped for doc-kitty (the shape test applies): `kind: Reference`, `doc_status: active` and the other required fields.
- `git rm` the verified ADRs.

### T008 — Era READMEs and the census

- Update `docs/adr/{1.x,2.x,3.x,4.x}/README.md` lists, and the census and prose tests.
- Do not regenerate the generated indexes (C-004).

### T009 — Gate and fixtures

- Delete `tests/architectural/test_adr_hygiene_convergence_retirement.py`.
- For tests that read a retired ADR's file, switch to a retained ADR or an inline fixture. String-only fixtures may stay.

### T010 — Verify

```bash
uv run --frozen pytest tests/docs -q -k "adr or bulk_ref or relative_link or glossary_contract or shape"
uv run --frozen pytest tests/architectural/test_no_dead_src_path_literals.py tests/architectural/test_no_legacy_terminology.py -q
```

## Branch Strategy

One Mission branch, landed as one PR. Planning base `main`; merge target `main`. Execution workspaces are allocated per computed lane from `lanes.json`.

## Definition of Done

- The verified list is applied and every RETIRED.md row resolves in Git.
- The listed tests pass.
- AGENTS.md and charter lines that name a retired ADR are listed for S1b-α. They are not edited here (C-001).

## Risks

- `10-06-1` has the highest fan-in (16 ADRs, 21 docs).
- `10-22-1` is linked from AGENTS.md and the charter. If S1b-α has not repointed those lines before landing, the dead-path or link gates may flag them. Coordinate; do not edit those files.

## Reviewer Guidance

Spot-check five RETIRED.md rows with `git show`, and confirm that no live-decision ADR was retired.
