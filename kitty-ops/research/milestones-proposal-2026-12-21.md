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

## Applied: assessment of Infra & Enablers and Backlog (21 Dec 2026, Op `01MAD0GK`)

Six planner-priti agents assessed all 197 open issues (74 in Infra & Enablers, 123 in Backlog), read-only. Per-issue results: `milestone-assessment-infra-backlog-2026-12-21.tsv`.

Verdicts:

| Verdict | Issues |
|---|---|
| Relevant | 162 |
| Needs reproduction | 10 |
| Superseded once #8393 lands | 10 |
| Superseded on main | 6 |
| Delivered | 5 |
| Duplicate | 2 |
| Wrong home | 2 |

Urgency: 10 SOON, 46 NORMAL, 141 LOW.

Applied on the Operator's confirmation:

- **#8398 filed** (P0 Bug, M1). The nightly has been red since 17 Dec: in full mode, the warm-up resolves spec-kitty-events from PyPI (11.5.0), but pyproject requires `>=12` from the release index. Every full module shard fails at warm-up, nothing was escalated, and the release's nightly gate cannot pass.
- **13 issues closed.**
  - Completed: #6133, #3481, #2340, #849, #668.
  - Not planned: #6050, #4027, #1224, #1225, #1226, #1227.
  - Duplicates of #1746: #1743, #1733.
- **9 issues set to close with #8393.** #8393's body now closes #6003, #5817, #5658, #3789, #3551, #3251, #2760, #2480 and #2661, and each issue has a triage comment.
- **41 milestone moves.** Each moved issue has a comment giving the reason.
  - Into capability milestones: M3 (14), M4 (9), M5 (1), M6 (2), M7 (9).
  - Between Infra and Backlog: 6.
- **10 SOON items raised to P1:** #8204, #8135, #5344, #5264, #3535, #3440, #2961, #2703, #2315, #1238.
- **26 narrowing notes** posted as comments; no issue body was edited.

Still open:

- Transfers: #782 to open-packs, and #1001 to Wayfinder (the Architect's call).
- Re-reproduce the 10 stale items.
- Check #3463's residual (`ci-module-registry.yml:638`) before closing it.

## Applied: milestone clean-out (21 Dec 2026, Op `01MAD180`)

The Operator's direction: close the release-numbered and non-functional milestones and move entirely to functional milestones. Release timing moves to GitHub Projects or the docsite planning pages, not to milestones.

- Created M8–M13, as defined in `functional-milestones-2026-12-21.md`:
  - M8 CI and verification tell the truth
  - M9 Agent harnesses and skills
  - M10 Cross-platform parity
  - M11 Operator experience and authoring
  - M12 Maintainable core
  - M13 Responsive CLI
- Eight planner-priti agents worked through the 495 open issues in #16, #15, #12, #8 and #4. Six fully assessed #12, #8 and #16 (346 issues); two homed #15 and #4 (149 issues), reusing the earlier assessment. Per-issue results are in `milestone-cleanout-assessment-2026-12-21.tsv`.
- 488 issues moved to their functional milestone. The 43 that Saving Grace supersedes went to M1, and #8393's body now closes them (48 `closes` lines in total).
- 5 issues closed:
  - completed: #7942, #7257, #5043
  - duplicate: #5956 (now tracked by #8389)
  - not planned: #3463
- Transfers:
  - #782 → open-packs#462
  - #1001 → wayfinder#130
  - Each was recreated with a "Moved from" header, its full body and a summary of its comments; the original was closed with a forward link.
- Escalated to P0 by the Operator: #7862, #5723, #5764, #5458 and #5464. Each still needs a red-first `p0_repro` PR.
- Raised to P1 (take soon): #8056, #7909, #7883, #5319. The other take-soon items were already P1 or P0.
- #8391 moved to M2.
- Closed milestones: #16, #15, #12, #8, #4, #11 ("4.0.0 release scope") and #13 ("Live Work NOW").
- Comments: 103 posted, for narrowings, Saving Grace closes and closes. Plain moves got no comment, to stay inside GitHub's content-creation limits; the milestone change shows in each issue's timeline, and the per-issue reasons are in the TSV.

Open milestones after the clean-out:

| Milestone | Open issues |
|---|---|
| M1 | 46 |
| M2 | 1 |
| M3 | 164 |
| M4 | 51 |
| M5 | 25 |
| M6 | 6 |
| M7 | 32 |
| M8 | 53 |
| M9 | 36 |
| M10 | 10 |
| M11 | 41 |
| M12 | 55 |
| M13 | 5 |

Follow-ups:
- About 200 open issues have no milestone yet; under the rule that every open issue has one, they need a homing pass.
- The P0 Bugs #8386, #8392 and #8398 have no milestone, or are in M1.
- `docs/development/how-to/manage-issue-tracker.md` and the triage skill still describe the old milestones. A docs PR should add `docs/plans/milestones.md` and record the rule "every open issue has one functional milestone; release timing lives in Projects or the docsite".

## Applied: homing of the unmilestoned issues (21 Dec 2026, Op `01MAD3F1`)

- **Scope.** Four planner-priti agents assessed, read-only, the 204 open issues that had no milestone. Per-issue results are in `milestone-homing-assessment-2026-12-21.tsv`.
- **Moves.** Every issue went to its functional milestone. The 18 issues that Saving Grace makes obsolete went to M1. Comments were posted only on narrowings and on the Saving Grace items.
- **Closed as completed** (Operator-confirmed): #7122, #7056, #5502.
- **#8393.** Its body now closes 13 more issues, 61 in total.
- **Escalated to P0 by the Operator:** #5465, #5756, #7734. Each needs a red-first `p0_repro` PR.
- **`status:triage` removed** from #8389, #8387, #8242 and #8192 on the Operator's instruction.
- **Also today.**
  - The tracker guide was updated in draft PR #8404.
  - The open-packs triage doctrine update is filed as open-packs#463.
  - The updated `spk-issue-triage` plugin was handed to the Operator to save.
- **Result.** Every open issue has a functional milestone except #8402, which was opened after this pass.
- **Remaining gaps.**
  - 23 open issues have no native type, and 6 have no priority.
  - 36 issues carry `triage:needs-decision`.

## Applied: types, priorities and #8402 (21 Dec 2026, Op `01MAD4619`)

- Set a native type on all 23 open issues that lacked one: 11 Bug, 8 Task, 4 Feature.
- Added a priority to the 6 that had none: P2 on #8402, #8400, #8399 and #8397; P3 on #8179 and #8177.
- Triaged #8402. It is now a Task at P2, in M11, with `domain:docs` and `triage:needs-decision` (the Operator decides, folder by folder, whether historical docs are pruned, archived or kept). `status:triage` was removed.
- Removed `triage:needs-decision` from #8177. The Architect confirmed Option A on 13 Dec, so that decision is made.
- Flagged as P0 candidates and **not** escalated:
  - #8397 (a failed 3.2.7 upgrade commits its partial changes and drops charter activations);
  - #7905 (`retrospect create` reports success but records an empty retrospective; borderline);
  - #7883 (already P1: the pre-review gate fails open).
- Result: every open issue now has a type, a priority and a functional milestone.

## Pending: decision-queue pass, after #8393 lands

The Operator asked for it on 21 Dec, to run once Saving Grace lands. For each issue that carries `triage:needs-decision`: state the decision in one line, give the options, mark any that today's rulings have already answered, and recommend one. The Operator answers in batches of four. Record each ruling on its issue and remove the label. 35 issues carry the label.

## Applied: M12 disposition and P1 escalations (21 Dec 2026, Op `01MAD4YE`)

- On the Operator's instruction, #8397 and #7905 were raised to P1 (not P0).
- The Operator revised M12's "Done when". Ratchets at zero presupposed that the ratchets are legitimate, which contradicts the findings of Saving Grace, Operation Canary and #8399. The new criterion: Core's structural liabilities have been assessed and either retired, remediated or explicitly accepted, and retained constraints and verification protect identifiable, relevant guarantees without obstructing legitimate evolution.
- The milestone description now carries the disposition principles. Every open M12 issue (77) received a note: its presence in M12 does not commit anyone to its originally proposed solution.
- No remediation work is commissioned.
