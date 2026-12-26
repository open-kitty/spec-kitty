# Mission Specification: Operation Alexandria: capital-preserving documentary remediation

**Mission Branch**: `kitty/mission-core-docs-alexandria-01MAQJEF`  
**Created**: 2026-12-25  
**Status**: Draft  
**Input**: The Operation Alexandria commission (Operator, 25 Dec 2026, relayed by the Root Dispatcher). Its basis is the final Core-docs debrief, `open-kitty/spec-kitty@f86ddb69:kitty-ops/research/01MAQBMWGQCHC7EC8QG73S1K32/debrief/core-docs-debrief.md`, together with the Operator rulings D1–D5 and Q-A–Q-C. See [research.md](research.md).

## Intent Summary

- **Who it serves.** People and agents who read Core's `docs/` to develop, maintain or use Core.
- **The problem.** They find superseded authority there: product lines, ecosystem designs, governance and hosted ADRs, roadmaps, and three years of history. They also meet docs checks that defend history instead of readers.
- **What this Mission does:**
  - retires that material from the active tree, leaving it recoverable from Git, with one `docs/adr/RETIRED.md` index for retired decisions;
  - retires the checks that existed only to protect it;
  - offers useful content to its owners.
- **The rule that governs it.** Nothing that still describes or guards Core's current responsibilities is removed, and every published URL keeps resolving.
- **Out of scope:**
  - the Events read-path decision (ADR 4.x `2026-10-29-1` D-6), the charter and the agent instructions, which belong to S1b-α under #8538;
  - the orchestrator-api material, which belongs to Ghost Protocol under #8569.
- **Wayfinder.** Its reconciliation is a separate PR in open-kitty/wayfinder, made under this Mission.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A reader of Core's docs finds only current authority (Priority: P1)

A contributor or agent opens Core's docs site or `docs/` tree to learn what Core does. They should not meet product-line classifications, ecosystem landscapes, retired-capability ADRs, superseded roadmaps or historical reports presented as current.

**Why this priority**: Superseded text still steers work (debrief Part C). This is the purpose of the commission.

**Independent Test**: List the active `docs/` tree and the published site after the change. No retired item from the disposition table appears, and every retained page builds and passes the docs checks.

**Acceptance Scenarios**:

1. **Given** the dispositions in the plan, **When** the Mission lands, **Then** every item dispositioned Retire is absent from `docs/` and every Retain item is present and unchanged except for link fixes.
2. **Given** a retired ADR, **When** a reader looks it up, **Then** `docs/adr/RETIRED.md` names its id, its last commit and its successor, if any.

### User Story 2 - Retired material stays recoverable (Priority: P1)

A maintainer who needs a retired document can recover it from Git history.

**Why this priority**: Ruling D2. Preservation is through Git and the index, not through the active tree.

**Independent Test**: For a sample of retired paths, `git show <last commit>:<path>` from the index's recorded revision returns the document.

**Acceptance Scenarios**:

1. **Given** `docs/adr/RETIRED.md`, **When** each listed last commit and path is checked out, **Then** the file exists at that revision.

### User Story 3 - Published links keep resolving (Priority: P1)

Someone following an old link to the docs site lands on the nearest surviving section, not on a 404.

**Why this priority**: The commission says to preserve necessary published URL continuity.

**Independent Test**: Generate the redirect map. Every baseline route resolves to a live page.

**Acceptance Scenarios**:

1. **Given** a baseline route whose page was retired, **When** the redirect map is generated, **Then** the route redirects to its nearest published ancestor without a per-page ledger row.
2. **Given** a live page that linked to a retired page, **When** the docs link checks run, **Then** they pass, because the link was removed or repointed.

### User Story 4 - Docs checks guard readers, not history (Priority: P2)

A maintainer retiring superseded docs is not blocked by checks whose only purpose was to keep that history in place.

**Why this priority**: Debrief Part E. Without it, the retirement cannot land.

**Independent Test**: The retained checks pass on the remediated tree, and each still fails a planted violation.

**Acceptance Scenarios**:

1. **Given** the frontmatter shape check, **When** pages are retired, **Then** it still passes without an absolute page-count floor, and its planted controls still fail.
2. **Given** the dead-path gates, **When** they run, **Then** they still refuse live docs that name deleted code.

### User Story 5 - Useful capital reaches its owners (Priority: P3)

Charter, Open Packs, Events and Wayfinder receive an offer of the content that is theirs, citing pinned revisions, instead of transplanted files.

**Independent Test**: One offer exists per owner, citing paths at a pinned commit. One Wayfinder PR carries the D4 and D5 reconciliation.

### Edge Cases

- **A Retire item that a live page, a test, the charter or AGENTS.md still names.** Repoint the live reference, keep the item, or hand it to the item's owner. The charter and AGENTS.md belong to S1b-α.
- **An ADR body cannot be edited** (ADR 4.x `2026-10-31-1` D-7). Operator ruling, 25 December 2026: a link in a retained ADR or changelog body that points at a retired page has only its target changed, to a permalink to the same file at the Mission base `e1ff192f`. The decision text is not changed, and `RETIRED.md` still indexes the retired ADRs.
- **A retired section loses its own hub page.** The fallback goes to the next published ancestor, up to the site root.
- **The provisional classification is wrong for an item** (debrief caveat: title-based triage). The item is retained, and the reason is recorded.

## Requirements *(mandatory)*

### Functional Requirements

| ID | Title | User Story | Priority | Status | Delivery | No-op passable? |
|----|-------|------------|----------|--------|----------|-----------------|
| FR-001 | Retire product-line framing | As a reader, I want Build Kitty, Brain Kitty and Team Kitty no longer presented as product classifications, so that the ecosystem catalogue is the one classification (D1). `context/product-lines.md` is retired; `context/team-kitty.md` is slimmed to its sync-residue guard. | High | Open | [build] | no |
| FR-002 | Retire superseded vision, roadmap and ecosystem design | As a reader, I want the living vision, the era visions, the 3.2.x and 4.x roadmaps, the landscape level and the C4 context and container diagrams retired, so that Wayfinder is the direction authority. The Core package and layer map, and `03_components`, stay. | High | Open | [build] | no |
| FR-003 | Retire historical reports and archive | As a reader, I want `docs/reports/`, `docs/archive/`, the convergence maps and the retired plans removed from the active tree, preserved by Git (D2, Q-B). `docs/convergence/interim-ci-producer.md` stays, because a release test parses it. | High | Open | [build] | no |
| FR-004 | Retire ADRs for retired or non-Core responsibilities | As a reader, I want the hosted/SaaS/tracker/sync ADRs, the doctrine/charter/pack/glossary ADRs and the convergence-inversion ADR retired from Core's active ADRs, each verified first, so that Core's ADRs decide Core. The The Events-services ADRs 4.x `2026-10-22-1` and `2026-10-27-1` are included, with an offer to spec-kitty-events (Operator, 25 Dec); their AGENTS.md and charter links are changed by S1b-α or with its agreement. ADR 4.x `2026-10-29-1` stays (S1b-α supersedes its D-6). | High | Open | [build] | no |
| FR-005 | One retired-decision index | As a maintainer, I want `docs/adr/RETIRED.md` to list every retired ADR with its id, last commit and meaningful successor, so that retired decisions stay findable (Q-B). | High | Open | [build] | no |
| FR-006 | Retire obsolete governance, glossary and methodology docs | As a reader, I want the governance and doctrine pages, and `.kittify/glossaries/spec_kitty_core.yaml` (Q-A), retired, so that Core does not present governance machinery it no longer has. | High | Open | [build] | no |
| FR-007 | SDD guidance is execution guidance | As a reader, I want Core's SDD page to explain how Core executes an authored undertaking without claiming authority over SDD methodology, so that Open Packs owns the method. | Medium | Open | [build] | no |
| FR-008 | Drop the immutable-file floor and its obsolete migration | As a maintainer, I want the doc-kitty frontmatter migration and its immutable-body test retired (no continuing consumer), and the live shape check kept, so that retirement is not blocked by a history count. | High | Open | [build] | no |
| FR-009 | Count-free non-vacuity in the shape check | As a maintainer, I want the frontmatter shape check to keep its rules and planted controls without absolute page-count floors, so that it neither blocks retirement nor passes vacuously. | High | Open | [build] | no — its planted negative controls must still fail |
| FR-010 | Retire the unwired `related:` validator | As a maintainer, I want `related_validator.py` and its tests retired, because the shape check already enforces `related:` resolution as doc-kitty applies it. | Medium | Open | [build] | no |
| FR-011 | Retire the convergence ADR-hygiene gate | As a maintainer, I want the gate that forces ADR 3.x `2026-09-06-1` to keep naming the hosted repositories as authoritative retired together with those ADRs. | High | Open | [build] | no |
| FR-012 | Section-level fallback for retired routes | As a link follower, I want a published route whose page was retired to redirect to its nearest published ancestor, so that URL continuity holds without a ledger row per page. | High | Open | [build] | no — a retired page's route must resolve in the generated map |
| FR-013 | Keep live-reference integrity | As a reader, I want the dead-path and dead-link gates kept, and live pages repointed away from retired pages, so that no live page links into removed material. | High | Open | [ratchet] | yes — paired with FR-001–FR-006, whose removals the gates must see |
| FR-014 | Offers to component owners | As a component owner, I want one offer per owner (Charter, Open Packs, Events) naming the retired content relevant to me at a pinned commit, so that I can adopt what is still useful (D3). | Medium | Open | [build] | no |
| FR-015 | Wayfinder reconciliation PR | As the Architect, I want one focused Wayfinder PR that does the following, without ratifying ADR-0011 or deciding custody and harnesses: proposes the system-context view (D4); removes product-line terms; carries forward only outstanding objectives (D5); cites the reconnaissance by pinned revision; and describes Events persistence as service-owned and configurable. | Medium | Open | [build] | no |

### Non-Functional Requirements

| ID | Title | Requirement | Category | Priority | Status |
|----|-------|-------------|----------|----------|--------|
| NFR-001 | Docs checks green | The existing docs checks that touch the tree pass on the remediated tree with 0 failures: the frontmatter shape check, the dead-path gates, the redirect-map check and the docs site build. | Reliability | High | Open |
| NFR-002 | Short-lived branch | The Mission lands as one PR from its Mission branch, opened within 2 days of the spec commit, with no long-lived parallel version of the docs. | Maintainability | High | Open |
| NFR-003 | Recoverability | 100% of entries in `docs/adr/RETIRED.md` resolve with `git show <commit>:<path>`. | Reliability | High | Open |

### Constraints

| ID | Title | Constraint | Category | Priority | Status |
|----|-------|------------|----------|----------|--------|
| C-001 | Owned boundaries | No edits to `.kittify/charter/charter.md`, AGENTS.md/CLAUDE.md, ADR 4.x `2026-10-29-1`, `event-ledger-writers-and-readers.md` or `src/specify_cli/services/policies.py` (S1b-α), nor to ADR 4.x `2026-10-07-2`, the orchestrator docs and skills, `SECURITY-POSITION.md` or `README.md` (Ghost Protocol), except as their owners agree. | Technical | High | Open |
| C-002 | No relocation of the corpus | The historical corpus is not copied into Wayfinder or another repository. Offers cite pinned revisions. | Business | High | Open |
| C-003 | No new machinery | No new gate, count floor, supervisory check or release prerequisite is added. A retained check may only lose a floor or gain a fallback. | Technical | High | Open |
| C-004 | Generated indexes untouched | `docs/development/docs-retrieval-index.yaml` and `page-inventory.yaml` are regenerated by the post-merge bot (#8574 pattern), not by this Mission. | Technical | Medium | Open |
| C-005 | Verify before removal | Each item's provisional classification is checked against its live references before it is removed. | Technical | High | Open |
| C-006 | Landing authority | Merges and outward actions go through the Core and Wayfinder landers, with the Operator's confirmation. | Business | High | Open |

### Key Entities

- **Disposition**: Retain, Relocate, Reconcile, Preserve historically or Retire (debrief A.1).
- **Retired-decision index**: `docs/adr/RETIRED.md`, with id, last commit and successor per retired ADR.
- **Published route**: a URL in `site/url-baseline.txt` that must keep resolving.
- **Residual Narrative Authority**: superseded documentation that still steers work after its authority moved.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: None of the debrief's Retire items remain in the active `docs/` tree, apart from those recorded as retained with a reason. — [build] · no-op passable: no
- **SC-002**: Every retired ADR appears in `docs/adr/RETIRED.md`, and 100% of its entries resolve in Git. — [build] · no-op passable: no
- **SC-003**: Every baseline route resolves in the generated redirect map. — [ratchet] · no-op passable: yes, paired with SC-001
- **SC-004**: The retained docs checks pass, and each still fails a planted violation. — [ratchet] · no-op passable: no
- **SC-005**: One offer per owner (Charter, Open Packs, Events) and one Wayfinder PR exist. — [build] · no-op passable: no

## Assumptions

- The debrief's dispositions are accepted as the starting classification. Only items whose live references contradict them are retained.
- The Events ADRs `2026-10-22-1` and `2026-10-27-1` are retired (Operator confirmation, 25 Dec, AskUserQuestion). AGENTS.md and the charter link to them; those links are S1b-α's to change, and the Mission coordinates that before landing.
