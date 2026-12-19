# Operation Unshackled Kitty — Delegate A: acceptance identity and acceptance vs incorporation

Read-only research. Core checkout `/home/user/spec-kitty` (branch `research/unshackled-kitty`), Wayfinder `/home/user/open-kitty/wayfinder` @ `ee2beb5`. Issues read via `gh api` on `open-kitty/spec-kitty` on 2026-12-19. Nothing executed beyond reading; no reproduction run. Line numbers are as read today and drift.

## 0. Profile loaded and what I applied

- `spec-kitty agent profile show architect-alphonso` (rc9): role architect; focus "component boundaries, technical design decisions"; avoidance "direct code implementation, routine bug fixes"; directive refs 001, 003, 031, 032, 041, 043, 044, 051; tactics dependency-hygiene, supply-chain-install-safety, development-bdd.
- `spec-kitty charter context --action plan --profile architect-alphonso`: bootstrap summary (single canonical authority → DIRECTIVE_044; architectural alignment → DIRECTIVE_001; DDD + tiered rigour; ATDD-first; terminology). `--include section:profile-citations` (the command the output itself prints) fails: "No charter section found" — a small instrument gap, noted, not chased.
- Applied: **DIRECTIVE_044** (one owner per identity: I ask how many representations of "what was approved" exist); **DIRECTIVE_001** (respect declared boundaries: status stays git-free, events record/coordination decides per Wayfinder ADR-0008); **development-bdd** (guarantees stated as observable Given/When/Then); **DDD** (the accepted contribution as an aggregate with an immutable identity). I design and evaluate only; no implementation proposals at code level beyond naming seams.

## 1. What I build on (not repeated here)

- **Wayfinder glossary** (`docs/context/glossary.md:86-89,128,135-136`): Contribution, disposition (assessment, acceptance, incorporation, publication, preservation are separate decisions), acceptance "does not establish incorporation"; *Candidate*: "an acceptance names the content it accepts"; presence; incorporating party; conditional effect.
- **Basis of an acceptance** (`docs/architecture/domain/organisational-domain.md:285-301`, Candidate): an acceptance names "the content it accepts, by an identity that a later reader can compare with what is present"; "An acceptance of one content is not an acceptance of what a later reconciliation made of it."
- **Incorporation in three parts / Presence** (`docs/architecture/domain/placement-and-lifetimes.md:374-453`): decision (coordination) / operation (incorporating party, owes a record per contribution "incorporated at this Target identity … or accepted, not present") / effect (custody, conditional). Presence: present as accepted / changed since / absent / not established.
- **Existing guarantees table** (`docs/architecture/arrangement-statements.md:174`): purpose "An acceptance names what was accepted"; limits already observed: identity is caller-asserted; "the range offered to a reviewer is filtered to the package's own paths, so a stamp can cover content the reviewer was not shown"; unresolved: "That accepted content is still present after landing".
- **Core architecture-recovery assessment, M7** (`docs/reports/architecture-recovery-assessment/2026-11-28/mechanisms/M7.md:33-43,80,120-159`): seven things "any honest solution must handle" (approval names a commit; what lands equals what was approved or the difference is reviewed; canceled work doesn't land; approver ≠ author; atomic landing; freshness; cleanup); "Approval is a status event, not a ref" as cause of the bound's complexity; ~4/5 of `consolidation/` attributed to per-WP approval on shared lanes + squash + coordination branch + resumable mutation. Open decisions D3 (integrate on approval vs at acceptance) and D15/D18 ("a human accepted the named tip, unreviewed commits listed") in `09-open-decisions.md:24,36,67-71,142`.
- **Independent Lives** (`docs/research/independent-lives/00-synthesis.md:65,389`; `wp5-causal-investigation.md:247-266`): Core already keeps "approval from integration" apart in places; multi-writer divergence (#4941, #7300) survives any lifetime separation.
- **Switchyard** (`docs/research/operation-switchyard.md:251-279,483`): the bound differs by topology; "binds a work package's evidence to its lane's history: the approval stamp is the lane head"; "`owned_files` widened after approval is honoured without re-review" (confirmed by reading).

My increment: (a) an inventory of *which representation each axis treats as the accepted subject* today, (b) a trace from open/closed issues to that representation, (c) the lifetime analysis of acceptance vs incorporation for externally incorporated contributions, (d) scenarios where content identity helps and where it does not.

## 2. Corroborated findings (first-hand, file:line or issue)

**C1 — The approval subject is an observation of a mutable local ref, taken when the status event is persisted.**
`approval stamp = policy_metadata.lane_head` of the newest non-migration approval event (`docs/adr/4.x/2026-10-04-5-…md:39-44`; `src/specify_cli/consolidation/approved_bound.py:1-30`). `lane_head` is "that lane branch's HEAD sha at persist time", best-effort, never blocking, `None` on any failure (`src/specify_cli/status/lane_head.py:1-31`). The ADR itself names the gap: "The stamp is the lane head when the approval was recorded, not the commit the reviewer read" (residual "A commit made during review", ADR 10-04-5 Residuals).

**C2 — At least five representations of "what was approved" are read by different axes.** None is the single owner.
| Axis | Subject it reads | Source |
|---|---|---|
| Review range (what the reviewer is shown) | window open .. newest `for_review` submission's `lane_head`, filtered to owned pathspecs | `src/specify_cli/review/wp_range.py:3-13,36-45` |
| Approval bound | approval event's `lane_head` (or `lane_head_presync`), ancestry over the live lane | `approved_bound.py:121` (`effective_stamp`); ADR 10-04-5 Amendment 2026-11-22 |
| Window bound (tier 2) | `wp_window.open_sha` .. newest approval stamp | ADR 2026-11-08-2 §4; CLAUDE.md "Work-package windows" |
| Owned-file evidence | `planning_commit_sha..<live lane tip>`, matched against **live** `owned_files`; "the evidence axis reads no approval stamp" | `src/specify_cli/consolidation/wp_evidence.py:32-36`; ADR 10-04-5 Amendment 2026-10-29 |
| Other-Mission scope (R-7) | **current** `owned_files`, not as at approval | #8056 |
| Squash landing | union of approved lanes' first-parent authored final blobs | CLAUDE.md "DEFAULT squash merge now runs a content axis" |
| PR-mode accept | `landing^1..landing` of a verified merge commit, only for truly absent lane refs | ADR 10-04-5 Amendment 2026-10-31 |
ADR 2026-11-08-2 §10 (lines 332-351) independently counts **nine base or window notions** and keeps four as "named variants"; its Context records 43 of 57 commits touching `reconciliation.py` carry a `fix` subject (lines 38-42).

**C3 — Issues whose mechanism is the subject being a mutable ref or a live declaration** (state as of today):
- Ref rewritten or not shared across clones: #7802 (closed; reviewer's unpushed sync merge stamped → other clones refuse `APPROVAL_STAMP_NOT_ON_LANE`; fixed by a *second* stamp `lane_head_presync` with five new residuals, ADR Amendment 2026-11-22); #7927 (closed; prescribed `git rebase` flattens dependency merges, new SHAs); #5282 (open; `--strategy rebase` fails the gate for any multi-lane Mission: "approved WPxx commit … is NOT…"); #7322 (open; dossier SHAs incl. `lane_head` invalidated by rebase-merge); #7163 (open; accepted evidence SHA unresolvable after compaction, GitHub 422).
- Subject reconstructed from windows over a shared lane: #5721 (open; between approvals, parallel claims, merge content, during review, forced re-approval); #7996 (open; rejection-vs-rewind misclassification → reviewed commits refused `LANE_MOVED_AFTER_APPROVAL`); #7856 (open; approved commit inside a canceled WP's review window → CONTESTED); #5331 (open; `for_review` gate counts the lane's whole range).
- Scope not frozen with the approval: #8056 (open, verified reproduction; `owned_files` added after approval counts as authorised); Switchyard line 483.
- Identity laundered by declaration: #7766 (open, traced not executed; `--dependency-ref` exempts content arriving through a post-approval merge).
- Integrated by name, not by identity: #7953 (open; Mission branch merged by name; the SHA is checked after the fact).

**C4 — Acceptance and incorporation are conflated in lifecycle state and in cleanup.**
- `done` was defined to mean "integrated and acceptance-complete" (`docs/adr/3.x/2026-04-03-2-…md` Context; status Superseded, core decision still in force per its header). One WP lane state carries an incorporation fact.
- The run's own `approved -> done` is stamped with "the tip that is about to land" and must never be read, "so reading it would make the landed tip its own bound" (ADR 10-04-5 "What the stamp is") — a special case forced by storing incorporation in the approval timeline.
- `accept --mode pr` deleted approved lanes that `consolidate` still had to land (#8009, closed) — cleanup inferred incorporation from "the pushed PR head carries the tip"; #7885 (open) the same via `--mode auto`.
- External incorporation has no first-class record: #7903 (open; slices landed through per-slice PRs with squash/rebase/fix-ups → "Nothing in the CLI fits this shape"); #6780 residuals (squash or fast-forward landings cannot use the stand-in; rebased stacks refuse `IMPLEMENTATION_MISSING`); #4277 (open; merge commit supplied by hand); #8219 (open; accept after closed consolidation has no route on protected main).
- Target/Mission-branch content that belongs to no WP cannot be stated: #7951, #7749, #7891 (open) — "belongs to NO approved WP" with no supported way past it.

## 3. Inferences (mine, reasoned from C1–C4; not verified by execution)

- **I1 (generating constraint G1): approval records a ref observation, not the identity of the content assessed.** Because the subject is a SHA that ancestry must reach, every operation that changes SHAs while preserving content — sync merge, rebase, squash, cherry-pick, forge merge, compaction — breaks the link and needs a compensator: `lane_head_presync`, blob attribution, `landing^1..landing`, `--dependency-ref`, `--attest-approved-reviewed`, the auto-rebase record. Each compensator adds residuals.
- **I2 (G2, builds on M7): approval is per WP while the ref is per lane.** "Ancestors of the stamp" over-covers a shared lane, so windows were added (nine notions), producing parallel-claim / rewind / contested-window defects (#5721, #7996, #7856, #5331).
- **I3 (G3): the scope of an acceptance is read live.** `owned_files` is plan data, mutable after approval; evidence and R-7 read it at landing time (#8056). The accepted subject is therefore not immutable even where the SHA is.
- **I4 (G4): incorporation is not a per-contribution record; it is inferred** from ancestry, `done`, `merged_commit`, or "the PR head carries the tip". Only Core's own landing path can prove it, so every external incorporation (forge PR merge, operator squash) gets a stand-in or no route.
- **I5:** the reviewer's subject (submitted tip, filtered to owned paths) and the bound's subject (approval-time head, unfiltered ancestry) differ by construction; Wayfinder already noticed the filtering half (arrangement-statements:174).

## 4. Scenarios and counterexamples (Given / When / Then)

| # | Scenario | Today (ref-bound) | If acceptance named a content identity (reviewed diff base..tip + frozen scope) |
|---|---|---|---|
| S1 | Post-approval fix committed to lane | Refuses `LANE_MOVED_AFTER_APPROVAL` (correct) | New, unaccepted content → refuse; same guarantee |
| S2 | Reviewer's sync merge never pushed (#7802) | Refused until the dual stamp | Content unchanged → accepted content present; no stamp hunt |
| S3 | Lane rebased onto a moved target, no conflict | `APPROVAL_STAMP_NOT_ON_LANE`; must re-review | Patch identity preserved → present as accepted (but see C-1) |
| S4 | Forge squash-merges the PR (#6780, #7903) | No route; restore lane branch | Presence query of each accepted diff against target → present / changed / absent |
| S5 | Conflict resolution between two approved lanes | `RESOLUTION_MERGE_UNREVIEWED` → re-review | Same: resolution is new content, needs acceptance (essential, M7 #2) |
| S6 | Cherry-pick of accepted commit elsewhere | No record | Patch-id presence answerable |
| S7 | `owned_files` widened after approval (#8056) | Silently authorised | Scope frozen in the acceptance → refuse |
| S8 | Commit pushed during review | Covered by approval-time stamp | Bound to submitted/reviewed tip → refused |

**Counterexamples against my own lens (concessions):**
- **C-1 composition:** two individually accepted diffs can compose into a wrong result (#7862: a target security fix dropped by a lane's resolution). Content identity per contribution does not catch it; tree equality of the landed result with an *integrated* approval (M7 option, D15) does. Wayfinder already says acceptance of content is not acceptance of a reconciliation of it — so an integrated-result assessment remains necessary.
- **C-2 patch identity is ambiguous:** empty patch-ids (#7854), identical patches from different WPs, and hunk drift under rebase make "present as accepted" sometimes *not established*. The design must allow that answer and not coerce it.
- **C-3 multi-writer status divergence** (#4941, #7300, #7940) and rollback/CAS defects are outside this lens; separating identities does not remove them (Independent Lives wp5 item 15).
- **C-4 dossier/evidence brittleness** (#7322, #7163) is partly a custody question (keeping commits reachable), not only identity.

## 5. Guarantees that must survive

1. **An acceptance names what was accepted**, comparably with what is present later (Wayfinder purpose 1).
2. **Content nobody accepted does not land with success**: post-acceptance commits, canceled work, unreviewed resolutions, scope widened after acceptance.
3. **Approver ≠ implementer as far as identities are known**, and an attestation is never a review (ADR 10-04-5 Attestation; `status.actor_identities_independent`).
4. **Per-contribution honest incorporation outcome**: incorporated at target identity X, or accepted-not-present with reason — whichever party incorporated it.
5. **Fail closed with a runnable remedy**; "could not establish" is never "absent" or "present".
6. No silent overwrite / no reversal of a foreign change (owned by the rollback authority; must not be weakened by any change here).

## 6. Generating constraints vs symptoms

| Constraint | Symptoms (issues / mechanisms) |
|---|---|
| G1 ref observation as subject | #7802, #7927, #5282, #7322, #7163, #6780 residuals, presync stamp, blob attribution, `landing^1` stand-in, `--attest-approved-reviewed` for unstamped approvals |
| G2 per-WP approval on per-lane ref | #5721, #7996, #7856, #5331, windows ADR's nine notions, parallel-claim strict xfail |
| G3 live scope | #8056, Switchyard 483, #7149/#7099 (ownership read from wrong place) |
| G4 incorporation inferred, not recorded | #8009, #7885, #7903, #8219, #4277, #7951/#7749/#7891 (no way to declare non-WP content), `approved -> done` special case |
| Not this lens (concede) | #4941/#7300/#7940 multi-writer; #7862 composition; rollback/CAS (#5666, #8030); dry-run parity (#7362) — partly downstream of G1/G2 via duplicated inputs |

## 7. Candidate evolutionary approaches (small steps, reversible)

1. **Record, don't infer, the acceptance subject (additive).** On the approval event, add a namespaced key beside `lane_head`: reviewed tip (= the submission the review range showed), base (window open), a scope snapshot (owned_files as at approval, or its hash), and a content identity of the reviewed range (tree-diff/patch-id). Written through the existing injected lane-head probe so the status pipeline stays git-free (C-002 of ADR 11-08-2). No verdict change; gaps typed like `wp_window`.
2. **One reader for "the accepted contribution"** (DIRECTIVE_044): a value object that the review range, bound, evidence and R-7 axes read, retiring the "evidence reads no stamp / scope read live" split. Map the nine notions onto it before changing any verdict.
3. **Presence query per accepted contribution** against a named target ref (present / changed since / absent / not established), as Wayfinder defines it. First consumer: `accept --mode pr` for squash/rebase landings (#6780 residual, #7903, #4277); second: cleanup decisions (#8009/#7885) replacing "PR head carries the tip".
4. **Incorporation record per contribution**, separate from `done` and from approval events: "incorporated at <target sha> by <party>, operation <id>". Lets the run's `approved -> done` special case and external landings share one form.
5. **Pin incorporation inputs by SHA** (#7953) — independent, small.
Then, only with Wayfinder's answers, consider whether the bound becomes "present-as-accepted or refused" rather than ancestry, which would let compensators (presync stamp, `landing^1` stand-in) be retired.

**Engineering capital to preserve:** the status event log as sole provenance authority and its typed metadata keys (`lane_head`, `wp_window`, attestations); the refusal vocabulary and renderers (`approved_bound.render_refusals`); the independence predicate; the merge attribute guard and pinned merge env; CAS ref advance and the single rollback authority; the strict-xfail residual tests, which are the best existing specification of the hard cases; the reproducer corpus behind #5668/#5720/#7802.

## 8. Questions to refer to Wayfinder (not resolved here)

1. Which identity does "an acceptance names the content it accepts" require in the Git arrangement: a ref observation, a tree, a diff relative to a base, a set of blobs? Is "present as accepted" judged on the diff or on the resulting tree?
2. Is Core's WP `approved` an *acceptance* (disposition) or an *assessment*, and is Mission `accept` the disposition? Who is the disposition holder for a WP?
3. What is the unit of acceptance: WP, lane, or the integrated result (M7 D3, D15)? Does the integrated result always need its own acceptance when it differs from every accepted part?
4. Does an acceptance survive a content-preserving rewrite (conflict-free rebase, squash), or is that "changed since acceptance" needing a replacement report or re-acceptance?
5. Is the declared scope (`owned_files`) part of the accepted subject (frozen) or of the plan (mutable)?
6. For external incorporation (forge PR merge, operator squash, cherry-pick): who is the incorporating party, what witness establishes "incorporated at this Target identity", and does Core verify presence or trust the forge's review rules?
7. Should Core's local landing remain a supported incorporation path, or be an intermediate step re-judged by the PR (M7 §"what is not documented as a need")?

## 9. Findings list

- [HIGH] `status/lane_head.py:1-31`, ADR 10-04-5 "What the stamp is" — the accepted subject is the local lane HEAD at persist time, not what review saw — record the reviewed subject explicitly (step 1); refer Q1.
- [HIGH] `wp_range.py:10-13` vs `approved_bound.py:121` vs `wp_evidence.py:32-36` vs #8056 — five-plus representations of "what was approved"; nine window notions (ADR 11-08-2 §10) — one accepted-contribution reader (step 2).
- [HIGH] #8056, Switchyard:483 — scope widened after approval is authorised without review — freeze scope with the acceptance; refer Q5.
- [HIGH] #7903, #6780 residuals, #4277 — no incorporation route for squash/rebase forge landings — presence query + per-contribution incorporation record (steps 3–4); refer Q6.
- [MEDIUM] #8009, #7885 — cleanup infers incorporation from acceptance-time evidence — consume presence, not "PR head carries tip".
- [MEDIUM] #7802 closure (dual stamp, five residuals) — compensator for G1, not a removal — retire once step 3 lands; do not extend further.
- [MEDIUM] #7996, #7856, #5721, #5331 — windows reconstructed per WP on a shared ref — symptom of G2; refer Q3 rather than adding window variants.
- [MEDIUM] #7766 — a declaration can launder post-approval content — declarations must not exempt content no acceptance names.
- [LOW] #7953 — integrate by pinned SHA — take as is.
- [LOW] `charter context --include section:profile-citations` printed by the CLI fails — instrument gap.
- [INFO, concession] #7862, #4941/#7300 — composition and multi-writer defects are not addressed by acceptance identity.

**Verdict:** Within this lens, the root is that Core never states what was accepted; it observes a mutable ref when the approval is written and rebuilds the subject at landing through several separate readers. Incorporation is inferred rather than recorded. Together these generate a large and traceable share of the approval, landing and PR-mode defects (G1–G4), but not all of them. Recommend the additive, evolutionary route: first record the accepted contribution's identity and scope, then give it one reader, a presence query and a per-contribution incorporation record. Hand questions 1–7 to Wayfinder before any verdict-changing step. Composition correctness, multi-writer status and rollback stay with other lenses.
