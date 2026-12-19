# Operation Unshackled Kitty — Delegate D: evidence genealogy (issue tracker + git history)

Profile applied: `researcher-robbie` (built-in; findings, trade-offs, no decisions, no production code), charter context `--action research` (directives incl. DIRECTIVE_044, purpose-before-proxy). Read-only: no tracked file changed; history read from a blobless bare clone in the scratchpad (the working checkout is a 50-commit shallow clone). Labels: **[O]** observed/measured, **[I]** inference.

## 1. Inventory method and scope [O]
- 975 open issues in open-kitty/spec-kitty (REST list, 2026-12-19). Search counts per term are noisy (e.g. "review" 502, "merge" 388, "lane" 353) because of full-text matching.
- Selection: all open issues labelled `domain:consolidation` / `domain:acceptance` / `domain:orchestrator` (120) ∪ title matches on the commission terms (125 more), then manual pruning and a curated set of lane/incorporation issues → **165 classified issues** (table §6). Excluded from core set as off-theme: #2970, #5995, #6117, #6293, #6298, #6299, #7163, #7187 and ~100 topology/upgrade/doctor issues that only share vocabulary.
- CLAUDE.md issue numbers (#4977, #5013, #5046, #5604, #5668, #5686, #5720, #5721, #6309, #6715, #6771, #7300, #7403, #7767, #8030, #8051, #8096 …) **all exist here** (transferred from spec-kitty/spec-kitty; same numbers). Open among them: #5001 (epic), #5330, #5721.
- Integrity epic tree (#5001 + sub-epics #7358–#7362, via `sub_issues` API): ~145 unique issues, **94 closed / 56 open**; created 57 in Sep, 45 Oct, 40 Nov, 5 Dec.
- Classification is by title + labels + epic membership [I]; bodies were read only for the ~20 genealogy anchors.

## 2. Cluster counts (165 issues) [I on assignment, O on counts]
| Cluster | n | Notes |
|---|---|---|
| a Acceptance bound to mutable refs / approval stamps / evidence windows (per-WP provenance) | 17 | #5721 #7889 #7890 #7996 #7953 #4230 #3996 #5331 #5675 #7120 #7229 #7329 #7912 #7952 #7752 #5458 #8357 |
| b Mixed-lane / per-WP attribution / canceled content | 9 | #5330 #5333 #5339 #5701 #7838 #7856 #7866 #7951 #3550 |
| c Squash / strategy content axes, gate soundness | 5 | #5053 #5282 #5337 #5723 #7862 |
| d Duplicated entry points & parity (orchestrator-api, dry-run, accept vs consolidate, integration view) | 26 | orchestrator: #2340 #3827 #4802 #4958 #5231 #5642 #5722 #5735 #5782 #5815 #7251 #7328 #7407 #8177; dry-run: #5861 #7268 #7296 #7324; integration view: #3894 #3943 #3965 #3966 #3967 #7885; #5532 #5857 |
| e Recovery / rollback / resume / teardown / outcome honesty | 25 | #5371 #5372 #5643 #5748 #5784 #5791 #5933 #7121 #7301 #5750 #5731 #3926 #7735 #8010 #8289 #8367 #7928 #5334 #5291 #5264 #3969 #4069 #5670 #7355 #668 |
| f External incorporation (PR merges, dependency refs, moved base, per-slice PRs, mission base) | 19 | #7749 #7766 #7880 #7891 #7892 #7893 #7903 #7353 #8219 #4277 #2273 #8056 #7800 #3936 #3945 #3955 #4955 #5850 #1795 |
| g Topology / placement / planning lane / coordination | 16 | #5847 #6851 #7344 #5751 #5644 #8186 #8173 #8238 #7933 #5150 #5370 #5472 #2482 #5025 #2907 #7276 |
| h Residual umbrellas / epics | 11 | #5001 #5048 #5721(dual) #7358 #7359 #7360 #7361 #7362 #7935 #7944 #7543 |
| i Acceptance matrix & accept UX | 19 | #5227 tree (#5464 #5465 #5542 #7337 #7347 #7958 #4232 #4089 #5025) + #1149 #4906 #7290 #7357 #7791 #7798 #1224–#1227 |
| j Test-quality/harness of this area | 7 | #5344 #5345 #5348 #5749 #7258 #7869 #8060 |
| k Git/env plumbing (signing, submodule, reftable, push, drivers) | 11 | #8174 #8175 #5755 #7698 #7717 #5858 #5871 #5292 #5500 #7750 #7910 |

## 3. Supersession / consolidation candidates [I]
One structural change would plausibly close or reshape each group:
1. **One guarded landing pipeline for all entry points** (orchestrator-api, `accept`, `--dry-run` call the consolidate application service; dry-run = real claim/gate on a throwaway ref): #7361 tree (#3827 #4958 #5722 #7328 #5782 #4380 #5334 #3074 #7407) + #7362 tree (#5861 #7268 #7296 #7324) + #2340 #4802 #5642 #5735 #5815 #7251 #7885 — **~20 issues**. #5722 (no gate/rollback on orchestrator path) and #4802 are the same gap; #7268/#7296/#7324/#5861 are one "forecast is a second implementation" defect.
2. **Approval/acceptance names an immutable integration artefact** (approve a commit; accept/land a pinned integration view of the approved graph, #3965): #3894 tree (#3965 #3966 #3967 #4230 #2482 #5815 #6851) + #7953 #5721 #7889 #7890 #7996 #3996 #5331 #5675 — **~16**. #3965/#3966/#3967 are explicit children of #3894; #4230 (rebases orphan anchor SHAs) and #7953 (integrate by name, not SHA) are the same ref-mutability root.
3. **Declared provenance for non-WP content** (one "incorporation" act that records foreign content — target merges, dependency refs, pre-Mission history, PR landings — instead of per-case exemptions): #7749 #7766 #7891 #7892 #7893 #7951 #7903 #7353 #8219 #8056 #4277 #2273 #7880 #7800 — **~14**. #7892/#7893 duplicate the mission_base trust question; #7951 and #7891 are the same "content outside any WP" refusal.
4. **Per-WP provenance first, lane attribution derived** (the #7403 direction, completed): #5330 #5333 #5339 #7856 #7866 #7838 #5701 #7951 — **8**; #5330 already bundles five residuals.
5. **Recovery as phase-transactional state, not per-incident remedies** (#7359): #5371 #5372 #5643 #5748 #5784 #5791 #5933 #7121 #7301 #8367 #7928 #3926 #8010 #8289 — **~14**; #5784/#5791 are both #5686 follow-ups; #7935/#7944 both #7300 residuals; #8174/#8175 the same signing-refusal class; #7120/#7355 the same "evidence unreadable → wrong remedy".

## 4. Genealogy chains (incident → axis → residual → new issue) [O for dates/links, I for "caused"]
| # | Incident | Axis added (commit, date) | Residual pinned | Later issues citing it |
|---|---|---|---|---|
| G1 squash content | #4977 canceled WP lands via dependent lane (Sep 23); epic #5001 | #5013 squash blob-attribution axis (`366bb2d5d`, 09-24) | #5021 → **#5053 open** (3-way merge resolution unattributable, strict xfail) | #5018 #5022 #5185 #5318 #5296 #5569 (rc5 regression of #4977, 10-02) → #5932 (10-08) → #6309 |
| G2 mixed lanes | #5046 canceled WP in mixed lane ships (09-26, post-#5040) | per-WP lane_head stamps + `wp_attribution` (`5ae9a4188`, 09-29) | **#5330 open** (five residuals, strict xfails) | cited by 20 issues; open: #5048 #5331 #5333 #5334 #5337 #5339 |
| G3 line attribution | #5932 rejected-then-canceled dep content still lands (10-08; reproduced red-first `7c6258b83` 10-15) | #6309 line-level blame attribution (closed 10-22) | two strict xfails (`test_canceled_line_attribution_6309.py`) | **#7838 open**, #7856 open (CONTESTED) |
| G4 approval stamp | #5668 post-approval commits land under "Reconciliation verified" (10-04) | approval-stamp bound (`7d06063bb` 10-05; ADR 2026-10-04-5, **13 amendments, 19.6k words**) | #5720 (attestation over-covers, fixed same day) → **#5721 open** (windows, merge content, forced re-approval) | #5722 #5723 #5731 #5751 #5791 #7862 open |
| G5 windows | #5721 residual "windows per WP" | #7403 recorded WP windows (`09108fb3b`, 11-09; ADR 2026-11-08-2) | parallel-claim window xfail | #7996 #7890 #7229 #7120 (window gaps/rewinds) open |
| G6 merge guard | #5604 disjoint-hunk 3-way merge authored by no lane (10-03) | RESOLUTION_MERGE_UNREVIEWED + merge-attribute guard (closed 11-27) | bookkeeping-only merges, pre-record tool merges | cited by 20 issues; open: #7856 #7866 #7880 #7889 #7766 #7862 #7885 #7838; Switchyard's SO-13 check then found **#8083** (absorption proofs ran without that guard → confirmed fail-open data loss) |
| G7 rollback | #5666/#5686 rollback resets past foreign commit / abort after SIGKILL (10-04) | single rollback authority + persisted record (`bcdb39ecf`, 10-05; ADR 2026-09-19-1, 6 amendments) | #5784 #5791 #5372 open → #7767 (auto-rebase merges survive rollback) → #8030 (12-08) → #8051 (12-10) | still open: #5784 #5791 #5372 #5334 |
| G8 coord data loss | #7300 coord branch deleted holding a late commit (11-06) | late-window projection proof (`2cd5bfe61`) | **#7935 #7944 open** | #7121 open; #8051 is its rollback interaction |
| G9 dependency ref | #6771 merge refuses lane that merged its updated dependency (10-29) | `--dependency-ref` (10-31) → #7560 pre-Mission exemption (11-13) | — | **#7766** (launders non-Mission content, P1), #7749, #7892, #7893 open |

Pattern [I]: every chain adds a *new evidence source or exemption* to the closed-world gate (blobs, stamps, windows, line blame, merge records, mission base, dependency refs) and each new source becomes the subject of its own trust/residual issues. Wayfinder Crime-Scene/Legacy independently classed the treadmill as "fix adds refusal/teardown step whose recovery is wrong or untested", converging on data-loss severity but not on operability.

## 5. Growth measurements [O]
- Commits touching `src/specify_cli/merge` (pre-rename): Jan 15, Feb 5, Mar 3, Apr 9, May 6, Jun 17, Jul 30, Aug 29, Sep 49. `src/specify_cli/consolidation` (created 09-27 by rename #3080): Sep 46, **Oct 169, Nov 188**, Dec 50 (to 12-19).
- Python source size (bytes via `ls-tree -l` on first-parent main): merge/ 67 KB (Jun 1) → 296 KB (Sep 1) → 554 KB (Sep 26); consolidation/ 1,118 KB (Oct 15) → 1,295 KB (Nov 1) → 1,601 KB (Nov 15) → 1,902 KB (Dec 1) → 1,979 KB / 68 files (Dec 19) ≈ **40.0k LOC** today (`wc -l`). Roughly 7× in 3.5 months. (Crime Scene measured 23.7k→38.6k LOC in <2 months; consistent.)
- AGENTS.md/CLAUDE.md Consolidation section: 169 words (Sep 1) → 728 (Sep 26) → 4,049 (Oct 15) → 4,595 (Nov 1) → 5,543 (Nov 15) → 6,114 (Dec 1) → **6,260 words / 47 KB** (Dec 19); whole file 37 KB → 139 KB. Section today: 39 distinct refusal/error codes, 47 issue refs, 9 dated amendments, "residual" ×11. 18 strict xfails in tests/consolidation.
- Issue intake on this area: `label:domain:consolidation` created Aug 2, **Sep 89, Oct 73, Nov 83**, Dec 16 (269 total, 176 closed). Intake has not decayed through Oct–Nov while code doubled [I: fixes do not reduce intake; Dec drop is partial month + rc9 freeze].
- ADR weight: terminus safety 2026-09-19-1 (6 amendments, 11.2k words); closed-world mixed lanes 2026-09-29-1 (9 amendments); approval stamp 2026-10-04-5 (13 amendments, 19.6k words).

## 6. Prior Wayfinder research — what is already concluded (do not duplicate)
| Record | Already concluded (relevant) |
|---|---|
| research/README.md | Index; points to the records below; Clear Deck, Untangled Kitty, Reconciliation Event as adjacent. |
| independent-lives/00-synthesis | Defects come from *conflated lifetimes*: lane branch, workspace context record, review lock, landed-coordination ref and coordination branch each carry several lifetimes; no pre-removal check asks whether a dependant still needs a thing (one exception). #7300/#7940 need a second writer during landing; #7940 is a second implementation of one decision. Hypothesis "supported, not universal". Core already separates six lifetime pairs (contribution/environment, approval/integration, terminality/acceptability…). |
| crime-scene/00-synthesis (+core report/addendum) | Consolidation 23.7k→38.6k LOC and tests 49.8k→83.7k in <2 months; reinforcing loop (H6) shown for consolidation only (E3/E4); git-spawn ceiling proxy; abort "never overwrites" text vs code residual; competing explanation: complexity largely essential (concurrent git mutation, no data loss). 13.8% of consolidation tests import private names. |
| crime-scene/legacy (correlation) | "28 fix→defect chains, 22 in November" = hand table, 15 distinct fixes, not 28 defects; 4 fix-then-red after large integrity landings; treadmill holds for "fix adds refusal/teardown step whose recovery is wrong/untested", not for data loss; "remediations converging; scope-adding merges are not". |
| operation-switchyard | ~40 placement entry points; duplicates already produce defects (two "landed" signals, two implementer-of-record authorities, finished-lane literal sets); cause = incremental remediation under adversarial completeness + amendments adding a second mechanism without retiring the first; SO-1..19 list; SO-13 found #8083 data-loss (absorption proofs unpinned). `owned_files` widened after approval honoured without re-review (no issue). |
| pawl-and-claw-2026-12 | Architectural ratchets caused no significant friction; the only obstructing limit was the git-spawn budget (demoted, #8060). |
| hidden-treasure | Incorporation holds the most valuable guarantees in the most expensive arrangement (64 modules), coupled because status lives in the trees being merged; the external-API second executor has no rollback; enforcement concentrated at landing; probes: failed landings roll back cleanly, no data loss; one out-of-scope edit via reviewed conflict resolution overwrote an approved change; stamps/windows/reconciliation each do observable work; identity asserted, not authenticated. |
| evolutionary-bridge-2026-12 | rc9 items: #8149 (landed classification by target-ref absence; use landing marker), #8051 utility-only, #8096 needs ruling; fixtures synthetic, no full consolidate run. |

**Gap for the squad [I]:** none of these records quantifies the issue tracker as a genealogy (§4) or groups the open backlog by a single structural change (§3); Independent Lives and Hidden Treasure supply the lifetime/coupling *explanations*, Switchyard the duplicate-mechanism inventory.

## 7. Full classified issue table (165)
Cluster key as §2. "created" from the REST API. One-liners are my paraphrase of titles.

| Issue | Cluster | Created | One line |
|---|---|---|---|
| #3996 | a | 2026-09-07 | finalization can overwrite review baseline with post-impl merge |
| #4230 | a | 2026-09-11 | acceptance records anchor SHAs that rebases orphan |
| #5159 | a | 2026-09-26 | auto_commit:false leaves review/status uncommitted; approval guard not WP-scoped |
| #5331 | a | 2026-09-29 | for_review gate counts whole lane range in shared lane (per-WP) |
| #5458 | a | 2026-09-30 | owned-checkout skips OWNED_IMPLEMENTATION_MISSING (evidence) |
| #5675 | a | 2026-10-04 | single_branch for_review counts foreign commits as WP's (per-WP evidence) |
| #7120 | a | 2026-11-03 | WP implemented on target/topic branch: evidence window unreadable, no recovery |
| #7229 | a | 2026-11-05 | --skip-lanes fast-forward widens evidence window |
| #7329 | a | 2026-11-07 | reworking approved WP after refresh conflict needs --force |
| #7752 | a | 2026-11-19 | review fails lane check on operator-canceled WP accept/consolidate accept |
| #7889 | a | 2026-11-27 | single_branch minted branch skips RESOLUTION_MERGE_UNREVIEWED |
| #7890 | a | 2026-11-27 | no operator act to restart a WP's evidence window |
| #7912 | a | 2026-11-29 | re-claim refused "already claimed for review" after move to planned |
| #7952 | a | 2026-11-29 | reopen approved WP refuses for anyone but reviewer |
| #7953 | a | 2026-11-30 | integrate Mission branch at a pinned SHA, not by name |
| #7996 | a | 2026-12-05 | review-feedback rejection from in_progress counted as rewind; consolidate refuses reviewed commits |
| #8357 | a | 2026-12-19 | reconcile review-independence with 13 Dec proportionate-review ruling |
| #3550 | b | 2026-08-18 | Epic: WP retirement lifecycle reconciled across stores |
| #5330 | b | 2026-09-29 | mixed-lane canceled-content: five pinned residuals |
| #5333 | b | 2026-09-29 | merge strategy false-FAIL on mixed lane after bookkeeping side-merge |
| #5339 | b | 2026-09-29 | mixed-lane resolver cost linear commits×canceled WPs |
| #5701 | b | 2026-10-04 | canceled WPs projected from retired frontmatter lane |
| #7838 | b | 2026-11-24 | doctor workspaces: prove released lane rewritten by later approved lane |
| #7856 | b | 2026-11-25 | approved commits inside canceled WP's review window attributed canceled (CONTESTED) |
| #7866 | b | 2026-11-25 | no standalone command for --attest-canceled-superseded |
| #7951 | b | 2026-11-29 | content on mission branch outside any WP unattributable / undeclarable |
| #5053 | c | 2026-09-26 | 3-way merge-resolution unattributable under squash gate (residual #5021) |
| #5282 | c | 2026-09-28 | --strategy rebase fails gate for any multi-lane mission |
| #5337 | c | 2026-09-29 | two lane-spine walkers in gate disagree |
| #5723 | c | 2026-10-05 | gate exempts kitty-specs/<slug>/ and .kittify/ as bookkeeping |
| #7862 | c | 2026-11-25 | squash: dropped target change not judged when both sides changed path |
| #2340 | d | 2026-07-04 | orchestrator-api consolidation follow-ups (prologue, planning arm) |
| #3827 | d | 2026-08-31 | orchestrator-api coord teardown not atomic |
| #3894 | d | 2026-09-06 | Epic: shared integration-view builder for accept and merge |
| #3943 | d | 2026-09-06 | run gates on merged mission branch before merge (integration view) |
| #3965 | d | 2026-09-07 | single detached integration view from approved lane graph |
| #3966 | d | 2026-09-07 | accept evaluates the integration view |
| #3967 | d | 2026-09-07 | merge consumes same integration view as accept |
| #4802 | d | 2026-09-20 | evidence gate made non-blocking; orchestrator merge path lost terminal-readiness gate |
| #4958 | d | 2026-09-23 | orchestrator-api merge lacks FR-037 zero-diff adjudication (parity) |
| #5231 | d | 2026-09-27 | Epic: Orchestrator API external contract |
| #5532 | d | 2026-10-01 | re-point status readers onto Read API |
| #5642 | d | 2026-10-04 | orchestrator-api BookkeepingError traceback not envelope |
| #5722 | d | 2026-10-05 | orchestrator-api consolidate-mission: no gate/rollback; post-approval commit lands |
| #5735 | d | 2026-10-05 | one implement application service for 3 entry points |
| #5782 | d | 2026-10-05 | orchestrator-api accept-mission never commits acceptance record; resync erases it |
| #5815 | d | 2026-10-06 | orchestrator-api rejection makes host implement refuse |
| #5857 | d | 2026-10-07 | review lane fast-forward: diverged-lane policy in two places |
| #5861 | d | 2026-10-07 | dry-run does not predict ORIGIN_* refusals |
| #7251 | d | 2026-11-05 | orchestrator-api unreadable status log: no typed evidence code |
| #7268 | d | 2026-11-06 | dry-run under squash omits unmerged lanes (forecast parity) |
| #7296 | d | 2026-11-06 | dry-run passes canceled-content Missions real run refuses |
| #7324 | d | 2026-11-07 | dry-run does not forecast stale-lane/sparse preflight |
| #7328 | d | 2026-11-07 | orchestrator-api passes live target tip as passed_sha |
| #7407 | d | 2026-11-08 | route orchestrator-API transitions through CLI services |
| #7885 | d | 2026-11-26 | accept --mode auto picks pr for lanes_with_coord; cleans lanes before consolidate |
| #8177 | d | 2026-12-13 | lane-transition legality: Core vs Events disagree (two authorities) |
| #3926 | e | 2026-09-06 | coord-triple teardown order strands worktree/branch/mission_number |
| #3969 | e | 2026-09-07 | explicit abandon/resume/clean-partial semantics |
| #4069 | e | 2026-09-08 | same-slug concurrent rollback, debris retention |
| #5264 | e | 2026-09-28 | recovery hints point at wrong command (residuals) |
| #5291 | e | 2026-09-28 | stash-then-reset guidance for lag + user edit |
| #5334 | e | 2026-09-29 | self-hosting mid-run crash, --resume refuses no-op merge |
| #5371 | e | 2026-09-29 | --resume short-circuit exit 0 with null mission_number |
| #5372 | e | 2026-09-29 | zero-progress hard-kill record silently resumed |
| #5643 | e | 2026-10-04 | resume: pure lag after second-lane interruption refused w/ wrong advice |
| #5670 | e | 2026-10-04 | next after mission reopen permanently blocked |
| #5731 | e | 2026-10-05 | report every refusal in one run, across phases |
| #5748 | e | 2026-10-05 | --resume cannot complete after interruption in one-directory fold |
| #5750 | e | 2026-10-05 | three refusals unrendered / lose cause |
| #5784 | e | 2026-10-05 | --abort: no tool path to undo kill-left landing |
| #5791 | e | 2026-10-05 | fresh run after --release-branch keeps integrated lane; squash attribution refuses |
| #5933 | e | 2026-10-08 | --resume after COORD_MOVED_AFTER_LANDING refuses on reopen commit |
| #668 | e | 2026-04-16 | mission correction workflow for wrongly completed/merged missions |
| #7121 | e | 2026-11-03 | first run with no coord anchor deletes late coord commit at exit 0 |
| #7301 | e | 2026-11-06 | teardown refusals ending in traceback; union written before reduce |
| #7355 | e | 2026-11-08 | after mission branch deleted, evidence-unreadable advises wrong remedy |
| #7735 | e | 2026-11-18 | mission close --discard stops at first lane with unique commits |
| #7928 | e | 2026-11-29 | two landed Missions share mission_number 263 |
| #8010 | e | 2026-12-06 | doctor workspaces --prune removes canceled lane a live lane depends on |
| #8289 | e | 2026-12-15 | PROCESS_IN_WORKTREE remedy (prune) can't clean non-primary-target lane, prunes unrelated |
| #8367 | e | 2026-12-19 | retargeted consolidate leaves stale merged_commit backfill cannot fix |
| #1795 | f | 2026-06-09 | parallel-lane git mechanics & event-log merge semantics (umbrella) |
| #2273 | f | 2026-06-30 | first-class rebase-mission-onto-moved-base |
| #3936 | f | 2026-09-06 | dependency-lane auto-merge conflict: no guided resolution |
| #3945 | f | 2026-09-06 | implement --include-approved base on approved sibling lanes |
| #3955 | f | 2026-09-06 | route dependent-lane rebase hints to orchestrator |
| #4277 | f | 2026-09-14 | auto-discover PR merge commit for --merge-commit |
| #4955 | f | 2026-09-23 | status.json/append-only logs fail closed on both-sides divergence during integration |
| #5850 | f | 2026-10-07 | Mission landing on main without accept exempt forever |
| #7353 | f | 2026-11-08 | closeout after files reach main lands only via archive-freeze exception |
| #7749 | f | 2026-11-19 | lane guard + closed world block mid-Mission main update |
| #7766 | f | 2026-11-20 | --dependency-ref can launder non-Mission content after approval |
| #7800 | f | 2026-11-21 | stale-lane refusal names sibling already on Mission branch; hand-merge remedy |
| #7880 | f | 2026-11-26 | dependent stale lane: self-heal conflicts before --incorporate |
| #7891 | f | 2026-11-27 | planning-lane reconciliation: target merged into Mission branch → bare refusal |
| #7892 | f | 2026-11-27 | no CLI records mission_base_sha after create |
| #7893 | f | 2026-11-27 | pre-Mission exemption trusts any mission_base_sha |
| #7903 | f | 2026-11-28 | no closeout for mission whose slices landed via per-slice PRs |
| #8056 | f | 2026-12-10 | judge other-Mission changes against scope declared at approval |
| #8219 | f | 2026-12-13 | accept after closed consolidation: no topic-branch route on protected main |
| #2482 | g | 2026-07-08 | stray primary matrix residue clobbers coord acceptance-matrix |
| #2907 | g | 2026-07-24 | merge conflict_resolver kind taxonomy onto mission_runtime |
| #5025 | g | 2026-09-24 | hand-written acceptance-matrix ignored under coord |
| #5150 | g | 2026-09-26 | no way to flatten a mission minted with unintended coord topology |
| #5370 | g | 2026-09-29 | arbiter override read path diverges under coord (hypothesis) |
| #5472 | g | 2026-09-30 | 3.0.x upgrade ignores per-WP branches |
| #5644 | g | 2026-10-04 | coord status-surface guard bypassed by fallback/raw writers |
| #5751 | g | 2026-10-05 | bare-slug coordination Mission single-name anchors |
| #5847 | g | 2026-10-07 | squash refuses when coord branch is lane-merge branch (planning md in window) |
| #6851 | g | 2026-10-31 | pre-review gate never inspects WP whose work landed on target |
| #7276 | g | 2026-11-06 | Epic: lane & worktree model hardening |
| #7344 | g | 2026-11-08 | consolidate lacks --owned-checkout for single_branch |
| #7933 | g | 2026-11-29 | auto-rebase mission_slug=None refreshes every Mission's status |
| #8173 | g | 2026-12-13 | move-task remedy commits to root checkout branch not lane home |
| #8186 | g | 2026-12-13 | status writes after consolidation closed cannot record |
| #8238 | g | 2026-12-14 | landing target vs lanes.json target unchecked when meta lacks target_branch |
| #5001 | h | 2026-09-23 | Epic: merge/coord integrity (terminus never exit 0 destroying work) |
| #5048 | h | 2026-09-26 | reconciliation architecture residuals post-#5040 (CAS window-B, deletion inference, LaneAuthorship SSOT) |
| #5721 | h | 2026-10-05 | approval-stamp bound residuals (windows, merge content, forced re-approval) |
| #7358 | h | 2026-11-08 | Sub-epic: reconciliation gate soundness |
| #7359 | h | 2026-11-08 | Sub-epic: interrupted-run recovery |
| #7360 | h | 2026-11-08 | Sub-epic: landing finalization & outcome honesty |
| #7361 | h | 2026-11-08 | Sub-epic: entry-point & environment parity |
| #7362 | h | 2026-11-08 | Sub-epic: forecast/dry-run parity |
| #7543 | h | 2026-11-11 | Epic: core workflow friction (closeout/benchmark) |
| #7935 | h | 2026-11-29 | late-window proof judges only status log (#7300 residual) |
| #7944 | h | 2026-11-29 | #7300 residuals (planning-only coord coverage; landed-coord ref covers foreign commits) |
| #1149 | i | 2026-05-19 | accept cascade: implicit ordering, 4-6 round trips |
| #1224 | i | 2026-05-21 | evidence capture (tests) — acceptance-evidence backlog |
| #1225 | i | 2026-05-21 | evidence capture (benchmarks) |
| #1226 | i | 2026-05-21 | evidence capture (security scan) |
| #1227 | i | 2026-05-21 | evidence capture (PR lineage) |
| #4089 | i | 2026-09-08 | accept --no-commit still writes |
| #4232 | i | 2026-09-11 | acceptance matrix snapshot of FR ids only |
| #4906 | i | 2026-09-22 | accept hard-requires software-dev triple |
| #5227 | i | 2026-09-27 | Sub-epic: acceptance-matrix integrity |
| #5464 | i | 2026-09-30 | accept never re-checks negative invariant |
| #5465 | i | 2026-09-30 | acceptance-matrix merge driver keeps stale verdict |
| #5542 | i | 2026-10-01 | acceptance matrix TODO template, one call per criterion |
| #7290 | i | 2026-11-06 | accept: unreadable-status diagnostic contract |
| #7337 | i | 2026-11-07 | deferred acceptance criterion clean pass? |
| #7347 | i | 2026-11-08 | acceptance matrix accepts hand-written content |
| #7357 | i | 2026-11-08 | consolidate ignores non-terminal issue-matrix row |
| #7791 | i | 2026-11-20 | accept offers un-waivable waiver, reports waived |
| #7798 | i | 2026-11-21 | descoped Mission code_review criteria never auto-derive |
| #7958 | i | 2026-11-30 | acceptance matrix lacks NFR/SC rows |
| #5344 | j | 2026-09-29 | vacuous-oracle tests |
| #5345 | j | 2026-09-29 | new gates stubbed out of mock-heavy harnesses |
| #5348 | j | 2026-09-29 | coverage tests on private helpers |
| #5749 | j | 2026-10-05 | consolidation integration tests mock in-repo code |
| #7258 | j | 2026-11-05 | fixtures pass #6715 gates without modeling real Mission |
| #7869 | j | 2026-11-25 | tests/orchestrator_api per-PR home |
| #8060 | j | 2026-12-11 | advisory per-PR consolidate git-spawn budget job |
| #5292 | k | 2026-09-28 | .gitattributes meta.json merge-driver glob |
| #5500 | k | 2026-10-01 | traces driver duplicates tracer headings on dep-lane merge |
| #5755 | k | 2026-10-05 | submodule project: squash lands then RuntimeError; resume/abort fail |
| #5858 | k | 2026-10-07 | --push without timeout/prompt guard, literal origin |
| #5871 | k | 2026-10-07 | merge-driver self-heal overwrites customized driver |
| #7698 | k | 2026-11-17 | reftable repos in git read cache |
| #7717 | k | 2026-11-18 | route remaining raw git through kernel.git |
| #7750 | k | 2026-11-19 | safe-commit cannot conclude in-progress merge in lane |
| #7910 | k | 2026-11-29 | safe-commit malformed paths left merge commit in lane |
| #8174 | k | 2026-12-13 | commit-signing refusal reported as merge conflict |
| #8175 | k | 2026-12-13 | retarget write lets signing refusal escape raw |

### Duplicate / overlap notes [I]
#3965/#3966/#3967 ⊂ #3894; #5048 ⊂ #7358 (and overlaps #5330/#5337); #7935 ≈ #7944 (#7300 residuals); #8174 ≈ #8175; #7892 ≈ #7893; #5784 ≈ #5791 (#5686 follow-ups); #5861/#7268/#7296/#7324 ⊂ #7362 (one forecast-parity root); #4802 ≈ #5722 (orchestrator path lacks the gate); #7120 ≈ #7355 (wrong remedy on unreadable evidence); #7891 ≈ #7951 (content outside any WP).

### Limits
Classification from titles/labels/epic membership, not full bodies. Commit-month counts include every commit touching the directory (mechanical renames included). Sizes are bytes except the current LOC figure. No code was run.
