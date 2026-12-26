# Implementation Plan: Operation Alexandria: capital-preserving documentary remediation

**Branch**: `kitty/mission-core-docs-alexandria-01MAQJEF` | **Date**: 2026-12-25 | **Spec**: [spec.md](spec.md)
**Input**: Mission specification from `kitty-specs/core-docs-alexandria-01MAQJEF/spec.md`

## Summary

The Mission retires superseded authority, obsolete history and unjustified docs checks from Core's `docs/` tree. Retired material stays recoverable from Git, and retired ADRs are listed in one `docs/adr/RETIRED.md` index. The basis is the debrief at `f86ddb69` and its working reports at `9fb465be` and `69bb0356`; this plan uses their dispositions as the starting classification and verifies each item before removal (C-005). The work lands as one PR from the Mission branch (NFR-002).

## Technical Context

**Language/Version**: Markdown docs; Python 3.11 for the docs tooling (`scripts/docs/`) and its tests
**Primary Dependencies**: doc-kitty site build (`site/`, pnpm); `scripts/docs/site_redirects.py`, `moves_ledger.py`, `_dockitty_contract.py`
**Storage**: Git (the retired material stays recoverable at the Mission's base commit `e1ff192f` and earlier)
**Testing**: the targeted docs tests (`tests/docs/`) and the named architectural gate files the change implicates (dead-path gates, `test_no_legacy_terminology.py`, every test that names a retired path), `python -m scripts.docs.site_redirects --check`, and the docs site build. No full `tests/architectural/` sweep (`NO_FULL_HEAVY_SUITES_IN_MISSION`).
**Target Platform**: the Core repository and its published docs site
**Project Type**: single
**Performance Goals**: N/A
**Constraints**: C-001 to C-006 in the spec. AGENTS.md, the charter and ADR 4.x `2026-10-29-1` belong to S1b-α; the orchestrator material belongs to Ghost Protocol.
**Scale/Scope**: about 3,250 files under `docs/`. The Retire set is mostly `docs/reports/` (2,129), `docs/archive/` (231), about 70 ADRs and about 40 governance pages.

## Engineering Alignment

- **Preservation.** It is Git plus `docs/adr/RETIRED.md`. Nothing moves to `docs/archive/`, which is itself retired (Q-B).
- **Published URLs.** They keep resolving through the section-hub fallback (research D-A5), not through one moves row per page.
- **Inbound links.** Retained ADR bodies cannot be edited (ADR `2026-10-31-1` D-7), and the site link gates already exempt immutable sources (`site_link_gates.py:207`). Their links to retired ADRs are therefore left as they are, and the index resolves them. Live, non-immutable pages are repointed (FR-013).
- **Items that a test, the charter or AGENTS.md names.** For each one, either retire the naming test in the same work package (when its only purpose was that item), or retain the item, or hand the line to its owner. Never weaken a live guarantee.
- **Rewrites, not deletions.** `context/charter.md` and `context/governance.md` are cut down to the provider terms Core uses (debrief D), because five tests name them.

## Charter Check

- **Single canonical authority.** Removing superseded authority serves it: Wayfinder holds direction, owners hold their design, Core holds Core.
- **Standing Order #5 (gate discipline).** No gate is added (C-003). Gates are retired only where their guarantee has no subject, and each retired gate's reason is recorded.
- **Purpose before proxy (DIRECTIVE_056).** Count floors are replaced by planted controls, not by other counts.
- **Draft-PR-first; the operator merges.** The PR is opened as a draft and landed through the Core lander.

## Project Structure

### Documentation (this mission)

```
kitty-specs/core-docs-alexandria-01MAQJEF/
├── spec.md
├── plan.md
├── research.md
├── checklists/requirements.md
└── tasks/ (from /spec-kitty.tasks)
```

### Source Code (repository root)

```
docs/                      # retirements, RETIRED.md, rewrites
scripts/docs/              # migration retired; site_redirects fallback; related_validator retired
tests/docs/                # immutable-body + migration + related tests retired; shape floors dropped
tests/architectural/       # convergence ADR gate retired; path-naming tests updated
site/                      # legacy-redirects.json regenerated
.kittify/glossaries/       # spec_kitty_core.yaml retired (Q-A)
```

**Structure Decision**: single project. Only these paths change.

## Complexity Tracking

None. The Mission removes machinery and adds none.

## Implementation Concern Map

> **Note**: Implementation concerns are NOT work packages and are NOT executable units.

### IC-01 — Docs checks guard readers, not history

- **Purpose**: let retirement land without weakening a live guarantee.
- **Relevant requirements**: FR-008, FR-009, FR-010, FR-012, FR-013.
- **Affected surfaces**:
  - `scripts/docs/dockitty_frontmatter_migration.py`: retired; `ADR_DOC_STATUS`, `ADR_KIND`, `is_skipped` and `validate_tree` move to a non-migration module;
  - `tests/docs/test_immutable_bodies.py` and `test_dockitty_frontmatter_migration.py`: retired;
  - `tests/docs/test_dockitty_frontmatter_shape.py`: floors dropped, planted controls kept;
  - `scripts/docs/related_validator.py`, `tests/docs/test_related_validator.py` and the R2 cases in `tests/docs/test_rulers_blocking.py`: retired;
  - `scripts/docs/site_redirects.py` rule 5: a missing page falls back to the nearest published ancestor, with a test of that fallback;
  - docstrings that name retired modules (`_guards.py`, `_dockitty_contract.py`, `audience_resolver.py`, `relative_link_fixer.py`, `tests/docs/conftest.py`).
- **Risks**: a hidden importer of the migration module (checked: three test importers only); `_guards.py` reporting labels that name the validator.

### IC-02 — Retire ADRs for retired or non-Core responsibilities, with the index

- **Purpose**: Core's ADRs decide Core. Retired decisions stay findable.
- **Relevant requirements**: FR-004, FR-005, FR-011.
- **Affected surfaces**:
  - `docs/adr/{2.x,3.x,4.x}/` F1 hosted ADRs (inventory §1-F1);
  - F2 doctrine, charter, pack and glossary ADRs (inventory §1-F2);
  - F3 `10-22-1` and `10-27-1` (Operator, 25 Dec);
  - F4 `09-06-1`;
  - F5 `02-23-3`;
  - the era READMEs that list ADRs;
  - `docs/adr/RETIRED.md` (new);
  - `tests/architectural/test_adr_hygiene_convergence_retirement.py` (retired);
  - fixtures in converter and link-fixer tests that name a retired ADR.
- **Kept**: `10-29-1`, `10-13-2`, `10-14-1`, `10-01-2`, `10-13-1`, `10-31-1` (docsite), `04-25-1` (shared-package boundary) and every ADR on Core's own implementation.
- **Risks**:
  - AGENTS.md and the charter link to `10-06-1`, `09-06-1` and `10-22-1`. Those lines belong to S1b-α; coordinate before landing.
  - An F2 ADR that Core code still cites (`10-11-2`, per inventory §6) is verified per ADR.

### IC-03 — Retire history, superseded direction and governance pages

- **Purpose**: the active tree describes current Core.
- **Relevant requirements**: FR-001, FR-002, FR-003, FR-006, FR-013.
- **Affected surfaces**:
  - `docs/reports/`;
  - `docs/archive/`;
  - `docs/convergence/`, except `interim-ci-producer.md`;
  - the retired plans (`events-domain-move/`, `domains/`, `agent-moment-delivery-4216.md`, `doctrine/`, `charter-resolution/`, `glossary-doctrine-overhaul-program.md`, the 3.2.x and 4.x roadmaps, `engineering-notes/`, `investigations/`, `refactor/`, `research/`, `testing/`, `user_journey/`), except anything an open issue still cites;
  - `docs/architecture/vision/`;
  - the landscape level of `00_landscape/` (the package and layer map is kept);
  - `diagrams/01_context` and `02_containers`;
  - the retired-banner architecture pages and guides;
  - `05_ownership_map.md`;
  - the redirect stubs;
  - `context/product-lines.md`;
  - `context/team-kitty.md`, slimmed;
  - `context/charter.md` and `context/governance.md`, cut down;
  - the glossary-pipeline context pages;
  - `.kittify/glossaries/spec_kitty_core.yaml`;
  - the section hubs that list retired pages;
  - live links to retired pages.
- **Risks**:
  - tests that name these paths (inventory §4.1);
  - `docs/plans/code-quality/` stays while #1928 and #4304 are open;
  - `site/url-baseline.txt` is not edited, because the fallback serves those routes.

### IC-04 — SDD guidance and offers to owners

- **Purpose**: Open Packs owns the method; owners receive their capital.
- **Relevant requirements**: FR-007, FR-014.
- **Affected surfaces**:
  - `docs/context/spec-driven.md`, rewritten as execution guidance;
  - one issue each in open-kitty/spec-kitty-charter, open-kitty/open-packs and open-kitty/spec-kitty-events, citing retired paths at `e1ff192f`.

  The issues are outward actions; they are confirmed with the Operator before posting.
- **Risks**: none beyond wording.

### Coordinated deliverable outside Core — Wayfinder reconciliation (FR-015)

One PR in open-kitty/wayfinder, made under this Mission but not a Core work package. It:

- proposes the system-context draft (debrief D.1) as a candidate view;
- removes product-line terminology;
- reconciles the roadmap to the outstanding objectives (debrief D.2);
- cites the reconnaissance as `open-kitty/spec-kitty@5b203a2e:docs/reports/wayfinder-reconnaissance/2026-11-28/` in `context/founding-sources.md`;
- describes Events persistence as service-owned and configurable.

It does not mark anything active, ratify ADR-0011 or decide custody and harnesses. It lands through the Wayfinder lander.
