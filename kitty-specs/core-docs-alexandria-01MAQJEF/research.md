# Research: Operation Alexandria (discovery)

## Basis (not re-investigated)

- **Commission.** Operation Alexandria, "capital-preserving documentary remediation". Authorised by the Operator on 25 Dec 2026, relayed by the Root Dispatcher. The owner is Operation Curator.
- **Inventory.** Final debrief `open-kitty/spec-kitty@f86ddb69:kitty-ops/research/01MAQBMWGQCHC7EC8QG73S1K32/debrief/core-docs-debrief.md`, with `raw/` beside it. Earlier working reports are on the same branch at `69bb0356` (addendum) and `9fb465be` (inventory). Per the commission, no new inventory is made; provisional classifications are verified only before each removal.
- **Operator rulings (25 Dec):**
  - D1: retire Build Kitty, Brain Kitty and Team Kitty as product classifications. The Open Kitty ecosystem catalogue (`open-kitty/.github` `ecosystem.yaml`) replaces them.
  - D2: preserve history through Git revisions, release tags and a curated archival index.
  - D3: offer useful content to its responsible owners; do not transplant obsolete ADRs.
  - D4: a small system-context view for Wayfinder, as a draft.
  - D5: reconcile only objectives that are still outstanding.
  - Q-A: retire `.kittify/glossaries/spec_kitty_core.yaml`.
  - Q-B: one `docs/adr/RETIRED.md` (ADR id, last commit, successor) replaces `docs/archive/`; the archive and reports retire to Git.
  - Q-C: #6609 and #6676 are closed as overtaken (both verified closed, 25 Dec).
- **Unit of work.** A Spec Kitty Mission, as the Operator ruled on 25 Dec through AskUserQuestion ("Mission anyway").

## Decisions

### D-A1. Drop the immutable-file floor by retiring the migration it served

- **Evidence.** `tests/docs/test_immutable_bodies.py` has one subject: the doc-kitty frontmatter migration (`scripts/docs/dockitty_frontmatter_migration.py`, #6929). No workflow, Makefile target or script runs that migration. Its only importers are:
  - `test_immutable_bodies.py`, which imports `Corpus` and `migrate_text`;
  - `test_dockitty_frontmatter_migration.py`, which tests the module;
  - `test_dockitty_frontmatter_shape.py`, which imports only `ADR_DOC_STATUS`, `ADR_KIND`, `is_skipped` and `validate_tree`.
- **Decision.** Retire the migration, its own test and the immutable-body test. Move the four live names to a non-migration home. The shape test is the live consumer.
- **Guarantee kept.** Doc-kitty frontmatter shape, checked by the shape test.
- **Guarantee retired.** "The migration cannot change a history body." It has no subject once the migration is gone; ADR `2026-10-31-1` D-7 allowed that migration only.

### D-A2. Replace the shape test's count floors with count-free non-vacuity

- **Evidence.** `test_dockitty_frontmatter_shape.py` carries floors of 240 audience pages, 280 related pages, 200 ADRs and 600 validated pages. Retiring about 70 ADRs and the history pages breaks them, although no guarantee is lost.
- **Decision.** Keep the rules and the planted negative controls. Require only that each check examined something. Per the commission, an arbitrary count is not replaced by another.

### D-A3. Retire `related_validator.py`

- **Evidence.** It is wired into no workflow or Makefile target. The shape test's `related_problems` already checks every `related:` entry the way doc-kitty resolves it: slug form, an existing page, and published-to-published.
- **Decision.** Retire the script, its test and its R2 cases in `test_rulers_blocking.py`. The live guarantee stays in the shape test.

### D-A4. Retire the convergence ADR-hygiene gate together with the ADRs it pins

- **Evidence.** `tests/architectural/test_adr_hygiene_convergence_retirement.py` requires:
  - four hosted ADRs to stay `Superseded`;
  - ADR 3.x `2026-09-06-1` to stay `Accepted` and to name `spec-kitty/zeitgeist` and `spec-kitty/saas` as authoritative.

  The hosted surfaces are retired (#6164, #8576).
- **Decision.** Remove the gate in the same change that retires those ADRs.
- **Kept.** Its third check, that ADR 3.x `2026-04-25-1` (shared-package boundary) stays `Accepted`. That ADR is live and AGENTS.md cites it. Whether that check survives as a standalone test is decided in plan; the default is to retire the file, because nothing else asserts it and the ADR is not at risk from this work.

### D-A5. Section-level fallback for published routes whose page is retired

- **Evidence.** `scripts/docs/site_redirects.py`:
  - Rule 4: an unpublished page redirects to its nearest published ancestor.
  - Rule 5: a route with no page and no move is refused, which would demand a `moves.yaml` row per retired page.
  - The baseline holds 991 routes.
- **Decision.** Extend rule 5 so that a baseline route with no page and no move redirects to its nearest published ancestor. That is the section-level redirect the commission prefers.
- **Guarantee kept.** Every published URL keeps resolving.
- **Not a guarantee.** Detecting accidental page deletion was never stated as one, and the dead-link gates still catch live pages linking to removed pages.

### D-A6. Dead-path and live-reference gates stay

The debrief (Part E) and the commission both say so. Only path-specific allow entries for retired pages are pruned.

### D-A7. Out of scope here, owned elsewhere

- **S1b-α (#8538) owns:**
  - ADR 4.x `2026-10-29-1` D-6 and its implementation;
  - `.kittify/charter/charter.md`;
  - AGENTS.md / CLAUDE.md;
  - `docs/architecture/event-ledger-writers-and-readers.md`.
- **Ghost Protocol (#8569) owns:**
  - ADR 4.x `2026-10-07-2`;
  - the orchestrator docs and skills;
  - `SECURITY-POSITION.md` and `README.md`.
- **#8574** is a bot regeneration of the generated indexes. PRs no longer regenerate them, so this Mission does not touch `docs/development/docs-retrieval-index.yaml` or `page-inventory.yaml`.

## Open questions for specify/plan

1. **AGENTS.md product-line lines (D1).** S1b-α was asked whether it folds them in or Alexandria edits them after WP12/WP14 land. No answer yet.
2. **Events ADRs `2026-10-22-1` and `2026-10-27-1`.** The debrief proposes "Retire, offer to Events", but AGENTS.md and the charter link to them, and S1b-α holds those files. Confirm with S1b-α before retiring; otherwise defer them to #8538.
3. **Exact ADR lists** ("about 22" hosted, "about 45" governance). They come from title-based classification and are verified per ADR in plan, against reference counts in `raw/adr-reference-counts.psv`.
4. **CLAUDE.md link to ADR 3.x `2026-09-06-1`.** It sits in the pre-push section. CLAUDE.md is AGENTS.md (symlink), so it is coordinated with S1b-α; until then, keep that ADR or rely on the RETIRED.md index and accept a link change by the owner.
5. **Offers to owners (D3).** The form of the offer to spec-kitty-charter, open-packs and spec-kitty-events: one issue each, citing paths at a pinned commit, rather than transplanted files.
