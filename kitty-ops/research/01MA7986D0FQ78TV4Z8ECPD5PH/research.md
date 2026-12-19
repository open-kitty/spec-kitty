# Operation Unshackled Kitty: synthesis

**Unit of work.** A bounded research and architectural alignment Op (`01MA7986D0FQ78TV4Z8ECPD5PH`, profile `architect-alphonso`). Commissioned by the Cloud Kitty Root Dispatcher, carrying out the Operator's dispatch "Clear Bearings", §6, dated 19 Dec 2026. It is research only: no implementation is authorised, and nothing has been pushed.

**Revisions.** Core `dfb06b81` (open-kitty/spec-kitty `main`) and Wayfinder `main` (shallow clone) as of 19 Dec 2026. The instrument was spec-kitty 4.0.0rc9.

**Squad and its independence.** The squad had five profile-loaded delegates, run in parallel and read-only:
- A: `architect-alphonso`, on acceptance identity.
- B: `paula-patterns`, on mixed lanes and the reconciliation axes.
- C: `debugger-debbie`, on entry points and recovery.
- D: `researcher-robbie`, on issue genealogy.
- E: `reviewer-renata`, the explicitly **opposed** lens.

All five were subagents of this session, ran on the same model and had the same briefing author. **They are not independent of the synthesiser or of each other.** Their divergence comes from the lens each was given, not from independent judgement. Their full reports are kept beside this file (`A-*.md` … `E-*.md`).

**Verified first-hand by the synthesiser.** These items were checked directly and are marked **[V]** below:
- the orchestrator-api executor's own docstrings and its lack of a merge lock;
- its opt-in gate;
- lane grouping in `lanes/compute.py`;
- approval-stamp semantics (`status/lane_head.py`);
- the `wp_evidence` window;
- the module and line counts;
- the states of the issues cited.

Everything else is attributed to a delegate. **[C]** marks what a delegate corroborated, **[I]** an inference, **[U]** something unverified.

**Not available.** The Clear Bearings triage text (groups G4–G11 and X4, questions Q6 and Q7) had not arrived when this was written. Its absence is noted where it matters, and D's independent clustering of 165 issues stands in for it. It arrived later; see the addendum at the end of this record.

## 0. What this builds on (not repeated)

Wayfinder already states the intended model. This record maps Core's incumbent against it and does not reopen it.
- **Contribution and disposition** (`architecture/domain/work-packages-and-execution.md`). Assessment, acceptance, incorporation, publication and preservation are separate facts, and none is inferred from another (I-02 to I-04).
- **The basis of an acceptance** (`organisational-domain.md`, Candidate). An acceptance names "the content it accepts, by an identity that a later reader can compare with what is present". Accepting one content is not accepting what a later reconciliation made of it.
- **Incorporation in three parts** (`placement-and-lifetimes.md`):
  - the decision belongs to coordination;
  - the operation belongs to the incorporating party, with an explicit **operation intent** written before the first effect;
  - the effect is applied by custody, conditionally.
- **The six guarantee purposes**, each with its Git form and the single path that qualifies it (`architecture/arrangement-statements.md`, from First Assembly). The row "accepted content still present after landing" is listed as unresolved.
- **ADR-0008** (Proposed) and its note of 18 Dec. An interface "invokes an appropriate operational coordination capability".

Earlier research this record builds on:
- **Switchyard.** SO-1..19, AD-2/6/7, and the #8083 data-loss finding.
- **Hidden Treasure.** Incorporation holds the most valuable guarantees in the most expensive arrangement, and the external-API executor has no rollback.
- **Independent Lives.** Conflated lifetimes.
- **Crime Scene, with its Legacy reading.** A reinforcing loop shows only in consolidation. The "fix adds a refusal whose recovery is wrong" treadmill holds; "essential complexity" was kept as a competing reading.
- **Pawl and Claw.** CI ratchets cause no significant friction. That is not evidence about these axes.
- **First Assembly.** CC-19 is "retire or compose" for the second executor.
- **Core's M7 assessment** (`docs/reports/architecture-recovery-assessment/2026-11-28/mechanisms/M7.md`).

**What is new here.**
- An axis-by-axis genealogy (incident → axis → residual → new issue).
- The open backlog grouped by the structural change that would supersede it.
- A guard × entry-point matrix.
- The acceptance subject traced through each of its readers.

## 1. Corroborated findings

### F1. Growth, intake and churn [C, partly V]

| Measure | Figures |
|---|---|
| `src/specify_cli/consolidation` size [V] | 66 modules, 39,152 lines today. About 296 KB in early September and 1.98 MB now (D, from a blobless history clone) |
| Tests | 91k lines, about 2.3× the source (B) |
| Commits touching `consolidation/` | 169 / 154 in October (D / synthesiser, different date bounds). 188 in November [V] |
| CLAUDE.md consolidation section | 169 words on 1 Sep, 6,260 words today. It now carries 39 error codes and 47 issue references. CLAUDE.md is 143 KB [V] |
| `domain:consolidation` intake per month | 89 in September, 73 in October, 83 in November. Intake did not fall while the code roughly doubled (D) |
| `reconciliation.py` history | 43 of its 57 commits are fixes (B, E) |
| Window notions | ADR 2026-11-08-2 itself counts nine base/window notions |
| Strict-xfail residual markers in `tests/consolidation` | Counted differently by method: 10 (B), 18 (D), 5–13 by marker grep (synthesiser). About half sit in the canceled-content and line-attribution files [V]. **Not reconciled.** |

### F2. Every axis answers a real fail-open, which the opposed lens confirmed [C]

The incidents behind the axes:
- #4764, #4996 (non-CAS ref rewind);
- #4941 (rejected code landed);
- #5013 (squash skipped the checks);
- #5046, #5932, #6309 (canceled content shipped);
- #5668 (post-approval commits);
- #5604 and #8083 (unauthored merge resolution, and `merge=ours` data loss);
- #5780 (a pushed rejection ignored);
- #6715 (a self-approved hollow WP, reproduced by two different agents);
- #7300 and #7940 (a commit deleted at exit 0).

Most were found by QA reproducers or squads rather than field reports. #6715 and #7572 are the exceptions.

Switchyard sampled 34 special cases and judged none clearly disproportionate. **The guarantees are real. The dispute is how they are computed.**

### F3. The acceptance subject is a mutable ref, observed when the approval is written [V/C]

- **What the stamp is.** `status/lane_head.py` stamps the lane branch HEAD "at persist time", best-effort, and never blocks [V]. ADR 2026-10-04-5 concedes the stamp is "not the commit the reviewer read".
- **At least five readers reconstruct "what was approved" differently [C]:**
  - the review range, filtered to owned paths;
  - the approval bound (`lane_head` / `lane_head_presync`);
  - evidence, which is `planning_commit..<live tip>` against the *live* `owned_files` [V, `wp_evidence.py:32-36`];
  - other-Mission scope, which uses the current `owned_files` (#8056, open);
  - landing attribution (squash blobs; PR mode's `landing^1..landing`).
- **Defects that trace here** (A): #7802 (a fix by second stamp, with five new residuals), #7927, #5282, #7322, #7163, #5721, #7996, #7856, #5331, #8056, #7766, #7953.

### F4. Acceptance and incorporation are conflated in Core [C]

- `done` means "integrated and acceptance-complete".
- Lane cleanup *infers* incorporation. #8009 is closed; #7885 is the same failure through `--mode auto`.
- Landings outside Core have no route, or only a stand-in: #7903 (open), the #6780 residuals, #4277, #8219.
- Content that is not a WP's cannot be declared: #7951, #7749, #7891.

This is exactly the conflation that Wayfinder's I-02 to I-04 rule out.

### F5. The lane branch is both the execution environment and the per-WP contribution record [V/C]

- **How lanes are formed.** WPs share a lane on owned-file overlap. They also share one when a keyword heuristic over the WP body (`infer_surfaces`) fires and ownership is not provably disjoint (`lanes/compute.py:1001-1052`) [V].
- **One approval stamp per lane.** It is the lane head, so the per-WP subject must be re-inferred from history. That produced work-package windows, the closed world, the parallel-claim residual, #5721, #7856 and #7996.
- **Cancellation.** It defers removal to landing, which is where the canceled-content family (about 2.5k lines) and blame-based line attribution come from.

### F6. A second landing executor duplicates the guards [V/C]

- **No claim, gate or rollback.** `orchestrator_api/consolidation.py` says so of itself: "merges lanes with no claim and no gate behind it (and no rollback)" (`:688-692`; also `:763`) [V].
- **No merge lock.** It never calls `acquire_merge_lock` [V].
- **Copied guards.** It compensates by copying about 11 CLI guards one at a time (C).
- **The forecast re-orders the entry preflights by hand** (`forecast.py:631-670`, C).
- **Divergence is a recurring defect class:**
  - parity between forecast, run and resume: #7296, #7244, #7267, #5861, #7268, #7324;
  - killed-run recovery on the API path: #5722, #5782 (open);
  - #7940, which is #7300 repeated on the API path (closed).
- **Containment.** `consolidate-mission` is refused by default unless `SPEC_KITTY_ORCHESTRATOR_EXPERIMENTAL` is set [V]. It is a dormant risk, not a common one.

### F7. Recovery is sound but has accreted overlapping ownership proofs [C]

- **The core is worth keeping:**
  - the single compare-and-swap rollback door, pinned by an AST test;
  - gate-before-mutate, which ADR 2026-09-19-1 calls "the load-bearing guarantee";
  - the lock that names its holder.
- **Four mechanisms answer "did this run write this?"** Intent chains, FR-011 taint, unsettled refs, and dropping the record's tail.
- **The record does two jobs.** It is both this run's intent and the next run's baseline. That is why the re-baseline (#6770) and `coord_window_sha` (#8051) exist.
- **A second restore path remains:** `repair_coord_strand`.
- **About 14 recovery issues are open**, including #5784, #5791 and #5372 (D).

### F8. Both over-refusal and under-refusal keep recurring [C, title heuristic]

- **Refusals with no supported route:** #7749, #7951, #7755, #7754.
- **Content let through:** #7766 (P1) and #7862, a dropped target change that was not judged (open) [V].
- **E's rough count:** about 40 issues read as over-refusals and about 31 as fail-opens, among about 270 consolidation issues.

**What follows from F1–F8.** The axes do not combine into a single readiness predicate. #8241, "consolidate lands a Mission that was never accepted", has been fixed and closed [V], but it shows that class.

## 2. Counterexamples (from the opposed lens, kept)

1. **Accepting a content-addressed SHA does not retire everything.**
   - It retires LANE_MOVED_AFTER_APPROVAL and the rewrite compensators.
   - It does not remove: integration of N accepted contents producing a tree no one authored (#5604, #8083); the review range being only the owned paths; the need for event ordering and origin freshness to know whether an approval is still current (#4941, #5780).
   - Two accepted diffs can still compose wrongly (#7862). **The integrated result needs its own assessment.**
2. **"Forbid mixed lanes" does not hold up.** Lanes become mixed at runtime, when a WP that has committed is canceled. Only "resolve at cancel time: revert inside the reviewed range, adopt, or refuse" is viable, and it is untested.
3. **"Trust GitHub PR review as acceptance" does not hold up.** A PR reviewer sees the aggregate. That cannot catch #6715 (self-approval with no work) or per-WP rejections (#4941, #5780). Stale-approval dismissal is an optional repository setting.
4. **Dropping line attribution** without a replacement reopens #6309 and #5932.
5. **Agentic multi-actor execution** (forced-transition storms, clock skew, racing writers) makes these guarantees *more* necessary than in human git workflows. The removable complexity lies in *how* they are computed.

## 3. Guarantees that must survive

These are the union of the delegates' lists, aligned with Wayfinder's six purposes.

1. **An acceptance names its content** in a form a later reader can compare, and its scope is frozen with it. Nothing lands with success that no acceptance covers: unreviewed, canceled, post-approval, unauthored merge resolution, or self-approved hollow work.
2. **No exit 0 loses a committed commit.** No silent overwrite. Approved work is not silently dropped.
3. **A rejection, wherever it is written, defeats a stale approval.** "Could not ask" never counts as "no".
4. **Gate before mutate.** A durable intent exists before the first effect, and the run undoes only its own writes, by compare-and-swap. Never exit 0 without a verified landing, and never falsely report "restored".
5. **The forecast, a fresh run, a resume and every interface give the same verdict.** One landing runs at a time per repository.
6. **Each contribution gets an honest incorporation outcome:** "incorporated at this Target identity", or "accepted, not present", with the reason.
7. **Every refusal names a remedy the tool can carry out.** Operator overrides are recorded acts and never a second authority. An attestation is never a review.

## 4. Generating constraints versus symptoms

| # | Generating constraint | Symptoms (axes / issues) |
|---|---|---|
| GC-1 | **Acceptance records a ref observation, not the identity of the assessed content; its scope (`owned_files`) is read live** | The approval bound and its dual stamp (#7802), rewrite compensators, five or more readers of "what was approved", #8056, #7927, #5282, #7953. Cluster (a): about 17 issues |
| GC-2 | **The lane branch doubles as the per-WP contribution record** (one stamp per lane; grouping by heuristic) | WP windows (nine notions), the closed world, #5721, #7856, #7996, #5330 and its residuals. Cluster (b): about 9 |
| GC-3 | **Cancellation is resolved at landing, not at cancel** | The canceled-content family, blame line attribution, about half the strict xfails, #7838, #5053. Clusters (b) and (c) |
| GC-4 | **The gate verifies history after the fact instead of landing the tree it verified**; several strategies (squash / merge / rebase) | The squash blob axis, dependence on the merge-attribute guard, #7862, #5282 (rebase broken for multi-lane), #7626. Cluster (c): about 5 |
| GC-5 | **Incorporation is inferred, not recorded per contribution**; content from outside any WP (target merges, dependency refs, Mission base, PR landings) has no reviewed unit | `--dependency-ref`, pre-Mission exemptions, #7766 (P1), #7749, #7891–#7893, #7903, #8009, #7885, #8219. Cluster (f): about 19 |
| GC-6 | **More than one executor and hand-copied guard order** (CLI, orchestrator-api, forecast, resume building inputs separately) | Parity defects, #5722, #5782, #7940, #7296, #7244, #7267. Cluster (d): about 26 |
| GC-7 | **Effects do not identify the operation that made them; the run record is both intent and baseline** | Four ownership proofs, re-baseline, `coord_window_sha`, `repair_coord_strand`. Cluster (e): about 25 |

**The pattern (D, [I]).** Each chain added a new evidence source or exemption to the closed-world gate: blobs, stamps, windows, line blame, merge records, Mission base, dependency refs. Each new source then grew its own trust and residual issues. This is Switchyard's finding, "a second mechanism added without retiring the first", seen in consolidation.

**Judgement on Core question Q6** ("keep adding axes, or remove what generates them"). All five lenses agree, the opposed one included: **remove the generators first, and only then the axes they made necessary; never the reverse.** No axis should be dropped until its replacement constraint has been proven by the reproduction test that motivated it.

## 5. Candidate evolutionary approaches

They are ordered by cost and by dependency. Steps marked **[no ADR]** need no architectural decision. The others depend on the questions in §8.

| Step | What | Cost | Benefit | Depends on |
|---|---|---|---|---|
| E1 | **Freeze the orchestrator-api executor**: no new guard copies | ~0 | Stops the parity treadmill growing | [no ADR] |
| E2 | **One ordered refusal list** read by the run, the forecast and the API | Small | Closes the forecast-parity class (#5861, #7268, #7296, #7324) | [no ADR] |
| E3 | **Retire `--strategy rebase`** with a named refusal | Small | Removes an option that is broken for multi-lane Missions (#5282) | [no ADR]; operator call on deprecation |
| E4 | **Record the accepted subject on the approval event**: reviewed tip, base, frozen scope, content id. Additive, through the existing lane-head probe; no verdict changes | Small–medium | Gives every later step a fact to read instead of a reconstruction | Wayfinder Q1 for the *form*; recording is additive |
| E5 | **One reader of "the accepted contribution"**, used by every axis | Medium | Collapses five readers and nine window notions over time | E4 |
| E6 | **Separate presentation from the executor**: phases return typed outcomes, and the CLI and API render them; then **route the API through the executor under the lock, or retire it** | Medium; an envelope contract bump | Removes about 600–1,000 lines and the #5722 class; answers Core Q7 | Wayfinder: CC-19 "retire or compose" |
| E7 | **A presence query and an incorporation record per accepted contribution**, separate from `done`; first for PR-mode squash landings (#7903, #6780) and cleanup (#8009, #7885) | Medium | Gives landings outside Core a route; stops cleanup inferring incorporation | Wayfinder Q6, Q7 |
| E8 | **Resolve cancellation at cancel time**: revert inside the reviewed range, adopt, or refuse | Medium–large | Lets the canceled-content and line-attribution family retire *after* proof (about 2.5k lines and about half the residuals) | Wayfinder Q-B; reproduction proof |
| E9 | **Construct, verify, then land the exact verified tree**; squash becomes how the result is presented, not a second verification regime | Large; untested design | Retires blob attribution; judges composition (#7862) | Wayfinder Q-C |
| E10 | **Per-WP contribution refs** stacked on the previous approval stamp; lane grouping only by declared ownership | Large; untested design | Retires window reconstruction and the closed world | Wayfinder Q-A, Q-E |
| E11 | **Effects that identify their operation, with an intent visible beyond the run** | Large | Collapses the four ownership proofs | Wayfinder: operation-intent home |

The **minimum recovery guarantees** (Q5) are guarantee 4 above, plus one landing per repository and a remedy the tool can carry out at every stop. The guarded `reset --hard HEAD` on resume is a legitimate repair, needed because a ref advance and the worktree refresh are two separate effects. It is not a compensation to remove.

**Which entry points share what (Q3).** One pipeline is right for **landing** only. `accept`, `accept-mission`, review and `move-task` move no landing, so they should share *verdicts* (one evidence predicate), not the transaction. `--dry-run` shares the claim and the refusals, but takes no lock and writes no record.

## 6. Engineering capital to keep

- Gate-before-mutate, the single compare-and-swap rollback door with its AST pin, the intent-chain proof (`rollback.py`), and the lock that names its holder.
- The approval stamp with `check_lane`, the recorded `wp_window`, `claim_inputs` (one constructor), the independence predicate, and attestations recorded as events.
- The merge-attribute guard with the pinned merge environment, and the origin-freshness gate.
- The refusal vocabulary and its renderers.
- The status log as the provenance authority.
- **The attack and residual test corpus, as an executable behaviour specification.** Any replacement must pass the reproductions that motivated each axis.

## 7. Recommended consolidations and supersessions

D's grouping is by **title, labels and epic membership**. Issue bodies were read only for about 20 anchors, so every item is a *candidate*.

**Superseding umbrellas.** Each would be superseded by one structural change:

1. **One guarded landing pipeline for every entry point** (E2, E6). About 20 issues:
   - the #7361 tree: #3827, #4958, #5722, #7328, #5782, #7407, #5334;
   - the #7362 tree: #5861, #7268, #7296, #7324;
   - also #2340, #4802, #5642, #5735, #5815, #7251, #7885.
2. **Acceptance names a fixed content identity, not a branch** (E4, E5; #3965 direction). About 16 issues:
   - the #3894 tree: #3965–#3967, #4230, #2482, #6851;
   - also #7953, #5721, #7889, #7890, #7996, #3996, #5331, #5675.
3. **One declared incorporation act for content from outside the WPs** (E7). About 14 issues: #7749, #7766, #7891, #7892, #7893, #7951, #7903, #7353, #8219, #8056, #4277, #2273, #7880, #7800.
4. **Finish per-WP provenance** (#7403 direction; E10). About 8 issues: #5330, #5333, #5339, #7856, #7866, #7838, #5701, #7951.
5. **Recovery as phase-transactional state** (#7359; E11). About 14 issues: #5371, #5372, #5643, #5748, #5784, #5791, #5933, #7121, #7301, #8367, #7928, #3926, #8010, #8289.

**Likely duplicates** (need a body check before closing): #7935≈#7944, #8174≈#8175, #7892≈#7893, #5784≈#5791, #4802≈#5722, #7120≈#7355, #7891≈#7951. The four forecast issues #5861, #7268, #7296 and #7324 share one root.

**Do not close on the strength of this record.** That covers P1 #7766, open #7862 (approved content dropped without judgement), and any issue that is a fail-open rather than an over-refusal. Supersession means "tracked under the structural change", not "won't fix".

## 8. Questions referred to Wayfinder (not resolved here)

1. **Acceptance identity in the Git arrangement.** Ref, tree, diff from a base, or blob set? Is the declared scope part of the accepted subject? Does an acceptance survive a rewrite that keeps the content? (A-Q1, Q4, Q5; Candidate "basis of an acceptance")
2. **Unit and kind.** Is a WP `approved` an *assessment* or an *acceptance*, and who holds the disposition? Is the unit of acceptance the WP, the lane, or the integrated result? (A-Q2, Q3; M7 D3, D15)
3. **Contribution versus execution environment.** Is a Contribution a per-WP ref separate from the lane? Should lane grouping use declared ownership only? (B Q-A, Q-E)
4. **Cancellation.** Is canceled content removed at cancel, or excluded at landing? (B Q-B; Switchyard AD-7)
5. **Squash.** Is it a verification regime, or only how a verified result is presented? Does Core owe "a target change is not dropped" (#7862)? (B Q-C, Q-F)
6. **External incorporation.** For a forge or operator landing, who is the incorporating party and what witnesses incorporation? Is Core's local landing an incorporation path or an intermediate step that the PR re-judges? Is integration content a first-class reviewed unit? (A-Q6, Q7; B Q-D)
7. **The second executor.** Retire or compose it (First Assembly CC-19; ADR-0008 note of 18 Dec)? Should accept and consolidate share one evidence verdict? (C-1, C-7)
8. **Operation intent and effects.** Where does the intent live, and who can see it (First Assembly J-3)? Should effects carry an operation id? Is rollback a domain guarantee or a property of the Git arrangement (J-8)? Is the coordination branch owned by one run or a shared surface? Who answers for a recovery statement being true (Independent Lives Q7)? (C-2 to C-6)

## 9. Limits

- **Nothing was executed against product behaviour.** No scenario was reproduced in this Op; the scenarios are drawn from issues, ADRs and code reading.
- **Issue clustering** used titles, labels and epic membership.
- **Commit counts** include mechanical commits such as renames.
- **The strict-xfail count** is not reconciled (F1).
- **The triage report** (G4–G11, X4, Q6, Q7) was not available. The consolidations in §7 come from an independent clustering and have not been reconciled with it.
- **E8–E11 are untested designs.**
- **The squad was not independent of the synthesiser** (see the header).
- **[U]** The "highest-severity intake fell from 31 to 14 to 2" figure (Sep–Nov) was relayed and not verified.

## Addendum: reconciliation with the Clear Bearings triage (received after synthesis)

The triage session sent its coordination, acceptance and recovery groups after §1–§9 were written. The source is the triage report at Core `a3422883`.

**Numbering.** There is no "X4" in it. The relevant set is groups G5–G11 and questions Q6 and Q7. Q6 and Q7 match this record's reading.

**How the umbrellas line up.** Each umbrella in §7 matches a triage group:

| §7 umbrella | Triage group | Triage survivor |
|---|---|---|
| 1, one pipeline | G6 | #7361; forecast parity is #7362 |
| 2, content identity | G5 and G11 | #7358 and #3965 |
| 3, declared incorporation | G11, with G5's non-WP cases | none named |
| 4, per-WP provenance | G5's mixed-lane cases | none named |
| 5, recovery | G8 | #7359 and #7360 |

**Corrections to §7's duplicate list.** I checked these against the issue titles:

- **Withdrawn: #4802 ≈ #5722.** #4802 is the evidence gate made non-blocking on the API path. It belongs under #7361 but is not a duplicate. The triage reading stands.
- **Withdrawn: #5784 ≈ #5791.** #5784 is an `--abort` undo of a kill-left landing. #5791 is a fresh run after `--release-branch` that keeps an integrated lane. They are distinct.
- **Withdrawn: #7120 ≈ #7355.** Both concern unreadable evidence windows, but in distinct situations: work on the topic branch, versus a deleted Mission branch.
- **Downgraded: #7891 ≈ #7951.** These are the same need (a declared non-WP contribution route), not duplicates.
- **Agreed:** #8174 ≈ #8175. The triage keeps #7892/#7893 and #7935/#7944 as same-need pairs, and that stands.

**Outside this Op's lens.** The triage adds G7 (one status read door), G9 (placement and root checkout) and G10 (commands commit their own writes). They border this Op and are not assessed here.

**One triage finding beside GC-5.** #8238 (the landing target falls back to the primary branch instead of refusing) sits next to GC-5, and the triage verified it.
