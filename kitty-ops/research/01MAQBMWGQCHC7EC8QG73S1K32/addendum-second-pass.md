# Addendum: second pass, Operator rulings applied

**What this is.** The second pass of Op `01MAQBMWGQCHC7EC8QG73S1K32`, recorded as Op `01MAQCH0V0HWXM33WD1ACVA3W0`. It adds to, and partly replaces, [`core-docs-wayfinder-inventory.md`](./core-docs-wayfinder-inventory.md) (commit `9fb465be`).

- **What it replaces:** where the two disagree, this addendum wins. It supersedes the first report's "R" column, its §5 sequencing and its §7 questions.
- **What still stands:** the first report's inventory, evidence tables and ADR reference counts (§6).
- **Read at:** Core `main` @ `5b203a2e`; Wayfinder `main` @ `5d9493b`; #8576 head `a9a6647d`.
- **Changed:** nothing in Core or Wayfinder.

**Labels.** **[V]** marks what I checked first-hand. **[R]** marks what a Wayfinder record or a GitHub issue reports and I did not check independently. **[I]** marks an inference. Every disposition below is a proposal **[I]**.

**For Operation Curator:**
- §1 is the disposition table to act on.
- §2 is the gate analysis.
- §3 is the Residual Narrative Authority (RNA) evidence.
- §6 is the order.

---

## 0. Rulings applied (D1–D5, Operator, 25 Dec, relayed by the Root Dispatcher)

| | Ruling | Effect on the first report |
|---|---|---|
| D1 | Retire Build Kitty, Brain Kitty and Team Kitty as product classifications. The Open Kitty ecosystem catalogue replaces them. No replacement glossary. | `product-lines.md`: **Retire**. I could not locate the catalogue in Wayfinder, in Core or by an org code search **[V]**. Curator should cite it once it exists. |
| D2 | Preserve history through Git revisions, release tags and curated archival records. Cite the Wayfinder reconnaissance by SHA. No wholesale import. | Most historical material is **Retire from the active tree, Git-preserved** (§4). Curated archival is limited to a short list. |
| D3 | Offer useful intellectual content to the responsible maintainers. Do not transplant obsolete ADRs as active decisions. | Charter, Open Packs and Events items: **Retire** in Core, with an *offer* to the owner. Not Relocate. |
| D4 | A small, current C4-style context view for Wayfinder, from actors, responsibilities and boundaries. A proposed draft only. | §5. |
| D5 | Reconcile only the objectives that are genuinely outstanding. Retire obsolete roadmaps without carrying their gates forward. | §1-A and §5.2. |

Additional direction applied:
- Preservation does not need the active tree.
- SDD methodology belongs to Open Packs (§1-A).
- Events sequencing is reconciled with the 25 Dec rulings (§1-C, §3.1).

---

## 1. Revised dispositions

The five dispositions:
- **Retain:** legitimate component-local material.
- **Relocate:** to Wayfinder, or to the owning component (named).
- **Reconcile:** complements or challenges a Wayfinder record.
- **Preserve historically:** curated archival record in the active tree.
- **Retire:** remove from the active tree; Git history preserves it (cite the commit).

For brevity, "**Retire (Git)**" below means: remove from the active tree, with the retiring PR naming the last commit that held the file. `5b203a2e` serves as the citation anchor today.

### A. Vision, goals, roadmap and methodology

| Path | Disposition | Notes |
|---|---|---|
| `architecture/vision/README.md` | **Retire** | Superseded by WF `context/vision.md` and `plans/strategic-direction.md`. #8576 edits it but keeps it **[V]**. |
| `architecture/vision/README-1.x/2.x/3.x.md` | **Retire (Git)** | Era records. Release tags preserve them. |
| `plans/4-x-executive-overview.md` | **Reconcile → Retire** | Carry only the outstanding objectives (§5.2) into WF `plans/roadmap.md`. No GA gates are carried forward (D5). |
| `plans/4-0-0-milestone-roadmap.md` | **Reconcile → Retire** | Same. The release gate that remains executable is `RELEASE_CHECKLIST.md`, which is Retain. |
| `plans/3-2-x-milestone-roadmap.md` | **Retire (Git)** | Tag `v3.2.7` preserves it. |
| `context/spec-driven.md` | **Relocate → Open Packs** (methodology) **+ Retain** a short Core page on *executing* an authored SDD undertaking | See below. |
| `architecture/spec-driven-development.md`, `architecture/spec-kitty-mission-workflow.md` | **Retain**, rewritten as execution guidance | Same reasoning as `context/spec-driven.md`. |

**Why `context/spec-driven.md` changes from the first report.** I proposed to keep it; the Operator's direction corrects that.
- It states methodology: "Specifications don't serve code—code serves specifications", "intent-driven development", "Why SDD matters now" (`context/spec-driven.md:19-35`, `:131`) **[V]**. Under WF "Who owns what" (`logical-architecture.md:547-549`), Open Packs authors that material, and Core "executes work on supplied definitions" **[V]**.
- Its software-dev command walkthrough (`:171-260`) hard-codes one Mission Type. In 4.0.0 Core bundles no Mission Type (CLAUDE.md) **[V]**.
- Core legitimately keeps guidance on driving `specify`, `plan`, `tasks`, `implement` and `review` for an authored definition.
- An RNA concern about this page is in §3.4.

### B. Product lines and Team Kitty

| Path | Disposition | Notes |
|---|---|---|
| `context/product-lines.md` | **Retire** | After #8576 it still defines Build Kitty and Brain Kitty as canonical producer lines; only Team Kitty is marked retired (#8576 head `a9a6647d`) **[V]**. D1 retires all three. No moves row is needed if the page has a published ancestor (§2.4). |
| `context/team-kitty.md` | **Retain, slimmed**: the "sync is residue vocabulary" guard only | #8576 rewrites it **[V]**. The product framing goes under D1. |
| AGENTS.md (CLAUDE.md is a symlink to it **[V]**) "Team Kitty is Multiplayer Mode (consumer side)" section | **Retire** the product framing. **Retain** "the produce seam stays" and the residue vocabulary. | On `main`: 3 mentions of Team Kitty, Build Kitty, Brain Kitty or Multiplayer in AGENTS.md and 2 in the charter. After #8576: 1 each **[V]**. §3.2. |

### C. Ecosystem, cross-component and Events

The Events direction is reconciled with the 25 Dec rulings (§3.1).

| Path | Disposition | Notes |
|---|---|---|
| `architecture/00_landscape/README.md` | **Retire** the landscape level. **Retain** a Core package and layer map as a derived view of the enforced pair. | `tests/architectural/test_layer_rules.py` names the path **[V]**. |
| `architecture/diagrams/01_context`, `02_containers` | **Retire**. Replaced by the WF draft in §5.1 (D4). | `test_status_path_ordering_claims.py` names `diagrams` **[V]**. |
| `architecture/diagrams/03_components` | **Retain** | Core-local |
| `architecture/event-ledger-writers-and-readers.md` | **Retire** in Core, with an **offer to spec-kitty-events** (D3) | It is "frozen in core", and it describes a target that the 25 Dec rulings overtook (§3.1). As an active document it would mislead. Two architectural tests and the charter (`charter.md:433-434`) name it **[V]**. |
| ADR 4.x `10-22-1` (Java write service is the canonical writer), `10-27-1` (loopback HTTP + bearer) | **Retire** from Core's active ADRs, with an **offer to spec-kitty-events** | Events owns these contracts. "Recorder only" and "services only" (§3.1) narrow `10-22-1`. |
| ADR 4.x `10-29-1` (events domain and services live in spec-kitty-events) | **Retain** in Core and **Reconcile** with WF | It decides what Core pins. Its D-6 ("the CLI never launches the read service") is contradicted by the 25 Dec ruling (§3.1). It needs a Core amendment or a superseding ADR when S1b/S2b lands, not a doc move. |
| ADR 4.x `10-14-1` (one canonical event writer), `10-13-2` (event ledger as the publication seam) | **Reconcile** | WF ADR-0008 and the 25 Dec rulings now hold this direction. Core keeps only what binds its own code until the rebuild replaces it. |
| ADR 4.x `10-01-2` (Mission Status Read API and dashboard extraction) | **Reconcile** | Its consumer framing goes under D1. Its producer framing conflicts with "Core reads through the Events read service" (§3.1). |
| `plans/events-domain-move/`, `plans/domains/*`, `plans/agent-moment-delivery-4216.md` | **Retire (Git)** | Done or overtaken |
| ADR 3.x `09-06-1` (convergence retirement and client-repo inversion) | **Retire (Git)**. Its gate goes with it (§2.2). | It names `spec-kitty/zeitgeist` and `spec-kitty/saas` as authoritative upstreams **[V]**. Hosted is retired. |
| ADR 4.x `10-15-1` (QA and Core share the scenarios, Proposed) | **Reconcile** → a question for WF `plans/open-decisions.md` | — |

### D. Former governance, doctrine and glossary (D3)

| Group | Disposition | Notes |
|---|---|---|
| Retired-banner architecture pages (`06_unified_charter_bundle`, `activation-ledger-and-charter-contract`, `charter-pack-usage-journey`, `charter-synthesis-drg`, `doctrine-kinds`, `doctrine-relationships`, `org-doctrine-layer`, `mission-type-resolution`, `governed-profile-invocation`, `profile-load-reliability`, `spdd-reasons`, `retrospective-learning-loop`, `charter-backend-service-future`, `host-surface-parity`) and the retired-banner guides and how-tos | **Retire (Git)**, with an **offer** to spec-kitty-charter and open-packs | Explanatory value exists. The owners decide whether to curate it; Core does not (D3). |
| F2 ADRs (about 45 doctrine, charter, pack and glossary records) | **Retire (Git)** from Core's active ADRs, with an **offer** to the owners | They must not be transplanted as active decisions. WF ADR-0007 is the governing direction. |
| `context/charter.md`, `context/governance.md` | **Retain, cut down** to the provider terms Core uses (`charter-service.json`, `CHARTER_*`, the three situations) | Five tests name `charter.md` (first report §4.1) **[V]** |
| `context/glossary-conventions.md`, `contextive-glossaries.md`, `practices-principles.md`, `architecture/calibration/`, `plans/doctrine/`, `plans/charter-resolution/`, `plans/glossary-doctrine-overhaul-program.md` | **Retire (Git)** | `src/glossary` and the DRG were deleted in 4.0.0 |
| `.kittify/glossaries/spec_kitty_core.yaml` | **Question for the Operator** | Core reads none of `.kittify/glossaries/` (AGENTS.md) **[V]**, yet #8576 still edits it **[V]**. Either it has a consumer I did not find, or it is residue. |

### E. Hosted, SaaS and tracker ADRs (F1)

| Group | Disposition | Notes |
|---|---|---|
| About 22 superseded or proposed hosted, auth, sync and tracker ADRs (first report §2-F1) | **Retire (Git)** | #8576 removes `test_adr_hygiene_6164_retirement.py` **[V]**. Once these ADRs leave the active tree, the purpose of the remaining convergence gate falls away too (§2.2). |
| ADR 4.x `10-06-1` (Team Kitty surfaces hidden unless drain is on) | **Retire (Git)** | 16 ADRs and 21 docs link to it **[V]**. It needs one moves row (§2.4). |

### F. Records and reports (D2)

| Path | Disposition | Notes |
|---|---|---|
| `reports/wayfinder-reconnaissance/2026-11-28/` (1,806 files) | **Retire (Git)**, cited by SHA from WF `context/founding-sources.md` (D2) | No such citation exists in WF today **[V]**. Proposed citation: `open-kitty/spec-kitty@5b203a2e:docs/reports/wayfinder-reconnaissance/2026-11-28/`. |
| `reports/architecture-recovery-assessment/` | **Retire (Git)** | WF already cites it at `b77416b` (`architecture/observed-implementation.md:21-46`) **[V]** |
| `reports/dead-code-review/`, `test-sanitation/`, `tracer-friction-recon/` | **Retire (Git)** | Closed investigations. Their PRs and issues reference them. |
| `archive/` (231) | **Retire (Git)**, except the curated list in §4 | The site already excludes it **[V]** |
| `convergence/landing.md`, `charter-fetch.md`, `doctrine-drg.md` | **Retire (Git)** | — |
| `convergence/interim-ci-producer.md` | **Retain** while `tests/release/test_release_ci_ownership.py:24` parses it **[V]**. Relocate it beside the test if the folder goes. | It is test data, not docs |
| `plans/engineering-notes/`, `investigations/`, `refactor/`, `research/`, `testing/`, `user_journey/` | **Retire (Git)**, except open-issue scoping still cited by an open issue | — |
| `plans/code-quality/` | **Retain** while #1928 and #4304 are open **[V]** | — |
| `architecture/05_ownership_map.md` | **Retire (Git)** | AGENTS.md lines that call it "demoted" go with it |
| `architecture/launch-readiness-future.md`, `docs/retrospective-learning-loop.md` (stubs) | **Retire** | §2.4 |

### G. Unchanged: Retain

Everything else stays: Core's own ADRs on lanes, status, consolidation, migrations, identity, topology, CI, distribution and the docsite; `guides/`, `api/`, `migrations/`, `operations/`, `configuration/`, `development/`, `changelog/`. Ghost Protocol (#8569) handles the `orchestrator-api` ADR `10-07-2` **[V]**.

---

## 2. The documentation assurance mechanisms, challenged

For each mechanism: its actual consumer, the guarantee it gives, and whether that requirement continues.

### 2.1 Immutable-body test and its file-count floor

- **Mechanism:** `tests/docs/test_immutable_bodies.py`, `_MIN_IMMUTABLE_FILES = 400`.
- **Guarantee:** the doc-kitty frontmatter migration (`scripts/docs/dockitty_frontmatter_migration.py`, #6929) cannot change the body of a history file. The floor is a non-vacuity check, and the test also plants its own synthetic ADR, plan and mutated body (docstring) **[V]**.
- **Consumer:** the migration. No workflow, Makefile target or script runs it. Outside tests, only ADR 4.x `10-31-1` and the finished Mission `docsite-frontmatter-migration-01M6BRJK` name it **[V]**. The immutable corpus today is 888 files: adr 241, archive 229, changelog 172, reports 170, plans 76 **[V]**.
- **Does the requirement continue?**
  - The body-immutability guarantee matters only while a tool can rewrite history files. With the migration finished and uninvoked, the planted synthetic cases already give non-vacuity **[I]**.
  - The absolute floor guards no behaviour. It would refuse exactly the retirement D2 asks for: retiring archive and reports alone leaves 489, and retiring the F1 and F2 ADRs and the retired plans takes the corpus under 400 **[I, arithmetic]**.
- **Proposal:**
  - Drop the absolute floor and keep the planted cases.
  - Or retire the test with the migration script once the migration is declared done.
  - The rule "ADR bodies are immutable" (ADR `10-31-1` D-7) is a review norm. Git history already makes a body edit visible.

### 2.2 Historical ADR-hygiene gates

**`test_adr_hygiene_6164_retirement.py`** is removed by #8576 **[V]**. Nothing more to do.

**`test_adr_hygiene_convergence_retirement.py`** **[V]**
- **What it guarantees:** four retired-subsystem ADRs read `Superseded`. ADR `09-06-1` stays Accepted *and must record* that Core is "a CLIENT of the authoritative `spec-kitty/zeitgeist` + `spec-kitty/saas` repos" (lines 101-104 assert those strings). ADR `04-25-1` must stay Accepted.
- **Consumer:** readers of the docsite, who should not see a retired decision as live.
- **Does the requirement continue?** Partly.
  - The anti-misreading guarantee becomes moot once those ADRs leave the active tree (§1-E).
  - The assertion that the client-repo inversion stays Accepted is an obligation derived from a superseded decision. It is evidence of RNA (§3.3).
  - The `04-25-1` assertion protects a live decision. But the dependency-shape tests named in AGENTS.md (`test_shared_package_boundary.py`, `test_pyproject_shape.py`) already protect what that ADR decides. A status-string check adds nothing to them **[I]**.
- **Proposal:** retire the gate together with the F1 ADRs and `09-06-1`.

### 2.3 Dead-path gates

`test_no_dead_src_path_literals.py`, `test_dead_builtin_doc_paths.py`, `test_no_dead_doctrine_paths.py`, `retired_surface_gate.py` (run in `ci-router.yml` and the Makefile **[V]**), and `tests/fixtures/charter_pack_cutover/retired_identifiers.yaml`.

- **Guarantee:** live docs do not name deleted code or retired vocabulary.
- **Consumer:** human and agent readers of live docs.
- **Does the requirement continue?** Yes. It is the one mechanism here that directly counters RNA. Its own docstring records why: after the 2026-09-05 relocation, "eleven living docs kept pointing at the deleted tree for a year-class of reader confusion before anyone noticed" (`test_no_dead_src_path_literals.py:9-12`) **[V]**.
- **Proposal:** **Retain** the guarantee.
  - Once docs are retired rather than corrected, prune their path-specific allow entries. `scripts/docs/retired_surface_landing.yaml` names `product-lines`, `team-kitty`, `00_landscape`, `diagrams` and `vision` **[V]**.
  - When a mechanism hard-codes one historical path shape, prefer the general form (`src/...` resolution).

### 2.4 The `moves.yaml` redirects

`site/moves.yaml` (430 lines), `site/url-baseline.txt` (991 routes), `site_redirects.py` (run in `ci-router.yml`, `docs-pages.yml`, `docs-site-build.yml`) **[V]**.

- **Guarantee:** every route the *legacy* site published before the doc-kitty cutover keeps resolving. `docs-pages.yml` deploys `main` to GitHub Pages **[V]**.
- **Consumer:** external inbound links and bookmarks. Every candidate page in this report is in the baseline **[V]**.
- **Does the requirement continue?** Yes, while the site is published. But the mechanism asks less than the first report claimed:
  - Rule 4 of `site_redirects.py` already sends a route whose page is "unpublished (draft folder, draft status, excluded or archived folder)" to its nearest published ancestor (docstring lines 21-25) **[V]**.
  - A page moved under `archive/` therefore needs no moves row.
  - A *deleted* page whose baseline route has a published ancestor still needs one. Rule 5 covers only non-page files, and "any other route with no page and no move is refused" **[V]**.
- **Proposal:**
  - **Retain** the guarantee.
  - For Retire, write one moves row per deleted baseline route, pointing at the section hub.
  - Or extend rule 4 to deleted pages, so that retirement costs nothing. That is the simpler mechanism **[I]**.
  - Redirects to Wayfinder are not supported. Hub pages should link to Wayfinder in prose instead.

### 2.5 The `related:` validator

`scripts/docs/related_validator.py` **[V]**:
- It is report-only unless `--strict` is passed.
- No workflow or Makefile target runs it over the real tree. Only its self-test `tests/docs/test_related_validator.py` runs it.
- The "Mission B flips the `--strict` default" step it anticipates never happened.

- **Consumer:** none that blocks. The built site's links are checked by `dockitty-check-links --strict` through `site_link_gates.py` in `docs-site-build.yml` **[V]**. Whether that checks `related:` edges I did not verify **[I]**.
- **Correction to the first report:** I said "`related:` pointing at moved pages goes red". That is wrong: nothing in CI enforces it.
- **Proposal:** **Retire** the validator and its self-test. Or wire it in once, if `related:` edges have a consumer: the retrieval index might use them; I did not check.

### 2.6 Generated indexes

`docs-retrieval-index.yaml`, `page-inventory.yaml` (#8574) **[V]**.
- **Consumer:** `spec-kitty`'s docs query tooling (`test_docs_query_cli.py`) and the freshness gates.
- **Requirement continues.** Every retirement PR regenerates them.
- **Merge-queue note:** ADR 4.x `11-01-1` says PRs touch no shared generated files. Curator should follow #8574's pattern rather than regenerate in each PR **[I]**.

### 2.7 Summary

| Mechanism | Guarantee still needed? | Incumbent mechanism |
|---|---|---|
| Immutable floor | No; the planted cases suffice | Drop the floor, or retire with the migration |
| Convergence ADR-hygiene gate | No, once the ADRs are retired | Retire |
| Dead-path gates | Yes | Retain; prune path-specific entries |
| moves.yaml | Yes, for legacy routes | Retain; consider rule 4 for deleted pages |
| `related:` validator | Unclear consumer | Retire, or wire in once |
| Generated indexes | Yes | Retain; follow #8574 |

---

## 3. Residual Narrative Authority: evidence

Each item keeps three things apart: **observed influence** (it actually steered code, gates or agent guidance), **potential risk**, and **legitimate preservation**.

### 3.1 Events: Core enforces a read-path decision the Architect has overtaken

**Superseding direction [R, recorded in WF]:**
- Events is "a simple ledger: ledger checks only".
- "Services only" covers Core's writes and, as narrowed, its **reads**: "Core reads status through the Events read service and its client, not by parsing `status.events.jsonl` in-process".
- The storage boundary is "a configured root, with no git".

Sources: WF `context/architect-rulings-2026-12-25-events-ledger-and-write-route.md`, `…-events-reads-and-storage-boundary.md`; Events 13 "recorder only" in `architect-answers-2026-12-24-events-13.md`.

**Observed influence [V]:**
- **Code.** `src/specify_cli/services/policies.py:9-10, 51-57`: `READ_SERVICE` is `launchable=False`, and its start function raises `ValueError("the CLI never launches read-service …")`, citing ADR `2026-10-29-1` D-6. Both service policies use `scope="git_common_dir"`, a git-derived scope, where the ruling sets a configured root without git.
- **Command.** `src/specify_cli/cli/commands/service.py:7` repeats D-6.
- **Agent and governance guidance.**
  - `.kittify/charter/charter.md:427`: "The read service is pinned for CI conformance only, and the CLI never launches it."
  - AGENTS.md, Shared Package Boundary: "CI conformance only, never launched by the CLI".
  - AGENTS.md, Status Model: the in-process `spec_kitty_events.diary` fold is the one reducer on every CLI status path. That is the in-process parsing the ruling retires.
- **Open work derived from the older decisions:**
  - #6608 "Event-native core — one canonical event writer (ADR 2026-10-14-1)";
  - #6195 "lane-transition cut-over to the write core";
  - #6676 "fail-closed write-service launcher (GraalVM native image)";
  - #3893 "one canonical store";
  - #6609 Lamport-primary ordering.

  All are open **[V]**. #6676 also runs against WF ADR-0010 (a qualified JVM journey; native distribution optional) and AGENTS.md's own "native builds are optional" amendment.

**Reconciliation [I]:**
- These are not doc defects to fix by moving pages.
- The rebuild under umbrella #8538 is the place to change them. S1 has landed (#8565 **[V]**). Next are S1b (`authored-states-and-asset-guards-01MAPJKZ`, spec `a1f342c3`), then S2b, "operational facts through Events 13" **[V]**.
- I found no issue or branch labelled "S1b-α" **[V]**. I take it to mean the first part of S1b.

Curator should:
- not edit the charter and AGENTS.md lines ahead of the rebuild;
- flag them as superseded direction;
- ask the #8538 owner to supersede ADR `10-29-1` D-6, and to re-triage #6608, #6195, #6676, #3893 and #6609 against the 25 Dec rulings.

**Risk.** An agent loading the charter, as AGENTS.md requires, is told the opposite of the Architect's current direction on Core's reads.

**Legitimate preservation.** Why D-6 was chosen (CI conformance only, no Python fallback writer) has explanatory value. The superseding ADR should carry that, not the active charter.

### 3.2 Product lines: the narrative outlived its classification

**Observed influence:**
- Charter's `product.md` still places the pack composer under Team Kitty, and Charter material calls Charter "the governance authority of the Brain Kitty product line". Both are recorded by WF `plans/open-decisions.md:1424` (Q-3) and `:2961` **[R]**. That is influence across components: the Core-originated classification shaped another component's product description.
- In Core, `context/product-lines.md` after #8576 still marks Build Kitty and Brain Kitty `canonical` and definitional **[V]**.
- AGENTS.md on `main` carries a "CRITICAL" section that instructs every agent to treat Team Kitty as "Multiplayer Mode (consumer side)" **[V]**. #8576 reduces it to one mention **[V]**.
- `plans/4-0-0-milestone-roadmap.md:427` has a whole theme, "Team Kitty = Multiplayer Mode" **[V]**.

**Risk.** "Product line" collides with Wayfinder's sense (one evolving release line, ADR-0007 §4).

**Preservation.** None needed beyond Git (D1).

### 3.3 Gates that enforce a superseded decision

**Observed:** `test_adr_hygiene_convergence_retirement.py:101-104` requires ADR `09-06-1` to keep recording that Core is a client of `spec-kitty/zeitgeist` and `spec-kitty/saas` as *authoritative* repositories. A further check requires that ADR to stay `Accepted` **[V]**. A decision overtaken by the hosted retirement (#6164, #8576) is still an obligation in CI. Anyone superseding it must first edit a test.

**Historical observed influence, already corrected:** the convergence relocation left eleven living docs pointing at a deleted tree for "a year-class" of reader confusion (`test_no_dead_src_path_literals.py:9-12`) **[V]**. The dead-path gates are the response; §2.3 keeps them.

### 3.4 Methodology stated as Core's, with guidance that contradicts current practice

**Risk; no observed steering found.** `context/spec-driven.md` addresses LLMs directly:
- "**CODE IS THE SOURCE OF TRUTH** … **Always read the code** to understand current implementation" (`:35-45`) **[V]**.
- Read as architectural guidance, this conflicts with WF ADR-0004 (Core adapts to the intended contracts) and with the standing orientation "don't infer intended architecture from the incumbent code".
- In context it means the code is the current state for a change request. That is a defensible narrower claim **[I]**.

Two more claims about the methodology:
- AGENTS.md's opening says "the CLI refuses to create specs or plans until the question set is answered". I did not verify this in code **[I]**. It is a candidate claim of methodology enforcement in Core, which belongs to a definition.
- AGENTS.md also states that "Definition-driven execution is the intended architecture, not yet the current one". That is the correct framing for the residual step-name specialisation, which #8538 is removing **[V]**.

### 3.5 Legitimate preservation (not RNA)

These have genuine explanatory value and are cited by live records:
- ADR 2.x `02-09-3` amendment 2026-10-22: wall-clock ordering, explaining today's status fold.
- ADR 4.x `10-04-5`: the approval stamp.
- ADR 3.x `09-19-1`: the single rollback authority.
- ADR 4.x `10-17-1`: the migration ledger.

All are live Core decisions: **Retain**. The F1 and F2 ADRs explain *why* surfaces were removed. Git history is enough for them (D2), with the commit cited from the curated index in §4.

---

## 4. Git-preserved versus actively curated

| Actively curated (keep in the active tree, with an index) | Git-preserved (retire, cite the commit) |
|---|---|
| Live Core ADRs (§3.5, §1-G) | F1 hosted, SaaS and tracker ADRs; F2 doctrine and charter ADRs; ADR `09-06-1`; `10-06-1`; `10-22-1`; `10-27-1` |
| One short `docs/adr/RETIRED.md` (proposed). It lists each retired ADR id, its last commit, and its successor (Wayfinder ADR, owning component, or "none"). That is the one curated archival record. | `docs/archive/` (231), `docs/reports/` (2,129 files), `docs/convergence/` (except the test datum), retired plans, era visions |
| `RELEASE_CHECKLIST.md`, `docs/changelog/` (release history; tags anchor it) | `plans/3-2-x`, `4-x` and `4-0-0` roadmaps, after D5 reconciliation |
| `context/team-kitty.md` (the residue-vocabulary guard only) | `context/product-lines.md` |

**Why one index and not an archive folder [I]:**
- After D2, a full `docs/archive/` duplicates what Git already holds.
- It still has to be maintained by the gates in §2.
- An index of ids, commits and successors gives a reader the path without keeping the bodies alive in the tree.

---

## 5. Proposed Wayfinder material (drafts, D4 and D5; no PR opened)

### 5.1 System context (C4 level 1 style), proposed draft

**View:** context. **Authority:** candidate. Built from WF `logical-architecture.md` "Who owns what in the ecosystem" (`:531-552`), ADR-0007, ADR-0008, ADR-0011 and the 25 Dec rulings. It names no packages or repositories as responsibilities.

```text
                     ┌──────────────────────────┐
  People who answer  │  Adopter / Operator       │  establishes governance (via Charter),
  for an Undertaking │  Contributor / Reviewer   │  answers for Undertakings, decides
                     └────────────┬─────────────┘
                                  │ asks, decides, reviews
                                  ▼
  Performers         ┌──────────────────────────┐
  (human or agent    │  Harness + agent          │  performs attempts; receives guidance
   in a harness)     └────────────┬─────────────┘  in its own native form
                                  │ drives
                                  ▼
                     ┌──────────────────────────┐  executes work on supplied definitions;
                     │  Core (execution)         │  decides transitions (legality, D8);
                     │                           │  owns operational failure handling
                     └──┬────────┬────────┬─────┘
       asks what applies│        │records │ reads standing / writes rows
       (definitions,    │        │& reads │ ("services only", configured root)
        governance)     ▼        ▼        ▼
  ┌───────────────────────┐   ┌──────────────────────────┐   ┌───────────────────────┐
  │ Charter               │   │ Events                    │   │ Places of work and    │
  │ establishes & supplies│   │ records facts with        │   │ custody (repository,  │
  │ applicable governance │   │ continuity; ledger checks │   │ forge): targets and   │
  │ and executable        │   │ only; no legality         │   │ contributions         │
  │ definitions           │   └────────────┬─────────────┘   └───────────────────────┘
  └──────────▲────────────┘                │ read through its service
             │ registers / is offered       ▼
  ┌──────────┴────────────┐   ┌──────────────────────────┐
  │ Open Packs & other    │   │ Presentation             │  composes Charter's meaning
  │ authors: methodology, │   │ (interfaces, reports)    │  with Events' facts; no second
  │ Mission Types,        │   └──────────────────────────┘  authority
  │ procedures            │
  └───────────────────────┘
  Product composition and provisioning (ADR-0011): select, combine, acquire, install
  and configure the above; a product role, not a Core responsibility.
```

| Element | Responsibility (WF wording) | Boundary it keeps |
|---|---|---|
| Core | "executes work on supplied definitions"; decides transitions | Supplies no governance and authors no methodology |
| Charter | "establishes and supplies applicable governance and executable definitions" | Runs no machine; judges no outcome |
| Events | "records facts with continuity and consistency, not lifecycle legality"; ledger-only (25 Dec) | No state logic; storage is a configured root, not git |
| Open Packs and other authors | author reusable intellectual material | Acceptance and applicability are Charter's |
| Presentation | "composes authoritative information without becoming a second authority" | No status of its own |
| Harness | the performer's environment; native form of guidance | — |
| Product composition and provisioning | ADR-0011 §1–2 | Not a runtime domain responsibility |

**Open points for the Architect [I]:**
- Whether places of work and custody are drawn as an external system (forge and repository) or as a responsibility.
- Whether the harness is an actor or a system.
- WF ADR-0011 is still Proposed.

### 5.2 Roadmap objectives that are genuinely outstanding (D5)

Drawn from Core's `4-0-0-milestone-roadmap.md` and `4-x-executive-overview.md`; issue states checked 25 Dec **[V]**.

| Objective | Evidence | Disposition |
|---|---|---|
| Governed Charter integration qualification | #8410 open | Reconcile into WF `plans/roadmap.md` (already the WF "A2" item, so it is there) |
| Definition-driven execution: authored lifecycle and generic steps | #8538 open, S1 landed, S1b next | Reconcile: WF roadmap and `open-decisions.md` already carry the direction; add the slice order as current reality |
| Events integration: ledger-only, services for reads and writes, configured root | 25 Dec rulings; #8538 S2b; Events #380, #381, #402, #404 **[R]** | Reconcile. **Replaces** the old spine items #6608, #6195, #6676 and #3893, which should be re-triaged, not carried |
| One execution context across topologies | #1619 open | Core-local: stays in Core's issue tracker, not in WF |
| Quality debt | #1928, #4304 open | Core-local |
| Lamport-primary ordering | #6609 open | **Question** for the Architect. It may be moot under ledger-only Events |

Not carried forward (D5) **[V]**: the GA legs, the exit criteria, the Team Kitty theme, the "Legacy gate", and closed spine items (#5419, #2519, #3892, #6915, #4305, #2970).

---

## 6. Overlap and sequencing

### 6.1 Overlap with work in flight

**#8576** (open; head `a9a6647d`) **[V]**:
- Removes `test_adr_hygiene_6164_retirement.py`.
- Marks Team Kitty retired in `product-lines.md` and `team-kitty.md`.
- Reduces Team Kitty mentions in AGENTS.md and the charter to one each.
- Edits `architecture/vision/README.md`, `00_landscape`, `diagrams/01_context` and `02_containers`.
- Leaves ADRs, reports, archive, plans and changelog alone.
- Remaining after it lands: Build Kitty and Brain Kitty (D1); the convergence gate (§2.2); the hosted ADRs (§1-E).

**#8569** Ghost Protocol (open) **[V]**:
- Supersedes ADR `10-07-2` and edits shared docs and AGENTS.md.
- No overlap with this inventory's targets, except the shared AGENTS.md and charter. Sequence after it.

**#8574** index regeneration (open) **[V]**:
- Every retirement PR touches the same generated files. Land #8574 first, and regenerate once per batch.

**#8538 rebuild** (S1b, S2b):
- Owns the Events and read-path corrections (§3.1). Curator does not edit them ahead of it.

### 6.2 Order for Curator

1. Land #8576, #8569 and #8574.
2. **Mechanisms first** (small, unblocks the rest):
   - drop the immutable floor (§2.1);
   - retire the convergence gate (§2.2);
   - decide rule 4 for deleted pages (§2.4);
   - retire or wire the `related:` validator (§2.5).
3. **Retire the history in bulk** (F1, F2, archive, reports, convergence maps, retired plans), with `docs/adr/RETIRED.md` and the moves rows. No body edits. One PR per group: F1; F2 with the governance pages; reports and archive.
4. **D1:**
   - retire `product-lines.md`;
   - slim `team-kitty.md`;
   - edit the AGENTS.md product framing.
5. **D4 and D5 in Wayfinder:**
   - the system-context draft (§5.1) goes to the Wayfinder session as a proposal;
   - roadmap reconciliation (§5.2);
   - the founding-sources SHA citation for the reconnaissance.
6. **SDD:**
   - offer `context/spec-driven.md` to Open Packs;
   - rewrite Core's pages as execution guidance.
7. **Events (with #8538, not before):**
   - supersede ADR `10-29-1` D-6;
   - retire `event-ledger-writers-and-readers.md`, `10-22-1` and `10-27-1`, with an offer to Events;
   - re-triage #6608, #6195, #6676, #3893 and #6609.

---

## 7. Open questions remaining

D1–D5 are settled. These are new:

- **Q-A.** `.kittify/glossaries/spec_kitty_core.yaml`: Core reads none of `.kittify/glossaries/` (AGENTS.md). Is this file residue to retire, or does a consumer I did not find read it?
- **Q-B.** `docs/adr/RETIRED.md` as the one curated archival index (§4), instead of keeping `docs/archive/`?
- **Q-C** (Architect). #6609 Lamport-primary ordering, and #6676 native launcher: retire, or carry into the Events reconciliation?

## 8. Limits

- **Not run:** I ran no docs gates.
- **Gate claims:** the findings in §2 come from the gates' docstrings and from greps of workflows and the Makefile.
- **Issue states:** read on 25 Dec.
- **Unchecked [R] items:**
  - the Charter `product.md` wording, which WF reports;
  - the Events issues #380, #381, #402 and #404.
- **Not found:** the "Open Kitty ecosystem catalogue" and the "S1b-α" label.
