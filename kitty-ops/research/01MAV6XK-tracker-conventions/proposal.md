# Cross-repo tracker conventions: inventory and proposal

Op `01MAV6XKAYQC1A54Z6RA3064NT` (Core, `spec-kitty dispatch`), 27 Dec 2026. **Read-only advice: nothing has been changed.**
The Operator confirms changes before anything is applied.

Repos: open-kitty/`spec-kitty` (Core), `spec-kitty-charter`, `open-packs`, `doc-kitty`, `spec-kitty-events`, `wayfinder`.
Six repos (the dispatcher confirmed on 27 Dec that "seven" was a slip). Core is both a target and the reference.

Counts come from the REST API on 27 Dec. They are written *open issues / closed issues / PRs* carrying the label.
Raw data: `inv/*.json`, `inventory.txt` and `drift.py` output in this scratchpad.

---

## 0. What is already decided (and so is not re-proposed)

- **22 Dec Operator ruling** (Core guide `docs/development/how-to/manage-issue-tracker.md#label-taxonomy`): "Core, Charter,
  Open Packs, Events and Wayfinder share one label taxonomy; `from:*` labels are Core-only. Charter keeps its own milestone
  model." **doc-kitty is not in it.** That is the largest gap this proposal closes.
- Native type (Task / Bug / Feature) is the only carrier of kind. `bug`, `enhancement` and `type:*` are retired.
- Wayfinder (22 Dec): its kinds map onto types. `area:*`, `impact:*` and four `needs:*` labels are its own. There is no
  `domain:*` in Wayfinder, and `duplicate` stays retired there.
- Events (Op `01MAF962`, 22 Dec): its kind labels were migrated to native types and the shared families were created.
  Six local labels (`documentation`, `invalid`, `wontfix`, `question`, `help wanted`, and `duplicate`) were "listed for
  a later decision".
- Core milestones M1–M13 are functional ("Done when"). Its release-numbered and non-delivery milestones are closed (#8404).

## 1. Inventory (summary)

| Repo | Labels | Open issues | Untyped | No `priority:` | No milestone | Open milestones | Tracker doc |
|---|---|---|---|---|---|---|---|
| Core | 72 | 662 | 25 | 30 | 31 | 13 (M1–M13) | `docs/development/how-to/manage-issue-tracker.md` (the authority) |
| Charter | 35 | 98 | 12 | 13 | 17 | 4 | `docs/development/issue-tracker.md`, `docs/plans/milestones.md` |
| Open Packs | 40 | 83 | 11 | 11 | 17 | 10 (outcome titles) | none (CONTRIBUTING covers only `pr:pause-ci`, `charter:*`); a doctrine styleguide `packs/spec-kitty-internal/styleguides/spec-kitty-tracker-labels` restates Core's scheme |
| doc-kitty | 44 | 107 | 3 | 3 | 3 | 12 (outcome titles) | none (AGENTS.md mentions only `pr:pause-ci`) |
| Events | 55 | 85 | **72** | **56** | **85** | 2 (both empty) | none (contributing guide covers only `pr:pause-ci`); `kitty-ops/01MAF962…-label-alignment.md` |
| Wayfinder | 34 | 21 | 4 | **21** | 21 | 0 | `docs/operations/repository-governance.md#labels`, `.github/labels.yml` |

- **Types.** Every repo uses only Task, Bug and Feature. I could not read the org's type list (the org API is refused in
  this session). The untyped and unprioritised issues are triage work for the per-repo sessions, not conventions.
- **Priority is a label in all six** (`priority:P0`–`P3`). Whether any GitHub Project also has a priority *field* could
  not be checked: the org Projects API is refused here. **Q-proj:** if a Project field exists, the label stays the
  authority.

### Drift on shared labels (against Core's name, colour and description)

`=` same colour, `d≠` description differs, `—` absent.

| Label | Charter | Open Packs | doc-kitty | Events | Wayfinder |
|---|---|---|---|---|---|
| `status:triage` / `ready` | = | = | = d≠ ("Awaiting Robert/controller triage…", "Unclaimed and unblocked") | = | = |
| `status:blocked` / `deferred` | = d≠ | = | = d≠ | = | = |
| `status:claimed` | — | 1D76DB (0/7/0) | FBCA04 (0/0/0) | — | — |
| `priority:P0`–`P1` | = | = | = d≠ (own scale: "Red main / security", "Breaks the demo path") | = | = |
| `priority:P2` / `P3` | = | = | **E99695 / F9D0C4** d≠ | = | = |
| `triage:*` (6) | = | = d≠ (short wording) | **none** | 3 d≠ | = (4 of 6, ruled) |
| `home:*` | lacks `home:charter`, **`home:events`**; d≠ | d≠ | **none** | d≠ | = |
| `home:doc-kitty` | — | — | — | — | — (exists nowhere) |
| `follow-up` | C5DEF5 d≠ ("closes not_planned after 21 days") | = d≠ | **none** | = d≠ | = |
| `pr:pause-ci` | = d≠ | D93F0B d≠ | FBCA04 d≠ | EDEDED, no description | — |
| `pr:p0-repro` | = | D93F0B d≠ | — | D93F0B d≠ | — |
| `epic` (legacy) | — | = d≠ (0/3/0) | 0E8A16 d≠ (0/3/0) | — | — |

The `pr:pause-ci` descriptions rightly differ: each describes its own repo's CI behaviour. I propose aligning only its colour.

## 2. Proposed shared vocabulary

**Principle:** one authority. Core's guide stays the single definition of the shared set (the 22 Dec ruling already
places it there). Each other repo's tracker doc *references* it and lists only its own families. No repo restates
the shared set. I propose no shared machine manifest now (see Q7).

### 2a. Common core: every repo, same name, colour and description as Core

| Family | Labels | Notes |
|---|---|---|
| Kind | native type Task / Bug / Feature | never a label |
| Priority | `priority:P0`…`P3` (B60205, D93F0B, FBCA04, 6E7781) | exactly one per open issue (scope: Q4) |
| Workflow state | `status:triage`, `status:ready`, `status:blocked`, `status:deferred` (+ "Reopen when:" line) | the assignee shows who is working an issue, not a label |
| Triage state | `triage:needs-decision`, `maybe-duplicate`, `needs-revision`, `stale`, `repro-needed`, `needs-investigation` | a repo may omit the two code-defect ones (`repro-needed`, `needs-investigation`), as Wayfinder does |
| Home | `home:core`, `home:charter`, `home:open-packs`, `home:events`, `home:wayfinder`, **+ `home:doc-kitty`** (Q1) | full set in every repo, own repo included (Core already does this) |
| Provenance (shared part) | `follow-up` | Charter's 21-day expiry rule stays as a *Charter rule* in its tracker doc. The label itself is shared. |
| Close reason | `duplicate` (except Wayfinder, as ruled) | `invalid`, `wontfix`, `question`, `help wanted`, `documentation` are retired; use the native close reason or `triage:*` |
| PR-side (where CI reads them) | `pr:pause-ci` (B60205), `pr:p0-repro` (B60205) | description is repo-local |
| Community (optional) | `good first issue` (Core's meaning), `feedback-welcome` | |

### 2b. Explicitly repo-specific families (allowed, documented in that repo's tracker doc)

| Repo | Own families |
|---|---|
| Core | `domain:*` (Core code domains), `from:*` (Core-only, ruled), `legacy:*`, concern labels (`reliability`, `usability`, `workflow`, `windows`), classification (`catfooding`, `tech-debt`, `tidy-up`, `design-spike`, `research`, `release`), full `pr:*` set |
| Charter | `domain:contract/service/testing/values`, `slice:A`–`G` (roadmap), `mutation-testing` (automation-filed), `tidy-up` |
| Open Packs | `domain:*` (own values), `charter:head`, `charter:main-red` (read by `charter-track.yml`), `status:claimed` (Core guide records that OP keeps it) |
| Events | `domain:events` (Q5), `base:stale` (PR triage), `squad:passed`/`squad:exhausted` (**read by `ci.yml`**, which gates the suite job on them), `status:frozen-event-horizon` (Q6) |
| doc-kitty | `nightly-smoke` (read by `nightly.yml`) |
| Wayfinder | `area:*`, `impact:*`, `needs:clarification/evidence/dialectic/reconciliation` (ruled) |

**Convention for the `domain:` namespace:** `domain:` means "the routing family of *this* repo's code". Its values are
repo-local, and no cross-repo meaning is implied. Wayfinder's `area:` is its equivalent.

## 3. Per-repo change list (with affected issues)

"Strip" means removing the label from the issues that carry it. "Delete" means deleting the definition once nothing
carries it. A rename keeps the issues attached.

### Core: nothing for this Op
Core *is* the reference. The only change is in the docs: widen "five repositories" to six and add `home:doc-kitty`, if
Q1 is approved. The open `epic` (63/108/0) and `meta-tracker` (1/21/0) labels, the 25 untyped issues and the 25
unlabelled issues belong to Core's triage session. I am also passing that session one drift item: the guide's
domain section still cites the chain `kernel <- charter <- {glossary,…}` and describes `domain:charter`, `domain:glossary`
and `domain:agent-profiles` as live code, although 4.0.0 removed it.

### Charter
- Create `home:charter` and `home:events` (both missing). Create `home:doc-kitty` (Q1).
- Align descriptions: `status:blocked`, `status:deferred`, `home:*` (3). Align `follow-up`'s colour to EDEDED, keeping the 21-day rule in the doc.
- Retire `documentation` (4/17/0): route the issues to `domain:*`, or keep them unrouted. **Q3** (Charter has no `domain:docs`).
- Docs: `docs/development/issue-tracker.md` Rule 7 adds "labels follow the shared taxonomy (Core guide); Charter's own: …".

### Open Packs
- Align the descriptions of the six `triage:*`, the five `home:*`, `follow-up` and `good first issue`, and the colours of `pr:pause-ci` and `pr:p0-repro`.
- Delete `invalid`, `wontfix` and `help wanted` (0/0/0 each). Delete `epic` once Q2 is settled (0/3/0, legacy).
- Create `home:doc-kitty` (Q1).
- Docs: add a tracker section to `CONTRIBUTING.md` (or `docs/guides/contributing.md`) that references the Core guide and lists OP's own labels.
  **Flag for OP's own upkeep:** the doctrine styleguide `spec-kitty-tracker-labels` still lists `deferred` as a live
  secondary label (now `status:deferred`) and restates Core's set. It should point at the shared authority instead of
  copying it. That is a content PR in open-packs, outside this Op.

### doc-kitty: the largest change (it joins the taxonomy, Q1)
- **Kind labels → native type.** Every carrier is already typed, so these are strips only: `bug` (1/14/0), `enhancement` (12/29/0), `chore` (2/1/0), `documentation` (2/4/0). Then delete them.
- **Align** `status:triage`/`ready`/`blocked`/`deferred` and `priority:P0`–`P3` to Core's description and colour (P2 E99695→FBCA04, P3 F9D0C4→6E7781). **Q8:** doc-kitty's priority scale has its own meaning ("Breaks the demo path"); confirm it adopts Core's.
- **Create** the six `triage:*` (or four), the six `home:*` and `follow-up`.
- **Delete, carried by nothing open** (closed-issue counts in brackets): `from:ci`, `from:controller`, `from:groom`, `from:implementer` [1], `from:merge`, `from:qa`, `from:review` [4], `from:squad` [3] (`from:*` is Core-only); `squad:exhausted`, `squad:majors`, `squad:passed`, `squad:running`, `ready-for-squad`, `needs:implementer`, `needs:merger`, `qa:hold`, `ci:green`, `ci:red`, `taken-by-human`, `status:claimed`, `track:convergence` (all 0/0/0); `severity:major` [1], `severity:minor` [7]; `question`, `invalid`, `wontfix`, `help wanted` (0/0/0); `epic` [3].
  That is 28 definitions, no open issue, 20 closed issues and 0 PRs. Stripping labels from closed issues loses only history. **Q2:** strip and delete, or keep the closed-history carriers as Core keeps `legacy:*`?
  No workflow or script in doc-kitty reads any of these labels. Whether an *external* factory or controller still reads `qa:hold`, `squad:*` or `status:claimed` is not established (**Q9**).
- Keep `nightly-smoke` (read by `nightly.yml`), `duplicate`, `good first issue` (align its description), and `pr:pause-ci` (align its colour).
- Docs: add `docs/development/issue-tracker.md` (or a section in AGENTS.md) that references the Core guide and lists `nightly-smoke`.

### Events
- **Delete, carried by nothing open:** `__groom_probe__` (0/0/0), `goal:live-work-now` (0/1/0), `mvp` (0/5/0), `p1-decision:close-if-stale`/`defer`/`keep`/`split` and `p1:verified` (0/10 closed in all), `stage:accepted`/`implemented`/`merged`/`verified` (0/4/0), `from:groom` (0/5/0), `hold:review`, `ready-for-squad`, `needs:implementer`, `squad:majors`, `squad:running` (0/0/0), and the six labels deferred on 22 Dec: `documentation` (0/6/0), `invalid`, `wontfix`, `question`, `help wanted` (0/0/0). Keep `duplicate`.
  That is 23 definitions, no open issue and 31 closed issues. Stripping closed history is again Q2.
- `from:squad` (4/4/0): `from:*` is Core-only, so map it to `follow-up` on the 4 open issues and delete it. **Q10.**
- `ci:green` (0/0/7) and `ci:red` (0/0/1) are on PRs only. No workflow reads them. Delete, or Q9 if a factory sets them.
- Keep `squad:passed` (0/0/6) and `squad:exhausted` (0/0/1): `ci.yml` gates its suite job on them. Retiring them needs a
  workflow change first. **Q11.**
- Give `pr:pause-ci` a colour and description. Align the colour of `pr:p0-repro` and the descriptions of the `triage:*` (3) and `home:*` (5). Create `home:doc-kitty` (Q1).
- `domain:events` (32/44/1): **Q5.**
- `status:frozen-event-horizon` (6/2/0): **Q6.** The six issues (#256, #163–#167) touch Events 13 (#436). The Wayfinder comparison says not to relabel them while #443 is in draft.
- Docs: add a tracker section (e.g. `docs/guides/contributing.md#issues`) that references the Core guide.

### Wayfinder
- Create `home:doc-kitty` (Q1). Nothing else: the 22 Dec ruling is applied live (the manifest and the live labels match).
- Docs: `repository-governance.md#labels` and `.github/labels.yml` gain `home:doc-kitty` if Q1 is approved.

### Totals (if every recommendation below is accepted)
About 60 label definitions are deleted (28 in doc-kitty, ~23 in Events, ~4–5 in Open Packs, 1 in Charter, 1 in Events
via `from:squad`). No open issue loses information: the 17 open doc-kitty kind-label carriers are already typed, and the
4 Events `from:squad` issues become `follow-up`. About 6–12 definitions are created per repo outside Core, and about
25 descriptions or colours are aligned.

## 4. Milestone conventions

What I observe:

- **Core:** M1–M13, outcome titles, each with a "Done when: …" description. Release numbers appear only in the
  release-qualification milestones M1 and M2. Non-delivery buckets are retired.
- **Charter:** keeps its own milestone model (ruled). It has 2 delivery milestones ("Integration (responsibility
  transfer)", "Charter capability") and 2 non-delivery buckets ("Infra & Enablers", "Backlog").
- **Open Packs and doc-kitty:** outcome-sentence titles with "Done when" descriptions, unnumbered. Their release-numbered milestones are closed.
- **Events:** "4.0" (0 open / 9 closed) and "Live Work NOW (post-launch)" (0 open / 1 closed) are open but empty, and 85 of 85 open issues have no milestone.
- **Wayfinder:** no milestones.

Proposed conventions, for the per-repo sessions to propose milestones against:

1. A milestone names an **outcome**. Its description begins with `Done when: …`, followed by what is true when it closes. It is never a release number. Release timing lives in Projects or the docsite planning pages.
2. A release number appears in a title only on a **release-qualification** milestone, and only as a qualifier (Core M1 and M2 pattern).
3. **Every open issue has exactly one milestone** in the delivery repos (Core, Open Packs, doc-kitty, Events; Charter by its own model). Wayfinder is Q12.
4. **No non-delivery buckets** ("Backlog", "Infra & Enablers") outside Charter, whose model is ruled. A deferred issue uses `status:deferred`, not a bucket.
5. **Numbering:** Core keeps its `M<n>` prefixes, because other documents cite them. The other repos use plain outcome sentences (as OP and doc-kitty already do). **Q13:** should every repo number its milestones?
6. Close empty, release-numbered milestones instead of reusing them: Events "4.0" and "Live Work NOW (post-launch)". The Events session proposes the replacements.
7. A child issue need not share its parent's milestone (Core rule, applies everywhere).

## 5. Decisions for the Operator

| # | Decision | Recommendation |
|---|---|---|
| **Q1** | Bring **doc-kitty** into the shared taxonomy, and add `home:doc-kitty` in all six repos | Yes |
| Q2 | Strip retired labels from *closed* issues and delete them, or keep the closed-history carriers | Strip and delete. These are process labels; Core deletes retired process labels outright and keeps `legacy:*` only for retired code areas |
| Q3 | Charter's `documentation` (4 open): route to a domain, or create `domain:docs` in Charter | Strip it. Create a Charter `domain:docs` only if the Charter session wants one |
| Q4 | Is one `priority:` per open issue required in every repo? | Yes in the delivery repos; Wayfinder decides (0 of 21 carry one today) |
| Q5 | Events `domain:events` (32 open), a single-value domain family | Keep it as the start of an Events domain family only if the Events session proposes more values; otherwise strip and delete it |
| Q6 | Events `status:frozen-event-horizon` (6 open) is a fifth `status:` value | Map it to `status:deferred` with a "Reopen when: Operation Event Horizon freeze lifts" line, then delete it |
| Q7 | Shared machine manifest (e.g. Core `.github/labels.yml`, applied per repo) | Not now. The Core guide stays the authority; revisit if drift recurs |
| Q8 | doc-kitty adopts Core's priority meanings and colours | Yes |
| Q9 | Does any external factory or controller still read `qa:hold`, `squad:*`, `ci:green`/`ci:red` or `status:claimed` in doc-kitty or Events? | Needs the Operator's knowledge; nothing in the repos reads them |
| Q10 | Events `from:squad` (4 open) → `follow-up` | Yes |
| Q11 | Events `squad:passed`/`squad:exhausted` gate `ci.yml` | Keep them for now as repo-local labels; retiring them is a CI change for the Events session |
| Q12 | Do milestones apply to Wayfinder? | The Wayfinder session proposes; architecture knowledge may not need delivery milestones |
| Q13 | Milestone numbering | Optional per repo, with a repo letter (Core `M`, Events `E`), all or none (revised after the Events proposal) |
| Q14 | Open Packs `status:claimed` (0/7/0): keep it (as Core's guide records) or retire it under the assignee rule | Retire it, for one convention. This reverses an earlier note, so the Operator should confirm |

### Added after the Wayfinder session's comparison (`open-kitty/wayfinder` `ops/triage-first-pass-2026-12-27`, `kitty-ops/research/triage-first-pass-2026-12-27/labels.md`)

That comparison agrees with sections 1–3 on every count I checked. It adds:

| # | Decision | Recommendation |
|---|---|---|
| Q15 | `triage:needs-revision` has two meanings. Core's label says "Scope/spec needs rework", while `priority:P2`'s description and Open Packs' label say "guessed priority" | Keep the scope meaning. For a guessed priority, use `status:triage` (still untriaged) and change P2's description to match, in all six repos |
| Q16 | Who sets `status:triage`? Core calls `status:*` "set by a person" but tells a triage pass to remove it, and Wayfinder's issue forms set it | Issue forms (or the filer) set it, and a triage pass removes it. Say so in Core's guide |
| Q17 | `priority:P0`'s text ("Bug: release-blocking defect…") fits code repos, not Wayfinder | Keep the shared text. Wayfinder's governance page already says P0 means top priority there |
| — | **Type rule** for setting a type before stripping a kind label: Bug = wrong against a stated contract; Feature = new capability, including every epic; Task = everything else (a pending decision = Task + `triage:needs-decision`) | Adopt it as the shared rule in Core's guide |

Also for the Core triage session: `domain:orchestrator` is still on 8 open issues although its API was withdrawn (#8569). For the Wayfinder session: `triage:needs-decision` is unevenly applied (#10, #24, #132).

### Added after the doc-kitty session's gaps (27 Dec)

- It reports `bug`/`enhancement` on "about 25 issues". Live counts on 27 Dec: `bug` is on 1 open and 14 closed issues, `enhancement` on 12 open and 29 closed. All 13 open carriers are already typed. The plan in section 3 (strip, then delete) stands.
- **Q18: doc-kitty has no routing family.** Recommendation: the doc-kitty session proposes a small repo-local `domain:*` set (for example renderer, diagrams, validators, agent-retrieval, ci), as Charter and Open Packs did. It stays repo-local, and nothing should be borrowed from Core's values.
- **Q19: no "needs design or ADR" marker.** Recommendation: add no new shared label. A pending call uses `triage:needs-decision`. Design work that is not yet decided uses Core's `design-spike`, if the Operator wants it in the shared set; otherwise a repo-local label.
- The fleet-era labels are covered by section 3 (28 deletions).
- Milestones: doc-kitty's 12 functional milestones already meet section 4, and none is proposed. Its rejection of an "Open Kitty theme" milestone (neutrality) is consistent with section 4. Wayfinder's triage recommends no milestones (its D-1), which is Q12 under section 4.3.

### Added after the Events session's gaps and milestones (27 Dec)

| Gap | Recommendation (no new shared label) |
|---|---|
| "Resolves when PR/release X lands" (19 issues) | When X is an issue, use a native `blocked_by` link. When it is a PR or a release, use `status:blocked` with a `Depends on:` line in the body (Charter's wording). Make that wording shared. |
| In-flight work owned by another session | Record it with the assignee when the owner is a person. For a session, put a `Claimed by: <session/Op>` comment and no label. This is consistent with retiring `status:claimed` (Q14). |
| Release line (`v*` library vs `service-v*`) | **Q20:** give Events a two-value repo-local routing family, for example `domain:library` and `domain:service` (or split by contract, client and service). This also settles Q5: replace the single-value `domain:events` with these values. |
| `home:doc-kitty` | Q1 |
| Stale `status:ready` on #43 and #72 | Per-repo triage; no convention change |

**Events milestones E1–E6** (each with a "Done when" line) meet section 4:
- E1 is a release-qualification milestone ("13.0.0 released"), which section 4.2 allows.
- Parking E7 (#417) as `status:deferred` instead of a bucket follows 4.4.
- Closing "4.0" and "Live Work NOW" follows 4.6.

Their `E<n>` prefix bears on Q13. **Revised Q13 recommendation:** numbering is optional per repo, with a repo letter so that numbers never collide across trackers (Core `M<n>`, Events `E<n>`). A repo either numbers all its milestones or none of them.

### Added after the Core session's milestone gap (27 Dec)

No Core milestone fits Charter-consumption work that comes after 4.0. For example, #8380 ("Render the anti-patterns in force in review prompts, from the governance Charter returns") currently sits in M7 Successor architecture, whose "Done when" names Keystone D8 and the Events-service integration, not Charter consumption.

**Convention 4.8 (new):** a release-qualification milestone holds only the issues its "Done when" names. When the same outcome continues after that release, it gets its own functional sibling milestone. It is not parked in the qualification milestone, nor in an unrelated one.

**Q21:** create Core **M14 Governance delivered at every step**. Draft "Done when": every governance input a Mission step needs (directives, tactics, anti-patterns, profiles in force) comes from the Charter provider and is delivered at the step that uses it, with no local fallback, and the transitional limitations M1 recorded are closed or explicitly accepted. Candidates to move there include #8380. The Core session confirms the issue list. Alternative: widen M1's "Done when". I advise against it, because M1 is a release gate.

### Added after the Core triage's label notes (`claude/core-issue-triage-1798357032`, `kitty-ops/research/01MAV6X9H6DYWXWG7DJBYR9NGE/core-issue-triage-2026-12-27.md`)

| Note | Recommendation |
|---|---|
| `domain:charter` has no code domain since `src/charter` was deleted (it is on 7 open issues) | **Q22:** rename it to `domain:governance-provider`, covering `core/governance_provider.py`, `core/charter_provider.py` and the client pin. Move `domain:glossary` (1 open) and `domain:agent-profiles` (5 open) to `legacy:*`, and `domain:orchestrator` (8 open, API withdrawn in #8569) to `legacy:orchestrator`. Re-home those open issues to the domain whose code their fix edits (Core triage). |
| "Owned by an in-flight umbrella", "supersede once N lands" | No label. Use a native sub-issue under the umbrella plus `blocked_by N`, and a `Supersede when: N lands` line at the top of the body. This is the same route as the Events gap ("resolves when X lands"). |
| Nightly escalation stamps every red as a P0 Bug | Core-local, and a code change rather than a convention: `nightly_escalation.py` is Core's. Until it changes, triage moves a stale-test red to `triage:needs-investigation` and retypes it after diagnosis. Flag for the Core session. |
| Defect only in an old, unpatched release (#8397, #8461) | **Q23:** close as `completed` when main is fixed, citing the version that carries the fix. Close as `not_planned` only when no fix is wanted. No label. |
| Deferral: open `status:deferred` against closing `not_planned` with a trigger | **Q24:** `status:deferred` (open, with `Reopen when:`) means "wanted, not now". Closing `not_planned` means "not wanted"; a closed issue carries no trigger. One rule for all six repos. |
| `design-spike` and `research` used as synonyms | **Q25:** merge `research` (6 open / 16 closed / 1 PR) into `design-spike` and describe it as "design or research needed before implementation". It is offered in the shared set as optional; this also answers doc-kitty's Q19. |
| Harness adaptation has no marker apart from `domain:skills` | No new Core label: harness adaptation is code in `skills/` and `agent_utils/`. Wayfinder's `area:harness` carries the architectural responsibility. Revisit if Core grows a distinct harness module. |
| Partly-residue issues carry no `legacy:*` | The rule stands: `legacy:*` only on closed issues. A live part keeps the domain its fix edits. |
| Missing `domain:*` on 15 open issues; stale `triage:needs-revision` and `status:triage` | Per-issue triage (Core session). |
| #2771's other half is in the closing org (`spec-kitty/spec-kitty-open-packs#217`) | Re-file it in `open-kitty/open-packs` with a `Moved from` header (the Core guide's move rule). |

## 6. Inputs still wanted from the per-repo sessions (via the dispatcher)

- Label gaps they meet while triaging, especially Events (Q5, Q6, Q11) and doc-kitty (Q8, Q9).
- Their milestone proposals, to check against section 4.
- The Wayfinder sub-agent's label comparison, to reconcile with section 1.

## 7. How to apply, once approved (not done)

For each repo: create the missing labels, align descriptions and colours, then strip and delete the retired ones (deleting
only labels nothing carries, re-scanned immediately before). Then one docs PR per repo for its tracker doc, routed to
the Lab lander, with Charter's going to the Charter lander. Core's guide change ("six repositories", `home:doc-kitty`)
is a Core docs PR.
