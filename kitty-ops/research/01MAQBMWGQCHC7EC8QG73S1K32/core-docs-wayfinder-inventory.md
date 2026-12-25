# Core docs that no longer belong in Core: inventory and recommendations

> **Revised.** The Operator's rulings of 25 Dec (D1–D5) and a second pass are in [`addendum-second-pass.md`](./addendum-second-pass.md). Where they differ, the addendum wins. It supersedes this report's recommendation ("R") column, §5 sequencing and §7 questions, and corrects §4.1 on the `related:` validator.

**Op:** `01MAQBMWGQCHC7EC8QG73S1K32` (read-only research, opened with `spec-kitty dispatch`, routed to `designer-dagmar`).
**Commissioned by:** the Operator through the Root Dispatcher, 25 Dec 2026.
**Read at:** Core `open-kitty/spec-kitty` `main` @ `5b203a2e`; Wayfinder `open-kitty/wayfinder` `main` @ `5d9493b`.
**Changed:** nothing in Core or Wayfinder. This file is the only artefact.

**Labels.** **[V]** marks what I checked first-hand at the commits above (file present, frontmatter, a grep count, a test's docstring). **[I]** marks an inference or a judgement. Every recommendation is **[I]**. They are proposals for the Operator and the Architect.

---

## 0. The rule I applied

Wayfinder states its own scope. I measured each Core doc against that scope, not against a general idea of "architecture".

- **Wayfinder holds the intended architecture:** quality attributes, invariants, guarantees and design direction (Wayfinder ADR-0003 §1) **[V]**.
- **Wayfinder does not hold descriptions of existing implementations.** "Historical observations and implementation evidence … are kept in investigation records or the relevant component repositories" (ADR-0003 §2) **[V]**.
- **Consequence [I]:** Core's historical reports and records do not move to Wayfinder by default. They stay in Core's archive, or go to the component that owns them. Wayfinder cites them by pinned SHA, and already does this for `docs/reports/architecture-recovery-assessment/2026-11-28` @ `b77416b` (`architecture/observed-implementation.md:21-46`) **[V]**. A pinned link survives a deletion in Core.
- **Governance machinery is Charter's.** Core 4.0.0 deleted `src/charter` and `src/glossary` (CLAUDE.md "Governance is consumed"; Wayfinder ADR-0007) **[V]**. Doctrine and Charter design records therefore belong to `spec-kitty-charter` or `open-packs`, not to Wayfinder. Wayfinder holds only the governance direction, in ADR-0007 and `architecture/domain/charter-domain.md`.

So "not Core" has three destinations: **Wayfinder** (direction), **another component repository** (Charter, Open Packs, Events), and **Core's archive** (history). The fourth outcome is **remove**.

## 0.1 Overlap with work in flight (not duplicated here)

- **#8576 SaaS residue** (PR `claude/core-saas-residue-cleanup`) **[V]:**
  - edits about 30 current docs, including `context/product-lines.md`, `context/team-kitty.md`, `architecture/vision/README.md`, `architecture/00_landscape`, `diagrams/01_context` and `diagrams/02_containers`;
  - leaves ADRs, reports, archive, plans and changelog untouched;
  - flags an open Operator call: does "Team Kitty as Read API consumer" (`charter.md:482`, `product-lines.md`, container diagrams) count as retired?

  This report sequences after #8576 and reuses that open call; it does not repeat it.
- **#8569 Ghost Protocol** **[V]:** retires `orchestrator-api` and supersedes ADR 4.x `2026-10-07-2` with a new Core ADR. That ADR is about Core's own implementation, so it stays in Core and is not inventoried here.
- **#8574** regenerates `docs-retrieval-index.yaml` and `page-inventory.yaml` **[V]**. Every PR below has to do the same (see §4).

---

## 1–2. Inventory with recommendation per item

R = recommendation: **REMOVE** (superseded by Wayfinder), **→WF** (basis for a Wayfinder page), **→COMP** (belongs to another component repository), **ARCHIVE** (move under `docs/archive/`, history only), **KEEP** (Core's own implementation, CLI or contract).

### A. Vision, goals and roadmap

| Path | What it is [V] | Why misplaced [I] | R | Target / what to carry |
|---|---|---|---|---|
| `docs/architecture/vision/README.md` | "Architecture Vision (living)": forward intent for Spec Kitty | Forward architectural intent is Wayfinder's scope (ADR-0003 §1) | **REMOVE** after one check | Superseded by WF `context/vision.md` + `plans/strategic-direction.md`. Check first that nothing in it is absent from WF; I found nothing that is **[I]**. Leave a redirect stub that points at Wayfinder. |
| `docs/architecture/vision/README-1.x.md`, `README-2.x.md`, `README-3.x.md` | Per-era vision records (3.x "closed with the 3.2.7 release") | History, no current role | **ARCHIVE** | `docs/archive/architecture/vision/` |
| `docs/plans/4-x-executive-overview.md` | 4.x summary for decision owners, GA gate status | Release status for decision owners is ecosystem direction. Core's part is the release itself | **→WF**, then ARCHIVE in Core | WF `plans/roadmap.md` (the "current reality" section). Carry: the GA-gate legs and the RC delivery list, reconciled with WF ADR-0011 §5 ("4.0.0 is the Core CLI release"). |
| `docs/plans/4-0-0-milestone-roadmap.md` | 4.0.0 roadmap: release posture, gates, spine, risks | Mixed. The ecosystem spine (Charter, Events, product composition) is WF's; Core's release checklist is Core's | **Split**: →WF for the spine, KEEP a slim Core release-gate page | WF `plans/roadmap.md` already holds the order of work towards Charter. Carry the dependency spine and risks. Core keeps only the GA exit criteria that `RELEASE_CHECKLIST.md` executes. |
| `docs/plans/3-2-x-milestone-roadmap.md` | Prior-cycle roadmap | History | **ARCHIVE** | — |
| `docs/plans/README.md` (with `changelog/release-goals`) | Plans hub, "durable domain throughlines" | The hub stays as long as plans remain | **KEEP** (rewrite after B/C moves) | — |

### B. Product lines

| Path | What it is [V] | Why misplaced [I] | R | Target |
|---|---|---|---|---|
| `docs/context/product-lines.md` | Glossary of "Spec Kitty Inc." product lines: Build Kitty, Brain Kitty, Team Kitty (`updated 2026-11-13`) | Commercial and ecosystem composition, not Core vocabulary. Stale too: Brain Kitty says "the Python charter stays in core until it is retired", but 4.0.0 deleted it | **REMOVE** from Core (no WF equivalent: Operator decision on whether WF wants one) | See conflicts in §3. WF ADR-0011 §1–2 (four logical responsibilities; the repository's two roles) is the nearest intended view. |
| `docs/context/team-kitty.md` | What left open-core in #6164; "sync" is a dead word | Two parts. The *vocabulary guard* ("never design against sync") is Core-agent guidance; the product framing is not | **KEEP, slimmed** after #8576 | Keep the residue-vocabulary guard. Drop the product-line framing with `product-lines.md`. CLAUDE.md and AGENTS.md link here. |

### C. Ecosystem and cross-component design

| Path | What it is [V] | Why misplaced [I] | R | Target |
|---|---|---|---|---|
| `docs/architecture/00_landscape/README.md` | C4 L0 landscape: domain containers and the packages implementing them (dated 2026-03-04, refreshed 2026-09-06) | Landscape-level containers are ecosystem architecture. The "packages implementing them" part is a derived view of Core | **Split**: REMOVE the landscape; KEEP a Core package map | WF `architecture/logical-architecture.md` (ten responsibilities) supersedes the landscape. Core keeps its package/layer view, which CLAUDE.md "Modularity SSOT" already calls a derived view of the enforced pair. |
| `docs/architecture/diagrams/01_context/`, `02_containers/` | Living C4 L1/L2, "including the charter read-service transition" | System context across Charter, Events and consumers is ecosystem design | **→WF** (as a candidate view), then REMOVE in Core | WF `architecture/` has no C4-style context view. Propose `architecture/system-context.md` as a candidate view (ADR-0003 §1 allows "other appropriate representations"). Carry only actors and boundaries, re-expressed against the ten responsibilities, not packages. |
| `docs/architecture/diagrams/03_components/` | C4 L3 components | Core's own components | **KEEP** | — |
| `docs/architecture/event-ledger-writers-and-readers.md` | Current-state map of the event logs; "frozen in core; corrections in spec-kitty-events (ADR D-1)" (CLAUDE.md) | By its own rule its owner is spec-kitty-events | **→COMP** (spec-kitty-events), leave a pointer | Pinned by `tests/architectural/test_status_path_ordering_claims.py` and `test_no_dead_src_path_literals.py`, and named by CLAUDE.md, AGENTS.md and the charter (see §4). |
| `docs/plans/events-domain-move/` (2 files) | Inventory and runbook for moving the Java services to spec-kitty-events | Done work; Events-side | **ARCHIVE** | — |
| `docs/plans/domains/` (`api-dashboard-`, `doctrine-charter-`, `packs-extraction-domain-plan.md`) | "Durable domain throughlines" across components | Cross-component direction | **→WF** for any open direction, then ARCHIVE | WF `plans/open-decisions.md` and `plans/roadmap.md`. Most content predates ADR-0007/0011 and is overtaken **[I]**. |
| `docs/plans/agent-moment-delivery-4216.md` | Team-scoped peer-activity delivery "shared by CLI and MCP" | Hosted/multiplayer design; MCP being archived (#8569) | **ARCHIVE** | — |
| `docs/architecture/charter-backend-service-future.md` | Charter service backlog design; banner "Retired in 4.0.0" | Charter's design | **ARCHIVE** (or →COMP Charter) | — |
| `docs/architecture/host-surface-parity.md` | Host-surface parity matrix; retired banner | — | **ARCHIVE** | — |
| `docs/architecture/launch-readiness-future.md` | Redirect stub to the archive (sync-era) | Stub | **REMOVE** once a redirect exists in `site/moves.yaml` | — |

### D. Governance and doctrine design (Charter/Open Packs territory; Core deleted the machinery)

All of these carry a "Retired in Spec Kitty 4.0.0" banner or `doc_status: deprecated` **[V]** (grep of `docs/architecture`, `context`, `guides`, `development`, `migrations`, `api`, `plans`):

- `architecture/06_unified_charter_bundle.md`
- `activation-ledger-and-charter-contract.md`
- `charter-pack-usage-journey.md`
- `charter-synthesis-drg.md`
- `doctrine-kinds.md`
- `doctrine-relationships.md`
- `org-doctrine-layer.md`
- `mission-type-resolution.md`
- `governed-profile-invocation.md`
- `profile-load-reliability.md`
- `spdd-reasons.md`
- `retrospective-learning-loop.md`
- `context/charter-overview.md`
- `context/governance-files.md`

Without a banner, but the same subject **[V]**:

- `context/charter.md` (834 lines, "Doctrine domain model and artifact taxonomy")
- `context/governance.md`
- `context/glossary-conventions.md`
- `context/contextive-glossaries.md`
- `context/practices-principles.md` ("glossary-semantic-integrity execution")
- `architecture/calibration/` (DRG context-resolution calibration)
- `plans/doctrine/` (incl. JSON corpora and a `_reproduce_matrix_findings.py`)
- `plans/charter-resolution/`
- `plans/glossary-doctrine-overhaul-program.md`

| Group | R | Why [I] |
|---|---|---|
| Retired-banner architecture pages | **ARCHIVE**, and offer the useful ones to **→COMP** (spec-kitty-charter / open-packs) | They describe deleted Core code. Their concepts (DRG, kinds, activation ledger) are Charter's to document. Wayfinder holds only the direction: ADR-0007 and `architecture/domain/charter-domain.md`. |
| `context/charter.md`, `context/governance.md` | **KEEP, cut down** to the terms Core still uses (Charter provider, `charter-service.json`, `CHARTER_*` states). The doctrine taxonomy is not Core's. | They are pinned by 5 tests (§4), so this is a rewrite, not a deletion. |
| Glossary-pipeline context pages (`glossary-conventions`, `contextive-glossaries`, `practices-principles`) | **ARCHIVE** | `src/glossary` deleted in 4.0.0 |
| `plans/doctrine/`, `plans/charter-resolution/`, `plans/glossary-doctrine-overhaul-program.md`, `architecture/calibration/` | **ARCHIVE** | The defect clusters and programmes targeted deleted code |
| Retired-banner guides (`guides/how-to/governance/*`, `guides/tutorials/charter-governed-workflow.md`, `development/how-to/create-a-doctrine-artifact.md`, `create-a-pack-skill.md`, `enable-the-internal-pack.md`, `sync-packs.md`, `api/charter-commands.md`, `guides/how-to/monitoring/use-dashboard.md`) | **ARCHIVE**, except `connect-to-a-charter-service.md` (KEEP) | User guidance for removed commands. Core's 4.0 user path is `upgrade-to-4-0.md` plus the connect guide. (Strictly "Core docs about removed Core features", listed for completeness.) |

### E. Historical records and reports

| Path | What it is [V] | R | Note [I] |
|---|---|---|---|
| `docs/reports/wayfinder-reconnaissance/2026-11-28/` (1,806 files) | Pre-registration, dispatch, dialectic, evaluation and report of the reconnaissance that founded Wayfinder | **→WF** as an investigation record (`research/wayfinder-reconnaissance-2026-11/`), or ARCHIVE in Core | This one is Wayfinder's own founding evidence, and ADR-0003 §2 allows "investigation records". Wayfinder's `research/` holds peers (`founding-solution-architecture/`, `cartography/`). **Operator/Architect decision:** WF may prefer a pinned citation over 1,806 files. |
| `docs/reports/architecture-recovery-assessment/` (199) | 2026-11-28 recovery assessment, cited by WF at `b77416b` | **ARCHIVE** in Core (stay) | Cited by pinned SHA, so a move does not break WF. It is implementation evidence, which ADR-0003 §2 keeps out of WF. |
| `docs/reports/dead-code-review/` (16), `test-sanitation/` (82), `tracer-friction-recon/` (26) | Core-internal investigations | **KEEP** (already history, already excluded from the site) | Core implementation evidence |
| `docs/archive/` (231) | Existing archive | **KEEP** | Excluded from the site (`EXCLUDED_FOLDERS`) |
| `docs/convergence/` (4) | Convergence port maps | **KEEP `interim-ci-producer.md`** (test input), ARCHIVE the other three | `tests/release/test_release_ci_ownership.py:24` parses `interim-ci-producer.md` **[V]** |
| `docs/plans/engineering-notes/`, `investigations/`, `refactor/`, `research/`, `testing/`, `user_journey/`, `code-quality/` | Core field reports and scoping notes | **KEEP** (Core implementation history) | ARCHIVE the dated ones that are closed. Not a Wayfinder concern. |
| `docs/architecture/assessments/code-as-a-crime-scene-overview.md` | CaaCS technique + the 2026-05 run on Core | **KEEP** (or →COMP open-packs for the technique) | WF has `research/crime-scene/` (39 files), a later run, so no conflict |
| `docs/architecture/05_ownership_map.md` | `doc_status: superseded`, "historical narrative" | **ARCHIVE** | CLAUDE.md and AGENTS.md name it as "demoted", so update those lines |
| `docs/retrospective-learning-loop.md` | Redirect stub at the docs root | **REMOVE** with a moves-ledger entry | — |

### F. ADRs that are not about Core's own implementation

Core has 246 ADR files (1.x 13, 2.x 38, 3.x 139, 4.x 55, incl. READMEs) **[V]**. Most record Core's own implementation and **stay**. In the table below:

- *code refs* = files in `src tests scripts .github` that name the ADR;
- *root* = mentions in CLAUDE.md / AGENTS.md / charter;
- *docs* = non-ADR docs (incl. the two generated indexes);
- *ADR* = other ADRs naming it.

All counts are **[V]** (`git grep -l`). Full table: §6.

| Group | ADRs | R | Rationale [I] |
|---|---|---|---|
| **F1. Hosted / SaaS / tracker / auth / sync** (all Superseded or Proposed) | 2.x `01-27-11` dual-repository, `01-27-12` SaaS branch strategy, `02-11-1` docker sandbox (P), `02-11-3` Entire checkpoint import (P), `02-11-5` tracker connector (P), `02-27-1/2/3` tracker/SaaS; 3.x `04-04-1`, `04-06-2`, `04-06-3`, `04-09-2`, `04-11-1`, `04-19-1`, `04-21-1`, `04-26-2`, `05-18-2`, `06-30-1`, `08-09-1`, `09-26-3`, `06-07-2` session presence (P); 4.x `10-06-1` Team Kitty hidden unless drain, `12-17-1` tracker retired (P) | **ARCHIVE** (move to `docs/archive/adr/`). Do not delete. | They record why Core *removed* these surfaces. Two gates pin them, so move or retire those gates in the same PR (§4). The code itself lives in `spec-kitty/event-router` (#6164). |
| **F2. Doctrine / Charter / glossary / packs design** | 2.x `02-23-1`, `02-23-2`, `03-25-1`; 3.x `04-08-4`, `04-15-2`, `04-17-1/2`, `04-22-5`, `05-12-2` (P), `05-16-1`, `05-18-1`, `05-24-1/2/3`, `07-15-1` (P), `07-18-1` (P), `07-21-1/2`, `07-22-1`, `07-26-1/2/3`, `07-28-1`, `08-02-1`, `08-13-2/3/4/5/6`, `08-16-1/2/3`, `09-21-1`, `09-27-1`, `09-29-1` catalog-languages; 4.x `10-03-1`, `10-05-3`, `10-06-2`, `10-11-2`, `10-12-2` (Sup), `10-16-1`, `10-19-1`, `10-31-1` charter-write-budget | **→COMP** (spec-kitty-charter / open-packs) **or ARCHIVE** in Core: **Operator decision** | They decide behaviour of code Core no longer has. Wayfinder ADR-0007 supersedes them as direction. Whether Charter wants them as its own history is Charter's call. Only `10-11-2` and a few converter/link-fixer fixtures pin them (§6). |
| **F3. Events domain and services** | 4.x `10-13-2` event ledger publication seam, `10-14-1` one canonical event writer, `10-22-1` Java write service, `10-27-1` write-service protocol, `10-29-1` events domain lives in spec-kitty-events | **→COMP** (spec-kitty-events) for `10-22-1`, `10-27-1`; **KEEP** `10-29-1` (it decides what Core pins and fetches) and `10-13-2`/`10-14-1` until Core's writer path is settled | Wayfinder ADR-0008 ("operational coordination decides transitions and Events records them") and ADR-0004 hold the direction. WF ADR-0011 §5: "Integration with the independently deployed Events services is successor work and does not gate 4.0.0." **Conflict to note** (§3). |
| **F4. Ecosystem composition** | 3.x `09-06-1` convergence retirement and client-repo inversion; 4.x `10-01-2` Mission Status Read API and dashboard extraction; `10-15-1` QA and Core share acceptance scenarios (P); `10-13-1` acceptance scenarios link to promises | **KEEP** `10-01-2`, `10-13-1` (Core produces the API and owns the scenario contract); **ARCHIVE** `09-06-1`; `10-15-1` → **→WF** as a question for `open-decisions.md` | `10-01-2` is named by CLAUDE.md and the charter. Its *consumer* framing (Team Kitty) is the #8576 open call. |
| **F5. Docs-site and process** | 2.x `02-23-3` versioned docs site without hosted platform scope; 4.x `10-31-1` doc-kitty docsite (P) | `02-23-3` **ARCHIVE**; `10-31-1` **KEEP** | `10-31-1` governs Core's own docs build |

Everything else stays in Core: lanes, status, consolidation, migrations, identity, topology, CI, distribution (`12-15-1`) and the rest **[I]**.

---

## 3. Wayfinder candidates and conflicts

Wayfinder is the intended architecture; Core is evidence (ADR-0004). Where they differ, the Core page is the one to correct or retire.

| Core source | Wayfinder match | Conflict / gap [V unless marked] | Suggested Wayfinder action [I] |
|---|---|---|---|
| `context/product-lines.md` | None for Build/Brain/Team Kitty. WF uses "product line" in another sense: "one evolving product line" = release line (ADR-0007 §4; `plans/roadmap.md:71,154,359`) | **Term clash.** Core's "product line" is a commercial line; WF's is a release lineage. WF `plans/open-decisions.md:1424` (Q-3) questions placing the pack composer under Team Kitty; `:2961` cites "the governance authority of the Brain Kitty product line" as wording to replace. | Do not import the Inc. product-line vocabulary. If WF needs a name for commercial offerings, add a glossary entry that separates it from "product line (release)". The Operator decides whether those names still exist at all (ties to the #8576 open call). |
| `plans/4-x-executive-overview.md`, `plans/4-0-0-milestone-roadmap.md` | `plans/roadmap.md`, `plans/strategic-direction.md`, ADR-0011 §5 | Core frames GA around Legacy closure and Charter qualification (#8410). WF ADR-0011 is `doc_status: draft` (Proposed) and states the 4.0.0 boundary. Overlap; the wording differs on whether Events gates GA **[I]**. | Reconcile once into WF `plans/roadmap.md` ("current reality"). Core keeps only executable release gates. |
| `architecture/diagrams/01_context`, `02_containers`, `00_landscape` | `architecture/logical-architecture.md`, ADR-0011 §1–2 | Core's containers are packages and repositories. WF says responsibilities "are not repositories or components" (`docs/README.md`). The views are incompatible. | New candidate view `architecture/system-context.md` with actors and boundaries only, or none. The Architect decides whether a C4 context view is wanted. |
| `architecture/event-ledger-writers-and-readers.md`; F3 ADRs | ADR-0008; `research/operation-event-horizon/`; `context/architect-rulings-2026-12-25-events-*` | Core ADR `10-22-1` makes the Java write service *the canonical writer*. WF ADR-0011 §5 makes Events integration successor work. CLAUDE.md says the write-service pin is "still pending" **[V]**. Not contradictory, but Core reads as if the cut-over is decided and imminent **[I]**. | None in WF. Core should mark `10-22-1` and `10-27-1` as Events-owned and successor work. |
| `context/vision`-type content in `architecture/vision/README.md` | `context/vision.md` | WF: "domain-agnostic system for coordinating and executing work". Core's vision is software-delivery-centric **[I]**. | None. Remove Core's page. |
| `docs/reports/wayfinder-reconnaissance/` | `research/` peers; `context/founding-sources.md` | Not in WF **[V]** (no match for `wayfinder-reconnaissance` in WF `docs/` outside its own changelog) | Add to `context/founding-sources.md` as a pinned citation, or import as `research/wayfinder-reconnaissance-2026-11/`. |
| `context/spec-driven.md` (SDD methodology) | `context/methodology.md` (OCDD) | WF's principal methodology is OCDD; SDD is Core's method (CLAUDE.md intro) **[V]** | No conflict. **KEEP** in Core: it describes what the CLI enforces. |
| `context/audience/` | WF `context/audience/` | Different persona sets: Core's 11 profiles drive doc frontmatter (`test_audience_resolves.py`); WF has 4 | No conflict. **KEEP** both. |
| `plans/domains/*`, `plans/events-domain-move/` | `plans/open-decisions.md`, `plans/charter-integration-dependencies.md` | Pre-ADR-0007 direction; probably overtaken **[I]** | Check for open questions not yet in `open-decisions.md`; carry only those. |

---

## 4. Consequences

### 4.1 Gates and tests that pin doc paths [V]

| What moves | Pinned by | Effect |
|---|---|---|
| F1 SaaS/hosted ADRs | `tests/architectural/test_adr_hygiene_6164_retirement.py`, `test_adr_hygiene_convergence_retirement.py` (they assert `status: Superseded` + `superseded_by` on those files) | Archiving breaks both gates. Retire or repoint them in the same PR; their purpose ("the docs site must not show these as live") is met by archiving, since `archive` is outside the site. |
| ADR fixtures | `tests/docs/test_adr_converter.py` (`04-09-2`, `04-19-1`, `05-18-2`, `04-15-2`, `05-18-1`), `test_bulk_ref_rewrite.py` (`05-16-1`), `test_relative_link_fixer.py` (`08-02-1`), `test_context_glossary_contract_scenario_and_pack_level.py` (`10-11-2`), `tests/docs/fixtures/changelog_unreleased_*` (`09-26-3`) | Check each: some are string fixtures, not path reads. |
| Immutable corpus | `tests/docs/test_immutable_bodies.py` floor `_MIN_IMMUTABLE_FILES = 400` (comment: "about 700 today") | Archive moves keep files immutable (`archive/` is in `IMMUTABLE_PREFIXES`, `_dockitty_contract.py:121` **[V]**). Deletions and cross-repo moves count against the floor. |
| ADR census | `tests/docs/test_adr_content_invariance.py`, `test_freshen_adr_inventory.py`, `test_adr_readme_prose.py`, ADR era READMEs | ADRs moved out of `docs/adr/<era>/` leave the census; regenerate the era tables (#8574's tool). |
| Published routes | `site/url-baseline.txt` + append-only `site/moves.yaml` → `site/legacy-redirects.json` (`test_moves_ledger.py`, `test_redirect_spine.py`, `test_site_redirects.py`) | Every published page that moves or goes needs a `moves.yaml` entry. `archive`, `reports` and `convergence` are unpublished (`EXCLUDED_FOLDERS`, `_dockitty_contract.py:106`), so moves *within* them need none. A move to another repository needs a decision: an external redirect, or a stub page. |
| Link debt | `site/link-debt.json` + `test_site_link_gates.py` (only immutable pages may carry debt) | Editable pages that link to moved pages fail the link gate until updated. |
| `related:` edges | `tests/docs/test_related_validator.py` (`--strict`) | Frontmatter `related:` pointing at moved pages goes red. `product-lines.md` and `team-kitty.md` are cross-linked from several context pages and ADRs. |
| `context/charter.md` | `test_no_dead_doctrine_paths.py`, `test_docs_spelling_live.py`, `test_dockitty_contract.py`, `test_immutable_bodies.py`, `test_context_glossary_contract_scenario_and_pack_level.py`, `tests/fixtures/charter_pack_cutover/retired_identifiers.yaml` | A rewrite, not a removal |
| `event-ledger-writers-and-readers.md` | `tests/architectural/test_status_path_ordering_claims.py`, `test_no_dead_src_path_literals.py`, `data/removed_tests.json` | Keep a stub at the path or update these tests |
| `architecture/00_landscape`, `diagrams/` | `tests/architectural/test_layer_rules.py` (00_landscape), `test_status_path_ordering_claims.py` (diagrams) | — |
| `docs/convergence/interim-ci-producer.md` | `tests/release/test_release_ci_ownership.py:24`, `.github/workflows/packs.yml` | KEEP at its path |
| Generated indexes | `docs/development/docs-retrieval-index.yaml`, `page-inventory.yaml` (`test_docs_index_freshness.py`, `test_inventory_lockfile.py`, `tests/ci/test_regen_docs_index.py`) | Regenerate in every PR. ADR 4.x `11-01-1` says PRs touch no shared generated files and land through a merge queue, so check how #8574 handles this before batching **[I]**. |
| Section registry | `docs/_meta/sections.yaml` (`test_site_scaffold.py`) | Unchanged unless a top-level folder disappears |
| Retired-surface ledger | `scripts/docs/retired_surface_landing.yaml` names `product-lines`, `team-kitty`, `00_landscape`, `diagrams`, `vision` | Update it with the moves |
| CI timings | `.github/ci-shard-timings.json` names `product-lines`, `team-kitty`, `charter.md` test ids | Incidental; regenerated |

### 4.2 Agent and governance files [V]

| File | Names |
|---|---|
| `CLAUDE.md`, `AGENTS.md` | `docs/context/team-kitty.md`; `docs/architecture/00_landscape`; `05_ownership_map.md`; `event-ledger-writers-and-readers.md`; ADRs `09-06-1`, `10-06-1`, `10-01-2`, `10-22-1`, `10-29-1`, `04-25-1`, `10-16-1` (direction notes "are history"), `10-03-1` |
| `.kittify/charter/charter.md` | `event-ledger-writers-and-readers.md`; `charter.md:482` names Team Kitty (#8576's open call) |
| `README.md` | none of the candidates |

Every PR below has to update CLAUDE.md and AGENTS.md in step. Both carry a "derived view" sentence that lists these pages.

### 4.3 ADR cross-references [V]

- F1 and F2 ADRs are linked from 1–16 other ADRs each (§6). ADR bodies are immutable (ADR 4.x `10-31-1` D-7), so links inside other ADRs cannot be edited. A move needs the redirect ledger (published routes) or a stub at the old path.
- **Recommendation [I]:** move whole groups, and record one redirect per file in `moves.yaml`. Do not edit the bodies.
- Highest fan-in:
  - `10-06-1` (16 ADRs, 21 docs);
  - `05-16-1` (13 ADRs);
  - `10-22-1` (10 ADRs, 29 docs);
  - `10-01-2` (12 ADRs, 35 docs; KEEP).

---

## 5. Suggested sequencing into reviewable PRs

Each PR is one coherent move. Each regenerates the indexes, adds `moves.yaml` entries and updates CLAUDE.md, AGENTS.md and the charter where named.

| # | PR | Depends on | Size [I] |
|---|---|---|---|
| 0 | **Decisions first** (§7): Operator and Architect answer D1–D5 | — | — |
| 1 | Wait for #8576 (SaaS residue) and #8569 (Ghost Protocol) to land. They edit the same context pages, ADR READMEs and the charter. | #8576, #8569 | — |
| 2 | **Archive the hosted/SaaS ADRs (F1)** + retire/repoint the two hygiene gates + `agent-moment-delivery-4216.md`, `host-surface-parity.md`, `launch-readiness-future.md` stub | 1, D2 | ~25 files moved, 2 tests |
| 3 | **Archive the retired governance pages (D)**: architecture pages with retired banners, glossary context pages, `plans/doctrine`, `plans/charter-resolution`, `plans/glossary-doctrine-overhaul-program.md`, `architecture/calibration`, retired guides. Cut `context/charter.md` and `governance.md` down to Core terms. | 1, D3 | ~40 files; `charter.md` rewrite pinned by 5 tests |
| 4 | **F2 ADRs**: archive in Core, or hand to Charter/Open Packs (by D3) | 3 | ~45 ADRs |
| 5 | **Remove product lines and vision**: `product-lines.md`, `architecture/vision/README.md` (stub to Wayfinder), archive era visions, slim `team-kitty.md`. Paired with a Wayfinder PR only if D1 asks for a glossary entry. | 1, D1 | small |
| 6 | **Ecosystem views**: remove `00_landscape` landscape level, `diagrams/01_context`, `02_containers`; keep `03_components` and a Core package map. Wayfinder PR for `architecture/system-context.md` if D4 says yes. | 5, D4 | small; 2 tests |
| 7 | **Roadmaps**: Wayfinder PR reconciling `plans/roadmap.md` with Core's 4.x overview and 4.0.0 spine; then a Core PR archiving `4-x-executive-overview.md` and `3-2-x-milestone-roadmap.md`, and slimming `4-0-0-milestone-roadmap.md` to release gates | D5 | medium (Wayfinder side) |
| 8 | **Events-owned docs**: `event-ledger-writers-and-readers.md` and ADRs `10-22-1`, `10-27-1` to spec-kitty-events (stub plus redirect in Core), `events-domain-move/` archived | D3 (same pattern) | small; 3 tests |
| 9 | **Records**: `wayfinder-reconnaissance` to Wayfinder `research/` or a pinned citation (D2); archive `05_ownership_map.md`, three convergence maps, `plans/domains/`, the docs-root stub | — | 1,806 files if imported |

PRs 2, 3 and 5 are independent once 1 has landed, and can go in parallel.

---

## 6. ADR reference counts (full) [V]

Format: `id | status | code refs | root refs | non-ADR docs refs | ADR refs`. "docs" includes the two generated indexes and ADR era READMEs, so it overstates live prose links by about 2–3.

```
2026-01-27-11-dual-repository-pattern|Superseded|1|0|11|1
2026-01-27-12-two-branch-strategy-for-saas-transformation|Superseded|1|0|9|2
2026-02-11-1-docker-sandboxed-agent-execution|Proposed|0|0|9|0
2026-02-11-3-entire-checkpoint-import-interoperability|Proposed|0|0|6|0
2026-02-11-5-task-tracker-agnostic-connector-architecture|Proposed|0|0|6|1
2026-02-27-1-cli-tracker-surface-gated-by-saas-sync-flag|Superseded|1|0|6|2
2026-02-27-2-host-owned-tracker-persistence-boundary|Superseded|0|0|12|5
2026-02-27-3-saas-tracker-integration-via-existing-connectors-journey|Superseded|1|0|6|2
2026-02-23-1-doctrine-artifact-governance-model|Accepted|0|0|12|0
2026-02-23-2-living-glossary-context-and-curation-model|Accepted|0|0|10|0
2026-03-25-1-glossary-type-ownership|Accepted|0|0|14|0
2026-04-06-2-connector-auth-binding-separation|Superseded|1|0|7|4
2026-04-06-3-github-app-installation-authority|Superseded|1|0|7|2
2026-04-04-1-tracker-binding-context-is-discovered-not-user-supplied|Superseded|1|0|10|4
2026-04-09-2-cli-saas-auth-is-browser-mediated-oauth-not-password|Superseded|1|0|6|3
2026-04-11-1-saas-rollout-and-readiness|Superseded|1|0|6|2
2026-04-19-1-cli-auth-uses-encrypted-file-only-session-storage|Superseded|2|0|7|5
2026-04-21-1-private-teamspace-and-repository-sharing-boundary|Superseded|1|0|7|2
2026-04-26-2-auth-transport-boundary|Superseded|1|0|10|3
2026-05-18-2-delete-specify-cli-auth-transport|Superseded|2|0|8|2
2026-06-30-1-sync-daemon-identity-and-cleanup-classification|Superseded|1|0|7|2
2026-08-09-1-project-sync-store-boundary|Superseded|1|0|5|2
2026-09-26-3-hosted-interaction-opt-in|Superseded|3|0|12|4
2026-06-07-2-session-presence-multi-harness-architecture|Proposed|0|0|9|1
2026-04-08-4-charter-doctrine-not-init-time|Accepted|0|0|6|1
2026-04-15-2-explicit-empty-charter-selections-remain-empty|Accepted|1|0|6|1
2026-04-17-1-charter-synthesizer-adapter-seam|Accepted|0|0|6|1
2026-04-17-2-charter-synthesizer-atomicity|Accepted|0|0|6|1
2026-04-22-5-glossary-chokepoint-p95-measurement|Accepted|0|0|6|1
2026-05-12-2-wp06-charter-encoding-chokepoint-PROPOSED|Proposed|0|0|6|1
2026-05-16-1-doctrine-layer-merge-semantics|Accepted|1|0|19|13
2026-05-18-1-monorepo-charter-scope|Accepted|1|0|8|1
2026-05-24-1-charter-freshness-ux-contract|Accepted|0|0|7|3
2026-05-24-2-pack-augmentation-vocabulary|Accepted|0|0|6|4
2026-05-24-3-shipped-to-built-in-cutover|Accepted|0|0|13|4
2026-07-15-1-doctrine-offers-charter-activates-runtime-consumes|Proposed|0|0|17|5
2026-07-18-1-charter-yaml-authoring-authority-and-extractor-retirement|Proposed|0|0|20|4
2026-07-21-1-in-tension-with-drg-edge|Superseded|0|0|11|3
2026-07-21-2-glossary-first-order-doctrine-artefact|Accepted|0|0|9|2
2026-07-22-1-gate-binding-content-vs-relationship|Accepted|0|0|6|3
2026-07-26-1-drg-edges-are-the-canonical-relationship-authority|Accepted|0|0|11|5
2026-07-26-2-doctrine-artefact-pack-layout-convention|Accepted|0|0|14|3
2026-07-26-3-impacts-edge-subsumes-in-tension-with|Accepted|0|0|13|3
2026-07-28-1-progressive-disclosure-of-doctrine-context|Accepted|0|0|12|1
2026-08-02-1-charter-wheel-assessment|Accepted|1|0|32|3
2026-08-13-2-gates-are-declarative-asset-backed-doctrine-artefacts|Accepted|0|0|5|5
2026-08-13-3-gate-execution-targets-through-kernel-surface-selector|Proposed|0|0|7|2
2026-08-13-4-executable-doctrine-runs-only-from-trusted-publishers|Accepted|0|0|5|3
2026-08-13-5-local-daemon-amortizes-doctrine-parse-and-caches-gate-verdicts|Proposed|0|0|8|1
2026-08-13-6-gate-outcomes-carry-severity-operator-strategy-decides-effect|Accepted|0|0|5|3
2026-08-16-1-pack-metadata-manifest-unification|Accepted|0|0|5|5
2026-08-16-2-open-packs-is-source-of-truth-for-built-in-doctrine|Accepted|0|0|25|3
2026-08-16-3-spec-kitty-internal-is-a-public-org-pack-not-force-shipped|Accepted|0|0|12|4
2026-09-21-1-kebab-canonical-doctrine-artifact-slug|Accepted|0|0|5|1
2026-09-27-1-pack-skills-share-commands-through-charter-packs|Accepted|0|0|7|1
2026-09-29-1-catalog-languages-states-and-reserved-unknown|Accepted|0|0|9|1
2026-09-06-1-convergence-retirement-and-client-repo-inversion|Accepted|1|1|24|5
2026-10-03-1-charter-read-write-service-strangler|Accepted|0|0|30|6
2026-10-05-3-org-packs-ship-their-builtin-override-sanction|Accepted|0|0|5|1
2026-10-06-1-team-kitty-surfaces-are-hidden-unless-drain-is-on|Accepted|1|1|21|16
2026-10-06-2-charter-offering-active-charter-and-activation-presets|Accepted|0|0|7|2
2026-10-11-2-a-pack-declares-its-level-in-pack-yaml|Accepted|1|0|7|1
2026-10-12-2-charter-extraction-to-its-own-repository|Superseded|0|0|42|4
2026-10-16-1-extract-charter-offering-first-activation-rework-post-ga|Accepted|0|0|30|4
2026-10-19-1-activation-ledger-persists-deactivation|Accepted|0|0|43|5
2026-10-31-1-charter-write-budget-for-repository-scale-projects|Accepted|0|0|8|1
2026-10-14-1-event-native-core-one-canonical-event-writer|Accepted|0|0|22|6
2026-10-13-2-the-event-ledger-is-the-publication-seam-default-on-with-local-retention|Accepted|0|0|22|6
2026-10-22-1-the-java-write-service-is-the-canonical-event-writer|Accepted|0|1|29|10
2026-10-27-1-the-write-service-protocol-is-loopback-http-with-a-bearer-token|Accepted|0|0|14|5
2026-10-29-1-the-events-domain-and-its-java-services-live-in-spec-kitty-events|Accepted|0|1|29|8
2026-10-01-2-mission-status-read-api-and-dashboard-extraction|Accepted|0|1|35|12
2026-10-15-1-qa-and-core-share-the-acceptance-scenarios-and-absorb-engineering-tests-through-a-ledger|Proposed|1|0|12|2
2026-10-13-1-acceptance-scenarios-link-to-promises-by-identifier-only|Accepted|0|0|11|2
```

Code refs, by file **[V]**:

- `test_adr_hygiene_6164_retirement.py`: `01-27-11`, `01-27-12`, `02-27-3`, `04-06-2`, `04-06-3`, `04-04-1`, `04-19-1`, `04-21-1`, `04-26-2`, `05-18-2`, `09-26-3`, `10-06-1`.
- `test_adr_hygiene_convergence_retirement.py`: `02-27-1`, `04-11-1`, `06-30-1`, `08-09-1`, `09-06-1`.
- Others: `test_adr_converter.py`, `test_bulk_ref_rewrite.py`, `test_relative_link_fixer.py`, `test_context_glossary_contract_scenario_and_pack_level.py`, `tests/scenarios/README.md` (`10-15-1`).

Not covered: the 2.x/3.x Core-implementation ADRs I classed as KEEP were triaged by title and status only. I did not read their bodies.

---

## 7. Decisions needed (raised to the Operator through AskUserQuestion)

- **D1.** Are the "Spec Kitty Inc." product lines (Build / Brain / Team Kitty) still names anyone uses? If yes, who documents them? (They are not Wayfinder's "product line".) This ties to #8576's open call on Team Kitty.
- **D2.** Historical records about Core (F1 ADRs, `reports/`): archive inside Core (my recommendation), or delete? And does Wayfinder want `wayfinder-reconnaissance` imported, or only cited by SHA?
- **D3.** Governance/doctrine and Events-owned design records (F2, F3): archive in Core, or offer to spec-kitty-charter / open-packs / spec-kitty-events as their history?
- **D4.** (Architect) Does Wayfinder want a system-context view seeded from Core's C4 L1/L2, or none?
- **D5.** (Architect) Reconcile Core's 4.x overview and roadmap into Wayfinder `plans/roadmap.md`, or let Core's roadmap pages simply be archived?

## 8. Limits

- I classified about 1,245 Markdown files by folder, title, frontmatter (`doc_status`, `description`) and retired banners. I read in full only `product-lines.md`, the hub pages and the gate docstrings quoted here.
- Reference counts are file counts from `git grep -l`. They are not link-validity checks.
- I did not run the docs gates. The effects in §4.1 come from the tests' docstrings and greps, not from running them.
- Wayfinder pages cited are mostly `doc_status: draft`. Accepted status is as `docs/README.md` states it.
