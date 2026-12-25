# Executive summary

**Bottom line.**
- **Core's `docs/` folder still speaks for things Core no longer owns:** product lines, ecosystem design, governance machinery that 4.0.0 deleted, Events services, and three years of history. Wayfinder, the component repositories and Git now hold that authority.
- **Most of the misplaced material is history, and it does not need to move.** It can leave the active tree, because Git revisions and release tags already preserve it.
- **Some of it is still steering work.** Core code, the charter and the agent instructions enforce an Events read-path rule that the Architect overturned on 25 December. One test obliges an ADR to keep saying that Core is a client of the retired hosted repositories.
- **The docs gates guarding this tree were built to protect history.** Three of them now protect it from being retired.
- **No document has been moved or deleted.** This is a read-only inventory with proposed dispositions, which the Operator has partly ruled on.

| Measure | Count |
|---|---|
| Files under `docs/` | 3,248 (1,245 of them Markdown) |
| Files under `docs/reports/` | 2,129, of which 1,806 are the Wayfinder reconnaissance |
| Dated ADRs | 241 |
| ADRs about something other than Core's own implementation | 74 checked, about 70 to retire |
| History files the docs tooling treats as immutable | 888, against a test floor of 400 |
| Open PRs that overlap this work | 3: #8576, #8569, #8574 |

**What happened.**

1. **Authority moved, but the text did not.** Core 4.0.0 deleted its governance package and stopped bundling Mission Types. Wayfinder became the home of intended architecture (Wayfinder ADR-0003). Yet these are all still in Core's live docs:
   - about 40 pages on charter, doctrine and glossary machinery;
   - about 45 governance ADRs;
   - an ecosystem landscape and C4 context and container diagrams;
   - a "living" vision page;
   - two 4.x roadmaps.
2. **One overruled decision is still enforced in code.**
   - What Core enforces: the CLI refuses to launch the Events read service, and scopes services by git (`src/specify_cli/services/policies.py:51-57`). The charter and AGENTS.md repeat the rule.
   - The ruling it contradicts: on 25 December the Architect ruled that Core reads status *through* the read service, with storage at a configured root and no git.
   - The rule's source is ADR 4.x `2026-10-29-1` D-6. Its fix belongs to the rebuild under #8538 (slice S1b-α), not to a docs cleanup.
3. **The product-line names outlived their decision.**
   - #8576 retires Team Kitty. Build Kitty and Brain Kitty stay "canonical" in `context/product-lines.md`.
   - Wayfinder records the same names in Charter's product description.
   - The Operator retired all three on 25 December. The Open Kitty ecosystem catalogue replaces them.
4. **Some docs gates now defend history instead of readers.**
   - A file-count floor in the immutable-body test protects a migration that nothing runs any more. Retiring the history the Operator asked to retire would breach it.
   - A convergence hygiene gate requires an ADR to keep naming the hosted repositories as authoritative.
   - The `related:` validator is wired into nothing.
   - In contrast, the dead-path gates still do their job and should stay.
5. **Five rulings settle where things go.** The Operator ruled on 25 December:
   - retire the product lines;
   - preserve history through Git and a curated index;
   - offer governance and Events material to its owners;
   - draft a small system-context view for Wayfinder;
   - carry forward only objectives that are still outstanding.

**Still open.** Five risks remain; see Open risks.

**What we need from leadership.**

1. **Authorise the retirement work, and say who does it.** Operation Curator has the inventory but reports that it is not authorised to retire, move or delete anything in Core.
2. **Change the docs gates before retiring the history.** The immutable-file floor and the convergence gate would block the D2 ruling as written.
3. **Have the rebuild under #8538 supersede ADR `2026-10-29-1` D-6, and keep docs edits out of that area until it does.** The read-path rule sits in code, charter and agent instructions; changing only the docs would put them out of step with the code.
4. **Have the Architect accept or reject the proposed system-context view (Part D).** Ruling D4 asked for a draft; it is not yet a Wayfinder page.

# Part A. What Core's docs hold that Core no longer owns

## A.1 The rule applied

Wayfinder states its own scope:
- **What it holds:** the intended architecture, meaning its quality attributes, invariants, guarantees and design direction (Wayfinder ADR-0003 §1).
- **What it does not hold:** descriptions of existing implementations. Those stay "in investigation records or the relevant component repositories" (ADR-0003 §2).

So "not Core" has three destinations, not one:
- Wayfinder, for direction.
- The owning component, for Charter, Open Packs and Events design.
- Git history, for records with no current role.

Every item received one of five dispositions:

| Disposition | Meaning |
|---|---|
| Retain | Core's own architecture, ADRs, implementation, contracts and usage guidance |
| Relocate | Valid ecosystem knowledge that belongs in Wayfinder or in a named component |
| Reconcile | Useful material that complements or challenges a Wayfinder record |
| Preserve historically | Superseded material worth active curation |
| Retire | Obsolete or redundant material; Git history preserves it |

## A.2 Vision, roadmaps and methodology

| Item | Disposition | Why |
|---|---|---|
| `architecture/vision/README.md` (the "living" vision) | Retire | Wayfinder `context/vision.md` and `plans/strategic-direction.md` supersede it |
| Era visions 1.x, 2.x, 3.x | Retire | Release tags preserve them |
| `plans/4-x-executive-overview.md`, `plans/4-0-0-milestone-roadmap.md` | Reconcile, then Retire | Carry only the outstanding objectives (Part D.2). No GA gates carry forward. |
| `plans/3-2-x-milestone-roadmap.md` | Retire | The `v3.2.7` tag preserves it |
| `context/spec-driven.md` (SDD methodology) | Relocate to Open Packs, and Retain a short Core page on executing an authored SDD undertaking | Open Packs authors methodology; Core executes supplied definitions (Wayfinder logical architecture, "Who owns what") |

## A.3 Product lines and Team Kitty

| Item | Disposition | Why |
|---|---|---|
| `context/product-lines.md` | Retire | Ruling D1. After #8576 it still lists Build Kitty and Brain Kitty as canonical. |
| `context/team-kitty.md` | Retain, slimmed to the "sync is residue vocabulary" guard | The guard still steers agents away from the retired transport |
| The AGENTS.md section "Team Kitty is Multiplayer Mode" (CLAUDE.md is a symlink to AGENTS.md) | Retire the product framing; keep the event produce seam | #8576 reduces it to one mention; D1 removes it |

## A.4 Ecosystem and cross-component design

| Item | Disposition | Why |
|---|---|---|
| `architecture/00_landscape/README.md` | Retire the landscape level; Retain a Core package and layer map | Wayfinder's ten responsibilities supersede the landscape. The package map stays a view of Core's enforced layer rules. |
| `architecture/diagrams/01_context`, `02_containers` | Retire | Replaced by the proposed Wayfinder view in Part D.1 |
| `architecture/diagrams/03_components` | Retain | Core's own components |
| `plans/events-domain-move/`, `plans/domains/`, `plans/agent-moment-delivery-4216.md` | Retire | Done or overtaken |

# Part B. ADRs: placement follows responsibility

Not every ADR belongs in Wayfinder, and most of Core's 241 dated ADRs stay in Core. The question for each ADR is which responsibility it decides.

| Group | ADRs | Disposition |
|---|---|---|
| Hosted, SaaS, tracker, auth and sync | About 22 (for example 3.x `2026-04-11-1`, `2026-08-09-1`, 4.x `2026-10-06-1`) | Retire. Indexed in a proposed `docs/adr/RETIRED.md`. |
| Doctrine, charter, pack and glossary design | About 45 (for example 3.x `2026-07-26-1` DRG edges, 4.x `2026-10-19-1` activation ledger) | Retire from Core's active ADRs, with an offer to spec-kitty-charter and open-packs. They are not to be transplanted as active decisions (ruling D3). |
| Events services | 4.x `2026-10-22-1` (Java write service is the canonical writer), `2026-10-27-1` (loopback HTTP protocol) | Retire, with an offer to spec-kitty-events |
| Events boundary that binds Core | 4.x `2026-10-29-1` | Retain, but Reconcile: D-6 is contradicted by the 25 December ruling (Part C.1) |
| Event-writer direction | 4.x `2026-10-14-1`, `2026-10-13-2` | Reconcile with Wayfinder ADR-0008 and the 25 December rulings |
| Read API and its consumers | 4.x `2026-10-01-2` | Reconcile. The consumer framing goes under D1. |
| Convergence and client-repo inversion | 3.x `2026-09-06-1` | Retire, together with its gate |
| Core's own implementation (lanes, status, consolidation, migrations, identity, topology, CI, distribution, docsite) | The rest | Retain |

**Cost of moving them.** Inbound links concentrate on a few records:
- 4.x `2026-10-06-1` is linked from 16 other ADRs and 21 non-ADR docs.
- 3.x `2026-05-16-1` is linked from 13 ADRs.
- 4.x `2026-10-22-1` is linked from 10 ADRs and 29 docs.

ADR bodies are immutable (ADR 4.x `2026-10-31-1` D-7), so links inside them cannot be edited. A retired ADR needs a redirect or an entry in the index.

# Part C. Residual Narrative Authority: where superseded text still steers

*Residual Narrative Authority* is superseded documentation that keeps influencing engineering after its architectural authority has moved elsewhere. Each case below keeps three things apart: observed influence, risk, and legitimate preservation.

## C.1 Events: code enforces a rule the Architect overturned

- **Superseding direction** (Wayfinder records of 24 and 25 December):
  - Events is a simple ledger.
  - "Services only" covers Core's reads as well as its writes: "Core reads status through the Events read service and its client, not by parsing `status.events.jsonl` in-process".
  - Storage is "a configured root, with no git".
- **Observed influence:**
  - **Code.** `src/specify_cli/services/policies.py:57` declares the read service `launchable=False`. Line 52 raises "the CLI never launches read-service". Both service policies use `scope="git_common_dir"`.
  - **Charter.** `.kittify/charter/charter.md:427`: "The read service is pinned for CI conformance only, and the CLI never launches it."
  - **Agent instructions.** AGENTS.md repeats the rule. Its status section describes the in-process fold as the one reducer on every CLI status path.
  - **Open work built on the older decisions.** #6608 and #6195 are still open. #6676 (native launcher) and #6609 (Lamport ordering) were closed on 25 December after the Operator's answer to this Op.
- **Risk.** An agent that loads the charter, as AGENTS.md requires, is told the opposite of the Architect's current direction.
- **Legitimate preservation.** Why D-6 was chosen (CI conformance only, no Python fallback writer) has explanatory value. The superseding ADR should carry that reasoning.
- **Owner.** The rebuild under #8538, slice S1b-α (reads through the read service, IC-08). The Root Dispatcher has passed this finding to the rebuild.

## C.2 Product lines

- **Observed influence:**
  - Charter's `product.md` still places the pack composer under Team Kitty, and Charter material calls Charter "the governance authority of the Brain Kitty product line". Wayfinder `plans/open-decisions.md` (Q-3 and the enforcement-vocabulary table) records both. This Op did not check Charter's text first-hand.
  - In Core, `plans/4-0-0-milestone-roadmap.md` has a whole theme, "Team Kitty = Multiplayer Mode".
- **Risk.** "Product line" collides with Wayfinder's sense, "one evolving product line" (ADR-0007 §4), which means a release lineage.
- **Preservation.** Git history is enough (ruling D1).

## C.3 A gate that enforces a superseded decision

`tests/architectural/test_adr_hygiene_convergence_retirement.py`:
- Lines 101-104 assert that ADR 3.x `2026-09-06-1` names `spec-kitty/zeitgeist` and `spec-kitty/saas` as authoritative upstreams.
- Another assertion keeps that ADR `Accepted`.

The hosted surfaces are retired (#6164, #8576). Anyone who wants to supersede the ADR must first edit a test.

## C.4 Methodology stated as Core's

`context/spec-driven.md:35-45` tells agents: "CODE IS THE SOURCE OF TRUTH … Always read the code".
- **The narrow reading is defensible:** code describes the current state that a change request starts from.
- **The broad reading is a risk:** read as architectural guidance, it contradicts Wayfinder ADR-0004 and the standing orientation not to infer intended architecture from incumbent code.

No case of it steering work was found.

## C.5 History, already corrected

The dead-path gate records an earlier episode in its docstring. After the convergence relocation, "eleven living docs kept pointing at the deleted tree for a year-class of reader confusion" (`test_no_dead_src_path_literals.py:9-12`). The gate is the response, and it stays.

# Part D. Proposed material for Wayfinder (drafts; no PR opened)

## D.1 System context: actors, responsibilities, boundaries

A candidate context view per ruling D4. It is built from Wayfinder's own wording ("Who owns what in the ecosystem", ADR-0007, ADR-0008, ADR-0011, the 25 December rulings). It names no packages or repositories as responsibilities.

| Element | Responsibility | Boundary it keeps |
|---|---|---|
| Adopter, Operator, contributor, reviewer | Answer for undertakings; establish governance through Charter; decide | — |
| Harness and agent | Perform attempts; receive guidance in the harness's native form | — |
| Core | "Executes work on supplied definitions"; decides transitions | Supplies no governance; authors no methodology |
| Charter | "Establishes and supplies applicable governance and executable definitions" | Runs no machine; judges no outcome |
| Events | "Records facts with continuity and consistency, not lifecycle legality"; a ledger only | No state logic; storage at a configured root, not git; reads and writes through its services |
| Open Packs and other authors | Author methodology, Mission Types and procedures | Charter decides acceptance and applicability |
| Places of work and custody | Repository and forge: targets and contributions | — |
| Presentation | "Composes authoritative information without becoming a second authority" | Has no status of its own |
| Product composition and provisioning | Select, combine, acquire, install and configure (ADR-0011) | A product role, not a Core responsibility |

Open points for the Architect:
- Is custody an external system or a responsibility?
- Is the harness an actor or a system?
- Wayfinder ADR-0011 is still Proposed.

## D.2 Objectives still outstanding, for Wayfinder's roadmap

| Objective | Evidence | Disposition |
|---|---|---|
| Governed Charter integration qualification | #8410 open | Already in Wayfinder's roadmap (A2) |
| Definition-driven execution: authored lifecycle and generic steps | #8538 open; S1 merged in #8565; S1b-α next | Reconcile the slice order into Wayfinder's current reality |
| Events integration: ledger only, services for reads and writes, configured root | 25 December rulings; #8538 S1b-α and S2b | Reconcile. It replaces the old spine items #6608, #6195 and #3893, which need re-triage. |
| One execution context across topologies | #1619 open | Core-local |
| Quality debt | #1928, #4304 open | Core-local |

Not carried forward (ruling D5): the GA legs, the exit criteria, the Team Kitty theme, the Legacy gate, and the closed spine items #5419, #2519, #3892, #6915, #4305 and #2970.

# Part E. The docs gates: what they guarantee, and whether it is still needed

| Mechanism | Who relies on it | What it guarantees | Still needed? | Proposal |
|---|---|---|---|---|
| Immutable-body test, floor of 400 files | The doc-kitty frontmatter migration, which no workflow, Makefile target or script runs | The migration cannot change a history file's body | The guarantee only while a tool can rewrite history; the absolute floor, no | Drop the floor and keep the test's planted cases. Or retire the test together with the migration. |
| Convergence ADR hygiene gate | Docsite readers | Retired ADRs do not read as live | No, once those ADRs leave the tree | Retire it with them |
| Dead-path gates (`test_no_dead_src_path_literals.py` and siblings, `retired_surface_gate.py`) | Readers of live docs, human and agent | Live docs name no deleted code | Yes | Retain; prune path-specific allow entries as pages retire |
| Redirect ledger (`site/moves.yaml`, 991 legacy routes) | External links to the published site | Legacy URLs keep resolving | Yes, while the site is published | Retain. Archived pages already fall back to their section hub. Deleted pages each need a row, unless that fallback is extended to them. |
| `related:` validator | None found; nothing runs it over the real tree | Frontmatter `related:` links resolve | Unclear | Retire, or wire it in once if a consumer turns up |
| Generated indexes (#8574) | Docs query tooling and freshness gates | Indexes match the tree | Yes | Regenerate once per batch, following #8574 |

The 888 immutable files break down as 241 ADRs, 229 archive, 172 changelog, 170 reports and 76 plans. Retiring the archive and the reports alone leaves 489. Retiring the hosted and governance ADRs and the retired plans as well takes the count below 400, so the floor would fail.

# Part F. History: Git-preserved versus actively curated

| Keep and curate | Retire, preserved by Git |
|---|---|
| Live Core ADRs, for example 2.x `2026-02-09-3` (status ordering), 4.x `2026-10-04-5` (approval stamp), 3.x `2026-09-19-1` (rollback authority), 4.x `2026-10-17-1` (migration ledger) | Hosted and governance ADRs, 3.x `2026-09-06-1`, 4.x `2026-10-06-1`, `2026-10-22-1`, `2026-10-27-1` |
| One `docs/adr/RETIRED.md` index: id, last commit, successor (Operator ruling, 25 December) | `docs/archive/` (231 files), `docs/reports/` (2,129 files), the convergence maps |
| `RELEASE_CHECKLIST.md` and `docs/changelog/` | Retired plans, era visions, the 4.x roadmaps after reconciliation |
| `docs/convergence/interim-ci-producer.md`, which a release test parses | — |

Wayfinder should cite the reconnaissance by SHA (ruling D2), as `open-kitty/spec-kitty@5b203a2e:docs/reports/wayfinder-reconnaissance/2026-11-28/`. It already cites the architecture-recovery assessment that way, at commit `b77416b`.

# Part G. Overlap and order of work

- **#8576** (SaaS residue, open):
  - removes the hosted ADR hygiene gate;
  - retires Team Kitty in the context pages;
  - trims AGENTS.md and the charter.

  It leaves ADRs, reports, archive and plans alone.
- **#8569** (Ghost Protocol, open): retires `orchestrator-api` and supersedes ADR 4.x `2026-10-07-2`. It shares only AGENTS.md and the charter with this work.
- **#8574** (index regeneration, open): every retirement PR touches the same generated files.

Proposed order:
1. Land #8576, #8569 and #8574.
2. Change the gates (Part E).
3. Retire history in bulk with the `RETIRED.md` index: hosted ADRs; governance ADRs with the governance pages; then reports and archive.
4. Rulings D1, D4 and D5:
   - retire the product lines and slim the Team Kitty page;
   - hand the system-context draft and the roadmap reconciliation to the Wayfinder session.
5. Offer the SDD methodology to Open Packs and rewrite Core's SDD pages as execution guidance.
6. Leave the Events corrections to the rebuild (#8538, S1b-α).

# Open risks

| Risk | Why it matters | Issue | Owner |
|---|---|---|---|
| Agents follow the charter's Events read rule and build on the in-process read path | Work lands against the Architect's 25 December direction and must be redone in the rebuild | #8538 (S1b-α) | Rebuild owner |
| Retirement work stalls because no one holds the authority | Superseded text keeps steering readers, and the inventory goes stale | none filed | Operator |
| Docs gates block the D2 retirement | A retirement PR fails CI, or the gate gets bypassed without a decision | none filed | Operator |
| Build Kitty and Brain Kitty stay canonical after #8576 | Readers and other components keep using a retired classification | #8576 (partial) | Operator |
| Retired ADRs lose their inbound links | 16 ADRs link to 4.x `2026-10-06-1` alone, and their bodies cannot be edited | none filed | Curator, if authorised |

# Appendix: method, sources and caveats

**Method.**
- A read-only inventory of Core `docs/` at `main` `5b203a2e`, compared with Wayfinder `main` `5d9493b` and Open Packs `main` `15ca9fc`. #8576 was read at its head `a9a6647d`.
- Two Ops carried it out: `01MAQBMWGQCHC7EC8QG73S1K32` (first pass) and `01MAQCH0V0HWXM33WD1ACVA3W0` (second pass, after the Operator's rulings). This debrief is Op `01MAQFN4D78ZAA3FDCEMFDXC4G`.
- Items were classified by folder, title, frontmatter (`doc_status`, `description`) and "Retired in 4.0.0" banners. A few pages were read in full: `product-lines.md`, the hub pages, `spec-driven.md`, and the gate docstrings.

**Rulings.**
- The Operator's rulings D1 to D5 of 25 December were relayed by the Root Dispatcher.
- Q-A to Q-C were answered first-hand in this session:
  - retire `.kittify/glossaries/spec_kitty_core.yaml`;
  - keep one `RETIRED.md` index;
  - close #6609 and #6676.

**Definitions.**
- *Reference counts* are numbers of files that name an ADR's identifier (`git grep -l`). The non-ADR docs count includes two generated indexes, so it overstates prose links by about two or three.
- *Immutable* is `scripts.docs._dockitty_contract.is_immutable`: dated ADRs, plus files under `plans/`, `reports/`, `changelog/` and `archive/`.

**Data files** (beside this report, under `raw/`):
- `docs-tree-counts.txt`
- `immutable-corpus.txt`
- `adr-reference-counts.psv`
- `issue-states.tsv`, read 25 December
- `pr-8576-files.txt`
- `url-baseline-hits.tsv`
- `rna-and-gate-evidence.txt`
- `heads.txt`

The earlier working reports are `../core-docs-wayfinder-inventory.md` and `../addendum-second-pass.md`.

**Caveats.**
- No docs gate was run. Part E draws on the gates' docstrings and on greps of the workflows and the Makefile.
- The Charter `product.md` wording, and the Events issues cited by Wayfinder, are reported by Wayfinder records and were not checked first-hand.
- The 241 Core ADRs classified as Retain were triaged by title and status only.
- "About 22" and "about 45" are group sizes from a title-based classification. The exact lists are in the working reports.
- Dispositions are proposals. Only D1 to D5 and Q-A to Q-C are rulings.
