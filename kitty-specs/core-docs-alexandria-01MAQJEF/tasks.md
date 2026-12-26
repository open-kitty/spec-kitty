# Tasks: Operation Alexandria: capital-preserving documentary remediation

**Mission**: `core-docs-alexandria-01MAQJEF` · **Spec**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md) · **Research**: [research.md](research.md)
**Planning base**: `main` · **Merge target**: `main` · **Lands as**: one PR from the Mission branch (NFR-002)

## Subtask Index

| ID | Description | WP | Parallel |
|----|-------------|----|----------|
| T001 | Move the live shape-check names out of the frontmatter migration; retire the migration, its test and the immutable-body test | WP01 | |
| T002 | Drop the absolute count floors from the frontmatter shape test; keep its rules and planted controls | WP01 | |
| T003 | Retire `related_validator.py`, its test and its R2 cases; fix docstrings that name it | WP01 | [P] |
| T004 | Section-level fallback in `site_redirects.py` rule 5 for a route whose page is gone, with a fallback test | WP01 | |
| T005 | Run the targeted docs tests and record the results | WP01 | |
| T006 | Verify each candidate ADR (F1 hosted, F2 doctrine/charter/pack/glossary, F3 `10-22-1` and `10-27-1`, F4 `09-06-1`, F5 `02-23-3`) against its live references; produce the final list | WP02 | |
| T007 | Write `docs/adr/RETIRED.md` (id, last commit, successor) and retire the listed ADRs | WP02 | |
| T008 | Update the ADR era READMEs and ADR-census tests that list retired ADRs | WP02 | |
| T009 | Retire the convergence ADR-hygiene gate; repoint test fixtures that name retired ADRs | WP02 | |
| T010 | Run the targeted ADR and docs tests | WP02 | |
| T011 | Retire `docs/reports/`, `docs/archive/` and the convergence maps (keep `interim-ci-producer.md`) | WP03 | [P] |
| T012 | Retire superseded and closed plans, keeping anything an open issue still cites and `plans/code-quality/` | WP03 | |
| T013 | Update the plans hub and the tests that name retired history paths | WP03 | |
| T014 | Run the targeted tests | WP03 | |
| T015 | Retire product lines; slim `context/team-kitty.md` (D1) | WP04 | |
| T016 | Retire the living and era visions, the landscape level, `diagrams/01_context` and `02_containers`, `05_ownership_map.md`, the retired-banner architecture pages and the redirect stubs | WP04 | |
| T017 | Retire the governance and glossary context pages and guides; cut `context/charter.md` and `governance.md` down to provider terms; retire `.kittify/glossaries/spec_kitty_core.yaml` (Q-A) | WP04 | |
| T018 | Rewrite `context/spec-driven.md` as execution guidance (FR-007) | WP04 | |
| T019 | Repoint live links and section hubs; update `retired_surface_landing.yaml`; regenerate `site/legacy-redirects.json` | WP04 | |
| T020 | Run the targeted tests, the redirect check and the docs site build | WP04 | |
| T021 | Draft one offer each for Charter, Open Packs and Events, citing retired paths at `e1ff192f` | WP05 | |
| T022 | Record the Wayfinder reconciliation PR link and the coordination outcomes (S1b-α, Ghost Protocol) | WP05 | |

## Phase 1 — Foundation

### WP01 — Docs checks guard readers, not history ([tasks/WP01-docs-checks.md](tasks/WP01-docs-checks.md))

**Goal**: The retirements in WP02–WP04 can land without weakening a live guarantee (FR-008, FR-009, FR-010, FR-012).
**Priority**: P1 · **Independent test**: the shape test passes with planted controls still failing; a redirect map built over a fixture tree with a retired page resolves that route to its section hub.

T001 Move the live shape-check names out of the frontmatter migration; retire the migration, its test and the immutable-body test (WP01)
T002 Drop the absolute count floors from the frontmatter shape test; keep its rules and planted controls (WP01)
T003 Retire `related_validator.py`, its test and its R2 cases; fix docstrings that name it (WP01)
T004 Section-level fallback in `site_redirects.py` rule 5, with a fallback test (WP01)
T005 Run the targeted docs tests and record the results (WP01)

**Dependencies**: none. **Risks**: a hidden importer of the migration module.

## Phase 2 — Retirement

### WP02 — Retire ADRs for retired or non-Core responsibilities ([tasks/WP02-retire-adrs.md](tasks/WP02-retire-adrs.md))

**Goal**: Core's ADRs decide Core; retired decisions are findable in `docs/adr/RETIRED.md` (FR-004, FR-005, FR-011).
**Priority**: P1 · **Independent test**: every RETIRED.md entry resolves with `git show <commit>:<path>`; the ADR tests pass.

T006–T010 (WP02)

**Dependencies**: WP01. **Risks**: AGENTS.md and the charter link to `10-06-1`, `09-06-1` and `10-22-1`; those lines belong to S1b-α.

### WP03 — Retire historical reports, archive and closed plans ([tasks/WP03-retire-history.md](tasks/WP03-retire-history.md))

**Goal**: The active tree holds no closed history (FR-003).
**Priority**: P1 · **Independent test**: the retired folders are absent; `interim-ci-producer.md` and `plans/code-quality/` remain; the targeted tests pass.

T011–T014 (WP03)

**Dependencies**: WP01. **Parallel with**: WP02.

### WP04 — Retire superseded direction, product lines and governance pages; SDD as execution guidance ([tasks/WP04-retire-direction-and-governance.md](tasks/WP04-retire-direction-and-governance.md))

**Goal**: Live docs describe current Core only, and published URLs keep resolving (FR-001, FR-002, FR-006, FR-007, FR-013).
**Priority**: P1 · **Independent test**: the redirect map check passes; the docs site builds; the dead-path and link gates pass.

T015–T020 (WP04)

**Dependencies**: WP02, WP03, because live pages are repointed after their targets retire.

## Phase 3 — Capital to owners

### WP05 — Offers to owners and coordination record ([tasks/WP05-offers-and-coordination.md](tasks/WP05-offers-and-coordination.md))

**Goal**: Charter, Open Packs and Events receive offers; the Wayfinder PR and coordination outcomes are recorded (FR-014, FR-015).
**Priority**: P3 · **Independent test**: three offer texts and the Wayfinder PR link are present in the Mission record.

T021–T022 (WP05)

**Dependencies**: WP02, WP03, WP04.
