# Operation Unshackled Kitty — Delegate B: Mixed lanes & consolidation axes (Q2, Q6)

Read-only research. Core `open-kitty/spec-kitty` @ `dfb06b81` (shallow clone, 50 commits: local `git log` churn not computable; used GitHub REST and ADR-recorded counts instead). Wayfinder read-only. Instrument: spec-kitty 4.0.0rc9.

## Profile and boundaries applied
`paula-patterns` in **squad-delegate mode** (no scout swarm). Applied: DIRECTIVE_001 (identify the owning boundary before recommending), DIRECTIVE_044 / single canonical authority, the Purpose-before-proxy directive (generating constraint before compensating mechanism; "do not introduce additional enforcement"), avoidance boundary (no production patching, no taste-only review). Charter context for `plan` loaded (bootstrap; summary truncated by the tool at 8/162 bullets — noted, not chased).

## Builds on (not redone)
- **Operation Switchyard** (Wayfinder `docs/research/operation-switchyard.md`): role table Target/Contribution/Coordination per topology (:216-290); "binds a work package's evidence to its lane's history … two WPs claimed in parallel on one lane is a known residual" (:268-274); SO-11 (`SINGLE_BRANCH_*` twins), SO-13 (pinned merge env → confirmed data-loss defect); **AD-2** (converge topologies), **AD-6** (git variant support: `merge=union`, `merge.renormalize`), **AD-7** (keep/retire `--dependency-ref`, `--commit-to-target`, **canceled-content attribution**) (:635-643). I add an axis inventory and the generating-constraint reading; I do not re-litigate AD-2/6/7, I feed them.
- **Hidden Treasure** `capability-assessment.md` probes P-3/P-5/P-6 (:250-275): "the heavy machinery did observable work" — the opposed evidence I must answer.
- **Crime Scene** `00-synthesis.md`: consolidation src 23.7k→38.6k, tests 49.8k→83.7k lines in <2 months (:167); "consolidation reconciliation axes … Not examined as stated" (:364) — this report is that examination.
- **Hidden Treasure** `evolutionary-options.md` §7 (:189-200): orchestrator-API has a second executor without rollback.

## Evidence key
[C] corroborated first-hand (file:line / API output). [I] inference. [U] unverified.

---

## 1. Quantities [C]
| Measure | Value | Source |
|---|---|---|
| consolidation source | 66 modules, **39,152 lines** | `wc -l src/specify_cli/consolidation/*.py` |
| consolidation tests | **91,234 lines** (2.3× source) | `find tests -path '*consolidation*' -name 'test_*.py'` |
| axis-specific modules (attribution/bound/windows/guard/planning walk/evidence/attestations) | ~10.0k lines | wc of 16 named modules |
| canceled-content family (`reconciliation_canceled` 839 + `wp_attribution` 1085 + `line_attribution` 386 + `canceled_attestation` 212) | **2,522 lines** | wc |
| strict `xfail` residuals in tests/consolidation | **10**; **7 of 10** in the canceled-content axis | grep |
| distinct quoted UPPER_SNAKE codes in consolidation | 88 | grep |
| refusal/state codes (selected prefixes) in consolidation+lanes | 39 | grep |
| fix share of `reconciliation.py` commits before #7403 | **43 of 57** | ADR 2026-11-08-2:39-41 |
| distinct "window/base" notions in the gate | **9** | ADR 2026-11-08-2:39, §10 :332 |
| ADR 2026-09-29-1 (closed world) amendments/follow-ups | **13** in 10 weeks, 764 lines | `grep '^## '` |
| ADR 2026-10-04-5 (approval stamp) amendments | 9 | same |
| CLAUDE.md "Consolidation & Preflight" section | 47.6 KB of 143 KB (**33%**) | CLAUDE.md:576-655 |
| Issues (title/keyword, consolidate/reconciliation/canceled/squash/mixed) | 292; by month Sep 57, Oct 76, Nov 80, Dec 22 | REST search |
| Sub-epic #7358 "gate soundness" | 29 children, **19 open** | REST sub_issues |
| Epics #5001/#7359/#7360/#7362 | 67/6 open, 20/10, 19/8, 6/4 | REST |

Title heuristic [I, rough]: 74 of 292 titles read as over-refusal ("refuses/blocks/false-FAIL"), 43 as under-refusal ("exit 0/ships/launder/not judged"). Both directions keep producing defects.

## 2. Q2 — shared execution vs contribution isolation

### Generating constraint [C + I]
Lane computation (`src/specify_cli/lanes/compute.py:1-13, 1001-1052`) unions WPs into one lane on (1) owned-files overlap, (2) a **keyword "surface" heuristic over WP body text** (`infer_surfaces`, :356-371) when ownership is not provably disjoint, (3) frozen lane-mates. **One lane = one branch = one worktree.** The approval stamp is the **lane head** (ADR 2026-10-04-5:37-43). So the *execution environment* (worktree) and the *contribution record* (branch history) are the same object; WP identity on that branch must be re-inferred after the fact from time windows (`wp_window`, `lane_head`). That single conflation generates: mixed lanes (#5046), the closed world (ADR 2026-09-29-1), "commit between two approvals" (#5721, ADR 2026-11-08-2:52-56), parallel-claims over-wide window (strict xfail WW-6, `tests/consolidation/test_lane_approval_windows.py:816`), review-window misattribution (#7856), rejection-vs-rewind window confusion (#7996). [I: the causal chain; each link is [C].]

### Operational needs that genuinely require shared arrangements [I, grounded]
1. **Sequential WPs editing the same files** (dependency-ordered overlap) — need a shared *working base* so WP02 sees WP01's result. Does **not** require a shared branch identity: WP02 can start from WP01's approval stamp (stacked contribution) in the same worktree.
2. **`single_branch` for small Missions** (≤2 WPs / ≤1 code lane, `lanes/topology_settlement.py`; ADR 2026-11-06-3) — avoids worktree cost. Sequential by rule (`WRITE_CHECKOUT_OCCUPIED`), so windows `[claim, for_review]` are well-defined. Legitimate (Switchyard :259-261 agrees).
3. **Planning artifacts on the Mission branch before landing** (#7860) — needed so planning is reviewable with the Mission; but it forces `planning_lane_walk.py` (503 lines) to credit by `owned_files` with many refusal cases (CLAUDE.md "Create-time topology" paragraph).
4. **Mid-Mission update from `main` with derived-file conflicts** (#7749, #7951) — a real need the closed world currently blocks with no supported route.

### Counterexamples (restrictions from implementation choices) [I]
- **Surface-keyword collapse** puts disjoint-intent WPs on one lane on text matches → manufactures mixed lanes without a write conflict.
- **Parallel claims on one lane** is not a need (a lane is sequential); it exists because claim isn't refused there — the WW-6 residual is self-inflicted.
- **Cancel leaves committed content on a shared lane** and defers judgement to landing (2.5k lines + blame line-attribution + 7 xfails). Nothing requires deferral: cancel could require revert-or-adopt at cancel time (enforcement earlier; Hidden Treasure notes enforcement "concentrated at landing", :271).
- **`SINGLE_BRANCH_*` twin codes** duplicate rules (Switchyard SO-11).

## 3. Q6 — axis inventory (compact)
| Axis | Guarantee | Origin | Residuals (strict xfail / open issue) | Later defects caused (sample) |
|---|---|---|---|---|
| Claim integrity / empty-claim | no vacuous PASS | #5001 FOLD-1 | — | low |
| Approval-stamp bound (`approved_bound.py` 996) | only reviewed lane content lands | #5668 (4/4 combos exit 0, real) ADR 2026-10-04-5:25-31 | #5721 (5 residual classes), #7889 | #7802, #7793 (amendments), forced-approval routes #5721 |
| WP windows tier-2 (#7403) | stray commit between two approvals refused | #5721 res.1 | WW-6 xfail | #7856, #7996, #7578 stamps stripped for commit-to-target |
| Closed world (mixed lanes) | no unowned commit on mixed lane | #5046 squad | #5330 (5 pinned), first-claim anchor gap | #7749, #7951 (no route), #7229, #5333 |
| Canceled-content + line attribution (blame) | canceled WP content not shipped | #5046, #6309 | **7 xfails** (`test_canceled_*`) | #7856, #5339 (O(commits×canceled) git spawns), #7296 dry-run parity, #8010 |
| Canceled-dependency-lane | dependency-lane canceled content not carried | #5569/#5613 | — | #7497, #5937 |
| Blob attribution (squash) | squashed tree has only approved blobs | #5013 | #5053 (3-way resolution, xfail `test_reconciliation.py:2269`) | #5604, #7626, #7854/#7855 (over-refusals), #5847 |
| Approved-content presence | approved work not silently dropped | #5571 | excludes paths target also changed | **#7862** (security fix dropped, not judged), Hidden Treasure P-5 (approved content absent, WP `done`) |
| Resolution-merge-unreviewed | merge commits with own content reviewed | #5604 | bookkeeping-only merges, pre-record tool merges | #7889 (single_branch skips it) |
| Merge attribute guard | probe replay = real merge | #5604, Switchyard SO-13 | git ≥2.40 | refuses common `merge.renormalize=true` clones (AD-6) |
| `--dependency-ref` / pre-Mission history | external history not Mission work | #6771, #7560 | — | **#7766 (launder)**, #7749 |
| Rebase strategy | — | legacy | **#5282: unusable for any multi-lane/diverged Mission since 2026-09-28** | — |
| Rollback single authority | no half-landed state | ADR 2026-09-19-1 | #5784, orchestrator-API none (#5722) | P-6 shows it works |
| Origin freshness | evidence not stale | ADR 2026-10-06-3 | — | (out of lens) |

## 4. Findings
- **[HIGH] compute.py:1001-1052 + ADR 2026-10-04-5:37 — lane branch is simultaneously execution environment and contribution record; WP identity is re-inferred from time windows (9 notions, 43/57 fix commits). Recommendation:** refer to Wayfinder a "contribution = per-WP ref (stacked on predecessor's approval stamp), lane = execution environment only" model; it makes mixed-lane attribution a ref lookup instead of history archaeology.
- **[HIGH] canceled-content family (2,522 lines, 7/10 strict xfails, #5339 cost, #7856) — compensates for "cancel doesn't remove content". Recommendation:** feed Switchyard AD-7 with this evidence: prefer cancel-time revert-or-adopt (or refuse cancel of a WP with committed content on a shared lane) over landing-time blame attribution. Highest removal yield of any axis.
- **[HIGH] verifier judges history after the fact rather than landing a constructed, verified tree (`reconciliation_verifier.py:444-480`); squash destroys SHAs so a parallel blob axis exists (#5013) with known false refusals (#7626, #7854/5) and a false pass (#7862). Recommendation:** investigate "verify the merge-structured candidate, then land a commit whose tree hash equals the verified tree" so squash becomes presentation, not a second verification regime. [I; ADR 2026-10-04-5 option 1 rejected *landing the stamp* for different reasons — dropping commits silently — which is not this.]
- **[MEDIUM] #5282 — `--strategy rebase` is advertised but fails for any multi-lane/diverged Mission (open 12 weeks). Recommendation:** retire with a named refusal; no reconciliation investment.
- **[MEDIUM] #7749/#7951 — genuine need (mid-Mission `main` update; operator-authored integration content) has no route; `--dependency-ref` is the only lever and is laundering-prone (#7766). Recommendation:** treat as a missing first-class "integration contribution" with its own review, not a further exemption.
- **[MEDIUM] surface-keyword lane collapse (compute.py:356-371, 1019-1049) manufactures shared lanes without write conflicts. Recommendation:** question whether rule 2 should exist; each avoided collapse avoids the mixed-lane axes entirely.
- **[MEDIUM] approved-content presence excludes paths the target also changed (#7862, Hidden Treasure P-5). Recommendation:** a constructed-tree landing (above) would subsume it; do not add a 15th axis.
- **[LOW] CLAUDE.md:576-655 (33% of the file) carries per-fix residual narrative (Crime Scene E-10). Recommendation:** move to ADRs once the axes are reduced.

## 5. Guarantees that must survive (do not weaken)
G1 only reviewed content lands (approval stamp is the one reference — keep). G2 canceled/excluded work does not land. G3 approved work is not silently dropped (and target changes are not silently dropped — currently unguarded, #7862). G4 no half-landed state; one rollback authority. G5 refusals name a recoverable route. G6 operator overrides are recorded acts in the event log, never a second authority.

## 6. Generating constraints vs symptoms
| Generating constraint [I] | Symptoms [C] |
|---|---|
| Lane branch = contribution record for several WPs | windows ×9, closed world, WW-6, #5721, #7856, #7996 |
| Cancel defers removal to landing | canceled axis, blame, 7 xfails, #5339, #7296 |
| Verify-by-history-replay instead of land-what-was-verified | squash blob axis, merge attribute guard, #5053, #7626, #7862 |
| Squash default destroys provenance | blob axis, 3-way residual |
| No first-class integration contribution | `--dependency-ref`, pre-Mission history exemption, #7749, #7951, #7766 |
| Two executors (CLI vs orchestrator-API) | #5722, #7328 (Hidden Treasure §7) |

## 7. Candidate evolutionary approaches (rough cost/benefit) [I]
1. **Retire rebase strategy** — trivial cost; removes a dead mode.
2. **Cancel-time resolution** (refuse/revert/adopt at cancel on shared lanes) — moderate (status + lanes), new refusal at cancel; enables deleting most of 2.5k lines and 7 xfails once old Missions drain (needs a legacy path or attestation sunset — AD-7).
3. **Drop/narrow the surface heuristic** — small; fewer mixed lanes; risk: more real conflicts surface at consolidation instead.
4. **Per-WP contribution refs stacked in the lane worktree** — large; windows become refs; retires closed world and tier-2 windows over time; migration for in-flight Missions.
5. **Construct-then-land** (verified merge tree, squash = same tree) — moderate-large in executor; could retire blob axis and attribute-guard dependence; must preserve rollback CAS discipline.
6. **One executor** behind CLI and orchestrator-API — large; contract bump.
Preserve as capital: approval stamp + `approved_bound.check_lane`; recorded `wp_window` open SHA (cheap, already captured); single rollback authority + CAS ref advance; claim-inputs single constructor (`claim_inputs.py`); refusal rendering with remedies; event-log attestation pattern; adversarial test corpus (as behaviour spec, not private-name pins).

## 8. Questions to refer to Wayfinder (not resolved here)
Q-A Is "Contribution" a per-WP identity (ref) independent of the execution lane? (extends Switchyard's Target/Contribution/Coordination invariant).
Q-B Does cancellation mean "content removed" (decided at cancel) or "content excluded" (judged at landing)? (feeds AD-7).
Q-C Is squash a verification regime or a presentation of a verified tree? Is the default strategy a product promise?
Q-D Is an integration contribution (mid-Mission target update, operator-authored reconciliation) a first-class reviewed unit? Retire `--dependency-ref` then?
Q-E Should lane grouping use only declared ownership (no text heuristics)?
Q-F Is "target change not dropped" (#7862) a guarantee Core owes?

## 9. Concessions / limits
- Hidden Treasure P-3/P-5/P-6 executed the machinery and it stopped real defects; originating incidents #5046 and #5668 were real exit-0 landings. Axes are not mere accommodation; the claim is that several **compensate for three generating constraints** and could shrink if those are removed.
- Crime Scene's competing explanation (essential complexity of concurrent git mutation; release-push churn) stands for rollback/CAS/resume — I do not contest those.
- Commit churn since 2026-09-01 not measured (shallow clone). Issue over/under-refusal split is title-heuristic. Approaches 4-5 are untested designs; ADR 2026-10-04-5 option 3 rejected tree equality between lane and stamp (different from construct-then-land, but the "blob equal to neither parent" hazard must be re-examined).

## Verdict
The reconciliation axes protect genuine guarantees, but roughly half the axis code and 7 of 10 pinned residuals compensate for three generating constraints: a lane branch doubles as the WP contribution record, cancellation postpones removal until landing, and the gate checks history instead of landing the tree it checked. Remove or relocate those constraints, through the Wayfinder decisions Q-A to Q-C and AD-7, before adding any further axis. Quick wins that need no architecture decision: retire `rebase`, and question the surface heuristic.
