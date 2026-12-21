# Proposal: feature-based milestones for Core

Prepared 21 Dec 2026 in Op `01MACZAZ` (planner-priti), at the Operator's request. **Nothing has been applied.** Milestones stay as they are until the Operator approves this proposal.

## The model, adopted from Charter

Charter's model is set out in `docs/plans/milestones.md` and `docs/development/issue-tracker.md` Rule 7 of open-kitty/spec-kitty-charter:

- There are a few milestones, and each is defined by what is true when it closes (its "Done when"), not by a version number.
- Two milestones are not delivery targets: Infra & Enablers, and Backlog.
- Every open issue has exactly one milestone.
- A plan page records the definitions and the distribution, and is refreshed on each triage pass.

## Proposed milestones

| Key | Milestone | Done when |
|---|---|---|
| M1 | Core consumes governance (4.0.0rc10) | #8393 (Saving Grace) is merged, Core runs on the rc.7 Charter client, declared requirement kinds are consumed (#8389), and the stated transitional limitations are recorded. |
| M2 | Governed Charter integration qualified (4.0.0) | Core 4.0.0 passes the governed Charter integration qualification (Wayfinder answer A2), and no open P0 Bug remains. |
| M3 | Missions land honestly | A Mission plans, implements, reviews, consolidates or PR-lands, and records its landing on every supported topology, target and clone arrangement, using spec-kitty commands alone. This includes checkout ownership (the 21 Dec ruling), Op-record placement, backfill and the commit surface. |
| M4 | Review and approval say what happened | Approvals, review independence, guards and attestations record the review actually performed, and every legitimate case has an unforced route (the proportionate-review ruling of 13 Dec). |
| M5 | Upgrade and project identity | Every project state (uninitialised, historical, damaged, global config, in-flight Missions) is identified and has a supported upgrade or salvage route. |
| M6 | Release and distribution integrity | Release artefacts, tags, checksums and install routes are reproducible and verifiable, and cannot resolve foreign packages. |
| M7 | Successor architecture | Keystone D8 definition-driven execution, plus Events-service integration. Not a 4.0.0 gate. This replaces "5.0 successor architecture". |
| Infra | Infra & Enablers | Not a delivery target: CI, test infrastructure, docs tooling, tech debt and hygiene. |
| Backlog | Backlog | Not a delivery target: validated work and ideas not yet committed to a capability. |

Two existing milestones would close:
- "Live Work NOW" (0 open issues; a retired hosted surface).
- "4.0.0 release scope", once its contents move to M2.

"4.0.0 release scope", "CLI 4.x stable", "4.x Work", "Product backlog", "Infra & Enablers 4.x" and "5.0 successor architecture" are replaced by the set above. Renaming an existing milestone keeps its issues; closing one does not.

## Draft distribution of the 744 open issues

The full list is in `milestone-distribution-2026-12-21.tsv`: issue, proposed milestone, confidence, current milestone, reason and title.

**Method.** The placement is a heuristic over current milestones, labels (domain:*, priority, status:deferred, release) and native type. It is **not** a per-issue reading.
- High confidence means a direct mapping from the current milestone.
- Medium means a domain signal.
- Low means a weak signal; these issues need a reading before they are applied.

| Milestone | Issues | High | Medium | Low |
|---|---|---|---|---|
| M1 | 1 | 1 | 0 | 0 |
| M2 | 3 | 3 | 0 | 0 |
| M3 | 219 | 0 | 192 | 27 |
| M4 | 34 | 0 | 34 | 0 |
| M5 | 27 | 0 | 27 | 0 |
| M6 | 1 | 0 | 1 | 0 |
| M7 | 8 | 7 | 1 | 0 |
| Infra | 131 | 74 | 57 | 0 |
| Backlog | 242 | 117 | 10 | 115 |
| SWEEP | 78 | 0 | 0 | 78 |

`SWEEP` is not a milestone. It marks 78 open issues on the charter, skills, agent-profile and glossary surfaces that #8393 removes from Core. They need a supersession sweep against the Saving Grace lane before they get a home, and many will close rather than move. The first triage pass already found #5193, #5807, #4634 and #5956 to be likely superseded.

## Current → proposed

| Current milestone | Proposed | Issues |
|---|---|---|
| CLI 4.x stable | M3 | 146 |
| Product backlog | Backlog | 123 |
| Infra & Enablers 4.x | Infra | 74 |
| - | M3 | 73 |
| CLI 4.x stable | SWEEP | 52 |
| 4.x Work | Backlog | 44 |
| - | Backlog | 39 |
| - | Infra | 38 |
| CLI 4.x stable | Backlog | 36 |
| - | SWEEP | 26 |
| CLI 4.x stable | M4 | 25 |
| CLI 4.x stable | Infra | 19 |
| CLI 4.x stable | M5 | 17 |
| - | M5 | 10 |
| - | M4 | 9 |
| 5.0 successor architecture | M7 | 7 |
| - | M2 | 2 |
| - | M6 | 1 |
| - | M7 | 1 |
| - | M1 | 1 |
| 4.0.0 release scope | M2 | 1 |

## Proposed sequence (each step needs the Operator's go-ahead)

1. The Operator approves the definitions and names. Then create M1–M7 and rename "Infra & Enablers 4.x" to Infra & Enablers and "Product backlog" to Backlog; a rename keeps the issues.
2. Move the high-confidence mappings in bulk: 4.0.0 release scope → M2, 5.0 successor → M7, and the two renames.
3. Run the SWEEP: a squad pass against `feat/core-consumes-only` (or main, once #8393 merges). It closes what is superseded and homes the rest.
4. A squad reads the low-confidence issues (about 220) and places them. The medium ones are spot-checked.
5. Distribute "CLI 4.x stable" and "4.x Work" per the table, then close those milestones and "Live Work NOW".
6. Add `docs/plans/milestones.md` to Core with the definitions and the distribution, and update `manage-issue-tracker.md` (its Milestones section) and the triage skill to the rule "every open issue has one milestone".

Open questions for the Operator:
- Should "4.x Work" (44 hosted-collaboration and product issues) go to Backlog, or get its own capability milestone?
- Is M3 (about 219 issues) too broad? It could split into "Topology and checkout ownership" and "Landing and records".
- Should M1 and M2 be separate milestones, given rc10 and 4.0.0?

## Applied: step 1 (21 Dec 2026, Op `01MAD0F9`, on the Operator's approval of the milestone set)

- Created milestones #17 to #23 (M1 to M7), each with its "Done when" description.
- Renamed #15 "Infra & Enablers 4.x" to "Infra & Enablers" (74 open) and #4 "Product backlog" to "Backlog" (123 open). The renames kept their issues.
- Approving the set as proposed answers two of the open questions: M1 and M2 stay separate, and M3 is not split. The "4.x Work" question is still open.
- No issue has moved yet; that starts with steps 2 to 5.
